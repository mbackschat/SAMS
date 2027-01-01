"""Rehearse joins, delivery failures and thread changes using a local queue stand-in."""

import json
import os
import select
import shlex
import signal
import stat
import subprocess
import sys
import time
import unittest
import uuid

from tests import SCRIPTS
from tests.python_tools import bare_path, install_client
import codex_handoff
from tests.test_mailbox import Exchange


class CodexFixture(Exchange):
    def setUp(self):
        super().setUp()
        home = self.root.parent
        self.queued = home / "queued"
        queue = home / "codex"
        queue.write_text('#!/bin/sh\nif [ "$2" = "--help" ]; then echo --resume; '
                         'else printf "%s\\n" "$@" >> "$HOME/queued"; fi\n')
        queue.chmod(0o700)
        self.env = dict(PATH=bare_path(home), HOME=str(home), CODEX_THREAD_ID=str(uuid.uuid4()))
        self.startup = ("status", "--self", "b", "--watcher", "--check-access")

    def run_cli(self, *args, env=None, code=0, body=""):
        result = subprocess.run([sys.executable, "-IB", SCRIPTS / "mailbox.py", "--root", self.root, *args],
                                input=body, capture_output=True, text=True, env=env or self.env, timeout=10)
        self.assertEqual(result.returncode, code, (result.stdout, result.stderr))
        return result.stdout + result.stderr

    def start(self, *args, env=None, who="b", queue=True):
        command = [sys.executable, "-IB", SCRIPTS / "codex_watch.py", "session",
                   "--root", self.root, "--self", who, *args]
        if queue:
            command.append("--queue-only")
        job = subprocess.Popen(command, env=env or self.env, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, bufsize=0)
        self.addCleanup(self.stop, job)
        return job

    def standalone(self, *args):
        job = subprocess.Popen(
            [sys.executable, "-IB", SCRIPTS / "watch_inbox.py", "--root", self.root,
             "--recipient", "b", "--after-state", "--announce-start", *args],
            env=dict(self.env, MAILBOX_CODEX_THREAD_ID=self.env["CODEX_THREAD_ID"]),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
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

    def replacement(self):
        return dict(self.env, CODEX_THREAD_ID=str(uuid.uuid4()))

    def offer(self, env):
        status = json.loads(self.run_cli(*self.startup, env=env))
        self.assertEqual((status["state"], status["owner"], status["stateWrite"]),
                         ("running", "different", "unchecked"))
        self.assertRegex(status.get("handoff", ""), "^[0-9a-f]{32}$")
        return status["handoff"]

    def refused(self, job):
        out, err = job.communicate(timeout=10)
        self.assertNotEqual(job.returncode, 0)
        self.assertNotIn(b"MONITORING", out)
        return (out + err).decode()

    def send(self):
        result = self.action("send", "--subject", "Review", "--to", "b", who="a", body=b"Review this change")
        return result.split()[1]


class UnattendedTests(CodexFixture):
    def test_confirmed_thread_change_retires_only_the_original_generation(self):
        prior = self.send()
        self.assertIn(prior, self.run_cli("take", "--self", "b"))
        old = self.start()
        self.expect(old, "MONITORING")
        other = self.replacement()
        self.assertNotIn("handoff", json.loads(self.run_cli(*self.startup)))
        self.assertNotIn("handoff", json.loads(self.run_cli(*self.startup[:-1], env=other)))
        self.assertIn("Busy", self.refused(self.start(env=other)))
        offer = self.offer(other)
        arrival = self.send()
        self.expect(old, "CODEX_QUEUE_RETURNED_OK")
        stale = self.guard()
        before = self.record.read_bytes()
        new = self.start("--handoff", offer, env=other)
        self.expect(new, "CODEX_QUEUE_RETURNED_OK")
        started = json.loads(self.expect(new, "MONITORING").split("\t")[1])
        self.assertEqual((started["owner"], started["sessionGuard"]), ("match", new.pid))
        self.assertEqual(old.wait(timeout=5), 0)
        self.assertIn(b"HANDOFF", old.stdout.read())
        self.assertEqual(self.record.read_bytes(), before)
        self.assertIn("handoff", self.refused(self.start("--handoff", offer)).lower())
        self.assertIn("Stale", self.run_cli("check", "--self", "b", "--if-watcher", stale, code=1))
        self.assertEqual(self.record.read_bytes(), before)
        self.assertNotEqual(stale, self.guard())
        check = ("check", "--self", "b", "--if-watcher", self.guard(), "--read")
        self.assertIn(arrival, self.run_cli(*check, env=other))
        self.assertIn("NEW\t0", self.run_cli(*check, env=other))
        summary = self.run_cli("status", "--self", "b", env=other)
        for key in (prior, arrival):
            self.assertEqual(summary.count("PENDING\t" + key), 1)
        self.assertIsNone(new.poll())

    def test_handoff_cannot_cross_new_thread_note_or_participant(self):
        old = self.start()
        self.expect(old, "MONITORING")
        other = self.replacement()
        offer = self.offer(other)
        self.assertIn("handoff", self.refused(self.start("--handoff", offer, env=self.replacement())).lower())
        self.assertIn("handoff", self.refused(self.start("--handoff", offer, env=self.env)).lower())
        self.assertIn("handoff", self.refused(self.start("--handoff", offer, env=other, who="a")).lower())
        self.assertFalse((self.root / "state/a/watcher.lock").exists())
        self.run_cli("checkpoint", "--self", "b", "--stdin", body="Paused by owner.\n")
        self.assertIn("handoff", self.refused(self.start("--handoff", offer, env=other)).lower())
        self.assertEqual((self.root / "state/b.md").read_text(), "Paused by owner.\n")
        self.assertEqual(json.loads(self.run_cli(*self.startup))["sessionGuard"], old.pid)
        self.assertIsNone(old.poll())

    def test_pre_upgrade_supervisors_cannot_advertise_the_new_scanner_protocol(self):
        # A guard loaded before an upgrade can relaunch the updated scanner
        # after a crash. The parent's Python launch command is still obsolete.
        env = dict(self.env, MAILBOX_CODEX_THREAD_ID=self.env["CODEX_THREAD_ID"])
        for args in ([], ["--session-wake", "queue-only"], ["--session-control", "--session-wake", "active"]):
            with self.subTest(args=args):
                job = subprocess.Popen([sys.executable, "-IB", SCRIPTS / "watch_inbox.py",
                                        "--root", self.root, "--recipient", "b", "--after-state", "--notice-json",
                                        "--runtime", "codex", "--owner-pid", str(os.getpid()), *args],
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0, env=env)
                self.addCleanup(self.stop, job)
                self.assertTrue(select.select([job.stdout, job.stderr], [], [], 5)[0])
                self.assertEqual(job.stdout.readline(), b"")
                error = job.stderr.read()
                self.assertIn(b"Restart the owning Codex", error)
                self.assertIn(b"incompatible", error)
                self.assertNotEqual(job.wait(timeout=5), 0)
                status = json.loads(self.run_cli(*self.startup, env=self.replacement()))
                self.assertEqual(status["state"], "stopped")
                self.assertNotIn("handoff", status)

    def test_explicit_queue_only_survives_handoff_and_replacement_crash(self):
        old = self.start()
        self.expect(old, "MONITORING")
        other = self.replacement()
        new = self.start("--handoff", self.offer(other), env=other, queue=False)
        status = json.loads(self.expect(new, "MONITORING").split("\t")[1])
        self.assertEqual(status["queueOnlyReason"], "queue-only")
        self.assertEqual(old.wait(timeout=5), 0)
        os.kill(status["pid"], signal.SIGKILL)
        restarted = json.loads(self.expect(new, "MONITORING").split("\t")[1])
        self.assertNotEqual(status["pid"], restarted["pid"])
        self.assertEqual(restarted["sessionGuard"], new.pid)
        self.assertEqual(restarted["owner"], "match")

    def test_startup_with_unread_work_reports_actual_delivery_for_both_watchers(self):
        install_client(self.root.parent / ".codex")
        for standalone in (False, True):
            with self.subTest(standalone=standalone):
                mid = self.send()
                job = self.standalone("--codex-auto") if standalone else self.start(queue=False)
                if sys.version_info >= (3, 11):
                    self.expect(job, "CODEX_ACTIVE_UNAVAILABLE")
                self.expect(job, "CODEX_QUEUE_RETURNED_OK")
                if standalone:
                    self.expect(job, "INBOX_CHANGED")
                first = json.loads(self.expect(job, "MONITORING").split("\t")[1])
                status = json.loads(self.run_cli(*self.startup))
                self.assertIn(mid, self.run_cli("check", "--self", "b", "--if-watcher", self.guard()))
                self.stop(job)
                self.assertEqual(first["delivery"], "idle-only")
                self.assertEqual(first["queueOnlyReason"],
                                 "daemon-unavailable" if sys.version_info >= (3, 11) else "websockets-python")
                for key in ("pid", "delivery", "queueOnlyReason"):
                    self.assertEqual(first[key], status[key])
                self.assertIn("NEW\t0", self.run_cli("check", "--self", "b"))
        self.assertEqual(self.queued.read_text().count("--message"), 2)

    def older_python_first(self):
        home = self.root.parent
        install_client(home / ".codex")
        # Only the adapter and its probe see the old version. Use the same
        # verified wheel and the same CLI stand-in as a normal session.
        old = home / "python3"
        script = ("import sys,runpy;sys.version_info=(3,9,6);sys.argv=sys.argv[1:];"
                  "runpy.run_path(sys.argv[0],run_name='__main__')")
        old.write_text('#!/bin/sh\ncase "$2" in *notify_codex.py) shift; exec "$NEXT" -ISB -c '
                       + shlex.quote(script) + ' "$@";; *) exec "$NEXT" "$@";; esac\n')
        old.chmod(0o700)
        self.env["NEXT"] = sys.executable
        shadow = home / "bare tools/bin/codex"
        shadow.write_text('#!/bin/sh\nexit 90\n')
        shadow.chmod(0o700)

    @unittest.skipIf(sys.version_info < (3, 11), "active-turn client requires Python 3.11+")
    def test_older_first_python_uses_later_client_without_shadowing_codex(self):
        self.older_python_first()
        self.assertIn("OK\tCODEX_ENV", self.run_cli("doctor", "--self", "b", "--codex"))
        job = self.start(queue=False)
        first = json.loads(self.expect(job, "MONITORING").split("\t")[1])
        self.assertEqual(first["delivery"], "active-and-idle")
        mid = self.send()
        self.expect(job, "CODEX_ACTIVE_UNAVAILABLE")
        self.expect(job, "CODEX_QUEUE_RETURNED_OK")
        self.assertEqual(self.queued.read_text().count("--message"), 1)
        self.assertIn(mid, self.run_cli("check", "--self", "b", "--if-watcher", self.guard()))
        self.assertEqual(json.loads(self.run_cli(*self.startup))["queueOnlyReason"], "daemon-unavailable")

    def test_fallback_skips_project_relative_and_writable_path_entries(self):
        self.older_python_first()
        home = self.root.parent
        unsafe = home / "insecure"
        project = self.root / "tools"
        for folder in (unsafe, project):
            folder.mkdir()
            candidate = folder / "python3"
            candidate.write_text('#!/bin/sh\n: > "$HOME/unsafe-used"\nexit 44\n')
            candidate.chmod(0o700)
        unsafe.chmod(0o777)
        env = dict(self.env, PATH=os.pathsep.join((str(home), "tools", str(project), str(unsafe))))
        result = subprocess.run(["python3", "-ISB", SCRIPTS / "notify_codex.py", "--probe"],
                                cwd=self.root, env=env, capture_output=True, timeout=8)
        self.assertEqual(result.returncode, 45, result)
        self.assertFalse((home / "unsafe-used").exists())

    def test_explicit_idle_only_never_tries_another_interpreter(self):
        self.older_python_first()
        home = self.root.parent
        shadow = home / "second"
        shadow.mkdir()
        probe = shadow / "python3"
        probe.write_text('#!/bin/sh\n: > "$HOME/extra-probe"\nexit 44\n')
        probe.chmod(0o700)
        job = self.start(env=dict(self.env, PATH=os.pathsep.join((str(home), str(shadow)))))
        first = json.loads(self.expect(job, "MONITORING").split("\t")[1])
        self.assertEqual(first["queueOnlyReason"], "queue-only")
        self.send()
        self.expect(job, "CODEX_QUEUE_RETURNED_OK")
        self.assertFalse((home / "extra-probe").exists())

    @unittest.skipIf(sys.version_info < (3, 11), "active-turn client requires Python 3.11+")
    def test_running_guard_follows_python3_replacement_once_without_restarting(self):
        home = self.root.parent
        old = home / ".local/share/sams/codex"
        install_client(home / ".codex")
        (old / "bin").mkdir(parents=True)
        previous = old / "bin/python"
        previous.symlink_to(home / "bare tools/bin/python3")
        tools = home / "upgrade"
        tools.mkdir()
        entry = tools / "python3"
        version = home / "launched"
        env = dict(self.env, PATH=str(tools) + os.pathsep + self.env["PATH"],
                   NEXT_PATH=os.environ.get("SAMS_TEST_ALT_PATH", os.environ["PATH"]))
        job = self.start(queue=False, env=env)
        first = json.loads(self.expect(job, "MONITORING").split("\t")[1])
        self.assertTrue(first["activeTurn"])
        self.assertEqual(first["delivery"], "active-and-idle")
        # A package manager moves the unversioned command to a new interpreter.
        previous.unlink()
        entry.write_text('#!/bin/sh\nexport PATH="$HOME:$NEXT_PATH"\npython3 --version >> "$HOME/launched"\nexec python3 "$@"\n')
        entry.chmod(0o700)
        expected = subprocess.check_output(["python3", "--version"], env=dict(env, PATH=env["NEXT_PATH"]), text=True)
        mid = self.send()
        # This fixture has no daemon. Only the CLI stand-in may accept a notice.
        self.expect(job, "CODEX_ACTIVE_UNAVAILABLE")
        self.expect(job, "CODEX_QUEUE_RETURNED_OK")
        self.assertEqual(version.read_text(), expected)
        self.assertEqual(self.queued.read_text().count("--message"), 1)
        self.assertIn(mid, self.run_cli("check", "--self", "b", "--if-watcher", self.guard()))
        self.assertIn("NEW\t0", self.run_cli("check", "--self", "b"))
        status = json.loads(self.run_cli(*self.startup))
        self.assertEqual((status["pid"], status["sessionGuard"]), (first["pid"], job.pid))

    @unittest.skipIf(sys.version_info < (3, 11), "active-turn client requires Python 3.11+")
    def test_live_client_failure_reports_idle_only_and_recovers_on_the_next_arrival(self):
        client = install_client(self.root.parent / ".codex")
        original = client.read_bytes()
        job = self.start(queue=False)
        first = json.loads(self.expect(job, "MONITORING").split("\t")[1])
        self.assertTrue(first["activeTurn"])
        for count, (source, reason) in enumerate((
                (None, "websockets-import"), (b"damaged", "websockets-integrity"),
                (original, "daemon-unavailable")), 1):
            with self.subTest(reason=reason):
                if source is None:
                    client.unlink()
                else:
                    client.write_bytes(source)
                mid = self.send()
                if reason == "daemon-unavailable":
                    self.expect(job, "CODEX_ACTIVE_UNAVAILABLE")
                self.expect(job, "CODEX_QUEUE_RETURNED_OK")
                self.assertEqual(self.queued.read_text().count("--message"), count)
                status = json.loads(self.run_cli(*self.startup))
                self.assertIn(mid, self.run_cli("check", "--self", "b", "--if-watcher", self.guard()))
                self.assertEqual(status["pid"], first["pid"])
                self.assertEqual(status["delivery"], "idle-only")
                self.assertEqual(status.get("queueOnlyReason"), reason)
                self.assertEqual(status["wakeEvidence"].get("queueOnlyReason"), reason)
                self.assertEqual(status["wakeEvidence"]["route"], "queue")
        self.assertIn("NEW\t0", self.run_cli("check", "--self", "b"))

    @unittest.skipIf(sys.version_info < (3, 11), "active-turn client requires Python 3.11+")
    def test_client_installed_after_start_is_used_unless_owner_opted_out(self):
        for opted_out in (False, True):
            with self.subTest(opted_out=opted_out):
                job = self.start(queue=opted_out)
                first = json.loads(self.expect(job, "MONITORING").split("\t")[1])
                self.assertEqual(first["delivery"], "idle-only")
                wheel = install_client(self.root.parent / ".codex")
                mid = self.send()
                if not opted_out:
                    self.expect(job, "CODEX_ACTIVE_UNAVAILABLE")
                self.expect(job, "CODEX_QUEUE_RETURNED_OK")
                status = json.loads(self.run_cli(*self.startup))
                self.assertEqual(status["queueOnlyReason"], "queue-only" if opted_out else "daemon-unavailable")
                self.assertEqual(status["pid"], first["pid"])
                self.assertIn(mid, self.run_cli("check", "--self", "b", "--if-watcher", self.guard()))
                self.stop(job)
                wheel.unlink()
        self.assertEqual(self.queued.read_text().count("--message"), 2)

    def test_explicit_idle_only_standalone_waits_for_python_before_submitting_once(self):
        job = self.standalone("--notify", str(SCRIPTS / "notify_codex.py"))
        first = json.loads(self.expect(job, "MONITORING").split("\t")[1])
        self.assertEqual(first["queueOnlyReason"], "queue-only")
        entry = self.root.parent / "bare tools/bin/python3"
        entry.unlink()
        mid = self.send()
        self.assertTrue(select.select([job.stderr], [], [], 10)[0])
        self.assertIn(b"PYTHON_WAIT", job.stderr.readline())
        self.assertFalse(self.queued.exists())
        entry.symlink_to(sys.executable)
        self.expect(job, "CODEX_QUEUE_RETURNED_OK")
        self.assertEqual(self.queued.read_text().count("--message"), 1)
        self.assertIn(mid, self.run_cli("check", "--self", "b", "--if-watcher", self.guard()))

    def test_temporary_python_gap_and_permanent_loss_before_submission(self):
        job = self.start()
        first = json.loads(self.expect(job, "MONITORING").split("\t")[1])
        entry = self.root.parent / "bare tools/bin/python3"
        entry.unlink()
        mid = self.send()
        self.assertTrue(select.select([job.stderr], [], [], 10)[0])
        self.assertIn(b"PYTHON_WAIT", job.stderr.readline())
        self.assertFalse(self.queued.exists())
        entry.symlink_to(sys.executable)
        self.expect(job, "CODEX_QUEUE_RETURNED_OK")
        status = json.loads(self.run_cli(*self.startup))
        self.assertEqual((status["pid"], status["sessionGuard"]), (first["pid"], job.pid))
        self.assertIn(mid, self.run_cli("check", "--self", "b", "--if-watcher", self.guard()))
        entry.unlink()
        pending = self.send()
        output, error = job.communicate(timeout=10)
        self.assertNotEqual(job.returncode, 0)
        self.assertIn(b"python3 on PATH", error)
        self.assertNotIn(b"RETURNED_OK", output)
        self.assertEqual(self.queued.read_text().count("--message"), 1)
        entry.symlink_to(sys.executable)
        self.assertIn(pending, self.run_cli("check", "--self", "b"))
        self.assertIn("NEW\t0", self.run_cli("check", "--self", "b"))

    def test_handoffs_stay_local_to_the_selected_replica(self):
        first = self.start()
        self.expect(first, "MONITORING")
        self.env.update(PATH=self.env["PATH"] + os.pathsep + os.environ["PATH"], GIT_ALLOW_PROTOCOL="file")
        other = self.replacement()
        original = self.root
        first_offer = self.offer(other)
        for storage in ("--sync-folder", "--remote"):
            with self.subTest(storage=storage):
                self.root = original.parent / ("copy" + storage)
                (self.root / "docs").mkdir(parents=True)
                (self.root / "docs/COMMUNICATION.md").touch()
                transport = original.parent / ("transport" + storage)
                if storage == "--remote":
                    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", transport], check=True)
                else:
                    transport.mkdir()
                self.run_cli("init", "--self", "b", "--participants", "a", "b", storage, str(transport))
                before = (self.root / "state/exchange/config.json").read_bytes()
                old = self.start()
                self.expect(old, "MONITORING")
                self.assertIn("handoff", self.refused(self.start("--handoff", first_offer, env=other)).lower())
                new = self.start("--handoff", self.offer(other), env=other)
                self.expect(new, "MONITORING")
                self.assertEqual(old.wait(timeout=5), 0)
                self.assertEqual(json.loads(self.run_cli(*self.startup, env=other))["sessionGuard"], new.pid)
                self.assertEqual((self.root / "state/exchange/config.json").read_bytes(), before)
        self.root = original
        self.assertEqual(json.loads(self.run_cli(*self.startup))["sessionGuard"], first.pid)
        self.assertEqual(self.offer(other), first_offer)

    @unittest.skipIf(os.geteuid() == 0, "root bypasses directory write restrictions")
    def test_denied_replacement_reports_the_folder_before_retiring_anyone(self):
        old = self.start()
        self.expect(old, "MONITORING")
        other = self.replacement()
        offer = self.offer(other)
        state = self.root / "state"
        mode = stat.S_IMODE(state.stat().st_mode)
        try:
            state.chmod(0o555)
            denied = self.refused(self.start("--handoff", offer, env=other))
            self.assertIn("FAIL\tSAMS_FOLDER", denied)
            self.assertIn("RESTART", denied)
        finally:
            state.chmod(mode)
        self.assertEqual(json.loads(self.run_cli(*self.startup))["sessionGuard"], old.pid)

    def wait_for(self, path):
        deadline = time.monotonic() + 6
        while not path.exists():
            self.assertLess(time.monotonic(), deadline, str(path))
            time.sleep(.025)

    def transfer_during_delivery(self):
        home = self.root.parent
        (home / "codex").write_text(f"""#!{sys.executable}
import os, sys, time
from pathlib import Path
if "--help" in sys.argv:
    print("--resume")
else:
    home = Path(os.environ["HOME"])
    (home / "waiting").touch()
    deadline = time.monotonic() + 15
    while not (home / "release").exists():
        assert time.monotonic() < deadline
        time.sleep(.025)
    with (home / "queued").open("a") as out:
        print(*sys.argv[1:], sep="\\n", file=out)
""")
        old = self.start()
        self.expect(old, "MONITORING")
        first = self.send()
        self.wait_for(home / "waiting")
        target = self.replacement()
        job = self.start("--handoff", self.offer(target), env=target)
        request = codex_handoff.request_path(json.loads((self.root / "state/b/watcher.json").read_bytes()))
        self.wait_for(request)
        self.addCleanup((home / "release").touch)
        return old, first, job, target, request

    def test_competing_handoff_cannot_interrupt_a_dispatch_or_steal_the_replacement(self):
        old, first, job, target, request = self.transfer_during_delivery()
        competitor = self.replacement()
        self.assertIn("Busy", self.refused(self.start("--handoff", self.offer(competitor), env=competitor)))
        self.assertIsNone(old.poll())
        second = self.send()
        (self.root.parent / "release").touch()
        self.expect(old, "CODEX_QUEUE_RETURNED_OK")
        self.assertEqual(old.wait(timeout=8), 0)
        self.expect(job, "CODEX_QUEUE_RETURNED_OK")
        self.expect(job, "MONITORING")
        self.assertFalse(request.exists())
        self.assertEqual(json.loads(self.run_cli(*self.startup, env=target))["sessionGuard"], job.pid)
        self.assertEqual(self.queued.read_text().count("--if-watcher"), 2)
        check = ("check", "--self", "b", "--if-watcher", self.guard(), "--read")
        batch = self.run_cli(*check, env=target)
        for key in (first, second):
            self.assertIn(key, batch)
        self.assertIn("NEW\t2", batch)
        self.assertIn("NEW\t0", self.run_cli(*check, env=target))

    def test_interrupted_request_does_not_disarm_the_old_watcher(self):
        old, first, job, target, request = self.transfer_during_delivery()
        self.stop(job)
        (self.root.parent / "release").touch()
        self.expect(old, "CODEX_QUEUE_RETURNED_OK")
        self.assertIn(first, self.run_cli("check", "--self", "b", "--if-watcher", self.guard()))
        self.send()
        self.expect(old, "CODEX_QUEUE_RETURNED_OK")
        self.assertEqual(json.loads(self.run_cli(*self.startup))["sessionGuard"], old.pid)
        new = self.start("--handoff", self.offer(target), env=target)
        self.expect(new, "CODEX_QUEUE_RETURNED_OK")
        self.expect(new, "MONITORING")
        self.assertFalse(request.exists())

    def test_queue_warning_keeps_one_session_without_retry_or_false_intake(self):
        queue = self.root.parent / "codex"
        queue.write_text(queue.read_text() + f"""
if [ "$2" != "--help" ]; then
    echo "Queued message {uuid.uuid4()} for thread $3."
    echo "Warning: message was queued, but could not resume thread $3: start a local daemon or specify a server with --remote" >&2
fi
""")
        job = self.start()
        self.expect(job, "MONITORING")
        for i in range(2):
            before = self.record.read_bytes()
            mid = self.send()
            self.expect(job, "CODEX_QUEUE_RESUME_UNCONFIRMED")
            if not i:
                # Cross two local scan intervals without returning the guarded check.
                self.assertFalse(select.select([job.stdout], [], [], 4.2)[0])
            self.assertEqual(self.record.read_bytes(), before)
            self.assertEqual(self.queued.read_text().count("--if-watcher"), i + 1)
            info = json.loads(self.run_cli(*self.startup[:-1]))
            self.assertEqual((info["sessionGuard"], info["wakeEvidence"]["stage"]), (job.pid, "submitted"))
            self.assertEqual(info["wakeEvidence"]["resume"], "unconfirmed")
            self.assertIn(mid, self.run_cli("check", "--self", "b", "--if-watcher", self.guard()))
            event = json.loads(self.run_cli(*self.startup[:-1]))["wakeEvidence"]
            self.assertEqual((event["stage"], event["new"]), ("verified", 1))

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
