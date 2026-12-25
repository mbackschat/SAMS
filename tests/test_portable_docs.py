"""Public instructions must be reusable outside a maintainer's test environment."""

from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]


class PortableGuideTests(unittest.TestCase):
    def test_readme_separates_notification_modes_and_setup_requirements(self):
        readme = (ROOT / "README.md").read_text()

        def section(heading):
            return readme.split("## " + heading + "\n", 1)[1].split("\n## ", 1)[0]

        for heading in ("Supported coding agents", "Compare setups"):
            legend = section(heading).split("\n|", 1)[0]
            with self.subTest(heading=heading):
                self.assertIn("⚙️ Requires setup", legend)
                self.assertIn("🟡 Limited", legend)
                self.assertNotIn("🟡 Optional", section(heading))
        rows = [line.split("|")[1:-1] for line in section("Compare setups").splitlines() if line.startswith("|")]
        for mode in ("idle wake-up", "active-turn"):
            with self.subTest(mode=mode):
                matches = [row for row in rows if "Codex" in row[0] and mode in row[0].lower()]
                self.assertEqual(len(matches), 1)
                self.assertEqual(len(matches[0]), len(rows[0]))

    def test_t3_bridge_is_optional_and_shared_folder_only(self):
        support = (ROOT / "README.md").read_text().split("## Supported coding agents\n")[1].split("\n## ")[0]
        self.assertIn("https://github.com/mbackschat/SAMS/blob/main/docs/T3.md", support)
        guide = (ROOT / "docs/T3.md").read_text()
        self.assertIn("../integrations/t3/README.md", guide)
        self.assertIn("Queued until the turn ends", support)
        for file in ("README.md", "docs/T3.md", "docs/PLAYBOOK.md", "docs/runtimes/QUICKSTART.md",
                     "docs/runtimes/CLI-SUPPORT.md"):
            text = (ROOT / file).read_text()
            self.assertNotIn("verify/t3-bridge", text)
            self.assertIn("T3", text)
        self.assertIn("T3 Code](docs/PLAYBOOK.md#t3-code)", support)
        self.assertIn("runtimes/OTHER.md", guide)
        self.assertIn("shared folder", guide)

    def test_readme_covers_t3_alongside_pi_and_opencode(self):
        sections = re.split(r"^#{1,3} ", (ROOT / "README.md").read_text(), flags=re.M)
        for section in sections:
            if "OpenCode" in section and "Pi" in section:
                with self.subTest(section=section.splitlines()[0]):
                    self.assertIn("T3", section)

    def test_examples_do_not_point_to_an_operators_machine_or_trial(self):
        docs = ROOT / "docs"
        guides = [ROOT / "README.md", ROOT / "CLAUDE.md", *docs.glob("*.md"),
                  *(docs / "runtimes").glob("*.md"), *(docs / "assets").glob("*.svg"),
                  ROOT / "plugins/sams/skills/sams-setup/SKILL.md"]
        private = re.compile(r"/(?:Users|home|Volumes|private/var/folders)/|[A-Za-z]:\\Users\\|"
                             r"(?:~|\$HOME)/(?:Downloads|Projects|Desktop)/|sams-probe-[a-f0-9]{16}\b")
        for path in guides:
            with self.subTest(path=path.name):
                text = path.read_text(encoding="utf-8")
                for line in text.splitlines():
                    self.assertNotRegex(line, private)
                    if path.name != "CHANGELOG.md":
                        # ISO timestamps in protocol examples are part of the wire format.
                        self.assertNotRegex(line, r"\b20\d\d-\d\d-\d\d\b")
