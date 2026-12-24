"""Exercise Claude detection across single-notice waiter exits."""

import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import time
import uuid
from unittest.mock import patch

from tests import SCRIPTS
from tests.test_mailbox import Exchange


WATCHER = SCRIPTS / "watch_inbox.py"


class ClaudeWatcherTests(Exchange):
    def setUp(self):
        super().setUp()
        self.env = dict(PATH=os.environ["PATH"], HOME=str(self.root), CLAUDE_CODE_SESSION_ID=str(uuid.uuid4()))

    def command(self, mode):
        return [sys.executable, "-IB", str(WATCHER), "--root", str(self.root), "--recipient", "b", "--after-state", mode]

    def launch(self, mode):
        job = subprocess.Popen(self.command(mode), env=self.env, cwd=self.root, stdin=subprocess.DEVNULL,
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
