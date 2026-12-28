"""Exercise the actual hook commands with disposable home and project directories."""

import json
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shlex
import subprocess
import sys
import uuid

from tests import SCRIPTS
from tests.test_mailbox import Exchange, contents


class ContextFixture(Exchange):
    def setUp(self):
        super().setUp()
        self.home = self.root.parent / "private home"
        self.project = self.root.parent / "client project"
        self.home.mkdir()
        self.project.mkdir()
        (self.root / "docs").mkdir()
        (self.root / "docs/PLAYBOOK.md").touch()
        self.session = str(uuid.uuid4())
        self.env = dict(os.environ, HOME=str(self.home), CLAUDE_CODE_SESSION_ID=self.session,
                        CODEX_THREAD_ID=self.session)

    def manage(self, action, runtime="claude", *args, code=0):
        cmd = [sys.executable, "-I", "-B", str(SCRIPTS / "sams_context.py"),
               action, "--runtime", runtime, *args]
        result = subprocess.run(cmd, cwd=self.project, env=self.env, text=True, capture_output=True, timeout=5)
        self.assertEqual(result.returncode, code, result)
        return result.stdout

    def bind(self, runtime="claude", who="b", code=0):
        result = self.manage("bind", runtime, "--root", str(self.root), "--self", who, code=code)
        if not code:
            group, = json.loads(result)["hooks"]["SessionStart"]
            handler, = group["hooks"]
            self.command = shlex.split(handler["command"])

    def hook(self, **kwargs):
        payload = dict(hook_event_name="SessionStart", source="resume", cwd=str(self.project),
                       session_id=self.session)
        payload.update(kwargs)
        result = subprocess.run(self.command, cwd=self.project, env=self.env, input=json.dumps(payload),
                                capture_output=True, text=True, check=True, timeout=5)
        self.assertEqual(result.stderr, "")
        if not result.stdout:
            return ""
        output = json.loads(result.stdout)["hookSpecificOutput"]
        self.assertEqual(output["hookEventName"], "SessionStart")
        return output["additionalContext"]


class SessionContextTests(ContextFixture):
    def test_reminder_uses_the_current_path_after_the_original_python_disappears(self):
        import shutil
        tools = self.home / "tools"
        tools.mkdir()
        entry = tools / "python3"
        entry.symlink_to(shutil.which("python3"))
        self.env["PATH"] = str(tools)
        self.bind()
        self.assertEqual(self.command[:4], ["python3", "-I", "-S", "-B"])
        entry.unlink()
        self.env["PATH"] = os.environ["PATH"]
        self.assertIn("SAMS context", self.hook())

    def test_reminder_points_to_bounded_guidance_without_loading_or_following_links(self):
        quick = self.root / "docs/runtimes/QUICKSTART.md"
        quick.parent.mkdir()
        quick.write_text("DO NOT INJECT")
        self.bind()
        text = self.hook(source="compact")
        self.assertIn(str(quick), text)
        self.assertNotIn("PLAYBOOK.md", text)
        self.assertNotIn("DO NOT INJECT", text)
        quick.unlink()
        quick.symlink_to(self.root / "state/b.md")
        self.assertNotIn(str(quick), self.hook())

    def test_both_runtimes_restore_only_the_bound_context_without_side_effects(self):
        (self.root / "state/b.md").write_text("Private note. Do not copy.")
        self.action("send", "--subject", "Private subject", "--to", "b", who="a", body=b"Private body")
        for runtime in ("claude", "codex"):
            self.bind(runtime)
            before = contents(self.root.parent)
            for source in ("startup", "resume", "compact", "clear"):
                text = self.hook(source=source)
                self.assertIn(str(self.root / "docs/PLAYBOOK.md"), text)
                self.assertIn("participant b", text)
                self.assertIn("pause", text)
                self.assertNotIn("Private", text)
            self.assertEqual(contents(self.root.parent), before)
            self.manage("unbind", runtime)
            self.assertEqual(self.hook(), "")
        self.assertIn("NEW", self.action("take"))

    def test_unrelated_sessions_never_inherit_the_assignment(self):
        self.bind()
        for bad in (dict(source="fork"), dict(source="future"), dict(agent_id="child"),
                    dict(hook_event_name="SubagentStart"), dict(cwd=str(self.home)),
                    dict(session_id=""), dict(session_id=None)):
            self.assertEqual(self.hook(**bad), "")
        for source in ("clear", "resume", "startup"):
            text = self.hook(source=source, session_id=str(uuid.uuid4()))
            self.assertIn("handoff", text)
            self.assertNotIn(str(self.root), text)
            self.assertNotIn("participant b", text)

    def test_pause_survives_repeat_setup_and_requires_an_explicit_resume_by_owner(self):
        self.bind()
        self.manage("pause")
        self.bind()
        self.assertNotIn(str(self.root), self.hook())
        self.assertIn("paused", self.hook())
        self.env["CLAUDE_CODE_SESSION_ID"] = str(uuid.uuid4())
        self.manage("resume", code=1)
        self.bind(code=1)
        self.assertIn("paused", self.hook())
        self.env["CLAUDE_CODE_SESSION_ID"] = self.session
        self.manage("resume")
        self.assertIn(str(self.root), self.hook())

    def test_reject_ambiguous_identity_and_cross_runtime_claims(self):
        self.bind(who="not-on-roster", code=1)
        self.env.pop("CLAUDE_CODE_SESSION_ID")
        self.bind(code=1)
        self.bind("codex")
        self.env["CLAUDE_CODE_SESSION_ID"] = str(uuid.uuid4())
        self.bind(code=1)
        self.bind("claude", who="a")
        self.bind("claude", who="b", code=1)

    def test_stale_session_cannot_remove_the_replacement_binding(self):
        self.bind()
        replacement = str(uuid.uuid4())
        self.env["CLAUDE_CODE_SESSION_ID"] = replacement
        self.manage("unbind", code=1)
        self.manage("unbind", "claude", "--previous", self.session)
        self.bind()
        self.env["CLAUDE_CODE_SESSION_ID"] = self.session
        self.manage("unbind", code=1)
        self.manage("unbind", "claude", "--previous", self.session, code=1)
        self.assertIn("participant b", self.hook(session_id=replacement))

    def test_replacement_storage_and_missing_note_fail_closed(self):
        self.bind()
        config = self.root / "state/exchange/config.json"
        original = config.read_text()
        config.write_text(json.dumps(dict(json.loads(original), exchangeId=uuid.uuid4().hex)))
        self.assertNotIn(str(self.root), self.hook())
        config.write_text(original)
        (self.root / "state/b.md").unlink()
        self.assertNotIn(str(self.root), self.hook())

    def test_only_one_of_two_concurrent_registrations_wins(self):
        def claim(session):
            cmd = [sys.executable, "-I", "-B", str(SCRIPTS / "sams_context.py"),
                   "bind", "--runtime", "claude", "--root", str(self.root), "--self", "b"]
            return subprocess.run(cmd, env=dict(self.env, CLAUDE_CODE_SESSION_ID=session),
                                  cwd=self.project, text=True, capture_output=True, timeout=5)

        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(claim, (self.session, str(uuid.uuid4()))))
        self.assertEqual(sorted(r.returncode for r in results), [0, 1])
        self.assertIn("Existing binding", next(r.stderr for r in results if r.returncode))

    def test_reminder_does_not_retry_remote_publication_or_follow_a_changed_remote(self):
        repo = self.root.parent / "test.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(repo)], check=True)
        self.root = self.root.parent / "replica"
        (self.root / "docs").mkdir(parents=True)
        for guide in ("COMMUNICATION.md", "PLAYBOOK.md"):
            (self.root / "docs" / guide).touch()
        self.call("init", "--self", "b", "--participants", "a", "b", "--remote", str(repo))
        self.bind()
        offline = repo.rename(repo.with_name("offline.git"))
        self.assertIn("QUEUED", self.action("send", "--subject", "Request", "--to", "a", body=b"Test"))
        offline.rename(repo)
        before = contents(self.root.parent)
        self.assertIn("participant b", self.hook())
        row, = json.loads(self.manage("overview"))
        self.assertEqual((row["storage"], row["state"]), ("remote", "recorded"))
        self.assertEqual(before, contents(self.root.parent))
        self.manage("pause")
        before = contents(self.root.parent)
        self.assertIn("paused", self.hook())
        self.assertEqual(before, contents(self.root.parent))
        self.manage("resume")
        path = self.root / "state/exchange/config.json"
        cfg = json.loads(path.read_bytes())
        for change in (dict(remote="other.git"), dict(anchor="1" * 40), dict(self="a"),
                       dict(ready=False), dict(storage="local")):
            with self.subTest(change=change):
                path.write_text(json.dumps(dict(cfg, **change)))
                self.assertNotIn(str(self.root), self.hook())
