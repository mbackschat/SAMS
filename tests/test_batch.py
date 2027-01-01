"""Batch decisions apply only to the reviewed messages, with one recovery boundary."""

import io
import json
import shlex
import subprocess
from unittest.mock import patch

import mailbox_cli
import mailbox_history
import mailbox_store
from tests import SCRIPTS
from tests.test_mailbox import ManualExchange, contents


def line(key, status="completed", note="reviewed"):
    return mailbox_store.encode(dict(id=key, status=status, note=note))


class BatchTests(ManualExchange):
    def setUp(self):
        super().setUp()
        for i in range(1, 5):
            self.publish(f"a-{i}")
        self.action("take")
        self.journal = self.receipts.with_name("transaction.json")

    def batch(self, data, **kw):
        return self.action("mark", "--batch", body=data, **kw)

    def test_selected_ids_return_counts_without_taking_a_later_arrival(self):
        self.action("mark", "--id", "a-4", "--status", "blocked", "--note", "wait")
        self.publish("a-5")
        before = json.loads(self.record.read_bytes())
        args = ("--id", "a-1", "a-2", "a-3", "--status", "completed", "--note", "Read. No action needed.")
        expected = "MARKED\t3\nPENDING\t0\nBLOCKED\t1\n"
        self.assertEqual(self.action("mark", *args), expected)
        after = json.loads(self.record.read_bytes())
        self.assertEqual(after["intake"], before["intake"])
        self.assertEqual(after["incoming"], {"a-4": before["incoming"]["a-4"]})
        rows = [json.loads(row) for row in self.receipts.read_bytes().splitlines()]
        self.assertEqual([row["id"] for row in rows], ["a-1", "a-2", "a-3"])
        self.assertEqual({row["ref"] for row in rows}, {"Read. No action needed."})
        with patch("mailbox_store.atomic", side_effect=AssertionError):
            self.assertEqual(self.action("mark", *args), expected)
        self.assertIn("NEW\ta-5", self.action("take"))

    def test_repeated_id_option_never_silently_keeps_only_the_last(self):
        out = self.action("mark", "--id", "a-1", "--id", "a-3", "--status", "completed", "--ref", "read")
        self.assertEqual(out, "MARKED\t2\nPENDING\t2\nBLOCKED\t0\n")
        self.assertEqual(set(json.loads(self.record.read_bytes())["incoming"]), {"a-2", "a-4"})

    def test_competing_decisions_cannot_split_a_selection(self):
        argv = ["python3", "-IB", str(SCRIPTS / "mailbox.py"), "--root", str(self.root),
                "mark", "--self", "b", "--status", "completed"]
        groups = [("a-1", "a-2"), ("a-2", "a-3")]
        jobs = [subprocess.Popen([*argv, "--id", *ids, "--note", ids[0]], stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, text=True) for ids in groups]
        results = [job.communicate(timeout=10) for job in jobs]
        codes = [job.returncode for job in jobs]
        self.assertCountEqual(codes, [0, 1], results)
        winner = codes.index(0)
        selected = groups[winner]
        self.assertEqual(results[winner], ("MARKED\t2\nPENDING\t2\nBLOCKED\t0\n", ""))
        self.assertEqual(results[1 - winner][0], "")
        self.assertRegex(results[1 - winner][1], "Busy|already completed")
        rows = [json.loads(row) for row in self.receipts.read_bytes().splitlines()]
        self.assertEqual([(row["id"], row["ref"]) for row in rows], [(mid, selected[0]) for mid in selected])
        retained = set(json.loads(self.record.read_bytes())["incoming"])
        self.assertEqual(retained, {"a-1", "a-2", "a-3", "a-4"} - set(selected))

    def test_inline_notes_are_data_and_can_differ_within_one_commit(self):
        note = "checked\t✔\n$(never run)"
        data = (line("a-2", note=note) + line("a-3", "blocked", "waiting") + line("a-1", "pending", "next")
                + b'{"id":"a-4","status":"completed"}')
        before = contents(self.root)
        expected = "MARKED\t4\nPENDING\t1\nBLOCKED\t1\n"
        self.assertEqual(self.batch(data.replace(b"\n", b"\r\n")), expected)
        receipts = [json.loads(r) for r in self.receipts.read_bytes().splitlines()]
        self.assertEqual([(r["id"], r["ref"]) for r in receipts], [("a-2", note), ("a-4", "")])
        incoming = json.loads(self.record.read_bytes())["incoming"]
        self.assertEqual({k: (r["status"], r["ref"]) for k, r in incoming.items()},
                         {"a-1": ("pending", "next"), "a-3": ("blocked", "waiting")})
        after = contents(self.root)
        changed = {path for path in before.keys() | after if before.get(path) != after.get(path)}
        self.assertEqual(changed, {p.relative_to(self.root) for p in (self.receipts, self.record)})
        with patch("mailbox_store.atomic", side_effect=AssertionError):
            self.assertEqual(self.batch(data), expected)

    def test_literal_decisions_need_no_shell_redirection_or_extra_process(self):
        data = (line("a-1", note="First entry") + line("a-2", note="Second entry"))
        args = data.decode().splitlines()
        before = contents(self.root)
        self.action("mark", "--batch", args[0], args[0], code=1)
        self.assertIn("argument 2", self.err)
        self.assertIn("duplicate id", self.err)
        self.action("mark", "--batch", *args, " " * 65537, code=1)
        self.assertIn("65536", self.err)
        self.assertEqual(contents(self.root), before)
        command = ["--root", str(self.root), "mark", "--self", "b", "--batch", *args]
        with patch("sys.stdout", new_callable=io.StringIO) as out, patch("sys.stdin", None):
            self.assertEqual(mailbox_cli.main(command), 0)
        self.assertEqual(out.getvalue(), "MARKED\t2\nPENDING\t2\nBLOCKED\t0\n")
        committed = contents(self.root)
        self.assertEqual(self.batch(data), out.getvalue())
        self.assertEqual(contents(self.root), committed)

    def test_late_bad_lines_explain_the_error_without_echoing_notes_or_writing(self):
        original = contents(self.root)
        for row, hint in (
                (b'\xff', "UTF-8"), (b'\n', "JSON"), (b'{', "column"), (b'[]', "object"),
                (b'{"id":"a-2","status":"completed","id":"a-3"}', "duplicate"),
                (b'{"id":"a-2","op":"send"}', "op"), (line("a-2", "cancelled"), "status"),
                (line("a-2", note=False), "note"), (b'{"id":"a-2","status":"completed","note":"\\ud800"}', "note"),
                (line("a-1"), "duplicate"), (line("#2"), "id"), (line("offset:0"), "id"),
                (line("a-unknown"), "id"), (line("a-2", None), "status"), (line(2), "id"),
                (b'{"id":"a-2"}', "status"), (b'{"status":"blocked"}', "id")):
            with self.subTest(row=row):
                self.assertEqual(self.batch(line("a-1", note="private result") + row, code=1), "")
                self.assertIn("line 2", self.err.lower())
                self.assertIn(hint.lower(), self.err.lower())
                self.assertNotIn("private result", self.err)
                self.assertEqual(contents(self.root), original)

    def test_finite_input_and_incompatible_arguments(self):
        before = contents(self.root)
        for data, hint in ((b"", "empty"), (b" " * 65537, "65536"),
                           (b"".join(line(f"a-{i}") for i in range(101)), "100")):
            self.assertEqual(self.batch(data, code=1), "")
            self.assertIn(hint, self.err.lower())
        for flags in (("--batch", "--id", "a-1"), ("--batch", "--note", "x"), ("--batch", "--status", "pending"),
                      ("--batch", "--self", "a"), ("--batch", "{}", "--batch", "{}"),
                      ("--id", "a-1", "a-2", "--status", "cancelled", "--note", "no"),
                      ("--id", "a-1", "--status", "pending", "--status", "completed"), ("--id", "a-1")):
            with self.subTest(flags=flags), self.assertRaises(SystemExit) as error:
                self.action("mark", *flags, body=line("a-1"))
            self.assertEqual(error.exception.code, 2)
        self.assertEqual(contents(self.root), before)

    def test_help_matches_file_and_inline_examples_and_never_prompts_for_a_file(self):
        argv = ["python3", "-IB", str(SCRIPTS / "mailbox.py"), "--root", str(self.root)]
        help_text = subprocess.check_output([*argv, "mark", "--help"], text=True, timeout=5)
        self.assertIn("--batch < decisions.jsonl", help_text)
        self.assertIn("--ref", help_text)
        self.assertIn("65536", help_text)
        single, inline, batch = [s for s in help_text.splitlines() if s.startswith("  python3")]
        self.assertEqual(shlex.split(single)[3:], ["mark", "--self", "b", "--id", "a-1", "a-2",
                                                  "--status", "completed", "--note", "Reviewed"])
        commands = shlex.split(batch.split("<<")[0])[3:]
        self.assertEqual(shlex.split(inline)[3:7], commands)
        self.assertEqual([json.loads(arg)["id"] for arg in shlex.split(inline)[7:]], ["a-1", "a-2"])
        data = help_text.split("<<'JSONL'\n")[1].split("JSONL\n")[0].encode()
        file = self.root.parent / "review decisions.jsonl"
        file.write_bytes(data)
        with file.open("rb") as stream:
            result = subprocess.check_output([*argv, *commands], stdin=stream, timeout=5)
        self.assertEqual(result, b"MARKED\t2\nPENDING\t2\nBLOCKED\t1\n")
        self.assertEqual(file.read_bytes(), data)
        before = contents(self.root)
        self.assertEqual(subprocess.check_output([*argv, *commands], input=data, timeout=5), result)
        self.assertEqual(contents(self.root), before)

    def test_grouped_decisions_refuse_a_duplicate_missing_or_excess_id_as_a_unit(self):
        before = contents(self.root)
        for ids, error in ((("a-1", "a-1"), "duplicate id"), (("a-1", "a-other"), "unknown id"),
                           (("a-1", "#2"), "full message ID"), (["a-1"] * 101, "100")):
            self.action("mark", "--id", *ids, "--status", "completed", code=1)
            self.assertIn(error, self.err)
            self.assertEqual(contents(self.root), before)

    def test_exact_row_and_byte_limits_and_a_bad_last_decision(self):
        for n in range(5, 101):
            self.publish(f"a-{n}")
        self.action("take")
        self.publish("a-101")
        first = b"".join(line(f"a-{n}", note=f"✔ {n}") for n in range(1, 100))
        note = "x" * (65536 - len(first) - len(line("a-100", note="")))
        data = first + line("a-100", note=note)
        self.assertEqual(len(data), 65536)
        before = contents(self.root)
        for invalid, reason in ((data + b"\n", "65536"), (first + line("a-999", note=note), "line 100")):
            self.assertEqual(self.batch(invalid, code=1), "")
            self.assertIn(reason, self.err)
            self.assertEqual(contents(self.root), before)
        result = "MARKED\t100\nPENDING\t0\nBLOCKED\t0\n"
        self.assertEqual(self.batch(data), result)
        after = contents(self.root)
        self.assertEqual(self.batch(data), result)
        self.assertEqual(contents(self.root), after)
        receipts = [json.loads(row) for row in self.receipts.read_bytes().splitlines()]
        self.assertEqual([(r["id"], r["ref"]) for r in receipts],
                         [(row["id"], row["note"]) for row in map(json.loads, data.splitlines())])
        self.assertIn("NEW\ta-101", self.action("take"))

    def test_batch_refuses_stale_work_and_final_reply_reservations_as_a_unit(self):
        self.action("mark", "--id", "a-2", "--status", "blocked", "--note", "hold")
        self.action("mark", "--id", "a-3", "--status", "completed", "--note", "other result")
        with patch("mailbox_send.append", side_effect=OSError("interrupted")):
            self.action("reply", "a-4", "--thread", "a-4", "--complete", body=b"answer", code=1)
        before = contents(self.root)
        for key in ("a-2", "a-3", "a-4"):
            self.assertEqual(self.batch(line("a-1") + line(key), code=1), "")
            self.assertIn("line 2", self.err)
            self.assertEqual(contents(self.root), before)
        self.action("mark", "--id", "a-3", "--status", "pending")
        before = contents(self.root)
        self.batch(line("a-1") + line("a-3"), code=1)
        self.assertIn("reopened", self.err)
        self.assertEqual(contents(self.root), before)

    def test_only_a_wholly_unchanged_selection_can_replay_a_settled_decision(self):
        data = line("a-1") + line("a-2", "blocked", "hold")
        confirmed = self.batch(data)
        before = contents(self.root)
        for mixed, location in ((line("a-1") + line("a-3"), "line 1"), (line("a-3") + data, "line 2"),
                                (line("a-3") + line("a-2", "blocked", "hold"), "line 2")):
            with self.subTest(location=location):
                self.assertEqual(self.batch(mixed, code=1), "")
                self.assertIn(location, self.err)
                self.assertEqual(contents(self.root), before)
        self.assertEqual(self.batch(data), confirmed)

    def test_unknown_id_in_a_large_input_keeps_the_diagnostic_short(self):
        self.batch(line("a-1") + line("a-" + "0" * 5000), code=1)
        self.assertIn("line 2", self.err)
        self.assertLess(len(self.err.encode()), 512)

    def test_paused_busy_changed_message_or_changed_index_cannot_be_completed(self):
        data = line("a-1") + line("a-2")
        with mailbox_store.lock(self.receipts.parent):
            self.batch(data, code=1)
            self.assertIn("Busy", self.err)
        pause = self.receipts.with_name("paused.json")
        pause.touch()
        self.batch(data, code=1)
        self.assertIn("paused", self.err)
        pause.unlink()
        for path in (self.log.parent / "a-2.md", self.log):
            original = path.read_bytes()
            path.write_bytes(b"X" + original[1:])
            before = contents(self.root)
            self.assertEqual(self.batch(data, code=1), "")
            self.assertEqual(contents(self.root), before)
            path.write_bytes(original)

    def test_receipt_tail_recovers_all_decisions_once_without_rewriting_past_receipts(self):
        self.action("mark", "--id", "a-1", "--status", "completed", "--note", "earlier")
        prior = self.receipts.read_bytes()
        data = line("a-2") + line("a-3", "blocked", "wait") + line("a-4")
        append = mailbox_store.append_receipt

        def partial(path, offset, payload):
            self.assertEqual(payload.count(b"\n"), 2)
            self.assertEqual(offset, len(prior))
            append(path, offset, payload[:payload.index(b"\n") + 4])
            raise OSError("interrupted")

        with patch("mailbox_store.append_receipt", partial):
            self.assertEqual(self.batch(data, code=1), "")
        self.assertIn("interrupted", self.err)
        self.assertIn("identical", self.err)
        self.assertNotIn("Nothing marked", self.err)
        self.assertTrue(self.journal.exists())
        self.assertNotIn(b"earlier", self.journal.read_bytes())
        partial_bytes = self.receipts.read_bytes()
        for corrupted in (partial_bytes + b"x", partial_bytes.replace(b"earlier", b"changed")):
            self.receipts.write_bytes(corrupted)
            self.batch(data, code=1)
            self.assertIn("conflicting tail", self.err)
            self.assertEqual(self.receipts.read_bytes(), corrupted)
        self.receipts.write_bytes(partial_bytes)
        self.assertEqual(self.batch(data), "MARKED\t3\nPENDING\t0\nBLOCKED\t1\n")
        self.assertTrue(self.receipts.read_bytes().startswith(prior))
        self.assertFalse(self.journal.exists())
        self.assertEqual(len(self.receipts.read_bytes().splitlines()), 3)

    def test_one_save_for_pending_work_and_one_append_for_a_completion_batch(self):
        original = mailbox_store.atomic
        append = mailbox_store.append_receipt
        with patch("mailbox_store.atomic", wraps=original) as writes, \
                patch("mailbox_store.append_receipt", wraps=append) as appends:
            self.batch(line("a-1", "pending", "next") + line("a-2", "blocked", "wait"))
            self.assertEqual([call.args[0] for call in writes.call_args_list], [self.record])
            appends.assert_not_called()
            writes.reset_mock()
            self.batch(line("a-3") + line("a-4"))
            self.assertEqual([call.args[0] for call in writes.call_args_list], [self.journal, self.record])
            appends.assert_called_once()

    def test_replay_after_full_append_or_state_replacement_keeps_receipts_and_unrelated_pending(self):
        original = mailbox_store.atomic
        for fail_after, pair in ((False, ("a-1", "a-2")), (True, ("a-3", "a-4"))):
            def interrupted(path, data):
                if path != self.record or fail_after:
                    original(path, data)
                if path == self.record:
                    raise OSError("test stop")

            data = line(pair[0]) + line(pair[1])
            with patch("mailbox_store.atomic", interrupted):
                self.assertEqual(self.batch(data, code=1), "")
            self.assertTrue(self.journal.exists())
            complete = self.receipts.read_bytes()
            self.assertIn("MARKED\t2", self.batch(data))
            self.assertEqual(self.receipts.read_bytes(), complete)
            self.assertFalse(self.journal.exists())
        self.assertEqual([json.loads(r)["id"] for r in complete.splitlines()], ["a-1", "a-2", "a-3", "a-4"])

    def test_changed_attachment_cannot_be_hidden_by_a_batch(self):
        attachment = self.log.parent / "a-5-notes.txt"
        attachment.write_bytes(b"v1")
        self.publish("a-5", extra=" [notes](a-5-notes.txt)")
        self.action("take")
        attachment.write_bytes(b"v2")
        before = contents(self.root)
        self.assertEqual(self.batch(line("a-1") + line("a-5"), code=1), "")
        self.assertIn("Payload changed", self.err)
        self.assertEqual(contents(self.root), before)

    def test_batch_input_is_bounded_and_read_before_taking_the_participant_lock(self):
        class Decisions(io.BytesIO):
            def read(stream, size=-1):
                self.assertTrue(0 < size <= 65537)
                with mailbox_store.lock(self.receipts.parent):
                    return super().read(size)

        args = mailbox_cli.arguments(["--root", str(self.root), "mark", "--self", "b", "--batch"])
        with patch("sys.stdout", new_callable=io.StringIO) as out:
            mailbox_cli.execute(args, Decisions(line("a-1") + line("a-2")))
        self.assertEqual(out.getvalue(), "MARKED\t2\nPENDING\t2\nBLOCKED\t0\n")


class HistoryBatchTests(ManualExchange):
    storage = "git"

    def test_one_history_checkpoint_for_the_whole_batch(self):
        for mid in ("a-1", "a-2", "a-3"):
            self.publish(mid)
        self.action("take")
        with patch("mailbox_history.checkpoint", wraps=mailbox_history.checkpoint) as check:
            for _ in range(2):
                self.assertEqual(self.action("mark", "--id", "a-1", "a-2", "a-3", "--status", "completed"),
                                 "MARKED\t3\nPENDING\t0\nBLOCKED\t0\n")
                self.assertEqual(self.err, "")
            check.assert_called_once()
        self.action("status")
        self.assertEqual(self.err, "")
