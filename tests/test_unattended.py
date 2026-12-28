"""Rehearse joins, delivery failures and thread changes using a local queue stand-in."""

import json
import os
import select
import shlex
import signal
import stat
import subprocess
import sys
import unittest
import uuid

from tests import SCRIPTS
from tests.test_mailbox import Exchange


class UnattendedTests(Exchange):
    def setUp(self):
        super().setUp()
        home = self.root.parent
        self.queued = home / "queued"
        queue = home / "codex"
        queue.write_text('#!/bin/sh\nif [ "$2" = "--help" ]; then echo --resume; '
                         'else printf "%s\\n" "$@" >> "$HOME/queued"; fi\n')
        queue.chmod(0o700)
        self.env = dict(PATH=str(home), HOME=str(home), CODEX_THREAD_ID=str(uuid.uuid4()))
        self.startup = ("status", "--self", "b", "--watcher", "--check-access")

    def run_cli(self, *args, env=None, code=0, body=""):
        result = subprocess.run([sys.executable, "-IB", SCRIPTS / "mailbox.py", "--root", self.root, *args],
                                input=body, capture_output=True, text=True, env=env or self.env, timeout=10)
        self.assertEqual(result.returncode, code, (result.stdout, result.stderr))
        return result.stdout + result.stderr

    def start(self, *args, env=None):
        command = [sys.executable, "-IB", SCRIPTS / "codex_watch.py", "session",
                   "--root", self.root, "--self", "b", "--queue-only", *args]
        job = subprocess.Popen(command, env=env or self.env, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, bufsize=0)
        self.addCleanup(self.stop, job)
        return job

    def stop(self, job):
        if job.poll() is None:
            job.send_signal(signal.SIGINT)
        job.communicate(timeout=10)

    def expect(self, job, prefix):
        self.assertTrue(select.select([job.stdout], [], [], 12)[0], f"Timeout waiting for {prefix}")
        line = job.stdout.readline().decode().strip()
        if not line:
            self.fail(job.communicate(timeout=5)[1].decode())
        self.assertTrue(line.startswith(prefix), line)
        return line

    def guard(self):
        checks = [shlex.split(line) for line in self.queued.read_text().splitlines() if "--if-watcher" in line]
        return checks[-1][-1]

    def send(self):
        result = self.action("send", "--subject", "Review", "--to", "b", who="a", body=b"Review this change")
        return result.split()[1]

    def test_scoped_reviewer_can_answer_a_waiting_request_and_a_later_arrival(self):
        queued = self.send()
        self.assertEqual(json.loads(self.run_cli(*self.startup))["stateWrite"], "ok")
        check = ("check", "--self", "b", "--describe", "--read")
        intake = self.run_cli(*check)
        self.assertIn("FULL", intake)
        self.assertIn(queued, intake)
        watcher = self.start()
        self.expect(watcher, "MONITORING")
        self.assertIn("PENDING\t" + queued, self.run_cli("status", "--self", "b"))
        first = self.run_cli("reply", "--self", "b", queued, "--complete", body="First verdict")
        self.assertIn("SENT\t", first)
        self.assertIn("MARKED\t" + queued, first)
        later = self.send()
        self.expect(watcher, "CODEX_QUEUE_RETURNED_OK")
        intake = self.run_cli(*check, "--if-watcher", self.guard())
        self.assertIn("FULL", intake)
        self.assertIn(later, intake)
        second = self.run_cli("reply", "--self", "b", later, "--complete", body="Second verdict")
        self.assertIn("SENT\t", second)
        self.assertIn("MARKED\t" + later, second)
        self.assertEqual(self.queued.read_text().count("--if-watcher"), 1)
        replies = self.action("check", "--read", who="a")
        self.assertIn("NEW\t2", replies)
        for key in (queued, later):
            self.assertEqual(replies.count(f"In reply to: `{key}`"), 1)
        self.assertIn("PENDING\t0", self.action("check"))

    @unittest.skipIf(os.geteuid() == 0, "root bypasses directory write restrictions")
    def test_idle_reviewer_needs_foreground_writes_even_when_wake_is_configured(self):
        self.restage_access_failure(pending=False)

    @unittest.skipIf(os.geteuid() == 0, "root bypasses directory write restrictions")
    def test_later_denial_preserves_an_existing_assignment(self):
        self.restage_access_failure(pending=True)

    def restage_access_failure(self, pending):
        if pending:
            prior = self.send()
            self.assertIn(prior, self.run_cli("take", "--self", "b"))
        watcher = self.start()
        self.expect(watcher, "MONITORING")
        state = self.root / "state"
        mode = stat.S_IMODE(state.stat().st_mode)
        try:
            state.chmod(0o555)
            self.assertIn("NEW\t0", self.run_cli("check", "--self", "b"))
            self.assertEqual(self.run_cli("take", "--self", "b", "--describe"), "")
            self.assertEqual(json.loads(self.run_cli(*self.startup[:-1]))["owner"], "match")
            failure = self.run_cli(*self.startup, code=1)
            self.assertIn("FAIL\tSAMS_FOLDER", failure)
            self.assertIn("RESTART", failure)
        finally:
            state.chmod(mode)
        self.assertEqual(json.loads(self.run_cli(*self.startup))["stateWrite"], "ok")
        arrival = self.send()
        self.expect(watcher, "CODEX_QUEUE_RETURNED_OK")
        check = ("check", "--self", "b", "--describe", "--read", "--if-watcher", self.guard())
        before = self.record.read_bytes()
        try:
            state.chmod(0o555)
            denied = self.run_cli(*check, code=1)
            self.assertNotIn("Review this change", denied)
            self.assertIn("doctor", denied)
            self.assertIn("prior work", denied)
            self.assertIn("same guard", denied)
            self.assertEqual(self.record.read_bytes(), before)
        finally:
            state.chmod(mode)
        intake = self.run_cli(*check)
        self.assertIn(arrival, intake)
        self.assertIn("NEW\t1", intake)
        self.assertIn("PENDING\t" + str(1 + int(pending)), intake)
        self.assertIn("NEW\t0", self.run_cli(*check))
        key = prior if pending else arrival
        reply = self.run_cli("reply", "--self", "b", key, "--complete", body="Reviewed")
        self.assertIn("SENT\t", reply)
        self.assertIn("MARKED\t" + key, reply)
        self.assertIn("NEW\t1", self.action("check", who="a"))
        self.assertIn("NEW\t0", self.action("check", who="a"))
        if pending:
            self.assertIn(arrival, self.action("status"))
