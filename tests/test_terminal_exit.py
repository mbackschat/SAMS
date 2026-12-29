"""Ensure interrupted simulator runs release a full pseudoterminal."""

import os
from pathlib import Path
import tempfile
import time
import unittest

from tests.terminal_exit import Terminal


class TerminalCleanup(unittest.TestCase):
    def test_exit_with_full_output_after_failed_assertion_keeps_actual_result(self):
        handler = """
import signal, sys
def stop(*_):
    sys.stdout.write('x' * 262144)
    sys.stdout.flush()
    raise SystemExit(7)
signal.signal(signal.SIGTERM, stop)
print('ready', flush=True)
signal.pause()
"""
        with tempfile.TemporaryDirectory() as work:
            cli = Terminal(self, ["python3", "-ISB", "-c", handler], Path(work), dict(PATH=os.environ["PATH"]))
            deadline = time.monotonic() + 5
            while b"ready" not in cli.output:
                self.assertLess(time.monotonic(), deadline)
                cli.pump(.05)
            cli.close()
            self.assertEqual(cli.job.returncode, 7)
