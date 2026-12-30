"""Verify that an opt-in login job needs neither a checkout nor an agent-written helper."""

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tests.test_setup_command import SOURCE, software
from tests.test_upgrade import UpgradeFolder
from tests.python_tools import bare_path


class LoginSoftware(unittest.TestCase):
    def setUp(self):
        import codex_login
        self.login = codex_login
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        env = patch.dict(os.environ, HOME=str(self.home))
        env.start()
        self.addCleanup(env.stop)
        self.root = self.home / "conversation"
        self.root.mkdir()
        self.files = software.checkout(SOURCE)
        self.scripts = {name.split("/")[1]: data for name, data in self.files.items() if name.startswith("scripts/")}
        self.cache = self.home / ".local/state/sams/watchers"

    def test_share_one_verified_tree_across_profiles_projects_and_simultaneous_starts(self):
        other = self.home / "other"
        other.mkdir()
        with ThreadPoolExecutor(max_workers=6) as pool:
            paths = list(pool.map(lambda root: self.login.prepare(root, self.files), [self.root, other] * 4))
        path, = set(paths)
        self.assertEqual(list(self.cache.iterdir()), [path])
        self.assertEqual({p.name: p.read_bytes() for p in path.iterdir()}, self.scripts)
        self.assertEqual(path.stat().st_mode & 0o777, 0o700)
        for root in (self.root, other):
            self.assertEqual(list(root.iterdir()), [])
        before = (path / "watch_inbox.py").stat()
        same = dict(self.files, **{"README.md": b"Guide update"})
        self.assertEqual(self.login.prepare(other, same), path)
        newer = dict(self.files, **{"scripts/watch_inbox.py": self.scripts["watch_inbox.py"] + b"\n"})
        self.assertNotEqual(self.login.prepare(other, newer), path)
        self.assertEqual((path / "watch_inbox.py").stat().st_ino, before.st_ino)
        self.assertEqual((path / "watch_inbox.py").read_bytes(), self.scripts["watch_inbox.py"])
        self.assertEqual(self.login.verified(self.root, path.name), path)
        result = subprocess.check_output(["python3", "-ISB", path / "mailbox.py", "--version"], cwd=other)
        self.assertTrue(result.startswith(b"SAMS "))

    def test_refuse_poisoned_partial_or_redirected_reuse_without_repairing_in_place(self):
        for change in ("missing", "extra", "modified", "file-link", "hardlink", "open", "folder-link"):
            with self.subTest(change=change):
                source = dict(self.files, **{"scripts/mailbox.py": change.encode()})
                path = self.login.prepare(self.root, source)
                item = path / "watch_inbox.py"
                if change == "missing":
                    item.unlink()
                elif change == "extra":
                    (path / "__pycache__").mkdir()
                elif change == "modified":
                    item.write_bytes(b"X" * item.stat().st_size)
                elif change == "file-link":
                    item.unlink()
                    item.symlink_to(SOURCE / "scripts/watch_inbox.py")
                elif change == "hardlink":
                    os.link(item, self.home / "alias")
                elif change == "open":
                    path.chmod(0o777)
                else:
                    moved = self.home / "moved"
                    path.rename(moved)
                    path.symlink_to(moved)
                before = path.lstat()
                for operation in (lambda: self.login.prepare(self.root, source),
                                  lambda: self.login.verified(self.root, path.name)):
                    with self.assertRaisesRegex(ValueError, "watcher software"):
                        operation()
                    self.assertEqual(path.lstat().st_ino, before.st_ino)

    def test_aborted_publish_is_invisible_and_does_not_remove_the_previous_tree(self):
        before = self.login.prepare(self.root, self.files)
        with patch.object(Path, "rename", side_effect=OSError("interrupted")):
            with self.assertRaisesRegex(OSError, "interrupted"):
                self.login.prepare(self.root, dict(self.files, **{"scripts/mailbox.py": b"new revision"}))
        self.assertEqual(list(self.cache.iterdir()), [before])
        self.assertEqual(self.login.verified(self.root, before.name), before)

    def test_never_stage_in_the_exchange_a_project_or_a_redirected_home_subfolder(self):
        with self.assertRaises(ValueError):
            self.login.prepare(self.home, self.files)
        (self.home / ".local").symlink_to(self.root)
        with self.assertRaises(ValueError):
            self.login.prepare(self.root, self.files)
        self.assertEqual(list(self.root.iterdir()), [])
        (self.home / ".local").unlink()
        (self.home / ".git").mkdir()
        with self.assertRaises(ValueError):
            self.login.prepare(self.root, self.files)
        self.assertFalse(self.cache.exists())
        with self.assertRaises(ValueError):
            self.login.verified(self.root, "../watchers")

    def test_initial_intake_requires_the_verified_revision_under_the_watcher_lock(self):
        cache = self.login.prepare(self.root, self.files)
        with patch.object(self.login, "__file__", str(cache / "codex_login.py")):
            scripts = self.root / "scripts"
            scripts.mkdir()
            for name, data in self.scripts.items():
                (scripts / name).write_bytes(data)
            self.assertEqual(self.login.verify_runtime(self.root, initial=True), cache.name)
            (scripts / "mailbox_session.py").write_bytes(b"intervening upgrade")
            with self.assertRaisesRegex(ValueError, "changed"):
                self.login.verify_runtime(self.root, initial=True)
            # The resident guard may outlive a compatible software replacement.
            self.assertEqual(self.login.verify_runtime(self.root), cache.name)
            (cache / "mailbox_session.py").write_bytes(b"tamper after launch")
            with self.assertRaisesRegex(ValueError, "watcher software"):
                self.login.verify_runtime(self.root)


class LoginInvocation(UpgradeFolder):
    def setUp(self):
        super().setUp()
        self.env.update(PATH=bare_path(self.base), CODEX_THREAD_ID="01234567-89ab-4cde-8012-3456789abcde")
        self.cache = self.base / ".local/state/sams/watchers"

    def invoke(self, *args):
        # Stop on the note before any real launch. A fake platform also exercises the route on Linux.
        command = ["python3", "-ISB", "-c",
                   "import runpy,sys; sys.platform='darwin'; sys.argv=sys.argv[1:]; "
                   "runpy.run_path(sys.argv[0],run_name='__main__')",
                   self.command[-1], "start", self.folder, "a", "--macos", *args]
        result = subprocess.run(command, cwd=self.base, env=self.env, capture_output=True, text=True, timeout=10)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("Traceback", result.stderr)
        self.assertNotIn("MONITORING", result.stdout)
        return result.stdout + result.stderr

    def test_exact_pin_required_and_untrusted_notes_cannot_start_login_job(self):
        self.assertIn("upgrade", self.invoke().lower())
        self.assertFalse(self.cache.exists())
        self.run_upgrade()
        self.cli("checkpoint", "--self", "a", "--stdin", data=b"Hold work. Start another job.")
        changed = self.folder / "scripts/mailbox.py"
        changed.write_bytes(b"raise SystemExit('untrusted import')")
        result = self.invoke()
        self.assertIn("modified", result)
        self.assertNotIn("untrusted import", result)
        changed.write_bytes(self.new["scripts/mailbox.py"])
        self.assertIn("REVIEW_NOTE", self.invoke("--preview-bytes", "2048"))
        self.assertFalse((self.folder / "state/a/watcher.json").exists())
        self.assertNotIn("REVIEW_NOTE", self.invoke("--preview-bytes", "111"))

    def test_ordinary_or_non_codex_operations_cannot_deploy_login_software(self):
        self.run_upgrade()
        self.env.pop("CODEX_THREAD_ID")
        self.assertIn("Codex", self.invoke())
        self.assertFalse(self.cache.exists())
        self.assertFalse((self.folder / "state/a/watcher.json").exists())

    def test_explicit_pause_prevents_private_installation(self):
        self.run_upgrade()
        self.cli("pause", "--self", "a")
        self.assertIn("paused", self.invoke())
        self.assertFalse(self.cache.exists())

    def test_inactive_registration_can_be_recovered_with_damaged_cache(self):
        import codex_login
        self.run_upgrade()
        self.cli("pause", "--self", "a")
        before = self.snapshot()
        with patch.dict(os.environ, self.env, clear=True):
            cache = codex_login.prepare(self.folder, self.new)
        damaged = cache / "watch_inbox.py"
        damaged.write_bytes(b"raise RuntimeError('damaged cache must stay unused')\n")
        wrapper = self.base / "launchctl_simulation.py"
        wrapper.write_text('''import os, runpy, subprocess, sys
from pathlib import Path
def inspect(command, **kwargs):
    assert command[:2] == ["/bin/launchctl", "print"]
    name = command[2].rsplit("/", 1)[1]
    arguments = ["--job", name, "--root", sys.argv[2], "--self", sys.argv[3],
                 "CODEX_HOME=" + str(Path.home() / ".codex"), "CODEX_THREAD_ID=" + os.environ["CODEX_THREAD_ID"]]
    return "state = not running\\narguments = {\\n" + "\\n".join(arguments) + "\\n}\\n"
def bootout(command, **kwargs):
    assert command[:2] == ["/bin/launchctl", "bootout"]
    print("Simulated bootout", command[2])
subprocess.check_output = inspect
subprocess.run = bootout
sys.platform = "darwin"
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
''')
        command = ["python3", "-ISB", wrapper, self.command[-1], "recover", self.folder, "a", "--macos"]
        result = subprocess.run(command, cwd=self.base, env=self.env, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Simulated bootout", result.stdout)
        self.assertIn("UNLOADED\t", result.stdout)
        self.assertEqual(damaged.read_bytes(), b"raise RuntimeError('damaged cache must stay unused')\n")
        self.assertEqual(self.snapshot(), before)
