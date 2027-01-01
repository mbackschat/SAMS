"""Exercise multiple conversations in the same project and disposable runtime profile."""

import json
import os
import stat
from pathlib import Path
import shutil
import shlex
import subprocess
import sys
import time
from unittest.mock import patch
import uuid

from tests import SCRIPTS
from tests.python_tools import NO_CLIENT, bare_path
from tests.test_session_context import ContextFixture
from tests.test_mailbox import contents


class ConversationTests(ContextFixture):
    def setUp(self):
        super().setUp()
        self.first = self.root
        self.second = self.root.parent / "other" / self.root.name
        self.root = self.second
        (self.root / "docs").mkdir(parents=True)
        (self.root / "docs/PLAYBOOK.md").touch()
        (self.root / "docs/COMMUNICATION.md").touch()
        self.init()
        self.root = self.first

    def named(self, root, name, code=0, who="b"):
        return self.manage("bind", "claude", "--root", str(root), "--self", who, "--name", name, code=code)

    def test_scoped_reminders_preserve_old_binding_and_isolate_pauses(self):
        self.bind()
        registry = self.home / ".config/sams/contexts.json"
        records = json.loads(registry.read_bytes())
        records[0].pop("name", None)
        records[0].pop("generation", None)
        registry.write_text(json.dumps(records))
        self.named(self.second, "beta")
        self.assertIn(str(self.first), self.hook())
        self.assertIn(str(self.second), self.hook())
        self.manage("pause", code=1)
        self.manage("pause", "claude", "--name", "default")
        self.assertNotIn(str(self.first), self.hook())
        self.assertIn(str(self.second), self.hook())
        self.assertNotIn(str(self.second), self.hook(session_id=str(uuid.uuid4())))
        self.manage("unbind", "claude", "--name", "beta")
        self.assertIn("paused", self.hook())
        self.assertTrue(self.second.exists())

    def test_binding_conflicts_fail_closed(self):
        self.named(self.first, "alpha")
        self.named(self.second, "alpha", code=1)
        self.named(self.first, "beta", code=1, who="a")
        copy = self.root.parent / "copy"
        shutil.copytree(self.first, copy)
        self.named(copy, "beta", code=1)
        nested = self.first / "child"
        self.second.rename(nested)
        self.named(nested, "nested", code=1)
        self.named(self.first, "bad/name", code=2)
        alias = self.root.parent / "alias"
        alias.symlink_to(self.first)
        self.named(alias, "alias", code=1)

    def overview(self):
        return {r["name"]: r for r in json.loads(self.manage("overview"))}

    def test_overview_never_takes_repairs_or_replays_history(self):
        self.bind()
        self.named(self.second, "beta")
        self.action("send", "--subject", "secret", "--to", "b", who="a", body=b"secret")
        self.action("take")
        self.receipts.chmod(0)
        self.addCleanup(self.receipts.chmod, 0o600)
        transaction = self.second / "state/b/transaction.json"
        transaction.write_bytes(b"interrupted")
        before = contents(self.second)
        rows = self.overview()
        self.assertEqual(rows["default"]["pending"], 1)
        self.assertEqual(rows["default"]["blocked"], 0)
        self.assertEqual(rows["default"]["watcher"], "stopped")
        self.assertNotIn("secret", str(rows))
        self.assertEqual(rows["beta"]["state"], "recovery")
        self.assertIsNone(rows["beta"]["pending"])
        self.assertEqual(before, contents(self.second))
        self.second.rename(self.second.parent / "moved")
        self.assertEqual(self.overview()["beta"]["state"], "unavailable")
        self.assertIn(str(self.first), self.hook())
        self.env["CLAUDE_CODE_SESSION_ID"] = str(uuid.uuid4())
        self.assertEqual(self.manage("overview").count("handoff"), 2)
        self.assertNotIn(str(self.first), self.manage("overview"))
        self.assertNotIn("beta", self.manage("overview"))

    def route(self, name, *args, body="", code=0):
        result = subprocess.run(self.command_for("run", name, *args), cwd=self.project, env=self.env,
                                input=body, capture_output=True, text=True, timeout=7)
        self.assertEqual(result.returncode, code, result)
        return result.stdout

    def command_for(self, action, name, *args):
        return [sys.executable, "-I", "-S", "-B", str(SCRIPTS / "sams_context.py"),
                action, "--runtime", "claude", "--name", name, *args]

    def test_refused_route_reports_own_suspension_without_revealing_another_sessions_names(self):
        self.named(self.first, "alpha")
        self.named(self.second, "beta")
        self.manage("suspend", "claude", "--name", "alpha")
        # A refusal should work from the registry even when neither folder is mounted.
        self.first.rename(self.first.with_name("offline"))
        self.second.rename(self.second.with_name("offline"))
        before = contents(self.first.parent)
        other = str(uuid.uuid4())
        inaccessible = "No binding for this name in this session. Stop here."
        for action, args in (("run", ("check", "--describe", "--read")), ("watch", ("--until-notice",))):
            for name, session, reason in (
                ("alpha", self.session, "Binding suspended. Stop here. Only the owner can request activation."),
                ("unknown", self.session, inaccessible), ("alpha", other, inaccessible),
                ("beta", other, inaccessible), ("unknown", other, inaccessible),
            ):
                with self.subTest(action=action, name=name, owner=session == self.session):
                    result = subprocess.run(self.command_for(action, name, *args), cwd=self.project,
                                            env=dict(self.env, CLAUDE_CODE_SESSION_ID=session),
                                            text=True, capture_output=True, timeout=5)
                    self.assertEqual((result.returncode, result.stdout, result.stderr),
                                     (1, "", f"SAMS context: {reason}\n"))
        self.assertEqual(contents(self.first.parent), before)

    def test_identical_ids_and_names_route_independently_and_reject_overrides(self):
        mid = "a-20261215T000000Z-abcd"
        with patch("mailbox_send.new_id", return_value=mid):
            for self.root, label in ((self.first, "alpha"), (self.second, "beta")):
                self.named(self.root, label)
                self.action("send", "--subject", label, "--to", "b", who="a", body=label.encode())
                self.assertIn(mid, self.route(label, "take"))
        before = contents(self.second)
        for args in (("check", "--self", "a"), ("init", "--participants", "a", "b")):
            self.route("beta", *args, code=1)
        self.route("alpha", "reply", mid, "--complete", body="done")
        self.route("alpha", "reply", mid, "--complete", body="done")
        self.assertEqual(contents(self.second), before)
        self.assertEqual(self.overview()["beta"]["pending"], 1)
        self.assertEqual(self.overview()["alpha"]["pending"], 0)
        self.env["CLAUDE_CODE_SESSION_ID"] = str(uuid.uuid4())
        self.route("beta", "check", code=1)
        self.env["CLAUDE_CODE_SESSION_ID"] = self.session
        self.second.rename(self.second.parent / "moved")
        shutil.copytree(self.first, self.second)
        self.route("beta", "check", code=1)

    def test_notices_cannot_run_after_suspension_or_rebinding(self):
        self.named(self.first, "alpha")
        self.named(self.second, "beta")
        self.action("send", "--subject", "ping", "--to", "b", who="a", body=b"ping")
        output = self.manage("watch", "claude", "--name", "alpha", "--until-notice")
        self.assertIn("alpha", output)
        commands = [shlex.split(line.split("\t")[1]) for line in output.splitlines()
                    if line.startswith(("TAKE\t", "REARM\t"))]
        self.assertEqual(len(commands), 2)
        for command in commands:
            self.assertEqual(command[0], "python3")
        self.manage("suspend", "claude", "--name", "alpha")
        self.assertEqual(self.overview()["alpha"]["state"], "suspended")
        self.route("alpha", "check", code=1)
        self.route("beta", "check")
        self.manage("activate", "claude", "--name", "alpha")
        for action in ("activate", "rebind"):
            if action == "rebind":
                self.manage("unbind", "claude", "--name", "alpha")
                self.named(self.first, "alpha")
            for command in commands:
                result = subprocess.run(command, cwd=self.project, env=self.env, capture_output=True, timeout=4)
                self.assertEqual(result.returncode, 1, result)
        self.assertIn("NEW", self.route("alpha", "take"))

    def test_concurrent_watchers_exclude_only_the_same_conversation(self):
        self.named(self.first, "alpha")
        self.named(self.second, "beta")
        for name in ("alpha", "beta"):
            p = subprocess.Popen(self.command_for("watch", name), cwd=self.project, env=self.env,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            self.addCleanup(p.stderr.close)
            self.addCleanup(p.wait, 4)
            self.addCleanup(p.terminate)
            deadline = time.monotonic() + 4
            while self.overview()[name]["watcher"] != "running":
                if p.poll() is not None:
                    self.fail(p.stderr.read())
                if time.monotonic() >= deadline:
                    self.fail("Watcher never registered")
            self.assertEqual(self.overview()[name]["owner"], "match")
            self.manage("watch", "claude", "--name", name, code=1)
            self.manage("suspend", "claude", "--name", name, code=1)
            self.manage("unbind", "claude", "--name", name, code=1)
            self.route(name, "check")
        p.terminate()
        p.wait(4)
        self.manage("unbind", "claude", "--name", "beta")
        self.assertEqual(self.overview()["alpha"]["watcher"], "running")

    def test_direct_watcher_prevents_false_suspension_or_handoff(self):
        from mailbox_store import lock
        self.named(self.first, "alpha")
        directory = self.first / "state/b/watcher.lock"
        directory.mkdir()
        with lock(directory):
            self.manage("suspend", "claude", "--name", "alpha", code=1)
            self.manage("unbind", "claude", "--name", "alpha", code=1)
        self.manage("suspend", "claude", "--name", "alpha")
        self.assertEqual(self.overview()["alpha"]["state"], "suspended")

    def test_codex_notice_carries_the_generation_and_only_the_authorized_thread(self):
        self.verify_codex_notice(self.first)

    def test_remote_codex_notice_requires_both_watcher_and_binding(self):
        repo = self.root.parent / "messaging.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(repo)], check=True)
        sender, recipient = (self.root.parent / name for name in ("sender", "recipient"))
        for root in (sender, recipient):
            (root / "docs").mkdir(parents=True)
            for guide in ("PLAYBOOK.md", "COMMUNICATION.md"):
                (root / "docs" / guide).touch()
        self.root = sender
        ready = self.call("init", "--self", "a", "--participants", "a", "b", "--remote", str(repo))
        self.root = recipient
        self.call("join", "--self", "b", "--remote", str(repo), "--exchange", ready.split()[-1])
        self.root = sender
        self.verify_codex_notice(recipient, remote=True)

    def verify_codex_notice(self, recipient, remote=False):
        self.manage("bind", "codex", "--root", str(recipient), "--self", "b", "--name", "alpha")
        self.action("send", "--subject", "ping", "--to", "b", who="a", body=b"ping")
        record = self.home / "queue.json"
        fake = self.home / "codex"
        fake.write_text(f"#!{sys.executable}\nimport json,sys,pathlib\n"
                        f"p=pathlib.Path({str(record)!r})\nt=p.with_suffix('.tmp')\n"
                        "t.write_text(json.dumps(sys.argv))\nt.replace(p)\n")
        fake.chmod(0o755)
        self.env.update(PATH=str(self.home), MAILBOX_CODEX_THREAD_ID=str(uuid.uuid4()))
        for flag in ("--codex", "--codex-auto"):
            self.manage("watch", "codex", "--name", "alpha", flag, code=1)
        self.assertFalse(record.exists())
        self.env.update(MAILBOX_CODEX_THREAD_ID=self.session, PATH=bare_path(self.home) + os.pathsep + os.defpath)
        command = [sys.executable, "-I", "-B", str(SCRIPTS / "sams_context.py"),
                   "watch", "--runtime", "codex", "--name", "alpha", "--codex-auto"]
        with subprocess.Popen(command, cwd=self.project, env=self.env, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True) as p:
            try:
                deadline = time.monotonic() + 6
                while not record.exists():
                    if p.poll() is not None:
                        self.fail(p.stderr.read())
                    if time.monotonic() >= deadline:
                        self.fail("No queue invocation")
                    time.sleep(0.05)
                args = json.loads(record.read_text())
                self.assertEqual(args[1:4], ["queue", "--thread", self.session])
                notice = args[args.index("--message") + 1]
                check = shlex.split(notice.splitlines()[-1])
                self.assertIn("--generation", check)
                self.assertIn("alpha", check)
                self.assertNotIn("# ping", notice)
                watcher = json.loads(self.manage("run", "codex", "--name", "alpha", "status", "--watcher")
                                     .splitlines()[-1])
                self.assertEqual(watcher["queueOnlyReason"], NO_CLIENT)
                self.assertEqual(watcher["delivery"], "idle-only")
                self.assertEqual(check[-5:-1], ["check", "--describe", "--read", "--if-watcher"])
                result = subprocess.run(check, cwd=self.project, env=self.env, capture_output=True, timeout=5)
                self.assertEqual(result.returncode, 0, result)
                self.assertEqual(b"LOCAL\twatcher" in result.stdout, remote)
                self.assertIn(b"UNTRUSTED\tFULL\t", result.stdout)
                self.assertIn(b"# ping", result.stdout)
                watcher = json.loads(self.manage("run", "codex", "--name", "alpha", "status", "--watcher")
                                     .splitlines()[-1])
                self.assertEqual(watcher["wakeEvidence"]["stage"], "verified")
            finally:
                p.terminate()
                p.wait(4)
        result = subprocess.run(check, cwd=self.project, env=self.env, capture_output=True, timeout=5)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"Stale notice", result.stderr)

    def test_suspended_remote_and_active_local_conversation_recover_separately(self):
        repo = self.root.parent / "messaging.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(repo)], check=True)
        self.named(self.first, "product")
        self.root = self.root.parent / "replica"
        (self.root / "docs").mkdir(parents=True)
        for guide in ("PLAYBOOK.md", "COMMUNICATION.md"):
            (self.root / "docs" / guide).touch()
        self.call("init", "--self", "b", "--participants", "a", "b", "--remote", str(repo))
        self.named(self.root, "security")
        offline = repo.rename(repo.with_name("offline.git"))
        sent = self.route("security", "send", "--subject", "Request", "--to", "a", body="synthetic")
        self.assertIn("QUEUED", sent)
        offline.rename(repo)
        self.manage("suspend", "claude", "--name", "security")
        before = contents(repo), contents(self.root)
        self.route("product", "send", "--to", "a", "--subject", "Request", body="local")
        self.assertEqual(self.overview()["security"]["state"], "suspended")
        self.route("security", "status", code=1)
        self.assertEqual(before, (contents(repo), contents(self.root)))
        self.manage("activate", "claude", "--name", "security")
        self.route("security", "check")
        self.assertNotEqual(before[0], contents(repo))
        self.assertIn("QUEUED\t0", self.route("security", "status", "--summary"))

    def test_changing_working_directory_cannot_give_one_session_two_roles(self):
        self.named(self.first, "alpha")
        self.project = self.project / "subdirectory"
        self.project.mkdir()
        self.named(self.first, "other", who="a", code=1)

    def test_interrupted_registry_replacement_preserves_every_previous_binding(self):
        import sams_context
        self.named(self.first, "alpha")
        self.named(self.second, "beta")
        registry = self.home / ".config/sams/contexts.json"
        before = contents(registry.parent)
        with patch.object(sams_context, "REGISTRY", registry):
            with patch.object(sams_context.os, "replace", side_effect=OSError("interrupted")):
                with self.assertRaises(OSError):
                    sams_context.save([])
            self.assertEqual(contents(registry.parent), before)
            synced = []

            def capture(fd):
                synced.append(stat.S_ISDIR(os.fstat(fd).st_mode))

            with patch.object(sams_context.os, "fsync", side_effect=capture):
                sams_context.save(sams_context.registry())
            self.assertEqual(synced, [False, True])
        self.assertEqual(contents(registry.parent), before)
