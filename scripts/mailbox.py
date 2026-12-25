#!/usr/bin/env python3
"""Command-line entry point for the shared mailbox."""

import sys

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    if sys.flags.isolated:
        from pathlib import Path
        sys.path.insert(0, str(Path(__file__).resolve().parent))
    from mailbox_cli import main
    sys.exit(main())
