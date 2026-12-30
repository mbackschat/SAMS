"""Opt-in Claude Code plugin check with an interactive terminal and a loopback model."""

import fcntl
import json
import os
from pathlib import Path
import pty
import queue
import re
import select
import shlex
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import termios
import threading
import time
import unittest
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import Mock

from tests import SCRIPTS
from tests.operation_acceptance import check_session
from tests.terminal_exit import assert_released, controlling_terminal
from tests.test_mailbox import Exchange
from tests.test_setup_command import software
from watch_inbox import owner_alive


PLUGIN = SCRIPTS.parent / "plugins/sams"
PROMPT = "Use SAMS setup"
SKILL = "sams:sams-setup"
PERMIT = "sams:permit"
SANDBOX = "/usr/bin/sandbox-exec"


class Model(BaseHTTPRequestHandler):
    """Run the installed skill, background fallback and guarded checks via Claude's tools."""

    def log_message(self, *args):
        pass

    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        messages = request.get("messages", [])
        last = messages[-1]["content"] if messages else []
        tool = notice = None
        previous = messages[-2]["content"] if len(messages) >= 3 else []
        prior = next((item for item in previous if isinstance(item, dict) and item.get("type") == "tool_use"), {})
        command = prior.get("input", {}).get("command")
        prompt = last[-1].get("text") if isinstance(last, list) and last else None
        if prompt in (PROMPT, "Start SAMS"):
            tool = ("Skill", {"skill": SKILL})
        elif prompt == "SAMS permit":
            tool = ("Skill", {"skill": PERMIT})
        elif prompt == "Read watcher status":
            tool = ("Bash", dict(command=self.server.verify, description="Check session ownership"))
        elif prompt in ("pause", "resume", "upgrade"):
            tool = ("Bash", dict(command=self.server.actions[prompt], description="Manage SAMS"))
        elif command in self.server.actions.values():
            notice = ("session", (command, "\n".join(item["content"] for item in last if item.get("type") == "tool_result")))
        elif "SAMS delivery for " in json.dumps(last):
            # Only the pre-approved test command can run. Never replay arbitrary model input.
            events = re.findall(r"<event>(SAMS delivery for b\b.*?)</event>",
                                "\n".join(chunk.get("text", "") for chunk in last))
            check = None
            if len(events) == 1:
                check = re.search(re.escape(self.server.check) + r" [0-9a-f]{32}\.[0-9a-f]{16}\Z", events[0])
                if check:
                    tool = ("Bash", dict(command=check.group(), description="Check the announced SAMS batch"))
            notice = (last, check.group() if check else None)
        elif prior.get("name") == "Skill":
            if any(item.get("is_error") for item in last):
                notice = ("Skill failed", last)
            elif prior["input"]["skill"] == PERMIT:
                tool = ("Bash", dict(command=self.server.actions["permit"], description="Save permission"))
            elif hasattr(self.server, "setup_bytes"):
                tool = ("Bash", dict(command=self.server.actions["start"], description="Start SAMS"))
            else:
                tool = ("Bash", dict(command=self.server.setup, description="Create the disposable SAMS folder"))
        elif command == self.server.setup:
            output = "\n".join(item["content"] for item in last if item.get("type") == "tool_result")
            commands = {"WATCH": self.server.watch, "WAIT": self.server.wait, "VERIFY": self.server.verify}
            if self.server.continuous and "MONITORING\t" in output:
                self.server.setup_bytes = len(output.encode())
                notice = ("verified", output.split("MONITORING\t", 1)[1])
            elif not self.server.continuous and all(name + "\t" + cmd in output.splitlines() for name, cmd in commands.items()):
                self.server.setup_bytes = len(output.encode())
                tool = ("Bash", dict(command=self.server.watch, description="Watch the SAMS inbox", run_in_background=True))
            else:
                notice = ("Unexpected setup output", output)
        elif command == self.server.watch:
            tool = ("Bash", dict(command=self.server.wait, description="Relay SAMS arrivals", run_in_background=True))
        elif command == self.server.wait:
            tool = ("Bash", dict(command=self.server.verify, description="Verify SAMS monitoring"))
        elif command == self.server.verify:
            notice = ("verified", "\n".join(item["content"] for item in last if item.get("type") == "tool_result"))
        elif command and command.startswith(self.server.check):
            notice = last
        elif "<status>failed</status>" in json.dumps(last):
            notice = "Background job failed"
        if tool:
            self.server.calls.append(tool[0])
        block = (dict(type="tool_use", id="toolu_" + uuid.uuid4().hex, name=tool[0], input=tool[1])
                 if tool else dict(type="text", text="READY"))
        response = dict(id="msg_" + uuid.uuid4().hex, model=request.get("model"), role="assistant", type="message",
                        content=[block], usage=dict(input_tokens=20, output_tokens=5), stop_sequence=None,
                        stop_reason="tool_use" if tool else "end_turn")
        self.send_response(200)
        if not request.get("stream"):
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(response).encode())
            return
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()

        def event(kind, **fields):
            self.wfile.write(f"event: {kind}\ndata: {json.dumps(dict(type=kind, **fields))}\n\n".encode())

        event("message_start", message=dict(response, content=[], stop_reason=None))
        event("content_block_start", index=0, content_block=dict(block, input={}) if tool else dict(block, text=""))
        event("content_block_delta", index=0, delta=(dict(type="input_json_delta", partial_json=json.dumps(tool[1]))
                                                   if tool else dict(type="text_delta", text=block["text"])))
        event("content_block_stop", index=0)
        event("message_delta", delta=dict(stop_reason=response["stop_reason"], stop_sequence=None),
              usage=dict(output_tokens=5))
        event("message_stop")
        if notice:
            self.server.events.put(notice)


def isolate(port):
    """Limit outbound connections to the fake model and local SAMS sockets, excluding account data."""

    blocked = " ".join(f"(subpath {json.dumps(str(Path.home() / name))})"
                       for name in (".claude", ".claude.json", ".codex", "Library/Keychains"))
    return (f'(version 1)(allow default)(deny network-outbound)(allow network-outbound (remote ip "localhost:{port}"))'
            '(allow network-outbound (remote unix-socket (path-regex #"^/private/tmp/sams-[0-9a-f]+/relay$")))'
            f'(deny file-read* file-write* {blocked})(deny process-exec (literal "/usr/bin/security"))'
            '(deny mach-lookup (global-name "com.apple.securityd"))')


@unittest.skipUnless(os.environ.get("SAMS_TEST_CLAUDE") == "1" and sys.platform == "darwin"
                     and os.access(SANDBOX, os.X_OK) and shutil.which("claude"),
                     "requires opt-in, installed Claude Code and macOS sandbox-exec")
class ClaudeTerminal(Exchange):
    continuous = True

    def setUp(self):
        profile = tempfile.TemporaryDirectory(dir="/private/tmp")
        self.addCleanup(profile.cleanup)
        home = Path(profile.name)
        project = home / "project"
        project.mkdir()
        self.root = home / "SAMS conversation"
        cfg = home / ".claude"
        cfg.mkdir()
        (cfg / ".claude.json").write_text(json.dumps(dict(
            hasCompletedOnboarding=True, theme="dark",
            projects={str(project): dict(hasTrustDialogAccepted=True, hasCompletedProjectOnboarding=True)})))
        # Serve candidate bytes from a private marketplace, including unpinned development changes.
        market = cfg / "plugins/marketplaces/sams"
        plugin = market / "plugins/sams"
        shutil.copytree(PLUGIN, plugin, ignore=shutil.ignore_patterns("__pycache__"))
        if not self.continuous:
            (plugin / "monitors/monitors.json").unlink()
        files = software.checkout(SCRIPTS.parent)
        for name, payload in files.items():
            path = market / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(payload)
        setup = plugin / "skills/sams-setup/scripts/setup.py"
        setup.with_name("software.json").write_text(json.dumps([dict(commit="a" * 40, sha256=software.digest(files))]))
        server = ThreadingHTTPServer(("127.0.0.1", 0), Model)
        self.addCleanup(server.server_close)
        self.events = server.events = queue.Queue()
        self.calls = server.calls = []
        server.continuous = self.continuous
        server.actions = {name: shlex.join(["python3", "-IB", str(self.root / "scripts/mailbox.py"),
                                           name, "--self", "b"]) for name in ("pause", "resume", "start")}
        server.actions["permit"] = shlex.join(["python3", "-ISB", str(setup), "permit", str(self.root), "b"])
        server.actions["upgrade"] = shlex.join(["python3", "-ISB", str(setup), "upgrade", str(self.root), "b",
                                                "--rearm"])
        self.market, self.pins = market, setup.with_name("software.json")
        server.setup = shlex.join(["python3", "-ISB", str(setup), "create", str(self.root), "b", "a", "--monitor", "claude"])
        watch = ["python3", str(self.root / "scripts/watch_inbox.py"), "--recipient", "b"]
        server.watch = shlex.join([*watch, "--claude"])
        server.wait = shlex.join([*watch, "--claude-wait-auto"])
        server.verify = shlex.join(["python3", str(self.root / "scripts/mailbox.py"), "status", "--self", "b",
                                    "--watcher", "--wait"])
        server.check = shlex.join(["python3", str(self.root / "scripts/mailbox.py"), "--root", str(self.root),
                                   "check", "--self", "b", "--describe", "--read", "--if-watcher"])
        (cfg / "settings.json").write_text(json.dumps(dict(
            permissions=dict(allow=[f"Bash({server.setup})", f"Bash({server.watch})", f"Bash({server.wait})", f"Bash({server.verify})",
                                    f"Bash({server.check} *)", f"Skill({SKILL})", f"Skill({PERMIT})",
                                    *(f"Bash({cmd})" for cmd in server.actions.values())]))))
        port = self.port = server.server_port
        self.env = dict(HOME=str(home), CLAUDE_CONFIG_DIR=str(cfg), TMPDIR=str(home), PWD=str(project),
                        PATH=os.defpath + ":/opt/homebrew/bin:/usr/local/bin",
                        SHELL="/bin/bash" if self.continuous else "/bin/zsh", ZDOTDIR=str(home),
                        TERM="xterm-256color", LANG="en_US.UTF-8", GIT_ALLOW_PROTOCOL="", GIT_CONFIG_GLOBAL=os.devnull,
                        GIT_CONFIG_NOSYSTEM="1", ANTHROPIC_AUTH_TOKEN="synthetic", ANTHROPIC_BASE_URL=f"http://127.0.0.1:{port}",
                        CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1", CLAUDE_CODE_DISABLE_AUTO_MEMORY="1")
        session = str(uuid.uuid4())
        # Plugin monitors only run in interactive mode. See https://code.claude.com/docs/en/plugins/components#monitors.
        self.master, slave = pty.openpty()
        command = [SANDBOX, "-p", isolate(port), shutil.which("claude"), "--plugin-dir", str(plugin),
                   "--session-id", session, "--model", "claude-sonnet-4-6", "--setting-sources", "user",
                   "--permission-mode", "default"]
        try:
            fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 165, 0, 0))
            self.cli = subprocess.Popen(command, env=self.env, cwd=project, stdin=slave, stdout=slave,
                                        stderr=slave, preexec_fn=controlling_terminal)
        except BaseException:
            os.close(self.master)
            raise
        finally:
            os.close(slave)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        self.addCleanup(self.stop)
        self.terminal = bytearray()
        self.until(lambda: "❯".encode() in self.terminal, "Claude prompt")
        os.write(self.master, PROMPT.encode())
        time.sleep(0.2)
        os.write(self.master, b"\r")
        self.until(lambda: not self.events.empty(), "skill and Bash")
        kind, output = self.events.get_nowait()
        self.assertEqual(kind, "verified", output)
        self.assertLessEqual(server.setup_bytes, 1024)
        self.assertEqual(self.calls, ["Skill"] + ["Bash"] * (1 if self.continuous else 4))
        status = json.loads(output.splitlines()[0])
        self.assertEqual((status["state"], status.get("owner"), status.get("waiterMode")),
                         ("running", "match", "continuous" if self.continuous else "once"), output)
        # This environment is only for the test's status and stale-command probes.
        # The real detector, waiter and guarded intake inherit identity from Claude.
        self.env.update(CLAUDE_CODE_SESSION_ID=session, CLAUDE_PID=str(self.cli.pid))

    def pump(self):
        if select.select([self.master], [], [], 0.1)[0]:
            try:
                data = os.read(self.master, 65536)
                self.terminal.extend(data)
                if b"\x1b[6n" in data:
                    os.write(self.master, b"\x1b[1;1R")
            except OSError:
                return

    def until(self, condition, phase):
        deadline = time.monotonic() + 12
        while True:
            # M46. The exit predicate and the early-exit check must see the
            # same process snapshot, even when /exit skips the confirmation.
            exited = self.cli.poll() is not None
            if condition():
                return
            if time.monotonic() > deadline or exited:
                self.fail(f"{phase}: Claude exit {self.cli.returncode}, terminal tail {bytes(self.terminal[-400:])!r}")
            self.pump()

    def stop(self):
        job = self.cli
        if job.poll() is None:
            # Drain the terminal during teardown. Exiting foreground jobs can block on a full macOS PTY.
            os.write(self.master, b"\x03\x03")
            deadline = time.monotonic() + 2
            while job.poll() is None and time.monotonic() < deadline:
                self.pump()
        os.close(self.master)
        try:
            job.wait(timeout=2)
        except subprocess.TimeoutExpired:
            job.terminate()
            try:
                job.wait(timeout=2)
            except subprocess.TimeoutExpired:
                job.kill()
                job.wait(timeout=2)

    def status(self):
        return json.loads(subprocess.check_output([sys.executable, "-B", "scripts/mailbox.py", "status",
                                                 "--self", "b", "--watcher", "--notices"],
                                                cwd=self.root, env=self.env, timeout=5))

    def jobs(self):
        # Snapshot descendants before exit. Reparented shells won't appear under Claude afterward.
        rows = subprocess.check_output(["ps", "-ax", "-o", "pid=,ppid=,ucomm="], text=True, timeout=5)
        tasks = {}
        for line in rows.splitlines():
            pid, parent, name = line.split(maxsplit=2)
            tasks[int(pid)] = (int(parent), name.lower())
        children = {self.cli.pid}
        while True:
            found = {pid for pid, (parent, _) in tasks.items() if parent in children} - children
            if not found:
                break
            children.update(found)
        jobs = {pid for pid in children if tasks[pid][1].startswith(("python", "zsh", "bash", "sh"))}
        status = self.status()
        if self.continuous:
            # The foreground Bash command has returned. Both workers are owned
            # by the authenticated relay session and must still exit with it.
            for pid in (status["pid"], status["waiterPid"]):
                self.assertTrue(tasks[pid][1].startswith("python"), tasks[pid])
                jobs.add(pid)
        self.assertTrue({status["pid"], status["waiterPid"]} <= jobs)
        self.assertGreaterEqual(sum(tasks[pid][1].startswith("python") for pid in jobs), 3 if self.continuous else 2)
        return jobs

    def exit_cli(self, command, *, jobs=None):
        if jobs is None:
            jobs = self.jobs()
        if command == "crash":
            self.cli.kill()
        else:
            if command == "Ctrl-C":
                os.write(self.master, b"\x03")
                time.sleep(.3)
                os.write(self.master, b"\x03")
            else:
                os.write(self.master, b"/exit")
                time.sleep(.3)
                os.write(self.master, b"\r")
            self.until(lambda: b"Exit and stop tasks" in self.terminal or self.cli.returncode is not None, "exit")
            if self.cli.poll() is None:
                os.write(self.master, b"\r")
        # macOS can block even a dying foreground job on an undrained terminal.
        end = time.monotonic() + 6
        while self.cli.poll() is None and time.monotonic() < end:
            self.pump()
        self.assertEqual(self.cli.poll(), -signal.SIGKILL if command == "crash" else 0)
        assert_released(self, self.status, jobs)


class ClaudeExitRace(unittest.TestCase):
    def test_exit_observed_on_first_poll_satisfies_wait_before_cleanup(self):
        terminal = ClaudeTerminal()
        terminal.terminal = bytearray()
        terminal.cli = Mock(returncode=None)

        def finish():
            terminal.cli.returncode = 0
            return 0

        terminal.cli.poll.side_effect = finish
        terminal.until(lambda: terminal.cli.returncode is not None, "exit")
        terminal.cli.poll.assert_called_once_with()


class ClaudeFallback(ClaudeTerminal):
    continuous = False

    def test_clear_does_not_transfer_a_fallback_watcher_and_exit_releases_it(self):
        previous = self.status()
        os.write(self.master, b"/clear")
        time.sleep(.3)
        os.write(self.master, b"\r")
        end = time.monotonic() + 2
        while time.monotonic() < end:
            self.pump()
        os.write(self.master, b"Read watcher status")
        time.sleep(.3)
        os.write(self.master, b"\r")
        self.until(lambda: not self.events.empty(), "new session ownership")
        kind, output = self.events.get_nowait()
        self.assertEqual(kind, "verified", output)
        now = json.loads(next(line for line in output.splitlines() if line.startswith('{"state"')))
        self.assertEqual((now["pid"], now["owner"]), (previous["pid"], "different"))
        self.exit_cli("/exit")

    def test_process_loss_releases_fallback_jobs(self):
        self.exit_cli("crash")


class ClaudeDelivery(ClaudeTerminal):
    def command_result(self, prompt):
        self.pump()
        os.write(self.master, prompt.encode())
        time.sleep(.3)
        os.write(self.master, b"\r")
        self.until(lambda: not self.events.empty(), prompt)
        kind, output = self.events.get_nowait()
        self.assertEqual(kind, "session", output)
        return output

    def test_owner_permit_survives_a_real_clear_and_new_monitor(self):
        self.assertIn("PERMITTED\tb", self.command_result("SAMS permit")[1])
        initial = self.status()
        jobs = [initial["pid"], initial["waiterPid"]]
        os.write(self.master, b"/clear")
        time.sleep(.3)
        os.write(self.master, b"\r")
        self.until(lambda: self.status()["state"] == "stopped", "release before replacing the monitor")
        assert_released(self, self.status, jobs)
        self.assertIsNone(self.cli.poll())
        key = self.action("send", "--to", "b", "--subject", "New review", who="a", body=b"Review").split("\t")[1]
        result = self.command_result("Start SAMS")[1]
        self.assertIn("OWNER_PERMIT\tfrom=a\t", result)
        self.assertIn(key, result)
        current = json.loads(result.split("MONITORING\t")[1].splitlines()[0])
        self.assertEqual((current["owner"], current["waiterMode"]), ("match", "continuous"))
        self.assertEqual(current["pid"], self.status()["pid"])
        self.assertEqual(self.calls, ["Skill", "Bash"] * 3)
        key = self.action("send", "--to", "b", "--subject", "Second review", who="a", body=b"Review").split("\t")[1]
        self.until(lambda: not self.events.empty(), "new session wake")
        turn, check = self.events.get_nowait()
        self.assertIsNotNone(check, turn)
        self.until(lambda: not self.events.empty(), "new session intake")
        output = "\n".join(item.get("content", "") for item in self.events.get_nowait())
        self.assertIn("OWNER_PERMIT\tfrom=a\t", output)
        self.assertIn(key, output)
        self.assertIn("NEW\t1", output)
        self.assertEqual(self.calls, ["Skill", "Bash"] * 3 + ["Bash"])
        self.exit_cli("/exit")

    def test_one_upgrade_and_rearm_call_after_clear_restores_both_jobs_and_receives_once(self):
        first = self.status()
        os.write(self.master, b"/clear")
        time.sleep(.3)
        os.write(self.master, b"\r")
        self.until(lambda: self.status()["state"] == "stopped", "release before replacing the monitor")
        assert_released(self, self.status, [first["pid"], first["waiterPid"]])
        payload = self.action("send", "--to", "b", "--subject", "During gap", who="a", body=b"Review").split("\t")[1]
        with (self.market / "scripts/mailbox_cli.py").open("a") as source:
            source.write("\n# New pinned revision\n")
        pin = dict(commit="b" * 40, sha256=software.digest(software.checkout(self.market)))
        self.pins.write_text(json.dumps([pin] + json.loads(self.pins.read_text())))
        result = self.command_result("upgrade")[1]
        self.assertIn("VERIFIED\t", result)
        self.assertIn("NEW\t1", result)
        self.assertIn(payload, result)
        after = json.loads(result.split("MONITORING\t")[1].splitlines()[0])
        self.assertEqual((after["owner"], after["waiterMode"], after["stateWrite"]), ("match", "continuous", "ok"))
        for field in ("pid", "waiterPid"):
            self.assertEqual(after[field], self.status()[field])
        self.assertEqual(self.calls, ["Skill", "Bash", "Bash"])
        arrival = self.action("send", "--to", "b", "--subject", "Follow-up", who="a", body=b"New").split("\t")[1]
        self.until(lambda: not self.events.empty(), "post-upgrade wake")
        turn, check = self.events.get_nowait()
        self.assertIsNotNone(check, turn)
        self.until(lambda: not self.events.empty(), "post-upgrade intake")
        output = "\n".join(item.get("content", "") for item in self.events.get_nowait())
        self.assertIn(arrival, output)
        self.assertIn("NEW\t1", output)
        self.assertEqual(self.calls, ["Skill", "Bash", "Bash", "Bash"])
        self.exit_cli("/exit")

    def test_one_tool_per_pause_and_resume_recovers_a_waiting_review(self):
        def action(name):
            command, result = self.command_result(name)
            self.assertLessEqual(len(result.encode()), 9216 if name == "resume" else 1024)
            # Interactive Claude can append its own token reminder to a Bash
            # result. Count it above and accept only that precise envelope.
            payload = re.sub(r"\n\n<system-reminder>\n<total_tokens>\d+ tokens left</total_tokens>\n</system-reminder>\Z",
                             "", result)
            check_session("claude", name, command, payload, script=str(self.root / "scripts/mailbox.py"),
                          incoming=name == "resume")
            return result

        self.assertIn("PAUSED\tstopped", action("pause"))
        self.assertEqual(self.status(), {"state": "stopped", "paused": True})
        mid = self.action("send", "--to", "b", "--subject", "During pause", who="a", body=b"review").split("\t")[1]
        result = action("resume")
        self.assertIn("MONITORING\t", result)
        self.assertIn(mid, result)
        self.assertIn("NEW\t1", result)
        self.assertEqual(self.calls, ["Skill", "Bash", "Bash", "Bash"])
        self.exit_cli("/exit")

    def test_confirmed_exit(self):
        self.exit_cli("/exit")

    def test_confirmed_control_c(self):
        self.exit_cli("Ctrl-C")

    def test_process_loss_releases_plugin_jobs(self):
        self.exit_cli("crash")

    def test_interactive_resume_releases_jobs_from_the_previous_session(self):
        self.until(lambda: "waiterPid" in self.status(), "notification route")
        previous = self.status()
        self.assertEqual(previous["waiterMode"], "continuous")
        target = str(uuid.uuid4())
        env = self.env.copy()
        env.pop("CLAUDE_CODE_SESSION_ID")
        env.pop("CLAUDE_PID")
        # Create a real, unrelated session in the same disposable project so
        # /resume can switch to it without a session picker or user history.
        seed = subprocess.run([SANDBOX, "-p", isolate(self.port), shutil.which("claude"),
                               "--session-id", target, "--model", "claude-sonnet-4-6", "--setting-sources", "user",
                               "-p", "Synthetic resume target"], cwd=env["PWD"], env=env, stdin=subprocess.DEVNULL,
                              text=True, capture_output=True, timeout=30)
        self.assertEqual(seed.returncode, 0, seed.stderr)
        self.assertIn("READY", seed.stdout)
        os.write(self.master, f"/resume {target}".encode())
        time.sleep(0.3)
        os.write(self.master, b"\r")
        self.until(lambda: not (owner_alive(previous["waiterPid"]) or owner_alive(previous["pid"])),
                   "old Background Bash jobs stopped on /resume")
        self.assertIsNone(self.cli.poll(), "Claude exited instead of switching sessions")
        self.assertEqual(self.status()["state"], "stopped")
        self.assertTrue(self.events.empty())
        result = self.command_result("Start SAMS")[1]
        self.assertIn("MONITORING\t", result)
        current = json.loads(result.split("MONITORING\t")[1].splitlines()[0])
        self.assertEqual((current["owner"], current["waiterMode"]), ("match", "continuous"))
        self.assertNotEqual(current["pid"], previous["pid"])
        self.exit_cli("/exit")

    def test_two_idle_wakes_without_rearming(self):
        self.until(lambda: "waiterPid" in self.status(), "notification route")
        initial = self.status()
        self.assertEqual(initial["owner"], "match")
        self.assertEqual(initial["waiterMode"], "continuous")
        for i in range(2):
            # Leave a complete idle interval after each synthetic end_turn response.
            deadline = time.monotonic() + 1.5
            while time.monotonic() < deadline:
                self.pump()
            self.assertTrue(self.events.empty())
            mid = self.action("send", "--to", "b", "--subject", f"PRIVATE_SUBJECT_{i}", who="a",
                              body=b"PRIVATE_PAYLOAD").split("\t")[1]
            self.until(lambda: not self.events.empty(), "idle delivery")
            turn, check = self.events.get_nowait()
            self.assertIsNotNone(check, turn)
            self.assertNotIn("PRIVATE_", json.dumps(turn))
            self.assertEqual(json.dumps(turn).count("SAMS delivery for b."), 1, turn)
            self.until(lambda: not self.events.empty(), "guarded Bash result")
            result = "\n".join(item.get("content", "") for item in self.events.get_nowait())
            self.assertIn("NEW\t1\n", result)
            self.assertIn(mid, result)
            now = self.status()
            self.assertEqual((now["pid"], now["waiterPid"]), (initial["pid"], initial["waiterPid"]))
        proof = self.status()["notices"]
        self.assertEqual([(row["stage"], row["route"], row["new"]) for row in proof],
                         [("verified", "claude", 1)] * 2)
        jobs = [initial["pid"], initial["waiterPid"]]
        relay = self.jobs() - set(jobs)
        os.write(self.master, b"/clear")
        time.sleep(0.3)
        os.write(self.master, b"\r")
        self.until(lambda: not (owner_alive(initial["waiterPid"]) or owner_alive(initial["pid"])),
                   "both old Background Bash jobs stopped after /clear")
        self.assertIsNone(self.cli.poll(), "Claude exited instead of clearing its context")
        assert_released(self, self.status, jobs)
        mid = self.action("send", "--to", "b", "--subject", "After clear", who="a",
                          body=b"PRIVATE_PAYLOAD").split("\t")[1]
        stale = subprocess.run(shlex.split(check), env=self.env, cwd=self.root, capture_output=True, timeout=5)
        self.assertNotEqual(stale.returncode, 0)
        self.assertIn(b"Stale notice", stale.stderr)
        self.assertIn(mid, self.action("check"))
        self.assertTrue(self.events.empty(), "Unexpected delivery or task failure after /clear")
        self.exit_cli("/exit", jobs=relay)
