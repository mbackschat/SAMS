"""Run one real CLI against a loopback model. A skipped suite fails the job."""
import os
from pathlib import Path
import subprocess
import unittest

from .hosted_runtime import hosted


def main():
    name = os.environ.get("SAMS_HOSTED_RUNTIME")
    if name not in ("pi", "opencode") or not hosted(name):
        raise SystemExit("Use the hosted runtime workflow.")
    Path.home().mkdir()
    binary, = [file for file in Path("/opt/runtime").rglob(name) if file.is_file()]
    os.environ["PATH"] = str(binary.parent) + os.pathsep + os.environ["PATH"]
    subprocess.run([binary, "--version"], check=True, timeout=15)
    suite = unittest.defaultTestLoader.loadTestsFromName("tests.test_" + name)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.testsRun or result.skipped or not result.wasSuccessful():
        raise SystemExit("Incomplete runtime checks")


if __name__ == "__main__":
    main()
