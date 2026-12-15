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
        if any(item["type"] == "function_call_output" for item in request["input"]):
            item = dict(type="message", role="assistant", id="msg1", content=[dict(type="output_text", text="done")])
        else:
            args = dict(cmd="nice -n 10 sleep 5", yield_time_ms=9000)
            item = dict(type="function_call", name="exec_command", call_id="build", arguments=json.dumps(args))
        event("response.output_item.done", item=item)
        event("response.completed", response=dict(id="resp1", usage=dict(input_tokens=2, output_tokens=1, total_tokens=3)))


@unittest.skipUnless(os.environ.get("SAMS_TEST_CODEX") == "1", "requires local Codex and websockets")
class BusyTurn(unittest.TestCase):
    def test_delivery_before_and_during_a_command(self):
        from websockets.sync.client import unix_connect
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        home = root / ".codex"
        home.mkdir()
        (root / "docs").mkdir()
        (root / "docs/COMMUNICATION.md").touch()
        env = dict(PATH=os.environ["PATH"], HOME=str(root), CODEX_HOME=str(home),
                   TMPDIR=os.environ.get("TMPDIR", "/tmp"))
        server = ThreadingHTTPServer(("127.0.0.1", 0), Model)
        server.requests = queue.Queue()
        server.ready = threading.Event()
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
        app = subprocess.Popen(["codex", "app-server", "--listen", "unix://"], cwd=root, env=env,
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
        client = unix_connect(str(alias.resolve(strict=True)), open_timeout=3, close_timeout=1)
        self.addCleanup(client.close)

        def receive(matches):
            end = time.monotonic() + 12
            while time.monotonic() < end:
                data = json.loads(client.recv(timeout=max(0, end - time.monotonic())))
                if matches(data):
                    return data
            self.fail("Codex event deadline exceeded")

        def rpc(number, method, **params):
            client.send(json.dumps(dict(id=number, method=method, params=params)))
            return receive(lambda event: event.get("id") == number)["result"]

        def watch():
            return subprocess.check_output([sys.executable, "-I", "-B", str(SCRIPTS / "watch_inbox.py"),
                                            "--root", str(root), "--recipient", "green", "--after-state", "--once", "--codex-active"],
                                           cwd=root, env=env, text=True, timeout=12)

        def mailbox(*args):
            return subprocess.check_output([sys.executable, "-B", str(SCRIPTS / "mailbox.py"), "--root", str(root), *args],
                                           cwd=root, env=env, input="PRIVATE_PAYLOAD", text=True, timeout=10)

        rpc(1, "initialize", clientInfo=dict(name="sams-test", version="1"), capabilities=dict(experimentalApi=True))
        client.send(json.dumps(dict(method="initialized", params={})))
        thread = rpc(2, "thread/start", cwd=str(root), sandbox="read-only", approvalPolicy="never")["thread"]["id"]
        env.update(CODEX_THREAD_ID=thread, MAILBOX_CODEX_THREAD_ID=thread)
        mailbox("init", "--participants", "blue", "green", "third")
        mailbox("take", "--self", "green")
        turn = rpc(3, "turn/start", threadId=thread, input=[dict(type="text", text="simulate build")])["turn"]["id"]
        server.requests.get(timeout=8)

        def publish(sender):
            mailbox("send", "--self", sender, "--to", "green", "--subject", "test")
            result = watch()
            self.assertIn("CODEX_STEER_ACCEPTED", result)
            self.assertNotIn("CODEX_QUEUE", result)

        publish("blue")
        server.ready.set()
        receive(lambda event: event.get("method") == "item/started"
                and event["params"]["item"]["type"] == "commandExecution")
        publish("third")
        inputs = server.requests.get(timeout=10)
        if not any(item["type"] == "function_call_output" for item in inputs):
            self.assertEqual(str(inputs).count("SAMS delivery"), 1)
            inputs = server.requests.get(timeout=10)
        self.assertIn("Process exited with code 0", str(inputs))
        self.assertEqual(str(inputs).count("SAMS delivery"), 2)
        self.assertNotIn("PRIVATE_PAYLOAD", str(inputs))
        completed = receive(lambda event: event.get("method") == "turn/completed")
        self.assertEqual(completed["params"]["turn"]["id"], turn)
        self.assertEqual(rpc(4, "thread/queue/list", threadId=thread)["data"], [])
        self.assertIn("NEW\t2", mailbox("check", "--self", "green"))
        self.assertIn("NEW\t0", mailbox("check", "--self", "green"))


if __name__ == "__main__":
    unittest.main()
