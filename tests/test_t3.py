"""Real SAMS watcher with a disposable T3 MCP peer. No credentials or model calls."""

import json
from pathlib import Path
import selectors
import subprocess
import sys
import tempfile
import time
import unittest

from . import adapter_upgrade


PEER = """
import json, sys
from pathlib import Path
for line in sys.stdin:
    req = json.loads(line)
    if 'id' not in req:
        continue
    if req['method'] == 'initialize':
        result = dict(protocolVersion='2025-06-18', capabilities=dict(tools={}))
    else:
        assert req['method'] == 'tools/call'
        name = req['params']['name']
        args = req['params']['arguments']
        assert args['threadId'] == 'target'
        mode = Path('mode').read_text()
        if name == 't3_thread_read':
            thread = dict(projectId='project', threadId='target', parentThreadId=None,
                          relationshipToParent=None, pendingRequestCount=0, status='completed')
            if mode == 'moved':
                thread['projectId'] = 'other'
            if mode == 'child':
                thread['parentThreadId'] = 'other'
            if mode == 'queued':
                thread['status'] = 'running'
            if mode == 'question':
                thread['pendingRequestCount'] = 1
            data = dict(thread=thread)
        else:
            assert name == 't3_thread_send'
            with open('sent', 'a') as out:
                print(json.dumps(args), file=out)
            if mode == 'waiting':
                Path('waiting').touch()
                sys.stdin.readline()
                break
            if mode == 'lost':
                break
            data = dict(threadId='target', messageId='m', runId='r', delivery=mode)
            if mode == 'wrong':
                data.update(threadId='other', delivery='started')
        result = dict(structuredContent=data)
    response = json.dumps(dict(jsonrpc='2.0', id=req['id'], result=result))
    if req['id'] == 2 and mode == 'ping':
        ping = json.dumps(dict(jsonrpc='2.0', method='ping', id=77))
        print(response + '\\n' + ping, flush=True)
        assert json.loads(sys.stdin.readline()) == dict(jsonrpc='2.0', id=77, result={})
        Path('confirmed').touch()
    else:
        print(response, flush=True)
"""


class T3Delivery(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.root = self.home / "shared folder"
        self.adapter = adapter_upgrade.install(self.root) / "t3" / "watch.py"
        self.cli("init", "--participants", "blue", "green")
        self.cli("take", "--self", "green")
        self.mode = self.home / "mode"
        self.sent = self.home / "sent"

    def cli(self, *args):
        return subprocess.check_output([sys.executable, "-B", str(self.root / "scripts/mailbox.py"), *args],
                                       input="PRIVATE_PAYLOAD", text=True, timeout=8, stderr=subprocess.PIPE)

    def start(self, mode="started"):
        self.mode.write_text(mode)
        proc = subprocess.Popen([sys.executable, "-IB", str(self.adapter), str(self.root), "green",
                                 "project", "target", sys.executable, "-IB", "-c", PEER],
                                cwd=self.home, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(self.stop, proc)
        return proc

    def stop(self, proc):
        if proc.poll() is None:
            proc.terminate()
        proc.wait(timeout=8)
        proc.stdout.close()
        proc.stderr.close()

    def expect(self, proc, event):
        with selectors.DefaultSelector() as selector:
            selector.register(proc.stdout, selectors.EVENT_READ)
            self.assertTrue(selector.select(10), event)
        line = proc.stdout.readline()
        self.assertEqual(line.strip(), event, proc.stderr.read() if not line else line)

    def publish(self):
        self.cli("send", "--self", "blue", "--to", "green", "--subject", "PRIVATE_SUBJECT")

    def test_two_notices_and_stale_intake(self):
        proc = self.start()
        self.expect(proc, "Ready")
        for mode in ("started", "queued"):
            self.mode.write_text(mode)
            self.publish()
            self.expect(proc, mode)
        messages = [json.loads(line) for line in self.sent.read_text().splitlines()]
        self.assertEqual(len(messages), 2)
        self.assertNotEqual(messages[0]["clientRequestId"], messages[1]["clientRequestId"])
        for args in messages:
            self.assertEqual(args["mode"], "queue")
            self.assertNotIn("PRIVATE", args["message"])
            self.assertIn("--if-watcher", args["message"])
            self.assertIn("owner brief", args["message"])
        generation = messages[0]["message"].split("--if-watcher ")[1].strip()
        self.assertIn("PRIVATE_PAYLOAD", self.cli("check", "--self", "green", "--read", "--if-watcher", generation))
        proc.terminate()
        proc.wait(timeout=8)
        with self.assertRaises(subprocess.CalledProcessError):
            self.cli("check", "--self", "green", "--read", "--if-watcher", generation)

    def wait_for_peer(self, name):
        deadline = time.monotonic() + 5
        while not (self.home / name).exists():
            if time.monotonic() > deadline:
                self.fail("Peer did not report " + name)
            time.sleep(0.05)

    def test_idle_ping_coalesced_with_response(self):
        proc = self.start("ping")
        self.expect(proc, "Ready")
        self.wait_for_peer("confirmed")
        self.mode.write_text("started")
        self.publish()
        self.expect(proc, "started")

    def test_interrupted_send_remains_uncertain(self):
        proc = self.start("waiting")
        self.expect(proc, "Ready")
        self.publish()
        self.wait_for_peer("waiting")
        proc.terminate()
        self.assertNotEqual(proc.wait(timeout=8), 0)
        self.assertIn("Inspect the thread", proc.stderr.read())
        self.assertEqual(len(self.sent.read_text().splitlines()), 1)

    def test_quiet_stop_is_successful(self):
        proc = self.start()
        self.expect(proc, "Ready")
        proc.terminate()
        self.assertEqual(proc.wait(timeout=8), 0)
        self.assertEqual(proc.stderr.read(), "")

    def test_wrong_session(self):
        for mode in ("moved", "child"):
            self.assertNotEqual(self.start(mode).wait(timeout=8), 0)
        self.assertFalse(self.sent.exists())

    def test_recheck_before_delivery(self):
        proc = self.start()
        self.expect(proc, "Ready")
        self.mode.write_text("question")
        self.publish()
        self.assertNotEqual(proc.wait(timeout=8), 0)
        self.assertFalse(self.sent.exists())

    def test_handoff_and_duplicate_watcher(self):
        proc = self.start()
        self.expect(proc, "Ready")
        duplicate = self.start()
        self.assertNotEqual(duplicate.wait(timeout=8), 0)
        self.stop(proc)
        self.publish()
        self.assertFalse(self.sent.exists())
        resumed = self.start()
        self.expect(resumed, "Ready")
        self.expect(resumed, "started")
        self.assertEqual(len(self.sent.read_text().splitlines()), 1)

    def test_wrong_receipt_stops_without_acknowledging(self):
        proc = self.start("wrong")
        self.expect(proc, "Ready")
        self.publish()
        self.assertNotEqual(proc.wait(timeout=8), 0)
        self.assertEqual(proc.stdout.read(), "")
        self.assertEqual(len(self.sent.read_text().splitlines()), 1)

    def test_uncertain_delivery_never_retries(self):
        proc = self.start("lost")
        self.expect(proc, "Ready")
        self.publish()
        self.assertNotEqual(proc.wait(timeout=8), 0)
        self.assertEqual(len(self.sent.read_text().splitlines()), 1)
