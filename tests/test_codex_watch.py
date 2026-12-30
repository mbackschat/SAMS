"""Guard the opt-in local watcher without invoking models or the real user daemon."""

from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
import plistlib
import select
import signal
from pathlib import Path
import shlex
import subprocess
import sys
import time
import unittest
import uuid
from unittest.mock import MagicMock, patch

import codex_watch
import notify_codex
import watch_inbox
from tests.test_mailbox import Exchange
from tests.python_tools import NO_CLIENT, bare_path


class GuardTests(Exchange):
    def scan_sequence(self, steps):
        thread = dict(self.env, MAILBOX_CODEX_THREAD_ID=self.thread)
        command = ["--root", str(self.root), "--recipient", "b", "--after-state",
                   "--notice-json", "--runtime", "codex", "--guard-protocol", str(watch_inbox.PATH_MAINTENANCE_PROTOCOL)]
        self.batches = []
        with patch.dict(os.environ, thread, clear=True), patch.object(watch_inbox, "monotonic") as clock, \
                patch.object(watch_inbox, "stream_notice", side_effect=self.batches.append), \
                patch.object(watch_inbox, "owner_alive") as alive, patch.object(watch_inbox, "wait_for_change"):
            def scans():
                for now in steps():
                    clock.return_value = now
                    yield True
                yield False
            alive.side_effect = scans()
            self.assertEqual(watch_inbox.main(command), 0)

    def publish(self):
        self.action("send", "--subject", "Request", "--to", "b", who="a", body=b"payload")
        return {"a": self.log.stat().st_size}

    def test_one_wake_covers_later_scans_until_intake_then_rearms_immediately(self):
        def steps():
            first = self.publish()
            yield 0
            self.assertEqual(self.batches, [first])
            self.publish()
            yield 2
            self.publish()
            yield 4
            self.assertEqual(self.batches, [first])
            self.assertIn("NEW\t3", self.action("check"))
            yield 6
            self.assertEqual(self.batches, [first])
            following = self.publish()
            yield 7
            self.assertEqual(self.batches, [first, following])
        self.scan_sequence(steps)

    def test_partial_intake_releases_followup_without_another_arrival(self):
        def steps():
            first = self.publish()
            yield 0
            original = self.record.read_bytes()
            self.action("take")
            partial = self.record.read_bytes()
            self.record.write_bytes(original)
            second = self.publish()
            yield 1
            self.assertEqual(self.batches, [first])
            # A check that began before the second send commits after its detection.
            self.record.write_bytes(partial)
            yield 2
            self.assertEqual(self.batches, [first, second])
            self.assertIn("NEW\t1", self.action("check"))
        self.scan_sequence(steps)

    def test_missing_intake_bounds_wait_for_later_messages_without_retrying_first(self):
        def steps():
            first = self.publish()
            yield 0
            yield 60
            self.assertEqual(self.batches, [first])
            self.publish()
            yield 61
            last = self.publish()
            yield 90
            self.assertEqual(self.batches, [first])
            yield 91
            yield 180
            self.assertEqual(self.batches, [first, last])
            self.assertIn("NEW\t3", self.action("check"))
        self.scan_sequence(steps)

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
                self.assertEqual(hook[:3], ["python3", "-ISB", str(Path(notify_codex.__file__).resolve())])
                self.assertEqual(notify_codex.main([*hook[3:], *args]), 0)
                queue.assert_not_called()
                self.log.write_bytes(b"!" + self.log.read_bytes()[1:])
                self.assertEqual(notify_codex.main([*hook[3:], *args]), 1)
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

    def test_session_keeps_monitoring_after_idle_crash_but_respects_stop(self):
        fake = self.root / "codex"
        fake.write_text('#!/bin/sh\nif [ "$2" = "--help" ]; then echo --resume; else printf "%s\\n" "$@" >> "$HOME/queued"; fi\n')
        fake.chmod(0o755)
        env = dict(self.env, PATH=bare_path(self.root),
                   MAILBOX_CODEX_REMOTE="unix:///stale", MAILBOX_CODEX_THREAD_ID=str(uuid.uuid4()))
        scripts = Path(codex_watch.__file__).parent
        guide = (scripts.parent / "docs/runtimes/QUICKSTART.md").read_text()
        example = guide.split("### Codex\n")[1].split("```sh\n")[1].split("\n```")[0]
        self.assertEqual(shlex.split(example), ["python3", "-IB", "scripts/mailbox.py", "start", "--self", "$SELF_ID"])
        command = ["python3", "-IB", scripts / "mailbox.py", "--root", self.root, "start", "--self", "b"]
        with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, bufsize=0) as job:
            def line():
                self.assertTrue(select.select([job.stdout], [], [], 10)[0], "session timed out")
                return job.stdout.readline().decode().strip()

            def running(*, startup=False):
                if startup:
                    self.assertEqual([line() for _ in range(6)], [
                        "NEW\t0", "PENDING\t0", "BLOCKED\t0", "OUTGOING\t0", "QUEUED\t0", "UNCONFIRMED\t0"])
                result = line()
                self.assertTrue(result.startswith("MONITORING\t"), result)
                status = json.loads(result.split("\t")[1])
                if startup:
                    self.assertEqual(status.pop("stateWrite"), "ok")
                with patch.dict(os.environ, self.env, clear=True):
                    self.assertEqual(status, json.loads(self.action("status", "--watcher")))
                self.assertEqual(status["owner"], "match")
                self.assertEqual(status["sessionGuard"], job.pid)
                self.assertEqual(status["queueOnlyReason"], NO_CLIENT)
                self.assertEqual(status["delivery"], "idle-only")
                self.assertNotIn("activeTurn", status)
                return status["pid"]

            try:
                first = running(startup=True)
                os.kill(first, signal.SIGKILL)
                self.assertNotEqual(first, running())
                for i in range(2):
                    self.action("send", "--subject", str(i), "--to", "b", who="a", body=b"private message")
                    self.assertIn("CODEX_QUEUE_RETURNED_OK", line())
                    self.assertIn("NEW\t1", self.action("check"))
                queue = (self.root / "queued").read_text()
                self.assertEqual(queue.count(self.thread), 2)
                self.assertNotIn("private message", queue)
                self.assertNotIn("--remote", queue)
                job.send_signal(signal.SIGINT)
                self.assertEqual(job.wait(timeout=5), 0)
                self.assertEqual(job.stderr.read().count(b"Notices wait until idle."), 1)
                self.assertEqual(json.loads(self.action("status", "--watcher")), {"state": "stopped"})
            finally:
                if job.poll() is None:
                    job.terminate()

    def test_explicit_queue_and_active_delivery_do_not_print_fallback_guidance(self):
        scripts = Path(codex_watch.__file__).parent
        for preference, expected in ((True, "queue-only"), (False, "active")):
            with self.subTest(preference=preference), redirect_stderr(io.StringIO()) as stderr, \
                    patch.object(codex_watch, "environment_issue", return_value=None) as probe, \
                    patch.object(codex_watch, "supervise", return_value=0) as supervise:
                self.assertEqual(codex_watch.session(self.root, "b", scripts, preference), 0)
                self.assertEqual(supervise.call_args.args[1][-2:], ["--session-wake", expected])
                self.assertEqual(probe.call_count, int(not preference))
                self.assertEqual(stderr.getvalue(), "")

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
                    check = shlex.split(notice.splitlines()[-1])
                    self.assertRegex(check[-1], "^" + generation + r"\.[0-9a-f]{16}$")
                    self.assertEqual(check[:-1],
                                     ["python3", str(self.root / "scripts/mailbox.py"), "--root", str(self.root),
                                      "check", "--self", "b", "--describe", "--read", *expected, "--if-watcher"])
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

    def test_long_sessions_can_recover_independent_idle_crashes(self):
        starts = self.root / "starts"
        source = f"""import os, signal
with open({str(starts)!r},'a') as log:
    log.write('1')
if os.stat({str(starts)!r}).st_size < 3: os.kill(os.getpid(),signal.SIGKILL)
"""
        with patch.object(codex_watch, "monotonic", side_effect=[100, 200]):
            with patch.object(codex_watch, "events", return_value=()):
                self.assertEqual(codex_watch.supervise(self.store, [sys.executable, "-c", source],
                                                        session_hook=["unused"]), 0)
        self.assertEqual(starts.read_text(), "111")

    def test_lost_session_parent_stops_before_notifying(self):
        source = """import json, time
print(json.dumps(dict(event="arrival", counts={"a":12})), flush=True)
time.sleep(10)"""
        with patch.object(codex_watch.os, "getppid", side_effect=[100, 101]), \
                patch.object(codex_watch, "submit") as call:
            result = codex_watch.supervise(self.store, [sys.executable, "-c", source], session_hook=["unused"])
        self.assertEqual(result, 0)
        call.assert_not_called()

    def test_interruption_during_queue_cannot_report_clean_session_shutdown(self):
        marker = self.root / "late"
        child = "import time, pathlib; time.sleep(.6); pathlib.Path('late').touch()"
        hook = f"""import os, subprocess, sys
os.chdir({str(self.root)!r})
subprocess.run([sys.executable, "-c", {child!r}])"""
        with self.assertRaisesRegex(ValueError, "uncertain"):
            codex_watch.submit([sys.executable, "-c", hook], timeout=0.25)
        time.sleep(.8)
        self.assertFalse(marker.exists())

    def test_adapter_cannot_announce_success_before_a_clean_exit(self):
        source = "print('accepted', flush=True); raise SystemExit(1)"
        with self.assertRaises(subprocess.CalledProcessError) as failure:
            subprocess.check_output([sys.executable, "-B", "-c",
                                     f"import codex_watch, sys; codex_watch.submit([sys.executable, '-c', {source!r}])"],
                                    cwd=Path(codex_watch.__file__).parent, stderr=subprocess.DEVNULL)
        self.assertEqual(failure.exception.output, b"")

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

    def test_pause_while_daemon_recovers_ends_wait_and_preserves_unread_work(self):
        counts = self.publish()
        job = MagicMock()
        job.poll.return_value = None
        marker = self.store.directory / "paused.json"
        for stage in ("waiting", "connected"):
            def connect():
                if stage == "waiting" and not marker.exists():
                    raise FileNotFoundError()
                marker.touch()
                return MagicMock()
            with self.subTest(stage=stage), patch.object(codex_watch, "connect_local", side_effect=connect) as attempt, \
                    patch.object(codex_watch, "sleep", side_effect=lambda delay: marker.touch()), \
                    patch.object(codex_watch, "notify", return_value=0) as deliver:
                codex_watch.dispatch(self.store, counts, job)
                attempt.assert_called_once()
                deliver.assert_not_called()
            marker.unlink(missing_ok=True)
        self.assertIn("NEW\t1", self.action("check"))

    def test_pause_between_daemon_lookup_and_submission_skips_both_delivery_routes(self):
        counts = self.publish()
        env = dict(self.env, MAILBOX_CODEX_THREAD_ID=self.thread)
        marker = self.store.directory / "paused.json"
        def lookup(*args, **kwargs):
            marker.touch()
            return "turn-completed"
        with patch.dict(os.environ, env, clear=True), patch.object(notify_codex, "steer", side_effect=lookup), \
                patch.object(subprocess, "run") as queue:
            result = notify_codex.main(["--active", *codex_watch.notice_arguments(self.store, counts, None)])
            queue.assert_not_called()
            self.assertEqual(result, 0)
        marker.unlink()
        self.assertIn("NEW\t1", self.action("check"))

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

    def test_broken_output_during_startup_cannot_skip_scanner_cleanup(self):
        def disconnected():
            yield dict(event="ready", generation="guard", startup="NEW\t0\n")
            raise RuntimeError("disconnected")

        with patch.object(codex_watch, "launch_process") as launch, \
                patch.object(codex_watch, "events", return_value=disconnected()), \
                patch("builtins.print", side_effect=BrokenPipeError):
            job = launch.return_value.__enter__.return_value
            job.poll.return_value = None
            with self.assertRaises((BrokenPipeError, RuntimeError)):
                codex_watch.supervise(self.store, ["watcher"], session_hook=["hook"], startup="approved")
            job.terminate.assert_called_once()
            job.wait.assert_called_once()

    def test_start_requires_verified_ready(self):
        running = dict(state="running", supervised=True, owner="match")
        with patch.object(codex_watch, "watcher_status", return_value=running) as status, \
                patch.object(codex_watch, "sleep"), patch.object(codex_watch, "unload") as unload:
            ready = self.root / "ready"
            ready.touch()
            with self.assertRaises(RuntimeError):
                codex_watch.confirm(self.store, self.label, ready, timeout=0)
            unload.assert_not_called()
            generation = uuid.uuid4().hex
            ready.write_text(generation)
            self.assertEqual(codex_watch.confirm(self.store, self.label, ready), running)
            status.assert_called_once_with(self.store, generation=generation, notices=False)
            unload.assert_not_called()

    def test_failed_confirmation_unloads_only_its_registration(self):
        for change in (None, "ready", "owner", "profile", "ambiguous"):
            with self.subTest(change=change), patch.dict(os.environ, self.env, clear=True), \
                    patch.object(codex_watch, "websocket_api"), patch.object(codex_watch.shutil, "which", return_value="/bin/tool"), \
                    patch.object(codex_watch, "active_target", return_value=self.thread), \
                    patch.object(codex_watch, "confirm", side_effect=ValueError("confirmation failed")), \
                    patch.object(subprocess, "run") as job, patch.object(subprocess, "check_output") as inspect:
                def registered(command, **_):
                    if command[1] == "bootstrap":
                        arguments = plistlib.loads(Path(command[3]).read_bytes())["ProgramArguments"]
                        if change == "ready":
                            arguments[-1] += "-replacement"
                        elif change == "owner":
                            arguments[arguments.index("--self") + 1] = "different"
                        elif change == "profile":
                            position = arguments.index(f"CODEX_HOME={self.root / '.codex'}")
                            arguments[position] += "-different"
                        elif change == "ambiguous":
                            arguments += ["--ready", arguments[-1]]
                        inspect.return_value = "arguments = {\n" + "\n".join(arguments) + "\n}\n"

                job.side_effect = registered
                with self.assertRaisesRegex(RuntimeError, r"Reconcile pending work.*confirmation failed"):
                    codex_watch.launch(self.store, self.label)
                self.assertEqual([call.args[0][1] for call in job.call_args_list],
                                 ["bootstrap", "bootout"] if change is None else ["bootstrap"])
                inspect.assert_called_once()

    def test_bootstrap_errors_are_uncertain_and_never_repeat_startup(self):
        for error in (subprocess.TimeoutExpired("bootstrap", 10), subprocess.CalledProcessError(5, "bootstrap")):
            with self.subTest(error=type(error).__name__), patch.dict(os.environ, self.env, clear=True), \
                    patch.object(codex_watch, "websocket_api"), patch.object(codex_watch.shutil, "which", return_value="/bin/tool"), \
                    patch.object(codex_watch, "active_target", return_value=self.thread), \
                    patch.object(codex_watch, "confirm") as confirm, patch.object(subprocess, "run", side_effect=error) as job:
                with self.assertRaisesRegex(RuntimeError, r"[Uu]ncertain.*[Rr]econcile.*recover"):
                    codex_watch.launch(self.store, self.label)
                job.assert_called_once()
                confirm.assert_not_called()

    def test_start_serializes_recovery_and_stop_under_the_same_label(self):
        (self.store.directory / "watcher.lock").mkdir(exist_ok=True)
        with patch.dict(os.environ, dict(self.env, CODEX_THREAD_ID=self.thread), clear=True), \
                patch.object(codex_watch, "websocket_api"), patch.object(codex_watch.shutil, "which", return_value="/bin/tool"), \
                patch.object(codex_watch, "active_target", return_value=self.thread), \
                patch.object(subprocess, "run") as job, patch.object(subprocess, "check_output") as inspect:
            def no_control_during_confirmation(*_, **kwargs):
                with self.assertRaisesRegex(ValueError, r"[Bb]usy"):
                    codex_watch.unload(self.label)
                with self.assertRaisesRegex(ValueError, r"[Bb]usy"):
                    codex_watch.recover_registration(self.store)
                return {"state": "running"}

            with patch.object(codex_watch, "confirm", side_effect=no_control_during_confirmation):
                codex_watch.launch(self.store, self.label)
            job.assert_called_once()
            inspect.assert_not_called()

    def test_stop_previous_can_target_only_the_same_exchange_and_known_thread(self):
        with patch.dict(os.environ, dict(self.env, CODEX_THREAD_ID=str(uuid.uuid4())), clear=True):
            self.assertEqual(codex_watch.label(self.store, self.thread), self.label)
            with self.assertRaises(ValueError):
                codex_watch.label(self.store, "unknown")

    def test_only_a_stopped_owned_registration_can_be_unloaded_during_recovery(self):
        arguments = ["--job", self.label, "--root", str(self.root), "--self", self.store.who,
                     f"CODEX_THREAD_ID={self.thread}", f"CODEX_HOME={self.root / '.codex'}"]
        state = "{\nstate = not running\narguments = {\n" + "\n".join(arguments) + "\n}\n}\n"
        with patch.dict(os.environ, dict(self.env, CODEX_THREAD_ID=self.thread), clear=True), \
                patch.object(subprocess, "check_output") as inspect, patch.object(codex_watch, "_bootout") as unload:
            for record in (state.replace(self.label, "other"), state.replace("not running", "running"),
                           state.replace("not running", "waiting"), state.replace("/.codex", "/other"),
                           state.replace("arguments", "state = active\narguments"),
                           state.replace("arguments", "pid = 42\narguments"), ""):
                inspect.return_value = record
                with self.assertRaises(ValueError):
                    codex_watch.recover_registration(self.store)
            unload.assert_not_called()
            inspect.return_value = state
            with patch.object(codex_watch, "watcher_status", return_value={"state": "running"}):
                with self.assertRaises(ValueError):
                    codex_watch.recover_registration(self.store)
            unload.assert_not_called()
            # launchctl print includes nested coalition states beside the stopped job.
            indented = "\n".join("\t" + line for line in state.splitlines()[1:-1])
            inspect.return_value = "{\n" + indented + "\n\tcoalition = {\n\t\tstate = active\n\t}\n}\n"
            codex_watch.recover_registration(self.store)
            unload.assert_called_once_with(self.label)

    def test_late_ready_does_not_recreate_file_after_launcher_exit(self):
        ready = self.root / "gone"
        observed = [dict(event="ready", generation="new", startup="NEW\t1\n")]
        with patch.object(codex_watch, "launch_process") as launch, \
                patch("codex_login.verify_runtime"), patch.object(codex_watch, "events", return_value=observed):
            job = launch.return_value.__enter__.return_value
            job.poll.return_value = None
            with self.assertRaises(FileNotFoundError):
                codex_watch.supervise(self.store, ["watcher"], ready=ready, startup="approved")
            job.terminate.assert_called_once()
        self.assertFalse(ready.exists())

    def test_managed_login_intake_reaches_only_the_verified_requester_once(self):
        generation = uuid.uuid4().hex
        intake = "NEW\t1\nUNTRUSTED\tFULL\tprivate\n"
        events = [dict(event="ready", generation=generation, startup=intake), dict(event="heartbeat")]
        ready = self.root / "ready"
        ready.touch()
        job = MagicMock(pid=321)
        job.wait.side_effect = [-signal.SIGSEGV, 0]
        with patch.object(codex_watch, "launch_process") as launch, \
                patch("codex_login.verify_runtime", create=True) as verify, \
                patch.object(codex_watch, "events", side_effect=[events, events]), \
                patch.object(codex_watch, "covered", return_value=True):
            launch.return_value.__enter__.return_value = job
            stdout = io.StringIO()
            stderr = io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                self.assertEqual(codex_watch.supervise(self.store, ["watcher"], ready=ready, startup="approved"), 0)
            self.assertNotIn("private", stdout.getvalue() + stderr.getvalue())
        self.assertIn("--start-token", launch.call_args_list[0].args[1])
        self.assertNotIn("--start-token", launch.call_args_list[1].args[1])
        self.assertEqual(verify.call_count, 2)
        current = dict(state="running", pid=job.pid, supervised=True, owner="match", wake="configured",
                       mode="codex", supervisorPid=os.getpid(), activeTurn=True)
        with patch.object(codex_watch, "watcher_status", return_value=current) as status, \
                patch.object(codex_watch, "unload") as unload:
            info, result = codex_watch.confirm(self.store, self.label, ready, managed=True)
            self.assertEqual((info, result), (current, intake))
            status.assert_called_once_with(self.store, generation=generation, notices=False)
            current["owner"] = "different"
            with self.assertRaises(ValueError):
                codex_watch.confirm(self.store, self.label, ready, managed=True)
            unload.assert_not_called()
