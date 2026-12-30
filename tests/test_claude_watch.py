"""Exercise Claude detection across single-notice waiter exits."""

import hashlib
import json
import os
from pathlib import Path
import select
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import time
import uuid
from unittest.mock import Mock, patch

import mailbox_notices
from tests import SCRIPTS
from tests.test_mailbox import Exchange


WATCHER = SCRIPTS / "watch_inbox.py"
RELAY = SCRIPTS.parent / "plugins/sams/monitors/relay.py"


class ClaudeWatcherTests(Exchange):
    def setUp(self):
        super().setUp()
        self.env = dict(PATH=os.environ["PATH"], HOME=str(self.root), CLAUDE_CODE_SESSION_ID=str(uuid.uuid4()))

    def command(self, mode):
        return [sys.executable, "-IB", str(WATCHER), "--root", str(self.root), "--recipient", "b", "--after-state", mode]

    def launch(self, mode, *, saved_default=False):
        command = self.command(mode)
        if saved_default:
            command.remove("--after-state")
        job = subprocess.Popen(command, env=self.env, cwd=self.root, stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(self.stop, job)
        return job

    @staticmethod
    def stop(job):
        if job.poll() is None:
            job.terminate()
        try:
            job.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            job.kill()
            job.communicate(timeout=5)

    def status(self):
        with patch.dict(os.environ, self.env, clear=True):
            return json.loads(self.action("status", "--watcher"))

    def wait_for_status(self, collector, waiter=None):
        expected = dict(state="running", mode="claude", owner="match", pid=collector.pid,
                        wake="configured" if waiter else "detection-only", waiterPid=waiter.pid if waiter else None)
        deadline = time.monotonic() + 8
        while True:
            for job in (collector, waiter):
                if job is not None and job.poll() is not None:
                    out, err = job.communicate(timeout=2)
                    self.fail(f"Watcher command exited {job.returncode}: {out}{err}")
            status = self.status()
            actual = {key: status.get(key) for key in expected}
            if actual == expected:
                return
            if time.monotonic() >= deadline:
                self.assertEqual(actual, expected)
            time.sleep(0.05)

    def send(self, subject):
        return self.action("send", "--to", "b", "--subject", subject, who="a", body=b"PRIVATE_PAYLOAD").split("\t")[1]

    def assert_notice_exit(self, waiter):
        out, err = waiter.communicate(timeout=5)
        self.assertEqual(waiter.returncode, 0, (out, err))
        self.assertNotIn("PRIVATE_PAYLOAD", out)
        rows = [line.split("\t", 1) for line in out.splitlines()]
        self.assertEqual([row[0] for row in rows], ["INBOX_CHANGED", "TAKE", "REARM"], out)
        take = shlex.split(rows[1][1])
        rearm = shlex.split(rows[2][1])
        self.assertEqual(take[-5:], ["check", "--self", "b", "--describe", "--read"])
        self.assertEqual(rows[0][1], str(self.root / "inboxes/b"))
        self.assertEqual(rearm[-2:], ["--after-state", "--claude-wait"])
        self.assertIn(str(self.root), rearm)
        return take, rearm

    def test_waiter_commands_bound_the_backlog_and_resume_without_losing_arrivals(self):
        shutil.copytree(SCRIPTS, self.root / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        collector = self.launch("--claude")
        self.wait_for_status(collector)
        for i in range(12):
            self.send(f"Arrival {i}")
        check, restart = self.assert_notice_exit(self.launch("--claude-wait"))

        def intake():
            return subprocess.check_output(check, cwd=self.root, env=self.env, text=True, timeout=5)

        output = intake()
        self.assertLessEqual(len(output.encode()), 8192)
        self.assertIn("NEW\t12\nPENDING\t12", output)
        self.assertIn("MORE\t2", output)
        self.assertIn("UNTRUSTED\tFULL", output)
        self.assertIn("PRIVATE_PAYLOAD", output)
        self.assertEqual(self.action("status").count("PENDING\t"), 12)
        key = self.send("Between waiters")
        waiter = subprocess.Popen(restart, env=self.env, cwd=self.root, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, text=True)
        self.addCleanup(self.stop, waiter)
        self.assert_notice_exit(waiter)
        self.assertIn(key, intake())
        self.assertIn("NEW\t0\nPENDING\t13", intake())
        self.wait_for_status(collector, self.launch("--claude-wait"))

    def test_claude_jobs_use_the_saved_boundary_and_reject_manual_offsets(self):
        self.send("Already handled")
        self.action("check")
        for flag in ("--claude", "--claude-wait-auto"):
            command = self.command(flag)
            command.remove("--after-state")
            invalid = subprocess.run([*command, "--after", "0"], cwd=self.root, env=self.env,
                                     text=True, capture_output=True, timeout=3)
            self.assertEqual(invalid.returncode, 2)
        watcher = self.launch("--claude", saved_default=True)
        waiter = self.launch("--claude-wait-auto", saved_default=True)
        self.wait_for_status(watcher, waiter)
        self.send("New")
        self.assert_notice_exit(waiter)
        self.assertIn("NEW\t1", self.action("check"))

    def test_short_monitor_recipe_keeps_the_saved_boundary_when_omitting_claude(self):
        quick = (SCRIPTS.parent / "docs/runtimes/QUICKSTART.md").read_text()
        line = quick.split("### Claude Code")[1].split("```sh\n")[1].splitlines()[0]
        command = shlex.split(line)
        command.remove("--claude")
        command = [arg.replace("$ROOT", str(self.root)).replace("$SELF_ID", "b") for arg in command]
        command[0] = sys.executable
        shutil.copytree(SCRIPTS, self.root / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        self.send("Already handled")
        self.action("check")
        result = subprocess.run([*command, "--once"], cwd=self.root, env=self.env, check=True,
                                text=True, capture_output=True, timeout=5)
        self.assertEqual(result.stdout, "")

    def test_one_verification_waits_for_both_jobs_without_intake_or_restarting(self):
        watcher = self.launch("--claude")
        self.wait_for_status(watcher)
        with patch.dict(os.environ, self.env, clear=True):
            step = []

            def start_waiter(interval):
                if not step:
                    step.append(self.launch("--claude-wait-auto"))
                time.sleep(interval)

            with patch("watch_inbox.sleep", side_effect=start_waiter):
                status = json.loads(self.action("status", "--watcher", "--wait"))
            self.assertEqual((status["pid"], status["waiterPid"], status["wake"]),
                             (watcher.pid, step[0].pid, "configured"))
            with patch.dict(os.environ, CLAUDE_CODE_SESSION_ID=str(uuid.uuid4())), \
                    patch("watch_inbox.sleep", side_effect=AssertionError):
                wrong = json.loads(self.action("status", "--watcher", "--wait", code=1))
                self.assertEqual(wrong["owner"], "different")

    def test_wait_times_out_and_never_claims_an_unowned_or_incomplete_watcher(self):
        with patch.dict(os.environ, self.env, clear=True), patch("watch_inbox.monotonic", side_effect=[0, 500]):
            status = json.loads(self.action("status", "--watcher", "--wait", code=1))
        self.assertEqual(status["state"], "stopped")
        self.assertNotIn("configured", self.err)
        self.assertIn("verify", self.err.lower())

    def test_collector_survives_waiter_exit_and_delivers_handoff_arrival(self):
        collector = self.launch("--claude")
        self.wait_for_status(collector)
        first_waiter = self.launch("--claude-wait")
        self.wait_for_status(collector, first_waiter)
        first = self.send("First arrival")
        self.assert_notice_exit(first_waiter)
        self.wait_for_status(collector)
        self.assertIn(f"NEW\t{first}\t", self.action("take"))

        second = self.send("Arrival between waiters")
        self.wait_for_status(collector)
        self.assert_notice_exit(self.launch("--claude-wait"))
        self.wait_for_status(collector)
        taken = self.action("take")
        self.assertIn(f"NEW\t{second}\t", taken)
        self.assertNotIn(f"NEW\t{first}\t", taken)

        self.wait_for_status(collector, self.launch("--claude-wait"))

    def test_only_the_collector_owner_can_attach_a_single_waiter(self):
        collector = self.launch("--claude")
        self.wait_for_status(collector)
        other = dict(self.env, CLAUDE_CODE_SESSION_ID=str(uuid.uuid4()))
        wrong_owner = subprocess.run(self.command("--claude-wait"), env=other, cwd=self.root, text=True,
                                     capture_output=True, timeout=5)
        self.assertNotEqual(wrong_owner.returncode, 0, wrong_owner)
        self.assertNotIn("INBOX_CHANGED", wrong_owner.stdout)
        self.wait_for_status(collector)

        first_waiter = self.launch("--claude-wait")
        self.wait_for_status(collector, first_waiter)
        with patch.dict(os.environ, self.env, clear=True):
            self.action("check")
            self.assertNotIn("CLAUDE_WAITER", self.err)
        duplicate = subprocess.run(self.command("--claude-wait"), env=self.env, cwd=self.root, text=True,
                                   capture_output=True, timeout=5)
        self.assertNotEqual(duplicate.returncode, 0, duplicate)
        self.assertNotIn("INBOX_CHANGED", duplicate.stdout)
        self.wait_for_status(collector, first_waiter)

    def test_waiter_stops_on_collector_loss_and_ignores_old_generation_after_restart(self):
        collector = self.launch("--claude")
        waiter = self.launch("--claude-wait")
        self.wait_for_status(collector, waiter)
        collector.terminate()
        collector.wait(timeout=5)
        out, err = waiter.communicate(timeout=6)
        self.assertNotEqual(waiter.returncode, 0, (out, err))
        self.assertNotIn("INBOX_CHANGED", out)
        replacement = self.launch("--claude")
        self.wait_for_status(replacement, self.launch("--claude-wait"))

    def test_intake_warns_only_the_owner_about_a_missing_waiter(self):
        collector = self.launch("--claude")
        self.wait_for_status(collector)
        with patch.dict(os.environ, self.env, clear=True):
            for command in ("check", "take"):
                self.action(command)
                self.assertIn("CLAUDE_WAITER", self.err)
                self.assertIn("WAIT", self.err)
            os.environ["CLAUDE_CODE_SESSION_ID"] = str(uuid.uuid4())
            self.action("check")
            self.assertNotIn("CLAUDE_WAITER", self.err)

    def test_manual_intake_in_handoff_suppresses_duplicate_wakeup(self):
        collector = self.launch("--claude")
        self.wait_for_status(collector)
        self.send("First arrival")
        self.assert_notice_exit(self.launch("--claude-wait"))
        self.assertIn("NEW\t1", self.action("check"))
        waiter = self.launch("--claude-wait")
        self.wait_for_status(collector, waiter)
        self.send("Second arrival")
        self.assert_notice_exit(waiter)
        self.assertIn("NEW\t1", self.action("check"))

    def relay(self):
        self.env.setdefault("CLAUDE_PID", str(os.getpid()))
        job = subprocess.Popen([sys.executable, "-ISB", str(RELAY)], env=self.env, cwd=self.root,
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(self.stop, job)
        deadline = time.monotonic() + 5
        with patch.dict(os.environ, self.env, clear=True):
            while True:
                if job.poll() is not None:
                    self.fail(job.communicate(timeout=1))
                relay = mailbox_notices.claude_relay()
                if relay:
                    channel, _ = relay
                    channel.close()
                    return job
                self.assertLess(time.monotonic(), deadline)
                time.sleep(0.05)

    def claude_owner(self):
        # This test process plays the shell, which can outlive the Claude CLI.
        owner = subprocess.Popen(["python3", "-ISB", "-c", "import sys; sys.stdin.read()"],
                                 stdin=subprocess.PIPE, env=self.env)
        self.addCleanup(self.stop, owner)
        self.env["CLAUDE_PID"] = str(owner.pid)
        return owner

    def session_action(self, name, *options, code=0):
        result = subprocess.run([sys.executable, "-IB", SCRIPTS / "mailbox.py", "--root", self.root, name,
                                 "--self", "b", *options], env=self.env, cwd=self.root, text=True,
                                capture_output=True, timeout=15)
        self.assertEqual(result.returncode, code, (result.stdout, result.stderr))
        return result.stdout + result.stderr

    def test_one_foreground_tool_owns_both_jobs_through_the_plugin_until_pause_or_exit(self):
        owner = self.claude_owner()
        relay = self.relay()
        key = self.send("Recover")
        output = self.session_action("start")
        self.assertIn(key, output)
        self.assertIn("NEW\t1", output)
        started = json.loads(output.split("MONITORING\t")[1])
        self.assertEqual((started["owner"], started["waiterMode"], started["stateWrite"]),
                         ("match", "continuous", "ok"))
        again = self.session_action("start")
        self.assertIn("NEW\t0", again)
        self.assertTrue(json.loads(again.split("MONITORING\t")[1])["reused"])
        self.assertEqual(self.status()["pid"], started["pid"])
        for i in range(2):
            arrival = self.send(f"Follow up {i}")
            guard = self.next_check(relay)
            self.assertIn(arrival, self.session_action("check", "--if-watcher", guard))
        self.assertIn("PAUSED\tstopped", self.session_action("pause"))
        self.assertFalse(select.select([relay.stdout], [], [], .2)[0])
        self.assertEqual(self.status(), {"state": "stopped", "paused": True})
        self.assertIn("MONITORING", self.session_action("resume"))
        owner.communicate(timeout=5)
        limit = time.monotonic() + 6
        while time.monotonic() < limit and self.status()["state"] != "stopped":
            time.sleep(.05)
        self.assertEqual(self.status(), {"state": "stopped"})

    def test_foreign_rearm_stops_without_note_review_or_more_probes(self):
        self.claude_owner()
        self.relay()
        self.session_action("start")
        current = self.status()
        self.send("Private")
        record = self.root / "state/b.json"
        before = record.read_bytes()
        for note in ("", "Keep deployment on hold."):
            (self.root / "state/b.md").write_text(note)
            with patch.dict(self.env, CLAUDE_CODE_SESSION_ID=str(uuid.uuid4())):
                refused = self.session_action("start", code=1)
            self.assertIn("owner=different", refused)
            self.assertIn("Stop here", refused)
            self.assertIn("No intake", refused)
            for clue in ("REVIEW_NOTE", "docs/", "HANDOFF", "Private"):
                self.assertNotIn(clue, refused)
            self.assertEqual(record.read_bytes(), before)
            self.assertEqual(self.status()["pid"], current["pid"])

    def test_a_stuck_detector_cannot_skip_waiter_cleanup_after_an_interrupted_start(self):
        import mailbox_session
        from mailbox_store import Store, configuration
        detector, waiter = Mock(pid=51), Mock(pid=52)
        detector.poll.return_value = waiter.poll.return_value = None
        detector.wait.side_effect = [subprocess.TimeoutExpired("detector", 5), 0]
        store = Store(self.root, "b", configuration(self.root))
        checks = [dict(pid=51, owner="match", mode="claude"), OSError("Lost verification")]
        with patch.dict(os.environ, CLAUDE_PID=str(os.getpid())), \
                patch.object(mailbox_notices, "relay_path", return_value=True), \
                patch.object(mailbox_notices, "claude_relay", return_value=(Mock(), "test")), \
                patch.object(mailbox_session, "launch_process", side_effect=[detector, waiter]), \
                patch.object(mailbox_session, "watcher_status", side_effect=checks), \
                self.assertRaisesRegex(OSError, "Lost verification"):
            mailbox_session.start_claude(store, "token")
        for job in (detector, waiter):
            job.terminate.assert_called_once_with()
            job.stdin.close.assert_called_once_with()
        detector.kill.assert_called_once_with()
        self.assertEqual(detector.wait.call_count, 2)
        waiter.wait.assert_called_once_with(timeout=5)
        waiter.kill.assert_not_called()

    def test_waiter_spawn_failure_after_detector_intake_keeps_the_result_and_original_error(self):
        import mailbox_session
        self.claude_owner()
        self.relay()
        key = self.send("Recover")
        launch = mailbox_session.launch_process

        def fail_waiter(factory, command, **options):
            if "--claude-wait-auto" in command:
                raise OSError("Waiter spawn failed")
            return launch(factory, command, **options)

        with patch.dict(os.environ, self.env, clear=True), patch.object(mailbox_session, "launch_process", fail_waiter):
            output = self.action("start", code=1)
        self.assertIn("Waiter spawn failed", self.err)
        self.assertIn("Reconcile pending", self.err)
        self.assertNotIn("PRIVATE_PAYLOAD", self.err)
        self.assertEqual(self.status(), {"state": "stopped"})
        self.assertNotIn("MONITORING", output)
        self.assertEqual(output.count("NEW\t1\n"), 1)
        self.assertIn(key, output)
        self.assertIn("NEW\t0\nPENDING\t1", self.action("check"))

    def test_abandoned_foreground_start_cannot_leave_one_detached_job(self):
        owner = self.claude_owner()
        self.relay()
        with patch.dict(os.environ, self.env, clear=True):
            probe, instance = mailbox_notices.claude_relay(managed=True)
            probe.close()
        # A launcher can disappear after creating the detector and before even
        # spawning the waiter. Closing its control pipe simulates that boundary.
        job = subprocess.Popen([*self.command("--claude"), "--relay-instance", instance, "--owner-pid", str(owner.pid)],
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=self.env)
        self.addCleanup(self.stop, job)
        self.wait_for_status(job)
        _, error = job.communicate(timeout=4)
        self.assertIn(b"Foreground startup interrupted", error)
        self.assertEqual(self.status(), {"state": "stopped"})

    def test_managed_job_loss_alerts_once_and_releases_the_peer_without_intake(self):
        self.claude_owner()
        relay = self.relay()
        for field in ("waiterPid", "pid"):
            with self.subTest(field=field):
                started = json.loads(self.session_action("start").split("MONITORING\t")[1])
                self.assertEqual(started[field], self.status()[field])
                os.kill(started[field], signal.SIGTERM)
                self.assertTrue(select.select([relay.stdout], [], [], 5)[0])
                self.assertEqual(relay.stdout.readline(),
                                 "SAMS monitoring interrupted for b. Honor pauses. Verify ownership before restarting.\n")
                limit = time.monotonic() + 6
                while time.monotonic() < limit and self.status()["state"] != "stopped":
                    time.sleep(.05)
                self.assertEqual(self.status(), {"state": "stopped"})
                key = self.send("Retain for recovery")
                self.assertIn(key, self.action("check"))
                self.assertFalse(select.select([relay.stdout], [], [], .2)[0])

    def test_no_plugin_never_detaches_a_detector_or_takes_without_a_wake_route(self):
        self.claude_owner()
        mid = self.send("Wait for a live route")
        result = self.session_action("start", code=1)
        self.assertIn("Background Bash", result)
        self.assertNotIn("MONITORING", result)
        self.assertEqual(self.status(), {"state": "stopped"})
        self.assertIn(mid, self.action("check"))

    def test_idle_relay_releases_socket_when_claude_disappears_without_a_hook(self):
        owner = self.claude_owner()
        relay = self.relay()
        with patch.dict(os.environ, self.env, clear=True):
            folder = Path("/tmp") / ("sams-" + mailbox_notices.claude_process())
        self.assertTrue((folder / "relay").is_socket())
        owner.communicate(timeout=3)
        self.assertEqual(relay.wait(timeout=5), 0)
        self.assertFalse(folder.exists())

    def test_jobs_release_on_claude_loss_even_when_shell_remains(self):
        for plugin in (False, True):
            with self.subTest(plugin=plugin):
                owner = self.claude_owner()
                relay = self.relay() if plugin else None
                watcher, waiter = self.launch("--claude"), self.launch("--claude-wait-auto")
                self.wait_for_status(watcher, waiter)
                self.assertEqual(self.status()["waiterMode"], "continuous" if plugin else "once")
                owner.communicate(timeout=3)
                try:
                    watcher.wait(timeout=5)
                    waiter.wait(timeout=5)
                    if relay:
                        relay.wait(timeout=5)
                    self.assertEqual(self.status(), {"state": "stopped"})
                finally:
                    for job in (watcher, waiter, relay):
                        if job:
                            self.stop(job)
                mid = self.send("While the session was closed")
                self.assertIn(mid, self.action("check"))

    def test_owner_exit_leaves_the_other_session_and_unread_work_intact(self):
        owner = self.claude_owner()
        relay = self.relay()
        watcher, waiter = self.launch("--claude"), self.launch("--claude-wait-auto")
        self.wait_for_status(watcher, waiter)
        mid = self.send("Unfinished")
        self.next_check(relay)
        previous = self.root
        self.root = previous.parent / "other session"
        self.root.mkdir()
        (self.root / "COMMUNICATION.md").touch()
        self.init()
        self.env.update(CLAUDE_PID=str(os.getpid()), CLAUDE_CODE_SESSION_ID=str(uuid.uuid4()))
        other = self.relay()
        detector, wake = self.launch("--claude"), self.launch("--claude-wait-auto")
        self.wait_for_status(detector, wake)
        owner.communicate(timeout=3)
        for job in watcher, waiter, relay:
            job.wait(timeout=5)
        self.wait_for_status(detector, wake)
        active = self.send("Still working")
        guard = self.next_check(other)
        with patch.dict(os.environ, self.env, clear=True):
            self.assertIn(active, self.action("check", "--if-watcher", guard))
        self.root = previous
        self.assertIn(mid, self.action("check"))
        self.assertIn("NEW\t0", self.action("check"))

    def next_check(self, relay):
        self.assertTrue(select.select([relay.stdout], [], [], 6)[0], "No plugin notification")
        notice = relay.stdout.readline()
        self.assertTrue(notice.startswith("SAMS delivery for b."), notice)
        self.assertIn("owner brief", notice)
        self.assertNotIn("PRIVATE", notice)
        command = shlex.split(notice[notice.index("python3 "):])
        self.assertEqual(command[:-1], ["python3", str(self.root / "scripts/mailbox.py"), "--root", str(self.root),
                                        "check", "--self", "b", "--describe", "--read", "--if-watcher"])
        return command[-1]

    def test_native_waiter_continues_across_batches_and_checks_both_owners(self):
        relay = self.relay()
        watcher, waiter = self.launch("--claude"), self.launch("--claude-wait-auto")
        self.wait_for_status(watcher, waiter)
        self.assertEqual(self.status()["waiterMode"], "continuous")
        first = self.send("PRIVATE subject")
        guard = self.next_check(relay)
        for field, value in (("CLAUDE_CODE_SESSION_ID", str(uuid.uuid4())), ("CLAUDE_PID", "1")):
            with patch.dict(os.environ, dict(self.env, **{field: value}), clear=True):
                self.action("check", "--if-watcher", guard, code=1)
                self.assertIn("Stale notice", self.err)
        second = self.send("PRIVATE second")
        with patch.dict(os.environ, self.env, clear=True):
            intake = self.action("check", "--if-watcher", guard)
            self.assertIn(first, intake)
            self.assertIn(second, intake)
        self.assertEqual(self.status()["wakeEvidence"]["new"], 2)
        self.assertFalse(select.select([relay.stdout], [], [], 0.3)[0])
        third = self.send("PRIVATE third")
        guard2 = self.next_check(relay)
        self.assertNotEqual(guard, guard2)
        with patch.dict(os.environ, self.env, clear=True):
            self.assertIn(third, self.action("check", "--if-watcher", guard2))
        self.wait_for_status(watcher, waiter)
        self.assertEqual(self.status()["wakeEvidence"]["route"], "claude")

    def test_auto_fallback_uses_classic_waiter_if_relay_absent_or_for_another_process(self):
        relay = self.relay()
        self.env["CLAUDE_PID"] = str(relay.pid)
        watcher, waiter = self.launch("--claude"), self.launch("--claude-wait-auto")
        self.wait_for_status(watcher, waiter)
        self.assertEqual(self.status()["waiterMode"], "once")
        self.send("Fallback")
        self.assert_notice_exit(waiter)
        self.assertFalse(select.select([relay.stdout], [], [], 0)[0])

    def test_denied_socket_creation_selects_background_fallback(self):
        self.relay()
        with patch.dict(os.environ, self.env, clear=True), patch.object(socket, "socket", side_effect=PermissionError):
            self.assertIsNone(mailbox_notices.claude_relay())
            socket.socket.assert_called_once_with(socket.AF_UNIX)

    def test_session_change_disarms_only_that_relay_and_preserves_unread_work(self):
        relay = self.relay()
        watcher, waiter = self.launch("--claude"), self.launch("--claude-wait-auto")
        self.wait_for_status(watcher, waiter)
        mid = self.send("PRIVATE")
        guard = self.next_check(relay)
        for identity in (str(uuid.uuid4()), self.env["CLAUDE_CODE_SESSION_ID"]):
            data = dict(hook_event_name="SessionEnd", reason="clear", session_id=identity)
            result = subprocess.run([sys.executable, "-ISB", str(RELAY), "--end"], cwd=self.root, env=self.env,
                                    input=json.dumps(data), text=True, capture_output=True, timeout=3)
            self.assertEqual((result.returncode, result.stdout), (0, ""))
            if identity != self.env["CLAUDE_CODE_SESSION_ID"]:
                self.assertIsNone(relay.poll())
        self.assertEqual(relay.wait(8), 0)
        out, err = waiter.communicate(timeout=5)
        self.assertEqual(waiter.returncode, 0, (out, err))
        self.assertIn("SESSION_ENDED", out)
        self.assertNotIn("TAKE", out)
        self.assertEqual(watcher.wait(5), 0)
        self.assertEqual(self.status()["state"], "stopped")
        with patch.dict(os.environ, self.env, clear=True):
            self.action("check", "--if-watcher", guard, code=1)
        self.assertIn(mid, self.action("check"))

    def test_reset_acknowledges_each_hook_only_when_next_endpoint_accepts(self):
        self.claude_owner()
        self.relay()
        with patch.dict(os.environ, self.env, clear=True):
            old = mailbox_notices.claude_key()
            os.environ["CLAUDE_CODE_SESSION_ID"] = str(uuid.uuid4())
            new = mailbox_notices.claude_key()
        bridge = hashlib.sha256(f"sams-claude-reset-v1:{self.env['CLAUDE_PID']}".encode()).hexdigest()

        # Connect immediately on each acknowledgement, without a grace period.
        for key, message in ((old, "end " + old[32:]), (bridge, new), (new, "managed " + new[32:])):
            path = Path("/tmp").resolve() / ("sams-" + key[:32]) / "relay"
            with socket.socket(socket.AF_UNIX) as conn:
                conn.settimeout(2)
                conn.connect(str(path))
                conn.sendall(message.encode() + b"\n")
                if key == new:
                    self.assertEqual(len(conn.recv(16, socket.MSG_WAITALL)), 16)
                else:
                    self.assertEqual(conn.recv(1), b"+")
                    self.assertFalse(path.exists())

    def test_only_the_same_cli_can_bind_a_fresh_relay_after_session_end(self):
        self.claude_owner()
        relay = self.relay()
        original = self.env.copy()
        next_session = dict(original, CLAUDE_CODE_SESSION_ID=str(uuid.uuid4()))

        def hook(event, option, env, **fields):
            data = dict(hook_event_name=event, session_id=env["CLAUDE_CODE_SESSION_ID"], **fields)
            job = subprocess.run([sys.executable, "-ISB", str(RELAY), option], input=json.dumps(data),
                                 text=True, capture_output=True, timeout=3, cwd=self.root, env=env)
            self.assertEqual((job.returncode, job.stdout, job.stderr), (0, "", ""))

        def instance(env):
            with patch.dict(os.environ, env, clear=True):
                reply = mailbox_notices.claude_relay(managed=True)
            if reply:
                reply[0].close()
                return reply[1]

        first = instance(original)
        self.assertTrue(first)
        hook("SessionStart", "--start", next_session, source="clear")
        self.assertIsNone(instance(next_session))
        self.assertEqual(instance(original), first)
        hook("SessionEnd", "--end", original, reason="clear")
        self.assertIsNone(instance(original))
        hook("SessionStart", "--start", dict(next_session, CLAUDE_PID=str(os.getpid())), source="clear")
        hook("SessionStart", "--start", next_session, source="startup")
        self.assertIsNone(instance(next_session))
        hook("SessionStart", "--start", next_session, source="clear")
        replacement = instance(next_session)
        self.assertTrue(replacement)
        self.assertNotEqual(first, replacement)
        self.assertIsNone(instance(original))
        self.assertIsNone(relay.poll())
        self.assertEqual(self.status(), {"state": "stopped"})
        self.assertFalse(select.select([relay.stdout], [], [], .1)[0])

    def test_accidental_plugin_loss_preserves_detection_and_leaves_no_false_wake(self):
        relay = self.relay()
        watcher, waiter = self.launch("--claude"), self.launch("--claude-wait-auto")
        self.wait_for_status(watcher, waiter)
        self.stop(relay)
        out, err = waiter.communicate(timeout=5)
        self.assertNotEqual(waiter.returncode, 0)
        self.assertIn("relay", err.lower())
        self.assertNotIn("TAKE", out)
        self.wait_for_status(watcher)
        self.send("Recover")
        self.assert_notice_exit(self.launch("--claude-wait-auto"))

    def test_replacement_relay_cannot_attach_to_a_detector_from_the_previous_relay(self):
        first = self.relay()
        watcher, waiter = self.launch("--claude"), self.launch("--claude-wait-auto")
        self.wait_for_status(watcher, waiter)
        self.stop(first)
        self.assertNotEqual(waiter.wait(5), 0)
        second = self.relay()
        orphan = self.launch("--claude-wait-auto")
        out, err = orphan.communicate(timeout=5)
        self.assertNotEqual(orphan.returncode, 0)
        self.assertIn("both", err)
        self.assertNotIn("TAKE", out)
        self.wait_for_status(watcher)
        self.stop(watcher)
        detector, waiter = self.launch("--claude"), self.launch("--claude-wait-auto")
        self.wait_for_status(detector, waiter)
        self.assertEqual(self.status()["waiterMode"], "continuous")
        data = dict(hook_event_name="SessionEnd", reason="resume", session_id=self.env["CLAUDE_CODE_SESSION_ID"])
        subprocess.run([sys.executable, "-ISB", str(RELAY), "--end"], cwd=self.root, env=self.env,
                       input=json.dumps(data), text=True, check=True, timeout=3)
        for job in (detector, waiter):
            self.assertEqual(job.wait(5), 0)
        self.assertEqual(second.wait(8), 0)
        self.assertEqual(self.status()["state"], "stopped")

    def test_unsupported_plugin_path_uses_one_shot_before_first_notice(self):
        self.relay()
        self.root = self.root.rename(self.root.with_name("A <test> path"))
        watcher, waiter = self.launch("--claude"), self.launch("--claude-wait-auto")
        self.wait_for_status(watcher, waiter)
        self.assertEqual(self.status()["waiterMode"], "once")
        self.send("Recover")
        self.assert_notice_exit(waiter)

    def test_only_the_claude_plugin_supplies_the_session_change_hook(self):
        plugin = RELAY.parents[1]
        self.assertFalse((plugin / "hooks/hooks.json").exists())
        monitor, = json.loads((plugin / "monitors/monitors.json").read_bytes())
        self.assertEqual(monitor["when"], "on-skill-invoke:sams:sams-setup")
        manifest = json.loads((plugin / ".claude-plugin/plugin.json").read_bytes())
        hooks = json.loads((plugin / manifest["hooks"]).read_bytes())["hooks"]
        self.assertEqual(set(hooks), {"SessionEnd", "SessionStart"})
        for event, flag in (("SessionEnd", "--end"), ("SessionStart", "--start")):
            self.assertEqual(hooks[event][0]["matcher"], "clear|resume")
            self.assertTrue(hooks[event][0]["hooks"][0]["command"].endswith(" " + flag))
        self.assertNotIn("hooks", json.loads((plugin / ".codex-plugin/plugin.json").read_bytes()))

    def test_relay_refuses_unbound_connections_and_non_metadata_events(self):
        relay = self.relay()
        with patch.dict(os.environ, self.env, clear=True):
            address = Path("/tmp").resolve() / ("sams-" + mailbox_notices.claude_key()[:32]) / "relay"
            with socket.socket(socket.AF_UNIX) as foreign:
                foreign.settimeout(2)
                foreign.connect(str(address))
                foreign.sendall(b"not-this-session\n")
                self.assertEqual(foreign.recv(1), b"")
            for fields in (["PRIVATE"], ["/dir\nextra", "b", "0" * 32 + "." + "a" * 16],
                           ["/dir", "b", "invalid"], ["/dir", "bad role", "0" * 32 + "." + "a" * 16]):
                channel, _ = mailbox_notices.claude_relay()
                with channel:
                    channel.sendall(json.dumps(fields).encode() + b"\n")
                    self.assertEqual(channel.recv(1), b"")
            self.assertFalse(select.select([relay.stdout], [], [], 0.1)[0])

    def test_uncertain_acknowledgement_never_submits_twice_or_records_success(self):
        channel = Mock()
        store = Mock(root=self.root, who="b", directory=self.root / "state/b")
        generation = uuid.uuid4().hex
        channel.recv.side_effect = TimeoutError
        with self.assertRaisesRegex(RuntimeError, "uncertain"):
            mailbox_notices.submit_claude(channel, store, generation)
        channel.sendall.assert_called_once()
        self.assertEqual(mailbox_notices.history(store.directory, generation), [])

    def test_explicit_session_end_during_submission_is_a_clean_stop(self):
        channel = Mock()
        store = Mock(root=self.root, who="b", directory=self.root / "state/b")
        generation = uuid.uuid4().hex
        channel.recv.return_value = b"!"
        with self.assertRaises(mailbox_notices.SessionEnded):
            mailbox_notices.submit_claude(channel, store, generation)
        channel.sendall.assert_called_once()
        self.assertEqual(mailbox_notices.history(store.directory, generation), [])

    def test_guarded_replica_intake_stays_local_for_git_and_cloud(self):
        relay = self.relay()
        parent = self.root.parent
        for option in ("--remote", "--sync-folder"):
            share = parent / (option + "-share")
            if option == "--remote":
                subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(share)], check=True)
            else:
                share.mkdir()
            sender, receiver = (parent / (option + suffix) for suffix in ("-a", "-b"))
            for root in (sender, receiver):
                root.mkdir()
                (root / "COMMUNICATION.md").touch()
            self.root = sender
            token = self.call("init", "--self", "a", "--participants", "a", "b", option, str(share)).split()[-1]
            self.root = receiver
            self.call("join", "--self", "b", "--exchange", token, option, str(share))
            self.root = sender
            mid = self.send("PRIVATE title")
            self.root = receiver
            watcher, waiter = self.launch("--claude"), self.launch("--claude-wait-auto")
            self.wait_for_status(watcher, waiter)
            guard = self.next_check(relay)
            with patch.dict(os.environ, self.env, clear=True), \
                    patch("mailbox_remote.synchronize", side_effect=AssertionError), \
                    patch("mailbox_sync.synchronize", side_effect=AssertionError):
                output = self.action("check", "--read", "--if-watcher", guard)
            self.assertIn("LOCAL\twatcher", output)
            self.assertIn(mid, output)
            self.assertEqual(self.status()["wakeEvidence"]["stage"], "verified")
            self.stop(waiter)
            self.stop(watcher)

    def test_resumed_process_cannot_reuse_an_old_detector_even_with_same_session_uuid(self):
        self.env["CLAUDE_PID"] = str(os.getpid())
        collector = self.launch("--claude")
        self.wait_for_status(collector)
        self.env["CLAUDE_PID"] = str(collector.pid)
        self.assertEqual(self.status()["owner"], "different")
        waiter = self.launch("--claude-wait-auto")
        output = waiter.communicate(timeout=5)
        self.assertNotEqual(waiter.returncode, 0, output)

    def test_one_plugin_keeps_conversations_and_guards_separate(self):
        relay = self.relay()
        folder = self.root
        self.wait_for_status(self.launch("--claude"), self.launch("--claude-wait-auto"))
        other = self.root = folder.parent / "a second conversation"
        other.mkdir()
        (other / "COMMUNICATION.md").touch()
        self.init()
        self.wait_for_status(self.launch("--claude"), self.launch("--claude-wait-auto"))
        mid2 = self.send("Second conversation")
        guard2 = self.next_check(relay)
        self.root = folder
        mid = self.send("First conversation")
        guard = self.next_check(relay)
        with patch.dict(os.environ, self.env, clear=True):
            self.action("check", "--if-watcher", guard2, code=1)
            self.assertIn(mid, self.action("check", "--if-watcher", guard))
            self.root = other
            self.action("check", "--if-watcher", guard, code=1)
            self.assertIn(mid2, self.action("check", "--if-watcher", guard2))
