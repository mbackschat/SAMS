"""Opt-in Codex integration check using a real daemon and a local Responses simulator."""

import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


SCRIPTS = Path(__file__).resolve().parent


class Model(BaseHTTPRequestHandler):
    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.requests.put(request["input"])
        self.server.ready.wait(timeout=15)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()

        def event(kind, **fields):
            data = json.dumps(dict(type=kind, **fields))
            self.wfile.write(f"event: {kind}\ndata: {data}\n\n".encode())

        event("response.created", response={"id": "resp1"})
        if not self.server.build_seconds or any(item["type"] == "function_call_output" for item in request["input"]):
            item = dict(type="message", role="assistant", id="msg1", content=[dict(type="output_text", text="done")])
        else:
            args = dict(cmd=f"nice -n 10 sleep {self.server.build_seconds}", yield_time_ms=30000)
            item = dict(type="function_call", name="exec_command", call_id="build", arguments=json.dumps(args))
        event("response.output_item.done", item=item)
        event("response.completed", response=dict(id="resp1", usage=dict(input_tokens=2, output_tokens=1, total_tokens=3)))


@unittest.skipUnless(os.environ.get("SAMS_TEST_CODEX") == "1", "requires local Codex and websockets")
class BusyTurn(unittest.TestCase):
    def setUp(self):
        from websockets.sync.client import unix_connect
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = root = Path(tmp.name).resolve()
        home = root / ".codex"
        home.mkdir()
        (root / "docs").mkdir()
        (root / "docs/COMMUNICATION.md").touch()
        self.env = dict(PATH=os.environ["PATH"], HOME=str(root), CODEX_HOME=str(home),
                        TMPDIR=os.environ.get("TMPDIR", "/tmp"))
        self.server = server = ThreadingHTTPServer(("127.0.0.1", 0), Model)
        server.requests = queue.Queue()
        server.ready = threading.Event()
        server.build_seconds = 5
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        (home / "config.toml").write_text(f'''model_provider = "simulator"
model = "gpt-5"
[model_providers.simulator]
name = "simulator"
base_url = "http://127.0.0.1:{server.server_port}/v1"
wire_api = "responses"
''')
        app = subprocess.Popen(["codex", "app-server", "--listen", "unix://"], cwd=root, env=self.env,
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        def stop():
            app.terminate()
            try:
                app.wait(5)
            except subprocess.TimeoutExpired:
                app.kill()
                app.wait(5)

        self.addCleanup(stop)
        alias = home / "app-server-control/app-server-control.sock"
        deadline = time.monotonic() + 8
        while not alias.is_socket() and time.monotonic() < deadline:
            time.sleep(0.1)
        self.client = unix_connect(str(alias.resolve(strict=True)), open_timeout=3, close_timeout=1)
        self.addCleanup(self.client.close)
        self.pending = []
        self.rpc(1, "initialize", clientInfo=dict(name="sams-test", version="1"), capabilities=dict(experimentalApi=True))
        self.client.send(json.dumps(dict(method="initialized", params={})))
        started = self.rpc(2, "thread/start", cwd=str(root), sandbox="read-only", approvalPolicy="never")
        self.thread = started["thread"]["id"]
        self.env.update(CODEX_THREAD_ID=self.thread, MAILBOX_CODEX_THREAD_ID=self.thread)
        self.mailbox("init", "--participants", "blue", "green", "third")
        self.mailbox("take", "--self", "green")
        self.turn = self.rpc(3, "turn/start", threadId=self.thread, input=[dict(type="text", text="simulate build")])["turn"]["id"]
        server.requests.get(timeout=8)

    def receive(self, matches):
        for index, event in enumerate(self.pending):
            if matches(event):
                return self.pending.pop(index)
        end = time.monotonic() + 12
        while time.monotonic() < end:
            data = json.loads(self.client.recv(timeout=max(0, end - time.monotonic())))
            if matches(data):
                return data
            # A turn can finish before the reply to turn/interrupt reaches the client.
            if data.get("method") == "turn/completed":
                self.pending.append(data)
        self.fail("Codex event deadline exceeded")

    def completed_turn(self, status="completed"):
        turn = self.receive(lambda event: event.get("method") == "turn/completed")["params"]["turn"]
        self.assertEqual(turn["status"], status)
        return turn["id"]

    def rpc(self, number, method, **params):
        self.client.send(json.dumps(dict(id=number, method=method, params=params)))
        reply = self.receive(lambda event: event.get("id") == number)
        self.assertNotIn("error", reply)
        return reply["result"]

    def watch(self, *delivery):
        return subprocess.check_output([sys.executable, "-I", "-B", str(SCRIPTS / "watch_inbox.py"),
                                        "--root", str(self.root), "--recipient", "green", "--after-state", "--once", *delivery],
                                       cwd=self.root, env=self.env, text=True, timeout=12)

    def mailbox(self, *args):
        return subprocess.check_output([sys.executable, "-B", str(SCRIPTS / "mailbox.py"), "--root", str(self.root), *args],
                                       cwd=self.root, env=self.env, input="PRIVATE_PAYLOAD", text=True, timeout=10)

    def start_build(self):
        self.server.ready.set()
        self.receive(lambda event: event.get("method") == "item/started"
                     and event["params"]["item"]["type"] == "commandExecution")

    def test_delivery_before_and_during_a_command(self):
        def publish(sender):
            self.mailbox("send", "--self", sender, "--to", "green", "--subject", "test")
            result = self.watch("--codex-active")
            self.assertIn("CODEX_STEER_ACCEPTED", result)
            self.assertNotIn("CODEX_QUEUE", result)

        publish("blue")
        self.start_build()
        publish("third")
        inputs = self.server.requests.get(timeout=10)
        if not any(item["type"] == "function_call_output" for item in inputs):
            self.assertEqual(str(inputs).count("SAMS delivery"), 1)
            inputs = self.server.requests.get(timeout=10)
        self.assertIn("Process exited with code 0", str(inputs))
        self.assertEqual(str(inputs).count("SAMS delivery"), 2)
        self.assertNotIn("PRIVATE_PAYLOAD", str(inputs))
        self.assertEqual(self.completed_turn(), self.turn)
        self.assertEqual(self.rpc(4, "thread/queue/list", threadId=self.thread)["data"], [])
        self.assertIn("NEW\t2", self.mailbox("check", "--self", "green"))
        self.assertIn("NEW\t0", self.mailbox("check", "--self", "green"))

    def test_queue_across_interruption_and_next_turn(self):
        self.mailbox("send", "--self", "blue", "--to", "green", "--subject", "test")
        self.server.build_seconds = 25
        self.start_build()
        result = self.watch("--notify", str(SCRIPTS / "notify_codex.py"))
        self.assertIn("CODEX_QUEUE_RETURNED_OK", result)
        queued = self.rpc(4, "thread/queue/list", threadId=self.thread)["data"]
        self.assertEqual(len(queued), 1)
        self.assertIn("SAMS delivery", str(queued))
        self.rpc(5, "turn/interrupt", threadId=self.thread, turnId=self.turn)
        self.assertEqual(self.completed_turn("interrupted"), self.turn)
        self.assertEqual(self.rpc(6, "thread/queue/list", threadId=self.thread)["data"], queued)

        self.server.build_seconds = 0
        self.server.ready.clear()
        owner = self.rpc(7, "turn/start", threadId=self.thread, input=[dict(type="text", text="continue work")])["turn"]
        inputs = self.server.requests.get(timeout=10)
        self.assertIn("continue work", str(inputs))
        self.assertNotIn("SAMS delivery", str(inputs))
        self.assertEqual(self.rpc(8, "thread/queue/list", threadId=self.thread)["data"], queued)
        self.server.ready.set()
        self.assertEqual(self.completed_turn(), owner["id"])
        inputs = self.server.requests.get(timeout=10)
        self.assertEqual(str(inputs).count("SAMS delivery"), 1)
        self.assertNotIn("PRIVATE_PAYLOAD", str(inputs))
        self.assertNotIn(self.completed_turn(), (self.turn, owner["id"]))
        self.assertEqual(self.rpc(9, "thread/queue/list", threadId=self.thread)["data"], [])
        self.assertIn("NEW\t1", self.mailbox("check", "--self", "green"))
        self.assertIn("NEW\t0", self.mailbox("check", "--self", "green"))


if __name__ == "__main__":
    unittest.main()
