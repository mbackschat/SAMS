"""Access checks use the calling process and never deliver anything."""

from contextlib import redirect_stderr, redirect_stdout
import errno
import io
import json
import os
import shlex
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from tests import SCRIPTS
from tests.python_tools import NO_CLIENT, bare_path, install_client
import mailbox_cli
from mailbox_remote import Offline, Transport
from tests.test_mailbox import contents


class AccessTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.fresh_folder("agent folder")

    def cli(self, *args, code=0):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            actual = mailbox_cli.main(["--root", str(self.root), *args])
        self.assertEqual(actual, code, out.getvalue())
        return out.getvalue()

    def test_preflight_does_not_initialize_or_require_git_for_local(self):
        before = contents(self.base)
        with patch.object(Transport, "network", side_effect=AssertionError):
            text = self.cli("doctor", "--self", "alice")
        self.assertIn("OK\tSAMS_FOLDER", text)
        self.assertNotIn("GIT_READ", text)
        self.assertEqual(contents(self.base), before)
        self.assertFalse((self.root / "state").exists())

    def test_startup_checks_local_state_and_receipt_writes_only_on_request(self):
        self.cli("init", "--participants", "alice", "bob")
        before = contents(self.base)
        startup = ("status", "--self", "alice", "--watcher")
        with patch("mailbox_access.write_probe", side_effect=AssertionError):
            self.assertEqual(json.loads(self.cli(*startup)), {"state": "stopped"})
            self.cli("doctor", "--self", "alice", "--audit")
            self.cli("check", "--self", "alice")
        with patch.object(Transport, "network", side_effect=AssertionError):
            self.assertEqual(json.loads(self.cli(*startup, "--check-access")),
                             {"state": "stopped", "stateWrite": "ok"})
        self.assertEqual(contents(self.base), before)
        for parent in (self.root / "state", self.root / "state/alice"):
            def restrict(directory):
                if directory == parent:
                    raise PermissionError(errno.EACCES, "denied")
            with self.subTest(path=parent), patch("mailbox_access.write_probe", side_effect=restrict):
                text = self.cli(*startup, "--check-access", code=1)
                self.assertIn(str(parent), text)
                self.assertIn("FAIL\tSAMS_FOLDER", text)
                restart, = [line.split("\t")[1] for line in text.splitlines() if line.startswith("RESTART")]
                self.assertEqual(shlex.split(restart), ["codex", "--sandbox", "workspace-write",
                                                       "--add-dir", str(self.root)])
                self.assertNotIn('"stateWrite": "ok"', text)
                self.assertEqual(contents(self.base), before)

    def test_startup_never_probes_another_owner_or_an_unbound_id(self):
        self.cli("init", "--participants", "alice", "bob")
        startup = ("status", "--watcher", "--check-access", "--self")
        with patch("mailbox_access.write_probe", side_effect=AssertionError):
            self.cli(*startup, "other", code=1)
            for other in ({"state": "busy"}, {"state": "maintenance", "owner": "match"},
                          {"state": "running", "owner": "unknown"}, {"state": "running", "owner": "different"}):
                with self.subTest(other=other), patch("mailbox_cli.watcher_status", return_value=other):
                    self.assertEqual(json.loads(self.cli(*startup, "alice"))["stateWrite"], "unchecked")

    def test_startup_rejects_receipt_links_without_touching_the_target(self):
        self.cli("init", "--participants", "alice", "bob")
        receipts = self.root / "state/alice/receipts.jsonl"
        receipts.unlink()
        receipts.symlink_to(self.root / "state/bob/receipts.jsonl")
        before = contents(self.root)
        text = self.cli("status", "--self", "alice", "--watcher", "--check-access", code=1)
        self.assertIn("Unexpected link", text)
        self.assertEqual(contents(self.root), before)

    def fresh_folder(self, name):
        self.root = self.base / name
        (self.root / "docs").mkdir(parents=True)
        (self.root / "docs/COMMUNICATION.md").touch()

    def test_sync_preflight_checks_creator_and_joiner_without_claiming_an_id(self):
        folder = self.base / "Team Sync"
        folder.mkdir()
        location = ("--sync-folder", str(folder))
        before = contents(self.base)
        self.assertIn("OK\tSYNC_FOLDER", self.cli("doctor", "--self", "alice", *location))
        self.assertEqual(contents(self.base), before)
        token = self.cli("init", "--self", "alice", "--participants", "alice", "bob", *location).split()[-1]
        self.cli("doctor", "--self", "alice", *location, code=1)
        self.fresh_folder("peer")
        probe = ("doctor", "--self", "bob", *location)
        before = contents(self.base)
        with patch("mailbox_access.write_probe", side_effect=AssertionError):
            self.assertIn("fingerprint", self.cli(*probe, "--exchange", "0" * 64, code=1))
            self.assertIn("empty", self.cli(*probe, code=1))
            self.cli(*probe, "--audit", code=1)
            self.cli("doctor", "--self", "bob", "--exchange", token, code=1)
        invite = (*probe, "--exchange", token)
        with patch("mailbox_sync_members.read_record", side_effect=PermissionError("read denied")):
            self.assertIn("FAIL\tSYNC_FOLDER", self.cli(*invite, code=1))
        self.assertIn("OK\tSYNC_FOLDER\talice bob", self.cli(*invite))
        self.assertEqual(contents(self.base), before)
        self.assertFalse((self.root / "state").exists())
        self.assertIn("READY", self.cli("join", "--self", "bob", *location, "--exchange", token))

    def test_preflight_for_late_participant_needs_the_new_token_and_free_identity(self):
        folder = self.base / "sync"
        folder.mkdir()
        location = ("--sync-folder", str(folder))
        old = self.cli("init", "--self", "alice", "--participants", "alice", "bob", *location).split()[-1]
        token = self.cli("add", "--participants", "casey").split()[-1]
        self.assertTrue(token.startswith(old + "."))
        self.fresh_folder("first")
        probe = ("doctor", "--self", "casey", *location, "--exchange")
        self.assertIn("current invitation", self.cli(*probe, old, code=1))
        self.assertIn("alice bob casey", self.cli(*probe, token))
        self.cli("join", "--self", "casey", *location, "--exchange", token)
        self.fresh_folder("duplicate")
        self.assertIn("already claimed", self.cli(*probe, token, code=1))
        self.assertFalse((self.root / "state").exists())

    def test_sync_preflight_catches_listing_and_write_denials_independently(self):
        folder = self.base / "Sync"
        folder.mkdir()
        probe = ("doctor", "--self", "alice", "--sync-folder", str(folder))
        with patch("mailbox_sync_io.inventory", side_effect=PermissionError("listing denied")):
            self.assertIn("listing denied", self.cli(*probe, code=1))
        with patch("mailbox_access.write_probe", side_effect=[None, PermissionError(errno.EPERM, "denied")]):
            text = self.cli(*probe, code=1)
        self.assertIn("OK\tSAMS_FOLDER", text)
        self.assertIn("FAIL\tSYNC_FOLDER", text)
        self.assertIn(f"write access to the synced folder: {folder}", text)
        self.assertNotIn("test folder", text)
        self.assertIn("docs/PLAYBOOK.md#access", text)
        self.assertFalse((self.root / "state").exists())

    def test_sync_hints_do_not_require_codex_probe_or_a_failure(self):
        folder = self.base / "Team Sync"
        folder.mkdir()
        location = ("--sync-folder", str(folder))
        for fresh in (True, False):
            if not fresh:
                self.cli("init", "--self", "alice", "--participants", "alice", "bob", *location)
            before = contents(self.base)
            with patch("subprocess.run", side_effect=AssertionError):
                text = self.cli("doctor", "--self", "alice", *(location if fresh else ()))
            self.assertEqual(contents(self.base), before)
            for term in ("HINT\tSYNC_FOLDER", "both folders", "Always Keep on This Device",
                         "ownCloud", "offline", "/permissions", "--sandbox workspace-write",
                         "--add-dir", "Approve for me"):
                self.assertIn(term, text)
            self.assertNotIn("FAIL", text)
            self.assertNotIn("CODEX_ENV", text)
            self.assertNotIn("RESTART", text)
        self.assertNotIn("HINT", self.cli("doctor", "--self", "alice", "--audit"))

    def test_folder_denial_suggests_only_failed_folders_with_safe_shell_quoting(self):
        folder = self.base / "Team's $(exit 11) & sync"
        folder.mkdir()
        args = ("doctor", "--self", "alice", "--sync-folder", str(folder))
        for method, effect, expected in (
                ("mailbox_sync_io.inventory", PermissionError(), [folder]),
                ("mailbox_access.write_probe", [None, PermissionError()], [folder]),
                ("mailbox_access.write_probe", PermissionError(), [self.root, folder])):
            with self.subTest(method=method, expected=expected), patch(method, side_effect=effect):
                text = self.cli(*args, code=1)
                command, = [line.split("\t", 1)[1] for line in text.splitlines() if line.startswith("RESTART\t")]
                self.assertEqual(shlex.split(command), ["codex", "--sandbox", "workspace-write",
                                                        *[v for f in expected for v in ("--add-dir", str(f))]])
                self.assertEqual(text.count("/permissions"), 1)
                self.assertIn("fresh", text.lower())
                self.assertNotIn("codex resume", text)

    def test_restart_never_recommends_a_broad_grant_or_injects_an_extra_line(self):
        home = self.base / "account/home"
        for folder in (self.base / "line\nRESTART\tbad", home, home.parent):
            with self.subTest(folder=folder), patch.dict(os.environ, HOME=str(home)), \
                    patch("mailbox_access.write_probe", side_effect=[None, PermissionError()]):
                text = self.cli("doctor", "--self", "alice", "--test-dir", str(folder), code=1)
                self.assertNotIn("\nRESTART\t", text)

    def test_existing_sync_denial_and_wrong_manifest_get_different_remedies(self):
        folder = self.base / "Team Sync"
        folder.mkdir()
        self.cli("init", "--self", "alice", "--participants", "alice", "bob", "--sync-folder", str(folder))
        with patch("mailbox_access.os.access", return_value=False):
            text = self.cli("doctor", "--self", "alice", code=1)
            self.assertIn("RESTART\t", text)
            self.assertIn(str(folder), text)
        (folder / "manifest.json").write_bytes(b"{}")
        mismatch = self.cli("doctor", "--self", "alice", code=1)
        self.assertIn("fingerprint", mismatch)
        self.assertNotIn("--add-dir", mismatch)

    def test_network_remote_hint_distinguishes_approvals_from_folder_grants(self):
        with patch.object(Transport, "network", return_value=b""):
            text = self.cli("doctor", "--self", "alice", "--remote", "https://example.org/private")
        self.assertIn("HINT\tGIT_READ", text)
        self.assertIn("network", text)
        self.assertIn("credentials", text)
        self.assertIn("/permissions", text)
        self.assertNotIn("--add-dir", text)
        self.assertNotIn("private", text)
        self.assertNotIn("HINT", self.cli("doctor", "--self", "alice"))

    def test_slow_provider_write_probe_times_out_with_a_useful_reason(self):
        folder = self.base / "slow"
        folder.mkdir()
        for flag in ("--sync-folder", "--test-dir"):
            release = threading.Event()
            done = threading.Event()

            def stall(path):
                if path == folder:
                    release.wait(1)
                    done.set()

            with self.subTest(flag=flag), patch("mailbox_access.write_probe", stall), \
                    patch("mailbox_sync_io.TIMEOUT", 0.1):
                try:
                    output = self.cli("doctor", "--self", "alice", flag, str(folder), code=1)
                    self.assertIn("provider timed out", output)
                    self.assertFalse(done.is_set())
                finally:
                    release.set()
                    done.wait(1)

    def test_invitation_roster_is_checked_before_claiming_either_transport(self):
        for mode in ("--remote", "--sync-folder"):
            with self.subTest(mode=mode):
                target = self.base / mode[2:]
                if mode == "--remote":
                    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(target)], check=True)
                else:
                    target.mkdir()
                self.fresh_folder("creator-" + mode[2:])
                token = self.cli("init", "--self", "alice", "--participants", "alice", "bob",
                                 mode, str(target)).split()[-1]
                self.fresh_folder("peer-" + mode[2:])
                join = ("join", "--self", "bob", mode, str(target), "--exchange", token, "--participants")
                before = contents(target)
                failure = self.cli(*join, "bob", "alice", "casey", code=1)
                self.assertIn("invitation roster", failure)
                self.assertFalse((self.root / "state").exists())
                self.assertEqual(contents(target), before)
                self.assertIn("READY", self.cli(*join, "bob", "alice"))

    def test_git_roster_change_before_claim_requires_updated_invitation(self):
        target = self.base / "exchange.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(target)], check=True)
        creator = self.root
        token = self.cli("init", "--self", "alice", "--participants", "alice", "bob",
                         "--remote", str(target)).split()[-1]
        self.fresh_folder("peer")
        join = ("join", "--remote", str(target), "--self", "bob", "--exchange", token,
                "--participants", "alice", "bob")
        original = Transport.fetch

        def fetch(repo):
            if repo.root == self.root and repo.repo.name == "transport.git":
                subprocess.run([sys.executable, "-B", str(SCRIPTS / "mailbox.py"),
                                "--root", str(creator), "add", "--participants", "casey"],
                               check=True, capture_output=True, timeout=10)
            return original(repo)

        with patch.object(Transport, "fetch", fetch), patch.object(Transport, "push", side_effect=AssertionError):
            self.assertIn("invitation roster", self.cli(*join, code=1))
        self.assertIn("READY", self.cli(*join, "casey"))

    def test_codex_probe_is_explicit_and_never_installs_or_contacts_a_daemon(self):
        before = contents(self.base)
        with patch.dict(os.environ, HOME=str(self.base)), patch("subprocess.run") as run:
            self.assertNotIn("CODEX", self.cli("doctor", "--self", "alice"))
            run.assert_not_called()
            run.side_effect = FileNotFoundError("sensitive path")
            failure = self.cli("doctor", "--self", "alice", "--codex", code=1)
            self.assertIn("OK\tSAMS_FOLDER", failure)
            self.assertIn("FAIL\tCODEX_ENV\tmissing-python", failure)
            self.assertIn("docs/runtimes/CODEX.md#active-turns", failure)
            self.assertNotIn("sensitive path", failure)
            run.assert_called_once()
            self.assertEqual(run.call_args.args[0], ["python3", "-ISB", str(SCRIPTS / "notify_codex.py"), "--probe"])
            run.side_effect = None
            run.return_value.returncode = 0
            run.return_value.stdout = b""
            self.assertIn("python-failed", self.cli("doctor", "--self", "alice", "--codex", code=1))
            run.return_value.stdout = b"CODEX_CLIENT_OK\n"
            self.assertIn("OK\tCODEX_ENV", self.cli("doctor", "--self", "alice", "--codex"))
        self.assertEqual(before, contents(self.base))

    def test_codex_probe_distinguishes_timeout_denial_and_broken_interpreter(self):
        for error, reason in [(subprocess.TimeoutExpired("probe", 5), "timeout"),
                              (PermissionError("blocked"), "permission-denied"),
                              (OSError("bad interpreter"), "python-failed")]:
            with self.subTest(reason=reason), patch("subprocess.run", side_effect=error):
                result = self.cli("doctor", "--self", "alice", "--codex", code=1)
                self.assertIn("FAIL\tCODEX_ENV\t" + reason, result)

    def test_codex_probe_ignores_project_and_legacy_packages_and_checks_the_profile(self):
        old = self.base / ".local/share/sams/codex"
        (old / "bin").mkdir(parents=True)
        (old / "bin/python").symlink_to(self.base / "removed")
        for parent in (self.base / "project", old / "lib/python3.12/site-packages"):
            (parent / "websockets").mkdir(parents=True)
            (parent / "websockets/__init__.py").write_text("raise SystemExit(99)\n")
            (parent / "fractions.py").write_text("raise SystemExit(99)\n")
            (parent / "unrelated.pth").write_text("import sys; sys.exit(99)\n")
        env = dict(HOME=str(self.base), PATH=bare_path(self.base), PYTHONPATH=str(self.base / "project"))
        probe = ("doctor", "--self", "alice", "--codex")
        with patch.dict(os.environ, env, clear=True):
            text = self.cli(*probe, code=1)
            self.assertIn("FAIL\tCODEX_ENV\t" + NO_CLIENT, text)
            self.assertIn("idle-only", text)
            wheel = install_client(self.base / ".codex")
            if sys.version_info >= (3, 11):
                self.assertIn("OK\tCODEX_ENV", self.cli(*probe))
            else:
                self.assertIn("websockets-python", self.cli(*probe, code=1))
            wheel.write_bytes(b"corrupt")
            self.assertIn("websockets-integrity" if sys.version_info >= (3, 11) else "websockets-python",
                          self.cli(*probe, code=1))

    def test_remote_probe_contacts_only_the_configured_remote_and_never_takes_or_pushes(self):
        url = str(self.base / "private.git")
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", url], check=True)
        before = contents(self.base)
        pre = self.cli("doctor", "--self", "alice", "--remote", url)
        self.assertIn("OK\tGIT_READ", pre)
        self.assertEqual(before, contents(self.base))
        self.cli("init", "--self", "alice", "--participants", "alice", "bob", "--remote", url)
        before = contents(self.base)
        with patch.object(Transport, "push", side_effect=AssertionError), patch.object(
                Transport, "fetch", side_effect=AssertionError):
            result = self.cli("doctor", "--self", "alice")
        self.assertIn("OK\tGIT_READ", result)
        self.assertIn("push untested", result)
        with patch.object(Transport, "network", side_effect=AssertionError):
            self.cli("doctor", "--self", "bob", code=1)
            self.cli("doctor", "--self", "alice", "--remote", "https://example.org/other", code=1)
        with patch.object(Transport, "network", return_value=b""):
            self.assertIn("fingerprint", self.cli("doctor", "--self", "alice", code=1))
        self.assertEqual(contents(self.base), before)
        (self.root / "state/exchange/transport.git/sams-exchange").write_bytes(b"wrong")
        with patch.object(Transport, "network", side_effect=AssertionError):
            self.assertIn("unrelated", self.cli("doctor", "--self", "alice", code=1))

    def test_multiple_failures_are_distinguished_in_one_pass(self):
        trial = self.base / "sync folder"
        trial.mkdir()
        with patch("tempfile.TemporaryFile", side_effect=PermissionError(errno.EACCES, "denied")), \
                patch.object(Transport, "git", side_effect=ValueError("Could not resolve host: private.example")):
            text = self.cli("doctor", "--self", "alice", "--remote", "https://example.org/trial",
                            "--test-dir", str(trial), code=1)
        for label in ("SAMS_FOLDER", "TEST_DIR", "GIT_READ"):
            self.assertIn("FAIL\t" + label, text)
        self.assertIn("network", text)
        self.assertIn("docs/PLAYBOOK.md#access", text)
        self.assertNotIn("private.example", text)

    def test_invalid_fingerprint_cannot_disable_identity_check(self):
        self.cli("init", "--participants", "alice", "bob")
        path = self.root / "state/exchange/config.json"
        cfg = json.loads(path.read_bytes())
        cfg.update(storage="remote", self="alice", ready=True, anchor=None, remote="https://example.org/trial")
        path.write_text(json.dumps(cfg))
        with patch.object(Transport, "network", side_effect=AssertionError):
            self.assertIn("fingerprint", self.cli("doctor", "--self", "alice", code=1))

    def test_denied_writes_name_the_required_root_and_keep_the_failed_path(self):
        self.cli("init", "--participants", "alice", "bob")
        trial = self.base / "sync folder"
        trial.mkdir()
        with patch("tempfile.TemporaryFile", side_effect=PermissionError(errno.EPERM, "denied")):
            text = self.cli("doctor", "--self", "alice", "--test-dir", str(trial), code=1)
        self.assertIn(f"FAIL\tSAMS_FOLDER\t{self.root / 'state'} (denied).", text)
        self.assertIn(f"write access to the SAMS folder: {self.root}\n", text)
        self.assertIn(f"write access to the test folder: {trial}\n", text)
        self.assertIn("/permissions", text)
        self.assertIn("codex --sandbox workspace-write --add-dir", text)
        self.assertNotIn("--add-dir " + str(self.root / "state"), text)

    def test_probe_rejects_misplaced_test_directory_and_wrong_identity(self):
        self.cli("init", "--participants", "alice", "bob")
        before = contents(self.root)
        self.cli("doctor", "--self", "alice", "--test-dir", str(self.root / "state"), code=1)
        self.cli("doctor", "--self", "other", code=1)
        self.cli("doctor", "--self", "alice", "--test-dir", str(self.base / "absent"), code=1)
        self.assertFalse((self.base / "absent").exists())
        self.assertEqual(contents(self.root), before)

    def test_real_command_explains_denied_write_without_claiming_sandbox_cause(self):
        with patch("mailbox_cli.initialize", side_effect=OSError(errno.EROFS, "read-only")):
            text = self.cli("init", "--participants", "alice", "bob", code=1)
        self.assertIn("doctor", text)
        self.assertIn("docs/PLAYBOOK.md#access", text)

    def test_transport_redacts_diagnostics_and_offers_relevant_action(self):
        repo = Transport(self.root, "https://example.org/trial")
        for reason, suggestion in [("Authentication failed", "credentials"),
                                   ("Permission denied (publickey)", "credentials"),
                                   ("Could not resolve host", "network"),
                                   ("Could not read from remote repository", "access"),
                                   ("cannot open FETCH_HEAD: Operation not permitted", "local"),
                                   ("unable to create refs/heads/a.lock: Permission denied", "local"),
                                   ("connect to port 22: Operation not permitted", "network"),
                                   ("remote rejected", "branch"),
                                   ("Failed to connect", "network")]:
            with self.subTest(reason=reason), patch.object(repo, "git", side_effect=ValueError(reason + " SECRET")):
                with self.assertRaises(Offline) as failure:
                    repo.network("push", "hidden")
                detail = str(failure.exception)
                self.assertIn(suggestion, detail)
                self.assertIn("docs/PLAYBOOK.md#access", detail)
                self.assertNotIn("SECRET", detail)
