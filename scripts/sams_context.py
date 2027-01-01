#!/usr/bin/env python3
"""Manage local conversation bindings and optional read-only SessionStart reminders."""

import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
from contextlib import ExitStack, contextmanager
import re
import shlex
import sys
import subprocess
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
            directory = os.open(REGISTRY.parent, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            temp.unlink(missing_ok=True)


class ClosedFolder(ValueError):
    """Keep retired folders out of session reminders."""


def exchange(root, who):
    """Read identity only. Importing scripts from the shared folder would run peer-writable code."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", who):
        raise ValueError("Invalid participant ID")
    config = root / "state/exchange/config.json"
    for path in (config, root / "docs/PLAYBOOK.md", root / "state" / (who + ".md"),
                 root / "state" / (who + ".json")):
        if path.resolve() != path or not path.is_file():
            raise ValueError("Missing or redirected SAMS storage")
    cfg = json.loads(config.read_bytes())
    if isinstance(cfg, dict) and "closed" in cfg:
        raise ClosedFolder("SAMS folder is closed. Reopen only with owner approval.")
    if not isinstance(cfg["participants"], list) or who not in cfg["participants"]:
        raise ValueError("Unknown participant")
    identity = cfg["exchangeId"]
    if uuid.UUID(identity).hex != identity or cfg["storage"] not in ("local", "git", "remote", "sync"):
        raise ValueError("Invalid exchange")
    storage = cfg["storage"]
    if storage in ("remote", "sync"):
        if cfg["self"] != who or cfg["ready"] is not True:
            raise ValueError("Use the participant's ready replica")
        # Pin both values without recording the URL in the user profile.
        pin = [cfg["anchor"], cfg["remote"]]
        if storage == "sync":
            pin.append(cfg["client"])
        storage = hashlib.sha256(json.dumps(pin).encode()).hexdigest()
    return identity, storage


def label(value):
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", value):
        raise argparse.ArgumentTypeError("Use a short lowercase conversation name")
    return value


def bindings(records, runtime):
    result = {}
    for item in records:
        if item["runtime"] == runtime and item["project"] == os.getcwd():
            name = label(item.get("name", "default"))
            if name in result:
                raise ValueError("Ambiguous context binding")
            result[name] = item
    return result


def verify(record):
    root = Path(record["root"])
    if exchange(root, record["who"]) != (record["exchange"], record["storage"]):
        raise ValueError("Exchange changed")
    return root


def bind(args, records, current, session):
    root = args.root.resolve(strict=True)
    if args.name and root != Path(os.path.abspath(args.root)):
        raise ValueError("Use the canonical folder path")
    if root in Path(__file__).resolve().parents or root in REGISTRY.parents:
        raise ValueError("Keep the hook and its private settings outside the exchange")
    if not str(root).isprintable():
        raise ValueError("Invalid exchange path")
    identity, storage = exchange(root, args.who)
    record = dict(runtime=args.runtime, project=os.getcwd(), root=str(root), who=args.who,
                  exchange=identity, storage=storage, session=session, paused=False)
    if current:
        if any(current[key] != value for key, value in record.items() if key != "paused"):
            raise ValueError("Existing binding. Confirm handoff and unbind first")
    else:
        for other in records:
            folder = Path(other["root"])
            same_scope = other["runtime"] == args.runtime and (
                other["project"] == os.getcwd() or other["session"] == session)
            if other["exchange"] == identity and (same_scope or other["who"] == args.who):
                raise ValueError("Participant or conversation already bound in this profile")
            if (root in folder.parents or folder in root.parents
                    or (folder == root and (same_scope or other["exchange"] != identity))):
                raise ValueError("Conversation folders must be separate")
        record.update(name=args.name or "default", generation=uuid.uuid4().hex)
        save([*records, record])
    command = shlex.join(["python3", "-I", "-S", "-B", str(Path(__file__).resolve()),
                          "hook", "--runtime", args.runtime])
    group = dict(matcher="^(" + "|".join(SOURCES) + ")$",
                 hooks=[dict(type="command", command=command, timeout=5)])
    print(json.dumps({"hooks": {"SessionStart": [group]}}, indent=2))


@contextmanager
def locked_registry():
    REGISTRY.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(REGISTRY.parent, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield registry()
    finally:
        os.close(fd)


def generation(item):
    # Older bindings predate named notices. Their first handoff or suspension
    # replaces this value, so a delayed notice cannot follow a reused label.
    return item.get("generation", item["exchange"])


@contextmanager
def lease(item, exclusive=False):
    """Acquire under locked_registry, then let other folders proceed during long operations."""
    key = hashlib.sha256(json.dumps([item["exchange"], item["who"]]).encode()).hexdigest()
    path = REGISTRY.parent / (key + ".lock")
    fd = os.open(path, os.O_CREAT | os.O_RDONLY | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(fd, (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("Conversation in use. Finish the operation and stop the verified watcher first.")
        with ExitStack() as locks:
            if exclusive:
                # Direct watchers started before registration hold only the exchange lock.
                directory = Path(item["root"]) / "state" / item["who"] / "watcher.lock"
                if directory.resolve() == directory and directory.is_dir():
                    watcher = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
                    locks.callback(os.close, watcher)
                    try:
                        fcntl.flock(watcher, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    except BlockingIOError:
                        raise ValueError("Stop the verified watcher before changing this binding")
            yield path
    finally:
        os.close(fd)


def manage(args):
    with locked_registry() as records:
        matches = bindings(records, args.runtime)
        if args.name is None and len(matches) > 1:
            raise ValueError("Choose a conversation with --name")
        current = matches.get(args.name or "default")
        if not current and args.action != "bind" and matches:
            raise ValueError("Choose an existing conversation with --name")
        if args.action == "unbind":
            if current:
                # A delayed handoff must not erase a newer session's registration.
                expected = args.previous if args.previous is not None else os.environ.get(SESSION_ENV[args.runtime])
                if current["session"] != session_id(expected):
                    raise ValueError("Binding belongs to another session. Verify handoff before using --previous")
                with lease(current, exclusive=True) as path:
                    records.remove(current)
                    save(records)
                    path.unlink()
            return
        session = session_id(os.environ.get(SESSION_ENV[args.runtime]))
        if args.action == "bind":
            bind(args, records, current, session)
            return
        if not current or current["session"] != session:
            raise ValueError("Only the bound session can change reminder state")
        if args.action in ("suspend", "activate"):
            with lease(current, exclusive=True):
                suspended = args.action == "suspend"
                if not suspended:
                    verify(current)
                if suspended != current.get("suspended", False):
                    current.update(suspended=suspended, generation=uuid.uuid4().hex)
                    save(records)
        else:
            current["paused"] = args.action == "pause"
            save(records)


def reminder(runtime, event):
    if (event.get("hook_event_name") != "SessionStart" or event.get("source") not in SOURCES
            or event.get("agent_id") or event.get("agent_type") or event.get("cwd") != os.getcwd()):
        return None
    session = session_id(event["session_id"])
    lines = []
    for name, current in bindings(registry(), runtime).items():
        if current["paused"] is not False or current.get("suspended"):
            scope = name if current["session"] == session else "A conversation"
            lines.append(f"{scope} is paused. Leave this conversation stopped.")
        elif current["session"] != session:
            lines.append("Another session owns a conversation. An explicit handoff is required.")
        else:
            try:
                root = verify(current)
                guide = root / "docs/runtimes/QUICKSTART.md"
                if not guide.is_file() or guide.resolve() != guide:
                    guide = root / "docs/PLAYBOOK.md"
            except CONTEXT_ERRORS:
                continue
            lines.append(f"{name}: participant {current['who']}. Only on authorized resume use {guide}.")
    if lines:
        return ("SAMS context. " + "\n".join(lines) +
                "\nThis reminder grants no permission to act. Verify ownership and read each recovery "
                "note first. Honor every pause or stop. Check for an existing watcher. Do not run intake, "
                "start monitoring, send or resume work on this reminder alone.")


CONTEXT_ERRORS = (OSError, ValueError, TypeError, KeyError, AttributeError, RuntimeError, argparse.ArgumentTypeError)


def overview(runtime):
    from mailbox_store import Store, configuration, load_current, lock, safe
    from watch_inbox import watcher_status

    session = session_id(os.environ.get(SESSION_ENV[runtime]))
    rows = []
    for name, item in sorted(bindings(registry(), runtime).items()):
        row = dict(name=None, state="handoff", pending=None, blocked=None, watcher="unknown")
        rows.append(row)
        if item["session"] != session:
            continue
        row.update(name=name, participant=item["who"], reminders="paused" if item["paused"] else "allowed")
        if item.get("suspended"):
            row.update(state="suspended")
            continue
        try:
            root = verify(item)
            store = Store(root, item["who"], configuration(root))
            with lock(store.directory):
                verify(item)
                watcher = watcher_status(store)
                row.update(storage=store.cfg["storage"], watcher=watcher["state"])
                if watcher.get("owner"):
                    row.update(owner=watcher["owner"])
                if safe(store.transaction).exists():
                    row.update(state="recovery")
                    continue
                if not safe(store.receipts).is_file():
                    raise ValueError("Missing receipts")
                snapshot = load_current(root, store.who, item["exchange"])
                statuses = [entry["status"] for entry in snapshot["incoming"].values()]
                if not set(statuses) <= {"pending", "blocked"}:
                    raise ValueError("Invalid disposition")
                row.update(state="recorded", pending=statuses.count("pending"), blocked=statuses.count("blocked"))
        except ClosedFolder:
            row.update(state="closed")
        except CONTEXT_ERRORS as error:
            row.update(state="busy" if str(error).startswith("Busy:") else "unavailable")
    print(json.dumps(rows, separators=(",", ":")))


class BoundConversation:
    def __init__(self, item, name):
        self.item = item
        self.name = name
        self.root = verify(item)
        self.who = item["who"]
        self.tag = "\t".join((name, item["exchange"], self.who, generation(item)))

    def validate(self, store):
        if (store.root != verify(self.item) or store.who != self.who
                or store.exchange_id != self.item["exchange"]):
            raise ValueError("Conversation identity changed")

    def command(self, action, *options):
        return shlex.join(["python3", "-I", "-S", "-B", str(Path(__file__).resolve()), action,
                           "--runtime", self.item["runtime"], "--name", self.name,
                           "--generation", generation(self.item), *options])

    def execute(self, args):
        if args.action == "run":
            import mailbox_cli
            if not args.operation or args.operation[0] not in (
                    "check", "take", "status", "reply", "send", "mark", "checkpoint"):
                raise ValueError("Select one participant command")
            command, *options = args.operation
            parsed = mailbox_cli.arguments(["--root", str(self.root), command, "--self", self.who, *options])
            if parsed.who != self.who:
                raise ValueError("Cannot override bound participant")
            mailbox_cli.execute(parsed, None, binding=self)
            return 0
        import watch_inbox
        options = ["--root", str(self.root), "--recipient", self.who, "--after-state"]
        if args.until_notice:
            options.append("--until-notice")
        if args.codex or args.codex_active or args.codex_auto:
            if args.runtime != "codex" or os.environ.get("MAILBOX_CODEX_THREAD_ID") != self.item["session"]:
                raise ValueError("Explicit Codex target must match this session")
            if args.codex_active or args.codex_auto:
                options.append("--codex-active" if args.codex_active else "--codex-auto")
            else:
                options.extend(["--notify", str(Path(__file__).resolve().with_name("notify_codex.py"))])
        return watch_inbox.main(options, binding=self)


def dispatch(args):
    with ExitStack() as active:
        with locked_registry() as records:
            item = bindings(records, args.runtime).get(args.name)
            session = session_id(os.environ.get(SESSION_ENV[args.runtime]))
            # Match overview's privacy boundary before disclosing the state of a named binding.
            if not item or item["session"] != session:
                raise ValueError("No binding for this name in this session. Stop here.")
            if item.get("suspended"):
                raise ValueError("Binding suspended. Stop here. Only the owner can request activation.")
            if args.generation is not None and generation(item) != args.generation:
                raise ValueError("Expired conversation notice")
            active.enter_context(lease(item))
        return BoundConversation(item, args.name).execute(args)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("bind", "pause", "resume", "unbind", "hook", "overview", "suspend", "activate", "run", "watch"):
        command = commands.add_parser(name, allow_abbrev=False)
        command.add_argument("--runtime", required=True, choices=SESSION_ENV)
        if name not in ("hook", "overview"):
            command.add_argument("--name", type=label, required=name in ("run", "watch", "suspend", "activate"))
        if name in ("run", "watch"):
            command.add_argument("--generation", help="reject a notice for an older binding")
        if name == "run":
            command.add_argument("operation", nargs=argparse.REMAINDER)
        if name == "watch":
            mode = command.add_mutually_exclusive_group()
            mode.add_argument("--until-notice", action="store_true")
            mode.add_argument("--codex", action="store_true", help="queue to the explicitly authorized current thread")
            mode.add_argument("--codex-auto", action="store_true", help="prefer active notices when python3 can load the WebSocket client")
            mode.add_argument("--codex-active", action="store_true", help="also target an active turn of this local thread")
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
        elif args.action in ("overview", "run", "watch"):
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            if args.action == "overview":
                overview(args.runtime)
            else:
                return dispatch(args)
        else:
            manage(args)
    except CONTEXT_ERRORS + (subprocess.SubprocessError,) as error:
        if args.action == "hook":
            return 0
        print(f"SAMS context: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
