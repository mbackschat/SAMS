"""Verify bounded output without losing outstanding work."""

from unittest.mock import patch

import mailbox_store
from test_mailbox import ManualExchange


class SummaryTests(ManualExchange):
    def test_summary_never_consumes_or_hides_pending_work(self):
        self.publish()
        empty = "PENDING\t0\nBLOCKED\t0\nOUTGOING\t0\nQUEUED\t0\nUNCONFIRMED\t0\n"
        self.assertEqual(self.action("status", "--summary"), empty)
        self.assertIn("NEW\ta-1", self.action("take"))
        with self.log.open("ab") as log:
            log.write(b"- malformed\n")
        self.action("take")
        with patch("mailbox_send.append", side_effect=OSError("interrupted")):
            self.action("send", "--to", "a", "--subject", "Request", body=b"question", code=1)
        self.assertEqual(self.action("status", "--summary"),
                         "PENDING\t1\nBLOCKED\t1\nOUTGOING\t1\nQUEUED\t0\nUNCONFIRMED\t0\n")
        full = self.action("status")
        self.assertIn("PENDING\ta-1", full)
        self.assertIn("BLOCKED\toffset:", full)
        self.assertIn("OUTGOING\tb-", full)


class CheckTests(ManualExchange):
    def test_check_caps_output_and_records_all_arrivals(self):
        for size in (200, 2000):
            for i in range(1 if size == 200 else 201, size + 1):
                self.publish(f"a-{i}")
            count = 200 if size == 200 else 1800
            out = self.action("check")
            self.assertIn(f"NEW\t{count}\n", out)
            self.assertEqual(out.count("CHANGE\t"), 10)
            self.assertIn(f"MORE\t{count-10}\n", out)
            idle = self.action("check")
            self.assertTrue(idle.startswith(f"NEW\t0\nPENDING\t{size}\n"))
            self.assertLessEqual(len(idle.encode()), 256)
            self.assertEqual(idle, "NEW\t0\n" + self.action("status", "--summary"))
            self.assertNotIn("NEW", self.action("take"))
        self.publish("a-reply")
        out = self.action("check")
        self.assertIn("NEW\t1\nPENDING\t2001\n", out)
        self.assertIn(f"CHANGE\tNEW\ta\ta-reply\t{self.log.parent / 'a-reply.md'}\n", out)
        self.assertNotIn("MORE", out)

    def test_check_exposes_conflicts_even_if_counts_do_not_change(self):
        self.publish()
        self.action("check")
        self.action("mark", "--id", "a-1", "--status", "blocked")
        self.publish()
        self.assertNotIn("CHANGE", self.action("check"))
        self.publish(payload=b"changed")
        out = self.action("check")
        self.assertIn("NEW\t0\nPENDING\t0\nBLOCKED\t1\n", out)
        self.assertIn("CHANGE\tBLOCKED\ta\ta-1\n", out)
        offset = self.log.stat().st_size
        with self.log.open("ab") as log:
            log.write(b"- malformed\n")
        self.publish("a-ok")
        out = self.action("check")
        self.assertIn(f"CHANGE\tMALFORMED\ta\toffset:{offset}", out)
        self.assertIn("CHANGE\tNEW\ta\ta-ok", out)

    def test_check_interrupted_after_save_leaves_durable_work(self):
        self.publish()
        write = mailbox_store.atomic

        def stop(path, data):
            write(path, data)
            raise OSError("interrupted")

        with patch.object(mailbox_store, "atomic", stop):
            self.assertEqual(self.action("check", code=1), "")
        self.assertIn("NEW\t0\nPENDING\t1\n", self.action("check"))
        self.assertIn("PENDING\ta-1", self.action("status"))
        self.log.write_bytes(b"")
        self.assertEqual(self.action("check", code=1), "")
        self.assertIn("prefix changed", self.err)

    def test_check_verifies_idle_history_without_repair(self):
        self.call("init", "--participants", "a", "b", "--storage", "git")
        self.publish()
        self.assertIn("NEW\t1", self.action("check"))
        self.assertEqual(self.err, "")
        self.action("status")
        self.assertEqual(self.err, "")
        (self.root / "state/b.md").write_text("uncheckpointed note")
        self.action("check")
        self.assertIn("HISTORY_PENDING", self.err)
        self.action("status")
        self.assertIn("HISTORY_PENDING", self.err)


class PageTests(ManualExchange):
    def setUp(self):
        super().setUp()
        for i in range(5):
            self.publish(f"a-{i}")
        self.action("take")
        self.action("mark", "--id", "a-4", "--status", "blocked", "--ref", "waiting")

    def page(self, *args, **kwargs):
        return self.action("status", "--limit", "2", *args, **kwargs)

    def test_local_pages_cover_each_key_and_ignore_unrecorded_arrivals(self):
        out = self.page()
        self.assertTrue(out.startswith("LOCAL\t5\nBLOCKED\ta-4\t"), out)
        self.publish("a-5")
        keys = []
        for i in range(3):
            lines = out.splitlines()
            keys.extend(row.split("\t")[1] for row in lines[1:] if not row.startswith("NEXT\t"))
            self.assertLessEqual(len(lines), 4)
            if i < 2:
                self.assertTrue(lines[-1].startswith("NEXT\t"))
                out = self.page("--after", lines[-1].split("\t")[1])
        self.assertNotIn("NEXT", out)
        self.assertCountEqual(keys, [f"a-{i}" for i in range(5)])
        self.assertIn("NEW\ta-5", self.action("take"))

    def test_local_pages_reject_stale_wrong_and_malformed_cursors(self):
        cursor = self.page().split("NEXT\t")[1].strip()
        for wrong in ("", "garbage", cursor + "x"):
            self.assertEqual(self.page("--after", wrong, code=1), "")
        self.page("--after", cursor, who="a", code=1)
        self.action("mark", "--id", "a-4", "--status", "blocked", "--ref", "new blocker")
        self.assertEqual(self.page("--after", cursor, code=1), "")
        self.assertIn("restart", self.err.lower())
        cursor = self.page().split("NEXT\t")[1].strip()
        self.call("add", "--participants", "reviewer")
        self.page("--after", cursor, code=1)

    def test_local_pages_validate_options_before_intake(self):
        import io
        from contextlib import redirect_stderr
        for args in (("--limit", "0"), ("--limit", "101"), ("--after", "1"), ("--summary", "--limit", "1")):
            with self.subTest(args=args), self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
                self.action("status", *args)


class ReceiptTests(ManualExchange):
    def interrupt_settlement(self, key):
        write = mailbox_store.atomic

        def stop(path, data):
            write(path, data)
            if path.name == "transaction.json":
                raise OSError("interrupted")

        self.publish(key)
        self.action("take")
        with patch.object(mailbox_store, "atomic", stop):
            self.action("mark", "--id", key, "--status", "completed", code=1)
        return self.receipts.with_name("transaction.json")

    def test_receipt_recovery_refuses_a_conflicting_tail_or_changed_prefix(self):
        self.interrupt_settlement("a-1")
        self.action("status")
        first = self.receipts.read_bytes()
        transaction = self.interrupt_settlement("a-2")
        for damaged in (first + b"bad", first[:-1], first.replace(b"a-1", b"a-X")):
            self.receipts.write_bytes(damaged)
            self.action("status", code=1)
            self.assertEqual(self.receipts.read_bytes(), damaged)
            self.assertTrue(transaction.exists())
        self.receipts.write_bytes(first)
        self.assertNotIn("PENDING", self.action("status"))
        self.assertEqual(len(self.receipts.read_bytes().splitlines()), 2)

    def test_partial_and_complete_receipt_appends_resume_exactly_once(self):
        append = mailbox_store.append_receipt
        for i, size in enumerate((0, 7, None), 1):
            key = f"a-{i}"
            self.publish(key)
            self.action("take")

            def stop(path, offset, data):
                append(path, offset, data[:size])
                raise OSError("interrupted during append")

            with patch.object(mailbox_store, "append_receipt", stop):
                self.action("mark", "--id", key, "--status", "completed", code=1)
            self.assertNotIn(key, self.action("status"))
            self.assertEqual(len(self.receipts.read_bytes().splitlines()), i)
            self.assertNotIn("NEW", self.action("take"))

    def test_recovers_legacy_full_transaction(self):
        import json
        self.publish("a-1")
        self.action("take")
        self.action("mark", "--id", "a-1", "--status", "completed")
        first = self.receipts.read_bytes()
        transaction = self.interrupt_settlement("a-2")
        change = json.loads(transaction.read_bytes())
        legacy = {"state": change["state"], "rows": [json.loads(first), change["row"]]}
        transaction.write_bytes(mailbox_store.encode(legacy))
        self.assertNotIn("PENDING", self.action("status"))
        self.assertEqual(len(self.receipts.read_bytes().splitlines()), 2)
        self.publish("a-3")
        self.action("take")
        saved = self.record.read_bytes()
        transaction.write_bytes(mailbox_store.encode(legacy))
        self.action("status", code=1)
        self.assertEqual(self.record.read_bytes(), saved)

    def test_stale_recovery_never_rolls_back_new_intake(self):
        transaction = self.interrupt_settlement("a-1")
        stale = transaction.read_bytes()
        self.action("status")
        self.publish("a-2")
        self.action("take")
        saved = self.record.read_bytes()
        transaction.write_bytes(stale)
        self.action("status", code=1)
        self.assertEqual(saved, self.record.read_bytes())

    def test_receipt_writes_scale_with_publications_and_individual_completions(self):
        from collections import Counter
        written = Counter()
        atomic = mailbox_store.atomic
        append = mailbox_store.append_receipt

        def replace(path, data):
            if path.name in ("receipts.jsonl", "transaction.json"):
                written[path.parent.name] += len(data)
            atomic(path, data)

        def extend(path, offset, data):
            written[path.parent.name] += len(data)
            append(path, offset, data)

        with patch.object(mailbox_store, "atomic", replace), \
                patch.object(mailbox_store, "append_receipt", extend):
            for i in range(1, 201):
                mid = self.action("send", "--subject", "GET /health", "--to", "b", who="a",
                                  body=b"Check the status endpoint.").split("\t")[1]
                self.action("take")
                self.action("mark", "--id", mid, "--status", "completed")
                if i == 100:
                    baseline = written.copy()
        for who in ("a", "b"):
            with self.subTest(who=who):
                self.assertGreater(baseline[who], 0)
                self.assertLessEqual(written[who], 2.5 * baseline[who])
