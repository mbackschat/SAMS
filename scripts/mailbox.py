#!/usr/bin/env python3
"""Command-line entry point for the shared mailbox."""

import sys

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    from mailbox_cli import main
    sys.exit(main())
