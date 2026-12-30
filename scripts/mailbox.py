#!/usr/bin/env python3
"""Command-line entry point for the shared mailbox."""

import sys

if __name__ == "__main__":
    import os
    from pathlib import Path
    sys.dont_write_bytecode = True
    if os.path.lexists(Path(__file__).with_name("__pycache__")):
        sys.pycache_prefix = os.devnull
    if sys.flags.isolated:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
    from mailbox_cli import main
    sys.exit(main())
