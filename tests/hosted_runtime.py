"""Keep real third-party CLI checks out of ordinary development sessions."""

import os
from pathlib import Path
import socket
import sys


def hosted(runtime):
    """Catch accidental launches. The workflow supplies the isolation boundary."""
    return (runtime in ("pi", "opencode", "t3")
            and os.environ.get("SAMS_HOSTED_RUNTIME") == runtime
            and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
            and sys.platform == "linux" and os.getuid() != 0
            and Path("/.dockerenv").is_file()
            and {name for _, name in socket.if_nameindex()} == {"lo"})
