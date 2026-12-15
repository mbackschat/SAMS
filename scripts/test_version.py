"""Check release consistency and the behavior of a copied SAMS bundle."""

import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest


SOURCE = Path(__file__).resolve().parents[1]


class VersionTests(unittest.TestCase):
    def test_version_works_outside_a_checkout_or_exchange_without_git(self):
        with tempfile.TemporaryDirectory() as tmp:
            scripts = Path(tmp) / "bundle/scripts"
            scripts.mkdir(parents=True)
            for path in (SOURCE / "scripts").glob("*.py"):
                if not path.name.startswith("test_"):
                    shutil.copyfile(path, scripts / path.name)
            before = set(Path(tmp).rglob("*"))
            result = subprocess.run([sys.executable, str(scripts / "mailbox.py"), "--version"],
                                    text=True, capture_output=True, cwd=tmp, env={"PATH": ""}, timeout=5)
            self.assertEqual(result.returncode, 0, result)
            self.assertEqual(result.stderr, "")
            from mailbox_version import VERSION
            self.assertEqual(result.stdout, f"SAMS {VERSION}\n")
            self.assertEqual(set(Path(tmp).rglob("*")), before)

    def test_release_metadata_matches_the_cli(self):
        from mailbox_version import VERSION
        self.assertRegex(VERSION, r"^(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}$")
        for host in ("claude", "codex"):
            manifest = SOURCE / f"plugins/sams/.{host}-plugin/plugin.json"
            self.assertEqual(json.loads(manifest.read_bytes())["version"], VERSION)
        versions = re.findall(r"^## (\d+\.\d+\.\d+) ", (SOURCE / "docs/CHANGELOG.md").read_text(), re.M)
        self.assertEqual(versions[0], VERSION)
        self.assertEqual(versions.count(VERSION), 1)
        readme = (SOURCE / "README.md").read_text()
        badge, = [line for line in readme.splitlines() if line.startswith("[![SAMS v")]
        self.assertIn(f"[![SAMS v{VERSION}]", badge)
        self.assertIn(f"/badge/SAMS-v{VERSION}-", badge)
        self.assertTrue(badge.endswith(f"(https://github.com/mbackschat/SAMS/releases/tag/v{VERSION})"))
