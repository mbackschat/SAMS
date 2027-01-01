"""Public instructions must be reusable outside a maintainer's test environment."""

from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]


class PortableGuideTests(unittest.TestCase):
    def test_completed_tasks_are_off_the_active_board(self):
        self.assertTrue((ROOT / "backlog/config.yml").is_file(), "Missing maintenance board")
        for folder, completed in (("tasks", False), ("completed", True)):
            for path in (ROOT / "backlog" / folder).glob("*.md"):
                with self.subTest(task=path.name):
                    metadata = path.read_text(encoding="utf-8").split("\n---\n", 1)[0].splitlines()
                    self.assertEqual("status: Done" in metadata, completed,
                                     "Move finished tasks with backlog task archive, or reopen a restored task")

    def test_feedback_has_one_decision_and_evidence_link_per_report(self):
        source = (ROOT / "docs/FEEDBACK.md").read_text()
        header, separator, reports = source.partition("## New reports")
        self.assertTrue(separator)
        self.assertNotIn("## Release assessment", source)
        self.assertIn("https://github.com/mbackschat/SAMS/blob/v1.19.0/docs/FEEDBACK.md#release-assessment", source)
        decisions = []
        for line in header.splitlines():
            if not re.match(r"^\| [A-Z]\d+", line):
                continue
            ids, status, decision = (field.strip() for field in line.strip("|").split("|"))
            self.assertIn(status, ("Delivered", "Practice", "Verify", "Open", "Deferred"))
            self.assertRegex(decision, r"\[[^]]+\]\([^)]+\)")
            if status == "Open":
                task = re.search(r"\bSAMS-[1-9]\d*\b", decision)
                self.assertIsNotNone(task, f"{ids} needs a work item")
                matches = list((ROOT / "backlog/tasks").glob(task[0].lower() + " - *.md"))
                self.assertEqual(len(matches), 1, f"{ids} needs an active task for {task[0]}")
            decisions.extend(ids.split(", "))
        # The v1.19.0 reports have contiguous IDs. Source downloads have no Git history.
        last_id = {"A": 8, "C": 8, "D": 8, "F": 4, "G": 7, "M": 15,
                   "N": 7, "P": 11, "R": 13, "S": 16, "T": 11}
        entries = [f"{group}{n}" for group, end in last_id.items() for n in range(1, end + 1)]
        for line in reports.splitlines():
            if line.startswith("- "):
                match = re.match(r"^- \*\*([A-Z][1-9]\d*)\*\* \S", line)
                self.assertIsNotNone(match, line)
                entries.append(match[1])
        self.assertEqual(len(entries), len(set(entries)))
        self.assertCountEqual(decisions, entries)

    @classmethod
    def setUpClass(cls):
        cls.sections = dict(re.findall(r"^#{2,3} ([^\n]+)\n(.*?)(?=^#{2,3} |\Z)",
                                       (ROOT / "README.md").read_text(), re.M | re.S))

    def test_permit_guidance_explains_when_a_folder_needs_an_update(self):
        playbook = (ROOT / "docs/PLAYBOOK.md").read_text()
        for guide in (self.sections["Remember permission after /clear"],
                      playbook.split("### Remember permission\n")[1].split("\n### ")[0]):
            with self.subTest(guide=guide[:40]):
                remedy = next(line for line in guide.splitlines() if "`UPGRADE_REQUIRED`" in line)
                self.assertIn("saved", remedy)
                self.assertIn("Update SAMS", remedy)
                self.assertIn("#update-an-existing-conversation", remedy)
                self.assertNotIn("#update-an-existing-conversation", guide.split("`UPGRADE_REQUIRED`")[0])

    def test_operating_guides_name_required_capabilities(self):
        docs = ROOT / "docs"
        guides = [ROOT / "README.md", *(docs / "runtimes").glob("*.md"),
                  *(ROOT / "plugins/sams/skills/sams-setup").glob("*.md"),
                  *(ROOT / "integrations").glob("*/README.md")]
        guides.extend(docs / name for name in ("PLAYBOOK.md", "COMMUNICATION.md", "SESSION-START.md",
                                               "CONTAINERS.md", "COOKBOOK.md", "REMOTE.md", "SYNC.md", "T3.md"))
        vague = re.compile(r"\b(?:(?:updated|current|latest) (?:SAMS )?(?:skill|scripts)|"
                           r"older (?:SAMS )?(?:scripts|folders|software))\b", re.I)
        for path in guides:
            with self.subTest(path=path.name):
                for number, line in enumerate(path.read_text().splitlines(), 1):
                    self.assertNotRegex(line, vague, f"{path.name}:{number}")

    def test_readme_separates_notification_modes_and_setup_requirements(self):
        for heading in ("Supported coding agents", "Compare setups"):
            legend = self.sections[heading].split("\n|", 1)[0]
            with self.subTest(heading=heading):
                self.assertIn("⚙️ Requires setup", legend)
                self.assertIn("🟡 Limited", legend)
                self.assertNotIn("🟡 Optional", self.sections[heading])
        rows = [line.split("|")[1:-1] for line in self.sections["Compare setups"].splitlines() if line.startswith("|")]
        for mode in ("idle wake-up", "active-turn"):
            with self.subTest(mode=mode):
                matches = [row for row in rows if "Codex" in row[0] and mode in row[0].lower()]
                self.assertEqual(len(matches), 1)
                self.assertEqual(len(matches[0]), len(rows[0]))

    def test_comparison_starts_collapsed_and_keeps_setup_advice_visible(self):
        comparison = self.sections["Compare setups"].strip()
        self.assertRegex(comparison, r"^<details>\s*<summary>[^<]+</summary>\n\n")
        self.assertTrue(comparison.endswith("\n\n</details>"))
        self.assertIn("\n\n| Feature |", comparison)
        self.assertIn("Shared folder", self.sections["When to use each setup"])

    def test_t3_bridge_is_optional_and_shared_folder_only(self):
        support = self.sections["Supported coding agents"]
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

    def test_readme_covers_each_runtime_at_every_setup_and_monitoring_step(self):
        for heading in ("Install on a new machine", "Update the setup skill",
                        "Update an existing conversation", "Supported coding agents",
                        "Compare setups", "Start the agents", "Monitor incoming messages",
                        "Pause or close", "Resume after a restart", "Join several conversations", "Guides"):
            for name in ("Codex", "Claude Code", "Pi", "OpenCode", "T3"):
                with self.subTest(heading=heading, runtime=name):
                    self.assertRegex(self.sections[heading], rf"\b{name}\b")

    def test_join_guidance_distinguishes_monitoring_from_permission(self):
        start = self.sections["Start the agents"]
        self.assertNotIn("A bare invitation starts monitoring", start)
        self.assertRegex(start, r"Codex and Claude Code [^.]*monitoring by default")
        self.assertIn("check manually", start)
        self.assertIn("#remember-permission-after-clear", start)

    def test_verified_pause_is_copyable_before_exit_or_clear(self):
        prompt = "Pause SAMS and confirm monitoring is stopped."
        readme = self.sections["Pause or close"]
        playbook = (ROOT / "docs/PLAYBOOK.md").read_text().split("### Interruptions and handoffs")[1].split("\n### ")[0]
        for guide in (readme, playbook):
            self.assertIn(f"```text\n{prompt}\n```", guide)
            for term in ("/clear", "folder", "`stopped`", "resume"):
                self.assertIn(term, guide)
        for guide in ("runtimes/CODEX", "runtimes/CLAUDE-CODE", "runtimes/QUICKSTART", "SESSION-START", "COMMUNICATION"):
            self.assertIn(prompt, (ROOT / f"docs/{guide}.md").read_text(), guide)
        for guide, control in (("CODEX", "write_stdin"), ("CLAUDE-CODE", "TaskStop")):
            section = (ROOT / f"docs/runtimes/{guide}.md").read_text().split("## Session changes")[1].split("\n## ")[0]
            self.assertIn(control, section)
            self.assertIn("`stopped`", section)
        self.assertIn("/sams-stop-folder", readme)
        self.assertIn("Ctrl-C", readme)
        skill = (ROOT / "plugins/sams/skills/sams-setup/SKILL.md").read_text()
        self.assertIn("Pause SAMS", skill.split("---", 2)[1])
        self.assertIn("--watcher", skill.split("## Work")[1])
        self.assertNotIn('kill "$inbox_watcher_pid"', (ROOT / "docs/runtimes/OTHER.md").read_text())

    def test_readme_covers_recovery_permissions_and_bounded_intake(self):
        grants = self.sections["Remember permission after /clear"]
        for action in ("SAMS permit", "SAMS permit all", "SAMS permissions", "SAMS revoke", "SAMS revoke all"):
            self.assertIn(f"**{action}**", grants)
        self.assertIn("sandbox", grants)
        self.assertIn("docs/PLAYBOOK.md#remember-permission", grants)
        work = self.sections["Give them a task"]
        self.assertIn("4 KiB", work)
        self.assertIn("docs/COMMUNICATION.md#receiving-and-resuming", work)
        resume = self.sections["Resume after a restart"]
        self.assertIn("pending", resume)
        self.assertIn("#remember-permission-after-clear", resume)
        self.assertIn("docs/runtimes/CLAUDE-CODE.md#session-changes", resume)
        self.assertIn("docs/runtimes/CODEX.md#session-changes", resume)

    def test_skill_updates_cover_marketplaces_linked_skills_and_playbook_only(self):
        updates = self.sections["Update the setup skill"]
        for command in ("codex plugin marketplace upgrade sams", "claude plugin marketplace update sams",
                        "git pull --ff-only"):
            with self.subTest(command=command):
                self.assertIn(command, updates)
        self.assertIn("GitHub Copilot CLI", updates)
        t3 = next(row for row in updates.splitlines() if row.startswith("| T3 Code"))
        self.assertIn("no skill to update", t3.lower())
        self.assertIn("bridge", t3.lower())
        self.assertNotIn("/sams-upgrade", updates)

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
