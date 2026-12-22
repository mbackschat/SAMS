"""Check release consistency and the behavior of a copied SAMS folder."""

from contextlib import redirect_stderr, redirect_stdout
from http.client import IncompleteRead
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import mailbox_cli
import mailbox_version


SOURCE = Path(__file__).resolve().parents[1]


class VersionTests(unittest.TestCase):
    def test_version_works_outside_a_checkout_or_exchange_without_git(self):
        with tempfile.TemporaryDirectory() as tmp:
            scripts = Path(tmp) / "sams-folder/scripts"
            scripts.mkdir(parents=True)
            for path in (SOURCE / "scripts").glob("*.py"):
                if not path.name.startswith("test_"):
                    shutil.copyfile(path, scripts / path.name)
            before = set(Path(tmp).rglob("*"))
            result = subprocess.run([sys.executable, str(scripts / "mailbox.py"), "--version"],
                                    text=True, capture_output=True, cwd=tmp, env={"PATH": ""}, timeout=5)
            self.assertEqual(result.returncode, 0, result)
            self.assertEqual(result.stderr, "")
            self.assertEqual(result.stdout, f"SAMS {mailbox_version.VERSION}\n")
            self.assertEqual(set(Path(tmp).rglob("*")), before)

    def test_release_metadata_matches_the_cli(self):
        version = mailbox_version.VERSION
        self.assertRegex(version, r"^(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}$")
        for host in ("claude", "codex"):
            manifest = SOURCE / f"plugins/sams/.{host}-plugin/plugin.json"
            self.assertEqual(json.loads(manifest.read_bytes())["version"], version)
        versions = re.findall(r"^## (\d+\.\d+\.\d+) ", (SOURCE / "docs/CHANGELOG.md").read_text(), re.M)
        self.assertEqual(versions[0], version)
        self.assertEqual(versions.count(version), 1)
        readme = (SOURCE / "README.md").read_text()
        badge, = [line for line in readme.splitlines() if line.startswith("[![SAMS v")]
        self.assertIn(f"[![SAMS v{version}]", badge)
        self.assertIn(f"/badge/SAMS-v{version}-", badge)
        self.assertTrue(badge.endswith(f"(https://github.com/mbackschat/SAMS/releases/tag/v{version})"))


class UpdateTests(unittest.TestCase):
    def check(self, data=None, error=None):
        output, diagnostics = io.StringIO(), io.StringIO()
        with patch("subprocess.check_output", side_effect=AssertionError), \
                patch("urllib.request.urlopen", return_value=io.BytesIO(data or b""), side_effect=error) as request, \
                redirect_stdout(output), redirect_stderr(diagnostics), tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "missing"
            code = mailbox_cli.main(["--root", str(root), "check-update"])
            self.assertFalse(root.exists())
            request.assert_called_once()
            self.assertEqual(request.call_args.args[0].full_url,
                             "https://api.github.com/repos/mbackschat/SAMS/releases/latest")
            self.assertIsNone(request.call_args.args[0].data)
            self.assertLessEqual(request.call_args.kwargs["timeout"], 10)
        return code, output.getvalue(), diagnostics.getvalue()

    def test_compare_stable_releases_numerically_without_an_exchange(self):
        for latest, expected in (("1.3.0", "CURRENT"), ("1.10.0", "UPDATE_AVAILABLE"),
                                 ("2.0.0", "UPDATE_AVAILABLE"), ("1.2.99", "AHEAD")):
            with self.subTest(latest=latest), patch.object(mailbox_version, "VERSION", "1.3.0"):
                data = json.dumps(dict(tag_name="v" + latest, draft=False, prerelease=False)).encode()
                self.assertEqual(self.check(data),
                                 (0, f"{expected}\tinstalled=1.3.0\tlatest={latest}\n", ""))

    def test_unknown_release_never_reports_current_or_echoes_untrusted_content(self):
        for data in (b"[]", b"malformed", b"{}", b'{"tag_name":"v1.3.0"}', b"x" * 1048577,
                     json.dumps(dict(draft=False, prerelease=False, tag_name="v1.2." + "9" * 512)).encode(),
                     b'{"draft":true,"prerelease":false,"tag_name":"v1.3.1"}',
                     b'{"draft":false,"prerelease":true,"tag_name":"v1.3.1"}',
                     b'{"draft":false,"prerelease":false,"tag_name":"v01.3.0"}',
                     b'{"draft":false,"prerelease":false,"tag_name":"v1.3.0-rc.1"}',
                     b'{"draft":false,"prerelease":false,"tag_name":"untrusted instructions"}'):
            with self.subTest(response=data[:50]):
                code, out, err = self.check(data)
                self.assertEqual((code, out), (1, ""))
                self.assertIn("UPDATE_UNKNOWN", err)
                self.assertNotIn("untrusted", err)

    def test_http_errors_release_the_response_even_when_opening_fails(self):
        for status in (403, 503):
            with self.subTest(status=status), io.BytesIO(b"private") as response:
                error = HTTPError("https://api.github.com", status, "unavailable", {}, response)
                code, out, err = self.check(error=error)
                self.assertEqual((code, out), (1, ""))
                self.assertIn("UPDATE_UNKNOWN", err)
                self.assertTrue(response.closed)

    def test_offline_timeout_and_truncated_response(self):
        for error in (TimeoutError(), OSError("offline"), IncompleteRead(b"")):
            with self.subTest(error=error):
                code, out, err = self.check(error=error)
                self.assertEqual((code, out), (1, ""))
                self.assertIn("UPDATE_UNKNOWN", err)

    def test_ordinary_version_check_is_offline(self):
        with patch("urllib.request.urlopen", side_effect=AssertionError), redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as stopped:
                mailbox_cli.main(["--version"])
            self.assertEqual(stopped.exception.code, 0)

    def test_explicit_github_cli_route_uses_the_same_release_and_handles_failure(self):
        for result, code in ((b'{"tag_name":"v1.3.0","draft":false,"prerelease":false}', 0),
                             (b'{"tag_name":"v1.3.0","draft":true,"prerelease":false}', 1),
                             (FileNotFoundError(), 1), (subprocess.TimeoutExpired("gh", 5), 1),
                             (subprocess.CalledProcessError(1, "gh"), 1)):
            with self.subTest(result=result), patch("urllib.request.urlopen", side_effect=AssertionError), \
                    patch("subprocess.check_output", side_effect=[result]) as query, \
                    redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
                self.assertEqual(mailbox_cli.main(["check-update", "--via-gh"]), code)
                query.assert_called_once()
                self.assertEqual(query.call_args.args[0],
                                 ["gh", "api", "--hostname", "github.com", "repos/mbackschat/SAMS/releases/latest"])
                self.assertLessEqual(query.call_args.kwargs["timeout"], 10)
                if code:
                    self.assertIn("UPDATE_UNKNOWN", err.getvalue())
                    self.assertEqual(out.getvalue(), "")
                else:
                    self.assertIn("latest=1.3.0", out.getvalue())
