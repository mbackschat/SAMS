"""Opt-in Codex integration check using a real daemon and a local Responses simulator."""

import json
import os
from pathlib import Path
import queue
import re
import runpy
import select
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


def expected_request(requests, timeout, phase, log=None):
    """Retain the last supervision events on a missed deadline before the fixture deletes the log."""
    try:
        return requests.get(timeout=timeout)
    except queue.Empty as error:
        evidence = ""
        if log is not None:
            evidence = log.read_text()[-1500:].replace("\n", " | ") if log.is_file() else "missing supervisor log"
        raise AssertionError(f"No simulator request during {phase} within {timeout}s. {evidence}") from error


class DeliveryEvidence(unittest.TestCase):
    def test_deadline_preserves_the_supervisor_result_before_profile_cleanup(self):
        requests = queue.Queue()
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "supervisor.log"
            log.write_text("Restarting failed idle watcher\nCODEX_QUEUE_RETURNED_OK\n")
            with self.assertRaisesRegex(AssertionError, "stall recovery.*CODEX_QUEUE_RETURNED_OK"):
                expected_request(requests, 0, "stall recovery", log)
            with self.assertRaisesRegex(AssertionError, "initial turn"):
                expected_request(requests, 0, "initial turn")
            requests.put(["one"])
            self.assertEqual(expected_request(requests, 0, "stall recovery", log), ["one"])


class Model(BaseHTTPRequestHandler):
    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        # A TUI may request a title separately. It must never consume a scripted tool call.
        if getattr(self.server, "terminal", False) and not any(
                tool.get("name") == "exec_command" for tool in request.get("tools", [])):
            self.send_error(400)
            return
        self.server.requests.put(request["input"])
        self.server.ready.wait(timeout=40)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()

        def event(kind, **fields):
            data = json.dumps(dict(type=kind, **fields))
            self.wfile.write(f"event: {kind}\ndata: {data}\n\n".encode())

        event("response.created", response={"id": "resp1"})
        if hasattr(self.server, "steps"):
            # Test code supplies a command only after checking the preceding
            # result. Never execute arbitrary text returned by a watcher.
            step = self.server.steps.get(timeout=20)
        elif self.server.build_seconds and not any(item["type"] == "function_call_output" for item in request["input"]):
            command = getattr(self.server, "command", f"nice -n 10 sleep {self.server.build_seconds}")
            step = ("build", dict(cmd=command, login=False, yield_time_ms=30000))
        else:
            step = None
        if step:
            key, args = step
            item = dict(type="function_call", name="exec_command", call_id=key, arguments=json.dumps(args))
        else:
            item = dict(type="message", role="assistant", id="msg1", content=[dict(type="output_text", text="done")])
        event("response.output_item.done", item=item)
        event("response.completed", response=dict(id="resp1", usage=dict(input_tokens=2, output_tokens=1, total_tokens=3)))


@unittest.skipUnless(os.environ.get("SAMS_TEST_CODEX") == "1", "requires local Codex opt-in")
class BusyTurn(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Exercise a real offline plugin installation. Do not rely on the developer's
        # Python packages or read any CLI settings from the developer's profile.
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        profile = root / ".codex"
        profile.mkdir()
        market = root / "sams"
        for folder in (".agents/plugins", "plugins/sams"):
            shutil.copytree(SCRIPTS.parent / folder, market / folder, ignore=shutil.ignore_patterns("__pycache__"))
        env = dict(PATH=os.environ["PATH"], HOME=str(root), CODEX_HOME=str(profile),
                   GIT_CONFIG_NOSYSTEM="1", GIT_ALLOW_PROTOCOL="file", GIT_TERMINAL_PROMPT="0",
                   HTTPS_PROXY="http://127.0.0.1:1", HTTP_PROXY="http://127.0.0.1:1")
        for step in (["marketplace", "add", str(market)], ["add", "sams@sams"]):
            subprocess.run(["codex", "plugin", *step], cwd=root, env=env, stdout=subprocess.DEVNULL,
                           check=True, timeout=30)
        cls.plugin, = (profile / "plugins/cache/sams/sams").iterdir()
        with patch.dict(os.environ, env, clear=True):
            api = runpy.run_path(str(SCRIPTS / "codex_client.py"))["websocket_api"]()
        cls.unix_connect = staticmethod(api[0])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir="/private/tmp" if sys.platform == "darwin" else None)
        self.addCleanup(tmp.cleanup)
        self.root = root = Path(tmp.name).resolve()
        home = root / ".codex"
        home.mkdir()
        self.installed = home / "plugins/cache/sams/sams" / self.plugin.name
        shutil.copytree(self.plugin, self.installed)
        (root / "docs").mkdir()
        (root / "docs/COMMUNICATION.md").touch()
        self.env = dict(PATH=os.environ["PATH"], HOME=str(root), CODEX_HOME=str(home), GIT_ALLOW_PROTOCOL="file",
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
[features]
plugins = false
remote_plugin = false
[model_providers.simulator]
name = "simulator"
base_url = "http://127.0.0.1:{server.server_port}/v1"
wire_api = "responses"
''')
        self.app = app = subprocess.Popen(["codex", "app-server", "--listen", "unix://"], cwd=root, env=self.env,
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
        self.client = self.unix_connect(str(alias.resolve(strict=True)), open_timeout=3, close_timeout=1, legacy=True)
        self.addCleanup(self.client.close)
        self.pending = []
        self.rpc(1, "initialize", clientInfo=dict(name="sams-test", version="1"), capabilities=dict(experimentalApi=True))
        self.client.send(json.dumps(dict(method="initialized", params={})))
        # Codex 0.179.0 left a plugin clone writing into a profile during teardown.
        features = self.rpc(10, "experimentalFeature/list", limit=500)["data"]
        self.assertIs({item["name"]: item["enabled"] for item in features}.get("plugins"), False)
        started = self.rpc(2, "thread/start", cwd=str(root), sandbox="read-only", approvalPolicy="never")
        self.thread = started["thread"]["id"]
        self.env.update(CODEX_THREAD_ID=self.thread, MAILBOX_CODEX_THREAD_ID=self.thread)
        self.mailbox("init", "--participants", "blue", "green", "third")
        self.mailbox("take", "--self", "green")
        self.turn = self.rpc(3, "turn/start", threadId=self.thread, input=[dict(type="text", text="simulate build")])["turn"]["id"]
        expected_request(server.requests, 8, "initial turn")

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

    def test_foreground_startup_distinguishes_codex_sandboxes_without_approval(self):
        # A watcher launched separately can write even while the next tool call cannot.
        folder = self.root / "shared review"
        (folder / "docs").mkdir(parents=True)
        (folder / "docs/COMMUNICATION.md").touch()
        mailbox = [sys.executable, "-IB", str(SCRIPTS / "mailbox.py"), "--root", str(folder)]
        subprocess.check_output([*mailbox, "init", "--participants", "blue", "green"], env=self.env)
        self.server.command = shlex.join([*mailbox, "status", "--self", "green", "--watcher", "--check-access"])

        def result():
            items = expected_request(self.server.requests, 12, "foreground startup check")
            output, = [item["output"] for item in items if item["type"] == "function_call_output"]
            return output

        before = (folder / "state/green.json").read_bytes()
        command = [sys.executable, "-IB", SCRIPTS / "codex_watch.py", "session",
                   "--root", folder, "--self", "green", "--queue-only"]
        with subprocess.Popen(command, env=self.env, stdout=subprocess.PIPE) as watcher:
            try:
                self.assertTrue(select.select([watcher.stdout], [], [], 10)[0], "watcher startup timed out")
                self.assertIn(b"MONITORING", watcher.stdout.readline())
                self.server.ready.set()
                denied = result()
                self.assertIn("FAIL\tSAMS_FOLDER", denied)
                self.assertIn("--add-dir", denied)
                self.assertEqual(self.completed_turn(), self.turn)
            finally:
                watcher.terminate()
                watcher.wait(timeout=6)
        started = self.rpc(20, "thread/start", cwd=str(self.root), sandbox="workspace-write", approvalPolicy="never")
        turn = self.rpc(21, "turn/start", threadId=started["thread"]["id"],
                        input=[dict(type="text", text="verify normal foreground access")])
        expected_request(self.server.requests, 8, "new foreground session")
        self.assertIn('"stateWrite": "ok"', result())
        self.assertEqual(self.completed_turn(), turn["turn"]["id"])
        self.assertEqual((folder / "state/green.json").read_bytes(), before)

    def test_workspace_session_handoff_keeps_two_idle_notices_checkable(self):
        # A guard launched by the sandbox can receive a different queue result
        # from a guard launched by the test runner (M18).
        self.server.build_seconds = 0
        self.server.ready.set()
        self.assertEqual(self.completed_turn(), self.turn)
        folder = self.root / "shared review"
        (folder / "docs").mkdir(parents=True)
        (folder / "docs/COMMUNICATION.md").touch()
        scripts = folder / "scripts"
        shutil.copytree(SCRIPTS, scripts, ignore=shutil.ignore_patterns("__pycache__"))
        mailbox = [sys.executable, "-IB", str(scripts / "mailbox.py"), "--root", str(folder)]
        log = folder / "guard.log"
        self.server.steps = queue.Queue()
        self.addCleanup(self.server.steps.put, None)

        def cli(*args):
            return subprocess.check_output([*mailbox, *args], input="PRIVATE_PAYLOAD", cwd=folder,
                                           text=True, env=self.env, timeout=10)

        def tool(key, command, *, managed=False):
            step = dict(cmd=command, login=False, yield_time_ms=30000)
            if managed:
                step.update(tty=True, yield_time_ms=3500)
            self.server.steps.put((key, step))
            inputs = expected_request(self.server.requests, 15, key, log)
            output, = [item["output"] for item in inputs if item.get("type") == "function_call_output"
                       and item.get("call_id") == key]
            return output

        cli("init", "--participants", "blue", "green")
        watch = [sys.executable, "-IB", str(scripts / "codex_watch.py"), "session",
                 "--root", str(folder), "--self", "green", "--queue-only"]
        with subprocess.Popen(watch, cwd=folder, env=self.env, stdout=subprocess.PIPE) as old:
            try:
                self.assertTrue(select.select([old.stdout], [], [], 10)[0])
                self.assertIn(b"MONITORING", old.stdout.readline())
                target = self.rpc(28, "thread/start", cwd=str(folder), sandbox="workspace-write",
                                  approvalPolicy="never")["thread"]["id"]
                self.assertNotEqual(target, self.thread)
                self.env.update(CODEX_THREAD_ID=target, MAILBOX_CODEX_THREAD_ID=target)
                self.rpc(40, "turn/start", threadId=target, input=[dict(type="text", text="transfer monitoring")])
                expected_request(self.server.requests, 10, "authorized handoff")
                probe = tool("startup", shlex.join([*mailbox, "status", "--self", "green", "--watcher", "--check-access"]))
                info = json.loads(probe.splitlines()[-1])
                self.assertEqual(info["owner"], "different")
                checks = [f'test "${key}" = {shlex.quote(self.env[key])}'
                          for key in ("HOME", "CODEX_HOME", "CODEX_THREAD_ID")]
                launch = shlex.join([*watch, "--handoff", info["handoff"]])
                output = tool("handoff", " && ".join([*checks, f"exec {launch} > guard.log 2>&1"]), managed=True)
                self.server.steps.put(None)
                self.completed_turn()
                self.assertTrue(log.is_file(), output)
                self.assertEqual(old.wait(timeout=8), 0, log.read_text())
                self.assertIn(b"HANDOFF", old.stdout.read())
            finally:
                if old.poll() is None:
                    old.terminate()
                    old.wait(timeout=6)

        self.assertIn("MONITORING", log.read_text())
        status = json.loads(cli("status", "--self", "green", "--watcher", "--check-access"))
        self.assertEqual((status["owner"], status["stateWrite"]), ("match", "ok"))
        for i in range(2):
            mid = cli("send", "--self", "blue", "--to", "green", "--subject", f"after handoff {i}").split()[1]
            inputs = expected_request(self.server.requests, 20, "after handoff", log)
            notices = [part["text"] for item in inputs if item.get("role") == "user"
                       for part in item["content"] if "SAMS delivery" in part.get("text", "")]
            self.assertEqual(len(notices), i + 1)
            self.assertNotIn("PRIVATE_PAYLOAD", notices[-1])
            self.assertEqual(json.loads(cli("status", "--self", "green", "--watcher"))["state"],
                             "running", log.read_text())
            check = shlex.split(notices[-1].splitlines()[-1])
            self.assertEqual(check[:-1], ["python3", *mailbox[2:], "check", "--self", "green",
                                          "--describe", "--read", "--if-watcher"])
            self.assertRegex(check[-1], r"^[0-9a-f]{32}\.[0-9a-f]{16}$")
            intake = tool(f"intake{i}", shlex.join(check))
            self.assertIn(f"CHANGE\tNEW\tblue\t{mid}\t", intake)
            self.assertIn("FULL", intake)
            self.assertIn("PRIVATE_PAYLOAD", intake)
            result = tool(f"reply{i}", "printf 'PONG\\n' | " + shlex.join(
                ["python3", "scripts/mailbox.py", "reply", "--self", "green", mid, "--complete"]))
            self.assertIn("SENT\t", result)
            self.assertIn("MARKED\t" + mid, result)
            self.server.steps.put(None)
            completed = self.completed_turn()
            turns = self.rpc(41 + i, "thread/turns/list", threadId=target, itemsView="notLoaded")["data"]
            self.assertIn(completed, [turn["id"] for turn in turns])
            reply = cli("check", "--self", "blue", "--read")
            self.assertIn("NEW\t1", reply)
            self.assertIn(f"In reply to: `{mid}`", reply)
            self.assertIn("PONG", reply)
            self.assertIn("NEW\t0\nPENDING\t0", cli("check", "--self", "green"))
            after = json.loads(cli("status", "--self", "green", "--watcher"))
            self.assertEqual(after["sessionGuard"], status["sessionGuard"])
            self.assertEqual(after["wakeEvidence"]["stage"], "verified")
        with self.assertRaises(queue.Empty):
            self.server.requests.get(timeout=2.5)

    def watch(self, *delivery):
        return subprocess.check_output(["python3", "-I", "-B", str(SCRIPTS / "watch_inbox.py"),
                                        "--root", str(self.root), "--recipient", "green", "--after-state", "--once", *delivery],
                                       cwd=self.root, env=self.env, text=True, timeout=12)

    def mailbox(self, *args, body="PRIVATE_PAYLOAD"):
        return subprocess.check_output(["python3", "-B", str(SCRIPTS / "mailbox.py"), "--root", str(self.root), *args],
                                       cwd=self.root, env=self.env, input=body, text=True, timeout=10)

    def start_build(self):
        self.server.ready.set()
        self.receive(lambda event: event.get("method") == "item/started"
                     and event["params"]["item"]["type"] == "commandExecution")

    def login_watcher(self, *options):
        self.server.build_seconds = 0
        self.server.ready.set()
        self.assertEqual(self.completed_turn(), self.turn)

        def manage(action, *args):
            return subprocess.check_output([sys.executable, "-I", "-B", str(SCRIPTS / "codex_watch.py"),
                                            action, "--root", str(self.root), "--self", "green", *args],
                                           cwd=self.root, env=self.env, text=True, timeout=30)

        try:
            output = manage("start", *options)
        except subprocess.CalledProcessError:
            for path in (self.root / ".local/state/sams").glob("*.log"):
                print(path.read_text()[-1000:], file=sys.stderr)
            raise
        self.addCleanup(manage, "stop")
        self.assertIn('"supervised": true', output)
        return Path(output.split(" log ", 1)[1].strip())

    def supervised_folder(self):
        from tests.test_setup_command import SOURCE, software
        self.server.build_seconds = 0
        self.server.ready.set()
        self.assertEqual(self.completed_turn(), self.turn)
        tmp = tempfile.TemporaryDirectory(dir="/private/tmp")
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name).resolve()
        env = dict(self.env, HOME=str(home))
        folder = home / "shared review"
        market = Path(env["CODEX_HOME"]) / ".tmp/marketplaces/sams"
        files = software.checkout(SOURCE)
        for name, data in files.items():
            path = market / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        skill = self.installed / "skills/sams-setup/scripts"
        (skill / "software.json").write_text(json.dumps([dict(commit="a" * 40, sha256=software.digest(files))]))
        setup = ["python3", "-ISB", skill / "setup.py"]
        mailbox = ["python3", "-IB", folder / "scripts/mailbox.py"]

        def run(*command, body=""):
            result = subprocess.run(command, env=env, input=body, text=True, cwd=home, capture_output=True, timeout=30)
            if result.returncode:
                logs = [p.read_text()[-800:] for p in (home / ".local/state/sams").glob("*.log")]
                self.fail((result.returncode, result.stdout, result.stderr, logs))
            return result.stdout

        run(*setup, "create", folder, "green", "blue", "--monitor", "off")
        start = [*setup, "start", folder, "green", "--macos", "--preview-bytes", "2048"]
        stop = ["python3", "-ISB", SCRIPTS / "codex_watch.py", "stop", "--root", folder, "--self", "green"]
        self.addCleanup(subprocess.run, stop, env=env, cwd=home, capture_output=True, timeout=15)
        return env, folder, setup, mailbox, start, run

    @unittest.skipUnless(sys.platform == "darwin" and os.environ.get("SAMS_TEST_LAUNCHD") == "1",
                         "requires a disposable macOS login job")
    def test_recover_an_inactive_login_registration_without_a_checkout(self):
        env, folder, setup, mailbox, start, run = self.supervised_folder()
        info = json.loads(run(*start).split("MONITORING\t")[1])
        self.assertEqual(info["owner"], "match")
        # Simulate the scanner exiting on a pause while the foreground job is gone.
        marker = folder / "state/green/paused.json"
        marker.write_text("{}")
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            try:
                os.kill(info["supervisorPid"], 0)
            except ProcessLookupError:
                break
            time.sleep(.1)
        else:
            self.fail("Supervisor did not exit")
        cache, = (Path(env["HOME"]) / ".local/state/sams/watchers").glob("*/codex_watch.py")
        cache.write_bytes(b"raise SystemExit('unexpected cache import')")
        log, = (Path(env["HOME"]) / ".local/state/sams").glob("*.log")
        query = ["/bin/launchctl", "print", f"gui/{os.getuid()}/{log.stem}"]
        details = subprocess.check_output(query, text=True, timeout=10)
        lifecycle = [s for s in details.splitlines() if s.lstrip().startswith(("arguments = ", "state = ", "pid = "))]
        try:
            result = run(*setup, "recover", folder, "green", "--macos")
        except AssertionError as fault:
            self.fail((str(fault), lifecycle))
        self.assertIn("UNLOADED", result)
        self.assertEqual(cache.read_bytes(), b"raise SystemExit('unexpected cache import')")
        self.assertEqual(marker.read_text(), "{}")
        self.assertNotEqual(subprocess.run(query, capture_output=True, timeout=10).returncode, 0)

    @unittest.skipUnless(sys.platform == "darwin" and os.environ.get("SAMS_TEST_LAUNCHD") == "1",
                         "requires a disposable macOS login job")
    def test_denied_foreground_rearm_never_takes_or_replaces_a_healthy_login_job(self):
        _, folder, _, mailbox, start, run = self.supervised_folder()
        original = json.loads(run(*start).split("MONITORING\t")[-1])
        records = [folder / "state/green.json", folder / "state/green/watcher.json"]
        before = [p.read_bytes() for p in records]
        # The daemon's first thread is read-only. The login job runs in its own approved context.
        self.server.build_seconds = 5
        self.server.command = shlex.join(map(str, [*mailbox, "start", "--self", "green"]))
        turn = self.rpc(55, "turn/start", threadId=self.thread, input=[dict(type="text", text="re-arm")])
        expected_request(self.server.requests, 8, "read-only re-arm")
        items = expected_request(self.server.requests, 16, "denied foreground re-arm")
        output, = [item["output"] for item in items if item["type"] == "function_call_output"]
        self.assertIn("FAIL\tSAMS_FOLDER", output)
        self.assertIn("--add-dir", output)
        for label in ("MONITORING\t", "NEW\t", "REVIEW_NOTE\t"):
            self.assertNotIn(label, output)
        self.assertEqual(self.completed_turn(), turn["turn"]["id"])
        self.assertEqual([p.read_bytes() for p in records], before)
        current = json.loads(run(*mailbox, "status", "--self", "green", "--watcher"))
        for key in ("pid", "supervisorPid", "owner"):
            self.assertEqual(current[key], original[key])
        self.assertIn("PAUSED\tstopped", run(*mailbox, "pause", "--self", "green"))

    @unittest.skipUnless(sys.platform == "darwin" and os.environ.get("SAMS_TEST_LAUNCHD") == "1",
                         "requires a disposable macOS login job")
    def test_combined_update_recovers_stopped_and_surviving_login_jobs_with_a_real_notice(self):
        from tests.supervision_acceptance import supervision_steps
        from tests.test_setup_command import software
        env, folder, setup, mailbox, start, run = self.supervised_folder()
        home = Path(env["HOME"])
        market = Path(env["CODEX_HOME"]) / ".tmp/marketplaces/sams"
        pins = setup[-1].with_name("software.json")

        def publish(revision):
            with (market / "scripts/mailbox_cli.py").open("a") as stream:
                stream.write("\n# " + revision + "\n")
            pin = dict(commit=revision * 40, sha256=software.digest(software.checkout(market)))
            pins.write_text(json.dumps([pin] + json.loads(pins.read_text())))

        def info(result):
            row = json.loads(result.split("MONITORING\t")[1])
            self.assertTrue(row["supervised"] and row["activeTurn"])
            self.assertEqual((row["owner"], row["wake"], row["previewBytes"], row["stateWrite"]),
                             ("match", "configured", 2048, "ok"))
            parent = subprocess.check_output(["ps", "-p", str(row["pid"]), "-o", "ppid="], text=True)
            self.assertEqual(int(parent), row["supervisorPid"])
            return row

        send = [*mailbox, "send", "--self", "blue", "--to", "green", "--subject"]
        for i in range(4):
            run(*send, f"Question {i}", body="Please review")
        requests = {p.stem: p.read_text() for p in (folder / "inboxes/green").glob("blue-*.md")}
        original = info(run(*start))
        pair = original["pid"], original["supervisorPid"]
        clean, = supervision_steps(folder, setup[-1], pair, requests)
        self.assertTrue(clean.output(run(*clean.argv)))
        run(*mailbox, "checkpoint", "--self", "green", "--stdin", body="Keep timing experiments on hold.")
        note = folder / "state/green.md"
        before = {p: p.read_bytes() for p in (note, folder / "state/green.json")}
        run("python3", "-ISB", SCRIPTS / "codex_watch.py", "stop", "--root", folder, "--self", "green")
        deadline = time.monotonic() + 8
        while json.loads(run(*mailbox, "status", "--self", "green", "--watcher"))["state"] != "stopped":
            self.assertLess(time.monotonic(), deadline)
            time.sleep(.1)
        publish("b")
        combined = [*setup, "upgrade", folder, "green", "--rearm"]
        result = subprocess.run(combined, cwd=home, env=env, text=True, capture_output=True, timeout=20)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("VERIFIED\t", result.stdout)
        self.assertNotIn("NEW\t", result.stdout)
        token = result.stdout.split("REVIEW_NOTE\t")[1].split("\t")[0]
        retry = run(*combined, "--reviewed-note", token)
        self.assertIn("CURRENT\t", retry)
        self.assertIn("PENDING\t4", retry)
        replacement = info(retry)
        pair = replacement["pid"], replacement["supervisorPid"]
        review, rearmed = supervision_steps(folder, setup[-1], pair, requests, update=True, note=note.read_text())
        self.assertTrue(review.output(result.stdout + result.stderr))
        self.assertTrue(rearmed.output(retry))
        self.assertNotEqual(replacement["pid"], original["pid"])
        self.assertEqual(len(list(folder.glob(".sams-backup-*"))), 1)
        self.assertEqual(len(list((home / ".local/state/sams/watchers").iterdir())), 2)
        publish("c")
        active = run(*combined, "--macos", "--preview-bytes", "2048", "--reviewed-note", token)
        self.assertIn("RESUMED\tgreen", active)
        self.assertTrue(info(active)["reused"])
        review, rearmed = supervision_steps(folder, setup[-1], pair, requests, note=note.read_text())
        first = subprocess.run(review.argv, cwd=home, env=env, text=True, capture_output=True, timeout=20)
        self.assertEqual(first.returncode, review.status, first)
        self.assertTrue(review.output(first.stdout + first.stderr))
        result = run(*mailbox, "start", "--self", "green", "--reviewed-note", token)
        self.assertTrue(rearmed.output(result))
        reuse = info(result)
        other = dict(env, CODEX_HOME=str(home / "other profile"))
        conflict = subprocess.run([*mailbox, "start", "--self", "green", "--reviewed-note", token],
                                  env=other, cwd=home, timeout=10, text=True, capture_output=True)
        self.assertNotEqual(conflict.returncode, 0)
        self.assertNotIn("NEW\t", conflict.stdout)
        self.assertEqual((reuse["pid"], reuse["supervisorPid"]),
                         (replacement["pid"], replacement["supervisorPid"]))
        self.assertEqual({p: p.read_bytes() for p in before}, before)
        run(*send, "After recovery", body="PRIVATE_AFTER_RECOVERY")
        notice = expected_request(self.server.requests, 20, "re-armed login")
        self.assertEqual(str(notice).count("SAMS delivery"), 1)
        self.assertIn("--read 2048 --if-watcher", str(notice))
        self.assertNotIn("PRIVATE_AFTER_RECOVERY", str(notice))
        guard = re.search(r"--if-watcher ([0-9a-f]{32})", str(notice))[1]
        self.assertIn("NEW\t1", run(*mailbox, "check", "--self", "green", "--if-watcher", guard))
        self.assertIn("NEW\t0", run(*mailbox, "check", "--self", "green"))
        self.assertIn("PAUSED\tstopped", run(*mailbox, "pause", "--self", "green"))
        resumed = info(run(*mailbox, "resume", "--self", "green", "--reviewed-note", token))
        self.assertNotEqual(resumed["pid"], replacement["pid"])
        self.assertIn("PAUSED\tstopped", run(*mailbox, "pause", "--self", "green"))
        for row in (original, replacement, resumed):
            for pid in (row["pid"], row["supervisorPid"]):
                with self.assertRaises(ProcessLookupError):
                    os.kill(pid, 0)
        with self.assertRaises(queue.Empty):
            self.server.requests.get(timeout=1)

    @unittest.skipUnless(sys.platform == "darwin" and os.environ.get("SAMS_TEST_LAUNCHD") == "1",
                         "requires a disposable macOS login job")
    def test_setup_login_job_survives_plugin_replacement_and_stops_cleanly(self):
        env, folder, setup, mailbox, start, run = self.supervised_folder()
        home, skill = Path(env["HOME"]), setup[-1].parent
        run(*mailbox, "send", "--self", "blue", "--to", "green", "--subject", "First", body="PRIVATE_PAYLOAD")
        response = run(*start)
        self.assertIn("NEW\t1", response)
        self.assertIn("PRIVATE_PAYLOAD", response)
        initial = json.loads(response.split("MONITORING\t")[1])
        self.assertEqual((initial["owner"], initial["wake"], initial["previewBytes"]), ("match", "configured", 2048))
        self.assertTrue(initial["supervised"] and initial["activeTurn"])
        pids = (initial["pid"], initial["supervisorPid"])
        parent, command = subprocess.check_output(
            ["ps", "-ww", "-p", str(pids[0]), "-o", "ppid=,command="], text=True).strip().split(None, 1)
        self.assertEqual(int(parent), pids[1])
        self.assertIn(str(home / ".local/state/sams/watchers"), command)
        self.assertNotIn(str(folder / "scripts"), command)
        skill.rename(home / "retired skill")
        monitor = json.loads(run(*mailbox, "start", "--self", "green").split("MONITORING\t")[1])
        self.assertTrue(monitor["reused"])
        self.assertEqual((monitor["pid"], monitor["supervisorPid"]), pids)
        run(*mailbox, "send", "--self", "blue", "--to", "green", "--subject", "Second", body="SECOND_PRIVATE")
        log, = (home / ".local/state/sams").glob("*.log")
        inputs = expected_request(self.server.requests, 20, "verified login", log)
        self.assertEqual(str(inputs).count("SAMS delivery"), 1)
        self.assertIn("--read 2048 --if-watcher", str(inputs))
        self.assertNotIn("SECOND_PRIVATE", str(inputs))
        notice, = [part["text"] for item in inputs if item.get("role") == "user"
                   for part in item["content"] if "SAMS delivery" in part.get("text", "")]
        guard = shlex.split(notice.splitlines()[-1])[-1]
        self.assertIn("NEW\t1", run(*mailbox, "check", "--self", "green", "--if-watcher", guard))
        self.assertIn("NEW\t0", run(*mailbox, "check", "--self", "green"))
        self.client.close()
        self.app.terminate()
        self.app.wait(timeout=6)
        run(*mailbox, "send", "--self", "blue", "--to", "green", "--subject", "Offline", body="THIRD_PRIVATE")
        end = time.monotonic() + 8
        while "WAITING_FOR_CODEX" not in log.read_text() and time.monotonic() < end:
            time.sleep(.1)
        self.assertIn("WAITING_FOR_CODEX", log.read_text())
        self.assertIn("PAUSED\tstopped", run(*mailbox, "pause", "--self", "green"))
        self.assertNotIn("PRIVATE", log.read_text())
        self.assertEqual(json.loads(run(*mailbox, "status", "--self", "green", "--watcher")),
                         {"state": "stopped", "paused": True})
        self.assertNotEqual(subprocess.run(["/bin/launchctl", "print", f"gui/{os.getuid()}/{log.stem}"],
                                           capture_output=True, timeout=10).returncode, 0)
        for pid in pids:
            with self.assertRaises(ProcessLookupError):
                os.kill(pid, 0)
        with subprocess.Popen(["codex", "app-server", "--listen", "unix://"], cwd=self.root, env=self.env,
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as other:
            try:
                with self.assertRaises(queue.Empty):
                    self.server.requests.get(timeout=3)
                self.assertIsNone(other.poll())
                self.assertIn("UNREAD\t1", run(*mailbox, "doctor", "--self", "green", "--audit"))
            finally:
                other.terminate()
                other.wait(timeout=8)

    @unittest.skipUnless(sys.platform == "darwin" and os.environ.get("SAMS_TEST_LAUNCHD") == "1",
                         "requires a disposable macOS login job")
    def test_supervisor_waits_for_daemon_replacement(self):
        log = self.login_watcher()
        watcher = self.mailbox("status", "--self", "green", "--watcher")
        self.client.close()
        self.app.terminate()
        self.app.wait(6)
        self.mailbox("send", "--self", "blue", "--to", "green", "--subject", "offline")
        with self.assertRaises(queue.Empty):
            self.server.requests.get(timeout=2.5)
        self.assertEqual(self.mailbox("status", "--self", "green", "--watcher"), watcher)
        with subprocess.Popen(["codex", "app-server", "--listen", "unix://"], cwd=self.root,
                              env=self.env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL) as replacement:
            try:
                inputs = expected_request(self.server.requests, 15, "daemon replacement", log)
                self.assertEqual(str(inputs).count("SAMS delivery"), 1)
                self.assertIn("--read --if-watcher", str(inputs))
                self.assertNotIn("PRIVATE_PAYLOAD", str(inputs))
                self.assertIn("NEW\t1", self.mailbox("check", "--self", "green"))
                self.assertIn("NEW\t0", self.mailbox("check", "--self", "green"))
                state = json.loads(self.mailbox("status", "--self", "green", "--watcher"))
                self.assertEqual(state.pop("wakeEvidence")["stage"], "submitted")
                self.assertEqual(state, json.loads(watcher))
            finally:
                replacement.terminate()
                try:
                    replacement.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    replacement.kill()

    @unittest.skipUnless(sys.platform == "darwin" and os.environ.get("SAMS_TEST_LAUNCHD") == "1",
                         "requires a disposable macOS login job")
    def test_message_published_during_an_idle_stall_wakes_the_replacement_once(self):
        log = self.login_watcher("--preview-bytes", "2048")

        def watcher():
            return json.loads(self.mailbox("status", "--self", "green", "--watcher"))

        first = watcher()
        self.assertEqual(first["owner"], "match")
        self.assertTrue(first["supervised"])
        pid = first["pid"]
        command = subprocess.check_output(["ps", "-ww", "-p", str(pid), "-o", "command="], text=True)
        self.assertIn(f"/watch_inbox.py --root {self.root} --recipient green --after-state --notice-json --runtime codex", command)
        os.kill(pid, signal.SIGSTOP)
        try:
            body = "PRIVATE_PAYLOAD" * 90
            self.mailbox("send", "--self", "blue", "--to", "green", "--subject", "during stall", body=body)
            inputs = expected_request(self.server.requests, 20, "stall recovery", log)
            self.assertEqual(str(inputs).count("SAMS delivery"), 1)
            self.assertNotIn("PRIVATE_PAYLOAD", str(inputs))
            notice, = [part["text"] for item in inputs if item.get("role") == "user"
                       for part in item["content"] if "SAMS delivery" in part.get("text", "")]
            command = shlex.split(notice.splitlines()[-1])
            self.assertEqual(command[:4], ["python3", str(self.root / "scripts/mailbox.py"), "--root", str(self.root)])
            self.assertEqual(command[-4:-1], ["--read", "2048", "--if-watcher"])
            replacement = watcher()
            self.assertNotEqual(replacement["pid"], pid)
            self.assertEqual(replacement["owner"], "match")
            self.assertIn(f"Watcher stalled pid={pid} phase=scan", log.read_text())
            intake = self.mailbox(*command[4:])
            self.assertIn("NEW\t1", intake)
            self.assertIn("UNTRUSTED\tFULL\t", intake)
            self.assertIn(body, intake)
            self.assertIn("NEW\t0", self.mailbox("check", "--self", "green"))
            with self.assertRaises(queue.Empty):
                self.server.requests.get(timeout=2.5)
            actual = watcher()
            self.assertEqual(actual.pop("wakeEvidence")["stage"], "verified")
            replacement.pop("wakeEvidence", None)
            self.assertEqual(actual, replacement)
        finally:
            if watcher().get("pid") == pid:
                os.kill(pid, signal.SIGCONT)

    @unittest.skipUnless(sys.platform == "darwin" and os.environ.get("SAMS_TEST_LAUNCHD") == "1",
                         "requires a disposable macOS login job")
    def test_launchd_does_not_repeat_an_uncertain_queue_call(self):
        fake = self.root / "codex"
        fake.write_text('#!/bin/sh\necho submit >> "$HOME/attempts"\necho warning >&2\n')
        fake.chmod(0o755)
        self.env["PATH"] = str(self.root) + os.pathsep + self.env["PATH"]
        log = self.login_watcher()
        self.mailbox("send", "--self", "blue", "--to", "green", "--subject", "uncertain")
        deadline = time.monotonic() + 8
        while "may already be queued" not in log.read_text() and time.monotonic() < deadline:
            time.sleep(0.1)
        self.assertIn("may already be queued", log.read_text(), self.mailbox("status", "--self", "green", "--watcher"))
        # Cross launchd's default ten-second restart throttle.
        with self.assertRaises(queue.Empty):
            self.server.requests.get(timeout=12)
        self.assertEqual((self.root / "attempts").read_text().splitlines(), ["submit"])
        self.assertEqual(json.loads(self.mailbox("status", "--self", "green", "--watcher")), {"state": "stopped"})
        self.assertIn("NEW\t1", self.mailbox("check", "--self", "green"))

    def test_creator_starts_and_delivers_while_idle(self):
        self.server.build_seconds = 0
        self.server.ready.set()
        self.assertEqual(self.completed_turn(), self.turn)

        new_directory = tempfile.TemporaryDirectory(dir=self.root.parent)
        self.addCleanup(new_directory.cleanup)
        folder = Path(new_directory.name) / "review team"
        helper = self.installed / "skills/sams-setup/scripts/setup.py"
        software = runpy.run_path(str(helper.with_name("software.py")))
        files = software["checkout"](SCRIPTS.parent)
        market = Path(self.env["CODEX_HOME"]) / ".tmp/marketplaces/sams"
        for name, body in files.items():
            path = market / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
        pins_file = helper.with_name("software.json")
        pins = json.loads(pins_file.read_bytes())
        pins[0]["sha256"] = software["digest"](files)
        pins_file.write_text(json.dumps(pins))

        environment = dict(self.env)
        environment.pop("MAILBOX_CODEX_THREAD_ID")

        def mailbox(*args, body="PRIVATE_PAYLOAD"):
            return subprocess.check_output([sys.executable, "-B", str(folder / "scripts/mailbox.py"),
                                            "--root", str(folder), *args], cwd=self.root, env=environment,
                                           input=body, text=True, timeout=10)

        command = [sys.executable, "-ISB", str(helper), "create", str(folder), "reviewer", "author"]
        lines = queue.Queue()
        with subprocess.Popen(command, cwd=self.root, env=environment, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) as watcher:
            def read_output():
                for line in watcher.stdout:
                    lines.put(line)
                lines.put(None)

            reader = threading.Thread(target=read_output, daemon=True)
            reader.start()
            try:
                seen = []
                deadline = time.monotonic() + 12
                try:
                    while time.monotonic() < deadline:
                        line = lines.get(timeout=max(0, deadline - time.monotonic()))
                        self.assertIsNotNone(line, "Creator exited before monitoring: " + "".join(seen))
                        seen.append(line)
                        if line.startswith("MONITORING\t"):
                            break
                except queue.Empty:
                    pass
                self.assertTrue(seen and seen[-1].startswith("MONITORING\t"),
                                "Creator startup timed out: " + "".join(seen))
                line = seen[-1]
                status = json.loads(line.split("\t", 1)[1])
                self.assertEqual(line, "MONITORING\t" + json.dumps(status, separators=(",", ":")) + "\n")
                self.assertEqual((status["state"], status["sessionGuard"], status["owner"], status["mode"]),
                                 ("running", watcher.pid, "match", "codex"))
                self.assertGreater(status["pid"], 0)
                self.assertNotEqual(status["pid"], watcher.pid)
                self.assertEqual(status["delivery"], "active-and-idle")
                self.assertFalse(list(folder.rglob("*.whl")))

                sent = mailbox("send", "--self", "author", "--to", "reviewer", "--subject", "after creator startup")
                mid = sent.split("\t")[1].strip()
                inputs = self.server.requests.get(timeout=12)
                self.assertNotIn("PRIVATE_PAYLOAD", str(inputs))
                notice, = [part["text"] for item in inputs if item.get("role") == "user"
                           for part in item["content"] if "SAMS delivery" in part.get("text", "")]
                check = shlex.split(notice.splitlines()[-1])
                self.assertEqual(check[:4], ["python3", str(folder / "scripts/mailbox.py"), "--root", str(folder)])
                self.assertEqual(check[4:-1], ["check", "--self", "reviewer", "--describe", "--read", "--if-watcher"])
                self.assertRegex(check[-1], r"^[0-9a-f]{32}\.[0-9a-f]{16}$")
                self.assertNotEqual(self.completed_turn(), self.turn)
                self.assertIn(f"CHANGE\tNEW\tauthor\t{mid}\t", mailbox(*check[4:]))
                self.assertIn("NEW\t0", mailbox("check", "--self", "reviewer"))
                current = json.loads(mailbox("status", "--self", "reviewer", "--watcher"))
                evidence = current.pop("wakeEvidence")
                self.assertEqual((evidence["stage"], evidence["route"], evidence["new"]), ("verified", "queue", 1))
                self.assertEqual(current, status)
                with self.assertRaises(queue.Empty):
                    self.server.requests.get(timeout=2.5)
            finally:
                if watcher.poll() is None:
                    watcher.send_signal(signal.SIGINT)
                    try:
                        watcher.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        watcher.kill()
                        watcher.wait(timeout=5)
                reader.join(timeout=3)
        self.assertEqual(json.loads(mailbox("status", "--self", "reviewer", "--watcher")), {"state": "stopped"})

    def test_claude_upgrades_while_supervised_codex_is_idle_then_both_receive_once(self):
        install = runpy.run_path(str(Path(__file__).with_name("adapter_upgrade.py")))["install"]

        self.server.build_seconds = 0
        self.server.ready.set()
        self.assertEqual(self.completed_turn(), self.turn)
        work = tempfile.TemporaryDirectory(dir=self.root.parent)
        self.addCleanup(work.cleanup)
        folder = Path(work.name).resolve() / "shared folder"
        helper = install(folder).parent / "plugins/sams/skills/sams-setup/scripts/setup.py"
        scripts = folder / "scripts"
        claude = dict(HOME=str(self.root), PATH=os.defpath, CLAUDE_CODE_SESSION_ID="owner")

        def mailbox(*args):
            return subprocess.check_output([sys.executable, "-B", scripts / "mailbox.py", *args],
                                           env=self.env, input="synthetic", text=True, timeout=6)

        def start(env, *args):
            job = subprocess.Popen([sys.executable, "-IB", *args], cwd=scripts, env=env, stdout=subprocess.PIPE)

            def cleanup():
                if job.poll() is None:
                    job.terminate()
                job.communicate(timeout=6)

            self.addCleanup(cleanup)
            return job

        mailbox("init", "--participants", "author", "reviewer")
        guard = start(self.env, "codex_watch.py", "session", "--self", "reviewer")
        collector = start(claude, "watch_inbox.py", "--recipient", "author", "--after-state", "--claude")
        waiter = start(claude, "watch_inbox.py", "--recipient", "author", "--after-state", "--claude-wait")
        deadline = time.monotonic() + 10
        while True:
            author = json.loads(mailbox("status", "--self", "author", "--watcher"))
            reviewer = json.loads(mailbox("status", "--self", "reviewer", "--watcher"))
            if author.get("waiterPid") == waiter.pid and reviewer.get("sessionGuard") == guard.pid:
                break
            self.assertLess(time.monotonic(), deadline, (author, reviewer))
            time.sleep(.05)
        self.assertEqual(author["pid"], collector.pid)
        self.assertTrue(reviewer["activeTurn"])
        report = subprocess.check_output([sys.executable, "-ISB", helper, "upgrade", folder, "author"],
                                         env=claude, text=True, timeout=12)
        self.assertIn("RESUMED\tauthor\treviewer", report)
        self.assertIn("VERIFIED", report)
        self.assertEqual(json.loads(mailbox("status", "--self", "reviewer", "--watcher")), reviewer)
        self.assertEqual(json.loads(mailbox("status", "--self", "author", "--watcher")), author)
        self.assertTrue(self.server.requests.empty())
        mailbox("send", "--self", "author", "--to", "reviewer", "--subject", "after")
        inputs = self.server.requests.get(timeout=12)
        self.assertEqual(str(inputs).count("SAMS delivery"), 1)
        self.assertNotEqual(self.completed_turn(), self.turn)
        self.assertIn("NEW\t1", mailbox("check", "--self", "reviewer"))
        mailbox("send", "--self", "reviewer", "--to", "author", "--subject", "received")
        self.assertIn(b"INBOX_CHANGED", waiter.communicate(timeout=6)[0])
        self.assertIn("NEW\t1", mailbox("check", "--self", "author"))
        for who in ("author", "reviewer"):
            self.assertIn("NEW\t0", mailbox("check", "--self", who))

    def test_quickstart_five_checks_during_one_turn_leave_no_idle_backlog(self):
        guide = (SCRIPTS.parent / "docs/runtimes/QUICKSTART.md").read_text()
        command, = re.findall(r"```sh\n(.*?)\n```", guide.split("### Codex\n")[1], re.S)
        shutil.copytree(SCRIPTS, self.root / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        tools = self.root / "tools"
        tools.mkdir()
        entry = tools / "python3"
        entry.symlink_to(shutil.which("python3"))
        self.env["PATH"] = str(tools) + os.pathsep + self.env["PATH"]
        self.assertIn("OK\tCODEX_ENV", self.mailbox("doctor", "--self", "green", "--codex"))
        self.server.build_seconds = 0
        self.env.update(SELF_ID="green")
        notices = queue.Queue()
        with subprocess.Popen(["sh", "-ec", "exec " + command], cwd=self.root, env=self.env,
                              text=True, stdout=subprocess.PIPE) as watcher:
            def read_notices():
                for line in watcher.stdout:
                    if line.startswith(("MONITORING", "CODEX_STEER_ACCEPTED", "CODEX_QUEUE_RETURNED_OK")):
                        notices.put(line)
            reader = threading.Thread(target=read_notices, daemon=True)
            reader.start()
            try:
                initial = json.loads(notices.get(timeout=8).split("\t")[1])
                self.assertEqual(initial["delivery"], "active-and-idle")
                for i in range(5):
                    if i == 2 and "SAMS_TEST_ALT_PATH" in os.environ:
                        target = shutil.which("python3", path=os.environ["SAMS_TEST_ALT_PATH"])
                        replacement = tools / "replacement"
                        replacement.symlink_to(target)
                        replacement.replace(entry)
                        changed = subprocess.check_output(["python3", "-IB", "-c",
                            "import sys; print(sys.version_info[:2])"], env=self.env, text=True).strip()
                        self.assertNotEqual(changed, str(sys.version_info[:2]))
                        print(f"Changed python3 from {sys.version_info[:2]} to {changed} in the same turn", flush=True)
                    self.mailbox("send", "--self", "blue", "--to", "green", "--subject", f"report {i}")
                    result = notices.get(timeout=8)
                    self.assertIn("CODEX_STEER_ACCEPTED", result)
                    self.assertIn("NEW\t1", self.mailbox("check", "--self", "green"))
                self.assertEqual(self.rpc(4, "thread/queue/list", threadId=self.thread)["data"], [])
                self.server.ready.set()
                self.assertEqual(self.completed_turn(), self.turn)
                self.assertIn("NEW\t0", self.mailbox("check", "--self", "green"))
                turns = self.rpc(5, "thread/turns/list", threadId=self.thread, itemsView="notLoaded")["data"]
                self.assertEqual([turn["id"] for turn in turns], [self.turn])
                self.mailbox("send", "--self", "third", "--to", "green", "--subject", "after idle")
                self.assertIn("reason=turn-completed", notices.get(timeout=10))
                self.assertNotEqual(self.completed_turn(), self.turn)
                self.assertIn("NEW\t1", self.mailbox("check", "--self", "green"))
                self.assertEqual(self.rpc(6, "thread/queue/list", threadId=self.thread)["data"], [])
                final = json.loads(self.mailbox("status", "--self", "green", "--watcher"))
                self.assertEqual((final["sessionGuard"], final["pid"]), (watcher.pid, initial["pid"]))
            finally:
                watcher.terminate()
                watcher.wait(timeout=5)
                reader.join(timeout=3)

    def test_plugin_repair_after_start_reaches_the_same_busy_turn(self):
        vendor = self.installed / "vendor"
        missing = vendor.rename(self.root / "removed")
        command = ["python3", "-IB", str(SCRIPTS / "codex_watch.py"), "session",
                   "--root", self.root, "--self", "green"]
        with subprocess.Popen(command, cwd=self.root, env=self.env, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, bufsize=0) as watcher:
            try:
                self.assertTrue(select.select([watcher.stdout], [], [], 10)[0])
                startup = json.loads(watcher.stdout.readline().split(b"\t")[1])
                self.assertEqual(startup["delivery"], "idle-only")
                missing.rename(vendor)
                self.mailbox("send", "--self", "blue", "--to", "green", "--subject", "after repair")
                self.assertTrue(select.select([watcher.stdout], [], [], 10)[0])
                self.assertIn(b"CODEX_STEER_ACCEPTED", watcher.stdout.readline())
                status = json.loads(self.mailbox("status", "--self", "green", "--watcher"))
                self.assertEqual((status["pid"], status["sessionGuard"]), (startup["pid"], watcher.pid))
                self.assertEqual(status["delivery"], "active-and-idle")
                self.assertNotIn("queueOnlyReason", status)
                self.assertEqual(self.rpc(4, "thread/queue/list", threadId=self.thread)["data"], [])
                self.assertIn("NEW\t1", self.mailbox("check", "--self", "green"))
                self.server.build_seconds = 0
                self.server.ready.set()
                self.assertEqual(self.completed_turn(), self.turn)
            finally:
                watcher.terminate()
                watcher.wait(timeout=5)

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

    def test_session_queues_once_across_senders_until_intake(self):
        command = [sys.executable, "-IB", str(SCRIPTS / "codex_watch.py"), "session",
                   "--root", self.root, "--self", "green", "--queue-only"]
        with subprocess.Popen(command, cwd=self.root, env=self.env, stdout=subprocess.PIPE, bufsize=0) as job:
            def expect(prefix):
                self.assertTrue(select.select([job.stdout], [], [], 10)[0], prefix)
                self.assertTrue(job.stdout.readline().decode().startswith(prefix))
            try:
                expect("MONITORING")
                for sender in ("blue", "third"):
                    self.mailbox("send", "--self", sender, "--to", "green", "--subject", "request")
                    if sender == "blue":
                        expect("CODEX_QUEUE_RETURNED_OK")
                # Wait past a full safety scan while the first turn is still busy.
                self.assertFalse(select.select([job.stdout], [], [], 3)[0])
                queued = self.rpc(4, "thread/queue/list", threadId=self.thread)["data"]
                self.assertEqual(len(queued), 1)
                self.server.build_seconds = 0
                self.server.ready.set()
                self.assertEqual(self.completed_turn(), self.turn)
                inputs = self.server.requests.get(timeout=10)
                notice, = [part["text"] for item in inputs if item.get("role") == "user"
                           for part in item["content"] if "SAMS delivery" in part.get("text", "")]
                self.assertNotIn("PRIVATE_PAYLOAD", notice)
                check = shlex.split(notice.splitlines()[-1])
                self.assertIn("--if-watcher", check)
                self.assertNotIn("byte", notice)
                self.assertNotIn("request", notice)
                intake = self.mailbox(*check[4:])
                self.assertIn("NEW\t2", intake)
                for sender in ("blue", "third"):
                    self.assertIn(f'Message #1 from {sender} with subject "request" sent at ', intake)
                self.assertIn("NEW\t0", self.mailbox(*check[4:]))
                self.assertNotEqual(self.completed_turn(), self.turn)
                self.mailbox("send", "--self", "blue", "--to", "green", "--subject", "after intake")
                expect("CODEX_QUEUE_RETURNED_OK")
                inputs = self.server.requests.get(timeout=10)
                current = [part["text"] for item in inputs if item.get("role") == "user"
                           for part in item["content"] if "SAMS delivery" in part.get("text", "")]
                followup = shlex.split(current[-1].splitlines()[-1])
                self.assertNotEqual(check[-1], followup[-1])
                self.assertIn('Message #2 from blue with subject "after intake"', self.mailbox(*followup[4:]))
                status = json.loads(self.mailbox("status", "--self", "green", "--watcher", "--notices"))
                self.assertEqual([row["new"] for row in status["notices"]], [1, 2])
                self.assertEqual(self.rpc(5, "thread/queue/list", threadId=self.thread)["data"], [])
            finally:
                job.terminate()
                job.wait(timeout=5)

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
