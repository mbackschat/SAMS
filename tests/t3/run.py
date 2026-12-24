"""Run in the network-disabled disposable Linux container only."""
import os
from pathlib import Path
import subprocess
import sys

Path.home().mkdir()
print("T3 version", flush=True)
subprocess.run(["t3", "--version"], check=True, timeout=15)
subprocess.run([sys.executable, "-Bu", "tests/t3/live.py"], check=True, timeout=180)
subprocess.run([sys.executable, "-B", "-m", "unittest", "-v",
                "tests.test_t3", "tests.t3.idle"], check=True, timeout=90)
