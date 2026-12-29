"""Reproduce the agent's tool search in a disposable home."""

import os
from pathlib import Path
import shutil
import sys


WHEEL = Path(__file__).resolve().parents[1] / "plugins/sams/vendor/websockets-17.4-py3-none-any.whl"
NO_CLIENT = "websockets-import" if sys.version_info >= (3, 11) else "websockets-python"


def install_client(profile, version="1.0.0"):
    target = profile / "plugins/cache/sams/sams" / version / "vendor" / WHEEL.name
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(WHEEL, target)
    return target


def bare_path(home):
    """Keep simulated commands first and allow only the current test Python after them."""
    tools = Path(home) / "bare tools/bin"
    tools.mkdir(parents=True, exist_ok=True)
    if not (tools / "python3").exists():
        (tools / "python3").symlink_to(sys.executable)
    return os.pathsep.join((str(home), str(tools)))
