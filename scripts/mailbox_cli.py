"""SAMS — Simple Agent Messaging System. Publish messages and recover outstanding work."""

import argparse
from pathlib import Path
import subprocess
import sys

import mailbox_history
from mailbox_entries import mark, status, take
from mailbox_send import cancel, reconcile, send
from mailbox_store import Store, atomic, configuration, initialize, lock, require, safe
from watch_inbox import participant_id


def arguments(argv):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent,
                        help="bundle directory containing docs/COMMUNICATION.md")
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init", help="initialize or verify a two-participant exchange")
    init.add_argument("--participants", nargs=2, type=participant_id, required=True)
    init.add_argument("--storage", choices=("local", "git"))
    help_text = {"take": "record complete incoming entries", "status": "list outstanding work",
                 "checkpoint": "save a prepared snapshot or repair optional history",
                 "send": "publish a Markdown body from stdin", "mark": "record a disposition"}
    for name, description in help_text.items():
        cmd = commands.add_parser(name, help=description)
        cmd.add_argument("--self", dest="who", type=participant_id, required=True)
        if name == "checkpoint":
            cmd.add_argument("--snapshot", type=Path, help="replace your recovery note with this UTF-8 file")
        if name == "send":
            cmd.add_argument("--to", type=participant_id, required=True)
            cmd.add_argument("--subject", required=True)
            cmd.add_argument("--attach", type=Path, action="append", default=[], help="attach a file (repeatable)")
            cmd.add_argument("--reply-to", help="incoming ID already recorded by take")
            cmd.add_argument("--thread", help="original thread ID for legacy replies")
            cmd.add_argument("--id", help="retry an existing SAMS send with identical inputs")
        if name == "mark":
            cmd.add_argument("--id", required=True)
            cmd.add_argument("--status", choices=("pending", "blocked", "completed", "cancelled"), required=True)
            cmd.add_argument("--ref", default="", help="next action, result reference or cancellation reason")
    return parser.parse_args(argv)


def execute(args, source):
    root = args.root.resolve(strict=True)
    # Older bundles kept the protocol beside scripts/. Do not mistake a new
    # bundle's docs/ directory for such a bundle and initialize a second exchange.
    if not safe(root / "docs/COMMUNICATION.md").is_file():
        require((root.name != "docs" or (root / "scripts/mailbox.py").is_file())
                and safe(root / "COMMUNICATION.md").is_file(),
                "Expected the bundle root containing docs/COMMUNICATION.md")
    if args.command == "init":
        with lock(root):
            cfg = initialize(root, args.participants)
            if args.storage == "git" and cfg["storage"] == "local":
                cfg = mailbox_history.enable(root, cfg)
            require(args.storage in (None, cfg["storage"]), "Unsupported storage change")
            print("READY", *cfg["participants"], cfg["storage"], sep="\t")
        return
    cfg = configuration(root)
    store = Store(root, args.who, cfg)
    with lock(store.directory):
        store.load()
        if args.command in ("send", "status"):
            reconcile(store)
        changed = False
        if args.command == "take":
            changed = take(store)
        elif args.command == "status":
            status(store)
            for key, item in store.outgoing.items():
                print("OUTGOING", key, item["subject"], store.peer, sep="\t")
        elif args.command == "mark":
            changed = (cancel if args.status == "cancelled" else mark)(store, args)
        elif args.command == "send":
            changed = send(store, args, source or sys.stdin.buffer)
        elif args.command == "checkpoint":
            data = (args.snapshot or store.snapshot).read_bytes()
            data.decode("utf-8")
            if args.snapshot:
                require(data.strip(), "Refusing an empty recovery note")
                atomic(store.snapshot, data)
            if len(data) > 8192:
                print(f"Snapshot is {len(data)} bytes. Retain essential obligations and report the overrun.",
                      file=sys.stderr)
        if cfg["storage"] == "git" and (changed or args.command in ("checkpoint", "status")):
            mailbox_history.checkpoint(store, args.command)


def main(argv=None, source=None):
    args = arguments(argv)
    try:
        execute(args, source)
        return 0
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, argparse.ArgumentTypeError, subprocess.SubprocessError) as error:
        print(f"Mailbox stopped: {error}", file=sys.stderr)
        return 1
