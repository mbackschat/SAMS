"""Exercise a server ping between requests with no new messages."""
import unittest
from unittest.mock import patch
from tests import test_t3


class Idle(unittest.TestCase):
    def test_idle_ping(self):
        fixture = test_t3.T3Delivery("test_two_notices_and_stale_intake")
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        peer = test_t3.PEER + """
    if req['id'] == 2:
        import select
        print(json.dumps(dict(jsonrpc="2.0", method="ping", id=77)), flush=True)
        if not select.select([sys.stdin], [], [], 4)[0]:
            break
        assert json.loads(sys.stdin.readline()) == dict(jsonrpc="2.0", id=77, result={})
        Path("confirmed").touch()
"""
        with patch.object(test_t3, "PEER", peer):
            proc = fixture.start()
        fixture.expect(proc, "Ready")
        import subprocess
        with self.assertRaises(subprocess.TimeoutExpired):
            proc.wait(timeout=5)
        self.assertTrue((fixture.home / "confirmed").is_file())
        fixture.publish()
        fixture.expect(proc, "started")
