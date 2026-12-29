"""Verify bounded output without losing outstanding work."""

import json
import os
from pathlib import Path
from unittest.mock import patch

import mailbox_entries
import mailbox_store
from tests.test_mailbox import Exchange, ManualExchange, contents


class SentTests(Exchange):
    def send(self, to="b"):
        return self.action("send", "--to", to, "--subject", "Request", who="a", body=b"private").split("\t")[1]

    def sent(self, *args, **kw):
        return self.action("status", "--sent", *args, who="a", **kw)

    def test_receipt_follows_reopened_work_without_disclosing_references(self):
        self.assertEqual(self.sent(), "LOCAL\t0\n")
        mid = self.send()
        self.assertEqual(self.sent(), f"LOCAL\t1\nNOT_TAKEN\t{mid}\tb\n")
        self.action("take")
        for state in ("pending", "blocked", "completed", "pending", "completed"):
            self.action("mark", "--id", mid, "--status", state, "--ref", "private result")
            before = contents(self.root)
            with patch("mailbox_store.read", wraps=mailbox_store.read) as read:
                self.assertEqual(self.sent(mid), f"LOCAL\t1\n{state.upper()}\t{mid}\tb\n")
            self.assertFalse(any(c.args[0].name.endswith(".md") and c.args[0].name != "MESSAGE_LOG.md"
                                 for c in read.call_args_list))
            self.assertEqual(contents(self.root), before)

    def test_expanded_pair_and_new_route_have_independent_receipts(self):
        first = self.send()
        self.action("take")
        self.call("add", "--participants", "c")
        second = self.send("c")
        self.assertEqual(self.sent(), f"LOCAL\t2\nNOT_TAKEN\t{second}\tc\nPENDING\t{first}\tb\n")
        self.action("take", who="c")
        self.action("mark", "--id", second, "--status", "completed", who="c")
        self.assertIn(f"COMPLETED\t{second}\tc", self.sent())
        self.action("status", "--sent", second, who="b", code=1)

    def test_bounded_listing_and_exact_lookup_ignore_cancelled_intentions(self):
        ids = [self.send() for _ in range(12)]
        with patch("mailbox_send.append", side_effect=OSError("interrupted")):
            self.action("send", "--to", "b", "--subject", "stop", who="a", body=b"stop", code=1)
        key, = json.loads((self.root / "state/a.json").read_bytes())["outgoing"]
        self.action("mark", "--id", key, "--status", "cancelled", "--ref", "stop", who="a")
        rows = self.sent().splitlines()
        self.assertEqual(rows[0], "LOCAL\t12")
        self.assertEqual([row.split("\t")[1] for row in rows[1:-1]], list(reversed(ids[-10:])))
        self.assertEqual(rows[-1], "MORE\t2")
        self.assertIn(ids[0], self.sent(ids[0]))
        self.sent(key, code=1)

    def test_never_repairs_either_side_or_reports_success_on_corruption(self):
        mid = self.send()
        self.action("take")
        self.action("mark", "--id", mid, "--status", "completed")
        for path in (self.root / "state/a/transaction.json", self.root / "state/b/transaction.json",
                     self.receipts, self.log, self.record):
            with self.subTest(path=path):
                original = path.read_bytes() if path.exists() else None
                path.write_bytes(b"damaged")
                before = contents(self.root)
                self.assertEqual(self.sent(code=1), "")
                self.assertEqual(contents(self.root), before)
                if original is None:
                    path.unlink()
                else:
                    path.write_bytes(original)

    def test_peer_alone_recovers_a_real_interrupted_completion(self):
        mid = self.send()
        self.action("take")
        with patch("mailbox_store.append_receipt", side_effect=OSError("interrupted")):
            self.action("mark", "--id", mid, "--status", "completed", code=1)
        before = contents(self.root)
        self.assertEqual(self.sent(code=1), "")
        self.assertIn("Unfinished transaction for b", self.err)
        self.assertEqual(contents(self.root), before)
        self.action("status")
        self.assertIn("COMPLETED", self.sent())

    def test_conflict_after_completion_and_changed_payload_do_not_imply_success(self):
        mid = self.send()
        self.action("take")
        self.action("mark", "--id", mid, "--status", "completed")
        (self.log.parent / (mid + ".md")).write_bytes(b"changed")
        self.log.write_bytes(self.log.read_bytes() * 2)
        self.action("take")
        self.assertIn("BLOCKED", self.sent())
        self.assertNotIn("COMPLETED", self.sent())
        second = self.send()
        (self.log.parent / (second + ".md")).write_bytes(b"changed")
        self.action("take")
        self.assertEqual(self.sent(code=1), "")
        self.assertIn("different files", self.err)

    def test_unsettled_publication_recovery_requires_normal_status(self):
        with patch.object(mailbox_store.Store, "settle", side_effect=OSError("interrupted")):
            self.action("send", "--to", "b", "--subject", "test", who="a", body=b"ok", code=1)
        before = contents(self.root)
        self.assertEqual(self.sent(), "LOCAL\t0\n")
        self.assertEqual(contents(self.root), before)
        self.action("status", who="a")
        self.assertIn("NOT_TAKEN", self.sent())

    def test_read_only_lookup_never_checkpoints_history_or_locks_the_recipient(self):
        self.call("init", "--participants", "a", "b", "--storage", "git")
        mid = self.send()
        with mailbox_store.lock(self.receipts.parent), patch("subprocess.run", side_effect=AssertionError):
            self.assertIn(mid, self.sent())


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
    def test_described_read_fits_an_ordinary_review_but_never_expands_a_truncated_prefix(self):
        for i, size in enumerate((2364, 4096, 4097, 18000), 1):
            payload = b"review " + b"x" * (size - 7)
            self.publish(f"a-{i}", payload=payload)
            path = self.log.parent / f"a-{i}.md"
            with patch.object(mailbox_entries, "read", wraps=mailbox_store.read) as read:
                out = self.action("check", "--read", "--describe")
            self.assertEqual(sum(call.args == (path,) for call in read.call_args_list), 1)
            state, body = out.splitlines()[-1].split("\t")[-2:]
            self.assertEqual(state, "FULL" if size <= 4096 else "TRUNCATED")
            self.assertEqual(json.loads(body).encode(), payload if size <= 4096 else payload[:1024])
            self.assertLessEqual(len(out.encode()), 8192)
        self.publish("a-5", payload=b"x" * 2364)
        self.assertIn("\tTRUNCATED\t", self.action("check", "--describe", "--read", "1024"))

    def test_adaptive_read_does_not_crowd_out_short_previews_or_exceed_the_batch_limit(self):
        for i in range(5):
            self.publish(f"a-{i}", payload=b"x" * 2400)
        out = self.action("check", "--describe", "--read")
        self.assertLessEqual(len(out.encode()), 8192)
        self.assertEqual(out.count("CHANGE\tNEW"), 5)
        self.assertIn("PENDING\t5", out)
        self.publish("a-6", payload=b"\x01" * 4000)
        out = self.action("check", "--describe", "--read")
        self.assertIn("\tTRUNCATED\t", out)
        self.assertLessEqual(len(out.encode()), 8192)

    def test_pending_check_returns_verified_prior_work_and_new_bytes_without_duplicates(self):
        self.publish("a-1", payload=b"first review")
        self.action("check")
        self.action("mark", "--id", "a-1", "--status", "pending", "--ref", "Already investigated")
        self.publish("a-2", payload=b"second review")
        out = self.action("check", "--pending", "--read", "--describe")
        self.assertIn("NEW\t1\nPENDING\t2", out)
        self.assertIn("OPEN\tPENDING\ta\ta-1", out)
        self.assertIn("Already investigated", out)
        self.assertEqual(out.count("first review"), 1)
        self.assertEqual(out.count("second review"), 1)
        self.assertEqual(out.count("\tFULL\t"), 2)
        self.assertNotIn("first review", self.action("check", "--pending"))
        self.assertNotIn("first review", self.action("check", "--read", "--describe"))
        (self.log.parent / "a-1.md").write_text("replaced")
        out = self.action("check", "--pending", "--read", "--describe", code=1)
        self.assertNotIn("replaced", out)
        self.assertIn("changed", self.err)

    def test_pending_check_reports_the_final_reply_if_completion_was_interrupted(self):
        mid = self.action("send", "--subject", "Request", "--to", "b", who="a", body=b"review").split("\t")[1]
        self.action("check")
        with patch("mailbox_cli.mark", side_effect=ValueError("interrupted")):
            sent = self.action("reply", mid, "--complete", body=b"reviewed", code=1)
        self.assertIn("SENT\t", sent)
        self.assertIn("FINAL_REPLY\t" + sent.split("\t")[1], self.action("check", "--pending", "--describe"))

    def test_description_counts_complete_entries_across_checks_without_an_extra_log_read(self):
        self.publish(name="Héllo")
        self.action("take")
        with self.log.open("ab") as log:
            log.write(b"comment\n- invalid\n")
        self.publish("a-2", name='Review "A"')
        with patch.object(mailbox_entries, "read", wraps=mailbox_store.read) as read:
            out = self.action("check", "--read", "--describe")
        self.assertEqual(sum(call.args == (self.log,) for call in read.call_args_list), 1)
        self.assertIn('Message #3 from a with subject "Review \\"A\\"" sent at 01 Jan 2026 10:00:00 UTC', out)
        self.assertIn("MALFORMED", out)
        self.assertIn("UNTRUSTED\tFULL", out)
        self.assertNotIn("Message #", self.action("check", "--describe"))
        self.publish("a-3", name="Grüße")
        taken = self.action("take", "--describe")
        self.assertIn('Message #4 from a with subject "Grüße" sent at 01 Jan 2026 10:00:00 UTC', taken)
        self.assertNotIn("THROUGH", taken)
        self.assertIn("THROUGH", self.action("take"))

    def test_description_bounds_quoted_text_and_hides_conflicting_subjects(self):
        self.publish(name="secret")
        self.publish(name="conflict")
        for i in range(2, 12):
            self.publish(f"a-{i}", name="🚀" * 1000, payload=b"x" * 1024)
        out = self.action("check", "--read", "--describe")
        self.assertNotIn("secret", out)
        self.assertNotIn("conflict", out)
        self.assertIn("CHANGE\tBLOCKED", out)
        self.assertIn("MORE\t", out)
        self.assertLessEqual(len(out.encode()), 8192)
        self.assertIn("NEW\t0", self.action("check"))

    def test_extended_read_counts_headers_and_preserves_utf8_boundaries(self):
        prefix = b"# Reply\n\n" + b"h" * 280 + b"\n\n"
        for i, size in enumerate((1144, 1306, 1056, 2048, 2049), 1):
            payload = prefix + b"x" * (size - len(prefix))
            self.publish(f"a-{i}", payload=payload)
            row = self.action("check", "--read", "2048").splitlines()[-1].split("\t")
            self.assertEqual(row[-3:], ["UNTRUSTED", "FULL" if size <= 2048 else "TRUNCATED",
                                        json.dumps(payload[:2048].decode())])
        self.publish("a-6", payload=b"x" * 2047 + "🦊".encode())
        out = self.action("check", "--read", "2048")
        self.assertEqual(out.splitlines()[-1].split("\t")[-2:], ["TRUNCATED", json.dumps("x" * 2047)])

    def test_extended_read_keeps_batch_cap_and_rejects_unsupported_sizes_before_intake(self):
        for i in range(1, 7):
            self.publish(f"a-{i}", payload=b"x" * 2048)
        with self.assertRaises(SystemExit):
            self.action("check", "--read", "2049")
        out = self.action("check", "--read", "2048")
        self.assertLessEqual(len(out.encode()), 8192)
        self.assertTrue(out.startswith("NEW\t6\nPENDING\t6\n"))
        self.assertEqual(out.count("\tFULL\t"), 3)
        self.assertTrue(out.endswith("MORE\t3\n"))
        self.assertIn("NEW\t0\n", self.action("check", "--read", "2048"))

    def test_read_uses_the_verified_bytes_once_and_escapes_untrusted_content(self):
        body = '✓\t\nMORE\t42\n\x1b[31m'
        self.publish(payload=body.encode())
        path = self.log.parent / "a-1.md"
        with patch.object(mailbox_entries, "read", wraps=mailbox_store.read) as read:
            out = self.action("check", "--read")
        self.assertEqual(sum(call.args == (path,) for call in read.call_args_list), 1)
        self.assertEqual(len(out.splitlines()), 7)
        row = out.splitlines()[-1].split("\t")
        self.assertEqual(row[:4], ["CHANGE", "NEW", "a", "a-1"])
        self.assertEqual(json.loads(row[4]), str(path))
        self.assertEqual(row[5:7], ["UNTRUSTED", "FULL"])
        self.assertEqual(json.loads(row[7]), body)
        self.assertNotIn("\x1b", out)
        self.assertEqual(self.action("check", "--read"), "NEW\t0\n" + self.action("status", "--summary"))
        self.assertNotIn("MORE", self.record.read_text())
        self.assertIn("PENDING\ta-1", self.action("status"))

    def test_read_caps_utf8_and_total_output_but_records_every_message(self):
        self.publish("a-1", payload=b"x" * 1023 + "🦊".encode())
        for i in range(2, 15):
            self.publish(f"a-{i}", payload=b"\0" * 1024)
        out = self.action("check", "--read")
        self.assertLessEqual(len(out.encode()), 8192)
        rows = out.splitlines()
        self.assertEqual(rows[1], "PENDING\t14")
        self.assertEqual(rows[6].split("\t")[-2:], ["TRUNCATED", json.dumps("x" * 1023)])
        self.assertIn("\tFULL\t", rows[7])
        self.assertEqual(rows[8:], ["MORE\t12"])
        self.assertEqual(self.action("status").count("PENDING\t"), 14)

    def test_read_suppresses_conflicts_missing_files_and_invalid_text(self):
        self.publish("a-1", payload=b"confidential")
        self.publish("a-2", payload=b"unavailable")
        (self.log.parent / "a-2.md").unlink()
        self.publish("a-3", payload=b"\xff")
        for i in range(4, 11):
            self.publish(f"a-{i}")
        self.publish("a-1", name="Conflict", payload=b"confidential")
        out = self.action("check", "--read")
        self.assertIn("BLOCKED\t2\n", out)
        self.assertIn("CHANGE\tBLOCKED\ta\ta-1\n", out)
        self.assertIn("CHANGE\tBLOCKED\ta\ta-2\n", out)
        self.assertIn("\tNON_UTF8\t", out)
        self.assertNotIn("confidential", out)
        self.assertIn("MORE\t1", out)

    def test_read_omits_attachment_bytes_and_survives_a_failed_save(self):
        attachment = self.root / "example.txt"
        attachment.write_text("attachment secret")
        self.action("send", "--subject", "Request", "--to", "b", "--attach", str(attachment),
                    who="a", body=b"message text")
        with patch.object(mailbox_store, "atomic", side_effect=OSError("interrupted")):
            self.assertEqual(self.action("check", "--read", code=1), "")
        out = self.action("check", "--read")
        self.assertIn("message text", out)
        self.assertNotIn("attachment secret", out)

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


class IdleCheckTests(ManualExchange):
    def finish(self, mid="a-1"):
        self.publish(mid)
        self.action("take")
        self.action("mark", "--id", mid, "--status", "completed")

    def load_for_check(self):
        store = mailbox_store.Store(self.root, "b", mailbox_store.configuration(self.root))
        with mailbox_store.lock(store.directory):
            return store.load_for_check(), store

    def edit_state(self, **fields):
        exchange = mailbox_store.configuration(self.root)["exchangeId"]
        state = mailbox_store.load_current(self.root, "b", exchange)
        state.update(fields)
        self.record.write_bytes(mailbox_store.encode(mailbox_store.sealed(state, exchange, "b")))

    def test_idle_check_verifies_history_once_in_chunks_without_parsing_settled_receipts(self):
        for i in range(19):
            self.publish(f"a-{i}", name="x" * 4096)
        self.action("take")
        for i in range(18):
            self.action("mark", "--id", f"a-{i}", "--status", "completed")
        before = contents(self.root)
        sizes = {self.receipts: 0, self.log: 0}
        original_open, decode = Path.open, json.loads

        def watch(path, *args, **kwargs):
            handle = original_open(path, *args, **kwargs)
            if path in sizes:
                original_read = handle.read

                def read(size=-1):
                    self.assertTrue(0 < size <= 65536, (path, size))
                    data = original_read(size)
                    sizes[path] += len(data)
                    return data

                handle.read = read
            return handle

        def parse(data, **kwargs):
            if isinstance(data, bytes):
                self.assertNotIn(b'"direction":', data)
            return decode(data, **kwargs)

        with patch.object(Path, "open", watch), patch.object(json, "loads", parse):
            out = self.action("check", "--read", "--describe")
        self.assertEqual(out, "NEW\t0\n" + self.action("status", "--summary"))
        self.assertIn("PENDING\t1", out)
        for path, size in sizes.items():
            self.assertGreater(size, 65536)
            self.assertEqual(size, path.stat().st_size)
        self.assertEqual(before, contents(self.root))

    def test_idle_check_refuses_same_size_edits_and_truncation_even_with_old_timestamps(self):
        self.finish()
        self.assertTrue(self.load_for_check()[0])
        before = self.record.read_bytes()
        for path, error in ((self.receipts, "Damaged receipts"), (self.log, "prefix changed")):
            data, stat = path.read_bytes(), path.stat()
            for damaged in (data.replace(b"a-1", b"a-X"), data[:-1]):
                path.write_bytes(damaged)
                os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
                self.assertEqual("", self.action("check", code=1))
                self.assertIn(error, self.err)
                self.assertEqual(self.record.read_bytes(), before)
            path.write_bytes(data)
        bad = self.log.read_bytes()[:-1] + b"!"
        self.log.write_bytes(bad)
        self.edit_state(intake=dict(through=len(bad), sha256=mailbox_store.digest(bad)))
        self.action("check", code=1)
        self.assertIn("prefix changed", self.err)

    def test_old_writer_or_missing_summary_requires_the_original_receipt_validation(self):
        self.finish()
        original = self.record.read_bytes()
        state = json.loads(original)
        del state["receiptRoutesSha256"], state["stateSha256"]
        exchange = mailbox_store.configuration(self.root)["exchangeId"]
        self.record.write_bytes(mailbox_store.encode(mailbox_store.sealed(state, exchange, "b")))
        before = contents(self.root)
        self.assertFalse(self.load_for_check()[0])
        self.assertEqual(contents(self.root), before)
        for proof in (None, {}, "0" * 64):
            self.edit_state(receiptRoutesSha256=proof)
            idle, store = self.load_for_check()
            self.assertFalse(idle)
            self.assertIn(("incoming", "a-1"), store.done)
        self.record.write_bytes(original)
        duplicate = self.receipts.read_bytes() * 2
        self.receipts.write_bytes(duplicate)
        self.edit_state(receiptsSha256=mailbox_store.digest(duplicate))
        self.action("check", code=1)
        self.assertIn("Invalid receipt", self.err)

    def test_idle_check_catches_a_racing_append_and_ignores_only_an_unfinished_tail(self):
        self.finish()
        unchanged = mailbox_store._unchanged

        def append(path, *args):
            if path == self.log:
                self.publish("a-2")
            return unchanged(path, *args)

        with patch.object(mailbox_store, "_unchanged", append):
            self.assertIn("CHANGE\tNEW\ta\ta-2", self.action("check"))
        with self.log.open("ab") as log:
            log.write(b"- partial")
        self.assertIn("NEW\t0\nPENDING\t1", self.action("check"))
        with self.log.open("ab") as log:
            log.write(b"\n")
        self.assertIn("CHANGE\tMALFORMED", self.action("check"))
        self.assertIn("NEW\t0\nPENDING\t1\nBLOCKED\t1", self.action("check"))

    def test_missing_inbox_and_invalid_active_record_remain_errors_after_settlement(self):
        self.finish()
        self.edit_state(incoming={"a-1": {"status": "completed"}})
        self.action("check", code=1)
        self.assertIn("Invalid disposition", self.err)
        self.edit_state(incoming={})
        self.log.unlink()
        with self.assertRaisesRegex(ValueError, "Missing established file"):
            self.load_for_check()

    def test_late_member_first_arrival_and_missing_established_outbox(self):
        self.finish()
        self.call("add", "--participants", "reviewer")
        self.assertTrue(self.load_for_check()[0])
        self.action("send", "--subject", "Note", "--to", "reviewer", body=b"question")
        self.assertTrue(self.load_for_check()[0])
        self.action("send", "--subject", "New", "--to", "b", who="reviewer", body=b"response")
        self.assertFalse(self.load_for_check()[0])
        self.assertIn("NEW\t1", self.action("check"))
        self.assertTrue(self.load_for_check()[0])
        (self.root / "inboxes/reviewer/b/MESSAGE_LOG.md").unlink()
        self.action("check", code=1)
        self.assertIn("Missing established file", self.err)

    def test_unused_outbound_route_cannot_block_other_peers_or_be_adopted(self):
        self.finish()
        self.call("add", "--participants", "reviewer")
        route = self.root / "inboxes/reviewer/b"
        route.parent.mkdir(exist_ok=True)
        route.symlink_to(self.log.parent)
        self.assertIn("NEW\t0", self.action("check"))
        self.action("send", "--subject", "Note", "--to", "reviewer", body=b"question", code=1)
        self.assertIn("Unexpected link", self.err)

    def test_reopening_replay_and_new_conflicts_still_use_settled_evidence(self):
        self.finish()
        self.action("mark", "--id", "a-1", "--status", "pending")
        self.assertTrue(self.load_for_check()[0])
        self.publish("a-1")
        self.assertIn("NEW\t0\nPENDING\t1", self.action("check"))
        self.action("mark", "--id", "a-1", "--status", "completed", "--ref", "rechecked")
        self.assertTrue(self.load_for_check()[0])
        self.publish("a-1", payload=b"different")
        self.assertIn("CHANGE\tBLOCKED", self.action("check", "--read"))

    def test_recovery_unsent_intents_and_optional_git_keep_the_full_check(self):
        self.finish()
        self.publish("a-2")
        self.action("take")
        with patch.object(mailbox_store, "append_receipt", side_effect=OSError("interrupted")):
            self.action("mark", "--id", "a-2", "--status", "completed", code=1)
        idle, store = self.load_for_check()
        self.assertFalse(idle)
        self.assertIn(("incoming", "a-2"), store.done)
        self.assertTrue(self.load_for_check()[0])
        with patch("mailbox_send.append", side_effect=OSError("interrupted")):
            self.action("send", "--to", "a", "--subject", "New", body=b"message", code=1)
        self.assertFalse(self.load_for_check()[0])
        self.assertIn("OUTGOING\t1", self.action("check"))
        key, = json.loads(self.record.read_bytes())["outgoing"]
        self.action("mark", "--id", key, "--status", "cancelled", "--ref", "stopped")
        self.assertTrue(self.load_for_check()[0])
        self.call("init", "--participants", "a", "b", "--storage", "git")
        self.assertFalse(self.load_for_check()[0])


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
