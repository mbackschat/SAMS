"""Run in the network-disabled disposable Linux container only."""
from pathlib import Path
import subprocess
import sys

Path.home().mkdir()
print("T3 version", flush=True)
subprocess.run(["t3", "--version"], check=True, timeout=15)
subprocess.run([sys.executable, "-Bu", "tests/t3/live.py"], check=True, timeout=180)
subprocess.run([sys.executable, "-B", "-m", "unittest", "-v",
                "tests.test_t3", "tests.test_watch_inbox", "tests.test_multi",
                "tests.test_version", "tests.test_portable_docs"], check=True, timeout=240)
