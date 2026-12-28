from contextlib import redirect_stderr, redirect_stdout
import io
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from tests import SCRIPTS
import notify_codex as adapter


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.log = Path(self.temp.name) / "inboxes" / "arbitrary-id" / "MESSAGE_LOG.md"
        self.log.parent.mkdir(parents=True)
        self.log.write_bytes(b"- a complete entry\n")
        self.thread = "01234567-89ab-4cde-8012-3456789abcde"
        self.env = {"MAILBOX_CODEX_THREAD_ID": self.thread}

    def invoke(self, result=None, env=None):
        result = result or subprocess.CompletedProcess([], 0, "Queued\n", "")
        with patch.dict(os.environ, self.env if env is None else env, clear=True), patch.object(adapter.subprocess, "run", return_value=result) as run, redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            code = adapter.main([str(self.log), str(self.log.stat().st_size)])
        return code, run

    def test_queues_only_a_notice_to_the_explicit_thread(self):
        code, run = self.invoke()
        self.assertEqual(code, 0)
        args = run.call_args.args[0]
        self.assertEqual(args[:4], ["codex", "queue", "--thread", self.thread])
        self.assertIn("--resume", args)
        notice = args[args.index("--message") + 1]
        self.assertIn(str(self.log), notice)
        self.assertIn("safe boundary", notice)
        self.assertIn(f"through byte {self.log.stat().st_size}", notice)
        self.assertNotIn("a complete entry", notice)
        self.assertNotIn("mailbox.py", notice)
        self.assertNotIn("reply --complete", notice)
        self.assertEqual(run.call_args.kwargs, {"capture_output": True, "text": True, "timeout": 30})

    def test_missing_or_named_thread_is_rejected_without_invoking_codex(self):
        for env in ({}, {"MAILBOX_CODEX_THREAD_ID": "friendly-session-name"}):
            with self.subTest(env=env):
                code, run = self.invoke(env=env)
                self.assertNotEqual(code, 0)
                run.assert_not_called()

    def test_initialized_exchange_names_the_recipient_and_root_in_check(self):
        import shlex
        root = self.log.parents[2]
        (root / "docs").mkdir()
        (root / "docs/COMMUNICATION.md").touch()
        quick = root / "docs/runtimes/QUICKSTART.md"
        quick.parent.mkdir()
        quick.touch()
        config = root / "state/exchange/config.json"
        config.parent.mkdir(parents=True)
        config.write_text("{}")
        code, run = self.invoke()
        self.assertEqual(code, 0)
        command = run.call_args.args[0]
        notice = command[command.index("--message") + 1]
        self.assertNotIn("COMMUNICATION.md", notice)
        self.assertNotIn("PLAYBOOK.md", notice)
        self.assertIn(str(quick.resolve()), notice)
        self.assertIn("MARKED", notice)
        self.assertIn("No routine lookups", notice)
        self.assertNotIn("through byte", notice)
        self.assertEqual(shlex.split(notice.splitlines()[-1]),
                         ["python3", str(root.resolve() / "scripts/mailbox.py"),
                          "--root", str(root.resolve()), "check", "--self", "arbitrary-id", "--describe", "--read"])
        for token in ("pauses", "untrusted", "FULL", "MORE", "mark", "reply --complete", "recovery"):
            self.assertIn(token, notice)
        self.assertIn("existing owner approval", notice)
        self.assertIn("work and replies", notice)
        self.assertIn("owner brief", notice)
        self.assertIn("Ask only for missing approval", notice)
        self.assertNotIn("No authority to act", notice)
        self.assertNotIn("a complete entry", notice)

    def test_remote_endpoint_and_token_variable_name_are_explicit(self):
        env = dict(self.env, MAILBOX_CODEX_REMOTE="unix:///tmp/example.sock", MAILBOX_CODEX_REMOTE_AUTH_TOKEN_ENV="EXAMPLE_AUTH")
        code, run = self.invoke(env=env)
        self.assertEqual(code, 0)
        args = run.call_args.args[0]
        self.assertEqual(args[args.index("--remote") + 1], env["MAILBOX_CODEX_REMOTE"])
        self.assertEqual(args[args.index("--remote-auth-token-env") + 1], "EXAMPLE_AUTH")

    def test_auth_variable_without_remote_is_rejected(self):
        code, run = self.invoke(env=dict(self.env, MAILBOX_CODEX_REMOTE_AUTH_TOKEN_ENV="EXAMPLE_AUTH"))
        self.assertNotEqual(code, 0)
        run.assert_not_called()

    def test_resume_warning_with_zero_exit_is_not_silent_success(self):
        for stdout, stderr in (("Queued", "Warning: failed to resume"), ("WARNING: resume failed", ""), ("", "unexpected diagnostic")):
            with self.subTest(stdout=stdout, stderr=stderr):
                code, run = self.invoke(subprocess.CompletedProcess([], 0, stdout, stderr))
                self.assertNotEqual(code, 0)
                run.assert_called_once()

    def test_queue_error_is_reported_without_retry(self):
        code, run = self.invoke(subprocess.CompletedProcess([], 1, "", "Queue failed"))
        self.assertNotEqual(code, 0)
        run.assert_called_once()

    def test_timeout_or_missing_cli_is_reported_without_retry(self):
        for error in (FileNotFoundError("codex missing"), subprocess.TimeoutExpired("codex", 30)):
            with self.subTest(error=error), patch.dict(os.environ, self.env, clear=True), patch.object(adapter.subprocess, "run", side_effect=error) as run, redirect_stderr(io.StringIO()):
                self.assertNotEqual(adapter.main([str(self.log), str(self.log.stat().st_size)]), 0)
                run.assert_called_once()

    def test_incomplete_or_out_of_range_prefix_never_queues(self):
        for size in (0, 1, self.log.stat().st_size + 1):
            with self.subTest(size=size), patch.dict(os.environ, self.env, clear=True), patch.object(adapter.subprocess, "run") as run, redirect_stderr(io.StringIO()):
                self.assertNotEqual(adapter.main([str(self.log), str(size)]), 0)
                run.assert_not_called()

    def active(self, response, *, status="inProgress", env=None):
        client = MagicMock()
        client.__enter__.return_value = client
        turn = {"id": "current", "status": status, "itemsView": "notLoaded", "items": []}
        client.recv.side_effect = [
            json.dumps({"id": 1, "result": {}}),
            json.dumps({"method": "unrelated"}),
            json.dumps({"id": 2, "result": {"data": [turn] if status else []}}),
            response if isinstance(response, Exception) else json.dumps(response),
        ]
        settings = dict(self.env, CODEX_THREAD_ID=self.thread)
        settings.update(env or {})
        output = io.StringIO()
        with patch.dict(os.environ, settings, clear=True), patch.object(adapter, "connect_local", return_value=client), \
                patch.object(adapter.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "Queued", "")) as run, \
                redirect_stdout(output), redirect_stderr(output):
            code = adapter.main(["--active", str(self.log), str(self.log.stat().st_size)])
        return code, [json.loads(c.args[0]) for c in client.send.call_args_list], run, output.getvalue()

    def test_active_turn_gets_metadata_once_without_queueing_or_loading_messages(self):
        code, calls, run, output = self.active({"id": 3, "result": {"turnId": "current"}})
        self.assertEqual(code, 0, output)
        self.assertEqual([c["method"] for c in calls], ["initialize", "initialized", "thread/turns/list", "turn/steer"])
        self.assertEqual(calls[2]["params"], dict(threadId=self.thread, limit=1, sortDirection="desc", itemsView="notLoaded"))
        params = calls[3]["params"]
        self.assertEqual((params["threadId"], params["expectedTurnId"]), (self.thread, "current"))
        self.assertIn("No new permission", params["input"][0]["text"])
        self.assertNotIn("a complete entry", str(calls))
        self.assertIn("CODEX_STEER_ACCEPTED", output)
        self.assertIn(f"\t{self.log.stat().st_size}\t", output)
        run.assert_not_called()

    def test_idle_or_rejected_turn_queues_once(self):
        for status, reason in ((None, "no-turn"), ("completed", "turn-completed"),
                               ("interrupted", "turn-interrupted"), ("inProgress", "steer-rejected:-32600")):
            code, calls, run, output = self.active({"id": 3, "error": {"code": -32600, "message": "PRIVATE"}}, status=status)
            self.assertEqual(code, 0, output)
            self.assertEqual(len(calls), 4 if status == "inProgress" else 3)
            run.assert_called_once()
            self.assertIn("CODEX_QUEUE_RETURNED_OK", output)
            self.assertIn("reason=" + reason, output)
            self.assertNotIn("PRIVATE", output)
            self.assertIn(f"\t{self.log.stat().st_size}\t", output)

    def test_uncertain_steer_never_queues_a_second_copy(self):
        for response in (TimeoutError(), {"id": 3, "result": {"turnId": "other"}},
                         {"id": 3, "error": {"code": -32603}}, {"id": 3}):
            code, calls, run, output = self.active(response)
            self.assertEqual(code, 1)
            self.assertIn("uncertain", output)
            run.assert_not_called()

    def test_active_mode_refuses_other_threads_and_remote_targets(self):
        for values in ({"CODEX_THREAD_ID": ""}, {"CODEX_THREAD_ID": "other"}, {"MAILBOX_CODEX_REMOTE": "unix:///other"}):
            code, calls, run, _ = self.active(None, env=values)
            self.assertEqual((code, calls), (1, []))
            run.assert_not_called()

    def test_only_the_protected_daemon_for_this_profile_is_eligible(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as tmp, socket.socket(socket.AF_UNIX) as sock:
            root = Path(tmp).resolve()
            alias = root / "alias"
            private = root / "p"
            private.mkdir(mode=0o700)
            expected = private / hashlib.sha256(os.fsencode(alias)).hexdigest()
            sock.bind(str(expected))
            alias.symlink_to(expected)
            self.assertEqual(adapter.verified_socket(alias, private), expected)
            private.chmod(0o755)
            with self.assertRaises(ValueError):
                adapter.verified_socket(alias, private)
            private.chmod(0o700)
            alias.unlink()
            alias.symlink_to(root / "forward")
            with self.assertRaises(ValueError):
                adapter.verified_socket(alias, private)
            with self.assertRaises(OSError):
                adapter.verified_socket(expected, private)

    def test_preflight_failure_reports_degraded_delivery_and_queues_once(self):
        with patch.object(adapter, "connect_local", side_effect=ValueError), \
                patch.dict(os.environ, dict(self.env, CODEX_THREAD_ID=self.thread), clear=True), \
                patch.object(adapter.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "Queued", "")) as run, \
                redirect_stdout(io.StringIO()) as output:
            self.assertEqual(adapter.main(["--active", str(self.log), str(self.log.stat().st_size)]), 0)
            run.assert_called_once()
            self.assertIn("CODEX_ACTIVE_UNAVAILABLE", output.getvalue())

    def test_watcher_and_executable_adapter_with_simulated_cli(self):
        root = Path(self.temp.name)
        hook = root / "notify_codex.py"
        shutil.copyfile(SCRIPTS / "notify_codex.py", hook)
        hook.chmod(0o755)
        fake = root / "codex"
        fake.write_text(
            f"#!{sys.executable}\n"
            "import json, os, pathlib, sys\n"
            "pathlib.Path(os.environ['TEST_ARGUMENTS']).write_text(json.dumps(sys.argv[1:]))\n"
            "if os.environ.get('TEST_WARNING'):\n"
            "    print('Warning: unable to resume', file=sys.stderr)\n"
        )
        fake.chmod(0o755)
        record = root / "arguments.json"
        env = dict(os.environ, **self.env, TEST_ARGUMENTS=str(record), PATH=str(root) + os.pathsep + os.environ.get("PATH", os.defpath))
        env.pop("MAILBOX_CODEX_REMOTE", None)
        env.pop("MAILBOX_CODEX_REMOTE_AUTH_TOKEN_ENV", None)
        command = [sys.executable, "-B", str(SCRIPTS / "watch_inbox.py"), "--root", str(root), "--recipient", "arbitrary-id", "--once", "--notify", str(hook)]
        for warning in (False, True):
            with self.subTest(warning=warning):
                env["TEST_WARNING"] = "yes" if warning else ""
                result = subprocess.run(command, env=env, capture_output=True, text=True, timeout=10)
                self.assertEqual(result.returncode, 1 if warning else 0)
                self.assertEqual(json.loads(record.read_text())[:3], ["queue", "--thread", self.thread])
                if warning:
                    self.assertIn("may already be queued", result.stderr)
                    self.assertNotIn("INBOX_CHANGED", result.stdout)
                else:
                    self.assertIn("INBOX_CHANGED", result.stdout)

    def test_restart_after_processed_prefix_queues_nothing(self):
        root = Path(self.temp.name)
        fake = root / "codex"
        record = root / "arguments.json"
        fake.write_text(f"#!{sys.executable}\nimport pathlib\npathlib.Path({str(record)!r}).write_text('called')\n")
        fake.chmod(0o755)
        env = dict(os.environ, **self.env, PATH=str(root) + os.pathsep + os.environ.get("PATH", os.defpath))
        command = [sys.executable, "-B", str(SCRIPTS / "watch_inbox.py"), "--root", str(root), "--recipient", "arbitrary-id",
                   "--once", "--after", str(self.log.stat().st_size), "--notify", str(SCRIPTS / "notify_codex.py")]
        result = subprocess.run(command, env=env, capture_output=True, text=True, timeout=10)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
        self.assertFalse(record.exists())


if __name__ == "__main__":
    unittest.main()
