"""Guard the opt-in local watcher without invoking models or the real user daemon."""

from contextlib import redirect_stderr
import io
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import unittest
import uuid
from unittest.mock import MagicMock, patch

import codex_watch
import notify_codex
import watch_inbox
from test_mailbox import Exchange


class GuardTests(Exchange):
    def test_check_during_turn_lookup_suppresses_steer_and_idle_fallback(self):
        for status in ("inProgress", "completed"):
            with self.subTest(status=status):
                self.action("send", "--subject", status, "--to", "b", who="a", body=b"payload")
                job = MagicMock()
                job.poll.return_value = None
                client = MagicMock()
                def receive(timeout):
                    request = json.loads(client.send.call_args.args[0])
                    if request["id"] == 2:
                        self.action("take")
                        turn = dict(id="current", status=status, itemsView="notLoaded")
                        return json.dumps(dict(id=2, result=dict(data=[turn])))
                    return json.dumps(dict(id=request["id"], result=dict(turnId="current")))
                client.recv.side_effect = receive
                env = dict(self.env, MAILBOX_CODEX_THREAD_ID=self.thread)
                with patch.dict(os.environ, env, clear=True), patch.object(codex_watch, "connect_local", return_value=client), \
                        patch.object(notify_codex.subprocess, "run") as queue:
                    queue.return_value = subprocess.CompletedProcess([], 0, "queued", "")
                    codex_watch.dispatch(self.store, {"a": self.log.stat().st_size}, job)
                self.assertNotIn("turn/steer", str(client.send.call_args_list))
                queue.assert_not_called()

    def test_manual_check_after_scan_before_queue_verifies_the_processed_prefix(self):
        self.action("send", "--subject", "ping", "--to", "b", who="a", body=b"payload")
        env = dict(self.env, MAILBOX_CODEX_THREAD_ID=self.thread)
        command = ["--root", str(self.root), "--recipient", "b", "--after-state", "--once",
                   "--notify", str(Path(notify_codex.__file__))]
        def delayed_hook(hook, *args):
            self.action("take")
            with patch.object(notify_codex.subprocess, "run") as queue:
                queue.return_value = subprocess.CompletedProcess([], 0, "queued", "")
                if isinstance(hook, str):
                    hook = [hook]
                self.assertEqual(notify_codex.main([*hook[1:], *args]), 0)
                queue.assert_not_called()
                self.log.write_bytes(b"!" + self.log.read_bytes()[1:])
                self.assertEqual(notify_codex.main([*hook[1:], *args]), 1)
                queue.assert_not_called()
        with patch.dict(os.environ, env, clear=True), patch.object(watch_inbox, "run_hook", side_effect=delayed_hook):
            self.assertEqual(watch_inbox.main(command), 0)

    def setUp(self):
        super().setUp()
        self.thread = str(uuid.uuid4())
        self.store = codex_watch.local_store(self.root, "b")
        self.env = dict(CODEX_THREAD_ID=self.thread, HOME=str(self.root), PATH=os.environ["PATH"])
        with patch.dict(os.environ, self.env, clear=True):
            self.label = codex_watch.label(self.store)

    def test_scoped_to_thread_and_folder(self):
        with patch.dict(os.environ, self.env, clear=True):
            self.assertEqual(self.label, codex_watch.label(self.store))
            self.assertNotIn(self.thread, self.label)
            os.environ["CODEX_THREAD_ID"] = str(uuid.uuid4())
            self.assertNotEqual(self.label, codex_watch.label(self.store))
            os.environ["CODEX_THREAD_ID"] = ""
            with self.assertRaises(ValueError):
                codex_watch.label(self.store)

    def test_preview_choice_changes_only_the_guarded_command(self):
        self.action("send", "--subject", "test", "--to", "b", who="a", body=b"private" * 180)
        job = MagicMock()
        job.poll.return_value = None
        generation = uuid.uuid4().hex
        env = dict(self.env, MAILBOX_CODEX_THREAD_ID=self.thread)
        with patch.dict(os.environ, env, clear=True), patch.object(codex_watch, "connect_local"), \
                patch("notify_codex.steer", return_value=None) as steer:
            for size, expected in ((None, []), (2048, ["2048"]), (1024, ["1024"])):
                with self.subTest(size=size):
                    codex_watch.dispatch(self.store, {"a": self.log.stat().st_size}, job, generation,
                                         preview_bytes=size)
                    notice = steer.call_args.args[1]
                    self.assertNotIn("privateprivate", notice)
                    self.assertEqual(shlex.split(notice.splitlines()[-1]),
                                     ["python3", str(self.root / "scripts/mailbox.py"), "--root", str(self.root),
                                      "check", "--self", "b", "--read", *expected, "--if-watcher", generation])
        self.assertIn("NEW\t1", self.action("check"))

    def test_preview_size_rejected_before_launch_or_stop(self):
        for action, size in (("start", "2049"), ("start", "0"), ("stop", "2048")):
            with self.subTest(action=action, size=size), redirect_stderr(io.StringIO()), \
                    patch.object(sys, "argv", ["codex_watch.py", action, "--self", "b", "--preview-bytes", size]), \
                    patch.object(codex_watch, "local_store") as store, self.assertRaises(SystemExit) as error:
                codex_watch.main()
            self.assertEqual(error.exception.code, 2)
            store.assert_not_called()

    def test_health_checks_do_not_invoke_the_adapter(self):
        message = "import json; print(json.dumps(dict(event='heartbeat')),flush=True)"
        with patch.object(codex_watch, "dispatch", side_effect=AssertionError):
            for source, expected in ((message, 0), ("import time; time.sleep(10)", 1),
                                     ("import time; print('{',end='',flush=True); time.sleep(1)", 1)):
                with self.subTest(source=source):
                    result = codex_watch.supervise(self.store, [sys.executable, "-c", source], timeout=0.5)
                    self.assertEqual(result, expected)

    def test_restart_once_after_clean_idle_crash_but_never_retry_uncertain_work(self):
        starts = self.root / "starts"
        for phase, attempts in (("ready", 2), ("arrival", 1)):
            with self.subTest(phase=phase), patch.object(codex_watch, "dispatch"):
                starts.write_text("")
                source = f"""import os, signal, json
with open({str(starts)!r},'a') as log:
    log.write('1')
print(json.dumps(dict(event='{phase}', counts={{"a": 12}})), flush=True)
if '{phase}'=='arrival': input()
os.kill(os.getpid(),signal.SIGKILL)
"""
                self.assertEqual(codex_watch.supervise(self.store, [sys.executable, "-c", source]), 1)
                self.assertEqual(len(starts.read_text()), attempts)

    def test_unavailable_daemon_does_not_consume_or_queue_arrivals(self):
        self.action("send", "--subject", "test", "--to", "b", who="a", body=b"payload")
        with patch.object(codex_watch, "connect_local", side_effect=[FileNotFoundError(), MagicMock()]), \
                patch.object(codex_watch, "sleep") as pause, patch.object(codex_watch, "notify") as call:
            call.return_value = 0
            job = MagicMock()
            job.poll.return_value = None
            codex_watch.dispatch(self.store, {"a": self.log.stat().st_size}, job)
            pause.assert_called_once()
            job.stdin.write.assert_called_once_with(b"waiting\n")
            call.assert_called_once()
        self.assertIn("NEW\t1", self.action("check"))

    def test_manual_intake_while_daemon_restarts_suppresses_stale_prompt(self):
        self.action("send", "--subject", "test", "--to", "b", who="a", body=b"payload")
        counts = {"a": self.log.stat().st_size}
        self.action("take")
        job = MagicMock()
        job.poll.return_value = None
        with patch.object(codex_watch, "connect_local"), patch.object(codex_watch, "notify") as deliver:
            deliver.return_value = 0
            codex_watch.dispatch(self.store, counts, job)
            deliver.assert_not_called()

    def test_only_transient_preflight_failures_can_retry(self):
        self.action("send", "--subject", "test", "--to", "b", who="a", body=b"payload")
        counts = {"a": self.log.stat().st_size}
        job = MagicMock()
        job.poll.return_value = None
        with patch.object(codex_watch, "connect_local") as connect, patch.object(codex_watch, "sleep"), \
                patch.object(codex_watch, "notify", return_value=1) as submit:
            connect.side_effect = [ConnectionResetError(), TimeoutError(), MagicMock()]
            with self.assertRaisesRegex(ValueError, "Inspect the target"):
                codex_watch.dispatch(self.store, counts, job)
            self.assertEqual(connect.call_count, 3)
            submit.assert_called_once()
            connect.side_effect = ValueError("invalid alias")
            with self.assertRaisesRegex(ValueError, "invalid alias"):
                codex_watch.dispatch(self.store, counts, job)
            submit.assert_called_once()

    def test_launch_job_cannot_repeat_an_uncertain_submission(self):
        config = codex_watch.job_config("dev.sams.test", ["python3"], self.root / "job.log")
        self.assertIs(config["RunAtLoad"], True)
        self.assertIs(config["KeepAlive"], False)

    def test_pipe_watcher_uses_standard_scheduling_without_xpc_transactions(self):
        config = codex_watch.job_config("dev.sams.test", ["python3"], self.root / "job.log")
        self.assertEqual(config.get("ProcessType", "Standard"), "Standard")

    def test_delivery_timeout_is_never_treated_as_a_missed_heartbeat(self):
        source = """import json
print(json.dumps(dict(event="arrival", counts={"a":12})), flush=True)
input()
"""
        with patch.object(codex_watch, "dispatch", side_effect=TimeoutError("delivery uncertain")) as submit:
            with self.assertRaisesRegex(TimeoutError, "delivery uncertain"):
                codex_watch.supervise(self.store, [sys.executable, "-c", source])
            submit.assert_called_once()

    def test_stall_log_distinguishes_startup_from_missed_scans(self):
        log = io.StringIO()
        with redirect_stderr(log), patch.object(codex_watch, "events") as events:
            def delayed_scan():
                yield {"event": "ready", "generation": "initial"}
                raise codex_watch.WatcherStalled()

            events.side_effect = [delayed_scan(), codex_watch.WatcherStalled()]
            self.assertEqual(codex_watch.supervise(self.store, [sys.executable, "-c", "import time; time.sleep(5)"]), 1)
        stalls = [line for line in log.getvalue().splitlines() if "Watcher stalled" in line]
        self.assertEqual(len(stalls), 2)
        for line, phase in zip(stalls, ("scan", "startup")):
            self.assertRegex(line, r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ Watcher stalled pid=\d+ "
                                   rf"phase={phase} timeout=10s$")

    def test_start_requires_verified_ready_and_unloads_an_unconfirmed_job(self):
        running = dict(state="running", supervised=True, owner="match")
        with patch.object(codex_watch, "watcher_status", return_value=running) as status, \
                patch.object(codex_watch, "sleep"), patch.object(codex_watch, "unload") as unload:
            ready = self.root / "ready"
            ready.touch()
            with self.assertRaises(RuntimeError):
                codex_watch.confirm(self.store, self.label, ready, timeout=0)
            unload.assert_called_once_with(self.label)
            generation = uuid.uuid4().hex
            ready.write_text(generation)
            self.assertEqual(codex_watch.confirm(self.store, self.label, ready), running)
            status.assert_called_once_with(self.store, generation=generation)
            unload.assert_called_once()

    def test_stop_previous_can_target_only_the_same_exchange_and_known_thread(self):
        with patch.dict(os.environ, dict(self.env, CODEX_THREAD_ID=str(uuid.uuid4())), clear=True):
            self.assertEqual(codex_watch.label(self.store, self.thread), self.label)
            with self.assertRaises(ValueError):
                codex_watch.label(self.store, "unknown")
