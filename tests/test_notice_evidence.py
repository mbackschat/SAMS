"""Verify the path from an accepted notice back to this watcher's guarded check."""

from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
import shlex
import subprocess
import uuid
from unittest.mock import patch

import notify_codex
from mailbox_store import Store, configuration, digest
from tests.test_mailbox import Exchange
import watch_inbox


class NoticeTests(Exchange):
    def setUp(self):
        super().setUp()
        self.thread = str(uuid.uuid4())
        self.env = dict(CODEX_THREAD_ID=self.thread, MAILBOX_CODEX_THREAD_ID=self.thread)
        env = patch.dict(os.environ, self.env, clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.folder = self.root / "state/b"
        self.generation = uuid.uuid4().hex
        store = Store(self.root, "b", configuration(self.root))
        self.record = dict(exchange=store.exchange_id, recipient="b", pid=os.getpid(), mode="codex",
                           session=watch_inbox.session_key(store, "codex"), generation=self.generation)

    def watcher(self):
        return watch_inbox.locked_record(self.folder / "watcher.json", self.record)

    def status(self, *args):
        return json.loads(self.action("status", "--watcher", *args))

    def test_only_exact_local_queue_receipt_and_resume_warning_keep_the_guard(self):
        self.record["sessionGuard"] = os.getpid()
        self.action("send", "--subject", "request", "--to", "b", who="a", body=b"payload")
        proof = f"Queued message {uuid.uuid4()} for thread {self.thread}.\n"
        warning = (f"Warning: message was queued, but could not resume thread {self.thread}: "
                   "start a local daemon or specify a server with --remote\n")
        args = ["--exchange-id", self.record["exchange"], "--if-watcher", self.generation,
                str(self.log), str(self.log.stat().st_size)]

        def result(code=0, out=proof, err=warning):
            output = io.StringIO()
            diagnostics = io.StringIO()
            response = subprocess.CompletedProcess([], code, out, err)
            with patch.object(subprocess, "run", return_value=response) as queue, \
                    redirect_stdout(output), redirect_stderr(diagnostics):
                adapter_code = notify_codex.main(args)
            queue.assert_called_once()
            if adapter_code:
                self.assertIn(err.strip(), diagnostics.getvalue())
            return adapter_code, output.getvalue()

        self.assertEqual(result()[0], 1)
        with self.watcher():
            other = str(uuid.uuid4())
            for error in (dict(code=1), dict(out=""), dict(out=proof.replace(self.thread, other)),
                          dict(err=warning.replace(self.thread, other)), dict(err=warning + "another warning\n"),
                          dict(out=proof + "Warning\n"), dict(err="Warning: resume failed")):
                with self.subTest(error=error):
                    self.assertEqual(result(**error)[0], 1)
            with patch.dict(os.environ, MAILBOX_CODEX_REMOTE="unix:///tmp/example.sock"):
                self.assertEqual(result()[0], 1)
            with patch.dict(os.environ, CODEX_THREAD_ID=other):
                self.assertEqual(result()[0], 1)
            self.assertNotIn("wakeEvidence", self.status())
            code, output = result()
            self.assertEqual(code, 0)
            self.assertIn("CODEX_QUEUE_RESUME_UNCONFIRMED", output)
            self.assertNotIn("RETURNED_OK", output)
            sent = self.status()["wakeEvidence"]
            self.assertEqual((sent["route"], sent["stage"], sent["resume"]), ("queue", "submitted", "unconfirmed"))
            with patch.object(watch_inbox, "owner_alive", return_value=False):
                self.assertEqual(result()[0], 1)

    def test_dead_supervisor_invalidates_a_guarded_check_before_intake(self):
        for kind in ("sessionGuard", "supervisorPid"):
            with self.subTest(parent=kind):
                self.record[kind] = os.getpid()
                with self.watcher():
                    token = self.dispatch()
                    before = self.record_bytes()
                    with patch.object(watch_inbox, "owner_alive", return_value=False):
                        self.assertTrue(self.status()["supervisorStopped"])
                        self.action("check", "--read", "--if-watcher", token, code=1)
                        self.assertIn("supervisor", self.err.lower())
                    self.assertEqual(self.record_bytes(), before)
                    self.assertEqual(self.status()["wakeEvidence"]["stage"], "submitted")
                del self.record[kind]

    def record_bytes(self):
        return (self.root / "state/b.json").read_bytes(), self.receipts.read_bytes()

    def dispatch(self, *, before_reply=None, error=False):
        self.action("send", "--subject", "PRIVATE SUBJECT", "--to", "b", who="a", body=b"PRIVATE TEXT")
        notices = []

        def queue(args, **kwargs):
            notice = args[args.index("--message") + 1]
            self.assertNotIn("PRIVATE", notice)
            command = shlex.split(notice.splitlines()[-1])
            notices.append(command[-1])
            if before_reply:
                before_reply(command[-1])
            return subprocess.CompletedProcess(args, int(error), "", "")

        with patch.object(subprocess, "run", side_effect=queue) as invoke, redirect_stdout(io.StringIO()):
            code = notify_codex.main(["--exchange-id", self.record["exchange"], "--if-watcher", self.generation,
                                      str(self.log), str(self.log.stat().st_size)])
        self.assertEqual(code, int(error))
        invoke.assert_called_once()
        return notices[0]

    def test_only_a_matching_return_proves_a_check_and_never_grants_new_authority(self):
        with self.watcher():
            token = self.dispatch()
            sent = self.status()["wakeEvidence"]
            self.assertEqual((sent["stage"], sent["route"]), ("submitted", "queue"))
            self.assertTrue(token.startswith(self.generation + "."))
            self.assertEqual(digest(token.split(".")[1].encode())[:12], sent["id"])
            with patch.dict(os.environ, CODEX_THREAD_ID=str(uuid.uuid4())):
                self.action("check", "--if-watcher", token, code=1)
            self.action("check", "--if-watcher", token + "a", code=1)
            self.assertEqual(self.status()["wakeEvidence"], sent)
            result = self.action("check", "--if-watcher", token, "--read")
            self.assertIn("NEW\t1\nPENDING\t1", result)
            checked = self.status()["wakeEvidence"]
            self.assertEqual((checked["new"], checked["stage"]), (1, "verified"))
            self.assertIn("checkedAt", checked)
            self.assertIn("NEW\t0", self.action("check", "--if-watcher", token))
            self.assertEqual(self.status()["wakeEvidence"], checked)
        self.assertEqual(self.status(), {"state": "stopped"})
        self.record["generation"] = uuid.uuid4().hex
        with self.watcher():
            self.action("check", "--if-watcher", token, code=1)
            self.assertNotIn("wakeEvidence", self.status())

    def test_early_return_late_queue_and_history_are_bounded_and_generation_scoped(self):
        with self.watcher():
            self.dispatch(before_reply=lambda token: self.action("check", "--if-watcher", token))
            self.assertEqual(self.status()["wakeEvidence"]["stage"], "verified")
            late = self.dispatch()
            self.assertIn("NEW\t1", self.action("check"))
            latest = self.dispatch()
            self.assertIn("NEW\t1", self.action("check", "--if-watcher", latest))
            self.assertIn("NEW\t0", self.action("check", "--if-watcher", late))
            history = self.status("--notices")["notices"]
            self.assertEqual([row["new"] for row in history], [1, 0, 1])
            self.assertEqual(history[1]["stage"], "empty")
            self.assertEqual(self.status()["wakeEvidence"], history[0])
            for _ in range(5):
                self.action("check", "--if-watcher", self.dispatch())
            self.assertEqual(len(self.status("--notices")["notices"]), 4)
            self.assertNotIn("PRIVATE", json.dumps(self.status("--notices")))

    def test_repair_after_start_updates_status_on_successful_active_and_idle_lookups(self):
        from mailbox_notices import new_guard, remember
        self.record["queueOnlyReason"] = "websockets-import"
        with self.watcher():
            self.assertEqual(self.status()["delivery"], "idle-only")
            for reason, expected in (("turn-completed", None), ("websockets-integrity", "websockets-integrity"),
                                     (None, None), ("preflight-FileNotFoundError", "daemon-unavailable"),
                                     ("steer-rejected:-32601", "steer-rejected"), ("no-turn", None)):
                with self.subTest(reason=reason):
                    route = "queue" if reason else "active"
                    remember(self.folder, new_guard(self.folder, self.generation), route=route, reason=reason)
                    status = self.status()
                    self.assertEqual(status["delivery"], "idle-only" if expected else "active-and-idle")
                    self.assertEqual(status.get("queueOnlyReason"), expected)
                    self.assertEqual(status.get("activeTurn", False), expected is None)
                    self.assertEqual(status["wakeEvidence"]["stage"], "submitted")

    def test_pre_upgrade_codex_alert_still_requires_its_original_thread(self):
        with self.watcher():
            self.dispatch()
            with patch.dict(os.environ, CODEX_THREAD_ID=str(uuid.uuid4())):
                self.action("check", "--if-watcher", self.generation, code=1)
                self.assertIn("owning Codex thread", self.err)
            self.assertIn("NEW\t1", self.action("check", "--if-watcher", self.generation))
            self.assertEqual(self.status()["wakeEvidence"]["stage"], "submitted")

    def test_uncertain_submission_and_diagnostics_failure_never_resubmit(self):
        with self.watcher():
            self.dispatch(error=True)
            self.assertNotIn("wakeEvidence", self.status())
            (self.folder / "notice-sent.json").mkdir()
            token = self.dispatch()
            self.assertIn("NEW\t2", self.action("check", "--if-watcher", token))
            self.assertNotIn("wakeEvidence", self.status())

    def test_notice_reports_new_blockage_without_counting_earlier_problems(self):
        with self.watcher():
            token = self.dispatch()
            mid = self.log.read_bytes().split(b" | ")[1].decode()
            (self.log.parent / (mid + ".md")).unlink()
            self.assertIn("CHANGE\tBLOCKED", self.action("check", "--if-watcher", token))
            blocked = self.status()["wakeEvidence"]
            self.assertEqual((blocked["stage"], blocked["new"], blocked["blocked"]), ("blocked", 0, 1))
            late = self.dispatch()
            self.action("check")
            self.assertIn("BLOCKED\t1", self.action("check", "--if-watcher", late))
            self.assertEqual(self.status()["wakeEvidence"]["stage"], "empty")

    def test_conflict_in_one_batch_cannot_verify_a_notice(self):
        with self.watcher():
            token = self.dispatch()
            line = self.log.read_bytes()
            self.log.write_bytes(line + line.replace(b"PRIVATE SUBJECT", b"conflict"))
            output = self.action("check", "--read", "--if-watcher", token)
            self.assertIn("BLOCKED\t1", output)
            self.assertNotIn("PRIVATE", output)
            self.assertEqual(self.status()["wakeEvidence"]["stage"], "blocked")

    def test_notice_counts_faults_beyond_the_visible_preview(self):
        with self.watcher():
            for _ in range(10):
                token = self.dispatch()
            with self.log.open("ab") as stream:
                stream.write(b"- malformed entry\n- another\n")
            self.assertIn("MORE\t2", self.action("check", "--if-watcher", token))
            latest = self.status()["wakeEvidence"]
            self.assertEqual((latest["stage"], latest["new"], latest["blocked"]), ("blocked", 10, 2))
            self.assertNotIn("PRIVATE", json.dumps(latest))

    def test_return_order_and_duplicates_cannot_displace_a_newer_result(self):
        with self.watcher():
            guards = [self.dispatch() for _ in range(7)]
            self.assertIn("NEW\t7", self.action("check", "--if-watcher", guards[-1]))
            expected = self.status()["wakeEvidence"]
            for guard in reversed(guards):
                self.assertIn("NEW\t0", self.action("check", "--if-watcher", guard))
            self.assertEqual(self.status()["wakeEvidence"], expected)
            self.action("check", "--if-watcher", guards[-1])
            self.assertEqual(self.status()["wakeEvidence"], expected)

            def early_check(guard):
                self.assertIn("NEW\t1", self.action("check", "--if-watcher", guard))
                for stale in guards:
                    self.action("check", "--if-watcher", stale)
                self.assertEqual(self.status()["wakeEvidence"], expected)
                self.assertEqual([r["new"] for r in self.status("--notices")["notices"]], [7, 0, 0, 0])

            self.dispatch(before_reply=early_check)
            self.assertEqual([r["new"] for r in self.status("--notices")["notices"]], [1, 7, 0, 0])

    def test_bad_counter_never_breaks_the_next_guarded_check(self):
        with self.watcher():
            self.dispatch()
            sent = self.folder / "notice-sent.json"
            record = json.loads(sent.read_bytes())
            record["rows"][0]["number"] = 2**32 - 1
            sent.write_text(json.dumps(record))
            self.assertIn("NEW\t2", self.action("check", "--if-watcher", self.dispatch()))
            self.assertEqual(self.status()["wakeEvidence"]["stage"], "verified")

    def test_notice_history_remains_current_after_counter_rollover(self):
        with self.watcher():
            self.dispatch()
            sent = self.folder / "notice-sent.json"
            record = json.loads(sent.read_bytes())
            record["rows"][0]["number"] = 2**32 - 7
            sent.write_text(json.dumps(record))
            for _ in range(6):
                last = self.dispatch()
                self.action("check", "--if-watcher", last)
            for _ in range(6):
                guard = self.dispatch()
                self.action("check", "--if-watcher", guard)
                self.action("check", "--if-watcher", last)
                latest = self.status()["wakeEvidence"]
                self.assertEqual(latest["id"], digest(guard.split(".")[1].encode())[:12])
                self.assertEqual(latest["stage"], "verified")
