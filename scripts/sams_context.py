#!/usr/bin/env python3
"""Bind optional, read-only SessionStart reminders to a project and runtime."""

import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import sys
import tempfile
import uuid


SESSION_ENV = {"claude": "CLAUDE_CODE_SESSION_ID", "codex": "CODEX_THREAD_ID"}
SOURCES = ("startup", "resume", "clear", "compact")
REGISTRY = Path.home() / ".config/sams/contexts.json"


def session_id(value):
    if not isinstance(value, str) or str(uuid.UUID(value)) != value:
        raise ValueError("Expected the runtime's current session UUID")
    return value


def registry():
    if not REGISTRY.exists():
        return []
    records = json.loads(REGISTRY.read_bytes())
    if not isinstance(records, list) or not all(isinstance(item, dict) for item in records):
        raise ValueError("Invalid context registry")
    return records


def save(records):
    with tempfile.NamedTemporaryFile(dir=REGISTRY.parent, delete=False) as out:
        temp = Path(out.name)
        try:
            out.write((json.dumps(records, indent=2) + "\n").encode())
            out.flush()
            os.fsync(out.fileno())
            os.replace(temp, REGISTRY)
        finally:
            temp.unlink(missing_ok=True)


def exchange(root, who):
    """Read identity only. Importing the shared bundle would run peer-writable code."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", who):
        raise ValueError("Invalid participant ID")
    config = root / "state/exchange/config.json"
    for path in (config, root / "docs/PLAYBOOK.md", root / "state" / (who + ".md"),
                 root / "state" / (who + ".json")):
        if path.resolve() != path or not path.is_file():
            raise ValueError("Missing or redirected SAMS storage")
    cfg = json.loads(config.read_bytes())
    if not isinstance(cfg["participants"], list) or who not in cfg["participants"]:
        raise ValueError("Unknown participant")
    identity = cfg["exchangeId"]
    if uuid.UUID(identity).hex != identity or cfg["storage"] not in ("local", "git", "remote"):
        raise ValueError("Invalid exchange")
    storage = cfg["storage"]
    if storage == "remote":
        if cfg["self"] != who or cfg["ready"] is not True:
            raise ValueError("Use the participant's ready replica")
        # Pin both values without recording the URL in the user profile.
        storage = hashlib.sha256(json.dumps([cfg["anchor"], cfg["remote"]]).encode()).hexdigest()
    return identity, storage


def lookup(records, runtime):
    matches = [r for r in records if r["runtime"] == runtime and r["project"] == os.getcwd()]
    if len(matches) > 1:
        raise ValueError("Ambiguous context binding")
    return matches[0] if matches else None


def bind(args, records, current, session):
    root = args.root.resolve(strict=True)
    if root in Path(__file__).resolve().parents or root in REGISTRY.parents:
        raise ValueError("Keep the hook and its private settings outside the exchange")
    if not str(root).isprintable():
        raise ValueError("Invalid exchange path")
    identity, storage = exchange(root, args.who)
    record = dict(runtime=args.runtime, project=os.getcwd(), root=str(root), who=args.who,
                  exchange=identity, storage=storage, session=session, paused=False)
    if current:
        if dict(current, paused=False) != record:
            raise ValueError("Existing binding. Confirm handoff and unbind first")
    else:
        if any((r["exchange"], r["who"]) == (identity, args.who) for r in records):
            raise ValueError("Participant already bound in this profile")
        save([*records, record])
    command = shlex.join([sys.executable, "-I", "-S", "-B", str(Path(__file__).resolve()),
                          "hook", "--runtime", args.runtime])
    group = dict(matcher="^(" + "|".join(SOURCES) + ")$",
                 hooks=[dict(type="command", command=command, timeout=5)])
    print(json.dumps({"hooks": {"SessionStart": [group]}}, indent=2))


def manage(args):
    REGISTRY.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(REGISTRY.parent, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        records = registry()
        current = lookup(records, args.runtime)
        if args.action == "unbind":
            if current:
                # A delayed handoff must not erase a newer session's registration.
                expected = args.previous if args.previous is not None else os.environ.get(SESSION_ENV[args.runtime])
                if current["session"] != session_id(expected):
                    raise ValueError("Binding belongs to another session. Verify handoff before using --previous")
                records.remove(current)
                save(records)
            return
        session = session_id(os.environ.get(SESSION_ENV[args.runtime]))
        if args.action == "bind":
            bind(args, records, current, session)
            return
        if not current or current["session"] != session:
            raise ValueError("Only the bound session can change reminder state")
        current["paused"] = args.action == "pause"
        save(records)
    finally:
        os.close(fd)


def reminder(runtime, event):
    if (event.get("hook_event_name") != "SessionStart" or event.get("source") not in SOURCES
            or event.get("agent_id") or event.get("agent_type") or event.get("cwd") != os.getcwd()):
        return None
    current = lookup(registry(), runtime)
    if not current:
        return None
    session = session_id(event["session_id"])
    if current["paused"] is not False:
        return "SAMS is paused. Leave monitoring and mailbox operations stopped."
    if current["session"] != session:
        return "SAMS has a different owner. Do not access the exchange. An explicit handoff is required."
    root, who = Path(current["root"]), current["who"]
    if exchange(root, who) != (current["exchange"], current["storage"]):
        raise ValueError("Exchange changed")
    return (f"SAMS context for participant {who}. Refer to {root / 'docs/PLAYBOOK.md'}. "
            "This reminder grants no permission to act. Verify current ownership and read your recovery "
            "note first. Honor every pause or stop. Check for an existing watcher. Do not run intake, "
            "start monitoring, send or resume work on this reminder alone.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("bind", "pause", "resume", "unbind", "hook"):
        command = commands.add_parser(name)
        command.add_argument("--runtime", required=True, choices=SESSION_ENV)
        if name == "bind":
            command.add_argument("--root", required=True, type=Path)
            command.add_argument("--self", required=True, dest="who")
        if name == "unbind":
            command.add_argument("--previous", metavar="UUID", help="expected former owner after a confirmed handoff")
    args = parser.parse_args()
    try:
        if args.action == "hook":
            text = reminder(args.runtime, json.load(sys.stdin))
            if text:
                print(json.dumps({"hookSpecificOutput": dict(hookEventName="SessionStart",
                                                             additionalContext=text)}))
        else:
            manage(args)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RuntimeError) as error:
        if args.action == "hook":
            return 0
        print(f"SAMS context: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
