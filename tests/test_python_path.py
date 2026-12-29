"""Use the agent's Python without retaining the interpreter that set up a conversation."""

import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests import SCRIPTS


ROOT = SCRIPTS.parent
SETUP = ROOT / "plugins/sams/skills/sams-setup/scripts/setup.py"


class PythonPathTests(unittest.TestCase):
    def test_portable_entry_points_do_not_capture_an_interpreter(self):
        for folder in (SCRIPTS, ROOT / "integrations", ROOT / "plugins/sams"):
            for path in folder.rglob("*"):
                if path.suffix not in {".js", ".mjs", ".ts", ".py", ".md", ".json"}:
                    continue
                with self.subTest(path=path.relative_to(ROOT)):
                    found = re.search(r"sys\.executable|/bin/python(?:3(?:\.\d+)?)?\b|\bpython3\.\d+\b|/opt/homebrew/|/Users/|/home/",
                                      path.read_text())
                    self.assertIsNone(found)

    def test_operator_guides_never_select_a_python_installation(self):
        guides = [ROOT / "README.md", ROOT / "docs/PLAYBOOK.md", ROOT / "docs/ACCEPTANCE.md",
                  ROOT / "docs/SESSION-START.md", *(ROOT / "docs/runtimes").glob("*.md")]
        for guide in guides:
            with self.subTest(path=guide.name):
                self.assertNotRegex(guide.read_text(), r"/bin/python(?:3(?:\.\d+)?)?\b|--python 3\.\d+|\bpython3\.\d+\b")

    def test_old_python_stops_before_writing(self):
        code = ("import runpy, sys; sys.version_info = (3, 8, 20); "
                "sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')")
        with tempfile.TemporaryDirectory() as tmp:
            for script, args in (
                (SETUP, ["create", "new", "red", "blue", "--monitor", "off"]),
                (SCRIPTS / "mailbox.py", ["--root", tmp, "init", "--participants", "red", "blue"]),
                (SCRIPTS / "watch_inbox.py", ["--root", tmp, "--recipient", "red", "--once"]),
            ):
                with self.subTest(script=script):
                    result = subprocess.run(["python3", "-IB", "-c", code, script, *args], cwd=tmp,
                                            capture_output=True, text=True, timeout=10)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("Python 3.9+", result.stderr)
                    self.assertIn("PATH", result.stderr)
                    self.assertNotIn("Traceback", result.stderr)
                    self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_doctor_shows_compatibility_without_a_machine_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "docs").mkdir()
            (Path(tmp) / "docs/COMMUNICATION.md").touch()
            result = subprocess.run(["python3", "-IB", SCRIPTS / "mailbox.py", "--root", tmp,
                                     "doctor", "--self", "red"], cwd=tmp, capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result)
            self.assertRegex(result.stdout, r"(?m)^OK\tPYTHON\tpython3 [3-9]\.\d+\.\d+$")
            self.assertNotIn(sys.executable, result.stdout)
            self.assertFalse((Path(tmp) / "state").exists())

    @unittest.skipUnless(shutil.which("zsh"), "requires zsh")
    def test_documented_shell_recovery_sees_a_new_path_without_changing_the_parent(self):
        guide = (ROOT / "docs/PLAYBOOK.md").read_text()
        command, = re.findall(r"^zsh -ic .*?doctor .*?$", guide, re.M)
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp).resolve()
            tools = home / "new tools"
            tools.mkdir()
            (tools / "python3").symlink_to(shutil.which("python3"))
            (home / ".zshrc").write_text('export PATH="$HOME/new tools:$PATH"\n')
            (home / "zsh").symlink_to(shutil.which("zsh"))
            env = dict(PATH=str(home), HOME=str(home), ZDOTDIR=str(home),
                       SELF_ID="red", ROOT=str(home), CODEX_THREAD_ID="same-session")
            (home / "scripts").mkdir()
            (home / "docs").mkdir()
            (home / "docs/COMMUNICATION.md").touch()
            for source in SCRIPTS.glob("*.py"):
                shutil.copyfile(source, home / "scripts" / source.name)
            with self.assertRaises(FileNotFoundError):
                subprocess.run(["python3", "--version"], env=env, cwd=home, timeout=5)
            result = subprocess.run(command, shell=True, cwd=home, env=env, capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result)
            self.assertIn("OK\tPYTHON", result.stdout)
            self.assertIn("OK\tSAMS_FOLDER", result.stdout)
            self.assertFalse((home / "state").exists())
            self.assertIsNone(shutil.which("python3", path=env["PATH"]))
