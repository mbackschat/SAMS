"""Verify that both marketplaces install the same standalone setup skill."""

import json
from pathlib import Path
import unittest


class SetupSkillTests(unittest.TestCase):
    def test_guided_setup_recommends_plain_storage_before_optional_history(self):
        root = Path(__file__).resolve().parents[1]
        for guide in ("plugins/sams/skills/sams-setup/SKILL.md", "docs/PLAYBOOK.md"):
            with self.subTest(guide=guide):
                lines = (root / guide).read_text().splitlines()
                choices = [line for line in lines if "Shared folder (Recommended)" in line]
                self.assertTrue(any("local Git history only on request" in line for line in choices))
                self.assertFalse(any("local git history (recommended)" in line.lower() for line in lines))

    def test_marketplaces_share_one_skill_outside_exchange_storage(self):
        root = Path(__file__).resolve().parents[1]
        for host, catalog in (("claude", ".claude-plugin"), ("codex", ".agents/plugins")):
            with self.subTest(host=host):
                market = json.loads((root / catalog / "marketplace.json").read_text())
                entry, = [p for p in market["plugins"] if p["name"] == "sams"]
                source = entry["source"]
                if host == "codex":
                    self.assertEqual(source["source"], "local")
                    source = source["path"]
                plugin = (root / source).resolve()
                self.assertEqual(plugin, root / "plugins/sams")
                manifest = json.loads((plugin / f".{host}-plugin/plugin.json").read_text())
                self.assertEqual(f'{manifest["name"]}@{market["name"]}', "sams@sams")
                skills = plugin / manifest.get("skills", "skills")
                skill = (skills / "sams-setup/SKILL.md").resolve()
                self.assertEqual(skill, plugin / "skills/sams-setup/SKILL.md")
                self.assertIn("name: sams-setup", skill.read_text().split("---", 2)[1].splitlines())
