"""GitHub-hosted OpenCode server test with disposable sessions and a loopback model."""

import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import queue
import selectors
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from urllib import request, error, parse


if __package__:
    from . import adapter_upgrade
    from .hosted_runtime import hosted
else:
    import adapter_upgrade
    from hosted_runtime import hosted


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


class Model(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/build":
            return self.send_error(404)
        self.server.build_started.set()
        self.server.release.wait(10)
        self.send_response(200)
        self.end_headers()

    def do_POST(self):
        messages = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["messages"]
        self.server.calls.put(messages)
        self.server.release.wait(10)
        if "start build" in str(messages[-1].get("content")):
            self.server.release.clear()
            url = f"http://127.0.0.1:{self.server.server_port}/build"
            code = f"import urllib.request; urllib.request.urlopen('{url}', timeout=12); print('BUILD_FINISHED')"
            args = dict(command="nice -n 10 python3 -c " + shlex.quote(code), description="Simulate a build")
            tool = dict(name="shell", arguments=json.dumps(args))
            delta = dict(tool_calls=[dict(index=0, type="function", id="build", function=tool)])
            reason = "tool_calls"
        else:
            delta, reason = dict(content="done"), "stop"
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for change, finish in ((dict(role="assistant", **delta), None), ({}, reason)):
            event = dict(id="test", object="chat.completion.chunk", created=int(time.time()), model="demo",
                         choices=[dict(index=0, delta=change, finish_reason=finish)])
            self.wfile.write(f"data: {json.dumps(event)}\n\n".encode())
        self.wfile.write(b"data: [DONE]\n\n")


@unittest.skipUnless(hosted("opencode"), "requires isolated OpenCode job on GitHub Actions")
class OpenCodeDelivery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name).resolve()
        project = home / "project"
        project.mkdir()
        self.root = home / "shared folder"
        self.adapters = adapter_upgrade.install(self.root)
        self.env = dict(HOME=str(home), PATH=os.environ["PATH"], TERM="dumb", NO_COLOR="1", CI="1",
                        DO_NOT_TRACK="1", OPENCODE_DISABLE_AUTOUPDATE="1", OPENCODE_DISABLE_MODELS_FETCH="1",
                        OPENCODE_DISABLE_DEFAULT_PLUGINS="1")
        subprocess.run([sys.executable, "-B", str(SCRIPTS / "install_skill.py"), "--user"],
                       env=self.env, check=True, capture_output=True, timeout=5)
        self.project = project
        self.cli("init", "--participants", "blue", "green")
        self.cli("take", "--self", "green")
        server = ThreadingHTTPServer(("127.0.0.1", 0), Model)
        self.calls = server.calls = queue.Queue()
        self.release = server.release = threading.Event()
        self.build_started = server.build_started = threading.Event()
        self.release.set()
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        profile = home / ".config/opencode"
        profile.mkdir(parents=True)
        provider = dict(name="Sim", package="@opencode/ai/providers/openai-compatible",
                        settings=dict(baseURL=f"http://127.0.0.1:{server.server_port}/v1", apiKey="fake"),
                        models=dict(demo=dict(limit=dict(context=128000, output=1024))))
        cfg = dict(plugins=[str(self.adapters / "opencode")], model="local/demo", providers=dict(local=provider))
        (profile / "opencode.json").write_text(json.dumps(cfg))
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.port = sock.getsockname()[1]
        self.process = subprocess.Popen(["opencode", "serve", "--hostname", "127.0.0.1", "--port", str(self.port)],
                                        cwd=project, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.addCleanup(self.stop)
        with selectors.DefaultSelector() as selector:
            selector.register(self.process.stdout, selectors.EVENT_READ)
            output = b""
            while b"server password " not in output:
                self.assertTrue(selector.select(10), "OpenCode startup timeout")
                chunk = self.process.stdout.read1(8192)
                self.assertTrue(chunk, "OpenCode exited")
                output += chunk
            password = output.split(b"server password ")[1].split()[0]
        self.auth = base64.b64encode(b"opencode:" + password).decode()
        location = dict(directory=str(project))
        self.session = self.api("session", dict(location=location))["data"]["id"]
        self.other = self.api("session", dict(location=location))["data"]["id"]
        self.env["SAMS_SESSION_ID"] = self.session

    def stop(self):
        self.release.set()
        self.process.terminate()
        try:
            self.process.wait(4)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(4)
        self.process.stdout.close()

    def api(self, path, body=None, method=None):
        req = request.Request(f"http://127.0.0.1:{self.port}/api/{path}",
                              method=method,
                              data=json.dumps(body).encode() if body is not None else None,
                              headers={"Content-Type": "application/json", "Authorization": "Basic " + self.auth})
        with request.urlopen(req, timeout=8) as response:
            data = response.read()
        return json.loads(data) if data else None

    def cli(self, *args, root=None):
        root = root or self.root
        return subprocess.check_output([sys.executable, "-B", str(root / "scripts/mailbox.py"), *args],
                                       env=self.env, cwd=root, text=True, input="PRIVATE_PAYLOAD", timeout=5)

    def publish(self):
        return self.cli("send", "--self", "blue", "--to", "green", "--subject", "PRIVATE_SUBJECT").split("\t")[1]

    def command(self, session, name, text=None):
        if text is None:
            text = f"green {self.root}" if name == "sams-start" else ""
        self.api(f"session/{session}/command", dict(name=name, text=text))

    def watcher(self, root=None):
        return json.loads(self.cli("status", "--self", "green", "--watcher", root=root))

    def test_interactive_exit_releases_watcher(self):
        from .terminal_exit import hosted_exit
        for event in ("/exit", "Ctrl-C"):
            with self.subTest(event=event):
                hosted_exit(self, ["opencode", "--standalone"], self.project, event)

    def test_detach_keeps_shared_server_watcher_until_service_stops(self):
        from .terminal_exit import hosted_exit
        hosted_exit(self, ["opencode"], self.project, "/exit", shared_server=True)

    def test_control_c_detaches_from_the_shared_service(self):
        from .terminal_exit import hosted_exit
        hosted_exit(self, ["opencode"], self.project, "Ctrl-C", shared_server=True)

    def test_server_interrupt_releases_watcher(self):
        from .terminal_exit import assert_released
        self.command(self.session, "sams-start")
        status = self.watcher()
        self.process.send_signal(signal.SIGINT)
        self.process.wait(timeout=8)
        assert_released(self, self.watcher, [status["pid"]])

    def test_upgrade_active_folder(self):
        self.command(self.session, "sams-start")
        first = self.watcher()
        with self.assertRaises(error.HTTPError) as failure:
            self.command(self.other, "sams-upgrade", str(self.root))
        failure.exception.close()
        self.assertEqual(self.watcher(), first)
        self.command(self.session, "sams-upgrade", str(self.root))
        second = self.watcher()
        self.assertEqual(first["pid"], second["pid"])
        self.assertEqual(second["owner"], "match")
        self.assertEqual(len(list(self.root.glob(".sams-backup-*/old"))), 1)
        self.command(self.session, "sams-upgrade", str(self.root))
        self.assertEqual(self.watcher(), second)
        self.assertTrue(self.calls.empty())
        self.verify_notice(1, self.publish())

    def test_rollback_restores_monitoring_and_arrival_during_upgrade_is_delivered_once(self):
        sent = adapter_upgrade.interrupt_or_send(self.adapters)
        second = self.root.parent / "other folder"
        shutil.copytree(self.root, second, ignore=shutil.ignore_patterns("inboxes", "state"))
        self.cli("init", "--participants", "author", "green", root=second)
        original = (self.root / "docs/PLAYBOOK.md").read_bytes()
        self.command(self.session, "sams-start", f"green {second}")
        other = self.watcher(second)
        self.command(self.session, "sams-start")
        with self.assertRaises(error.HTTPError) as failure:
            self.command(self.session, "sams-upgrade", str(self.root))
        failure.exception.close()
        self.assertEqual(self.watcher()["owner"], "match")
        self.assertEqual((self.root / "docs/PLAYBOOK.md").read_bytes(), original)
        self.command(self.session, "sams-upgrade", str(self.root))
        self.verify_notice(1, sent.read_text())
        self.assertEqual(self.watcher(second), other)

    def test_discovers_setup_skill(self):
        self.api(f"session/{self.session}/synthetic", dict(text="Set up a SAMS conversation.", resume=True))
        messages = self.calls.get(timeout=8)
        self.assertIn("sams-setup", str(messages))
        self.assertNotIn("|OpenCode|`question`|", str(messages))
        skills = self.api("skill?" + parse.urlencode({"directory": self.project}))["data"]
        skill, = [item for item in skills if item["id"] == "sams-setup"]
        self.assertIn("Set up a SAMS conversation.", skill["description"])
        self.assertIn("|OpenCode|`question`|", skill["content"])
        self.assertEqual(self.watcher()["state"], "stopped")

    def test_stop_one_folder_keeps_the_other_watching(self):
        second = self.root.parent / "review folder"
        shutil.copytree(self.root, second, ignore=shutil.ignore_patterns("inboxes", "state"))
        self.cli("init", "--participants", "author", "green", root=second)
        self.command(self.session, "sams-start")
        first = self.watcher()
        self.command(self.session, "sams-start", f"green {second}")
        with self.assertRaises(error.HTTPError) as failure:
            self.command(self.session, "sams-stop", str(second))
        failure.exception.close()
        self.assertEqual(self.watcher(second)["state"], "running")
        self.command(self.session, "sams-stop-folder", str(second))
        self.assertEqual(self.watcher(second)["state"], "stopped")
        self.assertEqual(self.watcher(), first)
        for session, path in ((self.other, str(self.root)), (self.session, str(second)),
                              (self.session, str(second / "missing")), (self.session, "relative"), (self.session, "")):
            with self.assertRaises(error.HTTPError) as failure:
                self.command(session, "sams-stop-folder", path)
            failure.exception.close()
            self.assertEqual(self.watcher(), first)
        self.verify_notice(1, self.publish())
        self.command(self.session, "sams-start", f"green {second}")
        self.command(self.session, "sams-stop")
        self.assertEqual(self.watcher()["state"], "stopped")
        self.assertEqual(self.watcher(second)["state"], "stopped")

    def verify_notice(self, count, key, *, after_build=False):
        messages = self.calls.get(timeout=8)
        if after_build:
            self.assertEqual(messages[-2]["role"], "tool")
            self.assertIn("BUILD_FINISHED", str(messages[-2]))
        self.assertEqual(str(messages).count("SAMS delivery"), count)
        self.assertIn("No new permission", str(messages))
        self.assertIn("existing owner approval", str(messages))
        self.assertIn("owner brief", str(messages))
        self.assertNotIn("PRIVATE_", str(messages))
        check = messages[-1]["content"].splitlines()[-1]
        self.assertTrue(check.startswith("python3 "), check)
        self.assertIn("check --self green --read --if-watcher", check)
        command = shlex.split(check)
        result = subprocess.check_output(command, cwd=self.root, env=self.env, text=True, timeout=5)
        self.assertIn(key, result)
        self.assertIn("Message #", result)
        self.assertIn("NEW\t0", self.cli("check", "--self", "green"))
        return command

    def stale(self, command):
        result = subprocess.run(command, cwd=self.root, env=self.env, capture_output=True, text=True, timeout=5)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("PRIVATE_", result.stdout + result.stderr)

    def test_arrival_during_shell_reaches_first_model_call_after_tool(self):
        self.command(self.session, "sams-start")
        path = f"session/{self.session}"
        self.api(path + "/synthetic", dict(text="start build", resume=True))
        self.assertIn("start build", str(self.calls.get(timeout=8)[-1]))
        self.assertTrue(self.build_started.wait(8))
        mid = self.publish()
        with self.assertRaises(queue.Empty):
            self.calls.get(timeout=2.5)
        item, = self.api(path + "/inbox")["data"]
        self.assertEqual(item["delivery"], "steer")
        self.release.set()
        self.verify_notice(1, mid, after_build=True)
        self.command(self.session, "sams-stop")

    def test_idle_active_and_stop(self):
        child = self.api("session", dict(parentID=self.session))["data"]["id"]
        with self.assertRaises(error.HTTPError) as failure:
            self.command(child, "sams-start")
        failure.exception.close()
        self.assertEqual(self.watcher()["state"], "stopped")
        self.command(self.session, "sams-start")
        watcher = self.watcher()
        self.assertEqual(watcher["mode"], "opencode")
        self.assertEqual(watcher["owner"], "match")
        with self.assertRaises(error.HTTPError) as failure:
            self.command(self.other, "sams-start")
        failure.exception.close()
        self.command(self.other, "sams-stop")
        self.assertEqual(self.watcher(), watcher)
        with self.assertRaises(queue.Empty):
            self.calls.get(timeout=2.5)
        self.verify_notice(1, self.publish())
        self.release.clear()
        path = f"session/{self.session}"
        self.api(path + "/synthetic", dict(text="busy work", resume=True))
        self.assertIn("busy work", str(self.calls.get(timeout=8)[-1]))
        second = self.publish()
        time.sleep(2.5)
        item, = self.api(path + "/inbox")["data"]
        self.assertEqual(item["delivery"], "steer")
        self.assertEqual(item["sessionID"], self.session)
        self.assertIn("SAMS delivery", item["payload"]["text"])
        self.assertNotIn("PRIVATE_", str(item))
        self.release.set()
        previous = self.verify_notice(2, second)
        self.command(self.session, "sams-stop")
        self.assertEqual(self.watcher()["state"], "stopped")
        third = self.publish()
        self.stale(previous)
        with self.assertRaises(queue.Empty):
            self.calls.get(timeout=2.5)
        self.command(self.session, "sams-start")
        self.stale(previous)
        self.verify_notice(3, third)
        self.api(path, method="DELETE")
        with self.assertRaises(queue.Empty):
            self.calls.get(timeout=1)
        self.assertEqual(self.watcher()["state"], "stopped")


if __name__ == "__main__":
    unittest.main()
