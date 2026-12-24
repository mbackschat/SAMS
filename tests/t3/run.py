"""Run in the network-disabled disposable Linux container only."""
import os
from pathlib import Path
import subprocess
import sys

Path.home().mkdir()
print("T3 version", flush=True)
subprocess.run(["t3", "--version"], check=True, timeout=15)
result = subprocess.run([sys.executable, "-B", "-m", "unittest", "-v",
                         "tests.test_t3", "tests.t3.idle"], timeout=90)
sys.exit(result.returncode)
