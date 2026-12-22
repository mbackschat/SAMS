"""Read-only, role-scoped diagnostics in disposable folders."""

from contextlib import redirect_stderr, redirect_stdout
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tests.test_mailbox import contents
import mailbox_cli


class AuditTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name).resolve()
        self.root, self.folder = base / "folder", base / "sync"
        self.folder.mkdir()
        (self.root / "docs").mkdir(parents=True)
        (self.root / "docs/COMMUNICATION.md").touch()

    def cli(self, *args, code=0):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            actual = mailbox_cli.main(["--root", str(self.root), *map(str, args)], io.BytesIO(b"sensitive"))
        self.assertEqual(actual, code, out.getvalue())
        return out.getvalue()

    def setup(self, *options):
        self.cli("init", "--participants", "author", "reader", *options)

    def audit(self, who="author", code=0):
        before = contents(self.root.parent)
        with patch("mailbox_access.write_probe", side_effect=AssertionError), \
                patch("mailbox_remote.Transport.network", side_effect=AssertionError), \
                patch("mailbox_sync.synchronize", side_effect=AssertionError):
            text = self.cli("doctor", "--self", who, "--audit", code=code)
        self.assertEqual(before, contents(self.root.parent))
        self.assertNotIn("sensitive", text)
        return text

    def test_scoped_intake_and_published_files(self):
        self.setup()
        self.cli("send", "--self", "author", "--to", "reader", "--subject", "draft")
        self.assertIn("OK\tRECORDS", self.audit())
        self.assertIn("UNREAD\t1", self.audit("reader"))
        self.cli("take", "--self", "reader")
        self.assertIn("PENDING\t1", self.audit("reader"))
        self.assertIn("WATCHER\tstopped", self.audit())
        message, = (self.root / "inboxes/reader").glob("author-*.md")
        message.write_bytes(b"changed")
        for who in ("reader", "author"):
            self.assertIn("FAIL\tPAYLOAD", self.audit(who, code=1))

    def test_wrong_role_unshared_material_and_missing_manifest(self):
        self.setup("--sync-folder", self.folder, "--self", "author")
        self.assertIn("FAIL\tIDENTITY", self.audit("reader", code=1))
        private = self.root / "material/author"
        private.mkdir(parents=True)
        (private / "sensitive").write_text("private")
        report = self.audit()
        self.assertIn("WARN\tLOCAL_MATERIAL", report)
        self.assertIn("--attach", report)
        (self.folder / "manifest.json").unlink()
        self.assertIn("FAIL\tSYNC_FOLDER", self.audit(code=1))

    def test_detects_misplaced_files_and_interrupted_state_without_recovery(self):
        self.setup("--sync-folder", self.folder, "--self", "author")
        (self.folder / ".gitignore").touch()
        self.assertIn("WARN\tUNEXPECTED_FILE", self.audit())
        (self.root / "state/reader.json").write_bytes(b"unrelated")
        (self.root / "state/author/transaction.json").write_bytes(b"{}")
        self.assertIn("FAIL\tRECOVERY", self.audit(code=1))

    def test_audit_checks_ledger_and_unconfirmed_queue_without_publishing(self):
        self.setup("--sync-folder", self.folder, "--self", "author")
        self.cli("send", "--self", "author", "--to", "reader", "--subject", "draft")
        msg, = self.folder.glob("msg-*")
        msg.unlink()
        self.assertIn("QUEUED\t1", self.audit())
        (self.root / "state/author/sync.json").write_bytes(b"{}")
        self.assertIn("FAIL\tLEDGER", self.audit(code=1))

    def test_never_reads_another_participants_processing_record(self):
        self.setup()
        (self.root / "state/reader.json").write_bytes(b"bad")
        self.assertIn("OK\tRECORDS", self.audit())
        self.assertIn("FAIL\tRECORDS", self.audit("reader", code=1))

    def test_audit_detects_changed_log_and_unfinished_intention(self):
        self.setup()
        with patch("mailbox_send.append", side_effect=InterruptedError):
            self.cli("send", "--self", "author", "--to", "reader", "--subject", "draft", code=1)
        self.assertIn("WARN\tOUTGOING", self.audit())
        (self.root / "inboxes/author/MESSAGE_LOG.md").write_bytes(b"- partial")
        self.assertIn("FAIL\tINDEX", self.audit(code=1))

    def test_git_replica_checks_unread_against_local_commit_offline(self):
        import subprocess
        repo = self.root.parent / "trial.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", repo], check=True)
        other = self.root.parent / "other"
        (other / "docs").mkdir(parents=True)
        (other / "docs/COMMUNICATION.md").touch()
        ready = self.cli("init", "--self", "author", "--participants", "author", "reader", "--remote", repo)
        author, self.root = self.root, other
        self.cli("join", "--self", "reader", "--remote", repo, "--exchange", ready.split()[-1])
        self.cli("send", "--self", "reader", "--to", "author", "--subject", "draft")
        self.root = author
        self.cli("status", "--self", "author")
        repo.rename(self.root.parent / "offline.git")
        self.assertIn("UNREAD\t1", self.audit())
        message, = (author / "inboxes/author").glob("reader-*.md")
        message.write_bytes(b"changed")
        self.assertIn("FAIL\tPAYLOAD", self.audit(code=1))

    def test_damaged_outgoing_tail_cannot_pass_audit(self):
        self.setup()
        self.cli("send", "--self", "author", "--to", "reader", "--subject", "draft")
        with (self.root / "inboxes/reader/MESSAGE_LOG.md").open("ab") as log:
            log.write(b"- partial")
        self.assertIn("FAIL\tINDEX", self.audit(code=1))

    def test_skill_and_guides_distinguish_audit_from_access(self):
        source = Path(__file__).resolve().parents[1]
        for path in ["README.md", "docs/PLAYBOOK.md", "docs/SYNC.md", "plugins/sams/skills/sams-setup/SKILL.md"]:
            self.assertIn("--audit", (source / path).read_text())
