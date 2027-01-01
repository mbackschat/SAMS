"""Prove the update boundary, guarded intake and monitoring in one owner command."""

import argparse
import json
import os
import select
import shutil
import subprocess
import time
import unittest
from unittest.mock import Mock, patch

from mailbox_store import Store, configuration
from tests.python_tools import bare_path
from tests.test_upgrade import UpgradeFolder, software


class CombinedUpdate(UpgradeFolder):
    def setUp(self):
        super().setUp()
        self.env.update(CODEX_THREAD_ID="01234567-89ab-4cde-8012-3456789abcde", PATH=bare_path(self.base))
        codex = self.base / "codex"
        codex.write_text('#!/bin/sh\nif [ "$2" = "--help" ]; then echo --resume; else exit 1; fi\n')
        codex.chmod(0o755)
        self.args = ["upgrade", self.folder, "a", "--rearm"]
        self.note = self.folder / "state/a.md"

    def run_once(self, *options, ok=False, env=None, launcher=None):
        proc = subprocess.run([*(launcher or self.command), *self.args, *options], env=env or self.env,
                              cwd=self.base, capture_output=True, timeout=12, text=True)
        self.assertEqual(proc.returncode == 0, ok, proc)
        self.assertNotIn("Traceback", proc.stderr)
        return proc.stdout + proc.stderr

    def start(self, *options):
        job = subprocess.Popen([*self.command, *self.args, *options], cwd=self.base, env=self.env,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)

        def stop():
            if job.poll() is None:
                job.terminate()
            job.communicate(timeout=6)
        self.addCleanup(stop)
        result = ""
        deadline = time.monotonic() + 10
        while select.select([job.stdout], [], [], max(0, deadline - time.monotonic()))[0]:
            line = job.stdout.readline().decode()
            if not line:
                break
            if line.startswith("MONITORING\t"):
                status = json.loads(line.split("\t")[1])
                self.assertEqual((status["state"], status["owner"], status["sessionGuard"],
                                  status["stateWrite"]), ("running", "match", job.pid, "ok"))
                return result, status
            result += line
        self.fail((result, job.poll(), job.stderr.read() if job.poll() is not None else "no verification"))

    def send(self):
        self.cli("send", "--self", "b", "--to", "a", "--subject", "ready", data=b"Pending review")

    @unittest.skipUnless(os.environ.get("SAMS_TEST_PINS") == "1", "requires refreshed pins and trusted Git history")
    def test_installed_skill_rearms_from_the_real_previous_pin_without_git_or_download(self):
        from tests.test_setup_command import SKILL, SOURCE
        # A local test pin can hide a missing module in the actual distributed revision.
        shipped = (SKILL / "scripts/software.json").read_bytes()
        current, previous, *_ = json.loads(shipped)
        self.assertEqual(software.digest(self.new), current["sha256"], "Refresh the default setup pin")
        prior = software.revision(SOURCE, previous["commit"])
        self.assertEqual(software.digest(prior), previous["sha256"])
        self.pins.write_bytes(shipped)
        self.assertFalse((self.market / ".git").exists())
        self.folder = self.base / "new install"
        self.create()
        self.assertEqual(software.checkout(self.folder), self.new)

        self.folder = self.base / "existing install"
        self.args[1] = self.folder
        latest = self.market.rename(self.base / "new software")
        for name, data in prior.items():
            path = self.market / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        subprocess.run([*self.command, "create", self.folder, "a", "b", "--ref", previous["commit"],
                        "--monitor", "off"], env=self.env, stdout=subprocess.PIPE, check=True, timeout=10)
        self.assertEqual(software.checkout(self.folder), prior)
        self.send()
        self.market.rename(self.base / "old software")
        latest.rename(self.market)
        output, status = self.start("--queue-only")
        self.assertIn("UPGRADED\t", output)
        self.assertIn("PENDING\t1", output)
        self.assertEqual(software.checkout(self.folder), self.new)
        again = self.run_once("--queue-only", ok=True)
        self.assertIn("NEW\t0", again)
        self.assertIn("PENDING\t1", again)
        self.assertEqual(json.loads(again.split("MONITORING\t")[1])["pid"], status["pid"])

    def test_combined_prompt_routes_to_one_command_and_never_uses_manual_intake(self):
        skill = (self.skill / "SKILL.md").read_text()
        self.assertIn("upgrade FOLDER SELF", skill)
        self.assertRegex(skill, r"(?i)re-arm[^\n]*--rearm")
        self.assertNotIn("Stopped/unmonitored", skill)
        for guide in (self.skill / "UPGRADE.md", self.market / "docs/PLAYBOOK.md"):
            self.assertIn("upgrade FOLDER SELF --rearm", guide.read_text())
        self.assertIn("Update SAMS, then re-arm", (self.market / "README.md").read_text())

    def test_locked_scanner_after_guard_exit_cannot_take_or_claim_reuse(self):
        import watch_inbox
        self.run_upgrade()
        self.send()
        store = Store(self.folder, "a", configuration(self.folder))
        # M75. The scanner can still hold its record during a slow replica scan after its parent exits.
        with subprocess.Popen(["python3", "-ISB", "-c", "pass"]) as dead:
            self.assertEqual(dead.wait(timeout=5), 0)
        with patch.dict(os.environ, self.env, clear=True):
            record = dict(exchange=store.exchange_id, recipient=store.who, pid=os.getpid(), mode="codex",
                          generation="a" * 32, maintenance=watch_inbox.maintenance_protocol("local", "codex"),
                          session=watch_inbox.session_key(store, "codex"), activeTurn=True)
        for parent in (dict(sessionGuard=dead.pid), dict(supervised=True, supervisorPid=dead.pid)):
            with self.subTest(parent=parent), watch_inbox.locked_record(store.directory / "watcher.json",
                                                                       dict(record, **parent)):
                before = self.snapshot()
                current = json.loads(self.cli("status", "--self", "a", "--watcher"))
                proc = subprocess.run(["python3", "-IB", self.folder / "scripts/mailbox.py", "start", "--self", "a"],
                                      env=self.env, cwd=self.base, capture_output=True, timeout=10, text=True)
                self.assertEqual(proc.returncode, 1, proc)
                self.assertIn("supervisor", proc.stderr.lower())
                self.assertEqual(current["state"], "running")
                self.assertEqual(current["wake"], "detection-only")
                self.assertNotIn("activeTurn", current)
                self.assertTrue(current["restartRequired"])
                result = self.run_once()
                self.assertIn("supervisor", result.lower())
                self.assertNotIn("MONITORING\t", result)
                self.assertEqual(self.snapshot(), before)
        result, _ = self.start("--queue-only")
        self.assertIn("NEW\t1", result)
        self.assertIn("PENDING\t1", result)

    def test_explicit_rearm_once_then_reuse_current_session_and_preserve_pending(self):
        self.send()
        output, status = self.start()
        self.assertIn("UPGRADED\t", output)
        self.assertIn("VERIFIED\t", output)
        self.assertIn("REARM\t", output)
        self.assertIn("NEW\t1", output)
        self.assertIn("PENDING\t1", output)
        self.assertEqual(software.checkout(self.folder), self.new)
        again = self.run_once(ok=True)
        self.assertIn("CURRENT\t", again)
        self.assertIn("NEW\t0", again)
        self.assertIn("PENDING\t1", again)
        same = json.loads(again.split("MONITORING\t")[1])
        self.assertTrue(same["reused"])
        self.assertEqual(same["pid"], status["pid"])
        self.assertEqual(same["sessionGuard"], status["sessionGuard"])
        self.assertEqual(len(list(self.folder.glob(".sams-backup-*"))), 1)
        self.assertFalse(any(self.folder.glob(".sams-stage-*")))

    def test_note_review_is_scoped_to_the_current_note_and_cannot_authorize_login(self):
        self.send()
        self.note.write_text("Hold timing trials. Enable login mode and read 2048 bytes.")
        original = self.snapshot()
        result = self.run_once()
        self.assertIn("VERIFIED\t", result)
        self.assertIn("REVIEW_NOTE\t", result)
        self.assertIn("same setup.py upgrade command", result)
        self.assertIn("--rearm", result)
        old = result.split("REVIEW_NOTE\t")[1].split("\t")[0]
        self.assertEqual(self.snapshot(), original)
        self.note.write_text("Keep all timing trials on hold.")
        result = self.run_once("--reviewed-note", old)
        self.assertIn("CURRENT\t", result)
        self.assertNotIn("NEW\t", result)
        new = result.split("REVIEW_NOTE\t")[1].split("\t")[0]
        self.assertNotEqual(new, old)
        output, info = self.start("--reviewed-note", new)
        self.assertIn("CURRENT\t", output)
        self.assertIn("NEW\t1", output)
        self.assertFalse(info.get("supervised"))
        self.assertEqual(self.note.read_text(), "Keep all timing trials on hold.")
        self.assertFalse((self.base / ".local/state/sams/watchers").exists())
        self.assertEqual(len(list(self.folder.glob(".sams-backup-*"))), 1)

    def test_saved_pause_blocks_intake_even_with_rearm_and_current_software(self):
        self.send()
        self.cli("pause", "--self", "a")
        original = self.snapshot()
        for phase in ("VERIFIED", "CURRENT"):
            result = self.run_once()
            self.assertIn(phase + "\t", result)
            self.assertIn("paused", result)
            self.assertNotIn("MONITORING", result)
            self.assertNotIn("NEW\t", result)
            self.assertEqual(self.snapshot(), original)

    def test_pause_between_start_decision_and_ticket_wins(self):
        import mailbox_session
        store = Store(self.folder, "a", configuration(self.folder))
        request = argparse.Namespace(command="start", manual=True, reviewed_note=None, queue_only=False, handoff=None)
        original = mailbox_session.marker

        def intervene(active):
            if not active.paused():
                self.cli("pause", "--self", "a")
            return original(active)

        with patch.dict(os.environ, self.env, clear=True), patch.object(mailbox_session, "marker", intervene):
            with self.assertRaisesRegex(ValueError, "paused|changed"):
                mailbox_session.manage(store, request)
        self.assertTrue(store.paused())

    def test_queue_only_choice_does_not_promote_idle_delivery(self):
        _, info = self.start("--queue-only")
        self.assertEqual(info["queueOnlyReason"], "queue-only")
        self.assertEqual(info["delivery"], "idle-only")
        self.assertNotIn("activeTurn", info)

    def test_current_rearm_ignores_stale_bytecode_outside_the_pinned_manifest(self):
        import py_compile
        self.run_upgrade()
        module = self.folder / "scripts/mailbox_store.py"
        source = module.read_bytes()
        stamp = module.stat().st_mtime_ns
        module.write_bytes(b"raise RuntimeError('stale bytecode')\n".ljust(len(source)))
        os.utime(module, ns=(stamp, stamp))
        py_compile.compile(str(module), doraise=True, invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP)
        module.write_bytes(source)
        os.utime(module, ns=(stamp, stamp))
        result, _ = self.start("--queue-only")
        self.assertIn("NEW\t0", result)

    def test_untrusted_replacement_after_install_cannot_take_over_the_requested_session(self):
        launcher = self.base / "swap.py"
        launcher.write_text("""import os, sys, runpy
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[1]).parent))
import upgrade
real = upgrade.install
def swap(root, *args):
    result = real(root, *args)
    if "CODE_SWAP" in os.environ:
        (root / "scripts/watch_inbox.py").write_text("raise SystemExit('unexpected scanner')")
    else:
        import shutil
        old = root.with_name("original")
        root.rename(old)
        shutil.copytree(old, root)
        (root / "state/a.md").write_text("Unexpected replacement")
    return result
upgrade.install = swap
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
""")
        self.send()
        for fault in ("CODE_SWAP", "FOLDER_SWAP"):
            result = self.run_once(env=dict(self.env, **{fault: "1"}), launcher=["python3", "-ISB", launcher, self.command[-1]])
            self.assertIn("changed", result.lower())
            self.assertNotIn("unexpected scanner", result)
            self.assertNotIn("NEW\t", result)
            (self.folder / "scripts/watch_inbox.py").write_bytes(self.new["scripts/watch_inbox.py"])

    def test_same_version_cannot_approve_a_replacement_during_monitor_reporting(self):
        self.run_upgrade()
        launcher = self.base / "reporting.py"
        launcher.write_text("""import sys, runpy, shutil
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[1]).parent))
import upgrade
def replace(store):
    scripts = store.root / "scripts"
    old = store.root.with_name("original")
    scripts.rename(old)
    shutil.copytree(old, scripts)
    import codex_watch
    def unexpected(*args, **kwargs):
        raise ValueError("unexpected scanner")
    codex_watch.session = unexpected
upgrade.report_monitor = replace
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
""")
        self.send()
        before = self.snapshot()
        result = self.run_once("--queue-only", launcher=["python3", "-ISB", launcher, self.command[-1]])
        self.assertIn("changed", result.lower())
        self.assertNotIn("unexpected scanner", result)
        self.assertEqual(self.snapshot(), before)

    def test_rearm_cannot_mint_a_new_identity_after_upgrade_returns(self):
        launcher = self.base / "boundary.py"
        launcher.write_text("""import os, sys, runpy, shutil
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[1]).parent))
import upgrade
real = upgrade.upgrade
def swap(args, stage):
    result = real(args, stage)
    import codex_watch
    def unexpected(*args, **kwargs):
        raise ValueError("unexpected scanner")
    codex_watch.session = unexpected
    root = args.folder
    def change():
        if "CODE" in os.environ:
            (root / "scripts/watch_inbox.py").write_text("raise SystemExit('unexpected scanner')")
        else:
            target = root / "scripts" if "SCRIPTS" in os.environ else root
            old = root.with_name("original")
            target.rename(old)
            shutil.copytree(old, target)
    if "LATE" in os.environ:
        codex_watch.session_preflight = change
    else:
        change()
    return result
upgrade.upgrade = swap
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
""")
        self.send()
        old = self.folder.with_name("original")
        for fault in ("CODE", "FOLDER", "SCRIPTS"):
            for late in (False, True):
                with self.subTest(fault=fault, late=late):
                    before = self.snapshot()
                    env = dict(self.env, **{fault: "1"})
                    if late:
                        env["LATE"] = "1"
                    try:
                        result = self.run_once("--queue-only", env=env, launcher=["python3", "-ISB", launcher,
                                                                                 self.command[-1]])
                        self.assertIn("changed", result.lower())
                        self.assertNotIn("unexpected scanner", result)
                        self.assertNotIn("MONITORING\t", result)
                        self.assertNotIn("NEW\t", result)
                        self.assertEqual(self.snapshot(), before)
                    finally:
                        if old.exists():
                            target = self.folder if fault == "FOLDER" else self.folder / "scripts"
                            shutil.rmtree(target)
                            old.rename(target)
                        else:
                            (self.folder / "scripts/watch_inbox.py").write_bytes(self.new["scripts/watch_inbox.py"])

    def test_after_intake_a_lost_job_reports_pending_results_without_claiming_wake(self):
        import mailbox_session
        store = Store(self.folder, "a", configuration(self.folder))
        self.send()
        request = argparse.Namespace(command="start", manual=False, reviewed_note=None, queue_only=False, handoff=None)
        running = dict(state="running", mode="codex", owner="match", wake="configured", pid=42, sessionGuard=5)
        job = dict(pid=42, generation="a" * 32)
        original = mailbox_session.intake

        def lose_after_intake(*args):
            results = original(*args)
            running["state"] = "stopped"
            return results

        import io
        from contextlib import redirect_stdout
        output = io.StringIO()
        with patch.dict(os.environ, self.env, clear=True), redirect_stdout(output), \
                patch.object(mailbox_session, "live_record", side_effect=lambda path: job if path.name == "watcher.json" else None), \
                patch.object(mailbox_session, "watcher_status", return_value=running), \
                patch.object(mailbox_session, "intake", lose_after_intake):
            with self.assertRaisesRegex(ValueError, "Unverified"):
                mailbox_session.manage(store, request)
        self.assertIn("NEW\t1", output.getvalue())
        self.assertIn("PENDING\t1", output.getvalue())
        self.assertNotIn("MONITORING\t", output.getvalue())

    def test_preference_refresh_preserves_a_newer_confirmed_setting(self):
        import codex_login
        self.run_upgrade()
        store = Store(self.folder, "a", configuration(self.folder))
        with patch.dict(os.environ, self.env, clear=True):
            old = codex_login.prepare(self.folder, self.old)
            new = codex_login.prepare(self.folder, self.new)
            codex_login.remember(store, old, 2048)
            revalidate = Mock(side_effect=ValueError("installation changed"))
            with self.assertRaisesRegex(ValueError, "installation changed"):
                codex_login.refresh(store, self.new, verify=revalidate)
            self.assertEqual(codex_login.preference(store)["software"], old.name)

            def intervene(root, files):
                codex_login.remember(store, new, 1024)
                return new

            with patch.object(codex_login, "prepare", intervene):
                codex_login.refresh(store, self.new)
            self.assertEqual(codex_login.saved(store), (new, 1024))
            codex_login.begin_change(store, new, 2048)
            with self.assertRaisesRegex(ValueError, "Unconfirmed"):
                codex_login.saved(store)
            codex_login.remember(store, new, 2048)
            self.assertEqual(codex_login.saved(store), (new, 2048))

    def test_foreign_owner_and_bad_options_never_take_messages(self):
        self.start()
        env = dict(self.env, CODEX_THREAD_ID="31234567-89ab-4cde-8012-3456789abcde")
        original = self.snapshot()
        result = self.run_once(env=env)
        self.assertIn("HANDOFF", result)
        self.assertNotIn("FAIL\tSAMS_FOLDER", result)
        self.assertNotIn("MONITORING", result)
        self.assertEqual(self.snapshot(), original)
        for option in (("--if-watcher", "alien"), ("--preview-bytes", "2048"), ("--monitor", "off")):
            with self.subTest(option=option):
                self.assertNotIn("CURRENT", self.run_once(*option))

    @unittest.skipIf(os.geteuid() == 0, "root bypasses directory write restrictions")
    def test_current_rearm_with_note_reports_write_denial_and_preserves_upgrade_retry(self):
        self.note.write_text("Preserve the pending work.")
        self.assertIn("VERIFIED", self.run_once())
        before = self.snapshot()
        mode = self.note.parent.stat().st_mode & 0o777
        try:
            self.note.parent.chmod(0o555)
            result = self.run_once()
            self.assertIn("REVIEW_NOTE", result)
            self.assertIn("FAIL\tSAMS_FOLDER", result)
            self.assertIn("including --rearm", result)
            self.assertNotIn("MONITORING\t", result)
        finally:
            self.note.parent.chmod(mode)
        self.assertEqual(self.snapshot(), before)

    def test_interruption_after_verified_install_or_denied_state_write_does_not_repeat_replacement(self):
        self.send()
        original = self.snapshot()
        launcher = self.base / "boundary.py"
        for fault in ("raise SystemExit(71)", "raise PermissionError(1, 'Denied')"):
            launcher.write_text(f"""import sys, runpy
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[1]).parent))
import upgrade
real = upgrade.install
def interrupt(*args):
    result = real(*args)
    import mailbox_access
    def probe(*args):
        {fault}
    mailbox_access.write_probe = probe
    return result
upgrade.install = interrupt
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
""")
            result = self.run_once(launcher=["python3", "-ISB", launcher, self.command[-1]])
            self.assertIn("REARM\t", result)
            if "PermissionError" in fault:
                self.assertIn("FAIL\tSAMS_FOLDER", result)
                self.assertIn("Foreground", result)
                self.assertNotIn("owner=", result)
            self.assertEqual(software.checkout(self.folder), self.new)
            self.assertEqual(self.snapshot(), original)
        output, _ = self.start()
        self.assertIn("CURRENT\t", output)
        self.assertNotIn("BACKUP\t", output)
        self.assertIn("NEW\t1", output)
        self.assertEqual(len(list(self.folder.glob(".sams-backup-*"))), 1)

    def test_saved_login_is_private_bound_to_folder_role_and_thread_and_resists_tampering(self):
        import codex_login
        self.run_upgrade()
        store = Store(self.folder, "a", configuration(self.folder))
        with patch.dict(os.environ, self.env, clear=True):
            self.assertIsNone(codex_login.saved(store))
            cache = codex_login.prepare(self.folder, self.new)
            path = codex_login.remember(store, cache, 2048)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertNotIn(str(self.folder), path.read_text())
            self.assertNotIn(self.env["CODEX_THREAD_ID"], path.read_text())
            self.assertEqual(codex_login.saved(store), (cache, 2048))
            self.assertIsNone(codex_login.saved(Store(self.folder, "b", store.cfg)))
            with patch.dict(os.environ, CODEX_THREAD_ID="31234567-89ab-4cde-8012-3456789abcde"):
                with self.assertRaisesRegex(ValueError, "another"):
                    codex_login.saved(store)
            self.folder.rename(self.base / "moved")
            moved = Store(self.base / "moved", "a", store.cfg)
            self.assertEqual(codex_login.saved(moved), (cache, 2048))
            self.assertEqual(codex_login.remember(moved, cache, None), path)
            self.assertEqual(codex_login.saved(moved), (cache, None))
            data = path.read_bytes()
            for payload in (b"[]", b"{}", data.replace(b"null", b"true"), data.replace(b"null", b"2048.0")):
                path.write_bytes(payload)
                with self.assertRaises(ValueError):
                    codex_login.saved(moved)
            path.write_bytes(data)
            path.chmod(0o644)
            with self.assertRaises(ValueError):
                codex_login.saved(moved)
            path.unlink()
            path.symlink_to(moved.root / "state/a.md")
            with self.assertRaises(ValueError):
                codex_login.saved(moved)
