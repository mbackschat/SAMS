"""A cross-machine reference must not look like a transferred attachment."""

from contextlib import redirect_stderr, redirect_stdout
from io import BytesIO, StringIO
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

import mailbox_cli
from mailbox_send import prepare


class MaterialReferences(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.path = self.root / "material/writer/.gitignore"
        self.path.parent.mkdir(parents=True)
        self.path.write_bytes(b"dist/\n")

    def draft(self, mode, body, *attachments):
        store = SimpleNamespace(who="writer", cfg={"storage": mode}, root=self.root)
        args = SimpleNamespace(subject="Report", to="peer", attach=attachments, reply_to=None)
        return prepare(store, args, BytesIO(body), "writer-1", "2000-01-01T00:00:00Z", None)[1]

    def test_replica_rejects_unattached_material_and_same_basename_elsewhere(self):
        other = self.root / ".gitignore"
        other.write_bytes(b"private")
        for mode in ("sync", "remote"):
            for ref in (b"material/writer/.gitignore", b"[data](../../material/writer/.gitignore)",
                        b"Check './material/writer/.gitignore'.", bytes(self.path)):
                for files in ((), (other,)):
                    with self.subTest(mode=mode, ref=ref, files=files), self.assertRaisesRegex(ValueError, "--attach"):
                        self.draft(mode, ref, *files)
                self.assertEqual(self.draft(mode, ref, self.path)["writer-1-.gitignore"], b"dist/\n")

    def test_shared_local_reference_or_public_url_or_unrelated_directory_is_unchanged(self):
        for mode in ("local", "git"):
            self.assertEqual(len(self.draft(mode, b"See material/writer/report.zip")), 1)
        for body in (b"https://example.com/material/writer/file", b"materials/writer/other",
                     b"The material/ directory", b"project/material/writer/file"):
            self.assertEqual(len(self.draft("sync", body)), 1)

    def test_cli_stops_before_intention_or_publication(self):
        root = self.root / "folder"
        (root / "docs").mkdir(parents=True)
        (root / "docs/COMMUNICATION.md").touch()
        folder = self.root / "cloud"
        folder.mkdir()
        args = ["--root", str(root)]
        with redirect_stdout(StringIO()):
            self.assertEqual(mailbox_cli.main([*args, "init", "--participants", "writer", "peer", "--self",
                                               "writer", "--sync-folder", str(folder)]), 0)
        def snapshot():
            return {p: p.read_bytes() for base in (root, folder) for p in base.rglob("*") if p.is_file()}
        before = snapshot()
        err = StringIO()
        with redirect_stdout(StringIO()), redirect_stderr(err):
            code = mailbox_cli.main([*args, "send", "--self", "writer", "--to", "peer", "--subject", "draft"],
                                    BytesIO(b"See material/writer/secret.zip"))
        self.assertEqual(code, 1)
        self.assertIn("--attach", err.getvalue())
        self.assertNotIn("secret", err.getvalue())
        self.assertEqual(before, snapshot())
