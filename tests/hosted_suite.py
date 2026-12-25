"""Distribute full discovery across four offline jobs, keeping module fixtures together."""
import os
from pathlib import Path
import unittest


def main():
    job = os.environ.get("SAMS_HOSTED_RUNTIME")
    shards = ("suite-0", "suite-1", "suite-2", "suite-3")
    if job not in shards or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted":
        raise SystemExit("Use the hosted runtime workflow.")
    Path.home().mkdir()
    modules = list(unittest.defaultTestLoader.discover("tests", top_level_dir="."))
    suite = unittest.TestSuite(modules[shards.index(job)::len(shards)])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.testsRun or not result.wasSuccessful():
        raise SystemExit("Incomplete regression checks")


if __name__ == "__main__":
    main()
