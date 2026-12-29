"""Verify the offline Codex dependency and its boundary without contacting Codex."""

import base64
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from tests import SCRIPTS
from tests.python_tools import install_client, WHEEL
from tests.test_setup_command import software


class ClientTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.profile = self.home / "selected profile"
        self.env = dict(HOME=str(self.home), CODEX_HOME=str(self.profile), PATH=os.environ["PATH"])

    def probe(self, *args, preamble=""):
        # A new process observes the selected profile, with no imported packages.
        code = """import sys, os
sys.path.insert(0, sys.argv[1])
import codex_client
""" + preamble + """
try:
    connect, invalid = codex_client.websocket_api()
except codex_client.ClientUnavailable as error:
    print(error)
else:
    assert callable(connect) and issubclass(invalid, Exception)
    assert codex_client.websocket_api()[0] is connect
    print(sys.modules['websockets'].__version__)
"""
        result = subprocess.run(["python3", "-ISB", "-c", code, SCRIPTS, *args], env=self.env,
                                cwd=self.home, capture_output=True, text=True, timeout=8)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        return result.stdout.strip()

    def test_upstream_wheel_is_unchanged_and_outside_conversation_software(self):
        import codex_client
        self.assertEqual(WHEEL.name, codex_client.WHEEL)
        self.assertEqual(hashlib.sha256(WHEEL.read_bytes()).hexdigest(), codex_client.SHA256)
        self.assertFalse(any("vendor" in name or name.endswith(".whl") for name in software.FILES))
        with zipfile.ZipFile(WHEEL) as archive:
            names = archive.namelist()
            self.assertEqual(len(names), len(set(names)))
            self.assertFalse(any(name.endswith((".so", ".dylib", ".pyd", ".exe", ".pyc", ".pth")) for name in names))
            info = "websockets-17.4.dist-info/"
            self.assertEqual(archive.read(info + "licenses/LICENSE"), WHEEL.with_name("LICENSE").read_bytes())
            self.assertIn(b"Requires-Python: >=3.11", archive.read(info + "METADATA"))
            record = info + "RECORD"
            rows = list(csv.reader(io.StringIO(archive.read(record).decode())))
            self.assertCountEqual([row[0] for row in rows], names)
            for name, checksum, size in rows:
                if name != record:
                    data = archive.read(name)
                    digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=")
                    self.assertEqual(checksum, "sha256=" + digest.decode(), name)
                    self.assertEqual(len(data), int(size), name)

    def test_review_notes_identify_the_artifact_and_local_only_purpose(self):
        import codex_client
        plugin = WHEEL.parents[1]
        guide = (plugin / "vendor/README.md").read_text()
        for token in (WHEEL.name, codex_client.SHA256, "BSD-3-Clause", "PyPI", "Unix socket", "OSV"):
            self.assertIn(token, guide)
        manifest = json.loads((plugin / ".codex-plugin/plugin.json").read_bytes())
        self.assertIn("WebSocket", manifest["description"])
        self.assertIn("vendor/README.md", manifest["description"])

    @unittest.skipIf(sys.version_info < (3, 11), "active-turn client requires Python 3.11+")
    def test_only_the_selected_profile_can_provide_the_client(self):
        install_client(self.home / ".codex")
        self.env["PYTHONPATH"] = str(WHEEL)
        self.assertEqual(self.probe(), "websockets-import")
        self.env["CODEX_HOME"] = ".codex"
        self.assertEqual(self.probe(), "websockets-import")

    @unittest.skipIf(sys.version_info < (3, 11), "active-turn client requires Python 3.11+")
    def test_rejects_replaced_corrupt_and_linked_wheels_instead_of_loading_another_version(self):
        original = install_client(self.profile, "1.9.9")
        copy = install_client(self.profile, "1.10.0")
        copy.write_bytes(b"changed")
        self.assertEqual(self.probe(), "websockets-integrity")
        copy.unlink()
        copy.symlink_to(original)
        self.assertEqual(self.probe(), "websockets-integrity")

    def test_old_python_skips_plugin_search_and_hashing_on_every_arrival(self):
        self.assertEqual(self.probe(preamble="""
sys.version_info = (3, 10, 0)
def unused():
    raise AssertionError("Unexpected wheel read")
codex_client.verified_wheel = unused
"""), "websockets-python")

    @unittest.skipIf(sys.version_info < (3, 11), "active-turn client requires Python 3.11+")
    def test_client_attempts_only_the_verified_unix_socket_even_with_proxy_settings(self):
        install_client(self.profile)
        self.env["HTTPS_PROXY"] = "http://proxy.invalid:1080"
        result = self.probe(preamble="""
import socket
import notify_codex
seen = []
def local_only(event, args):
    if event == 'socket.connect':
        assert args[0].family == socket.AF_UNIX and args[1] == 'absent.sock', args
        seen.append(args[1])
    if event.startswith(('socket.get', 'subprocess.')):
        raise AssertionError(event)
sys.addaudithook(local_only)
notify_codex.verified_socket = lambda *_: 'absent.sock'
try:
    notify_codex.connect_local()
except FileNotFoundError:
    pass
assert seen == ['absent.sock']
""")
        self.assertEqual(result, "17.4")

    def test_api_errors_are_classified_before_any_daemon_request(self):
        import codex_client
        with patch.object(codex_client, "verified_wheel", return_value=b""), \
                patch.object(codex_client.sys, "version_info", (3, 11)), \
                patch.object(codex_client, "load_client") as load:
            load.return_value = (None, Exception)
            for error in (None, AttributeError(), RuntimeError(), SyntaxError()):
                load.side_effect = error
                with self.subTest(error=error), self.assertRaisesRegex(codex_client.ClientUnavailable,
                                                                        "websockets-incompatible"):
                    codex_client.websocket_api()

    @unittest.skipIf(sys.version_info < (3, 11), "active-turn client requires Python 3.11+")
    def test_loads_verified_bytes_once_without_network_disk_writes_or_site_packages(self):
        copy = install_client(self.profile)
        before = set(self.home.rglob("*"))
        result = self.probe(copy, preamble="""
def check(event, args):
    if event.startswith(('socket.', 'subprocess.')):
        raise AssertionError(event)
    if event == 'open' and args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT):
        raise AssertionError(args)
sys.addaudithook(check)
""")
        self.assertEqual(result, "17.4")
        self.assertEqual(set(self.home.rglob("*")), before)

    @unittest.skipIf(sys.version_info < (3, 11), "active-turn client requires Python 3.11+")
    def test_import_never_reopens_a_path_after_verification(self):
        copy = install_client(self.profile)
        result = self.probe(copy, preamble="""
original = codex_client.verified_wheel
def replace():
    data = original()
    open(sys.argv[2], 'wb').close()
    return data
codex_client.verified_wheel = replace
""")
        self.assertEqual(result, "17.4")
        self.assertEqual(copy.stat().st_size, 0)
