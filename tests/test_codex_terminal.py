"""Verify session shutdown in the installed interactive Codex CLI, before any fixture cleanup."""

from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import queue
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest

from tests import SCRIPTS
from tests.operation_acceptance import check_session
from tests.terminal_exit import Terminal, assert_released
from tests.test_setup_command import software
from tests.test_codex_busy import Model
from mailbox_version import VERSION


@unittest.skipUnless(os.environ.get("SAMS_TEST_CODEX") == "1" and sys.platform == "darwin" and shutil.which("codex"),
                     "requires opt-in and an installed macOS Codex CLI")
class CodexTerminal(unittest.TestCase):
    def setUp(self):
        profile = tempfile.TemporaryDirectory(dir="/private/tmp")
        self.addCleanup(profile.cleanup)
        home = Path(profile.name)
        cfg = home / ".codex"
        self.root = home / "work"
        self.root.mkdir()
        (self.root / "docs").mkdir()
        (self.root / "docs/COMMUNICATION.md").touch()
        (home / "tmp").mkdir()
        for source, folder in [(SCRIPTS, self.root / "scripts"),
                               (SCRIPTS.parent / "plugins/sams", cfg / "plugins/cache/sams/sams" / VERSION)]:
            shutil.copytree(source, folder, ignore=shutil.ignore_patterns("__pycache__"))
        self.env = dict(HOME=str(home), CODEX_HOME=str(cfg), TMPDIR=str(home / "tmp"), PWD=str(self.root),
                        SHELL="/bin/zsh", ZDOTDIR=str(home), PATH=os.environ["PATH"], TERM="xterm-256color",
                        LANG="en_US.UTF-8", GIT_ALLOW_PROTOCOL="file", GIT_CONFIG_GLOBAL=os.devnull,
                        GIT_CONFIG_NOSYSTEM="1", HTTPS_PROXY="http://127.0.0.1:1", HTTP_PROXY="http://127.0.0.1:1",
                        NO_PROXY="127.0.0.1,localhost")
        self.model = model = ThreadingHTTPServer(("127.0.0.1", 0), Model)
        self.addCleanup(model.server_close)
        model.requests, model.steps = queue.Queue(), queue.Queue()
        model.terminal = True
        model.ready = threading.Event()
        model.ready.set()
        threading.Thread(target=model.serve_forever, daemon=True).start()
        self.addCleanup(model.shutdown)
        # Shorten only this profile's idle grace. The measured default belongs to Codex.
        (cfg / "config.toml").write_text(f'''model_provider = "simulator"
model = "gpt-5"
check_for_update_on_startup = false
cli_auth_credentials_store = "file"
approval_policy = "never"
sandbox_mode = "workspace-write"
thread_unload_delay_secs = 5
[features]
plugins = true
remote_plugin = false
[plugins."sams@sams"]
enabled = true
[model_providers.simulator]
name = "simulator"
base_url = "http://127.0.0.1:{model.server_port}/v1"
wire_api = "responses"
[projects."{self.root}"]
trust_level = "trusted"
''')
        self.mailbox("init", "--participants", "blue", "green")
        self.mailbox("take", "--self", "green")

    def mailbox(self, *args, body=None):
        return subprocess.check_output(["python3", "-IB", "scripts/mailbox.py", *args], input=body,
                                       cwd=self.root, env=self.env, text=True, timeout=6)

    def status(self, who="green"):
        return json.loads(self.mailbox("status", "--self", who, "--watcher"))

    def daemon(self):
        app = subprocess.Popen(["codex", "app-server", "--listen", "unix://"], cwd=self.root, env=self.env,
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        def stop():
            if app.poll() is None:
                app.terminate()
                try:
                    app.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    app.kill()
                    app.wait(timeout=5)

        self.addCleanup(stop)
        alias = Path(self.env["CODEX_HOME"]) / "app-server-control/app-server-control.sock"
        end = time.monotonic() + 10
        while not alias.is_socket():
            self.assertIsNone(app.poll())
            self.assertLess(time.monotonic(), end, "Disposable app server failed to start")
            time.sleep(.05)
        return app

    def result(self, cli, *, verify_skills=False):
        end = time.monotonic() + 15
        while self.model.requests.qsize() < 2:
            cli.pump(.2)
            self.assertIsNone(cli.job.poll(), cli.tail())
            self.assertLess(time.monotonic(), end, cli.tail())
        original = self.model.requests.get_nowait()
        if verify_skills:
            catalog = json.dumps([item for item in original if item.get("role") == "developer"])
            self.assertIn("sams:sams-setup", catalog)
            for name in ("sams:bindings", "sams:permit"):
                self.assertNotIn(name, catalog)
        earlier = {item["call_id"] for item in original if item["type"] == "function_call_output"}
        tool = self.model.requests.get_nowait()
        output, = [item["output"] for item in tool if item["type"] == "function_call_output"
                   and item["call_id"] not in earlier]
        return output

    def start(self, who, embedded=False):
        # Keep a real zsh wrapper around the command to catch a surviving shell as well.
        cmd = f"python3 -IB scripts/mailbox.py start --self {who}; echo finished"
        self.model.steps.put(("start", dict(cmd=cmd, login=False, tty=True, yield_time_ms=1300)))
        self.model.steps.put(None)
        flags = ["--no-daemon"] if embedded else []
        cli = Terminal(self, ["codex", *flags, "--no-alt-screen", "Synthetic monitor"], self.root, self.env)
        output = self.result(cli)
        self.assertIn("MONITORING\t", output)
        started = json.loads(output.split("MONITORING\t")[1].splitlines()[0])
        self.assertEqual(started["owner"], "match")
        self.assertEqual(started["stateWrite"], "ok")
        self.assertIn("PENDING\t0", output)
        cli.pump(.6)
        live = self.status(who)
        guard = live["sessionGuard"]
        self.assertEqual((guard, live["pid"]), (started["sessionGuard"], started["pid"]))
        shell = os.getpgid(guard)
        self.assertNotIn(shell, (guard, cli.job.pid))
        return cli, [shell, guard, live["pid"]]

    def test_one_unwrapped_tool_call_binds_ready_and_recovers_the_existing_review(self):
        self.start_with_review()

    @unittest.skipUnless(os.environ.get("SAMS_TEST_ALT_PATH"), "requires an alternate Python search path")
    def test_one_call_with_an_older_interpreter_first_on_path(self):
        self.start_with_review(alternate=True)

    def start_with_review(self, *, alternate=False):
        if alternate:
            self.env["PATH"] = os.environ["SAMS_TEST_ALT_PATH"] + os.pathsep + self.env["PATH"]
        self.daemon()
        mid = self.mailbox("send", "--self", "blue", "--to", "green", "--subject", "Review", body="x" * 2200).split("\t")[1]
        command = "python3 -IB scripts/mailbox.py start --self green"
        self.model.steps.put(("start", dict(cmd=command, login=False, tty=True, yield_time_ms=10000)))
        self.model.steps.put(None)
        cli = Terminal(self, ["codex", "--no-alt-screen", "Synthetic monitor"], self.root, self.env)
        output = self.result(cli)
        self.assertIn("MONITORING\t", output)
        self.assertIn("FULL", output)
        self.assertIn(mid, output)
        wrapper, marker, rows = output.partition("Output:\n")
        self.assertIn("running with session ID", wrapper)
        self.assertTrue(marker)
        if alternate:
            # Apple's python3 launcher can print Xcode diagnostics in a sandbox.
            # This is a portability trial, kept separate from the clean trace.
            self.assertLessEqual(len(rows.encode()), 9216)
            diagnostics, first, rest = rows.partition("NEW\t")
            for line in diagnostics.splitlines():
                self.assertRegex(line, r"^[-\d:. ]+xcodebuild\[\d+:\d+\] +(?:\[MT\] )?DVT")
            rows = first + rest
        started = check_session("codex", "start", command, rows, who="green", sender="blue",
                                incoming=True, interactive=True)
        self.assertEqual((started["owner"], started["delivery"], started["stateWrite"]),
                         ("match", "active-and-idle", "ok"))
        self.assertEqual(self.status()["pid"], started["pid"])
        self.assertIn("NEW\t0", self.mailbox("check", "--self", "green"))
        self.assertTrue(self.model.requests.empty())
        cli.enter("/exit")
        cli.pump(5)
        self.assertEqual(cli.job.wait(timeout=2), 0, cli.tail())
        assert_released(self, self.status, [started["pid"], started["sessionGuard"]], timeout=12)

    def test_shortcut_injects_one_complete_skill_before_any_tool_in_both_installs(self):
        cfg = Path(self.env["CODEX_HOME"])
        plugin = cfg / "plugins/cache/sams/sams" / VERSION
        guide = (plugin / "skills/sams-setup/SKILL.md").read_text()
        project = cfg.parent / "project"
        project.mkdir()
        for install in ("plugin", "portable"):
            with self.subTest(install=install):
                flags = []
                if install == "portable":
                    # Keep the second trial independent of the enabled plugin in the disposable profile.
                    checkout = cfg.parent / "market"
                    (checkout / "plugins").mkdir(parents=True)
                    plugin.rename(checkout / "plugins/sams")
                    (checkout / "scripts").mkdir()
                    installer = checkout / "scripts/install_skill.py"
                    shutil.copyfile(SCRIPTS / installer.name, installer)
                    subprocess.run(["python3", "-ISB", str(installer), "--project", str(project)],
                                   check=True, cwd=project, env=self.env, capture_output=True, timeout=5)
                    flags = ["-c", "features.plugins=false"]
                self.model.steps.put(None)
                subprocess.run(["codex", "exec", *flags, "--ephemeral", "--skip-git-repo-check", "--json",
                                "$sams:sams-setup Show permissions"],
                               cwd=project, env=self.env, stdin=subprocess.DEVNULL, capture_output=True,
                               check=True, timeout=25)
                turn = self.model.requests.get(timeout=2)
                self.assertTrue(self.model.requests.empty())
                texts = [part["text"] for item in turn if item.get("role") == "user"
                         for part in item["content"] if "text" in part]
                self.assertEqual(sum(text.count(guide) for text in texts), 1)

    def test_owner_permit_survives_a_real_clear_and_new_monitor(self):
        cfg = Path(self.env["CODEX_HOME"])
        market = cfg / ".tmp/marketplaces/sams"
        helper = cfg / "plugins/cache/sams/sams" / VERSION / "skills/sams-setup/scripts/setup.py"
        files = software.checkout(SCRIPTS.parent)
        for name, payload in files.items():
            path = market / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(payload)
        helper.with_name("software.json").write_text(json.dumps([dict(commit="a" * 40, sha256=software.digest(files))]))
        self.daemon()
        cli, previous = self.start("green")
        command = shlex.join(["python3", "-ISB", str(helper), "permit", str(self.root), "green"])
        self.model.steps.put(("permit", dict(cmd=command, login=False)))
        self.model.steps.put(None)
        cli.enter("SAMS permit")
        self.assertIn("PERMITTED\tgreen", self.result(cli, verify_skills=True))
        cli.pump(.6)
        cli.enter("/clear")
        cli.pump(.6)
        assert_released(self, self.status, previous, timeout=12)
        self.assertIsNone(cli.job.poll())
        key = self.mailbox("send", "--self", "blue", "--to", "green", "--subject", "New review",
                           body="Review").split("\t")[1]
        self.model.steps.put(("restart", dict(cmd="python3 -IB scripts/mailbox.py start --self green",
                                               login=False, tty=True, yield_time_ms=10000)))
        self.model.steps.put(None)
        cli.enter("Start SAMS")
        result = self.result(cli, verify_skills=True)
        self.assertIn("OWNER_PERMIT\tfrom=blue\t", result)
        self.assertIn(key, result)
        current = json.loads(result.split("MONITORING\t")[1].splitlines()[0])
        self.assertEqual((current["owner"], current["pid"]), ("match", self.status()["pid"]))
        self.assertTrue(self.model.requests.empty())
        cli.enter("/exit")
        cli.pump(5)
        self.assertEqual(cli.job.wait(timeout=2), 0, cli.tail())
        assert_released(self, self.status, [current["pid"], current["sessionGuard"]], timeout=12)

    def exercise(self, command, *, embedded=False, companion=False):
        server = None if embedded else self.daemon()
        if companion:
            other, blue = self.start("blue")
        cli, pids = self.start("green", embedded)
        if command == "Ctrl-C":
            cli.control_c()
        else:
            cli.enter(command)
        if command == "/clear":
            cli.pump(.6)
            self.assertIsNone(cli.job.poll())
            self.model.steps.put(("status", dict(cmd="python3 -IB scripts/mailbox.py status --self green --watcher",
                                                 login=False)))
            self.model.steps.put(None)
            cli.enter("Read watcher status")
            output = self.result(cli)
            now = json.loads(next(line for line in output.splitlines() if line.startswith('{"state"')))
            self.assertEqual((now["pid"], now["owner"]), (pids[-1], "different"))
        else:
            cli.pump(5)
            self.assertEqual(cli.job.wait(timeout=2), 0, cli.tail())
        assert_released(self, self.status, pids, timeout=12)
        if server:
            self.assertIsNone(server.poll(), "Test lost the owning server")
        if command == "/clear":
            self.assertIsNone(cli.job.poll(), "CLI exited instead of switching threads")
        if companion:
            self.assertIsNone(other.job.poll())
            live = self.status("blue")
            self.assertEqual([live["sessionGuard"], live["pid"]], blue[1:])
            other.enter("/exit")
            other.pump(5)
            self.assertEqual(other.job.wait(timeout=2), 0, other.tail())
            assert_released(self, lambda: self.status("blue"), blue, timeout=12)
        mid = self.mailbox("send", "--self", "blue", "--to", "green", "--subject", "Offline", body="Test").split("\t")[1]
        self.assertIn(mid, self.mailbox("check", "--self", "green"))
        self.assertIn("NEW\t0", self.mailbox("check", "--self", "green"))

    def test_disconnect_releases_one_thread_with_another_still_running(self):
        self.exercise("/exit", companion=True)

    def test_idle_control_c(self):
        self.exercise("Ctrl-C")

    def test_clear_keeps_the_cli_and_releases_the_old_thread(self):
        self.exercise("/clear")

    def test_embedded_exit(self):
        self.exercise("/exit", embedded=True)

    def test_embedded_control_c(self):
        self.exercise("Ctrl-C", embedded=True)

    def test_embedded_clear(self):
        self.exercise("/clear", embedded=True)
