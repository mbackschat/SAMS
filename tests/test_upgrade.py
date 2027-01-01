"""Upgrade an installed conversation in place, without credentials or network access."""

import fcntl
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

from tests.test_setup_command import SKILL, SOURCE, software


class UpgradeFolder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.folder = self.base / "local conversation"
        self.market = self.base / ".codex/.tmp/marketplaces/sams"
        self.env = dict(HOME=str(self.base), PATH="")
        self.skill = self.base / "skill"
        shutil.copytree(SKILL, self.skill)
        self.command = [sys.executable, "-ISB", str(self.skill / "scripts/setup.py")]
        self.pins = self.skill / "scripts/software.json"
        self.new = software.checkout(SOURCE)
        self.old = dict(self.new)
        # Revisions can share a version. The updater must compare all shipped bytes.
        self.old["docs/PLAYBOOK.md"] += b"\nPrevious guide\n"
        self.old["scripts/mailbox_cli.py"] += b"\n# Previous runtime\n"
        for name, data in self.old.items():
            path = self.market / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        self.previous = dict(commit="a" * 40, sha256=software.digest(self.old))
        self.pins.write_text(json.dumps([self.previous]))
        self.create()
        self.publish(self.new)

    def create(self):
        subprocess.run([*self.command, "create", self.folder, "a", "b", "--monitor", "off"],
                       env=self.env, stdout=subprocess.PIPE, check=True, timeout=10)

    def publish(self, files):
        for name, data in files.items():
            (self.market / name).write_bytes(data)
        self.pins.write_text(json.dumps([dict(commit="b" * 40, sha256=software.digest(files)), self.previous]))

    def run_upgrade(self, who="a", *, error=False, launcher=None, env=None):
        proc = subprocess.run([*(launcher or self.command), "upgrade", self.folder, who],
                              env=self.env if env is None else env, cwd=self.base, capture_output=True, timeout=15, text=True)
        self.assertEqual(proc.returncode != 0, error, proc)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertLess(len(proc.stdout + proc.stderr), 1024)
        return proc.stdout + proc.stderr

    def snapshot(self):
        return {p.relative_to(self.folder): p.read_bytes() for name in ("inboxes", "state", "material")
                for p in (self.folder / name).rglob("*") if p.is_file()}

    def cli(self, *args, data=b""):
        return subprocess.check_output([sys.executable, "-B", self.folder / "scripts/mailbox.py", *args],
                                       cwd=self.base, env=self.env, input=data, timeout=10)

    def fail_after_move(self, number, failure):
        harness = self.base / "interrupt.py"
        harness.write_text(f"""import os, runpy, sys
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[1]).parent))
import upgrade
real = upgrade.move
moves = 0
def move(source, target):
    global moves
    real(source, target)
    moves += 1
    if moves == {number}:
        {failure}
upgrade.move = move
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
""")
        return [sys.executable, "-ISB", harness, self.command[-1]]

    def legacy_watchers(self):
        name = "scripts/watch_inbox.py"
        self.old[name] = self.old[name].replace(b"MAINTENANCE_PROTOCOL = 1", b"MAINTENANCE_PROTOCOL = 0")
        (self.folder / name).write_bytes(self.old[name])
        self.previous["sha256"] = software.digest(self.old)
        self.publish(self.new)


class UpgradeTests(UpgradeFolder):

    def test_closed_folder_cannot_be_upgraded_or_reactivated(self):
        self.cli("close", "--self", "a")
        before = self.snapshot()
        self.assertIn("closed", self.run_upgrade(error=True).lower())
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(software.checkout(self.folder), self.old)
        self.cli("reopen", "--self", "a")
        self.assertIn("VERIFIED", self.run_upgrade())

    def test_upgrades_once_offline_preserving_unread_pending_attachments_and_pauses(self):
        attachment = self.base / "file.bin"
        attachment.write_bytes(b"\x00\xff")
        for index in range(2):
            self.cli("send", "--self", "b", "--to", "a", "--subject", str(index),
                     "--attach", attachment, data=b"message")
            if not index:
                self.cli("take", "--self", "a")
        self.cli("checkpoint", "--self", "a", "--stdin", data=b"Paused by owner")
        before = self.snapshot()
        result = self.run_upgrade()
        self.assertIn("UPGRADED", result)
        self.assertIn("BACKUP", result)
        self.assertIn("CURRENT", self.run_upgrade())
        self.assertEqual(self.new, software.checkout(self.folder))
        backup, = self.folder.glob(".sams-backup-*")
        self.assertEqual(self.old, software.checkout(backup / "old"))
        self.assertTrue(os.access(self.folder / "scripts/notify_codex.py", os.X_OK))
        self.assertEqual(before, self.snapshot())
        self.assertIn(b"PENDING\t1", self.cli("doctor", "--self", "a", "--audit"))
        self.assertIn(b"stopped", self.cli("status", "--self", "a", "--watcher"))

    def test_blocks_foreign_or_busy_participant_and_concurrent_upgrades(self):
        self.assertIn("Participant", self.run_upgrade("unknown", error=True))
        for path in (self.folder, self.folder / "state/b", self.folder / "state/b/watcher.lock",
                     self.folder / "state/a/claude-waiter.lock"):
            path.mkdir(exist_ok=True)
            fd = os.open(path, os.O_RDONLY)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX)
                self.assertIn("Busy", self.run_upgrade(error=True))
            finally:
                os.close(fd)
            self.assertEqual(self.old, software.checkout(self.folder))

    def test_rejects_modified_unrecognized_or_linked_sources_and_broken_records(self):
        for rel in ("docs/PLAYBOOK.md", "scripts/mailbox.py", "docs/extra.md", "scripts/shadow.py"):
            path = self.folder / rel
            path.write_bytes(b"raise RuntimeError('untrusted')\n")
            self.assertIn("software", self.run_upgrade(error=True))
            self.assertEqual(path.read_bytes(), b"raise RuntimeError('untrusted')\n")
            if rel in self.old:
                path.write_bytes(self.old[rel])
            else:
                path.unlink()
        doc = self.folder / "README.md"
        doc.unlink()
        doc.symlink_to(self.market / "README.md")
        self.run_upgrade(error=True)
        self.assertTrue(doc.is_symlink())
        doc.unlink()
        doc.write_bytes(self.old["README.md"])
        (self.folder / "state/a.json").write_text("{}")
        self.assertIn("RECORDS", self.run_upgrade(error=True))
        self.assertEqual(self.old, software.checkout(self.folder))

    def test_rejects_missing_candidate_and_downgrade(self):
        (self.market / "README.md").unlink()
        self.assertIn("--download", self.run_upgrade(error=True))
        self.publish(dict(self.new, **{"scripts/mailbox_version.py": b'VERSION = "0.1.0"\n'}))
        self.assertIn("downgrade", self.run_upgrade(error=True))
        self.assertEqual(self.old, software.checkout(self.folder))

    def test_upgrade_route_is_explicit_and_distinct_from_setup_or_update_checks(self):
        skill = (SKILL / "SKILL.md").read_text()
        self.assertIn("Update SAMS", skill.split("---")[1])
        self.assertIn("upgrade FOLDER SELF", skill.split("python3 -ISB <skill>/scripts/setup.py`")[1])
        self.assertIn("UPGRADE.md", skill)
        handoff = (SKILL / "UPGRADE.md").read_text()
        for term in ("No extra pause prompt", "owner=match", "Ctrl-C", "TaskStop", "Preserve prior pauses"):
            self.assertIn(term, handoff)
        for directive in ("WAIT_FOR", "YIELD_TO", "RESTART_REQUIRED"):
            for guide in (skill, handoff, (SOURCE / "docs/PLAYBOOK.md").read_text()):
                self.assertIn(directive, guide)
        for guide in (skill, handoff):
            self.assertIn("RESUMED", guide)
        for guide in (handoff, (SOURCE / "docs/PLAYBOOK.md").read_text()):
            self.assertIn("STALE_SKILL", guide)
        for guide in (skill, handoff, (SOURCE / "docs/runtimes/QUICKSTART.md").read_text()):
            self.assertIn("tty=true", guide)
        for doc in ("README.md", "docs/PLAYBOOK.md"):
            text = (SOURCE / doc).read_text()
            self.assertIn("Update SAMS", text)
            self.assertIn("one session", text)
            self.assertIn("1.13.1", text)
            self.assertIn("Pause SAMS for an upgrade", text)
            self.assertIn("Resume SAMS", text)
            self.assertNotIn("No separate pause prompt is needed.", text)
        for guide in (SKILL / "SKILL.md", SKILL / "UPGRADE.md", SOURCE / "README.md",
                      SOURCE / "docs/PLAYBOOK.md", SOURCE / "docs/runtimes/PI.md", SOURCE / "docs/runtimes/OPENCODE.md"):
            self.assertIn("/sams-upgrade", guide.read_text())

    def test_adapter_handoff_rejects_stale_wrong_session_and_unconfirmed_stop(self):
        self.legacy_watchers()
        self.env["SAMS_SESSION_ID"] = "owned"
        with subprocess.Popen([sys.executable, "-IB", self.folder / "scripts/watch_inbox.py",
                               "--recipient", "a", "--after-state", "--notice-json", "--runtime", "pi",
                               "--owner-pid", str(os.getpid())], env=self.env, stdout=subprocess.PIPE,
                              stdin=subprocess.PIPE, text=True) as job:
            try:
                self.assertTrue(select.select([job.stdout], [], [], 5)[0])
                generation = json.loads(job.stdout.readline())["generation"]
                for session, token, reply, expected in (("foreign", generation, "", "owning session"),
                                                         ("owned", "stale", "", "Stale"),
                                                         ("owned", generation, "no\n", "did not confirm"),
                                                         ("owned", generation, generation + "\n", "Busy")):
                    result = subprocess.run([*self.command, "upgrade", self.folder, "a", "--if-watcher", token],
                                            env=dict(self.env, SAMS_SESSION_ID=session), input=reply,
                                            text=True, capture_output=True, timeout=7)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(expected, result.stderr)
                    self.assertEqual("PAUSE\t" in result.stdout, bool(reply))
                    self.assertIsNone(job.poll())
                    self.assertEqual(software.checkout(self.folder), self.old)
            finally:
                if job.poll() is None:
                    job.send_signal(signal.SIGINT)
                job.wait(timeout=5)

    def test_three_adapters_keep_one_updater_as_peers_pause(self):
        self.legacy_watchers()
        self.cli("add", "--participants", "c")
        jobs = {}

        def stop(job):
            if job.poll() is None:
                job.send_signal(signal.SIGINT)
            job.communicate(timeout=5)

        def request(who):
            job, env, token = jobs[who]
            result = subprocess.run([*self.command, "upgrade", self.folder, who, "--if-watcher", token],
                                    env=env, input="", text=True, capture_output=True, timeout=7)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("PAUSE\t", result.stdout)
            self.assertIsNone(job.poll())
            return result.stderr

        for who, mode in (("c", "pi"), ("b", "opencode"), ("a", "pi")):
            env = dict(self.env, SAMS_SESSION_ID="owner-" + who)
            job = subprocess.Popen([sys.executable, "-IB", self.folder / "scripts/watch_inbox.py",
                                    "--recipient", who, "--after-state", "--notice-json", "--runtime", mode,
                                    "--owner-pid", str(os.getpid())], env=env, stdout=subprocess.PIPE)
            self.addCleanup(stop, job)
            self.assertTrue(select.select([job.stdout], [], [], 5)[0])
            jobs[who] = job, env, json.loads(job.stdout.readline())["generation"]
        self.assertIn("Ask b, c to pause", request("a"))
        for who in ("b", "c"):
            result = request(who)
            self.assertIn("a coordinates", result)
            self.assertIn(f"/sams-stop-folder {self.folder}", result)
            stop(jobs[who][0])
        self.assertEqual(self.old, software.checkout(self.folder))

    def test_caught_failure_restores_software_and_handles_backup_collision(self):
        before = self.snapshot()
        for step in (1, 3, 7, 9):
            with self.subTest(step=step):
                result = self.run_upgrade(error=True, launcher=self.fail_after_move(step, "raise OSError('injected')"))
                self.assertIn("ROLLED_BACK", result)
                self.assertFalse((self.folder / ".sams-upgrade").exists())
                self.assertEqual(self.old, software.checkout(self.folder))
                self.assertEqual(before, self.snapshot())
        collision = self.folder / (".sams-backup-" + self.previous["commit"])
        collision.write_text("original")
        self.assertIn("backup", self.run_upgrade(error=True))
        self.assertEqual(collision.read_text(), "original")
        self.assertEqual(self.old, software.checkout(self.folder))

    def test_abrupt_exit_recovers_each_boundary_offline_with_the_same_identity_only(self):
        before = self.snapshot()
        for step in range(1, 10):
            with self.subTest(step=step):
                result = self.run_upgrade(error=True, launcher=self.fail_after_move(step, "os._exit(79)"))
                self.assertEqual(result, "")
                self.assertTrue((self.folder / ".sams-upgrade").exists())
                offline = self.base / "offline"
                self.market.rename(offline)
                try:
                    self.assertIn("different conversation", self.run_upgrade("b", error=True))
                    self.assertIn("ROLLED_BACK", self.run_upgrade(error=True))
                finally:
                    offline.rename(self.market)
                self.assertEqual(self.old, software.checkout(self.folder))
                self.assertEqual(self.snapshot(), before)
        self.assertIn("UPGRADED", self.run_upgrade())

    def test_current_works_offline_and_requires_a_working_notification_hook(self):
        self.run_upgrade()
        self.market.rename(self.base / "offline")
        self.assertIn("CURRENT", self.run_upgrade())
        (self.folder / "scripts/notify_codex.py").chmod(0o600)
        self.assertIn("executable", self.run_upgrade(error=True))

    def test_prevents_upgrade_in_checkout_or_nested_conversation(self):
        for name in (".git", "state/exchange/config.json"):
            path = self.base / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
            try:
                self.assertIn("outside", self.run_upgrade(error=True))
            finally:
                path.unlink()
        self.assertEqual(self.old, software.checkout(self.folder))

    def test_running_peer_blocks_changes_and_current_never_disturbs_a_live_job(self):
        for current in (False, True):
            with subprocess.Popen([sys.executable, "-IB", self.folder / "scripts/watch_inbox.py",
                                   "--recipient", "b", "--after-state", "--announce-start"],
                                  env=self.env, stdout=subprocess.PIPE) as job:
                try:
                    self.assertTrue(select.select([job.stdout], [], [], 5)[0])
                    self.assertIn(b"MONITORING", job.stdout.readline())
                    result = self.run_upgrade(error=not current)
                    self.assertIn("CURRENT" if current else "Busy: b watcher", result)
                    if not current:
                        self.assertNotIn(str(job.pid), result)
                        self.assertIn("other session", result)
                    self.assertIsNone(job.poll())
                finally:
                    if job.poll() is None:
                        job.send_signal(signal.SIGINT)
                    self.assertEqual(job.wait(timeout=5), 0)
            if not current:
                self.assertEqual(self.old, software.checkout(self.folder))
                self.assertIn("UPGRADED", self.run_upgrade())

    def test_claude_and_codex_agree_on_one_upgrade_in_either_order_and_concurrently(self):
        self.legacy_watchers()
        codex = self.base / "codex"
        codex.write_text('#!/bin/sh\n[ "$2" = "--help" ] && echo --resume\n')
        codex.chmod(0o755)
        from tests.python_tools import bare_path
        env = {"a": dict(self.env, CLAUDE_CODE_SESSION_ID="author"),
               "b": dict(self.env, PATH=bare_path(self.base), CODEX_THREAD_ID="01234567-89ab-4cde-8012-3456789abcde")}

        def stop(job):
            if job.poll() is None:
                job.send_signal(signal.SIGINT)
                job.communicate(timeout=6)
            self.assertEqual(job.returncode, 0)

        def start(who, *, waiter=False):
            args = (["watch_inbox.py", "--recipient", who, "--after-state", "--claude-wait" if waiter else "--claude"]
                    if who == "a" else ["codex_watch.py", "session", "--self", who, "--queue-only"])
            job = subprocess.Popen([sys.executable, "-IB", *args], cwd=self.folder / "scripts",
                                   env=env[who], stdout=subprocess.PIPE)
            self.addCleanup(stop, job)
            if who == "a":
                deadline = time.monotonic() + 6
                while True:
                    status = json.loads(subprocess.check_output([sys.executable, "-B", self.folder / "scripts/mailbox.py",
                        "status", "--self", who, "--watcher"], env=env[who], timeout=5))
                    if status.get("waiterPid" if waiter else "pid") == job.pid:
                        break
                    self.assertTrue(job.poll() is None and time.monotonic() < deadline)
                    time.sleep(.05)
            else:
                self.assertTrue(select.select([job.stdout], [], [], 6)[0])
                status = json.loads(job.stdout.readline().split(b"\t")[1])
                self.assertEqual(status["sessionGuard"], job.pid)
            self.assertEqual(status["owner"], "match")
            if waiter or who == "b":
                self.assertEqual(status["wake"], "configured")
            return job

        def request(who):
            return self.run_upgrade(who, env=env[who], error=True)

        self.cli("send", "--self", "b", "--to", "a", "--subject", "pending", data=b"keep")
        self.cli("take", "--self", "a")
        jobs = {who: start(who) for who in ("b", "a")}
        before = self.snapshot()
        for order in ("ab", "ba", "simultaneous"):
            with self.subTest(order=order):
                if order == "simultaneous":
                    with ThreadPoolExecutor(2) as pool:
                        results = dict(zip("ab", pool.map(request, "ab")))
                else:
                    results = {who: request(who) for who in order}
                self.assertIn("WAIT_FOR\tb", results["a"])
                self.assertIn("YIELD_TO\ta", results["b"])
                self.assertNotIn("WATCHER\t", results["a"])
                self.assertNotIn(str(jobs["b"].pid), results["a"])
                self.assertNotIn(str(jobs["a"].pid), results["b"])
                self.assertEqual(self.snapshot(), before)
                self.assertTrue(all(job.poll() is None for job in jobs.values()))
        wrong = self.run_upgrade("b", env=env["a"], error=True)
        self.assertNotIn("YIELD_TO", wrong)
        self.assertNotIn("WATCHER\t", wrong)
        stop(jobs["b"])
        self.assertNotIn("WATCHER\t", request("b"))
        self.assertIn("WATCHER\t", request("a"))
        stop(jobs["a"])
        self.assertIn("VERIFIED", self.run_upgrade("a", env=env["a"]))
        self.assertEqual(len(list(self.folder.glob(".sams-backup-*"))), 1)
        start("a")
        start("b")
        waiter = start("a", waiter=True)
        for who in env:
            self.assertIn("CURRENT", self.run_upgrade(who, env=env[who]))
        self.assertIn(b"PENDING\t1", self.cli("status", "--self", "a", "--summary"))
        self.cli("send", "--self", "b", "--to", "a", "--subject", "after upgrade", data=b"new")
        notice, _ = waiter.communicate(timeout=6)
        self.assertEqual(waiter.returncode, 0)
        self.assertIn(b"INBOX_CHANGED\t", notice)
        self.assertIn(b"REARM\t", notice)
        self.assertIn(b"NEW\t1", self.cli("check", "--self", "a"))
        self.assertIn(b"NEW\t0", self.cli("check", "--self", "a"))

    def test_upgrade_preserves_local_history_remote_git_and_synced_replicas(self):
        self.env.update(PATH=os.environ["PATH"], GIT_ALLOW_PROTOCOL="file", GIT_CONFIG_NOSYSTEM="1")
        remote = self.base / "messages.git"
        subprocess.run(["git", "init", "-q", "--bare", remote], check=True, env=self.env, timeout=5)
        sync = self.base / "cloud"
        sync.mkdir()

        def transport():
            return {p: p.read_bytes() for folder in (sync, remote) for p in folder.rglob("*") if p.is_file()}

        modes = {"history": ["--history"], "remote": ["--remote", str(remote)],
                 "owncloud": ["--owncloud", sync / "share", "--share", "share"],
                 "onedrive": ["--onedrive", sync / "work", "--share", "work"]}
        for storage, mode in modes.items():
            with self.subTest(storage=storage):
                self.folder = self.base / storage
                self.publish(self.old)
                subprocess.run([*self.command, "create", self.folder, "a", "b", *mode, "--monitor", "off"],
                               env=self.env, stdout=subprocess.PIPE, check=True, timeout=12)
                self.publish(self.new)
                self.cli("send", "--self", "a", "--to", "b", "--subject", "test", data=b"message")
                before = self.snapshot()
                original = transport()
                if storage != "history":
                    self.run_upgrade("b", error=True)
                self.assertIn("UPGRADED", self.run_upgrade())
                self.assertEqual(before, self.snapshot())
                self.assertEqual(original, transport())
                self.assertIn(b"OK\tPAYLOAD", self.cli("doctor", "--self", "a", "--audit"))

    def test_self_owned_watcher_returns_verified_handoff_without_stopping_or_guessing(self):
        self.legacy_watchers()
        self.env["CODEX_THREAD_ID"] = "01234567-89ab-4cde-8012-3456789abcde"
        with subprocess.Popen([sys.executable, "-IB", self.folder / "scripts/watch_inbox.py",
                               "--recipient", "a", "--after-state", "--announce-start"],
                              env=self.env, stdout=subprocess.PIPE) as job:
            try:
                self.assertTrue(select.select([job.stdout], [], [], 5)[0])
                expected = json.loads(job.stdout.readline().split(b"\t")[1])
                result = self.run_upgrade(error=True)
                self.assertIn("WATCHER\t", result)
                self.assertEqual(json.loads(result.split("WATCHER\t")[1].splitlines()[0]), expected)
                self.env["CODEX_THREAD_ID"] = "another-session"
                foreign = self.run_upgrade(error=True)
                self.assertNotIn("WATCHER\t", foreign)
                self.assertIn("different", foreign)
                self.assertIsNone(job.poll())
            finally:
                if job.poll() is None:
                    job.send_signal(signal.SIGINT)
                job.wait(timeout=5)
