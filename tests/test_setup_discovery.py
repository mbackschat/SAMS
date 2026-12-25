"""Check the standalone setup skill in a disposable project and home."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import uuid

from tests.test_mailbox import contents
from tests.test_session_context import ContextFixture


SKILL = Path(__file__).resolve().parents[1] / "plugins/sams/skills/sams-setup"


class DiscoveryTests(ContextFixture):
    def discover(self, runtime="codex", *, cwd=None, env=None, code=0):
        before = contents(self.project.parent)
        result = subprocess.run(
            [sys.executable, "-ISB", str(SKILL / "scripts/discover.py"), runtime],
            cwd=cwd or self.project, env=env or self.env, text=True, capture_output=True, timeout=5)
        self.assertEqual(contents(self.project.parent), before)
        self.assertEqual(result.returncode, code, result)
        return result.stdout.strip()

    def test_short_prompts_choose_discovery_or_guided_creation(self):
        skill = (SKILL / "SKILL.md").read_text()
        metadata = skill.split("---", 2)[1].lower()
        for prompt in ("use sams", "use sams setup", "create new sams"):
            self.assertIn(prompt, metadata)
        self.assertIn("scripts/discover.py", skill)
        self.assertIn("NONE", skill)
        self.assertIn("read-only", skill)
        self.assertIn("ask which", skill.lower())
        self.assertIn("no lookups", skill.lower())

    def test_closed_folders_never_invite_resume_or_recreation(self):
        self.bind("codex")
        self.action("close")
        self.assertEqual(self.discover(), "CLOSED default")
        self.assertEqual(self.discover("other", cwd=self.root), 'CLOSED "."')
        self.assertFalse(self.hook())
        overview, = json.loads(self.manage("overview", "codex"))
        self.assertEqual(overview["state"], "closed")
        self.manage("run", "codex", "--name", "default", "check", code=1)
        self.action("reopen")
        self.assertEqual(self.discover(), "REGISTERED default")
        self.assertIn(str(self.root), self.hook())

    def test_empty_project_never_treats_the_skill_or_software_as_an_exchange(self):
        (self.project / "scripts").mkdir()
        (self.project / "scripts/mailbox.py").touch()
        (self.project / "docs").mkdir()
        (self.project / "docs/COMMUNICATION.md").touch()
        self.assertEqual(self.discover(), "NONE")
        self.assertEqual(self.discover("other"), "NONE")

    def test_local_candidates_include_direct_children_without_recursive_search(self):
        self.action("send", "--subject", "secret", "--to", "b", who="a", body=b"private message")
        self.assertEqual(self.discover(cwd=self.root), 'CANDIDATE (storage unknown) "."')
        shutil.copytree(self.root, self.project / "deeper/unrelated")
        (self.project / "link").symlink_to(self.root)
        self.assertEqual(self.discover(), "NONE")
        shutil.copytree(self.root, self.project / "first")
        shutil.copytree(self.root, self.project / "second")
        self.assertEqual(self.discover().splitlines(), ['CANDIDATE (storage unknown) "first"', 'CANDIDATE (storage unknown) "second"'])

    def test_partial_or_redirected_state_is_not_a_fresh_start(self):
        (self.project / "state/exchange").mkdir(parents=True)
        self.assertNotEqual(self.discover(code=1), "NONE")
        (self.project / "state/exchange/config.json").symlink_to(self.root / "state/exchange/config.json")
        self.assertNotEqual(self.discover(code=1), "NONE")

    def test_starting_at_home_does_not_scan_unrelated_projects(self):
        shutil.copytree(self.root, self.home / "other project")
        self.assertEqual(self.discover(cwd=self.home), "NONE")

    def test_one_registered_folder_is_one_candidate_even_when_paused(self):
        self.root = self.root.rename(self.project / "alpha")
        self.bind("codex")
        self.assertEqual(self.discover(), "REGISTERED default")
        self.manage("suspend", "codex", "--name", "default")
        self.assertEqual(self.discover(), "PAUSED")
        shutil.copytree(self.root, self.project / "beta")
        self.assertEqual(self.discover().splitlines(), ['CANDIDATE (storage unknown) "beta"', 'PAUSED'])

    def test_project_records_respect_runtime_session_and_pauses(self):
        for runtime in ("codex", "claude"):
            self.bind(runtime)
            self.assertEqual(self.discover(runtime), "REGISTERED default")
            self.assertEqual(self.discover("other"), "NONE")
            self.assertEqual(self.discover(runtime, cwd=self.home), "NONE")
            other = dict(self.env, CLAUDE_CODE_SESSION_ID=str(uuid.uuid4()), CODEX_THREAD_ID=str(uuid.uuid4()))
            self.assertEqual(self.discover(runtime, env=other), "HANDOFF")
            self.manage("pause", runtime)
            self.assertEqual(self.discover(runtime), "PAUSED")
            self.manage("unbind", runtime)

    def test_missing_registered_folder_and_invalid_registry_never_start_creation(self):
        self.bind("codex")
        self.root.rename(self.project.parent / "moved")
        self.assertEqual(self.discover(), "REGISTERED default")
        (self.home / ".config/sams/contexts.json").write_text("broken")
        self.assertNotEqual(self.discover(code=1), "NONE")
