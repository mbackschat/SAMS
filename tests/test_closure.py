"""A closed SAMS folder must stay inert until explicitly reopened."""

from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import mailbox_cli
import mailbox_store
from mailbox_store import lock
from tests.test_mailbox import Exchange, contents
import watch_inbox


class SharedClosureTests(Exchange):
    def test_slow_checkpoint_input_cannot_span_closure_or_overwrite_a_newer_pause(self):
        def delayed_input():
            self.action("close", code=1)
            self.action("checkpoint", "--stdin", body=b"newer", code=1)
            return b"draft"

        source = io.BytesIO()
        with patch.object(source, "read", side_effect=delayed_input), redirect_stdout(io.StringIO()):
            code = mailbox_cli.main(["--root", str(self.root), "checkpoint", "--self", "b", "--stdin"], source)
        self.assertEqual(code, 0)
        self.assertEqual((self.root / "state/b.md").read_bytes(), b"draft")
        self.assertIn("CLOSED", self.action("close"))

    def test_closed_diagnostics_are_actionable_and_do_not_probe_storage(self):
        self.action("close")
        for options in ((), ("--audit",)):
            output = self.action("doctor", *options, code=1) + self.err
            self.assertIn("closed", output.lower())
            self.assertIn("reopen", output.lower())

    def test_failed_replace_before_or_after_publication_leaves_a_retryable_state(self):
        before = contents(self.root)
        with patch.object(mailbox_store.os, "replace", side_effect=OSError("interrupted")):
            self.action("close", code=1)
        self.assertEqual(contents(self.root), before)
        with patch.object(mailbox_store, "sync_directory", side_effect=OSError("after replace")):
            self.action("close", code=1)
        self.assertIn("closed", (self.action("check", code=1) + self.err).lower())
        closed = contents(self.root)
        self.assertIn("CLOSED", self.action("close"))
        with patch.object(mailbox_store.os, "replace", side_effect=OSError("interrupted")):
            self.action("reopen", code=1)
        self.assertEqual(contents(self.root), closed)
        self.assertIn("REOPENED", self.action("reopen"))
        self.assertEqual(contents(self.root), before)

    def test_modified_marker_cannot_restore_an_unverified_configuration(self):
        self.action("close")
        path = self.root / "state/exchange/config.json"
        original = path.read_bytes()
        path.write_bytes(original.replace(b"local", b"git"))
        self.assertNotEqual(path.read_bytes(), original)
        before = contents(self.root)
        self.action("reopen", code=1)
        self.assertEqual(contents(self.root), before)

    def test_a_watcher_that_looked_up_the_folder_before_close_cannot_register_later(self):
        injected = False

        def race(folder, *args, **kwargs):
            nonlocal injected
            if folder.name == "watcher.lock" and not injected:
                injected = True
                self.action("close")
            return lock(folder, *args, **kwargs)

        error = io.StringIO()
        with patch.object(mailbox_store, "lock", side_effect=race), redirect_stderr(error), \
                patch.object(watch_inbox, "register_watcher", side_effect=AssertionError):
            result = watch_inbox.main(["--root", str(self.root), "--recipient", "a", "--after-state"])
        self.assertTrue(injected)
        self.assertEqual(result, 1)
        self.assertIn("closed", error.getvalue().lower())

    def test_orphan_waiter_and_redirected_locks_do_not_authorize_closure(self):
        slot = self.root / "state/a/claude-waiter.lock"
        slot.mkdir()
        with lock(slot):
            self.action("close", code=1)
        slot.rmdir()
        slot.symlink_to(self.root.parent)
        self.action("close", code=1)
        self.assertIn("NEW\t0", self.action("check"))

    def test_round_trip_preserves_pending_unread_and_late_participant_work(self):
        source = self.root.parent / "example.bin"
        source.write_bytes(bytes(range(256)))
        first = self.action("send", "--to", "b", "--subject", "Original pair", "--attach", str(source),
                            who="a", body=b"request").split("\t")[1]
        self.assertIn(first, self.action("take"))
        self.action("checkpoint", "--stdin", body=b"Paused by owner")
        self.call("add", "--participants", "c")
        second = self.action("send", "--to", "b", "--subject", "Late arrival",
                             who="c", body=b"update").split("\t")[1]
        config = self.root / "state/exchange/config.json"
        config.write_bytes(json.dumps(json.loads(config.read_bytes()), indent=2).encode())
        before = contents(self.root)
        self.assertIn("CLOSED", self.action("close", who="a"))
        closed = contents(self.root)
        self.assertIn("CLOSED", self.action("close", who="a"))
        self.assertEqual(contents(self.root), closed)
        self.assertIn("REOPENED", self.action("reopen", who="a"))
        self.assertIn("REOPENED", self.action("reopen", who="a"))
        self.assertEqual(contents(self.root), before)
        self.assertEqual(json.loads(self.action("status", "--watcher"))["state"], "stopped")
        self.assertIn("PENDING\t" + first, self.action("status"))
        arrivals = self.action("take")
        self.assertIn("NEW\t" + second, arrivals)
        self.assertNotIn(first, arrivals)
        self.assertNotIn("NEW\t", self.action("take"))
        self.assertIn("MARKED\t" + first, self.action("reply", first, "--complete", body=b"done"))

    def test_closed_folder_blocks_all_writers_and_new_watchers(self):
        mid = self.action("send", "--to", "b", "--subject", "Open", who="a", body=b"request").split("\t")[1]
        self.assertIn(mid, self.action("take"))
        self.action("close")
        closed = contents(self.root)
        for args in (("send", "--self", "a", "--to", "b", "--subject", "New"),
                     ("reply", "--self", "b", mid, "--complete"),
                     ("mark", "--self", "b", "--id", mid, "--status", "completed"),
                     ("take", "--self", "a"), ("check", "--self", "b", "--read"),
                     ("check", "--self", "b", "--if-watcher", "a" * 32),
                     ("status", "--self", "b"), ("checkpoint", "--self", "a", "--stdin"),
                     ("add", "--participants", "c"), ("init", "--participants", "a", "b")):
            with self.subTest(args=args):
                out = self.call(*args, code=1, body=b"unwanted")
                self.assertIn("closed", (out + self.err).lower())
                self.assertEqual(contents(self.root), closed)
        for options in (("--after-state",), ("--after", "0")):
            with self.subTest(options=options):
                out = io.StringIO()
                with redirect_stdout(out), redirect_stderr(out):
                    code = watch_inbox.main(["--root", str(self.root), "--recipient", "a", *options, "--once"])
                self.assertNotEqual(code, 0)
                self.assertIn("closed", out.getvalue().lower())
                self.assertEqual(contents(self.root), closed)

    def test_close_cannot_race_a_peer_watcher_or_writer(self):
        before = contents(self.root)
        with lock(self.root / "state/a"):
            self.action("close", code=1)
        self.assertEqual(contents(self.root), before)

        def while_monitoring(*_):
            self.action("close", code=1)
            self.assertEqual(json.loads(self.action("status", "--watcher", who="a"))["state"], "running")
            raise KeyboardInterrupt

        with patch.object(watch_inbox, "wait_for_change", side_effect=while_monitoring) as waiting:
            result = watch_inbox.main(["--root", str(self.root), "--recipient", "a", "--after-state"])
        self.assertEqual(result, 0)
        waiting.assert_called_once()
        self.assertEqual(contents(self.root), before)
        self.assertIn("CLOSED", self.action("close"))

    def test_rejects_an_unknown_participant_and_incomplete_operations(self):
        self.action("close", who="stranger", code=1)
        for name in ("state/exchange/adding.json", "state/a/transaction.json", ".sams-upgrade/identity"):
            with self.subTest(name=name):
                marker = self.root / name
                marker.parent.mkdir(exist_ok=True)
                marker.write_bytes(b"interrupted")
                before = contents(self.root)
                self.action("close", code=1)
                self.assertEqual(contents(self.root), before)
                marker.unlink()
        (self.root / ".sams-upgrade").rmdir()
        self.action("close")
        closed = contents(self.root)
        self.action("reopen", who="stranger", code=1)
        self.assertEqual(contents(self.root), closed)

    def test_reopen_does_not_activate_a_different_exchange(self):
        self.action("close")
        current = self.root
        self.root = self.root.parent / "other"
        self.root.mkdir()
        (self.root / "COMMUNICATION.md").touch()
        self.init()
        foreign = (self.root / "state/a.json").read_bytes()
        self.root = current
        (self.root / "state/a.json").write_bytes(foreign)
        before = contents(self.root)
        self.action("reopen", code=1)
        self.assertEqual(contents(self.root), before)

    def test_local_git_history_is_unchanged(self):
        self.call("init", "--participants", "a", "b", "--storage", "git")
        self.action("send", "--to", "b", "--subject", "History", who="a", body=b"request")
        before = contents(self.root)
        self.action("close")
        self.action("check", code=1)
        self.action("reopen")
        self.assertEqual(contents(self.root), before)
        self.assertIn("NEW\t1", self.action("check"))


class ReplicaClosureTests(unittest.TestCase):
    def test_close_cannot_interrupt_a_sync_send_before_returning_its_id(self):
        import mailbox_sync

        self.create("--sync-folder")
        original = mailbox_sync.synchronize
        results = []

        def finish_sync(store):
            results.append(self.run_cli(self.b, "close", "--self", "b", code=1))
            confirmed = original(store)
            results.append(self.run_cli(self.b, "close", "--self", "b", code=1))
            return confirmed

        with patch.object(mailbox_sync, "synchronize", side_effect=finish_sync):
            sent = self.run_cli(self.b, "send", "--self", "b", "--to", "a", "--subject", "One", body=b"work")
        self.assertTrue(sent.startswith("QUEUED\t"), sent)
        self.assertEqual(len(results), 2)
        self.run_cli(self.b, "close", "--self", "b")
        self.run_cli(self.b, "reopen", "--self", "b")
        self.assertIn("NEW\t" + sent.split("\t")[1], self.run_cli(self.a, "take", "--self", "a"))
        self.assertIn("NEW\t0", self.run_cli(self.a, "check", "--self", "a"))

    def test_git_roster_refresh_between_lookup_and_lock_cannot_be_undone(self):
        import mailbox_closure

        self.create("--remote")
        self.run_cli(self.a, "add", "--participants", "c")
        original = mailbox_closure.hold_writer
        path = self.b / "state/exchange/config.json"

        def finish_sync(locks, store):
            self.run_cli(self.b, "check", "--self", "b")
            self.assertIn("c", json.loads(path.read_bytes())["participants"])
            original(locks, store)

        with patch.object(mailbox_closure, "hold_writer", side_effect=finish_sync):
            self.run_cli(self.b, "close", "--self", "b", code=1)
        before = contents(self.b)
        self.assertIn("c", json.loads(path.read_bytes())["participants"])
        self.run_cli(self.b, "close", "--self", "b")
        self.run_cli(self.b, "reopen", "--self", "b")
        self.assertEqual(contents(self.b), before)

    def test_closed_join_never_touches_a_missing_provider(self):
        self.create("--sync-folder")
        self.run_cli(self.b, "close", "--self", "b")
        self.share.rename(self.share.with_name("offline"))
        with patch("mailbox_sync_members.inventory", side_effect=AssertionError), \
                patch("mailbox_sync_members.check_folder", side_effect=AssertionError):
            self.assertIn("closed", self.run_cli(self.b, *self.join, code=1).lower())
            self.run_cli(self.b, "reopen", "--self", "b")

    def create(self, option):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.a, self.b, self.share = root / "a", root / "b", root / "transport"
        for folder in (self.a, self.b):
            folder.mkdir()
            (folder / "COMMUNICATION.md").touch()
        if option == "--remote":
            subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.share)], check=True)
        else:
            self.share.mkdir()
        ready = self.run_cli(self.a, "init", "--self", "a", "--participants", "a", "b", option, str(self.share))
        token = ready.strip().split("\t")[-1]
        self.join = ("join", "--self", "b", option, str(self.share), "--exchange", token)
        self.run_cli(self.b, *self.join)

    def run_cli(self, folder, *args, body=b"", code=0):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            result = mailbox_cli.main(["--root", str(folder), *args], io.BytesIO(body))
        self.assertEqual(result, code, (args, out.getvalue(), err.getvalue()))
        return out.getvalue() + err.getvalue()

    def test_cloud_acknowledgement_settles_original_reply_only_after_reopen(self):
        self.create("--sync-folder")
        mid = self.run_cli(self.a, "send", "--self", "a", "--to", "b", "--subject", "Request",
                           body=b"pending").split("\t")[1]
        self.assertIn(mid, self.run_cli(self.b, "take", "--self", "b"))
        reply = self.run_cli(self.b, "reply", "--self", "b", mid, "--complete", body=b"done")
        self.assertTrue(reply.startswith("QUEUED\t"), reply)
        rid = reply.split("\t")[1]
        before = contents(self.b)
        transport = contents(self.share)
        self.run_cli(self.b, "close", "--self", "a", code=1)
        self.run_cli(self.b, "close", "--self", "b")
        self.assertEqual(contents(self.share), transport)
        self.assertIn(rid, self.run_cli(self.a, "take", "--self", "a"))
        closed = contents(self.b)
        transport = contents(self.share)
        rebind = ("rebind", "--self", "b", "--sync-folder", str(self.share), "--apply")
        for args in (("status", "--self", "b"), self.join, rebind):
            self.assertIn("closed", self.run_cli(self.b, *args, code=1).lower())
        self.run_cli(self.b, "reopen", "--self", "a", code=1)
        self.assertEqual(contents(self.b), closed)
        self.run_cli(self.b, "reopen", "--self", "b")
        self.assertEqual(contents(self.b), before)
        self.assertEqual(contents(self.share), transport)
        self.assertIn("PENDING\t0", self.run_cli(self.b, "status", "--self", "b", "--summary"))
        self.assertIn("IMPORTED", self.run_cli(self.b, "status", "--self", "b", "--sent", rid))
        self.assertIn("NEW\t0", self.run_cli(self.a, "check", "--self", "a"))

    def test_git_replica_does_not_publish_offline_queue_until_resumed(self):
        self.create("--remote")
        offline = self.share.rename(self.share.with_name("offline"))
        queued = self.run_cli(self.b, "send", "--self", "b", "--to", "a", "--subject", "Offline", body=b"work")
        self.assertTrue(queued.startswith("QUEUED\t"), queued)
        mid = queued.split("\t")[1]
        before = contents(self.b)
        self.run_cli(self.b, "close", "--self", "b")
        offline.rename(self.share)
        transport = contents(self.share)
        self.assertIn("closed", self.run_cli(self.b, "check", "--self", "b", code=1).lower())
        self.assertIn("closed", self.run_cli(self.b, *self.join, code=1).lower())
        self.run_cli(self.b, "reopen", "--self", "b")
        self.assertEqual(contents(self.b), before)
        self.assertEqual(contents(self.share), transport)
        self.run_cli(self.b, "check", "--self", "b")
        self.assertIn("NEW\t" + mid, self.run_cli(self.a, "take", "--self", "a"))
        self.assertIn("NEW\t0", self.run_cli(self.a, "check", "--self", "a"))
