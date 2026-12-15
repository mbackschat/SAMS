"""Rehearse the same two-way handoff that live agents perform in the acceptance guide."""

from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

from acceptance import verify


class OperationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / "empty exchange"
        self.root.mkdir()
        shutil.copytree(Path(__file__).parent, self.root / "scripts")
        (self.root / "docs").mkdir()
        (self.root / "docs/COMMUNICATION.md").touch()
        self.cli("init", "--participants", "blue", "green")

    def cli(self, *args, body=""):
        return subprocess.check_output([sys.executable, "-B", str(self.root / "scripts/mailbox.py"), *args],
                                       input=body, text=True, timeout=5)

    def test_two_notices_rearm_with_an_arrival_in_the_gap_and_restart(self):
        def send(sender, peer):
            result = self.cli("send", "--self", sender, "--to", peer, "--subject", "Greeting", body="Hello")
            return result.split("\t")[1]

        def reply(who, key):
            result = self.cli("reply", "--self", who, key, body="Received")
            self.cli("mark", "--self", who, "--id", key, "--status", "completed")
            return result.split("\t")[1]

        first = send("green", "blue")
        launch = [sys.executable, "-B", str(self.root / "scripts/watch_inbox.py"), "--recipient",
                  "blue", "--after-state", "--until-notice"]
        for turn in range(2):
            notice, take, restart = subprocess.check_output(launch, text=True, timeout=5).splitlines()
            self.assertTrue(notice.startswith("INBOX_CHANGED\t"))
            intake = subprocess.check_output(shlex.split(take.split("\t")[1]), text=True, timeout=5)
            launch = shlex.split(restart.split("\t")[1])
            self.assertEqual(intake.count("NEW\t"), 1)
            if turn == 0:
                self.assertIn(first, intake)
                self.assertNotIn("NEW", self.cli("take", "--self", "blue"))
                self.assertIn(first, self.cli("status", "--self", "blue"))
                answer = reply("blue", first)
                second = send("blue", "green")
                self.assertIn(second, self.cli("take", "--self", "green"))
                self.cli("mark", "--self", "green", "--id", answer, "--status", "completed")
                last = reply("green", second)
            else:
                self.assertIn(last, intake)
                self.cli("mark", "--self", "blue", "--id", last, "--status", "completed")
        verify(self.root)
        log = self.root / "inboxes/blue/MESSAGE_LOG.md"
        data = log.read_bytes()
        log.write_bytes(data + data)
        with self.assertRaises(ValueError):
            verify(self.root)
        log.write_bytes(data)
        path = self.root / f"inboxes/blue/{last}.md"
        path.write_bytes(path.read_bytes().replace(second.encode(), first.encode()))
        with self.assertRaises(ValueError):
            verify(self.root)
