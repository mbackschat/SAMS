"""Measure the reuse boundary of SAMS Git envelopes using disposable local bundles."""

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import mailbox_cli
import mailbox_wire
from mailbox_store import Store, configuration, digest
from mailbox_wire import export_messages, import_messages


class Replica:
    """Supply verified bytes in place of Git's immutable objects for one sender."""

    def __init__(self, names):
        self.files = {name: digest(data) for name, data in names.items()}
        self.files["owner.json"] = "alice"
        self.objects = {digest(data): data for data in names.values()}

    def blob(self, owner):
        return json.dumps({"sender": owner}).encode()

    def messages(self, tree, incoming):
        for name in incoming:
            data = self.objects[tree[name]]
            if digest(data) != tree[name]:
                raise ValueError("not fully replicated")
            yield name, data


class EnvelopeTest(unittest.TestCase):
    def command(self, root, *args):
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(mailbox_cli.main(["--root", str(root), *args], io.BytesIO(b"payload")), 0)
        return output.getvalue()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        self.source, self.dest = base / "a", base / "b"
        for root in (self.source, self.dest):
            (root / "docs").mkdir(parents=True)
            (root / "docs/COMMUNICATION.md").touch()
            self.command(root, "init", "--participants", "alice", "bob")
        attachment = base / "test.bin"
        attachment.write_bytes(bytes(range(256)))
        self.ids = [self.command(self.source, "send", "--self", "alice", "--to", "bob",
                                 "--subject", title, "--attach", str(attachment)).split("\t")[1]
                    for title in ("First", "Second")]
        sender = Store(self.source, "alice", configuration(self.source))
        sender.load()
        self.replica = Replica(export_messages(sender, {}))
        self.recipient = Store(self.dest, "bob", configuration(self.dest))
        self.log = self.recipient.inbox("alice")

    def deliver(self, files):
        return import_messages(self.replica, self.recipient, "alice", {}, files)

    def test_offline_recipient_catches_up_from_durable_sender_history(self):
        self.assertNotIn("NEW\t", self.command(self.dest, "take", "--self", "bob"))
        sender = Store(self.source, "alice", configuration(self.source))
        sender.load()
        rebuilt = Replica(export_messages(sender, {}))
        self.assertEqual(rebuilt.files, self.replica.files)
        self.replica = rebuilt
        self.deliver(rebuilt.files)
        first = self.command(self.dest, "take", "--self", "bob")
        self.assertEqual(first.count("NEW\t"), len(self.ids))
        for mid in self.ids:
            self.assertIn(mid, first)
            self.assertEqual((self.log.parent / (mid + "-test.bin")).read_bytes(), bytes(range(256)))
        self.assertNotIn("NEW\t", self.command(self.dest, "take", "--self", "bob"))

    def test_interrupted_replication_replays_after_restart_without_duplicates(self):
        files = self.replica.files
        last = sorted(files)[1]
        original = self.replica.objects[files[last]]
        self.replica.objects[files[last]] = original[:20]
        with self.assertRaisesRegex(ValueError, "not fully replicated"):
            self.deliver(files)
        self.assertEqual(self.log.read_bytes(), b"")
        self.assertNotIn("NEW\t", self.command(self.dest, "take", "--self", "bob"))
        self.replica.objects[files[last]] = original
        replace = mailbox_wire.atomic

        def interrupted(path, data):
            replace(path, data)
            if path == self.log:
                raise InterruptedError("log visible before progress saved")

        with patch.object(mailbox_wire, "atomic", interrupted), self.assertRaises(InterruptedError):
            self.deliver(files)
        self.recipient = Store(self.dest, "bob", configuration(self.dest))
        self.deliver(files)
        first = self.command(self.dest, "take", "--self", "bob")
        self.assertEqual(first.count("NEW\t"), 2)
        self.assertLess(first.index(self.ids[0]), first.index(self.ids[1]))
        self.deliver(files)
        self.assertNotIn("NEW\t", self.command(self.dest, "take", "--self", "bob"))
        self.assertEqual(self.log.read_bytes().count(b"\n"), 2)

    def test_late_predecessor_requires_buffering_then_full_replay_is_idempotent(self):
        files = self.replica.files
        second = sorted(files)[1]
        with self.assertRaisesRegex(ValueError, "prefix changed or incomplete"):
            self.deliver({"owner.json": "alice", second: files[second]})
        self.assertEqual(self.log.read_bytes(), b"")
        boundary = self.deliver(files)
        self.assertEqual(self.deliver(files), boundary)
        first = self.command(self.dest, "take", "--self", "bob")
        self.assertEqual(first.count("NEW\t"), 2)
        self.assertLess(first.index(self.ids[0]), first.index(self.ids[1]))
        self.assertNotIn("NEW\t", self.command(self.dest, "take", "--self", "bob"))
        for mid in self.ids:
            self.assertEqual((self.log.parent / (mid + "-test.bin")).read_bytes(), bytes(range(256)))

    def test_partial_or_changed_object_never_exposes_a_log_line(self):
        files = self.replica.files
        key = files[sorted(files)[0]]
        original = self.replica.objects[key]
        for damaged in (original[:20], original + b" "):
            self.replica.objects[key] = damaged
            with self.assertRaisesRegex(ValueError, "not fully replicated"):
                self.deliver(files)
            self.assertEqual(self.log.read_bytes(), b"")
        self.replica.objects[key] = original
        self.deliver(files)
        self.assertEqual(self.log.read_bytes().count(b"\n"), 2)
