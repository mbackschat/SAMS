"""Fresh setup runs through the installed skill without project imports or network lookups."""

import importlib.util
import io
import json
import os
from pathlib import Path
import re
import select
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import unittest
import uuid
from unittest.mock import patch
import zipfile

from tests.python_tools import NO_CLIENT, bare_path, install_client

SOURCE = Path(__file__).resolve().parents[1]
SKILL = SOURCE / "plugins/sams/skills/sams-setup"


spec = importlib.util.spec_from_file_location("software", SKILL / "scripts/software.py")
software = importlib.util.module_from_spec(spec)
spec.loader.exec_module(software)


class SetupCommandTests(unittest.TestCase):
    def test_release_must_include_every_current_runtime_module(self):
        helpers = {"install_skill.py", "pin_setup.py"}
        expected = {f"scripts/{p.name}" for p in (SOURCE / "scripts").glob("*.py") if p.name not in helpers}
        self.assertEqual(expected, {p for p in software.FILES if p.startswith("scripts/")})
        shutil.copytree(SKILL / "scripts", self.market / "plugins/sams/skills/sams-setup/scripts")
        for name in software.ADDITIONS:
            path = self.market / name
            data = path.read_bytes()
            path.unlink()
            result = subprocess.run([sys.executable, "-ISB", "scripts/pin_setup.py", "--check"],
                                    cwd=self.market, env=self.env, text=True, capture_output=True)
            path.write_bytes(data)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Incomplete current software", result.stderr)

    def test_notice_module_is_pinned_without_changing_pre_119_software_digests(self):
        relative = "scripts/mailbox_notices.py"
        files = software.checkout(self.market)
        self.assertIn(relative, files.keys())
        before = software.digest(files)
        (self.market / relative).unlink()
        previous = software.checkout(self.market)
        self.assertNotEqual(software.digest(previous), before)
        self.assertNotIn(relative, previous)
        with patch.object(software, "sources", return_value=[self.market]), patch.object(software, "HERE", self.pins.parent):
            with self.assertRaisesRegex(ValueError, "unavailable"):
                software.load(None, False)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.home = self.root / "home"
        self.home.mkdir()
        self.env = dict(HOME=str(self.home), PATH="", PYTHONPATH=str(self.root))
        (self.root / "mailbox_cli.py").write_text("raise RuntimeError('project code')")
        self.helper = self.home / "skill/scripts/setup.py"
        shutil.copytree(SKILL, self.helper.parents[1])
        self.market = self.home / ".codex/.tmp/marketplaces/sams"
        self.populate(self.market)
        # Exercise candidate files without requiring a published revision for work in progress.
        self.pins = self.helper.with_name("software.json")
        pins = json.loads(self.pins.read_bytes())
        pins[0]["sha256"] = software.digest(software.checkout(self.market))
        self.pins.write_text(json.dumps(pins))

    def populate(self, path):
        for entry in ("scripts", "docs"):
            shutil.copytree(SOURCE / entry, path / entry,
                            ignore=shutil.ignore_patterns("archive", "__pycache__"))
        for entry in ("README.md", "LICENSE"):
            shutil.copyfile(SOURCE / entry, path / entry)

    def setup_command(self, *args, ok=True, monitor="off"):
        if monitor:
            args = (*args, "--monitor", monitor)
        result = subprocess.run([sys.executable, "-ISB", str(self.helper), *map(str, args)],
                                capture_output=True, text=True, env=self.env, cwd=self.root, timeout=20)
        if ok:
            self.assertEqual(result.returncode, 0, result)
            self.assertFalse(result.stderr, result)
            self.assertNotIn("READY\t", result.stdout)
            self.assertTrue(result.stdout.startswith("FOLDER_ONLY\t" if monitor == "off" else "MONITOR_PENDING\t"))
        else:
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("READY\t", result.stdout)
            self.assertNotIn("Traceback", result.stderr)
        return result.stdout + result.stderr

    def roots(self, *args, ok=True):
        result = subprocess.run([sys.executable, "-ISB", str(self.helper), "configure", *map(str, args)],
                                capture_output=True, text=True, env=self.env, cwd=self.root, timeout=20)
        self.assertEqual(result.returncode, 0 if ok else 1, result)
        self.assertNotIn("Traceback", result.stderr)
        return result.stdout + result.stderr

    def test_optional_roots_keep_full_path_setup_and_invitation_private(self):
        registry = self.home / ".config/sams/roots.json"
        self.assertIn("NONE", self.roots())
        self.assertFalse(registry.exists())
        for provider in ("owncloud", "onedrive"):
            account = self.root / (provider + " first")
            account.mkdir()
            key = provider + "/work"
            self.assertIn("SAVED", self.roots(key, account))
            self.assertEqual(registry.stat().st_mode & 0o777, 0o600)
            self.assertIn(key, self.roots())
            self.assertIn("replace", self.roots(key, self.home, ok=False))
            local = self.root / (provider + " local")
            args = ["--" + provider, "@work", "--share", "Team/Review"]
            invite = self.setup_command("create", local, "a", "b", *args)
            self.assertNotIn(str(account), invite)
            self.assertNotIn("@work", invite)
            token = invite.splitlines()[0].split()[-1]
            pin = invite.split("SAMS at ")[1].split()[0].rstrip(".")
            dest = account / "Team/Review"
            self.assertTrue((dest / "manifest.json").is_file())
            cfg = local / "state/exchange/config.json"
            original = cfg.read_bytes()
            self.assertNotIn(bytes(account), original)
            self.assertTrue(json.loads(original)["remote"].startswith("@" + key + "/"))
            peer = self.root / (provider + " peer")
            self.setup_command("join", peer, "b", "a", *args, "--exchange", token, "--ref", pin)
            self.assertNotIn(bytes(account), (peer / "state/exchange/config.json").read_bytes())
            saved = registry.read_bytes()
            registry.unlink()
            result = subprocess.run([sys.executable, "-B", local / "scripts/mailbox.py",
                                     "doctor", "--self", "a"], env=self.env, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Configure SAMS", result.stderr + result.stdout)
            self.assertEqual(cfg.read_bytes(), original)
            self.assertIn("Configure SAMS", self.setup_command("create", "wrong", "c", "d", *args, ok=False))
            self.assertFalse((self.root / "wrong").exists())
            fresh = account / "Team/Other"
            self.setup_command("create", provider + " fallback", "c", "d",
                               "--" + provider, fresh, "--share", "Team/Other")
            self.assertFalse(registry.exists())
            registry.write_bytes(saved)

    def test_invitation_without_saved_root_support_requests_the_full_path(self):
        (self.market / "scripts/mailbox_sync_io.py").write_text("")
        pins = json.loads(self.pins.read_bytes())
        pins[0]["sha256"] = software.digest(software.checkout(self.market))
        self.pins.write_text(json.dumps(pins))
        result = self.setup_command("join", "peer", "b", "a", "--owncloud", "@work", "--share", "Team/Review",
                                    "--exchange", "a" * 64, "--ref", pins[0]["commit"], ok=False)
        self.assertIn("saved roots", result)
        self.assertIn("full local", result)
        self.assertFalse((self.root / "peer").exists())

    def test_configure_inspection_needs_no_temporary_directory_or_writes(self):
        script = """import runpy, sys, tempfile
def denied(*args, **kwargs):
    raise PermissionError("no temporary storage")
tempfile.TemporaryDirectory = tempfile.mkstemp = denied
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""
        for expected in ("NONE", "AVAILABLE"):
            if expected == "AVAILABLE":
                self.roots("onedrive/team", self.root)
            config = self.home / ".config/sams/roots.json"
            original = config.read_bytes() if config.exists() else None
            result = subprocess.run([sys.executable, "-ISB", "-c", script, str(self.helper), "configure"],
                                    capture_output=True, text=True, env=self.env, cwd=self.root, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(expected, result.stdout)
            self.assertEqual(config.read_bytes() if config.exists() else None, original)

    def test_configure_refuses_ambiguous_or_unsafe_paths(self):
        link = self.root / "alias"
        link.symlink_to(self.home)
        for key, path in (("bad/work", self.home), ("onedrive/../work", self.home), ("onedrive/work", link),
                          ("owncloud/work", "/"), ("owncloud/work", self.root / "absent")):
            self.roots(key, path, ok=False)
        self.assertIn("NONE", self.roots())
        self.roots("owncloud/personal", self.home)
        for sub in ("../escape", "/absolute", ".hidden", "A/../B"):
            self.setup_command("create", "wrong", "a", "b", "--owncloud", "@personal", "--share", sub, ok=False)
        self.assertFalse((self.root / "wrong").exists())
        self.assertFalse((self.root / "escape").exists())
        self.assertFalse((self.home / ".hidden").exists())

    def test_codex_preflight_failures_cannot_leave_an_unmonitored_conversation(self):
        for thread in ("", "wrong", str(uuid.uuid4())):
            with self.subTest(thread=thread):
                self.env["CODEX_THREAD_ID"] = thread
                result = self.setup_command("create", "local", "a", "b", monitor="codex", ok=False)
                self.assertIn("codex queue", result)
                self.assertFalse((self.root / "local").exists())
        self.assertIn("FOLDER_ONLY", self.setup_command("create", "local", "a", "b"))

    def test_default_codex_creator_and_replica_join_run_until_stopped(self):
        self.codex_pair(saved=False, flag="--onedrive")

    def test_saved_account_supports_the_same_supervised_codex_pair(self):
        self.codex_pair(saved=True, flag="--owncloud")

    @unittest.skipIf(sys.version_info < (3, 11), "active-turn client requires Python 3.11+")
    def test_two_monitored_folders_reuse_the_profile_client_offline(self):
        wheel = install_client(self.home / ".codex")
        self.codex_pair(saved=True, flag="--owncloud", active=True)
        self.assertEqual(list(self.root.rglob("*.whl")), [wheel])
        for participant in ("provider", "consumer"):
            self.assertFalse(list((self.root / participant).rglob("pyvenv.cfg")))

    def codex_pair(self, *, saved, flag, active=False):
        self.env.update(CODEX_THREAD_ID=str(uuid.uuid4()), PATH=bare_path(self.home))
        fake = self.home / "codex"
        fake.write_text('#!/bin/sh\necho --resume\n')
        fake.chmod(0o755)
        provider = self.root / "Account with spaces"
        provider.mkdir()
        sync = provider / "Team" / "review"
        if saved:
            self.roots("owncloud/work", provider)
        location = [flag, "@work" if saved else sync, "--share", "Team/review"]
        invitation = []
        for action, who, peer in (("create", "provider", "consumer"), ("join", "consumer", "provider")):
            self.env["CODEX_THREAD_ID"] = str(uuid.uuid4())
            folder = self.root / who
            command = [sys.executable, "-ISB", self.helper, action, folder, who, peer, *location, *invitation]
            with subprocess.Popen(command, cwd=self.root, env=self.env, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, bufsize=0) as job:
                try:
                    def line():
                        self.assertTrue(select.select([job.stdout], [], [], 10)[0])
                        return job.stdout.readline().decode().strip()
                    result = line()
                    self.assertTrue(result.startswith("MONITOR_PENDING\t"), result)
                    invite = ""
                    if action == "create":
                        invite = line()
                        self.assertIn("ask", invite.lower())
                        self.assertIn("full local path", invite)
                        self.assertIn("Team/review", invite)
                        self.assertNotIn(str(provider), invite)
                        token = invite.split("Exchange ")[1].split()[0].rstrip(".")
                        invitation = ["--exchange", token, "--ref", invite.split("SAMS at ")[1].split()[0].rstrip(".")]
                    hint = "" if active else line()
                    if not active:
                        for detail in ("wait until idle", "Active setup", "docs/runtimes/CODEX.md#active-turns"):
                            self.assertIn(detail, hint)
                    announcement = line()
                    self.assertTrue(announcement.startswith("MONITORING\t"), announcement)
                    status = json.loads(announcement.split("\t")[1])
                    self.assertEqual((status["sessionGuard"], status["owner"], status["wake"]),
                                     (job.pid, "match", "configured"))
                    if active:
                        self.assertTrue(status["activeTurn"])
                        self.assertEqual(status["delivery"], "active-and-idle")
                    else:
                        self.assertEqual(status["queueOnlyReason"], NO_CLIENT)
                        self.assertEqual(status["delivery"], "idle-only")
                    output = "\n".join(filter(None, (result, invite, hint, announcement))) + "\n"
                    self.assertLessEqual(len(output.encode()), 1024)
                    self.assertIsNone(job.poll())
                finally:
                    if job.poll() is None:
                        job.send_signal(signal.SIGINT)
                        job.wait(timeout=5)

    def test_invitation_leaves_monitoring_with_each_owner_even_if_creator_declines(self):
        for mode, settings in (("local", []), ("synced", ["--owncloud", self.root / "cloud/team", "--share", "team"])):
            with self.subTest(mode=mode):
                if settings:
                    (self.root / "cloud").mkdir()
                result = self.setup_command("create", mode, "a", "b", *settings, monitor="off")
                self.assertIn("FOLDER_ONLY", result)
                self.assertNotIn("MONITOR_REQUIRED", result)
                self.assertIn("Verify monitoring unless", result)

    def test_role_names_grant_no_work_and_do_not_override_an_owners_brief(self):
        cloud = self.root / "cloud"
        cloud.mkdir()
        for mode, storage in (("local", []), ("synced", ["--owncloud", cloud / "review", "--share", "review"])):
            with self.subTest(mode=mode):
                result = self.setup_command("create", mode, "author", "reviewer", "observer", *storage)
                _, review, observe = result.splitlines()
                for name, invite in (("reviewer", review), ("observer", observe)):
                    self.assertIn(f"as {name}.", invite)
                    self.assertIn("Honor pauses", invite)
                    self.assertIn("without my approval" if storage else "Only this conversation", invite)
                    self.assertNotIn("No sends or changes", invite)
                    self.assertNotIn("I authorize", invite)

    def test_claude_start_instructions_require_a_live_background_job(self):
        self.env["CLAUDE_CODE_SESSION_ID"] = str(uuid.uuid4())
        result = self.setup_command("create", "my folder", "reviewer", "author", monitor="claude")
        self.assertIn("WATCH\t", result)
        self.assertIn("--claude\n", result)
        self.assertIn("WAIT\t", result)
        self.assertIn("--claude-wait-auto", result)
        self.assertNotIn("TAKE\t", result)
        self.assertIn("VERIFY\t", result)
        self.assertNotIn("MONITORING\t", result)
        self.assertLessEqual(len(result.encode()), 1024)

    def test_claude_setup_keeps_explicit_boundaries_and_intake_for_older_waiters(self):
        self.env["CLAUDE_CODE_SESSION_ID"] = str(uuid.uuid4())
        watcher = self.market / "scripts/watch_inbox.py"
        watcher.write_bytes(watcher.read_bytes().replace(b"--claude-wait-auto", b"--unsupported"))
        pins = json.loads(self.pins.read_bytes())
        pins[0]["sha256"] = software.digest(software.checkout(self.market))
        self.pins.write_text(json.dumps(pins))
        result = self.setup_command("create", "local", "reviewer", "author", monitor="claude")
        for expected in ("--after-state --claude\n", "--after-state --claude-wait\n", "WAIT exit 0",
                         "TAKE\t", "check --self reviewer --describe --read"):
            self.assertIn(expected, result)

    def test_claude_replica_creators_print_compact_runnable_commands_and_complete_invitations(self):
        self.env["CLAUDE_CODE_SESSION_ID"] = str(uuid.uuid4())
        self.env["PATH"] = os.environ["PATH"]
        for mode in ("onedrive", "owncloud", "remote"):
            with self.subTest(mode=mode):
                share = self.root / mode
                if mode == "remote":
                    subprocess.run(["git", "init", "-q", "--bare", str(share)], check=True)
                    args = ["--remote", share]
                else:
                    share.mkdir()
                    args = ["--" + mode, share / "Team/my sync", "--share", "Team/my sync"]
                folder = self.root / ("SAMS " + mode)
                out = self.setup_command("create", folder, "provider", "consumer", *args, monitor="claude")
                self.assertLessEqual(len(out.encode()), 1024, out)
                _, invite, *jobs = out.splitlines()
                self.assertIn("consumer provider", invite)
                self.assertIn("Exchange ", invite)
                self.assertIn("SAMS at " + json.loads(self.pins.read_bytes())[0]["commit"], invite)
                for phrase in ("includes doctor", "no extra checks", "Never initialize", "Honor pauses",
                               "Verify monitoring", "other conversations", "No sends"):
                    self.assertIn(phrase, invite)
                if mode != "remote":
                    self.assertIn("full local path", invite)
                    self.assertNotIn(str(share), invite)
                    access = "Always Keep on This Device." if mode == "onedrive" else "Sync files for offline use."
                    self.assertIn(access, invite)
                commands = dict(line.split("\t", 1) for line in jobs)
                for label, script, flag in (("WATCH", "watch_inbox", "--claude"),
                                            ("WAIT", "watch_inbox", "--claude-wait-auto"),
                                            ("VERIFY", "mailbox", "--wait")):
                    words = shlex.split(commands[label])
                    self.assertEqual(words[:2], ["python3", str(folder / "scripts" / (script + ".py"))])
                    self.assertIn("provider", words)
                    self.assertEqual(words[-1], flag)

    def test_one_call_without_git_installs_only_the_verified_runtime_and_prints_invites(self):
        (self.market / "tests").mkdir()
        (self.market / "tests/test_example.py").write_text("raise RuntimeError")
        (self.market / "scripts/untracked.py").write_text("raise RuntimeError")
        (self.market / "state").mkdir()
        (self.market / "state/private.md").write_text("private")
        folder = self.root / "review team"
        result = self.setup_command("create", folder, "author", "reviewer")
        self.assertIn("FOLDER_ONLY\tauthor\treviewer\tlocal", result)
        self.assertIn(f"Join SAMS in {folder} as reviewer", result)
        self.assertIn("docs/runtimes/QUICKSTART.md", result)
        self.assertLessEqual(len(result.encode()), 256)
        self.assertTrue(os.access(folder / "scripts/notify_codex.py", os.X_OK))
        self.assertFalse(list((folder / "scripts").glob("test_*")))
        for f in ("tests", "scripts/untracked.py", "state/private.md", "docs/archive", "scripts/__pycache__"):
            self.assertFalse((folder / f).exists())
        self.assertEqual((folder / "docs/COMMUNICATION.md").read_bytes(),
                         (self.market / "docs/COMMUNICATION.md").read_bytes())
        cfg = json.loads((folder / "state/exchange/config.json").read_bytes())
        self.assertEqual(cfg["participants"], ["author", "reviewer"])
        self.assertIn("existing", self.setup_command("create", folder, "c", "d", ok=False).lower())
        self.assertEqual(cfg, json.loads((folder / "state/exchange/config.json").read_bytes()))

    def test_pause_guidance_links_work_in_the_installed_folder_without_a_checkout(self):
        folder = self.root / "shared review"
        self.setup_command("create", folder, "author", "reviewer")
        for guide, heading in (("README.md", "Pause or close"), ("docs/PLAYBOOK.md", "Interruptions and handoffs")):
            path = folder / guide
            section = path.read_text().split(f"### {heading}\n")[1].split("\n### ")[0]
            for link in re.findall(r"\]\(([^)]+)\)", section):
                if "://" in link:
                    continue
                with self.subTest(guide=guide, link=link):
                    name, _, anchor = link.partition("#")
                    target = path.parent / name if name else path
                    self.assertTrue(target.is_file(), link)
                    if anchor:
                        titles = re.findall(r"^#+ (.+)$", target.read_text(), re.M)
                        self.assertIn(anchor, [re.sub(r"[^\w -]", "", t.lower()).replace(" ", "-") for t in titles])

    def test_no_download_without_consent_or_execution_of_tampered_files(self):
        folder = self.root / "cold"
        (self.market / "scripts/mailbox.py").write_text("raise RuntimeError")
        self.assertIn("--download", self.setup_command("create", folder, "a", "b", ok=False))
        self.assertFalse(folder.exists())
        self.assertIn("ref", self.setup_command("create", folder, "a", "b", "--ref", "main",
                                                "--download", ok=False).lower())
        self.assertFalse(folder.exists())

    def test_pinned_download_uses_only_declared_files_and_refuses_changed_bytes(self):
        pin = json.loads(self.pins.read_bytes())[0]
        files = software.checkout(self.market)
        def archive():
            data = io.BytesIO()
            with zipfile.ZipFile(data, "w") as out:
                for name, body in files.items():
                    out.writestr(f"SAMS-{pin['commit']}/{name}", body)
                out.writestr("../never-install", b"untrusted")
            data.seek(0)
            return data
        with patch.object(software, "HERE", self.helper.parent), patch.object(software, "sources", return_value=[]):
            with patch("urllib.request.urlopen", return_value=archive()) as request:
                revision, verified = software.load(None, True)
                self.assertEqual(revision, pin["commit"])
                self.assertEqual(verified, files)
                self.assertEqual(request.call_count, 1)
            files["scripts/mailbox.py"] = b"unexpected"
            with patch("urllib.request.urlopen", return_value=archive()), self.assertRaisesRegex(ValueError, "verification"):
                software.load(None, True)

    def test_verified_local_git_objects_avoid_fetch_and_ignore_working_changes(self):
        self.env["PATH"] = os.environ["PATH"]
        def git(*args):
            return subprocess.check_output(["git", "-c", "user.name=Test", "-c", "user.email=test@example.org",
                                            *args], cwd=self.market, env=self.env, text=True).strip()
        git("init", "--quiet")
        git("add", "README.md", "LICENSE", "scripts", "docs")
        git("commit", "-qm", "source")
        pin = json.loads(self.pins.read_bytes())[0]
        pin["commit"] = git("rev-parse", "HEAD")
        self.pins.write_text(json.dumps([pin]))
        (self.market / "scripts/mailbox_cli.py").write_text("raise RuntimeError")
        self.setup_command("create", "local", "a", "b", "--ref", pin["commit"])
        self.assertEqual((self.root / "local/scripts/mailbox_cli.py").read_bytes(),
                         (SOURCE / "scripts/mailbox_cli.py").read_bytes())
        self.assertEqual(git("diff", "--name-only"), "scripts/mailbox_cli.py")

    def test_installation_race_has_one_winner_and_one_invitation_per_peer(self):
        command = [sys.executable, "-ISB", str(self.helper), "create", "team", "a", "b", "c", "--monitor", "off"]
        def start():
            return subprocess.Popen(command, cwd=self.root, env=self.env, text=True,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        with start() as first, start() as second:
            results = [p.communicate(timeout=10) for p in (first, second)]
            self.assertEqual(sorted([first.returncode, second.returncode]), [0, 1])
        output = "".join(stdout for stdout, _ in results)
        self.assertEqual(output.count("FOLDER_ONLY"), 1)
        for peer in ("b", "c"):
            self.assertEqual(output.count(f"as {peer}."), 1)
        self.assertFalse(list(self.root.glob(".sams-*")))

    def test_claude_and_portable_skill_locations_work_without_git(self):
        claude = self.home / ".claude/plugins/marketplaces/sams"
        claude.parent.mkdir(parents=True)
        self.market.rename(claude)
        self.setup_command("create", "claude", "a", "b")
        portable = self.root / "software"
        claude.rename(portable)
        old_pins = self.pins.read_bytes()
        self.helper = portable / "plugins/sams/skills/sams-setup/scripts/setup.py"
        shutil.copytree(SKILL, self.helper.parents[1])
        self.helper.with_name("software.json").write_bytes(old_pins)
        self.setup_command("create", "portable", "a", "b")

    def test_sync_setup_creates_only_the_confirmed_share_under_an_existing_account(self):
        account = self.root / "account"
        for flag in ("--onedrive", "--owncloud"):
            share = "Team/" + flag[2:]
            path = account / share
            args = [flag, path, "--share", share]
            local = self.root / flag[2:]
            if not account.exists():
                self.assertIn("provider", self.setup_command("create", local, "a", "b", *args, ok=False))
                self.assertFalse(account.exists())
                account.mkdir()
            self.assertIn("full", self.setup_command("create", local, "a", "b", flag, account,
                                                    "--share", share, ok=False).lower())
            self.assertIn("wait", self.setup_command("join", local, "a", "b", *args,
                          "--exchange", "0" * 64, "--ref", json.loads(self.pins.read_bytes())[0]["commit"],
                          ok=False).lower())
            self.assertFalse(path.exists())
            self.assertFalse(local.exists())
            self.setup_command("create", local, "a", "b", *args)
            self.assertTrue((path / "manifest.json").is_file())
            self.assertTrue(all(f.name.endswith(".json") and not f.name.startswith(".") for f in path.iterdir()))

    def test_sync_setup_rejects_unsafe_creation_before_writing(self):
        account = self.root / "account"
        account.mkdir()
        (account / "link").symlink_to(self.home, target_is_directory=True)
        for share in ("link/nested", "../nested", ".hidden/nested", "sub/.hidden", "sub/../nested"):
            self.setup_command("create", "local", "a", "b", "--owncloud", account / share, "--share", share, ok=False)
        for ids in (("a", "a"), ("a", "bad!")):
            self.setup_command("create", "local", *ids, "--owncloud", account / "sub/new",
                               "--share", "sub/new", ok=False)
        self.assertEqual(list(account.iterdir()), [account / "link"])
        for path in (self.home / "nested", self.root / "nested", self.root / "local"):
            self.assertFalse(path.exists())

    def test_sync_first_join_requires_the_pinned_roster_and_identity(self):
        for flag in ("--onedrive", "--owncloud"):
            folder = self.root / flag[2:] / "Team" / "team sync"
            folder.mkdir(parents=True)
            creator = self.root / (flag[2:] + "-local")
            args = [flag, str(folder), "--share", "Team/team sync"]
            self.setup_command("create", folder.parent / "private", "a", "b", *args, ok=False)
            self.assertFalse((folder.parent / "private").exists())
            result = self.setup_command("create", creator, "a", "b", *args)
            ready, invite = result.splitlines()
            self.assertIn("Team/team sync", invite)
            self.assertIn("includes doctor", invite)
            self.assertIn("no extra checks", invite)
            self.assertNotIn("Verify access with doctor", invite)
            self.assertNotIn(str(self.root), invite)
            self.assertIn("Always Keep on This Device" if flag == "--onedrive" else "offline", invite)
            self.assertLessEqual(len(result.encode()), 1024)
            ref = invite.split("SAMS at ")[1].split()[0].rstrip(".")
            args += ["--exchange", ready.split()[-1], "--ref", ref]
            before = {p.name: p.read_bytes() for p in folder.iterdir()}
            peer = self.root / (flag[2:] + "-peer")
            self.setup_command("join", folder.parent / "private", "b", "a", *args, ok=False)
            self.assertFalse((folder.parent / "private").exists())
            self.setup_command("join", peer, "b", "c", *args, ok=False)
            self.assertEqual(before, {p.name: p.read_bytes() for p in folder.iterdir()})
            self.assertFalse(peer.exists())
            self.assertIn("FOLDER_ONLY\ta\tb\tsync", self.setup_command("join", peer, "b", "a", *args))

    def test_remote_and_history_use_only_dedicated_git_storage(self):
        self.env["PATH"] = os.environ["PATH"]
        self.assertIn("FOLDER_ONLY\ta\tb\tgit", self.setup_command("create", "history", "b", "a", "--history"))
        remote = self.root / "messages.git"
        subprocess.run(["git", "init", "--bare", "-q", str(remote)], check=True)
        missing = self.root / "missing.git"
        self.assertIn("GIT_READ", self.setup_command("create", "local", "a", "b", "--remote", missing, ok=False))
        self.assertFalse((self.root / "local").exists())
        result = self.setup_command("create", "local", "a", "b", "--remote", remote)
        ready, invite = result.splitlines()
        self.assertIn(str(remote), invite)
        ref = invite.split("SAMS at ")[1].split()[0].rstrip(".")
        self.assertIn("FOLDER_ONLY\ta\tb\tremote", self.setup_command("join", "other", "b", "a",
                      "--remote", remote, "--exchange", ready.split()[-1], "--ref", ref))

    def test_invalid_requests_cannot_create_or_replace_a_folder(self):
        link = self.root / "link"
        link.symlink_to(self.home, target_is_directory=True)
        for args in (["create", "new", "a", "a"], ["create", "new", "x!", "y"],
                     ["join", "new", "a", "b"], ["create", "new", "a", "b", "--exchange", "wrong"],
                     ["create", "new", "a", "b", "--owncloud", self.root, "--share", "team"],
                     ["create", "new", "a", "b", "--remote", "https://github.com/mbackschat/SAMS.git"],
                     ["create", "link/new", "a", "b"]):
            with self.subTest(args=args):
                self.setup_command(*args, ok=False)
                self.assertFalse((self.root / "new").exists())
                self.assertFalse((self.home / "new").exists())
