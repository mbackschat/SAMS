"""Run in the network-disabled disposable Linux container only."""
import json
from pathlib import Path
import runpy
import subprocess
import sys

from isolation import require_trial

require_trial()
Path.home().mkdir()
skill = Path("plugins/sams/skills/sams-setup/scripts")
software = runpy.run_path(str(skill / "software.py"))
pin = json.loads((skill / "software.json").read_bytes())[0]
assert software["digest"](software["checkout"](Path.cwd())) == pin["sha256"]
print("Verified offline SAMS setup files", flush=True)
print("T3 version", flush=True)
subprocess.run(["t3", "--version"], check=True, timeout=15)
subprocess.run([sys.executable, "-Bu", "tests/t3/live.py"], check=True, timeout=180)
subprocess.run([sys.executable, "-B", "-m", "unittest", "-v",
                "tests.test_t3", "tests.test_watch_inbox", "tests.test_multi",
                "tests.test_version", "tests.test_portable_docs", "tests.test_upgrade",
                "tests.test_maintenance"], check=True, timeout=300)
