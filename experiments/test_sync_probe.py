"""Simulate two asynchronous replicas without cloud credentials or live data."""

from contextlib import redirect_stderr, redirect_stdout
from concurrent.futures import ThreadPoolExecutor
import errno
import io
import json
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import MagicMock, Mock, patch

import sync_probe as probe


class ProbeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.a = Path(tmp.name).resolve() / "first host"
        self.b = self.a.with_name("second host")
        self.a.mkdir()
        self.b.mkdir()

    def test_round_trip_between_separate_replicas(self):
        def launch(action, parent, *args):
            process = subprocess.Popen([sys.executable, "-B", probe.__file__, action, str(parent), *args],
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            self.addCleanup(process.communicate, timeout=15)
            return process

        first = launch("start", self.a, "--timeout", "8")
        token = first.stdout.readline().strip().split()[-1]
        left, right = (root / ("sams-probe-" + token) for root in (self.a, self.b))
        second = launch("join", self.b, token, "--timeout", "8")
        right.mkdir()
        for name, src, dest in [("hello", left, right), ("ready", right, left),
                                ("sample", left, right), ("reply", right, left)]:
            writer = first if src == left else second
            self.assertEqual(writer.stdout.readline().strip(), "WROTE " + name)
            data = (src / (name + ".json")).read_bytes()
            self.assertGreaterEqual(time.time() - (src / (name + ".json")).stat().st_mtime, 2)
            self.assertEqual(json.loads(data)["trial"], token)
            self.assertNotIn(str(src).encode(), data)
            (dest / (name + ".json")).write_bytes(data)
        for process, result in [(first, "PASS"), (second, "REPLIED")]:
            out, err = process.communicate(timeout=10)
            self.assertEqual((process.returncode, err), (0, ""))
            self.assertIn(result, out)

    def test_move_is_exclusive_and_never_falls_back_to_copy(self):
        source = self.a / "hello.json"
        dest = self.b / source.name
        source.write_bytes(b"synthetic")
        dest.write_bytes(b"existing")
        with self.assertRaises(FileExistsError):
            probe.move_exclusive(source, dest)
        self.assertEqual(dest.read_bytes(), b"existing")
        dest.unlink()
        with patch.object(probe, "move_exclusive", side_effect=OSError(errno.EXDEV, "cross-device")):
            with self.assertRaises(OSError):
                probe.publish(self.b, "hello", self.a)
        self.assertFalse(dest.exists())
        self.assertEqual(source.read_bytes(), b"synthetic")
        probe.move_exclusive(source, dest)
        self.assertFalse(source.exists())
        self.assertEqual(dest.read_bytes(), b"synthetic")

    def test_concurrent_publications_leave_one_complete_winner_and_one_recoverable_source(self):
        sources = [self.a / name for name in ("left", "right")]
        target = self.b / "message.json"
        start = threading.Barrier(2, timeout=5)

        def publish(source):
            probe.prepare(source, source.name.encode() * 4096)
            start.wait()
            try:
                probe.move_exclusive(source, target)
            except FileExistsError:
                return False
            return True

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(publish, sources))
        self.assertEqual(results.count(True), 1)
        winner = sources[results.index(True)]
        loser = sources[results.index(False)]
        self.assertFalse(winner.exists())
        self.assertEqual(target.read_bytes(), winner.name.encode() * 4096)
        self.assertEqual(loser.read_bytes(), loser.name.encode() * 4096)

    def test_preflight_leaves_no_files_and_refuses_nested_staging(self):
        with patch.object(sys, "argv", ["probe", "preflight", str(self.a)]), redirect_stdout(io.StringIO()):
            self.assertEqual(probe.main(), 0)
        self.assertEqual(list(self.a.iterdir()), [])
        with patch.object(tempfile, "gettempdir", return_value=str(self.a)):
            with self.assertRaises(ValueError):
                probe.staging_root(self.a)

    def test_missing_file_gives_directional_advice_before_timeout(self):
        log = io.StringIO()
        with redirect_stderr(log), patch.object(probe.time, "monotonic", side_effect=[0, 31, 32, 60]), \
                patch.object(probe.time, "sleep"), self.assertRaises(TimeoutError):
            probe.wait_for(self.b, "sample", "0123456789abcdef", 60)
        self.assertEqual(log.getvalue().count("WAIT sample missing"), 1)
        self.assertIn("web", log.getvalue())

    def test_denial_reports_the_failed_operation_without_disclosing_a_path(self):
        private = PermissionError(errno.EPERM, "not permitted", "/private/unrelated")
        unreadable = MagicMock()
        unreadable.__enter__.return_value.read.side_effect = private
        closing = MagicMock()
        closing.__exit__.side_effect = private
        for operation, failing in [("folder metadata", patch.object(probe, "check_folder", side_effect=private)),
                                   ("file metadata", patch.object(probe, "inspect_record", side_effect=private)),
                                   ("file open", patch.object(Path, "open", side_effect=private)),
                                   ("file read", patch.object(Path, "open", return_value=unreadable)),
                                   ("file close", patch.object(Path, "open", return_value=closing))]:
            (self.b / "hello.json").write_bytes(b"synthetic")
            with self.subTest(operation=operation), failing, \
                    patch.object(probe.time, "monotonic", side_effect=[0, 1, 3]), \
                    patch.object(probe.time, "sleep"), redirect_stderr(io.StringIO()) as log:
                with self.assertRaises(TimeoutError) as expired:
                    probe.wait_for(self.b, "hello", "0123456789abcdef", 2)
                self.assertIn(operation, str(expired.exception))
                self.assertIn("errno 1", log.getvalue())
                self.assertNotIn("/private", log.getvalue())

    def test_dataless_file_open_denied_is_distinct_from_missing(self):
        path = Mock()
        path.resolve.return_value = path
        path.lstat.return_value = Mock(st_mode=stat.S_IFREG, st_flags=0x40000000)
        path.open.side_effect = PermissionError(errno.EPERM, "denied")
        with patch.object(sys, "platform", "darwin"):
            result = probe.inspect_record(path, b"expected")
        self.assertIn("file open", result)
        self.assertIn("dataless", result)

    def test_join_never_creates_a_missing_trial_or_accepts_path_input(self):
        for token in ("0123456789abcdef", "../first host"):
            result = subprocess.run([sys.executable, "-B", probe.__file__, "join", str(self.b), token,
                                     "--timeout", "1"], capture_output=True, timeout=5)
            self.assertNotEqual(result.returncode, 0)
        self.assertEqual(list(self.b.iterdir()), [])

    def test_missing_partial_placeholder_and_wrong_trial_do_not_count(self):
        path = self.b / "hello.json"
        expected = probe.record("hello", "0123456789abcdef")
        self.assertEqual(probe.inspect_record(path, expected), "missing")
        path.with_suffix(".json.ownCloud").touch()
        self.assertEqual(probe.inspect_record(path, expected), "placeholder")
        for data in (expected[:20], probe.record("hello", "fedcba9876543210"), expected + b"x"):
            path.write_bytes(data)
            self.assertEqual(probe.inspect_record(path, expected), "mismatch")
        path.write_bytes(expected)
        self.assertEqual(probe.inspect_record(path, expected), "verified")

    def test_slow_provider_cannot_pass_after_the_deadline(self):
        token = "0123456789abcdef"
        (self.b / "hello.json").write_bytes(probe.record("hello", token))
        with patch.object(probe.time, "monotonic", side_effect=[1.0, 3.0]):
            with self.assertRaisesRegex(TimeoutError, "late"):
                probe.wait_for(self.b, "hello", token, 1)

    def test_failures_explain_next_action_without_starting_a_duplicate(self):
        cases = [(PermissionError("denied"), "folder access"),
                 (FileExistsError("exists"), "original"),
                 (TimeoutError("sample missing"), "sync activity")]
        for error, advice in cases:
            log = io.StringIO()
            with self.subTest(error=error), patch.object(sys, "argv", ["probe", "start", str(self.a)]), \
                    redirect_stderr(log), patch.object(probe, "run", side_effect=error):
                self.assertEqual(probe.main(), 1)
                self.assertIn(advice, log.getvalue())
                self.assertIn("docs/SYNC-PROBE.md", log.getvalue())

    def test_never_overwrite_an_existing_file_or_follow_links(self):
        path = self.a / "ready.json"
        path.write_bytes(b"existing")
        (self.b / "ready.json").write_bytes(b"other")
        with self.assertRaises(FileExistsError):
            probe.publish(self.a, "ready", self.b)
        self.assertEqual(path.read_bytes(), b"existing")
        link = self.b / "hello.json"
        try:
            link.symlink_to(path)
        except OSError as error:
            self.skipTest(str(error))
        with self.assertRaises(ValueError):
            probe.inspect_record(link, b"existing")
        trial = self.b / "sams-probe-0123456789abcdef"
        trial.symlink_to(self.a, target_is_directory=True)
        with self.assertRaises(ValueError):
            probe.check_folder(trial)
        self.assertEqual(list(self.a.iterdir()), [path])


if __name__ == "__main__":
    unittest.main()
