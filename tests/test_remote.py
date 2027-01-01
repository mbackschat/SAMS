"""Independent replicas communicating only through a disposable bare remote."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tests import SCRIPTS
from tests.python_tools import bare_path
from tests.replica_watcher import idle_without_stdlib, managed_start
import mailbox_cli
import mailbox_send
import notify_codex
import watch_inbox
from mailbox_remote import Offline, Replica, Transport, watcher_sync


class RemoteTests(unittest.TestCase):
    roster = ("alice", "bob")

    def test_sent_never_syncs_or_infers_intake_from_remote_publication(self):
        first = self.send()
        self.action("bob", "take")
        self.action("bob", "mark", "--id", first, "--status", "completed")
        offline = self.repo.rename(self.base / "offline.git")
        second = self.send(label="QUEUED", warning="SYNC_PENDING")
        offline.rename(self.repo)
        self.assertEqual(self.action("alice", "status", "--sent"),
                         f"LOCAL\t2\nUNKNOWN\t{second}\tbob\nUNKNOWN\t{first}\tbob\n")
        self.assertNotIn(second, self.action("bob", "take"))
        self.run_cli("alice", "status", "--self", "bob", "--sent", code=1)

    def test_watcher_status_never_retries_queued_messages(self):
        offline = self.repo.rename(self.base / "offline.git")
        mid = self.send(label="QUEUED", warning="SYNC_PENDING")
        offline.rename(self.repo)
        self.assertEqual(json.loads(self.action("alice", "status", "--watcher")), {"state": "stopped"})
        self.assertNotIn(mid, self.action("bob", "take"))
        self.action("alice", "status")
        self.assertIn(mid, self.action("bob", "take"))

    def test_one_command_binds_and_imports_remote_work(self):
        managed_start(self, self.base / "bob", self.send())

    def test_first_import_after_python_removal(self):
        with idle_without_stdlib(self, self.base / "bob"):
            mid = self.send()
        self.assertIn(mid, self.action("bob", "check"))
        self.assertIn("NEW\t0", self.action("bob", "check"))

    def test_remote_polling_tracks_arrival_and_local_send_then_returns_to_idle(self):
        now = 0
        polls = []

        def sync(store, quiet):
            polls.append(now)
            if now == 150:
                self.send()
                return watcher_sync(store, quiet)
            return False

        def wait(seconds):
            nonlocal now
            now += seconds
            if now == 303:
                self.send("bob", "alice")

        output = io.StringIO()
        with patch.object(watch_inbox, "monotonic", lambda: now), patch.object(watch_inbox, "sleep", wait), \
                patch.object(watch_inbox, "owner_alive", lambda pid: now <= 306), \
                patch("mailbox_remote.watcher_sync", sync), redirect_stdout(output):
            code = watch_inbox.main(["--root", str(self.base / "bob"), "--recipient", "bob", "--after-state"])
        self.assertEqual(code, 0)
        cycle = [*range(0, 30, 3), *range(30, 120, 10), 120]
        self.assertEqual(polls, cycle + [t + 150 for t in cycle] + [300, 303, 306])
        self.assertEqual(output.getvalue().count("INBOX_CHANGED"), 1)

    def test_offline_and_explicit_remote_polls_do_not_accelerate(self):
        for options, failed, expected in (([], True, 30), (["--interval", "60"], False, 60)):
            with self.subTest(options=options), patch("mailbox_remote.watcher_sync", return_value=failed) as sync, \
                    patch.object(watch_inbox, "sleep", side_effect=KeyboardInterrupt) as wait:
                code = watch_inbox.main(["--root", str(self.base / "bob"), "--recipient", "bob",
                                         "--after-state", *options])
                self.assertEqual(code, 0)
                wait.assert_called_once_with(expected)
                sync.assert_called_once()

    def test_claude_exit_during_offline_backoff_needs_no_more_git_requests(self):
        elapsed = 0

        def wait(seconds):
            nonlocal elapsed
            elapsed += seconds

        def alive(pid):
            return elapsed == 0 if pid == os.getpid() else elapsed < 60

        with patch.dict(os.environ, CLAUDE_PID=str(os.getpid()), CLAUDE_CODE_SESSION_ID="test"), \
                patch.object(watch_inbox, "owner_alive", side_effect=alive), \
                patch.object(watch_inbox, "sleep", side_effect=wait), \
                patch("mailbox_remote.watcher_sync", return_value=True) as sync:
            code = watch_inbox.main(["--root", str(self.base / "bob"), "--recipient", "bob", "--claude"])
        self.assertEqual(code, 0)
        self.assertLessEqual(elapsed, 3)
        sync.assert_called_once()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.repo = self.base / "exchange.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.repo)], check=True)
        for who in (*self.roster, "spare"):
            docs = self.base / who / "docs"
            docs.mkdir(parents=True)
            (docs / "COMMUNICATION.md").touch()
        ready = self.create()
        self.assertIn("READY\t", ready)
        self.anchor = ready.strip().split("\t")[-1]
        self.assertRegex(self.anchor, r"^[0-9a-f]{40}$")
        self.join("bob")

    def git(self, *args):
        return subprocess.check_output(["git", "--git-dir", str(self.repo), *args])

    def run_cli(self, root, *args, body="", code=0, script="mailbox.py", warning=None):
        cmd = [sys.executable, "-B", str(SCRIPTS / script), "--root", str(self.base / root), *args]
        result = subprocess.run(cmd, input=body, capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, code, result)
        if warning:
            self.assertIn(warning, result.stderr)
        elif not code:
            self.assertEqual(result.stderr, "", result)
        return result.stdout

    def create(self, root="alice", **kw):
        return self.run_cli(root, "init", "--self", "alice", "--participants", *self.roster,
                            "--remote", str(self.repo), **kw)

    def join(self, who, root=None, anchor=None, **kw):
        return self.run_cli(root or who, "join", "--remote", str(self.repo), "--self", who,
                            "--exchange", anchor or self.anchor, **kw)

    def action(self, who, command, *args, **kw):
        return self.run_cli(who, command, "--self", who, *args, **kw)

    def send(self, who="alice", to="bob", *args, label="SENT", **kw):
        out = self.action(who, "send", "--to", to, "--subject", "Request", *args, body="Synthetic body", **kw)
        self.assertTrue(out.startswith(label + "\t"), out)
        return out.split("\t")[1]

    def watch(self, who):
        return self.run_cli(who, "--recipient", who, "--once", "--after-state", script="watch_inbox.py")

    def test_batch_finishes_imported_messages_without_git_connectivity(self):
        first, second = self.send(), self.send()
        self.action("bob", "take")
        self.repo.rename(self.base / "offline.git")
        out = self.action("bob", "mark", "--id", first, second, "--status", "completed", "--note", "read")
        self.assertEqual(out, "MARKED\t2\nPENDING\t0\nBLOCKED\t0\n")
        receipts = (self.base / "bob/state/bob/receipts.jsonl").read_text().splitlines()
        self.assertEqual([json.loads(r)["id"] for r in receipts], [first, second])

    def interrupt_publication(self, length=None):
        append = mailbox_send.append

        def interrupt(path, data):
            append(path, data[:length])
            raise OSError("interrupted before receipt")

        args = ["--root", str(self.base / "alice"), "send", "--self", "alice",
                "--to", "bob", "--subject", "Request"]
        with patch.object(mailbox_send, "append", interrupt), redirect_stderr(io.StringIO()):
            self.assertEqual(mailbox_cli.main(args, io.BytesIO(b"request")), 1)
        state = json.loads((self.base / "alice/state/alice.json").read_bytes())
        mid, = state["outgoing"]
        return mid

    def test_sender_sync_recovers_complete_publication_before_recipient_returns(self):
        for operation in ("watch", "take"):
            with self.subTest(operation=operation):
                mid = self.interrupt_publication()
                if operation == "watch":
                    self.watch("alice")
                else:
                    self.action("alice", "take")
                self.assertIn("NEW\t" + mid, self.action("bob", "take"))
                self.assertNotIn("NEW", self.action("bob", "take"))
                self.assertIn(mid, self.action("bob", "status"))

    def test_sender_sync_never_exports_a_partial_publication(self):
        before = self.git("rev-parse", "sams/alice")
        mid = self.interrupt_publication(7)
        self.watch("alice")
        self.action("alice", "take")
        self.assertIn("OUTGOING\t" + mid, self.action("alice", "status"))
        self.assertEqual(before, self.git("rev-parse", "sams/alice"))
        self.assertNotIn("NEW", self.action("bob", "take"))
        self.action("alice", "send", "--to", "bob", "--subject", "Request", "--id", mid, body="request")
        self.assertIn("NEW\t" + mid, self.action("bob", "take"))

    def test_isolated_round_trip_with_attachment_and_private_state(self):
        note = self.base / "private"
        note.write_text("private recovery note")
        self.action("alice", "checkpoint", "--snapshot", str(note))
        report = self.base / "report.bin"
        report.write_bytes(bytes(range(256)))
        mid = self.send("alice", "bob", "--attach", str(report))
        self.assertIn("INBOX_CHANGED", self.watch("bob"))
        self.assertIn("NEW\t" + mid, self.action("bob", "take"))
        self.assertEqual(self.watch("bob"), "")
        self.assertIn(mid, self.action("bob", "status"))
        inbox = self.base / "bob/inboxes/bob"
        if len(self.roster) > 2:
            inbox /= "alice"
        self.assertEqual((inbox / (mid + "-report.bin")).read_bytes(), report.read_bytes())
        reply = self.send("bob", "alice", "--reply-to", mid)
        self.action("bob", "mark", "--id", mid, "--status", "completed", "--ref", "private result")
        self.assertIn(reply, self.action("alice", "take"))
        self.assertNotIn(mid, self.action("bob", "status"))
        self.assertNotIn("NEW", self.action("bob", "take"))
        objects = self.git("rev-list", "--objects", "--all")
        self.assertNotIn(b"state/", objects)
        self.assertNotIn(b"material/", objects)
        self.assertNotIn(b"docs/", objects)
        self.assertEqual(self.git("rev-parse", "main").decode().strip(), self.anchor)

    def test_first_intake_verifies_payloads_against_local_git_without_hiding_healthy_work(self):
        attachment = self.base / "report.txt"
        attachment.write_bytes(b"before")
        edited = self.send()
        damaged = self.send("alice", "bob", "--attach", str(attachment))
        healthy = self.send()
        self.watch("bob")
        folder = self.base / "bob/inboxes/bob"
        if len(self.roster) > 2:
            folder /= "alice"
        message = folder / (edited + ".md")
        message.write_bytes(message.read_bytes().replace(b"Synthetic body", b"Corrupted body"))
        (folder / (damaged + "-report.txt")).write_bytes(b"change")
        self.repo.rename(self.base / "offline.git")
        out = self.action("bob", "check", "--read", warning="SYNC_PENDING")
        self.assertIn("NEW\t1\nPENDING\t1\nBLOCKED\t2", out)
        self.assertNotIn("Corrupted body", out)
        for mid in (edited, damaged):
            self.assertIn(f"CHANGE\tBLOCKED\talice\t{mid}", out)
        self.assertEqual(out.count("UNTRUSTED\tFULL"), 1)
        self.assertIn("CHANGE\tNEW\talice\t" + healthy, out)
        self.assertIn("NEW\t0\nPENDING\t1\nBLOCKED\t2", self.action("bob", "check", warning="SYNC_PENDING"))

    def test_take_never_records_a_changed_body_as_verified(self):
        mid = self.send()
        self.watch("bob")
        message, = (self.base / "bob/inboxes/bob").rglob(mid + ".md")
        original = message.read_bytes()
        message.write_bytes(original.replace(b"Synthetic body", b"Corrupted body"))
        self.assertIn("BLOCKED\t" + mid, self.action("bob", "take"))
        record = json.loads((self.base / "bob/state/bob.json").read_bytes())
        self.assertEqual(record["incoming"][mid]["files"][message.name], hashlib.sha256(original).hexdigest())
        self.action("bob", "reply", mid, body="should fail", code=1)

    def test_notice_verifies_only_unread_envelopes_in_one_local_batch(self):
        earlier = self.send()
        self.action("bob", "take")
        edited, healthy = self.send(), self.send()
        self.watch("bob")
        root = self.base / "bob"
        message, = (root / "inboxes/bob").rglob(edited + ".md")
        message.write_text("changed")
        args = ["--root", str(root), "check", "--self", "bob", "--read", "--if-watcher", "fixture"]
        live = dict(state="running", mode="codex", owner="match")
        out = io.StringIO()
        with patch.object(mailbox_cli, "watcher_status", return_value=live), \
                patch.object(Transport, "network", side_effect=AssertionError("unexpected network")), \
                patch.object(Replica, "messages", autospec=True, side_effect=Replica.messages) as batches, \
                redirect_stdout(out):
            self.assertEqual(mailbox_cli.main(args), 0)
            self.assertIn("CHANGE\tBLOCKED\talice\t" + edited, out.getvalue())
            self.assertIn("CHANGE\tNEW\talice\t" + healthy, out.getvalue())
            self.assertNotIn("changed", out.getvalue())
            self.assertEqual(mailbox_cli.main(args), 0)
            batches.assert_called_once()
            names = list(batches.call_args.args[1])
            self.assertEqual(len(names), 2)
            self.assertNotIn(earlier, " ".join(names))

    def test_queued_final_reply_keeps_request_open_until_confirmation(self):
        mid = self.send()
        self.action("bob", "take")
        offline = self.repo.rename(self.base / "offline.git")
        args = ("bob", "reply", mid, "--complete")
        queued = self.action(*args, body="done", warning="retry with identical input")
        self.assertTrue(queued.startswith("QUEUED\t"))
        key = queued.split("\t")[1]
        self.assertIn(mid, self.action("bob", "status", "--limit", "10"))
        offline.rename(self.repo)
        for _ in range(2):
            self.assertIn(f"SENT\t{key}\t", self.action(*args, body="done"))
        self.assertNotIn(mid, self.action("bob", "status"))
        self.assertEqual(self.action("alice", "take").count("NEW\t"), 1)

    def test_online_watcher_publishes_offline_reply_without_completing_the_request(self):
        mid = self.send()
        self.assertIn("INBOX_CHANGED", self.watch("bob"))
        offline = self.repo.rename(self.base / "offline.git")
        intake = self.action("bob", "check", "--read", warning="SYNC_PENDING")
        self.assertIn(f"CHANGE\tNEW\talice\t{mid}\t", intake)
        self.assertIn("\tFULL\t", intake)
        args = ("bob", "reply", mid, "--complete")
        queued = self.action(*args, body="done", warning="SYNC_PENDING")
        self.assertTrue(queued.startswith("QUEUED\t"))
        key = queued.split("\t")[1]
        offline.rename(self.repo)

        self.assertEqual(self.watch("bob"), "")
        self.assertIn("NEW\t" + key, self.action("alice", "take"))
        self.assertIn(mid, self.action("bob", "status", "--limit", "10"))
        confirmed = self.action(*args, body="done")
        self.assertIn(f"SENT\t{key}\t", confirmed)
        self.assertIn(f"MARKED\t{mid}\tcompleted", confirmed)
        self.assertNotIn("NEW\t", self.action("alice", "take"))
        self.assertNotIn(mid, self.action("bob", "status", "--limit", "10"))

    def test_offline_queue_reconnect_retries_same_id_once(self):
        offline = self.repo.rename(self.base / "offline.git")
        mid = self.send(label="QUEUED", warning="SYNC_PENDING")
        second = self.send(label="QUEUED", warning="SYNC_PENDING")
        status = self.action("alice", "status", warning="SYNC_PENDING")
        self.assertIn("QUEUED\t" + mid, status)
        self.assertIn("QUEUED\t" + second, status)
        offline.rename(self.repo)
        self.assertNotIn("QUEUED", self.action("alice", "status"))
        self.assertEqual(self.send("alice", "bob", "--id", mid), mid)
        intake = self.action("bob", "take")
        self.assertEqual(intake.count("NEW\t"), 2)
        self.assertLess(intake.index(mid), intake.index(second))
        self.assertNotIn("NEW", self.action("bob", "take"))

    def test_summary_preserves_sync_warning_and_counts_queued_sends(self):
        offline = self.repo.rename(self.base / "offline.git")
        mid = self.send(label="QUEUED", warning="SYNC_PENDING")
        summary = self.action("alice", "status", "--summary", warning="SYNC_PENDING")
        self.assertIn("QUEUED\t1\n", summary)
        self.assertNotIn(mid, summary)
        offline.rename(self.repo)
        self.assertIn("QUEUED\t0\n", self.action("alice", "status", "--summary"))
        self.assertIn("PENDING\t0\n", self.action("bob", "status", "--summary"))
        self.assertIn(mid, self.action("bob", "take"))

    def test_check_fetches_once_and_marks_offline_results_even_when_empty(self):
        mid = self.send()
        args = ["--root", str(self.base / "bob"), "check", "--self", "bob", "--read"]
        fetch = Transport.fetch
        out = io.StringIO()
        with patch.object(Transport, "fetch", autospec=True, side_effect=fetch) as calls, \
                patch.object(Transport, "push") as push, redirect_stdout(out):
            self.assertEqual(mailbox_cli.main(args), 0)
            calls.assert_called_once()
            push.assert_not_called()
        self.assertIn("CHANGE\tNEW\talice\t" + mid, out.getvalue())
        self.assertIn("Synthetic body", out.getvalue())
        self.action("bob", "mark", "--id", mid, "--status", "completed")
        self.repo.rename(self.base / "offline.git")
        summary = self.action("bob", "check", warning="SYNC_PENDING")
        self.assertIn("NEW\t0\nPENDING\t0\n", summary)

    def test_short_lived_codex_hooks_leave_an_ordinary_check_after_exit(self):
        thread = "01234567-89ab-4cde-8012-3456789abcde"
        self.send()
        args = ["--root", str(self.base / "bob"), "--recipient", "bob", "--after-state",
                "--notify", str(Path(notify_codex.__file__))]
        for mode in ("--once", "--until-notice"):
            with self.subTest(mode=mode), patch.dict(os.environ, CODEX_THREAD_ID=thread,
                    MAILBOX_CODEX_THREAD_ID=thread, MAILBOX_CODEX_REMOTE="", MAILBOX_CODEX_REMOTE_AUTH_TOKEN_ENV=""), \
                    patch.object(watch_inbox, "run_hook") as hook, redirect_stdout(io.StringIO()):
                self.assertEqual(watch_inbox.main([*args, mode]), 0)
                hook.assert_called_once()
                self.assertNotIn("--if-watcher", hook.call_args.args[0])

    def test_codex_wake_checks_only_the_live_owners_verified_replica(self):
        thread = "01234567-89ab-4cde-8012-3456789abcde"
        root = self.base / "bob"
        first = self.send()
        args = ["--root", str(root), "--recipient", "bob", "--after-state",
                "--notify", str(Path(notify_codex.__file__))]
        notices = []
        queue = self.base / "codex"
        queue.write_text('#!/bin/sh\nprintf "%s\\0" "$@" >> "$HOME/queued"\n')
        queue.chmod(0o700)
        env = dict(HOME=str(self.base), PATH=bare_path(self.base),
                   CODEX_THREAD_ID=thread, MAILBOX_CODEX_THREAD_ID=thread)

        def deliver(command, *extra):
            # Run the complete adapter command. Only the Codex queue is simulated.
            result = subprocess.run([*command, *extra], env=env, capture_output=True, timeout=10)
            self.assertEqual(result.returncode, 0, result)
            queued = self.base / "queued"
            notice = queued.read_text().split("\0")
            queued.unlink()
            self.assertEqual(notice[:4], ["queue", "--thread", thread, "--message"])
            self.assertEqual(notice[5:], ["--resume", ""])
            self.assertNotIn("Synthetic body", notice[4])
            check = shlex.split(notice[4].splitlines()[-1])[2:]
            self.assertEqual(check[:7], ["--root", str(root), "check", "--self", "bob", "--describe", "--read"])
            self.assertEqual(check[-2], "--if-watcher")
            self.assertRegex(check[-1], r"^[0-9a-f]{32}\.[0-9a-f]{16}$")
            if notices:
                self.assertNotEqual(check[-1], notices[0][-1])
                with redirect_stderr(io.StringIO()):
                    self.assertEqual(mailbox_cli.main(notices[0]), 1)
            notices.append(check)
            with patch.dict(os.environ, CODEX_THREAD_ID="different"), redirect_stderr(io.StringIO()):
                self.assertEqual(mailbox_cli.main(check), 1)
            config = root / "state/exchange/config.json"
            original = config.read_bytes()
            config.write_text(json.dumps(dict(json.loads(original), anchor="0" * 40)))
            with redirect_stderr(io.StringIO()):
                self.assertEqual(mailbox_cli.main(check), 1)
            config.write_bytes(original)
            if len(notices) == 1:
                self.send()
                offline = self.repo.rename(self.base / "offline.git")
                self.send("bob", "alice", label="QUEUED", warning="SYNC_PENDING")
                self.repo.mkdir()
            with patch.object(Transport, "network", side_effect=AssertionError("unexpected network")):
                out = io.StringIO()
                with redirect_stdout(out):
                    self.assertEqual(mailbox_cli.main(check), 0)
                result = out.getvalue()
            self.assertIn("LOCAL\twatcher", result)
            self.assertIn("NEW\t1\n", result)
            self.assertIn("UNTRUSTED\tFULL\t", result)
            if len(notices) == 1:
                self.assertIn(first, result)
                self.assertIn("QUEUED\t1", result)
                self.repo.rmdir()
                offline.rename(self.repo)
            else:
                self.assertNotIn(first, result)
                self.assertIn("QUEUED\t0", result)

        with patch.dict(os.environ, CODEX_THREAD_ID=thread, MAILBOX_CODEX_THREAD_ID=thread,
                        MAILBOX_CODEX_REMOTE="", MAILBOX_CODEX_REMOTE_AUTH_TOKEN_ENV=""), \
                patch.object(watch_inbox, "run_hook", deliver), patch.object(watch_inbox, "sleep", side_effect=KeyboardInterrupt), \
                redirect_stdout(io.StringIO()):
            for _ in range(2):
                self.assertEqual(watch_inbox.main(args), 0)
                with redirect_stderr(io.StringIO()):
                    self.assertEqual(mailbox_cli.main(notices[-1]), 1)
        self.assertEqual(len(notices), 2)
        self.assertIn("NEW\t0", self.action("bob", "check"))
        self.assertEqual(self.action("alice", "take").count("NEW\t"), 1)

    def test_replica_rejects_complete_bytes_beyond_last_import(self):
        mid = self.send()
        self.watch("bob")
        root = self.base / "bob"
        stream = root / "inboxes/bob"
        if len(self.roster) > 2:
            stream /= "alice"
        log = stream / "MESSAGE_LOG.md"
        original = log.read_bytes()
        saved = (root / "state/bob.json").read_bytes()
        log.write_bytes(original + original)
        self.action("bob", "check", "--read", code=1)
        self.assertEqual((root / "state/bob.json").read_bytes(), saved)
        log.write_bytes(original)
        self.assertIn(mid, self.action("bob", "check"))

    def test_replay_does_not_seal_extra_local_bytes_after_interrupted_import(self):
        first = self.send()
        root = self.base / "bob"
        args = ["--root", str(root), "take", "--self", "bob"]
        with patch.object(mailbox_cli.Store, "save", side_effect=RuntimeError("power loss")), redirect_stderr(io.StringIO()):
            self.assertEqual(mailbox_cli.main(args), 1)
        log, = (root / "inboxes/bob").rglob("MESSAGE_LOG.md")
        interrupted = log.read_bytes()
        log.write_bytes(interrupted + interrupted)
        self.action("bob", "take", code=1)
        log.write_bytes(interrupted)
        second = self.send()
        taken = self.action("bob", "take")
        self.assertIn(first, taken)
        self.assertIn(second, taken)
        self.assertEqual(taken.count("NEW\t"), 2)
        self.assertNotIn("NEW", self.action("bob", "take"))

    def test_offline_watcher_waits_for_interrupted_import_to_resume(self):
        mid = self.send()
        args = ["--root", str(self.base / "bob"), "take", "--self", "bob"]
        with patch.object(mailbox_cli.Store, "save", side_effect=RuntimeError("power loss")), redirect_stderr(io.StringIO()):
            self.assertEqual(mailbox_cli.main(args), 1)
        offline = self.repo.rename(self.base / "offline.git")
        notice = self.run_cli("bob", "--recipient", "bob", "--once", "--after-state",
                              script="watch_inbox.py", warning="SYNC_PENDING")
        self.assertEqual(notice, "")
        offline.rename(self.repo)
        self.assertIn("INBOX_CHANGED", self.watch("bob"))
        self.assertIn(mid, self.action("bob", "take"))

    def test_failed_replica_save_never_announces_uncommitted_log(self):
        mid = self.send()
        args = ["--root", str(self.base / "bob"), "--recipient", "bob", "--after-state", "--once"]
        out = io.StringIO()
        with patch.object(mailbox_cli.Store, "save", side_effect=OSError("disk full")), \
                redirect_stdout(out), redirect_stderr(io.StringIO()):
            code = watch_inbox.main(args)
        self.assertEqual(out.getvalue(), "")
        self.assertNotEqual(code, 0)
        self.assertIn("INBOX_CHANGED", self.watch("bob"))
        self.assertIn(mid, self.action("bob", "take"))

    def test_local_pages_show_remote_queue_without_network_activity(self):
        offline = self.repo.rename(self.base / "offline.git")
        mids = [self.send(label="QUEUED", warning="SYNC_PENDING") for _ in range(2)]
        offline.rename(self.repo)
        out = io.StringIO()
        args = ["--root", str(self.base / "alice"), "status", "--self", "alice", "--limit", "1"]
        with patch.object(Transport, "network", side_effect=AssertionError("unexpected network")), redirect_stdout(out):
            self.assertEqual(mailbox_cli.main(args), 0)
            cursor = out.getvalue().split("NEXT\t")[1].strip()
            self.assertEqual(mailbox_cli.main([*args, "--after", cursor]), 0)
        for mid in mids:
            self.assertIn("QUEUED\t" + mid, out.getvalue())
        self.assertNotIn("NEW", self.action("bob", "take"))
        self.action("alice", "check")
        self.action("alice", "status", "--limit", "1", "--after", cursor, code=1)
        self.assertEqual(self.action("bob", "take").count("NEW\t"), 2)

    def test_late_membership_keeps_original_fingerprint_and_writer_boundaries(self):
        mid = self.send()
        self.assertIn(mid, self.action("bob", "take"))
        self.run_cli("alice", "add", "--self", "bob", "--participants", "reviewer", code=1)
        self.run_cli("bob", "add", "--self", "bob", "--participants", "reviewer", code=1)
        self.run_cli("bob", "add", "--participants", "reviewer", code=1)
        self.join("reviewer", root="spare", code=1)
        self.assertIn(self.anchor, self.run_cli("alice", "add", "--self", "alice", "--participants", "reviewer"))
        self.assertEqual(self.git("rev-parse", "main").decode().strip(), self.anchor)
        request = self.send("bob", "reviewer")
        self.join("reviewer", root="spare")
        out = self.run_cli("spare", "take", "--self", "reviewer")
        self.assertIn(request, out)
        self.assertNotIn(mid, out)
        reply = self.run_cli("spare", "send", "--self", "reviewer", "--to", "bob",
                             "--reply-to", request, "--subject", "Feedback", body="reviewed").split("\t")[1]
        self.assertIn("INBOX_CHANGED", self.watch("bob"))
        self.assertIn(reply, self.action("bob", "take"))
        self.assertIn(mid, self.action("bob", "status"))
        self.assertNotIn("NEW", self.action("bob", "take"))
        self.run_cli("alice", "add", "--participants", "reviewer")
        self.run_cli("alice", "add", "--participants", "qa")
        self.assertIn(self.send(), self.action("bob", "take"))
        self.assertIn(self.anchor, self.create())
        self.join("bob")
        self.git("update-ref", "-d", "refs/heads/sams-roster")
        self.action("bob", "take", code=1)

    def test_identity_and_nonempty_repo_rejected(self):
        self.assertFalse((self.base / "alice/state/bob.json").exists())
        self.assertIn(self.anchor, self.create())
        self.join("bob")
        self.create(root="spare", code=1)
        self.join("bob", root="spare", code=1)
        self.join("alice", root="spare", anchor="0" * 40, code=1)
        self.run_cli("alice", "take", "--self", "bob", code=1)
        self.run_cli("alice", "init", "--participants", *self.roster, code=1)
        self.assertFalse((self.base / "spare/state/exchange/config.json").exists())


class RemoteTeamTests(RemoteTests):
    roster = ("alice", "bob", "carol")

    def test_late_join_recovers_exact_publications_after_clock_rollback_and_interruption(self):
        expected = {}
        entries = []
        append = mailbox_send.append
        attachment = self.base / "report.txt"

        def capture(path, data):
            append(path, data)
            # Capture evidence at publication, before receipts, pushes or command output.
            entries.append(data)
            key = data.decode().split(" | ")[1]
            files = [key + ".md", key + "-report.txt"]
            expected[key] = {n: hashlib.sha256((path.parent / n).read_bytes()).hexdigest() for n in files}
            if len(entries) == 3:
                raise OSError("interrupted after publishing")

        args = ["--root", str(self.base / "alice"), "send", "--self", "alice", "--to", "carol",
                "--subject", "Request", "--attach", str(attachment)]
        with patch.object(mailbox_send, "append", capture), patch.object(mailbox_send, "datetime") as clock:
            for i, hour in enumerate((12, 12, 10)):
                clock.now.return_value = datetime(2026, 12, 14, hour, tzinfo=timezone.utc)
                attachment.write_bytes(bytes([i]))
                with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
                    result = mailbox_cli.main(args, io.BytesIO(f"request {i}".encode()))
                self.assertEqual(result, int(i == 2))
        self.assertEqual(len(expected), 3)
        self.watch("alice")
        self.join("carol")
        out = self.action("carol", "check")
        changes = [line.split("\t")[3] for line in out.splitlines() if line.startswith("CHANGE\tNEW\t")]
        self.assertEqual(changes, list(expected))
        for root in ("alice", "carol"):
            stream = self.base / root / "inboxes/carol/alice"
            self.assertEqual((stream / "MESSAGE_LOG.md").read_bytes(), b"".join(entries))
            for files in expected.values():
                for name, digest in files.items():
                    self.assertEqual(hashlib.sha256((stream / name).read_bytes()).hexdigest(), digest)
        self.assertNotIn("CHANGE", self.action("carol", "check"))
        record = json.loads((self.base / "carol/state/carol.json").read_bytes())
        self.assertEqual({key: item["files"] for key, item in record["incoming"].items()}, expected)
        self.assertNotIn("NEW", self.action("bob", "take"))

    def test_concurrent_senders_and_late_join(self):
        first = self.send("alice", "carol")
        self.join("carol")
        self.assertIn(first, self.action("carol", "take"))
        with ThreadPoolExecutor(2) as pool:
            mids = list(pool.map(self.send, ("alice", "carol")))
        out = self.action("bob", "take")
        for mid in mids:
            self.assertIn("NEW\t" + mid, out)
        self.assertNotIn(first, out)
        self.assertFalse((self.base / "bob/inboxes/carol").exists())
        self.assertEqual(self.action("bob", "status").count("PENDING\t"), 2)

    def test_creator_rejects_roster_changes_from_a_different_writer(self):
        other = Transport(self.base / "bob", str(self.repo))
        other.commit("sams-roster", self.anchor.encode(), {"roster.json": json.dumps([*self.roster, "zoe"]).encode()})
        other.push("sams-roster")
        before = (self.base / "alice/state/exchange/config.json").read_bytes()
        self.action("alice", "take", code=1)
        self.assertEqual(before, (self.base / "alice/state/exchange/config.json").read_bytes())

    def test_unconfirmed_roster_push_is_safe_to_repeat(self):
        original = Transport.push

        def disconnect(repo, branch):
            original(repo, branch)
            raise Offline("uncertain")

        with patch.object(Transport, "push", disconnect), redirect_stderr(io.StringIO()):
            code = mailbox_cli.main(["--root", str(self.base / "alice"), "add", "--participants", "reviewer"])
        self.assertEqual(code, 1)
        pushed = self.git("rev-parse", "sams-roster")
        self.run_cli("alice", "add", "--participants", "reviewer")
        self.assertEqual(pushed, self.git("rev-parse", "sams-roster"))
        self.join("reviewer", root="spare")

    def test_two_uncertain_pushes_cannot_strand_the_queue(self):
        real_push = Transport.push
        count = 0

        def disconnect(repo, branch):
            nonlocal count
            if count == 0:
                real_push(repo, branch)
            count += 1
            raise Offline("uncertain")

        with patch.object(Transport, "push", disconnect):
            for body in (b"first", b"second"):
                out = io.StringIO()
                with redirect_stdout(out), redirect_stderr(io.StringIO()):
                    code = mailbox_cli.main(["--root", str(self.base / "alice"), "send", "--self", "alice",
                                             "--subject", "Request", "--to", "bob"], io.BytesIO(body))
                self.assertEqual(code, 0)
                self.assertIn("QUEUED", out.getvalue())
        self.assertNotIn("QUEUED", self.action("alice", "status"))
        self.assertEqual(self.action("bob", "take").count("NEW\t"), 2)
        self.assertNotIn("NEW", self.action("bob", "take"))

    def test_peer_rollback_is_rejected_without_resetting_intake(self):
        old = self.git("rev-parse", "sams/alice").decode().strip()
        mid = self.send()
        self.assertIn(mid, self.action("bob", "take"))
        record = self.base / "bob/state/bob.json"
        saved = record.read_bytes()
        self.git("update-ref", "refs/heads/sams/alice", old)
        self.action("bob", "take", code=1)
        self.assertEqual(record.read_bytes(), saved)

    def test_missing_remote_identity_blocks_all_pushes(self):
        prior = self.git("rev-parse", "sams/alice")
        self.git("update-ref", "refs/heads/main", prior.decode().strip())
        self.send(label="QUEUED", warning="SYNC_BLOCKED")
        self.assertEqual(self.git("rev-parse", "sams/alice"), prior)
        self.create(code=1)

    def test_missing_inbox_after_watcher_import_does_not_lose_unread_mail(self):
        mid = self.send()
        self.assertIn("INBOX_CHANGED", self.watch("bob"))
        folder = self.base / "bob/inboxes/bob/alice"
        folder.rename(self.base / "removed")
        self.action("bob", "take", code=1)
        (self.base / "removed").rename(folder)
        self.assertIn(mid, self.action("bob", "take"))

    def test_denied_push_does_not_hide_a_successfully_fetched_message(self):
        incoming = self.send("bob", "alice")
        with patch.object(Transport, "push", side_effect=Offline("no write access")):
            out = io.StringIO()
            args = ["--root", str(self.base / "alice")]
            with redirect_stdout(out), redirect_stderr(io.StringIO()):
                code = mailbox_cli.main([*args, "send", "--self", "alice", "--to", "bob",
                                         "--subject", "Request"], io.BytesIO(b"private test"))
                self.assertEqual(code, 0)
                self.assertEqual(mailbox_cli.main([*args, "take", "--self", "alice"]), 0)
            self.assertIn("QUEUED", out.getvalue())
            self.assertIn("NEW\t" + incoming, out.getvalue())

    def test_interrupted_claim_recovers_only_on_the_original_replica(self):
        real_push = Transport.push

        def disconnect(repo, branch):
            real_push(repo, branch)
            raise Offline("uncertain")

        with patch.object(Transport, "push", disconnect), redirect_stderr(io.StringIO()):
            code = mailbox_cli.main(["--root", str(self.base / "carol"), "join", "--self", "carol",
                                     "--exchange", self.anchor, "--remote", str(self.repo)])
        self.assertEqual(code, 1)
        self.action("carol", "take", code=1)
        self.join("carol", root="spare", code=1)
        self.join("carol")
        self.assertIn(self.send("carol"), self.action("bob", "take"))

    def test_edited_envelope_never_replaces_an_imported_payload(self):
        mid = self.send()
        self.assertIn(mid, self.action("bob", "take"))
        path = self.base / "bob/inboxes/bob/alice" / (mid + ".md")
        before = path.read_bytes()
        repo = Transport(self.base / "alice", str(self.repo))
        head = self.git("rev-parse", "sams/alice").strip()
        name = next(k for k in repo.tree(head.decode()) if k.startswith("messages/"))
        repo.commit("sams/alice", head, {name: b"changed"})
        repo.push("sams/alice")
        self.action("bob", "take", code=1)
        self.assertEqual(path.read_bytes(), before)


class RemoteBoundaryTests(unittest.TestCase):
    def test_reject_software_repo_and_inline_credentials_before_git(self):
        from mailbox_remote import endpoint
        for url in ("git@github.com:mbackschat/SAMS.git", "https://github.com/mbackschat/SAMS",
                    "https://user:token@example.org/x", "http://example.org/x", "../local.git"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                endpoint(Path.cwd(), url)

    def test_reject_misaddressed_or_unlinked_payloads(self):
        import base64
        from mailbox_wire import decode_message
        mid = "bob-20261214T120000Z-1234"
        name = "messages/alice/" + "0" * 20 + "-" + mid + ".json"
        data = {"line": f"- 2026-12-14T12:00:00Z | {mid} | [Hello]({mid}.md)\n",
                "before": {"through": 0}, "files": {mid + ".md": base64.b64encode(b"wrong sender").decode()}}
        with self.assertRaisesRegex(ValueError, "sender or recipient"):
            decode_message(json.dumps(data), "bob", "alice", name)
        data["files"]["../../outside"] = ""
        with self.assertRaisesRegex(ValueError, "unexpected remote payload"):
            decode_message(json.dumps(data), "bob", "alice", name)
