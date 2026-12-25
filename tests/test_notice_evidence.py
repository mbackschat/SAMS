"""Verify the path from an accepted notice back to this watcher's guarded check."""

from contextlib import redirect_stdout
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

    def test_uncertain_submission_and_diagnostics_failure_never_resubmit(self):
        with self.watcher():
            self.dispatch(error=True)
            self.assertNotIn("wakeEvidence", self.status())
            (self.folder / "notice-sent.json").mkdir()
            token = self.dispatch()
            self.assertIn("NEW\t2", self.action("check", "--if-watcher", token))
            self.assertNotIn("wakeEvidence", self.status())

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
