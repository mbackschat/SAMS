"""Prevent accidental use of the trial with a developer's real T3 profile."""
import os
from pathlib import Path
import socket


def require_trial():
    if (os.environ.get("T3CODE_HOME") != "/tmp/user/t3"
            or Path.home() != Path("/tmp/user")
            or not Path("/.dockerenv").is_file()
            or {name for _, name in socket.if_nameindex()} != {"lo"}):
        raise SystemExit("Use the disposable offline T3 test container.")
