"""GitHub-hosted Pi integration test using a disposable RPC session and a local model simulator."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest


if __package__:
    from . import adapter_upgrade
    from .hosted_runtime import hosted
else:
    import adapter_upgrade
    from hosted_runtime import hosted


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


class Model(BaseHTTPRequestHandler):
    def do_POST(self):
        messages = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["messages"]
        self.server.requests.put(messages)
        if "simulate build" in str(messages[-1].get("content")):
            tool = dict(name="bash", arguments=json.dumps(dict(command="nice -n 10 sleep 4")))
            delta = dict(tool_calls=[dict(index=0, type="function", id="build", function=tool)])
            reason = "tool_calls"
        else:
            delta, reason = dict(content="done"), "stop"
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for change, finish in ((dict(role="assistant", **delta), None), ({}, reason)):
            event = dict(id="test", object="chat.completion.chunk", model="mock",
                         choices=[dict(index=0, delta=change, finish_reason=finish)])
            self.wfile.write(f"data: {json.dumps(event)}\n\n".encode())
        self.wfile.write(b"data: [DONE]\n\n")


@unittest.skipUnless(hosted("pi"), "requires isolated Pi job on GitHub Actions")
class PiDelivery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name).resolve()
        project = home / "project"
        project.mkdir()
        self.root = home / "shared folder"
        self.adapters = adapter_upgrade.install(self.root)
        self.env = dict(HOME=str(home), PATH=os.environ["PATH"], PI_OFFLINE="1", SAMS_TEST_PRIVATE="do not forward")
        subprocess.run([sys.executable, "-B", str(SCRIPTS / "install_skill.py"), "--user"],
                       env=self.env, check=True, capture_output=True, timeout=5)
        self.cli("init", "--participants", "blue", "green")
        self.cli("take", "--self", "green")
        server = ThreadingHTTPServer(("127.0.0.1", 0), Model)
        self.calls = server.requests = queue.Queue()
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        profile = home / ".pi/agent"
        profile.mkdir(parents=True)
        provider = dict(api="openai-completions", apiKey="dummy", models=[dict(id="mock")],
                        baseUrl=f"http://127.0.0.1:{server.server_port}/v1")
        (profile / "models.json").write_text(json.dumps(dict(providers=dict(local=provider))))
        self.pi = subprocess.Popen(["pi", "--mode", "rpc", "--offline", "--no-session", "--no-extensions",
                                    "--no-approve", "--no-mcp", "--no-context-files", "--tools", "bash",
                                    "--model", "local/mock", "-e", str(self.adapters / "pi/index.ts")],
                                   cwd=project, env=self.env, stdout=subprocess.PIPE, stdin=subprocess.PIPE, text=True)
        self.addCleanup(self.stop)
        self.events = queue.Queue()

        def read():
            for line in self.pi.stdout:
                self.events.put(json.loads(line))
            self.events.put(None)

        self.reader = threading.Thread(target=read, daemon=True)
        self.reader.start()
        self.start = f"/sams-start green {self.root}"

    def stop(self):
        self.pi.stdin.close()
        try:
            self.pi.wait(4)
        except subprocess.TimeoutExpired:
            self.pi.kill()
            self.pi.wait(4)
        self.reader.join(1)
        self.pi.stdout.close()

    def cli(self, *args, root=None):
        root = root or self.root
        return subprocess.check_output([sys.executable, "-B", str(SCRIPTS / "mailbox.py"), "--root", str(root), *args],
                                       env=self.env, cwd=root, text=True, input="PRIVATE_PAYLOAD", timeout=5)

    def publish(self):
        return self.cli("send", "--self", "blue", "--to", "green", "--subject", "PRIVATE_SUBJECT").split("\t")[1]

    def rpc(self, command, **params):
        self.pi.stdin.write(json.dumps(dict(type=command, **params)) + "\n")
        self.pi.stdin.flush()

    def event(self, kind, timeout=10, **fields):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            item = self.events.get(timeout=max(0, end - time.monotonic()))
            self.assertIsNotNone(item, "Pi exited")
            self.assertNotEqual(item["type"], "extension_error", item)
            self.assertIsNot(item.get("success"), False, item)
            if item["type"] == kind and fields.items() <= item.items():
                return item
        self.fail(f"No {kind} event")

    def command(self, prompt, expected):
        self.rpc("prompt", message=prompt)
        notice = self.event("extension_ui_request", method="notify")
        self.assertIn(expected, notice["message"])

    def watcher(self, root=None):
        return json.loads(self.cli("status", "--self", "green", "--watcher", root=root))

    def test_interactive_exit_releases_watcher(self):
        from .terminal_exit import hosted_exit
        command = ["pi", *self.pi.args[3:]]
        for event in ("/quit", "Ctrl-C", "Ctrl-D"):
            with self.subTest(event=event):
                hosted_exit(self, command, self.root.parent / "project", event)

    def test_rpc_disconnect_releases_watcher(self):
        from .terminal_exit import assert_released
        self.command(self.start, "SAMS ready")
        status = self.watcher()
        self.pi.stdin.close()
        self.assertEqual(self.pi.wait(timeout=8), 0)
        assert_released(self, self.watcher, [status["pid"]])

    def test_upgrade_active_folder(self):
        upgrade = f"/sams-upgrade {self.root}"
        self.command(upgrade, "No SAMS watcher")
        self.command(self.start, "SAMS ready")
        first = self.watcher()
        self.command(upgrade, "UPGRADED")
        self.command("/sams-status", "SAMS ready")
        second = self.watcher()
        self.assertEqual(first["pid"], second["pid"])
        self.assertEqual(second["mode"], "pi")
        self.assertEqual(len(list(self.root.glob(".sams-backup-*/old"))), 1)
        self.command(upgrade, "CURRENT")
        self.assertEqual(self.watcher(), second)
        self.assertTrue(self.calls.empty())
        mid = self.publish()
        self.verify_notice(1)
        self.assertIn(mid, self.cli("check", "--self", "green"))
        self.assertIn("NEW\t0", self.cli("check", "--self", "green"))

    def test_rollback_restores_monitoring_and_arrival_during_upgrade_is_delivered_once(self):
        sent = adapter_upgrade.interrupt_or_send(self.adapters)
        second = self.root.parent / "other folder"
        shutil.copytree(self.root, second, ignore=shutil.ignore_patterns("inboxes", "state"))
        self.cli("init", "--participants", "author", "green", root=second)
        original = (self.root / "docs/PLAYBOOK.md").read_bytes()
        self.command(f"/sams-start green {second}", "SAMS ready")
        other = self.watcher(second)
        self.command(self.start, "SAMS ready")
        self.command(f"/sams-upgrade {self.root}", "ROLLED_BACK")
        self.assertEqual(self.watcher()["mode"], "pi")
        self.assertEqual((self.root / "docs/PLAYBOOK.md").read_bytes(), original)
        self.command(f"/sams-upgrade {self.root}", "UPGRADED")
        self.verify_notice(1)
        self.assertIn(sent.read_text(), self.cli("check", "--self", "green"))
        self.assertIn("NEW\t0", self.cli("check", "--self", "green"))
        self.assertEqual(self.watcher(second), other)

    def test_discovers_setup_skill(self):
        self.rpc("get_commands")
        commands = self.event("response", command="get_commands")["data"]["commands"]
        skill, = [item for item in commands if item["name"] == "skill:sams-setup"]
        self.assertIn("Set up a SAMS conversation.", skill["description"])
        self.rpc("prompt", message="Set up a SAMS conversation.")
        initial = self.calls.get(timeout=10)
        self.assertIn("sams-setup", str(initial))
        self.assertNotIn("|Pi|chat|", str(initial))
        self.event("agent_end")
        self.rpc("prompt", message="/skill:sams-setup Set up a SAMS conversation.")
        messages = self.calls.get(timeout=10)
        self.assertIn("|Pi|chat|", str(messages))
        self.assertEqual(self.watcher()["state"], "stopped")

    def test_stop_one_folder_keeps_the_other_watching(self):
        second = self.root.parent / "review folder"
        shutil.copytree(self.root, second, ignore=shutil.ignore_patterns("inboxes", "state"))
        self.cli("init", "--participants", "author", "green", root=second)
        self.command(self.start, "SAMS ready")
        first = self.watcher()
        self.command(f"/sams-start green {second}/missing", "Cannot resolve")
        self.command(f"/sams-start green {second}", "SAMS ready")
        self.command(f"/sams-stop {second}", "/sams-stop-folder")
        self.assertEqual(self.watcher(second)["state"], "running")
        self.command(f"/sams-stop-folder {second}", "SAMS stopped")
        self.assertEqual(self.watcher(second)["state"], "stopped")
        self.assertEqual(self.watcher(), first)
        self.command(f"/sams-stop-folder {second}", "No SAMS watcher")
        self.command("/sams-stop-folder relative", "absolute")
        self.command("/sams-stop-folder", "absolute")
        self.command(f"/sams-stop-folder {second}/missing", "Cannot resolve")
        self.assertEqual(self.watcher(), first)
        key = self.publish()
        self.verify_notice(1)
        self.assertIn(key, self.cli("check", "--self", "green"))
        self.command(f"/sams-start green {second}", "SAMS ready")
        self.command("/sams-stop", "SAMS stopped")
        self.assertEqual(self.watcher()["state"], "stopped")
        self.assertEqual(self.watcher(second)["state"], "stopped")

    def verify_notice(self, count):
        messages = self.calls.get(timeout=10)
        self.assertEqual(str(messages).count("SAMS delivery"), count)
        self.assertIn("No new permission", str(messages))
        self.assertIn("existing owner approval", str(messages))
        self.assertIn("owner brief", str(messages))
        self.assertEqual(str(messages).count(r"\npython3 "), count)
        self.assertIn("check --self green --read", str(messages))
        self.assertIn("--describe", str(messages))
        self.assertRegex(str(messages), r"--if-watcher [0-9a-f]{32}")
        self.assertNotIn("PRIVATE_", str(messages))
        self.event("agent_end")
        return messages

    def test_idle_active_and_session_switch(self):
        self.command(self.start, "SAMS ready")
        watcher = self.watcher()
        self.assertEqual(watcher["mode"], "pi")
        self.command(self.start, "already")
        self.assertEqual(self.watcher(), watcher)
        first = self.publish()
        self.verify_notice(1)
        self.assertIn(first, self.cli("check", "--self", "green"))
        self.assertIn("NEW\t0", self.cli("check", "--self", "green"))
        with self.assertRaises(queue.Empty):
            self.calls.get(timeout=2.5)
        self.rpc("prompt", message="simulate build")
        self.calls.get(timeout=8)
        self.event("tool_execution_start", toolName="bash")
        second = self.publish()
        messages = self.verify_notice(2)
        self.assertTrue(any(message["role"] == "tool" for message in messages))
        self.assertIn(second, self.cli("check", "--self", "green"))
        self.assertIn("NEW\t0", self.cli("check", "--self", "green"))
        self.command("/sams-stop", "SAMS stopped")
        self.assertEqual(self.watcher()["state"], "stopped")
        self.publish()
        with self.assertRaises(queue.Empty):
            self.calls.get(timeout=2.5)
        self.command(self.start, "SAMS ready")
        self.verify_notice(1)
        self.rpc("new_session")
        self.event("response", command="new_session")
        self.assertEqual(self.watcher()["state"], "stopped")
        self.command("/sams-status", "SAMS stopped")

    def test_stop_revokes_a_steer_queued_during_a_tool(self):
        self.command(self.start, "SAMS ready")
        self.rpc("prompt", message="simulate build")
        self.calls.get(timeout=8)
        self.event("tool_execution_start", toolName="bash")
        mid = self.publish()
        with self.assertRaises(queue.Empty):
            self.calls.get(timeout=2.3)
        self.command("/sams-status", "SAMS waiting")
        self.command("/sams-stop", "SAMS stopped")
        messages = self.calls.get(timeout=8)
        self.assertNotIn("SAMS delivery", str(messages))
        self.event("agent_end")
        self.assertIn(mid, self.cli("check", "--self", "green"))

    def test_isolated_watcher_cannot_see_profile_secrets_and_lost_heartbeats_stop_it(self):
        watcher = self.root / "scripts/watch_inbox.py"
        watcher.write_text('''import os, time
assert "SAMS_TEST_PRIVATE" not in os.environ
assert os.environ["SAMS_SESSION_ID"]
print('{"event":"ready","generation":"0123456789abcdef0123456789abcdef"}', flush=True)
time.sleep(25)
''')
        self.command(self.start, "SAMS ready")
        notice = self.event("extension_ui_request", timeout=18, method="notify")
        self.assertIn("missing watcher", notice["message"])
        self.command("/sams-status", "SAMS stopped")
        self.assertTrue(self.calls.empty())


if __name__ == "__main__":
    unittest.main()
