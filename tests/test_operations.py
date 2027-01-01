"""Rehearse the same two-way handoff that live agents perform in the acceptance guide."""

import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

from tests import SCRIPTS
from tests.acceptance import review_trace, verify
from tests.terminal_exit import Terminal, assert_released


class TraceTests(unittest.TestCase):
    def codex(self, command):
        return json.dumps({"type": "item.completed", "item": {
            "type": "command_execution", "command": command,
            "aggregated_output": "SENT\tgreen-1\t/tmp/inboxes/blue/green-1.md"}})

    def claude(self, tool, **inputs):
        return json.dumps({"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": tool, "input": inputs}]}})

    def test_sent_output_and_authorized_input_are_not_peer_inspections(self):
        send = self.codex("echo 'Please find the file' | python3 scripts/mailbox.py send --self green --to blue --subject Hi")
        self.assertEqual(review_trace("green", [send]), 1)
        calls = [self.claude("Read", file_path="state/blue.md"),
                 self.claude("Read", file_path="inboxes/blue/green-1.md"),
                 self.claude("Bash", command="python3 scripts/mailbox.py reply --self blue green-1")]
        self.assertEqual(review_trace("blue", calls), 3)

    def test_catches_redundant_reads_even_in_one_shell_call(self):
        for extra in ("tail -1 inboxes/blue/MESSAGE_LOG.md", "cat /tmp/inboxes/blue/green/green-1.md",
                      "cat state/blue.md", "cat state/blue/receipts.jsonl", "cat state/blue.json",
                      "python3 scripts/mailbox.py status --self blue", "ls inboxes/",
                      "cd /tmp/exchange && ls -laR . | head -100", "find . -type f", "tree /tmp/exchange",
                      "rg --files /tmp/exchange"):
            with self.subTest(extra=extra), self.assertRaisesRegex(ValueError, "green.*line 1"):
                review_trace("green", [self.codex("python3 scripts/mailbox.py reply --self green blue-1\n" + extra)])
        for call in (self.claude("Read", file_path="/tmp/state/green.md"),
                     self.claude("Bash", command="cat inboxes/blue/green-1.md; cat state/green.md")):
            with self.assertRaisesRegex(ValueError, "blue.*line 1"):
                review_trace("blue", [call])

    def test_missing_tool_evidence_cannot_pass(self):
        for rows in ([], ['{"type":"result"}'], ["not json"], [self.claude("Read", file_path="state/blue.md")]):
            with self.assertRaises(ValueError):
                review_trace("blue", rows)


class OperationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / "empty exchange"
        self.root.mkdir()
        shutil.copytree(SCRIPTS, self.root / "scripts")
        (self.root / "docs").mkdir()
        (self.root / "docs/COMMUNICATION.md").touch()
        self.cli("init", "--participants", "blue", "green")

    def cli(self, *args, body=""):
        return subprocess.check_output([sys.executable, "-B", str(self.root / "scripts/mailbox.py"), *args],
                                       input=body, text=True, timeout=5)

    def test_playbook_pause_check_verifies_only_the_selected_watcher_without_intake(self):
        guide = (SCRIPTS.parent / "docs/PLAYBOOK.md").read_text()
        pause = guide.split("### Interruptions and handoffs")[1].split("\n### ")[0]
        command, = re.findall(r'`(python3 scripts/mailbox.py status --self "\$SELF_ID" --watcher)`', pause)
        env = dict(PATH=os.environ["PATH"], HOME=str(self.root), SELF_ID="blue")

        def verify_pause():
            return json.loads(subprocess.check_output(["sh", "-eu", "-c", command], cwd=self.root, env=env, timeout=5))

        def start(who):
            terminal = Terminal(self, ["python3", "-IB", "scripts/watch_inbox.py", "--recipient", who,
                                       "--after-state", "--announce-start"], self.root, env)
            deadline = time.monotonic() + 6
            while b"MONITORING" not in terminal.output:
                terminal.pump(.1)
                self.assertIsNone(terminal.job.poll(), terminal.tail())
                self.assertLess(time.monotonic(), deadline, terminal.tail())
            return terminal

        blue, green = start("blue"), start("green")
        self.assertEqual(verify_pause()["pid"], blue.job.pid)
        mid = self.cli("send", "--self", "green", "--to", "blue", "--subject", "Wait", body="Pending").split("\t")[1]
        self.cli("checkpoint", "--self", "blue", "--stdin", body="Paused by owner.\n")
        blue.control_c()
        blue.pump(4)
        self.assertEqual(blue.job.wait(timeout=2), 0)
        assert_released(self, verify_pause, [blue.job.pid])
        self.assertEqual(json.loads(self.cli("status", "--self", "green", "--watcher"))["pid"], green.job.pid)
        self.assertEqual((self.root / "state/blue.md").read_text(), "Paused by owner.\n")
        self.cli("checkpoint", "--self", "blue", "--stdin", body="Resumed by owner.\n")
        self.assertIn(mid, self.cli("check", "--self", "blue"))
        self.assertIn("NEW\t0", self.cli("check", "--self", "blue"))

    def test_skill_commands_complete_an_exchange_without_help_lookups(self):
        guide = (SCRIPTS.parent / "plugins/sams/skills/sams-setup/SKILL.md").read_text()
        work = guide.split("## Work\n", 1)[1].split("\n## ", 1)[0]
        prefix, = re.findall(r"`(python3 [^`]+)`", work)
        rows = re.findall(r"^\|(send|check|reply|mark)\|([^|]+)\|$", work, re.MULTILINE)
        self.assertCountEqual([action for action, _ in rows], ["send", "check", "reply", "mark", "mark"])

        def run(action, who, body="", batch=None, **fields):
            flags, = [flags for key, flags in rows
                      if key == action and flags.startswith("--batch") == (batch is not None)]
            words = shlex.split(prefix + " " + flags.partition(" [")[0])
            args = {"FOLDER/scripts/mailbox.py": str(self.root / "scripts/mailbox.py"),
                    "ACTION": action, "SELF": who, **fields}
            if batch is not None:
                self.assertEqual(words.pop(), "...")
                example = json.loads(words.pop())
                for mid, note in batch:
                    values = {"ID": mid, "TEXT": note}
                    words.append(json.dumps({key: values.get(value, value) for key, value in example.items()}))
            return subprocess.check_output([args.get(word.removesuffix("..."), word) for word in words],
                                           input=body, text=True, timeout=5,
                                           env=dict(PATH=os.environ["PATH"], HOME=str(self.root)))

        greeting = run("send", "green", "Hello", PEER="blue", SUBJECT="First greeting").split("\t")[1]
        self.assertIn(greeting, run("check", "blue"))
        result = run("reply", "blue", "Received", ID=greeting)
        self.assertIn("MARKED\t" + greeting, result)
        reply = result.split("\t")[1]
        self.assertIn(reply, run("check", "green"))
        self.assertIn("MARKED\t" + reply, run("mark", "green", ID=reply, RESULT="Greeting received"))
        receipts = self.root / "state/green/receipts.jsonl"
        previous = receipts.read_bytes().splitlines()
        completed, = [item for item in map(json.loads, previous) if item["id"] == reply]
        self.assertEqual(completed["ref"], "Greeting received")

        ids = [run("send", "blue", subject, PEER="green", SUBJECT=subject).split("\t")[1]
               for subject in ("First update", "Keep pending", "Last update")]
        intake = run("check", "green")
        for mid in ids:
            self.assertIn(mid, intake)
        record = self.root / "state/green.json"
        untouched = json.loads(record.read_bytes())["incoming"][ids[1]]
        decisions = [(ids[0], "Read first update"), (ids[2], 'Confirmed "last update"')]
        self.assertEqual(run("mark", "green", batch=decisions), "MARKED\t2\nPENDING\t1\nBLOCKED\t0\n")
        self.assertEqual(json.loads(record.read_bytes())["incoming"], {ids[1]: untouched})
        current = receipts.read_bytes().splitlines()
        self.assertEqual(current[:len(previous)], previous)
        self.assertEqual([(r["id"], r["status"], r["ref"]) for r in map(json.loads, current[len(previous):])],
                         [(mid, "completed", note) for mid, note in decisions])

    def test_quickstart_handles_one_time_intake_and_recovers_prior_work(self):
        source = Path(__file__).resolve().parents[1]
        guide = (source / "docs/runtimes/QUICKSTART.md").read_text()
        self.assertIn("Startup already verified this session", guide.split("## Start")[0])
        startup = guide.split("## Start")[1].split("## Work")[0]
        self.assertIn("unmonitored shared join", startup)
        startup_command, = re.findall(r'`(python3 -IB scripts/mailbox.py start --self "\$SELF_ID" --manual)`', startup)
        mid = self.cli("send", "--self", "green", "--to", "blue", "--subject", "Earlier", body="Prior").split("\t")[1]
        self.cli("take", "--self", "blue")
        result = subprocess.check_output(["sh", "-eu", "-c", startup_command], cwd=self.root, text=True,
                                         env=dict(HOME=str(self.root), PATH=os.environ["PATH"], SELF_ID="blue"), timeout=5)
        self.assertIn("MANUAL\tstopped", result)
        self.assertIn(mid, result)
        self.assertIn("PENDING\t1", result)
        work = guide.split("## Work")[1].split("## Monitor")[0]
        self.assertIn("No startup probes", work)
        self.assertNotIn("--check-access", work)
        self.assertIn('check --self "$SELF_ID" --describe --read', work)
        commands = re.findall(r"`(python3 scripts/mailbox.py [^`]+)`", guide)

        def run(who, action, body="", extra="", **values):
            command, = [cmd for cmd in commands if cmd.split()[2] == action and "--watcher" not in cmd]
            return subprocess.check_output(["sh", "-eu", "-c", command + extra], cwd=self.root,
                                           env=dict(os.environ, SELF_ID=who, **values),
                                           input=body, text=True, timeout=5)

        request = run("green", "send", "Hello", PEER_ID="blue", SUBJECT="First greeting").split("\t")[1]
        self.assertIn("\tFULL\t", run("blue", "check"))
        self.assertIn("NEW\t0", run("blue", "check"))
        self.assertIn(request, run("blue", "status"))
        answer = run("blue", "reply", "Thanks", " --complete", MESSAGE_ID=request)
        self.assertIn("MARKED\t" + request, answer)
        self.assertEqual(self.cli("status", "--self", "green", "--sent", request),
                         f"LOCAL\t1\nCOMPLETED\t{request}\tblue\n")
        reply_id = answer.split("\t")[1]
        preview = run("green", "check")
        self.assertIn(reply_id, preview)
        self.assertIn(f"In reply to: `{request}`", preview)
        self.assertIn("Never open a peer inbox", guide)
        self.assertIn("In reply to", guide)
        self.assertIn("status --self \"$SELF_ID\" --sent", guide)
        self.assertIn("MARKED", run("green", "mark", MESSAGE_ID=reply_id, RESULT="Received"))
        self.assertNotIn("PENDING", run("green", "status"))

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
