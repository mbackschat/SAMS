"""Verify bounded output without losing outstanding work."""

from unittest.mock import patch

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
        import mailbox_store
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
