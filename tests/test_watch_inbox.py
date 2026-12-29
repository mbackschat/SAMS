from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import select
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from tests import SCRIPTS
from tests.test_mailbox import Exchange
import watch_inbox as watch


class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.log = Path(self.directory.name) / "MESSAGE_LOG.md"
        self.monitor = watch.Monitor(self.log)
        self.notify = Mock()

    def poll(self):
        self.monitor.poll(self.notify)

    @unittest.skipUnless(hasattr(select, "kqueue"), "native kqueue")
    def test_native_arrival_wakes_before_safety_poll_even_for_lazy_stream(self):
        log = Path(self.directory.name).resolve() / "inboxes" / "receiver" / "sender" / "MESSAGE_LOG.md"
        monitor = watch.Monitor(log)
        for create in (True, False):
            with watch.local_events([log]) as events:
                monitor.poll(self.notify)
                if create:
                    log.parent.mkdir(parents=True)
                with log.open("ab") as out:
                    out.write(b"- event\n")
                self.assertTrue(events.control(None, 1, 0.5))
            monitor.poll(self.notify)
        self.assertEqual(self.notify.call_count, 2)

    def test_event_failure_falls_back_to_bounded_poll(self):
        with patch.object(watch.select, "kqueue", create=True, side_effect=OSError), \
                patch.object(watch, "sleep") as pause:
            with watch.local_events([self.log]) as events:
                watch.wait_for_change(events, 2)
            pause.assert_called_once_with(2)

    def test_absent_empty_and_header_only_logs_are_silent(self):
        self.poll()
        self.log.write_bytes(b"")
        self.poll()
        self.log.write_bytes(b"# Messages\n")
        self.poll()
        self.notify.assert_not_called()

    def test_existing_backlog_announced_once_until_restart(self):
        self.log.write_bytes(b"- first\n")
        self.poll()
        self.poll()
        self.notify.assert_called_once_with(self.log, 8)
        watch.Monitor(self.log).poll(self.notify)
        self.assertEqual(self.notify.call_count, 2)

    def test_partial_entry_waits_for_newline(self):
        self.log.write_bytes(b"- first")
        self.poll()
        self.notify.assert_not_called()
        self.log.write_bytes(b"- first\n")
        self.poll()
        self.notify.assert_called_once_with(self.log, 8)

    def test_append_batches_one_notice_and_leaves_partial_tail_pending(self):
        self.log.write_bytes(b"- first\n")
        self.poll()
        self.log.write_bytes(b"- first\n- second\n- third\n- fourth")
        self.poll()
        self.poll()
        self.assertEqual(self.notify.call_count, 2)
        self.log.write_bytes(b"- first\n- second\n- third\n- fourth\n")
        self.poll()
        self.assertEqual(self.notify.call_count, 3)

    def test_entries_are_lf_delimited_so_bare_cr_starts_no_entry(self):
        self.log.write_bytes(b"plain\r- phantom\n")
        self.poll()
        self.notify.assert_not_called()
        both = b"plain\r- phantom\n- crlf entry\r\n"
        self.log.write_bytes(both)
        self.poll()
        self.notify.assert_called_once_with(self.log, len(both))

    def test_rewrite_truncation_and_removal_stop_instead_of_losing_work(self):
        for replacement in (b"- other\n", b"", None):
            with self.subTest(replacement=replacement):
                self.log.write_bytes(b"- first\n")
                monitor = watch.Monitor(self.log)
                monitor.poll(self.notify)
                if replacement is None:
                    self.log.unlink()
                else:
                    self.log.write_bytes(replacement)
                with self.assertRaises(watch.LogChanged):
                    monitor.poll(self.notify)

    def test_failed_notification_does_not_advance_progress(self):
        self.monitor.fast = True
        self.log.write_bytes(b"- first\n")
        with self.assertRaises(RuntimeError):
            self.monitor.poll(Mock(side_effect=RuntimeError("delivery failed")))
        self.poll()
        self.notify.assert_called_once_with(self.log, 8)

    def test_fast_local_checks_skip_unchanged_bytes_but_reverify_periodically(self):
        self.log.write_bytes(b"- first\n")
        self.monitor.fast = True
        read = Path.read_bytes
        with patch.object(watch, "monotonic", side_effect=[0, 2, 30, 32]), \
                patch.object(Path, "read_bytes", autospec=True, side_effect=read) as reads:
            self.poll()
            self.poll()
            self.assertEqual(reads.call_count, 1)
            self.poll()
            self.assertEqual(reads.call_count, 2)
            self.log.write_bytes(b"- first\n- second\n")
            self.poll()
            self.assertEqual(self.notify.call_count, 2)

    def test_short_polling_is_limited_to_default_local_state_watchers(self):
        for storage, interval, expected in (("local", None, 2), ("git", None, 2),
                                            ("remote", None, 30), ("local", 60, 60), (None, None, 30)):
            self.assertEqual(watch.poll_interval(storage, interval), expected)

    def test_explicit_hook_receives_arguments_without_shell_execution(self):
        with patch.object(watch.subprocess, "run") as run, patch("builtins.print"):
            watch.notify(self.log, 8, "/chosen/notify-program")
        run.assert_called_once_with(["/chosen/notify-program", str(self.log), "8"], check=True)

    def test_retry_only_when_python_could_not_start(self):
        with patch.object(watch.subprocess, "run") as run, patch.object(watch, "sleep"):
            run.side_effect = [FileNotFoundError(), None]
            with redirect_stderr(io.StringIO()):
                watch.run_hook(["python3", "-ISB", "hook"], "inbox", "8")
            self.assertEqual(run.call_count, 2)
            for command, error in ((["python3"], subprocess.CalledProcessError(1, ["python3"])),
                                   (["python3"], PermissionError()), ("/custom-hook", FileNotFoundError())):
                run.reset_mock()
                run.side_effect = error
                with self.subTest(command=command), self.assertRaises(type(error)):
                    watch.run_hook(command, "inbox", "8")
                run.assert_called_once()

    def test_dead_owner_stops_before_polling(self):
        with patch.object(watch, "owner_alive", return_value=False), patch.object(watch.Monitor, "poll") as poll:
            self.assertEqual(watch.main(["--root", self.directory.name, "--recipient", "project-one", "--owner-pid", "999999"]), 0)
        poll.assert_not_called()

    def test_legacy_claude_wait_stops_without_a_notice_when_the_cli_exits(self):
        seen = []

        def alive(pid):
            if pid == os.getpid():
                seen.append(pid)
                return len(seen) == 1
            return True

        with patch.dict(os.environ, CLAUDE_PID=str(os.getpid())), patch.object(watch, "owner_alive", alive), \
                patch.object(watch, "sleep", side_effect=[None, AssertionError("Owner lost")]) as delay, \
                redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()) as out:
            code = watch.main(["--root", self.directory.name, "--recipient", "project-one", "--until-notice"])
        self.assertEqual((code, out.getvalue()), (3, ""))
        delay.assert_called_once_with(2)

    def test_malformed_claude_pid_never_selects_a_process_group(self):
        for pid in ("-1", "0", "999999999999", "unknown"):
            with self.subTest(pid=pid), patch.dict(os.environ, CLAUDE_PID=pid), patch.object(os, "kill") as probe, \
                    redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                watch.main(["--root", self.directory.name, "--recipient", "project-one", "--until-notice"])
            probe.assert_not_called()

    def test_intervals_below_thirty_seconds_are_rejected(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as result:
            watch.main(["--recipient", "project-one", "--interval", "1"])
        self.assertEqual(result.exception.code, 2)

    def test_each_recipient_reads_only_its_own_mailbox(self):
        root = Path(self.directory.name)
        recipients = ("sender-one", "receiver-two", "participant_3")
        for recipient in recipients:
            mailbox = root / "inboxes" / recipient
            mailbox.mkdir(parents=True)
            log = mailbox / "MESSAGE_LOG.md"
            log.write_bytes(f"- for {recipient}\n".encode())
        for recipient in recipients:
            log = root / "inboxes" / recipient / "MESSAGE_LOG.md"
            with patch.object(watch, "notify") as notify:
                self.assertEqual(watch.main(["--once", "--root", str(root), "--recipient", recipient]), 0)
            notify.assert_called_once_with(log.resolve(), len(log.read_bytes()), None)

    def test_recipient_is_required_instead_of_assuming_a_project(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as result:
            watch.main(["--once"])
        self.assertEqual(result.exception.code, 2)

    def test_recipient_rejects_path_components_and_nonportable_names(self):
        invalid = ("", "..", "../peer", "/tmp/peer", "a/b", "a\\b", "two words", "UPPER", "-peer", "a" * 65)
        for recipient in invalid:
            with self.subTest(recipient=recipient), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as result:
                watch.main(["--once", f"--recipient={recipient}"])
            self.assertEqual(result.exception.code, 2)

    def test_container_exec_without_a_visible_parent_uses_container_lifetime(self):
        args = ["--root", self.directory.name, "--recipient", "test"]
        with patch.object(watch.os, "getppid", return_value=0), patch.object(watch, "owner_alive", return_value=False) as alive:
            self.assertEqual(watch.main([*args, "--once"]), 0)
            self.assertEqual(watch.main(args), 0)
            alive.assert_called_once_with(1)
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                watch.main([*args, "--owner-pid", "0"])

    def test_valid_missing_inbox_is_quiet_and_does_not_create_files(self):
        root = Path(self.directory.name)
        with patch.object(watch, "notify") as notify:
            self.assertEqual(watch.main(["--once", "--root", str(root), "--recipient", "new-project"]), 0)
        notify.assert_not_called()
        self.assertEqual(list(root.iterdir()), [])

    def test_notification_failure_exits_nonzero(self):
        root = Path(self.directory.name)
        mailbox = root / "inboxes" / "project-one"
        mailbox.mkdir(parents=True)
        (mailbox / "MESSAGE_LOG.md").write_bytes(b"- message\n")
        with patch.object(watch, "notify", side_effect=RuntimeError("hook failed")), patch("builtins.print"):
            self.assertEqual(watch.main(["--once", "--root", str(root), "--recipient", "project-one"]), 1)

    def test_option_errors_exit_two(self):
        for argv in (["--after", "-1"], ["--once", "--until-notice"],
                     ["--after", "0", "--after-state", "--once"], ["--after-state", "--after", "0", "--once"]):
            with self.subTest(argv=argv):
                with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as result:
                    watch.main(["--root", self.directory.name, "--recipient", "project-one", *argv])
                self.assertEqual(result.exception.code, 2)

    def test_relocated_install_uses_sams_folder_not_working_directory(self):
        root = Path(self.directory.name) / "arbitrary exchange folder"
        scripts = root / "scripts"
        scripts.mkdir(parents=True)
        (root / "docs").mkdir()
        (root / "docs/COMMUNICATION.md").write_text("# Shared instructions\n")
        installed = scripts / "watch_inbox.py"
        shutil.copyfile(SCRIPTS / "watch_inbox.py", installed)
        log = root / "inboxes" / "custom-id" / "MESSAGE_LOG.md"
        log.parent.mkdir(parents=True)
        log.write_bytes(b"- relocation witness\n")
        result = subprocess.run(
            [sys.executable, "-B", str(installed), "--recipient", "custom-id", "--once"],
            cwd=self.directory.name, capture_output=True, text=True, check=True,
        )
        self.assertEqual(result.stdout, f"INBOX_CHANGED\t{len(log.read_bytes())}\t{log.resolve()}\n")
        self.assertEqual(result.stderr, "")


class ProcessedPrefixTests(unittest.TestCase):
    """`--after` resumes detection after the bytes the agent has processed, so restarts do not replay them."""

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.log = self.root / "inboxes" / "project-one" / "MESSAGE_LOG.md"
        self.log.parent.mkdir(parents=True)
        self.first = b"# Messages\n- first\n"
        self.log.write_bytes(self.first)

    def run_main(self, *options, change=None, max_sleeps=3):
        """Run main() with simulated sleeps; the first sleep applies `change`, later ones end the loop."""
        sleeps = []

        def fake_sleep(seconds):
            sleeps.append(seconds)
            if change and len(sleeps) == 1:
                change()
            if len(sleeps) > max_sleeps:
                raise KeyboardInterrupt

        out, err = io.StringIO(), io.StringIO()
        with patch.object(watch, "sleep", side_effect=fake_sleep), patch.object(watch, "owner_alive", return_value=True), redirect_stdout(out), redirect_stderr(err):
            code = watch.main(["--root", str(self.root), "--recipient", "project-one", *options])
        return code, out.getvalue(), err.getvalue(), sleeps

    def notice(self, size):
        return f"INBOX_CHANGED\t{size}\t{self.log.resolve()}\n"

    def until_notice_output(self, out, size):
        """Split `--until-notice` stdout into its notice and the argv of the printed re-arm command."""
        notice, rearm = out.splitlines(keepends=True)
        self.assertEqual(notice, self.notice(size))
        label, instruction, command = rearm.rstrip("\n").split("\t")
        self.assertEqual(label, "NEXT")
        self.assertIn(str((self.root / "state" / "project-one.md").resolve()), instruction)
        return shlex.split(command)

    def assert_rearm_resumes_after(self, argv, size):
        # The oracle is behavioral: the printed command must target the same script and mailbox,
        # resume after `size`, and therefore wait silently instead of replaying processed entries.
        self.assertEqual(argv[:2], ["python3", str(Path(watch.__file__).resolve())])
        self.assertEqual(argv[argv.index("--after") + 1], str(size))
        with patch.object(watch, "sleep", side_effect=KeyboardInterrupt), patch.object(watch, "owner_alive", return_value=True), redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()):
            code = watch.main(argv[2:])
        self.assertEqual((code, out.getvalue()), (3, ""))

    def test_restart_after_processed_prefix_does_not_replay_it(self):
        self.assertEqual(self.run_main("--once", "--after", str(len(self.first)))[:2], (0, ""))
        self.assertEqual(self.run_main("--once")[:2], (0, self.notice(len(self.first))))

    def test_entries_beyond_processed_prefix_are_announced_at_once(self):
        self.log.write_bytes(self.first + b"- second\n")
        self.assertEqual(self.run_main("--once", "--after", str(len(self.first)))[:2], (0, self.notice(len(self.first) + 9)))

    def test_until_notice_waits_silently_then_exits_after_first_notice(self):
        appended = self.first + b"- second\n"
        code, out, err, sleeps = self.run_main("--until-notice", "--after", str(len(self.first)), change=lambda: self.log.write_bytes(appended))
        self.assertEqual((code, err, sleeps), (0, "", [30]))
        self.until_notice_output(out, len(appended))

    def test_until_notice_exits_at_once_for_unprocessed_backlog(self):
        code, out, err, sleeps = self.run_main("--until-notice")
        self.assertEqual((code, err, sleeps), (0, "", []))
        self.until_notice_output(out, len(self.first))

    def test_until_notice_prints_a_rearm_command_that_resumes_after_the_notice(self):
        appended = self.first + b"- second\n"
        self.log.write_bytes(appended)
        code, out, err, sleeps = self.run_main("--until-notice", "--after", str(len(self.first)))
        self.assertEqual(code, 0)
        self.assert_rearm_resumes_after(self.until_notice_output(out, len(appended)), len(appended))

    def test_stop_without_notice_prints_a_rearm_command_from_the_previous_count(self):
        code, out, err, sleeps = self.run_main("--until-notice", "--after", str(len(self.first)))
        self.assertEqual((code, out), (3, ""))
        label, command = err.splitlines()[-1].split("\t")
        self.assertEqual(label, "REARM")
        self.assert_rearm_resumes_after(shlex.split(command), len(self.first))

    def test_fixed_interval_survives_notice_and_interrupted_rearm(self):
        for offset in (0, len(self.first)):
            with self.subTest(offset=offset):
                code, out, err, _ = self.run_main("--until-notice", "--interval", "75.5", "--after", str(offset))
                self.assertEqual(code, 3 if offset else 0)
                command = shlex.split((err or out).splitlines()[-1].split("\t")[-1])
                self.assertIn("--interval", command)
                self.assertEqual(command[command.index("--interval") + 1], "75.5")

    def test_until_notice_stays_silent_on_unchanged_log_and_partial_entry(self):
        # The simulated interruption ends the wait, which --until-notice reports as exit 3.
        for change in (None, lambda: self.log.write_bytes(self.first + b"- partial")):
            with self.subTest(change=change):
                code, out, err, sleeps = self.run_main("--until-notice", "--after", str(len(self.first)), change=change)
                self.assertEqual((code, out, len(sleeps)), (3, "", 4))

    def test_until_notice_reports_a_stop_without_notice_as_exit_three(self):
        code, out, err, sleeps = self.run_main("--until-notice", "--after", str(len(self.first)))
        self.assertEqual((code, out), (3, ""))
        self.assertIn("without a notice", err)
        with patch.object(watch, "owner_alive", return_value=False), redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            code = watch.main(["--root", str(self.root), "--recipient", "project-one", "--after", str(len(self.first)), "--until-notice"])
        self.assertEqual((code, out.getvalue()), (3, ""))
        self.assertIn("without a notice", err.getvalue())

    def test_seeded_partial_entry_is_announced_once_its_newline_arrives(self):
        writes = iter([self.first + b"- second", self.first + b"- second\n"])
        sleeps = []

        def fake_sleep(seconds):
            sleeps.append(seconds)
            self.log.write_bytes(next(writes))

        with patch.object(watch, "sleep", side_effect=fake_sleep), patch.object(watch, "owner_alive", return_value=True), redirect_stdout(io.StringIO()) as out:
            code = watch.main(["--root", str(self.root), "--recipient", "project-one", "--after", str(len(self.first)), "--until-notice"])
        self.assertEqual((code, len(sleeps)), (0, 2))
        self.until_notice_output(out.getvalue(), len(self.first) + 9)

    def test_seeded_progress_survives_a_failed_notification(self):
        monitor = watch.Monitor(self.log)
        monitor.skip(len(self.first))
        self.log.write_bytes(self.first + b"- second\n")
        with self.assertRaises(RuntimeError):
            monitor.poll(Mock(side_effect=RuntimeError("hook failed")))
        deliver = Mock()
        monitor.poll(deliver)
        deliver.assert_called_once_with(self.log, len(self.first) + 9)

    def test_rewrite_of_processed_prefix_stops_without_notice(self):
        code, out, err, sleeps = self.run_main("--after", str(len(self.first)), change=lambda: self.log.write_bytes(b"# Messages\n- other\n- second\n"))
        self.assertEqual((code, out), (1, ""))
        self.assertIn("rewritten or truncated", err)

    def test_processed_prefix_must_be_a_complete_prefix_of_the_log(self):
        for after in (1, len(self.first) + 1):
            with self.subTest(after=after):
                code, out, err, sleeps = self.run_main("--after", str(after))
                self.assertEqual((code, out, sleeps), (1, "", []))
        self.log.unlink()
        code, out, err, sleeps = self.run_main("--once", "--after", "5")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("disappeared", err)

    def test_missing_log_without_processed_bytes_stays_quiet(self):
        self.log.unlink()
        self.assertEqual(self.run_main("--until-notice")[:2], (3, ""))


class StartupAnnouncementTests(Exchange):
    def run_watch(self, *options, announce=True, on_wait=None):
        out, err = io.StringIO(), io.StringIO()
        args = ["--root", str(self.root), "--recipient", "b", "--after-state", *options]
        if announce:
            args.append("--announce-start")
        waits = iter((True, False))

        def wait(*_):
            if on_wait:
                on_wait(out)
            if not next(waits, False):
                raise KeyboardInterrupt

        with patch.object(watch, "wait_for_change", side_effect=wait), \
                patch.object(out, "flush", wraps=out.flush), redirect_stdout(out), redirect_stderr(err):
            code = watch.main(args)
        return code, out.getvalue(), err.getvalue()

    def test_announces_locked_status_and_flushes_once_before_waiting(self):
        for options, mode, exit_code in (((), "detection", 0), (("--until-notice",), "exit", 3)):
            with self.subTest(mode=mode):
                def check(out):
                    status = json.loads(self.action("status", "--watcher"))
                    self.assertEqual((status["state"], status["pid"], status["mode"]), ("running", os.getpid(), mode))
                    payload = json.dumps(status, separators=(",", ":"))
                    self.assertEqual(out.getvalue(), f"MONITORING\t{payload}\n")
                    out.flush.assert_called_once_with()

                code, out, _ = self.run_watch(*options, on_wait=check)
                self.assertEqual(code, exit_code)
                self.assertEqual(len(out.splitlines()), 1)

    def test_default_startup_stays_quiet(self):
        self.assertEqual(self.run_watch(announce=False), (0, "", ""))

    def deny_registration_cleanup(self):
        registration = self.root / "state/b/watcher.json"
        original = Path.unlink

        def deny_record(path, *args, **kwargs):
            if path == registration:
                raise PermissionError(1, "Operation not permitted", str(path))
            return original(path, *args, **kwargs)

        return patch.object(Path, "unlink", deny_record)

    def test_denied_cleanup_does_not_hide_the_failed_scan_or_revive_the_watcher(self):
        registration = self.root / "state/b/watcher.json"

        def fail_scan(_):
            raise PermissionError(1, "Operation not permitted", "state/exchange/config.json")

        with self.deny_registration_cleanup():
            code, _, err = self.run_watch(on_wait=fail_scan)
        self.assertEqual(code, 1)
        self.assertRegex(err, r"Watcher stopped: .*config\.json")
        self.assertRegex(err, r"cleanup also failed: .*watcher\.json")
        self.assertTrue(registration.exists())
        self.assertEqual(json.loads(self.action("status", "--watcher")), {"state": "stopped"})
        self.assertEqual(self.run_watch(announce=False), (0, "", ""))
        self.assertFalse(registration.exists())

    def test_cleanup_error_alone_still_fails_the_job(self):
        with self.deny_registration_cleanup():
            code, _, err = self.run_watch()
        self.assertEqual(code, 1)
        self.assertRegex(err, r"Watcher stopped: .*watcher\.json")
        self.assertNotIn("also failed", err)

    def test_denied_registration_only_cleans_up_its_own_staging_file(self):
        registration = self.root / "state/b/watcher.json"
        registration.write_bytes(b"old")
        with patch.object(os, "replace", side_effect=PermissionError("publication denied")):
            with self.assertRaisesRegex(PermissionError, "publication denied"):
                with watch.locked_record(registration, {}):
                    self.fail("unpublished registration")
        self.assertEqual(registration.read_bytes(), b"old")
        self.assertFalse(list(registration.parent.glob(".watcher-*")))

    def test_first_scan_failure_does_not_announce(self):
        with patch.object(watch.Monitor, "scan", side_effect=watch.LogChanged("scan failed")):
            code, out, err = self.run_watch()
        self.assertEqual((code, out), (1, ""))
        self.assertIn("scan failed", err)

    def test_missing_registered_watcher_does_not_announce(self):
        with patch.object(watch, "register_watcher", return_value=watch.nullcontext()):
            code, out, err = self.run_watch()
        self.assertEqual((code, out), (1, ""))
        self.assertIn("watcher registration", err)

    def test_codex_announcement_reports_matching_owner(self):
        hook = Path(watch.__file__).with_name("notify_codex.py")
        with patch.dict(os.environ, {"CODEX_THREAD_ID": "current", "MAILBOX_CODEX_THREAD_ID": "current"}, clear=True):
            code, out, err = self.run_watch("--notify", str(hook))
        self.assertEqual((code, err), (0, ""))
        prefix, payload = out.split("\t", 1)
        status = json.loads(payload)
        self.assertEqual((prefix, status["owner"], status["mode"]), ("MONITORING", "match", "codex"))

    def test_codex_owner_mismatch_does_not_dispatch_first_scan_backlog(self):
        self.action("send", "--to", "b", "--subject", "Immediate", who="a", body=b"message")
        hook = Path(watch.__file__).with_name("notify_codex.py")
        with patch.dict(os.environ, {"CODEX_THREAD_ID": "current", "MAILBOX_CODEX_THREAD_ID": "other"}, clear=True), \
                patch.object(watch, "run_hook") as notify:
            code, out, err = self.run_watch("--notify", str(hook))
        notify.assert_not_called()
        self.assertEqual((code, out), (1, ""))
        self.assertIn("Codex watcher owner", err)

    def test_immediate_notice_exits_without_announcement(self):
        self.action("send", "--to", "b", "--subject", "Immediate", who="a", body=b"message")
        code, out, err = self.run_watch("--until-notice")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual([line.split("\t", 1)[0] for line in out.splitlines()], ["INBOX_CHANGED", "TAKE", "REARM"])

    def test_announcement_requires_persistent_state_watcher(self):
        for options in ((), ("--after", "0"), ("--after-state", "--once"),
                        ("--after-state", "--notice-json", "--runtime", "pi")):
            with self.subTest(options=options), redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as result:
                watch.main(["--recipient", "b", "--announce-start", *options])
            self.assertEqual(result.exception.code, 2)
            self.assertIn("--announce-start requires --after-state", err.getvalue())


if __name__ == "__main__":
    unittest.main()
