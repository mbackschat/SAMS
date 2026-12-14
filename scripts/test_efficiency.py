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
