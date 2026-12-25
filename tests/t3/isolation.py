"""Prevent accidental use of the trial with a developer's real T3 profile."""
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hosted_runtime import hosted


def require_trial():
    if (os.environ.get("T3CODE_HOME") != "/tmp/user/t3"
            or Path.home() != Path("/tmp/user")
            or not hosted("t3")):
        raise SystemExit("Use the GitHub-hosted T3 trial workflow.")
