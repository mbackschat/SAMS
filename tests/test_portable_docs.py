"""Public instructions must be reusable outside a maintainer's test environment."""

from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]


class PortableGuideTests(unittest.TestCase):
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
