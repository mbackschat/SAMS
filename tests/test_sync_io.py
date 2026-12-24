"""Verify publication and bounded reads using disposable local provider directories."""

from concurrent.futures import ThreadPoolExecutor
import errno
import hashlib
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import mailbox_sync_io as sync


class FolderIO(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        self.root, self.cloud = base / "folder", base / "shared folder"
        self.root.mkdir()
        self.cloud.mkdir()
        self.target = self.cloud / "message-01_a.json"

    def publish(self, data=b"record"):
        sync.publish(self.root, self.cloud, self.target.name, data)

    @unittest.skipIf(os.geteuid() == 0, "root can read the restricted parent")
    def test_scoped_folder_access_does_not_require_reading_its_parent(self):
        parent = self.cloud.parent
        parent.chmod(0o100)
        try:
            with self.assertRaises(PermissionError):
                os.listdir(parent)
            if hasattr(os, "O_SEARCH"):
                self.addCleanup(setattr, os, "O_SEARCH", os.O_SEARCH)
                del os.O_SEARCH
            sync.check_folder(self.root, self.cloud)
            self.publish()
            self.assertEqual(sync.read_record(self.cloud, self.target.name, 6), b"record")
            self.cloud.chmod(0o100)
            with self.assertRaises(PermissionError):
                sync.inventory(self.cloud)
        finally:
            parent.chmod(0o700)
            self.cloud.chmod(0o700)

    def test_require_existing_separate_physical_directories(self):
        sync.check_folder(self.root, self.cloud)
        link = self.root.parent / "link"
        link.symlink_to(self.cloud)
        inner = self.cloud / "child"
        inner.mkdir()
        for root, folder in [(self.cloud, self.cloud), (inner, self.cloud), (self.cloud, inner),
                             (self.root, link), (self.root, link / "child"), (self.root, Path("relative"))]:
            with self.subTest(folder=folder), self.assertRaises(ValueError):
                sync.check_folder(root, folder)
        inner.rmdir()
        self.cloud.rmdir()
        with self.assertRaises(FileNotFoundError):
            self.publish()
        self.assertFalse(self.cloud.exists())

    def test_share_creation_stays_under_the_open_parent_during_redirection(self):
        elsewhere = self.cloud.parent / "other"
        elsewhere.mkdir()
        moved = self.cloud.parent / "original"
        original = os.mkdir

        def redirect(name, mode, *, dir_fd):
            if name == "team":
                self.cloud.rename(moved)
                self.cloud.symlink_to(elsewhere)
            return original(name, mode, dir_fd=dir_fd)

        with patch.object(sync.os, "mkdir", redirect):
            sync.prepare_share(self.cloud / "team/review", self.cloud)
        self.assertEqual(list(elsewhere.iterdir()), [])
        self.assertTrue((moved / "team/review").is_dir())
        with self.assertRaises(ValueError):
            sync.check_folder(self.root, self.cloud / "team/review")

    def test_permission_denial_does_not_create_the_share(self):
        with patch.object(sync.os, "mkdir", side_effect=PermissionError), self.assertRaises(PermissionError):
            sync.prepare_share(self.cloud / "team/review", self.cloud)
        self.assertEqual(list(self.cloud.iterdir()), [])

    def test_exclusive_move_of_finished_private_file_and_retry(self):
        original = sync._move

        def verify(*args):
            self.assertEqual(list(self.cloud.iterdir()), [])
            staged, = self.root.iterdir()
            self.assertEqual(staged.read_bytes(), b"record")
            return original(*args)

        with patch.object(sync, "_move", verify):
            self.publish()
        self.assertEqual(list(self.root.iterdir()), [])
        before = sync.inventory(self.cloud)
        self.publish()
        with self.assertRaises(ValueError):
            self.publish(b"wrong")
        self.assertEqual(before, sync.inventory(self.cloud))
        self.assertEqual(sync.read_record(self.cloud, self.target.name, 6), b"record")
        with self.assertRaises(ValueError):
            sync.read_record(self.cloud, self.target.name, 5)

    def test_no_copy_fallback_or_visible_partial_record(self):
        for operation, code in [(patch.object(sync, "_move"), errno.EXDEV),
                                (patch.object(sync.os, "fsync"), errno.ENOSPC)]:
            with operation as mock:
                mock.side_effect = OSError(code, os.strerror(code))
                with self.assertRaises(OSError):
                    self.publish()
            self.assertEqual(list(self.cloud.iterdir()), [])
            self.assertEqual(list(self.root.iterdir()), [])

    def test_reject_ambiguous_names_links_and_special_files(self):
        for name in ("../escape.json", ".private.json", "bad.json.ownCloud", "a..json", "A.json",
                     "con.json", "a" * 196 + ".json", "test (conflict).json", "a\x00.json"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                sync.publish(self.root, self.cloud, name, b"record")
            with self.subTest(name=name), self.assertRaises(ValueError):
                sync.read_record(self.cloud, name, 32)
        private = self.root / "private"
        private.write_bytes(b"record")
        for create in (lambda: self.target.symlink_to(private), lambda: os.link(private, self.target),
                       lambda: os.mkfifo(self.target)):
            create()
            with self.assertRaises(ValueError):
                sync.read_record(self.cloud, self.target.name, 32)
            with self.assertRaises(ValueError):
                self.publish()
            self.target.unlink()

    def test_inventory_lists_placeholders_without_opening_them(self):
        names = ["bad (conflict).json", "pending.json.ownCloud", self.target.name]
        for name in [*names, ".DS_Store"]:
            (self.cloud / name).touch()
        with patch.object(sync, "_read", side_effect=AssertionError):
            before = sync.inventory(self.cloud)
        self.assertEqual(set(before), set(names))
        self.target.write_bytes(b"new")
        self.assertNotEqual(before, sync.inventory(self.cloud))

    def test_idle_scan_observes_insertions_without_opening_files_or_listing_parents(self):
        os.utime(self.cloud, (1, 1))
        with patch.object(sync.os, "listdir", side_effect=AssertionError):
            before = sync.folder_signature(self.cloud)
            self.publish()
            after = sync.folder_signature(self.cloud)
            self.assertNotEqual(before, after)
            self.assertEqual(after, sync.folder_signature(self.cloud))

    def test_virtual_record_does_not_look_absent_to_a_repair(self):
        stub = self.target.with_suffix(".json.ownCloud")
        stub.touch()
        with self.assertRaisesRegex(OSError, "placeholder"):
            self.publish()
        self.assertEqual(list(self.cloud.iterdir()), [stub])

    def test_denied_metadata_preserves_names_and_other_signatures(self):
        self.publish()
        (self.cloud / "denied.json").touch()
        original = sync.os.stat

        def guarded(name, **kwargs):
            if name == "denied.json":
                raise PermissionError
            return original(name, **kwargs)

        with patch.object(sync.os, "stat", guarded):
            observed = sync.inventory(self.cloud)
        self.assertEqual(observed["denied.json"], ())
        self.assertTrue(observed[self.target.name])

    def test_stalled_metadata_still_allows_fresh_discovery_and_other_routes(self):
        self.publish()
        (self.cloud / "slow.json").touch()
        resume = threading.Event()
        original = sync.os.stat

        def stall(name, **kwargs):
            if name == "slow.json":
                resume.wait(5)
            return original(name, **kwargs)

        with patch.object(sync.os, "stat", stall), patch.object(sync, "TIMEOUT", .1):
            try:
                self.assertIn(self.target.name, sync.inventory(self.cloud))
                (self.cloud / "new.json").touch()
                self.assertIn("new.json", sync.inventory(self.cloud))
                self.assertEqual(sync.read_record(self.cloud, self.target.name, 32), b"record")
            finally:
                resume.set()

    def test_replacement_during_read_is_pending_even_for_identical_length(self):
        self.publish()
        original = sync.os.fdopen

        def replace(*args):
            handle = original(*args)
            self.target.unlink()
            self.target.write_bytes(b"second")
            return handle

        with patch.object(sync.os, "fdopen", replace), self.assertRaises(OSError):
            sync.read_record(self.cloud, self.target.name, 32)
        self.assertEqual(sync.read_record(self.cloud, self.target.name, 32), b"second")

    def test_redirecting_parent_cannot_escape_during_publication(self):
        elsewhere = self.root.parent / "elsewhere"
        elsewhere.mkdir()
        moved = self.root.parent / "original"
        original = sync._move

        def redirect(*args):
            self.cloud.rename(moved)
            self.cloud.symlink_to(elsewhere)
            original(*args)

        with patch.object(sync, "_move", redirect):
            self.publish()
        self.assertFalse(self.target.exists())
        self.assertEqual((moved / self.target.name).read_bytes(), b"record")

    def test_replaced_directory_must_match_anchor_on_the_publication_descriptor(self):
        manifest = self.cloud / "manifest.json"
        manifest.write_bytes(b"approved")
        anchor = hashlib.sha256(manifest.read_bytes()).hexdigest()
        original = self.cloud.rename(self.root.parent / "original")
        self.cloud.mkdir()
        manifest.write_bytes(b"other conversation")
        with self.assertRaisesRegex(ValueError, "manifest"):
            sync.publish(self.root, self.cloud, self.target.name, b"private", anchor)
        self.assertEqual(list(self.cloud.iterdir()), [manifest])
        self.assertEqual(list(self.root.iterdir()), [])
        sync.publish(self.root, original, self.target.name, b"private", anchor)
        self.assertEqual((original / self.target.name).read_bytes(), b"private")

    def test_stalled_path_does_not_consume_another_worker_on_retry(self):
        started = threading.Event()
        resume = threading.Event()
        original = sync._read
        self.publish()

        def blocked(fd, name, limit):
            if name == "slow.json":
                started.set()
                resume.wait(5)
            return original(fd, name, limit)

        with patch.object(sync, "_read", side_effect=blocked) as read, patch.object(sync, "TIMEOUT", .1):
            try:
                for _ in range(2):
                    with self.assertRaises(TimeoutError):
                        sync.read_record(self.cloud, "slow.json", 32)
                self.assertTrue(started.is_set())
                self.assertEqual(read.call_count, 1)
                self.assertEqual(sync.read_record(self.cloud, self.target.name, 32), b"record")
            finally:
                resume.set()

    def test_concurrent_local_writers_cannot_clobber_a_record(self):
        barrier = threading.Barrier(2, timeout=5)
        original = sync._move

        def race(*args):
            barrier.wait()
            return original(*args)

        def write(data):
            try:
                self.publish(data)
                return data
            except ValueError:
                return None

        with patch.object(sync, "_move", race), ThreadPoolExecutor(2) as workers:
            winners = list(workers.map(write, (b"left", b"right")))
        self.assertCountEqual(winners, [None, self.target.read_bytes()])
        self.assertEqual(list(self.root.iterdir()), [])
