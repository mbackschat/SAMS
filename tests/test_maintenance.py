"""One upgrade invocation with independently owned, live session jobs."""

from concurrent.futures import ThreadPoolExecutor
import json
import os
import re
import select
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from unittest.mock import patch

from mailbox_store import Store, configuration
from tests.python_tools import bare_path
from tests.test_upgrade import UpgradeFolder, software
from watch_inbox import live_record, locked_record, session_key


class MaintenanceTests(UpgradeFolder):
    def setUp(self):
        super().setUp()
        codex = self.base / "codex"
        codex.write_text('#!/bin/sh\nif [ "$2" = "--help" ]; then echo --resume; '
                         'else echo queued >> "$HOME/queued"; fi\n')
        codex.chmod(0o755)
        self.owners = {
            "a": dict(self.env, CLAUDE_CODE_SESSION_ID="author"),
            "b": dict(self.env, PATH=bare_path(self.base), CODEX_THREAD_ID="01234567-89ab-4cde-8012-3456789abcde"),
        }

    def status(self, who):
        return json.loads(subprocess.check_output(
            [sys.executable, "-B", self.folder / "scripts/mailbox.py", "status", "--self", who, "--watcher"],
            env=self.owners[who], timeout=5))

    def start(self, who, *, waiter=False, detection=False, automatic=False):
        args = ["watch_inbox.py", "--recipient", who, "--after-state"]
        if detection:
            args += ["--announce-start"]
        elif who == "a":
            args += ["--claude-wait" if waiter else "--claude"]
        else:
            args = ["codex_watch.py", "session", "--self", who]
            if not automatic:
                args.append("--queue-only")
        job = subprocess.Popen([sys.executable, "-IB", *args], cwd=self.folder / "scripts",
                               env=self.owners[who], stdout=subprocess.PIPE)
        self.addCleanup(self.stop, job)
        key = "waiterPid" if waiter else "sessionGuard" if who == "b" and not detection else "pid"
        deadline = time.monotonic() + 6
        while True:
            status = self.status(who)
            if status.get(key) == job.pid:
                break
            self.assertTrue(job.poll() is None and time.monotonic() < deadline, status)
            time.sleep(.05)
        if detection or who == "b":
            self.assertTrue(select.select([job.stdout], [], [], 6)[0])
            self.assertIn(b"MONITORING", job.stdout.readline())
        self.assertEqual(status["owner"], "match")
        return job

    @staticmethod
    def stop(job):
        if job.poll() is None:
            job.terminate()
        job.communicate(timeout=6)

    def upgrade(self, who="a", **kwargs):
        return self.run_upgrade(who, env=self.owners[who], **kwargs)

    def previous_protocol(self, value, *, installed=True):
        name = "scripts/watch_inbox.py"
        self.old[name], count = re.subn(rb'record\["maintenance"\] = [^\n]+',
                                        f'record["maintenance"] = {value}'.encode(), self.old[name])
        self.assertEqual(count, 1)
        if installed:
            (self.folder / name).write_bytes(self.old[name])
        self.previous["sha256"] = software.digest(self.old)
        self.publish(self.new)

    def test_only_the_older_codex_guard_restarts_in_a_shared_folder(self):
        self.previous_protocol(1)
        self.cli("send", "--self", "b", "--to", "a", "--subject", "keep", data=b"before")
        self.cli("take", "--self", "a")
        self.start("a")
        waiter = self.start("a", waiter=True)
        old = self.start("b")
        first = self.status("a")
        before = self.snapshot()
        with ThreadPoolExecutor(max_workers=2) as pool:
            peer, owner = pool.map(lambda who: self.upgrade(who, error=True), "ab")
        self.assertIn("Busy: b watcher", peer)
        self.assertNotIn("Stay stopped", peer)
        self.assertNotIn("YIELD_TO", peer)
        self.assertIn("WATCHER\t", owner)
        self.assertNotIn("WAIT_FOR", owner)
        self.assertEqual(before, self.snapshot())
        self.assertEqual(self.old, software.checkout(self.folder))
        self.stop(old)
        stopped = self.snapshot()
        output = self.upgrade("b")
        self.assertIn("RESUMED\ta", output)
        self.assertIn("VERIFIED", output)
        self.assertEqual(stopped, self.snapshot())
        self.assertEqual(first, self.status("a"))
        replacement = self.start("b")
        self.assertEqual(self.status("b")["sessionGuard"], replacement.pid)
        self.cli("send", "--self", "b", "--to", "a", "--subject", "fresh", data=b"after")
        self.assertIn(b"INBOX_CHANGED", waiter.communicate(timeout=6)[0])
        self.assertIn(b"NEW\t1", self.cli("check", "--self", "a"))
        self.assertIn(b"PENDING\t2", self.cli("status", "--self", "a", "--summary"))
        self.cli("send", "--self", "a", "--to", "b", "--subject", "reverse", data=b"latest")
        self.assertTrue(select.select([replacement.stdout], [], [], 6)[0])
        self.assertIn(b"CODEX_QUEUE_RETURNED_OK", replacement.stdout.readline())
        self.assertEqual((self.base / "queued").read_text(), "queued\n")
        self.assertIn(b"NEW\t1", self.cli("check", "--self", "b"))
        self.assertIn(b"NEW\t0", self.cli("check", "--self", "b"))

    def adapter(self, *, legacy=False):
        env = dict(self.env, SAMS_SESSION_ID="owned")
        scripts = self.folder / "scripts"
        if legacy:
            scripts = shutil.copytree(scripts, self.base / "old adapter")
            scanner = scripts / "watch_inbox.py"
            scanner.write_bytes(scanner.read_bytes().replace(b"MAINTENANCE_PROTOCOL = 1", b"MAINTENANCE_PROTOCOL = 0"))
        job = subprocess.Popen([sys.executable, "-IB", scripts / "watch_inbox.py", "--root", self.folder,
                               "--recipient", "a", "--after-state", "--notice-json", "--runtime", "pi",
                               "--owner-pid", str(os.getpid())], env=env, stdout=subprocess.PIPE,
                               stdin=subprocess.PIPE)
        self.addCleanup(self.stop, job)
        self.assertTrue(select.select([job.stdout], [], [], 5)[0])
        token = json.loads(job.stdout.readline())["generation"]
        return job, env, token

    def pause_legacy_adapter(self):
        adapter, env, token = self.adapter(legacy=True)
        job = subprocess.Popen([*self.command, "upgrade", self.folder, "a", "--if-watcher", token],
                               env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.addCleanup(self.stop, job)
        self.assertTrue(select.select([job.stdout, job.stderr], [], [], 8)[0])
        self.assertEqual(job.stdout.readline(), f"PAUSE\t{token}\n".encode())
        return job, adapter, token

    def test_legacy_adapter_can_release_its_job_without_restarting_a_compatible_peer(self):
        self.start("b")
        previous = self.status("b")
        job, adapter, token = self.pause_legacy_adapter()
        self.stop(adapter)
        output, error = job.communicate((token + "\n").encode(), timeout=12)
        self.assertEqual(job.returncode, 0, error)
        self.assertIn(b"RESUMED\tb\n", output)
        self.assertIn(b"VERIFIED", output)
        self.assertEqual(self.status("b"), previous)
        self.assertEqual(software.checkout(self.folder), self.new)
        _, _, next_token = self.adapter()
        self.assertNotEqual(token, next_token)

    def test_legacy_adapter_pause_rechecks_parked_jobs_before_replacement(self):
        peer = self.start("b")
        job, adapter, token = self.pause_legacy_adapter()
        self.stop(peer)
        self.stop(adapter)
        output, error = job.communicate((token + "\n").encode(), timeout=12)
        self.assertNotEqual(job.returncode, 0)
        self.assertIn(b"Monitoring changed for b", error)
        self.assertNotIn(b"UPGRADED", output)
        self.assertIn(f"RESTORED\t{token}".encode(), output)
        self.assertEqual(software.checkout(self.folder), self.old)
        self.assertFalse((self.folder / ".sams-upgrade").exists())

    def test_adapter_can_repeat_interrupted_upgrade_under_the_same_lease(self):
        job, env, token = self.adapter()

        def invoke(launcher):
            return subprocess.run([*launcher, "upgrade", self.folder, "a", "--if-watcher", token],
                                  env=env, capture_output=True, text=True, timeout=12)

        interrupted = invoke(self.fail_after_move(4, "os._exit(79)"))
        self.assertEqual(interrupted.returncode, 79, interrupted)
        restored = invoke(self.command)
        self.assertNotEqual(restored.returncode, 0)
        self.assertIn("ROLLED_BACK", restored.stderr)
        self.assertEqual(self.old, software.checkout(self.folder))
        done = invoke(self.command)
        self.assertEqual(done.returncode, 0, done)
        self.assertIn("RESUMED\ta", done.stdout)
        self.assertIn("VERIFIED", done.stdout)
        self.assertIsNone(job.poll())

    def test_one_request_upgrades_both_and_preserves_a_paused_third_session(self):
        self.cli("add", "--participants", "c")
        self.cli("checkpoint", "--self", "c", "--stdin", data=b"Paused by owner")
        self.cli("send", "--self", "b", "--to", "a", "--subject", "pending", data=b"keep")
        self.cli("take", "--self", "a")
        self.start("b")
        self.start("a")
        waiter = self.start("a", waiter=True)
        before = self.snapshot()
        watchers = [self.status(who) for who in "ab"]
        result = self.upgrade("b")
        self.assertIn("VERIFIED", result)
        self.assertIn("RESUMED\ta\tb", result)
        self.assertNotIn("Watchers stopped", result)
        self.assertEqual(self.new, software.checkout(self.folder))
        self.assertEqual(before, self.snapshot())
        self.assertEqual(watchers, [self.status(who) for who in "ab"])
        self.assertEqual(json.loads(self.cli("status", "--self", "c", "--watcher")), {"state": "stopped"})
        self.assertIn(b"PENDING\t1", self.cli("status", "--self", "a", "--summary"))
        self.cli("send", "--self", "b", "--to", "a", "--subject", "fresh", data=b"new")
        self.assertIn(b"INBOX_CHANGED", waiter.communicate(timeout=6)[0])
        self.assertIn(b"NEW\t1", self.cli("check", "--self", "a"))
        self.assertIn(b"NEW\t0", self.cli("check", "--self", "a"))

    def test_simultaneous_requests_install_once_and_keep_an_unread_notice(self):
        self.start("a")
        self.start("b")
        waiter = self.start("a", waiter=True)
        self.cli("send", "--self", "b", "--to", "a", "--subject", "unread", data=b"one")
        self.assertIn(b"INBOX_CHANGED", waiter.communicate(timeout=6)[0])
        with ThreadPoolExecutor(2) as pool:
            result = "".join(pool.map(self.upgrade, "ba"))
        self.assertEqual(result.count("UPGRADED"), 1)
        self.assertEqual(result.count("CURRENT"), 1)
        self.assertEqual(len(list(self.folder.glob(".sams-backup-*"))), 1)
        self.assertIn(b"INBOX_CHANGED", self.start_unread_waiter())
        self.assertIn(b"NEW\t1", self.cli("check", "--self", "a"))
        self.assertIn(b"NEW\t0", self.cli("check", "--self", "a"))

    def start_unread_waiter(self):
        return subprocess.check_output([sys.executable, "-IB", self.folder / "scripts/watch_inbox.py",
                                        "--recipient", "a", "--after-state", "--claude-wait"],
                                       env=self.owners["a"], timeout=6)

    def test_rollback_and_crash_recovery_keep_the_same_live_watchers(self):
        self.start("a")
        self.start("a", waiter=True)
        self.start("b")
        original = [self.status(who) for who in "ab"]
        result = self.upgrade(launcher=self.fail_after_move(3, "raise OSError('injected')"), error=True)
        self.assertIn("ROLLED_BACK", result)
        self.assertEqual(original, [self.status(who) for who in "ab"])
        self.upgrade(launcher=self.fail_after_move(4, "os._exit(79)"), error=True)
        self.assertTrue((self.folder / ".sams-upgrade").exists())
        self.assertIn("different conversation", self.upgrade("b", error=True))
        self.assertIn("ROLLED_BACK", self.upgrade(error=True))
        self.assertEqual(original, [self.status(who) for who in "ab"])
        self.assertEqual(software.checkout(self.folder), self.old)
        self.assertIn("VERIFIED", self.upgrade())
        self.assertEqual(original, [self.status(who) for who in "ab"])

    def test_unresponsive_peer_cannot_be_substituted_by_a_stale_ack(self):
        self.start("a")
        job = self.start("b", detection=True)
        job.send_signal(signal.SIGSTOP)
        try:
            path = self.folder / "state/b/maintenance.json"
            path.write_text('{"request":"stale"}')
            self.assertIn("timed out", self.upgrade(error=True))
            self.assertEqual(self.old, software.checkout(self.folder))
            self.assertFalse((self.folder / ".sams-maintenance").exists())
        finally:
            job.send_signal(signal.SIGCONT)
        self.assertIn("RESUMED", self.upgrade())

    def test_wrong_owner_never_starts_maintenance(self):
        self.start("a")
        self.start("b")
        result = self.run_upgrade("b", env=self.owners["a"], error=True)
        self.assertIn("owning session", result)
        self.assertNotIn("RESUMED", result)
        self.assertEqual(self.old, software.checkout(self.folder))

    def test_release_during_marker_lookup_is_not_a_watcher_failure(self):
        path = self.folder / ".sams-maintenance"
        path.write_text("{}")
        original = Path.is_file

        def release(item):
            if item == path:
                item.unlink(missing_ok=True)
            return original(item)

        with patch.object(Path, "is_file", release):
            self.assertIsNone(live_record(path))
        path.unlink(missing_ok=True)
        path.symlink_to(self.folder / "README.md")
        with self.assertRaises((OSError, ValueError)):
            live_record(path)

    def test_inactive_requester_does_not_start_a_watcher_or_need_a_peer_prompt(self):
        self.start("b")
        original = self.status("b")
        result = self.upgrade()
        self.assertIn("RESUMED\tb", result)
        self.assertIn("MONITOR\ta\tstopped", result)
        self.assertIn("MONITOR\ta\tstopped", self.upgrade())
        self.assertEqual(original, self.status("b"))
        self.assertEqual(self.status("a"), {"state": "stopped"})

    def test_detector_resuming_is_not_evidence_of_claude_wake(self):
        self.start("a")
        for result in (self.upgrade(), self.upgrade()):
            self.assertIn("MONITOR\ta\trunning\tclaude\tmatch\tdetection-only", result)
            self.assertIn("WAIT", result)
        self.start("a", waiter=True)
        self.assertIn("MONITOR\ta\trunning\tclaude\tmatch\tconfigured", self.upgrade())

    def test_current_software_does_not_hide_an_older_supervisor(self):
        self.previous_protocol(1)
        self.publish(self.old)
        original = self.start("b")
        status = self.status("b")
        self.assertTrue(status["restartRequired"])
        result = self.upgrade("b")
        self.assertIn("CURRENT", result)
        self.assertIn("RESTART_REQUIRED", result)
        self.assertNotIn("Leave monitoring unchanged", result)
        peer = self.upgrade("a")
        self.assertIn("RESTART_REQUIRED\tb", peer)
        self.assertNotIn(str(original.pid), peer)
        self.assertIsNone(original.poll())

    def test_upgrade_reports_why_automatic_delivery_waits_for_idle(self):
        guard = self.start("b", automatic=True)
        self.cli("send", "--self", "a", "--to", "b", "--subject", "queued", data=b"keep")
        self.assertTrue(select.select([guard.stdout], [], [], 6)[0])
        self.assertIn(b"CODEX_QUEUE_RETURNED_OK", guard.stdout.readline())
        status = self.status("b")
        self.assertEqual(status["wakeEvidence"]["queueOnlyReason"], status["queueOnlyReason"])
        before = self.snapshot()
        for action in ("UPGRADED", "CURRENT"):
            result = self.upgrade("b")
            self.assertIn(action, result)
            self.assertIn("idle-only\t" + status["queueOnlyReason"], result)
            self.assertNotIn("active-turn", result)
            self.assertEqual(before, self.snapshot())
        self.assertEqual((self.base / "queued").read_text(), "queued\n")

    def test_current_distinguishes_a_fixed_interval_codex_job_from_a_legacy_one(self):
        self.publish(self.old)
        store = Store(self.folder, "b", configuration(self.folder))
        with patch.dict(os.environ, self.owners["b"], clear=True):
            previous = dict(exchange=store.exchange_id, recipient="b", pid=os.getpid(), mode="codex",
                            session=session_key(store, "codex"), activeTurn=True)
        with locked_record(store.directory / "watcher.json", previous):
            self.assertTrue(self.status("b")["restartRequired"])
            result = self.upgrade("b")
            self.assertIn("RESTART_REQUIRED", result)
            self.assertNotIn("active-turn", result)
            self.assertIn("RESTART_REQUIRED\tb", self.upgrade("a"))
        env = dict(self.owners["b"], MAILBOX_CODEX_THREAD_ID=self.owners["b"]["CODEX_THREAD_ID"])
        scripts = self.folder / "scripts"
        job = subprocess.Popen([sys.executable, "-IB", scripts / "watch_inbox.py", "--recipient", "b",
                                "--after-state", "--notify", scripts / "notify_codex.py", "--interval", "30",
                                "--announce-start"], env=env, stdout=subprocess.PIPE)
        self.addCleanup(self.stop, job)
        self.assertTrue(select.select([job.stdout], [], [], 5)[0])
        self.assertIn(b"MONITORING", job.stdout.readline())
        self.assertNotIn("restartRequired", self.status("b"))
        self.assertNotIn("RESTART_REQUIRED", self.upgrade("b"))
        self.assertNotIn("RESTART_REQUIRED", self.upgrade("a"))
        self.assertNotIn("instance", live_record(store.directory / "watcher.json"))

    def test_old_replica_scanners_need_new_code_before_their_first_import(self):
        self.env.update(PATH=os.environ["PATH"], GIT_ALLOW_PROTOCOL="file", GIT_CONFIG_NOSYSTEM="1")
        self.owners["a"].update(self.env)
        remote = self.base / "messages.git"
        subprocess.run(["git", "init", "-q", "--bare", remote], check=True, env=self.env, timeout=5)
        cloud = self.base / "cloud"
        cloud.mkdir()
        legacy = self.base / "old.git"
        subprocess.run(["git", "init", "-q", "--bare", legacy], check=True, env=self.env, timeout=5)
        for storage, protocol, mode in (
                ("remote", 1, ["--remote", str(remote)]),
                ("owncloud", 1, ["--owncloud", cloud / "review", "--share", "review"]),
                ("onedrive", 2, ["--onedrive", cloud / "team", "--share", "team"]),
                ("remote3", 3, ["--remote", str(legacy)]),
                ("sync3", 3, ["--owncloud", cloud / "batch", "--share", "batch"])):
            with self.subTest(storage=storage):
                self.previous_protocol(protocol, installed=False)
                self.folder = self.base / storage
                self.publish(self.old)
                subprocess.run([*self.command, "create", self.folder, "a", "b", *mode, "--monitor", "off"],
                               env=self.env, stdout=subprocess.PIPE, check=True, timeout=12)
                self.publish(self.new)
                job = self.start("a", detection=True)
                self.assertTrue(self.status("a").get("restartRequired"))
                self.assertIn("WATCHER\t", self.upgrade(error=True))
                self.assertEqual(self.old, software.checkout(self.folder))
                self.stop(job)
                self.assertIn("VERIFIED", self.upgrade())
                current = self.start("a", detection=True)
                self.assertEqual(self.status("a")["owner"], "match")
                self.stop(current)

    def test_active_history_and_replica_watchers_keep_their_bindings(self):
        self.env.update(PATH=os.environ["PATH"], GIT_ALLOW_PROTOCOL="file", GIT_CONFIG_NOSYSTEM="1")
        self.owners["a"].update(self.env)
        remote = self.base / "messages.git"
        subprocess.run(["git", "init", "-q", "--bare", remote], check=True, env=self.env, timeout=5)
        cloud = self.base / "cloud"
        cloud.mkdir()
        for storage, mode in (("history", ["--history"]), ("remote", ["--remote", str(remote)]),
                              ("owncloud", ["--owncloud", cloud / "review", "--share", "review"]),
                              ("onedrive", ["--onedrive", cloud / "team", "--share", "team"])):
            with self.subTest(storage=storage):
                self.folder = self.base / storage
                self.publish(self.old)
                subprocess.run([*self.command, "create", self.folder, "a", "b", *mode, "--monitor", "off"],
                               env=self.env, stdout=subprocess.PIPE, check=True, timeout=12)
                self.publish(self.new)
                job = self.start("a", detection=True)
                before = self.status("a")
                self.assertIn("RESUMED\ta", self.upgrade())
                self.assertEqual(before, self.status("a"))
                self.stop(job)
                self.assertIn(b"OK\tPAYLOAD", self.cli("doctor", "--self", "a", "--audit"))

    def test_new_watcher_cannot_enter_during_handoff(self):
        request = dict(exchange="other", token="upgrade", instances=[], resume=False)
        with locked_record(self.folder / ".sams-maintenance", request):
            job = subprocess.Popen([sys.executable, "-IB", self.folder / "scripts/watch_inbox.py",
                                    "--recipient", "a", "--after-state", "--announce-start"],
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=self.owners["a"])
            self.addCleanup(self.stop, job)
            self.assertTrue(select.select([job.stdout, job.stderr], [], [], 5)[0])
            self.assertEqual(job.stdout.readline(), b"")
            self.assertIn(b"maintenance", job.stderr.read())
            self.assertNotEqual(job.wait(timeout=5), 0)

    def test_accepted_guarded_notice_remains_valid_while_peer_is_parking(self):
        self.cli("send", "--self", "a", "--to", "b", "--subject", "accepted", data=b"one")
        job = subprocess.Popen([sys.executable, "-IB", self.folder / "scripts/watch_inbox.py",
                                "--recipient", "b", "--after-state", "--notice-json", "--runtime", "pi"],
                               env=dict(self.env, SAMS_SESSION_ID="busy"), stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, bufsize=0)
        self.addCleanup(self.stop, job)
        self.assertTrue(select.select([job.stdout], [], [], 5)[0])
        token = json.loads(job.stdout.readline())["generation"]
        self.assertTrue(select.select([job.stdout], [], [], 5)[0])
        self.assertEqual(json.loads(job.stdout.readline())["event"], "arrival")
        info = live_record(self.folder / "state/b/watcher.json")
        request = dict(exchange=info["exchange"], token="upgrade", instances=[info["instance"]], resume=False)
        with locked_record(self.folder / ".sams-maintenance", request):
            job.stdin.write(b"ok\n")
            deadline = time.monotonic() + 5
            while self.status("b")["state"] != "maintenance":
                self.assertLess(time.monotonic(), deadline)
                time.sleep(.05)
            self.assertIn(b"NEW\t1", self.cli("check", "--self", "b", "--if-watcher", token))
        self.assertIn(b"NEW\t0", self.cli("check", "--self", "b", "--if-watcher", token))

    def test_session_loss_during_replacement_never_claims_verified_monitoring(self):
        self.start("a")
        peer = self.start("b", detection=True)
        harness = self.fail_after_move(8, f"os.kill({peer.pid}, 15); __import__('time').sleep(.2)")
        result = self.upgrade(launcher=harness, error=True)
        self.assertNotIn("VERIFIED", result)
        self.assertNotIn("RESUMED", result)
        self.assertIn("UPGRADED", result)
        self.assertIn("Monitoring changed for b", result)
        self.assertEqual(self.new, software.checkout(self.folder))
        self.assertEqual(self.status("a")["state"], "running")
        self.assertEqual(self.status("b")["state"], "stopped")
