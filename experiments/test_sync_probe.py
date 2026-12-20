"""Simulate two asynchronous replicas without cloud credentials or live data."""

from contextlib import redirect_stderr
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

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
            self.assertEqual(json.loads(data)["trial"], token)
            self.assertNotIn(str(src).encode(), data)
            (dest / (name + ".json")).write_bytes(data)
        for process, result in [(first, "PASS"), (second, "REPLIED")]:
            out, err = process.communicate(timeout=10)
            self.assertEqual((process.returncode, err), (0, ""))
            self.assertIn(result, out)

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
        with self.assertRaises(FileExistsError):
            probe.publish(self.a, "ready", "0123456789abcdef")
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
