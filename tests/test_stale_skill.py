"""Refuse upgrades from stale plugin sessions using only the selected profile's local evidence."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests.test_setup_command import SKILL, SOURCE, software


class StaleSkillTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.env = dict(HOME=str(self.home), PATH="")
        self.folder = self.home / "conversation"
        self.pin = dict(commit="a" * 40, sha256="d" * 64)
        self.new = dict(commit="b" * 40, sha256="c" * 64)

    def plugin(self, path, host, version, pins):
        manifest = path / f".{host}-plugin/plugin.json"
        manifest.parent.mkdir(parents=True)
        manifest.write_text(json.dumps(dict(name="sams", version=version)))
        skill = path / "skills/sams-setup"
        shutil.copytree(SKILL, skill)
        (skill / "scripts/software.json").write_text(json.dumps(pins))
        return skill / "scripts/setup.py"

    def run_helper(self, helper, *arguments):
        return subprocess.run([sys.executable, "-ISB", helper, *arguments], cwd=self.home, env=self.env,
                              capture_output=True, text=True, timeout=10)

    def assert_stale(self, helper):
        result = self.run_helper(helper, "upgrade", self.folder, "a")
        self.assertNotEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout, "")
        self.assertIn("STALE_SKILL", result.stderr)
        self.assertIn("1.9.9", result.stderr)
        self.assertIn("1.10.0", result.stderr)
        self.assertIn("fresh session", result.stderr)

    def assert_no_evidence(self, helper):
        result = self.run_helper(helper, "upgrade", self.folder, "a")
        self.assertIn("original local SAMS folder", result.stderr, result)

    def test_codex_requires_a_matching_installed_copy_in_the_same_profile(self):
        home = self.home / "custom codex"
        self.env["CODEX_HOME"] = str(home)
        cache = home / "plugins/cache/sams/sams"
        old = self.plugin(cache / "1.9.9", "codex", "1.9.9", [self.pin])
        market = home / ".tmp/marketplaces/sams/plugins/sams"
        self.plugin(market, "codex", "1.10.0", [self.new, self.pin])
        self.assert_no_evidence(old)
        new = self.plugin(cache / "1.10.0", "codex", "1.10.0", [self.new, self.pin])
        new.write_text("raise RuntimeError('must never execute other helpers')")
        self.assert_stale(old)
        new.with_name("software.json").write_text(json.dumps([self.pin]))
        self.assert_no_evidence(old)
        new.with_name("software.json").write_text(json.dumps([self.new, self.pin]))
        portable = self.plugin(self.home / "checkout/plugins/sams", "codex", "1.9.9", [self.pin])
        self.assert_no_evidence(portable)
        self.env["CODEX_HOME"] = str(self.home / "another profile")
        self.assert_no_evidence(old)

    def test_claude_active_installation_overrides_retained_cache_directories(self):
        home = self.home / ".claude"
        cache = home / "plugins/cache/sams/sams"
        old = self.plugin(cache / "1.9.9", "claude", "1.9.9", [self.pin])
        new = self.plugin(cache / "1.10.0", "claude", "1.10.0", [self.new, self.pin])
        record = home / "plugins/installed_plugins.json"

        def installed(*versions):
            entries = [dict(scope="user", version=v, installPath=str(cache / v)) for v in versions]
            record.write_text(json.dumps({"plugins": {"sams@sams": entries}}))

        installed("1.9.9")
        self.assert_no_evidence(old)
        self.assert_no_evidence(new)
        installed("1.9.9", "1.10.0")
        self.assert_no_evidence(old)
        installed("1.10.0")
        self.assert_stale(old)
        record.write_text("not JSON")
        self.assert_no_evidence(old)

    def test_stale_helper_can_only_recover_an_interrupted_upgrade(self):
        home = self.home / "custom claude"
        self.env["CLAUDE_CONFIG_DIR"] = str(home)
        files = software.checkout(SOURCE)
        self.pin["sha256"] = software.digest(files)
        cache = home / "plugins/cache/sams/sams"
        old = self.plugin(cache / "1.9.9", "claude", "1.9.9", [self.pin])
        self.plugin(cache / "1.10.0", "claude", "1.10.0", [self.new, self.pin])
        entry = dict(scope="user", version="1.10.0", installPath=str(cache / "1.10.0"))
        (home / "plugins/installed_plugins.json").write_text(json.dumps({"plugins": {"sams@sams": [entry]}}))
        market = home / "plugins/marketplaces/sams"
        for name, data in files.items():
            (market / name).parent.mkdir(parents=True, exist_ok=True)
            (market / name).write_bytes(data)
        created = self.run_helper(old, "create", self.folder, "a", "b", "--monitor", "off")
        self.assertEqual(created.returncode, 0, created)
        modified = self.folder.stat().st_mtime_ns
        self.assert_stale(old)
        self.assertEqual(modified, self.folder.stat().st_mtime_ns)

        journal = self.folder / ".sams-upgrade"
        (journal / "old").mkdir(parents=True)
        (journal / "new").mkdir()
        cfg = json.loads((self.folder / "state/exchange/config.json").read_bytes())
        (journal / "source").write_text(cfg["exchangeId"] + "\na\n" + self.pin["commit"])
        recovered = self.run_helper(old, "upgrade", self.folder, "a")
        self.assertIn("ROLLED_BACK", recovered.stderr, recovered)
        self.assertFalse(journal.exists())
        self.assert_stale(old)
