"""Exercise the agent's single-command lifecycle against real local processes."""

import json
import os
import select
import signal
import stat
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

from tests import SCRIPTS
from tests.test_mailbox import contents
from tests.test_unattended import CodexFixture


class SessionActions(CodexFixture):
    def launch(self, *options, env=None, action="start", who="b"):
        command = [sys.executable, "-IB", SCRIPTS / "mailbox.py", "--root", self.root,
                   action, "--self", who, *options]
        job = subprocess.Popen(command, env=env or self.env, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, bufsize=0)
        self.addCleanup(self.stop, job)
        return job

    def ready(self, job):
        lines = []
        end = time.monotonic() + 12
        while time.monotonic() < end and select.select([job.stdout], [], [], max(0, end - time.monotonic()))[0]:
            line = job.stdout.readline().decode()
            if not line:
                self.fail((lines, job.communicate(timeout=5)))
            if line.startswith("MONITORING\t"):
                return "".join(lines), json.loads(line.split("\t")[1])
            lines.append(line)
        self.fail(f"No verified startup. Received {lines}")

    def test_start_reuse_and_recover_pending_with_one_intake_and_no_duplicate_notice(self):
        prior = self.send()
        self.run_cli("take", "--self", "b")
        new = self.send()
        job = self.launch("--queue-only")
        output, status = self.ready(job)
        self.assertIn("NEW\t1", output)
        self.assertIn("PENDING\t2", output)
        for key in (prior, new):
            self.assertIn(key, output)
        self.assertEqual(output.count("FULL"), 2)
        self.assertEqual((status["state"], status["owner"], status["sessionGuard"], status["stateWrite"]),
                         ("running", "match", job.pid, "ok"))
        self.assertEqual(status["delivery"], "idle-only")
        before = self.record.read_bytes()
        again = self.launch()
        output, reuse = self.ready(again)
        self.assertEqual(again.wait(timeout=5), 0)
        self.assertTrue(reuse["reused"])
        self.assertEqual(reuse["pid"], status["pid"])
        self.assertIn("NEW\t0", output)
        self.assertIn("PENDING\t2", output)
        self.assertEqual(self.record.read_bytes(), before)
        self.assertFalse(self.queued.exists())
        later = self.send()
        self.expect(job, "CODEX_QUEUE_RETURNED_OK")
        self.assertEqual(self.queued.read_text().count("--if-watcher"), 1)
        self.assertIn(later, self.run_cli("check", "--self", "b", "--if-watcher", self.guard()))

    def test_stalled_first_scan_reports_confirmed_intake_without_readiness_or_replay(self):
        import codex_watch
        key = self.send()
        events = codex_watch.events

        def stalled(pipe, timeout):
            event = next(events(pipe, timeout))
            self.assertIn(key, event["startup"])
            yield event
            raise codex_watch.WatcherStalled()

        with patch.dict(os.environ, self.env, clear=True), patch.object(codex_watch, "events", stalled):
            output = self.action("start", "--queue-only", code=1)
        self.assertIn("Watcher stalled", self.err)
        self.assertIn("Reconcile pending", self.err)
        self.assertEqual(output.count("NEW\t1\n"), 1)
        self.assertIn(key, output)
        self.assertNotIn("MONITORING", output)
        self.assertFalse(self.queued.exists())
        self.assertEqual(json.loads(self.run_cli(*self.startup[:-1])), {"state": "stopped"})
        self.assertIn("NEW\t0\nPENDING\t1", self.run_cli("check", "--self", "b"))

    def test_failure_before_ready_never_implies_an_empty_inbox_or_successful_monitor(self):
        import codex_watch
        self.send()
        with patch.dict(os.environ, self.env, clear=True), patch.object(codex_watch, "events",
                                                                      side_effect=codex_watch.WatcherStalled):
            output = self.action("start", "--queue-only", code=1)
        self.assertNotIn("NEW\t", output)
        self.assertNotIn("MONITORING", output)
        self.assertIn("Intake may have advanced", self.err)
        self.assertIn("Reconcile pending", self.err)
        self.assertFalse(self.queued.exists())

    def test_guard_replacement_never_repeats_startup_or_takes_an_unseen_arrival(self):
        watcher = self.launch("--queue-only")
        _, start = self.ready(watcher)
        before = self.record.read_bytes()
        current = json.loads(self.run_cli(*self.startup[:-1]))
        self.assertEqual((current["pid"], current["sessionGuard"]), (start["pid"], watcher.pid))
        os.kill(start["pid"], signal.SIGKILL)
        key = self.send()
        lines, replacement = self.ready(watcher)
        self.assertNotEqual(replacement["pid"], start["pid"])
        self.assertEqual(replacement["sessionGuard"], watcher.pid)
        self.assertNotIn("NEW\t", lines)
        if "CODEX_QUEUE_RETURNED_OK" not in lines:
            self.expect(watcher, "CODEX_QUEUE_RETURNED_OK")
        self.assertEqual(self.record.read_bytes(), before)
        self.assertEqual(self.queued.read_text().count("--if-watcher"), 1)
        self.assertIn(key, self.run_cli("check", "--self", "b", "--if-watcher", self.guard()))

    def test_pause_stops_guard_and_blocks_start_and_intake_until_explicit_resume(self):
        watcher = self.launch("--queue-only")
        self.ready(watcher)
        prior = self.record.read_bytes()
        self.assertIn("PAUSED\tstopped", self.run_cli("pause", "--self", "b"))
        self.assertEqual(watcher.wait(timeout=5), 0)
        self.assertEqual(json.loads(self.run_cli(*self.startup[:-1])), dict(state="stopped", paused=True))
        self.assertIn("PAUSED\tstopped", self.run_cli("pause", "--self", "b"))
        key = self.send()
        self.assertIn("paused", self.refused(self.launch()).lower())
        self.assertIn("paused", self.run_cli("check", "--self", "b", code=1).lower())
        self.assertIn("paused", self.run_cli("take", "--self", "b", code=1).lower())
        self.assertEqual(self.record.read_bytes(), prior)
        self.assertNotIn("paused", self.run_cli("status", "--self", "a", "--watcher"))
        self.assertIn("paused", self.refused(self.standalone("--codex-auto")).lower())
        job = self.launch(action="resume")
        output, info = self.ready(job)
        self.assertIn(key, output)
        self.assertEqual(info["queueOnlyReason"], "queue-only")
        self.assertFalse(self.queued.exists())

    def test_pause_after_guard_loss_keeps_only_the_requested_delivery_policy(self):
        import watch_inbox
        from mailbox_store import Store, configuration
        store = Store(self.root, "b", configuration(self.root))
        with subprocess.Popen(["python3", "-ISB", "-c", "pass"]) as dead:
            self.assertEqual(dead.wait(timeout=5), 0)
        with patch.dict(os.environ, self.env, clear=True):
            owner = watch_inbox.session_key(store, "codex")
        for reason in ("queue-only", "websockets-python"):
            record = dict(mode="codex", sessionGuard=dead.pid, pid=os.getpid(), pausable=True,
                          queueOnlyReason=reason, exchange=store.exchange_id, recipient="b",
                          generation="a" * 32, session=owner,
                          maintenance=watch_inbox.maintenance_protocol("local", "codex"))
            with self.subTest(reason=reason):
                with watch_inbox.locked_record(store.directory / "watcher.json", record):
                    status = json.loads(self.run_cli(*self.startup[:-1]))
                    self.assertTrue(status["supervisorStopped"])
                    self.assertNotIn("queueOnlyReason", status)
                    self.assertEqual(status["wake"], "detection-only")
                    pause = self.launch(action="pause")
                    deadline = time.monotonic() + 5
                    while not store.paused() and pause.poll() is None and time.monotonic() < deadline:
                        time.sleep(.025)
                    self.assertTrue(store.paused())
                self.assertEqual(pause.communicate(timeout=5), (b"PAUSED\tstopped\n", b""))
                saved = json.loads((store.directory / "paused.json").read_bytes())
                self.assertEqual(saved["queueOnly"], reason == "queue-only")
                watcher = self.launch(action="resume")
                _, resumed = self.ready(watcher)
                self.assertEqual(resumed["owner"], "match")
                self.assertEqual(resumed.get("queueOnlyReason") == "queue-only", saved["queueOnly"])
                self.stop(watcher)

    def test_pause_fails_visibly_for_an_owner_managed_job_until_its_actual_exit(self):
        watcher = self.standalone("--codex-auto")
        self.expect(watcher, "MONITORING")
        before = self.run_cli(*self.startup[:-1])
        self.assertEqual(json.loads(before)["owner"], "match")
        result = self.run_cli("pause", "--self", "b", code=1)
        self.assertIn("Watcher still running", result)
        self.assertIn("No pause saved", result)
        self.assertIn("repeat pause", result)
        self.assertNotIn("stopped", result)
        self.assertIsNone(watcher.poll())
        self.assertEqual(self.run_cli(*self.startup[:-1]), before)
        watcher.send_signal(signal.SIGINT)
        watcher.wait(timeout=5)
        self.assertEqual(self.run_cli("pause", "--self", "b"), "PAUSED\tstopped\n")
        self.assertIn("paused", self.refused(self.launch()).lower())

    def test_different_owner_cannot_reuse_or_pause_and_handoff_requires_live_offer(self):
        job = self.launch("--queue-only")
        self.ready(job)
        other = self.replacement()
        self.send()
        self.expect(job, "CODEX_QUEUE_RETURNED_OK")
        before = self.record.read_bytes()
        refused = self.refused(self.launch(env=other))
        self.assertIn("HANDOFF", refused)
        self.assertIn("owner=different", refused)
        self.assertIn("Stop here", refused)
        self.assertIn("No intake", refused)
        self.assertNotIn("docs/", refused)
        token = self.offer(other)
        self.assertIn(token, refused)
        refusal = self.run_cli("pause", "--self", "b", env=other, code=1)
        self.assertIn("owner", refusal.lower())
        self.assertNotIn("stopped", refusal.lower())
        self.assertIn("handoff", self.refused(self.launch("--handoff", "bad", env=other)).lower())
        self.assertEqual(self.record.read_bytes(), before)
        self.assertIsNone(job.poll())
        new = self.launch("--handoff", token, env=other)
        intake, status = self.ready(new)
        self.assertIn("NEW\t1", intake)
        self.assertEqual((status["sessionGuard"], status["owner"]), (new.pid, "match"))
        self.assertEqual(job.wait(timeout=5), 0)

    def test_legacy_recovery_notes_cannot_be_interpreted_as_permission_or_silently_overwritten(self):
        self.send()
        before = self.record.read_bytes()
        self.run_cli("checkpoint", "--self", "b", "--stdin", body="Keep this obligation.\n")
        result = self.refused(self.launch())
        self.assertIn("Keep this obligation.", result)
        token = result.split("REVIEW_NOTE\t")[1].split()[0]
        self.assertEqual(self.record.read_bytes(), before)
        self.run_cli("checkpoint", "--self", "b", "--stdin", body="Paused by owner.\n")
        self.assertIn("REVIEW_NOTE", self.refused(self.launch("--reviewed-note", token)))
        self.assertEqual(self.record.read_bytes(), before)
        self.assertNotIn("running", self.run_cli(*self.startup[:-1]))
        self.run_cli("checkpoint", "--self", "b", "--stdin", body="Keep this obligation.\n")
        job = self.launch("--reviewed-note", token, "--queue-only")
        self.assertIn("NEW\t1", self.ready(job)[0])
        self.assertIn("PAUSED", self.run_cli("pause", "--self", "b"))
        self.assertEqual((self.root / "state/b.md").read_text(), "Keep this obligation.\n")

    def test_work_hold_does_not_imply_a_monitoring_pause_or_grant_readiness(self):
        body = "Keep all timing experiments on hold. Do not retry until the owner provides a window."
        self.run_cli("checkpoint", "--self", "b", "--stdin", body=body)
        first = self.refused(self.launch("--queue-only"))
        self.assertIn("state=stopped", first)
        self.assertIn("A task hold alone does not pause SAMS", first)
        self.assertIn("If monitoring is paused or unclear, stop", first)
        self.assertNotIn("MONITORING\t", first)
        token = first.split("REVIEW_NOTE\t")[1].split()[0]
        watcher = self.launch("--queue-only", "--reviewed-note", token)
        _, start = self.ready(watcher)
        key = self.send()
        self.expect(watcher, "CODEX_QUEUE_RETURNED_OK")
        before = self.record.read_bytes()
        again = self.refused(self.launch())
        self.assertIn("state=running owner=match", again)
        self.assertIn("No intake", again)
        self.assertIn("--reviewed-note", again)
        self.assertNotIn("MONITORING\t", again)
        other = self.refused(self.launch(env=self.replacement()))
        self.assertIn("owner=different", other)
        self.assertIn("Stop here", other)
        self.assertNotIn("REVIEW_NOTE", other)
        self.assertIn("HANDOFF", other)
        self.assertNotIn("MONITORING\t", other)
        self.assertEqual(self.record.read_bytes(), before)
        text, current = self.ready(self.launch("--reviewed-note", token))
        self.assertIn(key, text)
        self.assertTrue(current["reused"])
        self.assertEqual(current["pid"], start["pid"])
        self.assertEqual((self.root / "state/b.md").read_text(), body)

    def test_refuse_before_intake_on_preflight_failure_and_ambiguous_runtime(self):
        self.send()
        before = self.record.read_bytes()
        bad = dict(self.env, CLAUDE_CODE_SESSION_ID=self.env["CODEX_THREAD_ID"])
        self.assertIn("runtime", self.refused(self.launch(env=bad)).lower())
        self.assertIn("participant", self.refused(self.launch(who="not-me")).lower())
        (self.root.parent / "codex").write_text("#!/bin/sh\nexit 1\n")
        self.assertIn("codex queue", self.refused(self.launch()).lower())
        self.assertEqual(self.record.read_bytes(), before)
        self.assertFalse(self.queued.exists())

    @unittest.skipIf(os.geteuid() == 0, "root bypasses directory write restrictions")
    def test_rearm_combines_a_real_write_denial_and_review_in_one_decision(self):
        key = self.send()
        self.run_cli("checkpoint", "--self", "b", "--stdin", body="Keep deployment on hold.\n")
        before = contents(self.root)
        state = self.root / "state"
        mode = stat.S_IMODE(state.stat().st_mode)
        try:
            state.chmod(0o555)
            result = self.refused(self.launch("--queue-only"))
            self.assertIn("REVIEW_NOTE\t", result)
            self.assertIn("Keep deployment on hold.", result)
            self.assertIn("FAIL\tSAMS_FOLDER\t", result)
            self.assertIn("approved write access", result)
            self.assertIn("--reviewed-note TOKEN", result)
            self.assertIn("No intake", result)
            self.assertNotIn("MONITORING\t", result)
            self.assertNotIn(key, result)
            self.assertEqual(contents(self.root), before)
            token = result.split("REVIEW_NOTE\t")[1].split()[0]
        finally:
            state.chmod(mode)
        job = self.launch("--queue-only", "--reviewed-note", token)
        intake, status = self.ready(job)
        self.assertIn("NEW\t1", intake)
        self.assertIn(key, intake)
        self.assertEqual((status["state"], status["owner"], status["sessionGuard"]), ("running", "match", job.pid))
        self.assertEqual((state / "b.md").read_text(), "Keep deployment on hold.\n")

    def test_review_checks_a_matching_owner_without_touching_a_watcher_or_retiring_a_peer(self):
        watcher = self.launch("--queue-only")
        _, start = self.ready(watcher)
        self.run_cli("checkpoint", "--self", "b", "--stdin", body="Skip deployment.\n")
        self.send()
        self.expect(watcher, "CODEX_QUEUE_RETURNED_OK")
        before = self.record.read_bytes()
        with patch.dict(os.environ, self.env, clear=True), \
                patch("mailbox_access.write_probe", side_effect=[None, PermissionError("cannot write receipts")]):
            review = self.action("start", code=1)
            self.assertIn("REVIEW_NOTE", review)
            self.assertIn("FAIL\tSAMS_FOLDER\t" + str(self.receipts.parent), review)
            self.assertIn("state=running owner=match", self.err)
        with patch("mailbox_session.check_state_writes", side_effect=AssertionError):
            with patch.dict(os.environ, self.env, clear=True):
                self.action("start", "--manual", code=1)
                self.assertIn("omit --manual", self.err)
            with patch.dict(os.environ, self.replacement(), clear=True):
                conflict = self.action("start", code=1)
                self.assertNotIn("REVIEW_NOTE", conflict)
                self.assertIn("owner=different", self.err)
        self.assertEqual(self.record.read_bytes(), before)
        self.assertEqual(json.loads(self.run_cli(*self.startup[:-1]))["pid"], start["pid"])
        self.assertIsNone(watcher.poll())

    def test_scoped_approval_is_rechecked_and_pauses_still_win_over_a_note(self):
        self.run_cli("checkpoint", "--self", "b", "--stdin", body="Preserve the draft.")
        with patch.dict(os.environ, self.env, clear=True):
            review = self.action("start", code=1)
            token = review.split("REVIEW_NOTE\t")[1].split()[0]
            self.assertNotIn("FAIL", review)
            with patch("mailbox_access.write_probe", side_effect=PermissionError("blocked")):
                again = self.action("start", "--reviewed-note", token, code=1)
                self.assertIn("FAIL\tSAMS_FOLDER", again)
                self.assertNotIn("REVIEW_NOTE", again)
            self.action("pause")
            with patch("mailbox_session.check_state_writes", side_effect=AssertionError):
                self.assertEqual(self.action("start", code=1), "")
            self.assertIn("paused", self.err)
        self.assertTrue((self.root / "state/b/paused.json").exists())

    def test_claude_review_reports_a_denial_without_codex_restart_instructions(self):
        self.run_cli("checkpoint", "--self", "b", "--stdin", body="Monitor only.")
        env = self.env.copy()
        env["CLAUDE_CODE_SESSION_ID"] = env.pop("CODEX_THREAD_ID")
        with patch.dict(os.environ, env, clear=True), \
                patch("mailbox_access.write_probe", side_effect=PermissionError("blocked")):
            review = self.action("start", code=1)
            self.assertIn("REVIEW_NOTE", review)
            self.assertIn("FAIL\tSAMS_FOLDER", review)
            self.assertNotIn("codex", review.lower())
            self.assertIn("approved write access", self.err)

    def test_denied_foreground_writes_missing_records_and_suspended_bindings_leave_intake_untouched(self):
        self.send()
        before = self.record.read_bytes()
        with patch.dict(os.environ, self.env, clear=True), \
                patch("mailbox_access.write_probe", side_effect=PermissionError("blocked")):
            self.assertIn("FAIL\tSAMS_FOLDER", self.action("start", code=1))
            self.assertIn("Foreground", self.err)
        self.assertEqual(self.record.read_bytes(), before)
        self.receipts.rename(self.receipts.with_suffix(".missing"))
        self.assertIn("FAIL\tSAMS_FOLDER", self.refused(self.launch()))
        self.receipts.with_suffix(".missing").rename(self.receipts)
        registry = self.root.parent / ".config/sams/contexts.json"
        registry.parent.mkdir(parents=True)
        registry.write_text(json.dumps([dict(who="b", root=str(self.root), runtime="codex", suspended=True,
                                             session=self.env["CODEX_THREAD_ID"])]))
        self.assertIn("suspended", self.refused(self.launch()).lower())
        self.assertEqual(self.record.read_bytes(), before)
        self.assertEqual(json.loads(self.run_cli(*self.startup[:-1])), {"state": "stopped"})

    def test_manual_start_covers_one_time_and_portable_joins_without_claiming_wake(self):
        env = self.env.copy()
        del env["CODEX_THREAD_ID"]
        key = self.send()
        result = self.run_cli("start", "--self", "b", "--manual", env=env)
        self.assertIn(key, result)
        self.assertIn("MANUAL\tstopped", result)
        self.assertNotIn("MONITORING", result)
        self.assertEqual(json.loads(self.run_cli(*self.startup[:-1])), {"state": "stopped"})
        self.ready(self.launch("--queue-only"))
        self.assertIn("owner", self.run_cli("start", "--self", "b", "--manual", env=env, code=1).lower())

    def test_manual_conflict_routes_rearm_without_a_probe_or_second_note_review(self):
        watcher = self.launch("--queue-only")
        _, start = self.ready(watcher)
        key = self.send()
        self.expect(watcher, "CODEX_QUEUE_RETURNED_OK")
        before = self.record.read_bytes()
        self.run_cli("checkpoint", "--self", "b", "--stdin", body="Keep deployment on hold.\n")
        first = self.refused(self.launch("--manual"))
        token = first.split("REVIEW_NOTE\t")[1].split()[0]
        self.assertIn("Keep deployment on hold.", first)
        self.assertIn("--reviewed-note", first)
        retry = self.refused(self.launch("--manual", "--reviewed-note", token))
        for result in (first, retry):
            self.assertIn("--manual requires a stopped watcher", result)
            self.assertIn("owner=match", result)
            self.assertIn("omit --manual", result)
            self.assertNotIn("Verify the current watcher owner", result)
        other = self.refused(self.launch("--manual", "--reviewed-note", token, env=self.replacement()))
        self.assertIn("owner=different", other)
        self.assertNotIn("omit --manual", other)
        self.assertEqual(self.record.read_bytes(), before)
        output, reuse = self.ready(self.launch("--reviewed-note", token))
        self.assertIn(key, output)
        self.assertEqual((reuse["reused"], reuse["pid"]), (True, start["pid"]))
        self.assertIsNone(watcher.poll())

    def test_matching_login_job_preserves_all_pending_records_and_needs_only_note_review(self):
        from watch_inbox import PATH_MAINTENANCE_PROTOCOL
        keys = [self.send() for _ in range(4)]
        self.run_cli("take", "--self", "b")
        job = subprocess.Popen(
            ["python3", "-IB", SCRIPTS / "watch_inbox.py", "--root", self.root, "--recipient", "b",
             "--after-state", "--notice-json", "--runtime", "codex", "--guard-protocol",
             str(PATH_MAINTENANCE_PROTOCOL), "--owner-pid", str(os.getpid())],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0,
            env=dict(self.env, MAILBOX_CODEX_THREAD_ID=self.env["CODEX_THREAD_ID"]))
        self.addCleanup(self.stop, job)
        self.assertEqual(json.loads(self.expect(job, "{"))["event"], "ready")
        files = [self.record, self.receipts, self.root / "state/b/watcher.json"]
        before = [file.read_bytes() for file in files]
        import mailbox_session
        import mailbox_cli
        request = mailbox_cli.arguments(["start", "--self", "b"])
        store = mailbox_cli.Store(self.root, "b", mailbox_cli.configuration(self.root))
        with patch.dict(os.environ, self.env, clear=True), self.assertRaisesRegex(ValueError, "managed"):
            mailbox_session.manage(store, request, login=(self.root, None))
        self.assertEqual([file.read_bytes() for file in files], before)
        for note in ("", "Keep deployment on hold.\n"):
            flags = []
            if note:
                self.run_cli("checkpoint", "--self", "b", "--stdin", body=note)
                review = self.refused(self.launch())
                self.assertIn("REVIEW_NOTE\t", review)
                self.assertIn("Keep deployment on hold.", review)
                self.assertEqual([file.read_bytes() for file in files], before)
                flags = ["--reviewed-note", review.split("\t")[1]]
            result = self.run_cli("start", "--self", "b", *flags)
            self.assertIn("NEW\t0\nPENDING\t4\nBLOCKED\t0", result)
            for key in keys:
                self.assertIn(key, result)
            info = json.loads(result.split("MONITORING\t")[1])
            self.assertTrue(info["reused"] and info["supervised"])
            self.assertEqual((info["pid"], info["owner"], info["stateWrite"]), (job.pid, "match", "ok"))
            self.assertEqual([file.read_bytes() for file in files], before)
        self.assertIsNone(job.poll())

    def test_confirmed_handoff_still_needs_the_current_recovery_note(self):
        self.ready(self.launch("--queue-only"))
        other = self.replacement()
        self.run_cli("checkpoint", "--self", "b", "--stdin", body="Keep deployment on hold.\n")
        before = self.record.read_bytes()
        conflict = self.refused(self.launch(env=other))
        token = conflict.split("HANDOFF\t")[1].split()[0]
        self.assertNotIn("REVIEW_NOTE", conflict)
        review = self.refused(self.launch("--handoff", token, env=other))
        self.assertIn("Keep deployment on hold.", review)
        self.assertEqual(self.record.read_bytes(), before)
        note = review.split("REVIEW_NOTE\t")[1].split()[0]
        _, current = self.ready(self.launch("--handoff", token, "--reviewed-note", note, env=other))
        self.assertEqual(current["owner"], "match")

    def test_failed_or_stale_resume_never_releases_the_pause(self):
        self.run_cli("pause", "--self", "b")
        key = self.send()
        note = self.root / "state/b/paused.json"
        before = note.read_bytes()
        (self.root.parent / "codex").write_text("#!/bin/sh\nexit 1\n")
        self.assertIn("codex queue", self.refused(self.launch(action="resume")))
        self.assertEqual(note.read_bytes(), before)
        self.assertIn("paused", self.run_cli("check", "--self", "b", code=1).lower())
        self.assertNotIn(key, self.record.read_text())

    def test_invalid_pause_and_abbreviated_confirmation_cannot_release_an_id(self):
        self.run_cli("pause", "--self", "b")
        note = self.root / "state/b/paused.json"
        self.assertIn("unrecognized arguments", self.run_cli("resume", "--self", "b", "--rev", "BAD", code=2))
        data = json.loads(note.read_bytes())
        data["pause"] = True
        note.write_text(json.dumps(data))
        self.assertIn("pause record", self.refused(self.launch(action="resume")))
        self.assertTrue(note.exists())

    def test_simultaneous_start_never_steals_or_takes_twice(self):
        self.send()
        first = self.launch("--queue-only")
        other = self.launch("--queue-only", env=self.replacement())
        for _ in range(120):
            if first.poll() is not None or other.poll() is not None:
                break
            time.sleep(.05)
        if other.poll() is None:
            first, other = other, first
        self.assertIsNotNone(other.poll())
        self.assertIsNone(first.poll())
        self.assertNotIn("NEW\t", self.refused(other))
        intake, status = self.ready(first)
        self.assertEqual(status["sessionGuard"], first.pid)
        self.assertIn("NEW\t1", intake)
        self.assertFalse(self.queued.exists())
        self.assertEqual(self.action("status").count("PENDING\t"), 1)
