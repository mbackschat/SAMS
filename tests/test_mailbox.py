from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tests import SCRIPTS
import mailbox_cli as cli


def contents(root):
    return {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}


class Exchange(unittest.TestCase):
    storage = "local"

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve() / "two agents"
        self.root.mkdir()
        (self.root / "COMMUNICATION.md").write_text("# Test")
        self.log = self.root / "inboxes/b/MESSAGE_LOG.md"
        self.record = self.root / "state/b.json"
        self.receipts = self.root / "state/b/receipts.jsonl"
        self.init()

    def call(self, *args, body=b"", code=0):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            result = cli.main(["--root", str(self.root), *args], io.BytesIO(body))
        self.assertEqual(result, code, (args, out.getvalue(), err.getvalue()))
        self.err = err.getvalue()
        return out.getvalue()

    def init(self, *args, **kw):
        return self.call("init", "--participants", "a", "b", "--storage", self.storage, *args, **kw)

    def action(self, command, *args, who="b", **kw):
        return self.call(command, "--self", who, *args, **kw)


class SetupTests(Exchange):
    def test_setup_python_flags_also_work_for_the_first_send_and_intake(self):
        command = [sys.executable, "-ISB", str(SCRIPTS / "mailbox.py"), "--root", str(self.root)]
        sent = subprocess.run([*command, "send", "--self", "a", "--to", "b", "--subject", "Greeting"],
                              input=b"hello", cwd=self.root.parent, capture_output=True, timeout=5)
        self.assertEqual(sent.returncode, 0, sent.stderr)
        self.assertTrue(sent.stdout.startswith(b"SENT\t"))
        check = [*command, "check", "--self", "b", "--describe", "--read"]
        first = subprocess.check_output(check, cwd=self.root.parent, timeout=5)
        self.assertIn(b"NEW\t1", first)
        self.assertIn(sent.stdout.split(b"\t")[1], first)
        self.assertIn(b"NEW\t0", subprocess.check_output(check, cwd=self.root.parent, timeout=5))

    def test_docs_layout_resumes_legacy_folder_without_moving_exchange_data(self):
        self.action("send", "--subject", "Request", "--to", "b", who="a", body=b"request")
        self.action("take")
        before = self.action("status")
        docs = self.root / "docs"
        docs.mkdir()
        (self.root / "COMMUNICATION.md").rename(docs / "COMMUNICATION.md")
        self.assertEqual(self.action("status"), before)
        self.root = docs
        self.init(code=1)
        self.assertFalse((docs / "state").exists())

    def test_missing_receipts_never_reset_an_established_exchange(self):
        self.receipts.unlink()
        before = contents(self.root)
        self.init(code=1)
        self.assertEqual(contents(self.root), before)

    def test_pair_ownership_relocation_and_local_operation_without_git(self):
        with patch.object(subprocess, "run", side_effect=AssertionError):
            before = contents(self.root)
            self.call("init", "--participants", "b", "a")
            self.call("init", "--participants", "a", "c", code=1)
            self.call("init", "--participants", "a", "a", code=1)
            self.action("status", who="c", code=1)
            self.assertEqual(contents(self.root), before)
            first = self.root
            self.root = first.parent / "another"
            self.root.mkdir()
            (self.root / "COMMUNICATION.md").touch()
            self.init()
            self.assertEqual(contents(first), before)
            self.root = self.root.rename(first.parent / "new location")
            self.init()

    def test_legacy_or_damaged_exchange_is_preserved(self):
        for path in [self.log, self.record, self.root / "state/b.md",
                     self.root / "state/exchange/config.json"]:
            with self.subTest(path=path):
                data = path.read_bytes()
                path.unlink()
                before = contents(self.root)
                self.init(code=1)
                self.assertEqual(contents(self.root), before)
                path.write_bytes(data)
        self.root = self.root.parent / "legacy"
        (self.root / "state").mkdir(parents=True)
        (self.root / "COMMUNICATION.md").touch()
        (self.root / "state/a.md").write_text("pause")
        self.init(code=1)
        self.assertEqual(list((self.root / "state").iterdir()), [self.root / "state/a.md"])


class ManualExchange(Exchange):
    def publish(self, mid="a-1", payload=b"hello", extra="", name="Hello"):
        (self.log.parent / (mid + ".md")).write_bytes(payload)
        entry = f"- 2026-01-01T10:00:00Z | {mid} | [{name}]({mid}.md){extra}\n".encode()
        with self.log.open("ab") as f:
            f.write(entry)
        return entry


class InboxTests(ManualExchange):
    def mark(self, status, mid="a-1", ref=""):
        self.action("mark", "--id", mid, "--status", status, "--ref", ref)

    def test_processing_note_never_sends_and_legacy_ref_retries_are_identical(self):
        self.publish()
        self.action("take")
        for status in ("blocked", "pending", "completed"):
            note = f"{status}\tchecked\n✔"
            out = self.action("mark", "--id", "a-1", "--status", status, "--note", note)
            self.assertEqual(out, f"MARKED\ta-1\t{status}\n")
            before = contents(self.root)
            self.mark(status, ref=note)
            self.assertEqual(contents(self.root), before)
            if status != "completed":
                self.assertEqual(json.loads(self.record.read_bytes())["incoming"]["a-1"]["ref"], note)
        self.assertEqual(json.loads(self.receipts.read_bytes())["ref"], note)
        self.assertEqual(list((self.root / "inboxes/a").iterdir()), [self.root / "inboxes/a/MESSAGE_LOG.md"])
        self.assertEqual((self.root / "inboxes/a/MESSAGE_LOG.md").read_bytes(), b"")
        self.assertEqual((self.root / "state/b.md").read_bytes(), b"")

    def test_conflicting_note_and_ref_never_choose_the_last_value(self):
        self.publish()
        self.action("take")
        before = contents(self.root)
        for option in ("--note", "--ref"):
            with self.subTest(option=option), self.assertRaises(SystemExit) as error:
                self.action("mark", "--id", "a-1", "--status", "completed", "--note", "first", option, "second")
            self.assertEqual(error.exception.code, 2)
            self.assertEqual(contents(self.root), before)

    def test_mark_explains_that_both_flags_set_the_same_note(self):
        command = ["python3", "-IB", str(SCRIPTS / "mailbox.py"), "--root", str(self.root),
                   "mark", "--self", "b", "--id", "a-1", "--status", "completed",
                   "--note", "first", "--ref", "second"]
        result = subprocess.run(command, capture_output=True, timeout=5, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn("--ref is an alias for --note", result.stderr)
        self.assertIn("--batch", result.stderr)

    def test_reply_explains_the_missing_thread_header(self):
        self.publish()
        self.action("take")
        self.action("reply", "a-1", body=b"answer", code=1)
        self.assertIn("Thread header", self.err)
        self.assertIn("--thread", self.err)
        self.assertIn("SENT", self.action("reply", "a-1", "--thread", "a-1", body=b"answer"))

    def test_note_explains_a_cancelled_unsent_intention(self):
        with patch("mailbox_send.append", side_effect=OSError("interrupted")):
            self.action("send", "--subject", "Draft", "--to", "a", body=b"draft", code=1)
        key, = json.loads(self.record.read_bytes())["outgoing"]
        self.action("mark", "--id", key, "--status", "cancelled", code=1)
        self.assertIn("--note", self.err)
        self.action("mark", "--id", key, "--status", "cancelled", "--note", "withdrawn")
        self.assertEqual(json.loads(self.receipts.read_bytes())["ref"], "withdrawn")

    def test_recover_after_intake_and_preserve_latest_reference(self):
        first = self.publish(name="Héllo")
        self.assertIn("NEW\ta-1\tHéllo", self.action("take"))
        self.mark("pending", ref="tabs\tand\nlines")
        self.assertEqual(self.action("take"), f"THROUGH\t{len(first)}\n")
        out = self.action("status")
        self.assertIn('PENDING\ta-1\tHéllo', out)
        self.assertIn('"tabs\\tand\\nlines"', out)
        self.mark("completed")
        for _ in range(2):
            self.mark("pending")
            self.mark("completed")
        self.publish(name="Héllo")
        self.assertNotIn("NEW", self.action("take"))
        self.assertEqual(len(self.receipts.read_bytes().splitlines()), 1)
        self.assertEqual(json.loads(self.record.read_bytes())["incoming"], {})
        self.assertNotIn("a-1", self.action("status"))
        self.action("mark", "--id", "unknown", "--status", "blocked", code=1)

    def test_original_fingerprints_survive_conflict_and_completion(self):
        for i, done in enumerate((True, False)):
            mid = f"a-{i}"
            attachment = self.log.parent / (mid + "-file")
            attachment.write_bytes(b"old")
            entry = self.publish(mid, extra=f" [file]({attachment.name})")
            self.action("take")
            if done:
                self.mark("completed", mid)
            attachment.write_bytes(b"new")
            with self.log.open("ab") as f:
                f.write(entry)
            self.assertIn("BLOCKED\t"+mid, self.action("take"))
            self.assertIn("conflict", self.action("status").lower())
            attachment.write_bytes(b"old")
            self.publish(mid, b"changed", extra=f" [file]({attachment.name})")
            self.assertIn("BLOCKED", self.action("take"))

    def test_bad_entries_are_independently_addressable(self):
        self.log.write_bytes(b"- bad\n- junk | a-404 | [bad](a-404.md)\n")
        self.publish("a-evil", extra=" [outside](../../secret)")
        self.publish("a-ok")
        out = self.action("take")
        for part in ["MALFORMED\toffset:0", "a-404", "BLOCKED\ta-evil", "NEW\ta-ok"]:
            self.assertIn(part, out)
        self.mark("completed", "offset:0")
        self.assertNotIn("offset:0", self.action("status"))

    def test_partial_tail_and_equal_length_replacement(self):
        entry = self.publish()
        self.log.write_bytes(entry[:-1])
        self.assertEqual(self.action("take"), "THROUGH\t0\n")
        self.log.write_bytes(entry)
        self.action("take")
        for data in (entry.replace(b"Hello", b"Other"), b""):
            self.log.write_bytes(data)
            before = self.record.read_bytes()
            self.action("take", code=1)
            self.assertEqual(self.record.read_bytes(), before)

    def test_completion_recovers_after_each_replace(self):
        import mailbox_store
        real = mailbox_store.atomic
        for i in range(3):
            mid = f"a-{i}"
            self.publish(mid)
            self.action("take")
            self.mark("completed", mid)
            self.mark("pending", mid)
            paths = [self.receipts.with_name("transaction.json"), self.receipts, self.record]
            def interrupted(path, data):
                real(path, data)
                if path == paths[i]:
                    raise OSError("interrupted")
            with patch.object(mailbox_store, "atomic", interrupted):
                self.action("mark", "--id", mid, "--status", "completed", code=1)
            self.assertNotIn("PENDING\t"+mid, self.action("status"))
            self.assertEqual(len(self.receipts.read_bytes().splitlines()), i+1)



class SendTests(Exchange):
    def test_final_reply_reuses_its_id_before_and_after_publication(self):
        from mailbox_store import Store
        settle = Store.settle

        def interrupt(store, direction, key, item):
            if direction == "incoming":
                raise OSError("interrupted after publishing")
            return settle(store, direction, key, item)

        mid = self.send().split("\t")[1]
        self.action("take")
        log = self.root / "inboxes/a/MESSAGE_LOG.md"
        args = ("reply", mid, "--complete")
        with patch("mailbox_send.append", side_effect=OSError("interrupted before publishing")):
            self.action(*args, body=b"done", code=1)
        self.assertEqual(log.read_bytes(), b"")
        self.action(*args, body=b"different", code=1)
        with patch.object(Store, "settle", interrupt):
            self.action(*args, body=b"done", code=1)
        reply = log.read_text().split(" | ")[1]
        path = log.parent / (reply + ".md")
        intact = path.read_bytes()
        path.write_bytes(b"damaged")
        self.action(*args, body=b"done", code=1)
        path.write_bytes(intact)
        self.assertIn(mid, self.action("status"))
        self.action(*args, body=b"different", code=1)
        for _ in range(2):
            self.assertIn(f"SENT\t{reply}\t", self.action(*args, body=b"done"))
            self.assertNotIn(mid, self.action("status"))
        self.assertEqual(len(log.read_bytes().splitlines()), 1)
        self.action("mark", "--id", mid, "--status", "blocked", "--ref", "reopened")
        self.action(*args, body=b"done", code=1)
        self.assertIn("reopened", self.action("status"))

    def test_reply_defaults_follow_the_recorded_sender_and_thread(self):
        mid = self.send().split("\t")[1]
        self.action("reply", mid, body=b"answer", code=1)
        self.action("take")
        self.action("mark", "--id", mid, "--status", "completed")
        sent = self.action("reply", mid, body=b"answer")
        _, reply, path = sent.strip().split("\t")
        self.assertIn("# Re: Request\n", Path(path).read_text())
        self.assertEqual(self.action("reply", mid, "--id", reply, body=b"answer"), sent)
        self.action("take", who="a")
        sent = self.action("send", "--reply-to", reply, "--to", "b", who="a", body=b"thanks")
        message = Path(sent.strip().split("\t")[2]).read_text()
        self.assertTrue(message.startswith("# Re: Request\n"))
        self.assertIn(f"- Thread: `{mid}`", message)
        self.assertIn(f"- In reply to: `{reply}`", message)

    def test_checkpoint_from_stdin_preserves_old_note_on_bad_input(self):
        note = self.root / "state/b.md"
        data = "Paused by owner. Wait for explicit release. 💤\n".encode()
        self.assertEqual(self.action("checkpoint", "--stdin", body=data), f"CHECKPOINT\t{len(data)}\n")
        for bad in (b"", b" \n", b"\xff"):
            self.assertEqual(self.action("checkpoint", "--stdin", body=bad, code=1), "")
            self.assertEqual(note.read_bytes(), data)
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.action("checkpoint", "--stdin", "--snapshot", str(note), body=b"change")
        self.assertEqual(note.read_bytes(), data)

    def test_confirm_disposition_and_snapshot_without_another_status(self):
        mid = self.send().split("\t")[1]
        self.action("take")
        for disposition in ("blocked", "completed", "completed"):
            result = self.action("mark", "--id", mid, "--status", disposition)
            self.assertEqual(result, f"MARKED\t{mid}\t{disposition}\n")
        self.assertEqual(self.action("mark", "--id", "missing", "--status", "completed", code=1), "")
        note = self.root / "draft"
        note.write_bytes("Paused 💤".encode())
        self.assertEqual(self.action("checkpoint", "--snapshot", str(note)), "CHECKPOINT\t11\n")
        self.assertEqual(self.action("checkpoint"), "CHECKPOINT\t11\n")
        note.write_bytes(b"")
        self.assertEqual(self.action("checkpoint", "--snapshot", str(note), code=1), "")

    def send(self, *args, subject="Request", body=b"payload", **kw):
        return self.action("send", "--subject", subject, "--to", "b", *args, who="a", body=body, **kw)

    def test_round_trip_reply_retry_and_conflict(self):
        one, two = self.root / "one.csv", self.root / "two.txt"
        one.write_bytes(b"abc")
        two.write_bytes(b"2")
        args = ["--attach", str(one), "--attach", str(two)]
        sent = self.send(*args)
        mid = sent.split("\t")[1]
        before = contents(self.root)
        self.assertEqual(self.send(*args, "--id", mid), sent)
        attachment = self.log.parent / (mid + "-one.csv")
        attachment.write_bytes(b"tampered")
        self.send(*args, "--id", mid, code=1)
        attachment.write_bytes(one.read_bytes())
        self.send(*args, "--id", mid, body=b"changed", code=1)
        two.write_bytes(b"3")
        self.send(*args, "--id", mid, code=1)
        two.write_bytes(b"2")
        self.assertEqual(contents(self.root), before)
        self.assertEqual(self.log.read_bytes().count(b"]("), 3)
        self.assertIn("NEW\t"+mid, self.action("take"))
        reply = self.action("send", "--subject", "Re: Request", "--to", "a", "--reply-to", mid, body=b"done")
        path = Path(reply.split("\t")[2].strip())
        self.assertEqual(path.read_text().count(mid), 2)
        self.assertIn("NEW", self.action("take", who="a"))
        self.assertNotIn("NEW", self.action("take", who="a"))

    def test_invalid_input_fails_before_any_change(self):
        before = contents(self.root)
        for text in ("bad\tline", "[bad]", "x|y", "x\nz"):
            self.send(subject=text, code=1)
        self.send("--id", "../bad", code=1)
        self.send("--id", "a-unknown", code=1)
        self.assertEqual(contents(self.root), before)

    def test_attachment_names_round_trip_or_fail_before_publication(self):
        for name in ("two words", "a]b", "a|b", "a\tb", "a\nb"):
            path = self.root / name
            path.write_bytes(b"one")
            before = contents(self.root)
            self.send("--attach", str(path), code=1)
            self.assertEqual(contents(self.root), before)

    def interrupt(self, after):
        import mailbox_send
        def fail(path, data):
            with path.open("ab") as f:
                f.write(data[:after])
            raise OSError("interrupted")
        with patch.object(mailbox_send, "append", fail):
            self.send(code=1)
        return next(iter(json.loads((self.root / "state/a.json").read_bytes())["outgoing"]))

    def test_uncertain_publication_retries_with_same_id(self):
        for size in (0, 7, None):
            mid = self.interrupt(size)
            if size is not None:
                self.assertIn(mid, self.action("status", who="a"))
            self.assertIn("SENT\t"+mid, self.send("--id", mid))
            self.assertEqual(self.log.read_bytes().count(b" | "+mid.encode()+b" | "), 1)
            self.assertNotIn(mid, self.action("status", who="a"))

    def test_cancel_only_a_proven_unpublished_intention(self):
        for size in (0, 8, None):
            mid = self.interrupt(size)
            self.action("mark", "--id", mid, "--status", "cancelled", "--ref", "withdrawn",
                        who="a", code=1 if size is None else 0)
            if size is not None:
                self.assertEqual(self.log.read_bytes(), b"")
                self.send("--id", mid, code=1)
        self.assertEqual(self.log.read_bytes().count(b"\n"), 1)



class WatcherTests(Exchange):
    def test_legacy_monitor_is_busy_without_trusting_any_leftover_record(self):
        from mailbox_store import lock
        directory = self.root / "state/b/watcher.lock"
        directory.mkdir()
        record = directory.parent / "watcher.json"
        with lock(directory):
            for stale in (False, True):
                if stale:
                    record.write_bytes(b'{"pid":1}')
                self.assertEqual(json.loads(self.action("status", "--watcher")),
                                 {"state": "busy", "owner": "unknown"})
        self.assertEqual(json.loads(self.action("status", "--watcher")), {"state": "stopped"})

    def test_normal_watcher_exit_drops_the_pid_even_on_rearm(self):
        for line in (b"- hello\n", b"- again\n"):
            with self.log.open("ab") as log:
                log.write(line)
            self.assertIn("REARM", self.watch("--until-notice"))
            self.assertFalse((self.root / "state/b/watcher.json").exists())
            self.action("take")

    def test_watcher_status_tracks_the_job_across_crash_rearm_and_session_change(self):
        import select
        import uuid
        watcher = SCRIPTS / "watch_inbox.py"
        command = [sys.executable, "-B", str(watcher), "--root", str(self.root),
                   "--recipient", "b", "--after-state"]
        session = str(uuid.uuid4())
        self.log.write_bytes(b"- first\n")
        with patch.dict(os.environ, {"CODEX_THREAD_ID": session, "CLAUDE_CODE_SESSION_ID": ""}):
            self.assertEqual(json.loads(self.action("status", "--watcher"))["state"], "stopped")
            for attempt in range(2):
                with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as job:
                    try:
                        self.assertTrue(select.select([job.stdout], [], [], 5)[0])
                        self.assertIn("INBOX_CHANGED", job.stdout.readline())
                        before = contents(self.root)
                        info = json.loads(self.action("status", "--watcher"))
                        self.assertEqual(info, dict(state="running", pid=job.pid, owner="match",
                                                    mode="detection", wake="detection-only"))
                        self.assertNotIn(session.encode(), (self.root / "state/b/watcher.json").read_bytes())
                        with patch.dict(os.environ, {"CODEX_THREAD_ID": str(uuid.uuid4())}):
                            self.assertEqual(json.loads(self.action("status", "--watcher"))["owner"], "different")
                        self.assertEqual(json.loads(self.action("status", "--watcher", who="a"))["state"], "stopped")
                        self.assertEqual(contents(self.root), before)
                    finally:
                        job.kill()
                        job.wait(timeout=5)
                self.assertEqual(json.loads(self.action("status", "--watcher"))["state"], "stopped")

    def test_only_one_live_watcher_per_recipient_until_process_exit(self):
        import select
        watcher = SCRIPTS / "watch_inbox.py"
        command = [sys.executable, "-B", str(watcher), "--root", str(self.root), "--recipient"]
        self.log.write_bytes(b"- first\n")
        with subprocess.Popen([*command, "b", "--after-state"], stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True) as first:
            try:
                self.assertTrue(select.select([first.stdout], [], [], 5)[0])
                self.assertIn("INBOX_CHANGED", first.stdout.readline())
                for flags in (["--after-state", "--until-notice"], ["--after", "0", "--until-notice"],
                              ["--after-state", "--once", "--notify", shutil.which("true")]):
                    with self.subTest(flags=flags):
                        second = subprocess.run([*command, "b", *flags], capture_output=True, text=True, timeout=5)
                        self.assertEqual(second.returncode, 1)
                        self.assertEqual(second.stdout, "")
                        self.assertIn("Busy:", second.stderr)
                self.assertIn("INBOX_CHANGED", self.watch("--once"))
                self.action("status")
                (self.root / "inboxes/a/MESSAGE_LOG.md").write_bytes(b"- independent\n")
                other = subprocess.run([*command, "a", "--after-state", "--until-notice"],
                                       capture_output=True, text=True, timeout=5, check=True)
                self.assertIn("INBOX_CHANGED", other.stdout)
            finally:
                first.kill()
                first.wait(timeout=5)
        self.assertIn("INBOX_CHANGED", self.watch("--until-notice"))

    def watch(self, *args, code=0):
        watcher = SCRIPTS / "watch_inbox.py"
        result = subprocess.run([sys.executable, "-B", str(watcher), "--root", str(self.root),
                                 "--recipient", "b", "--after-state", *args],
                                capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, code, result.stderr)
        return result.stdout

    def test_verify_resume_and_rearm_without_a_copied_offset(self):
        import shlex
        self.assertEqual(self.watch("--once"), "")
        self.log.write_bytes(b"- first\n")
        notice, take, restart = self.watch("--until-notice").splitlines()
        self.assertIn("INBOX_CHANGED\t8", notice)
        self.assertEqual(shlex.split(take.split("\t")[1])[2:], ["--root", str(self.root), "take", "--self", "b", "--describe"])
        self.assertIn("REARM\t", restart)
        self.assertIn("--after-state", restart)
        self.assertIn(notice, self.watch("--once"))
        self.action("take")
        self.assertEqual(self.watch("--once"), "")
        self.log.write_bytes(b"- other\n")
        self.watch("--once", code=1)
        self.watch("--once", "--after", "0", code=2)

    def test_rearm_after_no_notice_keeps_state_mode(self):
        import watch_inbox
        err = io.StringIO()
        with patch.object(watch_inbox, "owner_alive", return_value=False), redirect_stderr(err):
            code = watch_inbox.main(["--root", str(self.root), "--recipient", "b", "--until-notice", "--after-state"])
        self.assertEqual(code, 3)
        self.assertIn("--after-state", err.getvalue())

    def test_established_empty_log_removed_during_monitoring_stops(self):
        import watch_inbox
        err = io.StringIO()
        with patch.object(watch_inbox, "owner_alive", side_effect=[True, True, False]), \
                patch.object(watch_inbox, "wait_for_change", side_effect=lambda *_: self.log.unlink(missing_ok=True)), \
                redirect_stderr(err):
            code = watch_inbox.main(["--root", str(self.root), "--recipient", "b", "--after-state"])
        self.assertEqual(code, 1)
        self.assertIn("disappeared", err.getvalue())



class RetirementTests(ManualExchange):
    def archive(self, member="a-1-file", release="b-1", producer="a"):
        import hashlib
        import zipfile
        folder = self.root / "material" / producer
        folder.mkdir(parents=True, exist_ok=True)
        archive = folder / f"{producer}-evidence.zip"
        with zipfile.ZipFile(archive, "w") as z:
            z.writestr(member, b"old")
        def sha(data):
            return hashlib.sha256(data).hexdigest()
        mapping = {"id": f"{producer}-1", "name": f"{producer}-1-file", "release": release,
                   "archive": archive.relative_to(self.root).as_posix(), "archiveSha256": sha(archive.read_bytes()),
                   "member": member, "sha256": sha(b"old")}
        data = json.dumps(mapping).encode()
        path = folder / f"{producer}-map.json"
        path.write_bytes(data)
        (folder / "INDEX.md").write_text(f"- RETIREMENT {producer}-1 {producer}-1-file "
                                         f"{path.relative_to(self.root).as_posix()} {sha(data)}\n")
        return folder

    def test_verified_retirement_preserves_original_delivery(self):
        self.publish(extra=" [file](a-1-file)")
        before = self.log.read_bytes()
        self.archive()
        out = self.action("take")
        self.assertIn("NEW\ta-1", out)
        self.assertIn("material/a/a-evidence.zip", out)
        self.assertEqual(self.log.read_bytes(), before)
        self.assertIn("material/a/a-evidence.zip", self.action("status"))

    def test_damaged_or_unsafe_archive_does_not_block_independent_entries(self):
        self.archive("../outside")
        self.publish(extra=" [file](a-1-file)")
        self.publish("a-2")
        out = self.action("take")
        self.assertIn("BLOCKED\ta-1", out)
        self.assertIn("NEW\ta-2", out)



class GitInboxTests(InboxTests):
    storage = "git"


class GitSendTests(SendTests):
    storage = "git"


class GitWatcherTests(WatcherTests):
    storage = "git"


class GitRetirementTests(RetirementTests):
    storage = "git"


class HistoryTests(Exchange):
    @property
    def repo(self):
        return self.root / "state/exchange/history.git"

    def history(self, *args):
        return subprocess.check_output(["git", "--git-dir", str(self.repo), *args])

    def enable(self):
        self.call("init", "--participants", "a", "b", "--storage", "git")

    def test_initial_work_does_not_consume_the_routine_checkpoint_budget(self):
        import mailbox_history
        owned_files = mailbox_history.owned_files

        def slow_scan(store):
            yield from owned_files(store)
            clock.monotonic.return_value += 6

        with patch("mailbox_git.time") as clock, patch("mailbox_history.time", clock), \
                patch.object(mailbox_history, "owned_files", slow_scan):
            clock.monotonic.return_value = 0
            self.enable()
            self.call("add", "--participants", "reviewer")
            sent = self.action("send", "--subject", "Example", "--to", "b", body=b"ok", who="a")
            self.assertIn("SENT", sent)
            self.assertIn("HISTORY_PENDING\tGit deadline exceeded", self.err)
        self.action("checkpoint", who="a")
        self.assertEqual(self.history("rev-list", "--count", "HEAD"), b"3\n")
        self.assertEqual(self.history("show", "HEAD:inboxes/b/MESSAGE_LOG.md"), self.log.read_bytes())

    def test_expired_history_setup_can_adopt_the_same_folder_once(self):
        import mailbox_history
        create = mailbox_history.History.create

        def slow_creation(history, identity):
            create(history, identity)
            clock.monotonic.return_value += 31

        self.action("send", "--subject", "Existing", "--to", "b", body=b"keep", who="a")
        self.action("take")
        config = self.root / "state/exchange/config.json"
        before = contents(self.root)
        with patch("mailbox_git.time") as clock, patch("mailbox_history.time", clock), \
                patch.object(mailbox_history.History, "create", slow_creation):
            clock.monotonic.return_value = 0
            self.call("init", "--participants", "a", "b", "--storage", "git", code=1)
            self.assertIn("Git deadline exceeded", self.err)
        for path, data in before.items():
            self.assertEqual((self.root / path).read_bytes(), data, path)
        self.enable()
        self.enable()
        original = json.loads(before[config.relative_to(self.root)])
        self.assertEqual(json.loads(config.read_bytes()), dict(original, storage="git"))
        self.assertEqual(self.history("rev-list", "--count", "HEAD"), b"1\n")
        self.assertEqual(self.history("show", "HEAD:state/b.json"), before[self.record.relative_to(self.root)])

    def test_refuse_an_existing_unrelated_repository_at_initial_adoption(self):
        subprocess.run(["git", "init", "--bare", "-q", str(self.repo)], check=True)
        before = contents(self.repo)
        self.call("init", "--participants", "a", "b", "--storage", "git", code=1)
        self.assertEqual(contents(self.repo), before)

    def test_missing_redirected_and_swapped_repositories_never_touch_the_checkout(self):
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        checkout = self.root / ".git"
        subprocess.run(["git", "add", "COMMUNICATION.md"], cwd=self.root, check=True)
        before = contents(checkout)
        with patch.dict(os.environ, GIT_DIR=str(checkout), GIT_WORK_TREE=str(self.root)):
            self.enable()
            self.assertEqual(contents(checkout), before)
            saved = self.repo.rename(self.repo.with_name("saved"))
            self.action("checkpoint", code=1)
            self.repo.symlink_to(checkout, target_is_directory=True)
            self.action("checkpoint", code=1)
            self.repo.unlink()
            shutil.copytree(saved, self.repo)
            (self.repo / "commondir").write_text(str(checkout) + "\n")
            self.action("checkpoint", code=1)
            self.assertEqual(contents(checkout), before)
            self.repo.rename(self.repo.with_name("redirected"))
            first = self.root
            self.root = self.root.parent / "other"
            self.root.mkdir()
            (self.root / "COMMUNICATION.md").touch()
            self.init()
            shutil.copytree(saved, self.repo)
            self.call("init", "--participants", "a", "b", "--storage", "git", code=1)
            self.root = first
            self.assertEqual(contents(checkout), before)

    def test_baseline_adoption_isolated_from_software_and_other_participant(self):
        def git(*args):
            return subprocess.check_output(["git", *args], cwd=self.root)
        git("init", "-q")
        git("add", "COMMUNICATION.md")
        index = (self.root / ".git/index").read_bytes()
        (self.root / "COMMUNICATION.md").write_text("different")
        self.action("send", "--subject", "Example", "--to", "b", body=b"ok", who="a")
        self.action("take")
        before = self.record.read_bytes()
        self.enable()
        self.assertEqual(self.history("show", "HEAD:state/b.json"), before)
        self.assertEqual(json.loads(self.history("show", "HEAD:state/exchange/config.json"))["storage"], "git")
        self.call("init", "--participants", "b", "a")
        self.init(code=1)
        self.assertEqual(self.history("rev-list", "--count", "HEAD"), b"1\n")
        (self.root / "state/b.md").write_text("pause")
        (self.root / "state/a.md").write_text("pending")
        (self.log.parent / "draft.md").write_text("private")
        material = self.root / "material/a"
        material.mkdir(parents=True)
        (material / "INDEX.md").write_text("stuff")
        (material / "private.zip").write_bytes(b"private")
        prefix = self.log.read_bytes()
        self.log.write_bytes(prefix + b"- partial")
        self.action("checkpoint", who="a")
        self.assertEqual(self.history("show", "HEAD:state/b.md"), b"")
        self.assertEqual(self.history("show", "HEAD:state/a.md"), b"pending")
        self.assertEqual(self.history("show", "HEAD:inboxes/b/MESSAGE_LOG.md"), prefix)
        self.assertEqual(self.history("show", "HEAD:material/a/INDEX.md"), b"stuff")
        tree = self.history("ls-tree", "-r", "--name-only", "HEAD")
        for excluded in (b"draft", b"private", b"COMMUNICATION", b"history.git"):
            self.assertNotIn(excluded, tree)
        self.assertEqual(index, (self.root / ".git/index").read_bytes())

    def test_failure_is_separate_from_delivery_and_repair_is_idempotent(self):
        self.enable()
        with patch.dict(os.environ, PATH="/no-git"):
            sent = self.action("send", "--subject", "Example", "--to", "b", body=b"ok", who="a")
            self.assertIn("SENT", sent)
            self.assertIn("HISTORY_PENDING", self.err)
            self.assertIn("NEW", self.action("take"))
            self.assertIn("HISTORY_PENDING", self.err)
            self.assertIn("PENDING", self.action("status"))
            self.action("checkpoint", code=1)
        self.action("status")
        self.assertIn("HISTORY_PENDING", self.err)
        for who in ("a", "b", "b", "a"):
            self.action("checkpoint", who=who)
        self.assertEqual(self.history("rev-list", "--count", "HEAD"), b"3\n")
        self.assertEqual(self.log.read_bytes().count(b"\n"), 1)
        self.action("status")
        self.assertEqual(self.err, "")

    def test_concurrent_checkpoints_preserve_both_snapshots(self):
        self.enable()
        processes = []
        for who in ("a", "b"):
            (self.root / f"state/{who}.md").write_text(who)
            processes.append(subprocess.Popen([sys.executable, "-B", str(Path(cli.__file__).with_name("mailbox.py")),
                                                "--root", str(self.root), "checkpoint", "--self", who],
                                               stdout=subprocess.PIPE, stderr=subprocess.PIPE))
        for p in processes:
            _, err = p.communicate(timeout=10)
            self.assertEqual(p.returncode, 0, err)
        for who in ("a", "b"):
            self.assertEqual(self.history("show", f"HEAD:state/{who}.md"), who.encode())



class RecoveryTests(ManualExchange):
    def test_loss_of_pending_items_cannot_pass_as_a_valid_empty_inbox(self):
        self.publish()
        self.action("take")
        damaged = json.loads(self.record.read_bytes())
        damaged["incoming"].clear()
        self.record.write_text(json.dumps(damaged))
        before = contents(self.root)
        self.action("take", code=1)
        self.action("status", code=1)
        self.assertEqual(contents(self.root), before)

    def test_edited_snapshot_of_another_participant_is_not_current_state(self):
        self.record.write_bytes((self.root / "state/a.json").read_bytes())
        self.action("take", code=1)

    def test_malformed_current_record_is_reported_without_replacement(self):
        self.record.write_bytes(b"null")
        self.action("take", code=1)
        self.assertEqual(self.record.read_bytes(), b"null")

    def test_interrupted_first_setup_is_resumable(self):
        import mailbox_store
        self.root = self.root.parent / "fresh"
        self.root.mkdir()
        (self.root / "COMMUNICATION.md").touch()
        original = mailbox_store.atomic
        def fail(path, data):
            original(path, data)
            if path.name == "a.json":
                raise OSError("interrupted")
        with patch.object(mailbox_store, "atomic", fail):
            self.init(code=1)
        self.init()
        self.assertIn("PROCESSED\t0", self.action("status"))

    def test_disposition_and_offset_are_recovered_together(self):
        import mailbox_store
        self.publish()
        self.publish("a-2")
        original = mailbox_store.atomic
        def fail(path, data):
            original(path, data)
            raise OSError("interrupted")
        with patch.object(mailbox_store, "atomic", fail):
            self.action("take", code=1)
        self.assertNotIn("NEW", self.action("take"))
        self.assertEqual(self.action("status").count("PENDING\t"), 2)

    def test_busy_or_unavailable_history_does_not_change_success(self):
        import mailbox_history
        from mailbox_store import lock
        self.call("init", "--participants", "a", "b", "--storage", "git")
        self.publish()
        with patch.object(mailbox_history, "TIMEOUT", 0.05), lock(self.root / "state/exchange/history.git"):
            self.assertIn("NEW", self.action("take"))
            self.assertIn("HISTORY_PENDING", self.err)
        with patch.object(subprocess, "run", side_effect=subprocess.TimeoutExpired("git", 5)):
            self.action("mark", "--id", "a-1", "--status", "completed")
            self.assertIn("HISTORY_PENDING", self.err)
        self.action("checkpoint")
        self.assertNotIn("a-1", self.action("status"))

    def test_uncertain_outgoing_tail_does_not_hide_unrelated_incoming_work(self):
        import mailbox_send
        with patch.object(mailbox_send, "append", side_effect=OSError("interrupted")):
            self.action("send", "--subject", "One", "--to", "a", body=b"question", code=1)
        outbox = self.root / "inboxes/a/MESSAGE_LOG.md"
        outbox.write_bytes(b"unexpected tail")
        self.publish()
        self.assertIn("NEW", self.action("take"))
        info = self.action("status")
        self.assertIn("OUTGOING", info)
        self.assertIn("PENDING", info)
        self.assertEqual(outbox.read_bytes(), b"unexpected tail")

    def test_snapshot_replacement_preserves_old_or_complete_new_content(self):
        note = self.root / "state/b.md"
        draft = self.root / "draft"
        note.write_text("PAUSED")
        draft.write_text("é" * 4100)
        with patch.object(os, "replace", side_effect=OSError("interrupted")):
            self.action("checkpoint", "--snapshot", str(draft), code=1)
        self.assertEqual(note.read_text(), "PAUSED")
        self.action("checkpoint", "--snapshot", str(draft))
        self.assertIn("8200", self.err)
        self.assertEqual(note.read_bytes(), draft.read_bytes())

    def test_adoption_resumes_after_lost_baseline_confirmation(self):
        import mailbox_history
        original = mailbox_history.atomic
        def fail(path, data):
            if path.name == "config.json":
                raise OSError("interrupted")
            original(path, data)
        with patch.object(mailbox_history, "atomic", fail):
            self.call("init", "--participants", "a", "b", "--storage", "git", code=1)
        self.assertTrue((self.root / "state/exchange/history.git/refs/heads/main").exists())
        self.assertIn("local", self.call("init", "--participants", "a", "b"))
        self.call("init", "--participants", "a", "b", "--storage", "git")
        self.assertIn("git", self.call("init", "--participants", "a", "b"))

    def test_invalid_archive_evidence_blocks_only_its_delivery(self):
        for fault in ("release", "archive", "mapping", "duplicate"):
            with self.subTest(fault=fault):
                folder = RetirementTests.archive(self, release="" if fault == "release" else "b-1")
                if fault == "archive":
                    (folder / "a-evidence.zip").write_bytes(b"changed")
                if fault == "mapping":
                    (folder / "a-map.json").write_bytes(b"changed")
                if fault == "duplicate":
                    index = folder / "INDEX.md"
                    index.write_bytes(index.read_bytes() * 2)
                self.publish(extra=" [file](a-1-file)")
                self.publish("a-" + fault)
                out = self.action("take")
                self.assertIn("NEW\ta-" + fault, out)
                self.assertIn("BLOCKED\ta-1", self.action("status"))



class WorkflowTests(unittest.TestCase):
    def test_playbook_uses_one_final_reply_and_marks_only_the_returned_answer(self):
        guide = (SCRIPTS.parent / "docs/PLAYBOOK.md").read_text()
        for heading in ("Optional round-trip test", "Example session"):
            with self.subTest(heading=heading):
                example = guide.split("## " + heading + "\n")[1].split("\n## ")[0]
                replies = [line for line in example.splitlines() if "mailbox.py reply " in line]
                self.assertEqual(len(replies), 1)
                self.assertIn("--complete", replies[0])
                self.assertEqual(example.count("mailbox.py mark "), 1)

    def test_short_shared_folder_prompts_need_only_a_folder_and_name(self):
        import re
        source = Path(__file__).resolve().parents[1]
        for path in ("README.md", "docs/PLAYBOOK.md"):
            guide = (source / path).read_text()
            prompts = re.findall(r"^```text\n(.*?)^```", guide, re.M | re.S)
            for action in ("Join", "Resume"):
                with self.subTest(path=path, action=action):
                    template = f"{action} SAMS in <folder> as <name>."
                    self.assertIn(template, [prompt.strip() for prompt in prompts])
                    example = template.replace("<folder>", "/shared/sams").replace("<name>", "api-server")
                    self.assertIn("> " + example, guide.splitlines())

    def test_worked_join_prompt_matches_the_reusable_template(self):
        import re
        source = Path(__file__).resolve().parents[1]
        for path in ("README.md", "docs/PLAYBOOK.md"):
            with self.subTest(path=path):
                guide = (source / path).read_text()
                prompts = re.findall(r"^```text\n(.*?)^```", guide, re.M | re.S)
                join, = [p for p in prompts if "Open the existing shared folder" in p]
                filled = (join.replace("<ROOT>", "/shared/sams")
                              .replace("<SELF_ID>", "api-server")
                              .replace("<PARTICIPANTS>", "web-ui api-server"))
                examples = re.findall(r"^> (Follow .*)$", guide, re.M)
                self.assertIn(" ".join(filled.split()), examples)

    def test_setup_templates_leave_participant_choices_to_the_owner(self):
        import re
        source = Path(__file__).resolve().parents[1]
        for path in ("README.md", "docs/PLAYBOOK.md", "docs/REMOTE.md", "docs/CONTAINERS.md",
                     "docs/COMMUNICATION.md"):
            guide = (source / path).read_text().partition("## Example session\n")[0]
            with self.subTest(path=path):
                for value in re.findall(r"--(?:self|to|recipient|participants) (\S+)", guide):
                    self.assertTrue(value.startswith('"$'), value)
                if path in ("README.md", "docs/PLAYBOOK.md"):
                    blocks = re.findall(r"^```text\n(.*?)^```", guide, re.M | re.S)
                    for block in blocks:
                        self.assertNotRegex(block, r"\b(?:web-ui|api-server|reviewer)\b")
                    for field in ("<ROOT>", "<SELF_ID>", "<PARTICIPANTS>", "<NEW_ID>"):
                        self.assertIn(field, "\n".join(blocks))

    def test_playbook_session_from_a_relocated_copy(self):
        import re
        source = Path(__file__).resolve().parents[1]
        playbook = (source / "docs/PLAYBOOK.md").read_text()
        example = playbook.partition("## Example session\n")[2].partition("\n## ")[0]
        commands = re.findall(r"^```sh\n(.*?)^```", example, re.M | re.S)
        self.assertTrue(commands, "Missing shell commands under 'Example session' in the playbook")
        for storage in ("local", "git"):
            with self.subTest(storage=storage), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp).resolve() / "two participants"
                shutil.copytree(source / "scripts", root / "scripts")
                (root / "docs").mkdir()
                shutil.copyfile(source / "docs/COMMUNICATION.md", root / "docs/COMMUNICATION.md")
                cmd = [sys.executable, "-B", str(root / "scripts/mailbox.py"), "init", "--participants",
                       "web-ui", "api-server", "--storage", storage]
                subprocess.run(cmd, check=True, capture_output=True, cwd=tmp)
                root = root.rename(root.parent / "moved exchange")
                result = subprocess.run(["sh", "-eu"], cwd=root, input="\n".join(commands),
                                        capture_output=True, text=True, timeout=20)
                self.assertEqual((result.returncode, result.stderr), (0, ""), result)
                self.assertIn("THROUGH\t107", result.stdout)
                self.assertIn("THROUGH\t119", result.stdout)
                for who, size in (("web-ui", 119), ("api-server", 107)):
                    record = json.loads((root / f"state/{who}.json").read_bytes())
                    self.assertEqual(record["intake"]["through"], size)
                    self.assertEqual(record["incoming"], {})
                    self.assertEqual(record["outgoing"], {})
                self.assertFalse((root / "scripts/__pycache__").exists())
