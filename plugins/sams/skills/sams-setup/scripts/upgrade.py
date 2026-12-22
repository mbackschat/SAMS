"""Upgrade only the pinned software in a stopped, established SAMS folder."""

from contextlib import ExitStack, redirect_stdout
import io
import json
import os
from pathlib import Path
import re
import select
import sys
import tempfile
import uuid

import software


# Remove the old entry points first and expose the replacement scripts last.
PARTS = ("scripts", "docs", "README.md", "LICENSE")


def version(files):
    match = re.search(rb'^VERSION = "(\d+)\.(\d+)\.(\d+)"$', files["scripts/mailbox_version.py"], re.M)
    if not match:
        raise ValueError("Invalid software version")
    return tuple(map(int, match.groups()))


def recognized(root, pins, moved=None):
    files = software.checkout(root, moved=moved)
    checksum = software.digest(files)
    pin = next((p for p in pins if p["sha256"] == checksum), None)
    if not pin:
        raise ValueError("Unknown or modified software. Check the original installation and trusted skill.")
    for name in ("scripts", "docs"):
        base = moved if moved and (moved / name).exists() else root
        for path in (base / name).rglob("*"):
            if path.is_symlink() or (not path.is_dir() and str(path.relative_to(base)) not in files
                                     and path.name != ".DS_Store" and path.parent.name != "__pycache__"):
                raise ValueError(f"Unexpected software file {path}. Preserve custom files separately.")
    return pin, version(files)


def move(source, destination):
    from mailbox_store import require, sync_directory
    require(not os.path.lexists(destination), f"Preserve existing path {destination}")
    source.rename(destination)
    sync_directory(destination.parent)
    if source.parent != destination.parent:
        sync_directory(source.parent)


def restore(root, transaction, pins, identity):
    """The old directory plus unmoved entries must reconstruct one complete trusted revision."""
    from mailbox_store import read, require
    old, new = transaction / "old", transaction / "new"
    for folder in (transaction, old, new):
        require(folder.resolve() == folder and folder.is_dir(), "Invalid upgrade recovery directory")
    pin, _ = recognized(root, pins, old)
    require(read(transaction / "source") == identity + pin["commit"].encode(),
            "Upgrade backup belongs to a different conversation or revision")
    for name in PARTS:
        if (old / name).exists() and os.path.lexists(root / name):
            move(root / name, new / name)
    for name in reversed(PARTS):
        if (old / name).exists():
            move(old / name, root / name)
    require(software.digest(software.checkout(root)) == pin["sha256"], "Verify the original software backup")
    move(transaction, root / (".sams-failed-" + uuid.uuid4().hex))


def replace(root, prepared, transaction, pins, identity, previous):
    from mailbox_store import atomic, require, sync_directory
    backup = root / (".sams-backup-" + previous["commit"])
    require(not os.path.lexists(backup), f"Preserve the previous backup before retrying: {backup}")
    # The journal must never point to a revision still buffered in memory.
    for directory, _, names in os.walk(prepared / "new", topdown=False):
        for name in names:
            with (Path(directory) / name).open("rb") as handle:
                os.fsync(handle.fileno())
        sync_directory(directory)
    (prepared / "old").mkdir()
    atomic(prepared / "source", identity + previous["commit"].encode())
    try:
        move(prepared, transaction)
        for name in PARTS:
            move(root / name, transaction / "old" / name)
        for name in reversed(PARTS):
            move(transaction / "new" / name, root / name)
        require(software.digest(software.checkout(root)) == pins[0]["sha256"]
                and os.access(root / "scripts/notify_codex.py", os.X_OK), "Installed software failed verification")
        require(software.digest(software.checkout(transaction / "old")) == previous["sha256"],
                "Backup failed verification")
        transaction.rename(backup)
    except BaseException as error:
        if transaction.exists():
            restore(root, transaction, pins, identity)
            raise ValueError(f"ROLLED_BACK. Original software restored. {error}") from error
        raise
    sync_directory(root)
    return backup


def adapter_owner(store, generation):
    from mailbox_store import require
    from watch_inbox import watcher_status
    status = watcher_status(store, generation=generation)
    require(store.cfg["storage"] in ("local", "git") and status.get("owner") == "match"
            and status.get("mode") in ("opencode", "pi"), "Expected the active adapter in its owning session")


def coordinate(root, who, active, generation):
    """Keep one watcher running until the other owners have paused their jobs."""
    own = active.get(who)
    if own and own.get("owner") != "match":
        raise ValueError(f"Busy: {who} watcher ({own.get('owner', 'unknown')}). "
                         "Return to its owning session. Leave monitoring unchanged.")
    if not active:
        return
    leader = min(active)
    if not own:
        raise ValueError(f"Busy: {leader} watcher. Stay stopped. Ask the other session ({leader}) "
                         "to run Update SAMS. Do not retry here.")
    if leader != who:
        if generation:
            raise ValueError(f"Busy: {leader} coordinates. Confirm your pause to {leader} and resume "
                             f"after verification. Enter this in the owning session:\n/sams-stop-folder {root}")
        print("YIELD_TO", leader, json.dumps(own, separators=(",", ":")), sep="\t", flush=True)
        raise ValueError(f"Busy: {leader} coordinates. Follow UPGRADE.md. Pause only your verified job. "
                         f"Report paused for {leader}. Do not retry or ask {leader} to pause.")
    peers = sorted(active.keys() - {who})
    if peers:
        print("WAIT_FOR", *peers, sep="\t", flush=True)
        raise ValueError(f"Busy: {who} coordinates. Keep monitoring. Ask {', '.join(peers)} to pause "
                         "SAMS for this upgrade. Continue here after confirmation.")
    if not generation:
        print("WATCHER", json.dumps(own, separators=(",", ":")), sep="\t", flush=True)
        raise ValueError("Busy: verified own watcher. Follow UPGRADE.md. Pause only the matching "
                         "managed job, retry upgrade, then restore its mode. No PID signals.")


def install(root, who, prepared, pins, generation):
    from mailbox_audit import audit
    from mailbox_store import (Store, check_established_files, configuration, local_writers,
                               lock, require, safe)
    from mailbox_version import VERSION
    from watch_inbox import watcher_status

    with ExitStack() as locks:
        # Two simultaneous upgrade requests should both see the same handoff.
        locks.enter_context(lock(root, timeout=1))
        cfg = configuration(root)
        store = Store(root, who, cfg)
        writers = local_writers(cfg)
        if cfg["storage"] in ("remote", "sync"):
            store.require_replica()
        check_established_files(root, cfg)
        require(not safe(root / "state/exchange/adding.json").exists(), "Finish the roster change first")
        transaction = root / ".sams-upgrade"
        recovering = os.path.lexists(transaction)
        if generation:
            require(not recovering, "Complete interrupted recovery with the original skill before restarting")
            adapter_owner(store, generation)
        identity = (cfg["exchangeId"] + "\n" + who + "\n").encode()
        if not recovering:
            previous, installed = recognized(root, pins)
            require(os.access(root / "scripts/notify_codex.py", os.X_OK),
                    "Original software hook is not executable. Verify the installation and file permissions.")
            if previous["sha256"] == pins[0]["sha256"]:
                print("CURRENT", VERSION, previous["commit"], "Verified. Leave monitoring unchanged. No rechecks.", sep="\t")
                return
            require(installed <= tuple(map(int, VERSION.split("."))), "Refusing a software downgrade")

        active = {}
        for participant in writers:
            writer = Store(root, participant, cfg)
            directory = writer.directory / "claude-waiter.lock"
            require(not os.path.lexists(directory) or directory.is_dir(), "Invalid waiter lock directory")
            status = watcher_status(writer)
            if status["state"] == "running":
                active[participant] = status
                continue
            require(status["state"] == "stopped",
                    f"Busy: {participant} watcher changing. Verify ownership before proceeding.")
            for name in ("watcher.lock", "claude-waiter.lock"):
                directory = writer.directory / name
                require(directory.resolve() == directory, "Unexpected watcher lock link")
                if name == "watcher.lock":
                    directory.mkdir(exist_ok=True)
                if directory.exists():
                    locks.enter_context(lock(directory))

        require(not recovering or not active, "Stop monitoring before recovering the interrupted upgrade.")
        coordinate(root, who, active, generation)
        for participant in writers:
            writer = Store(root, participant, cfg)
            locks.enter_context(lock(writer.directory))
            require(not safe(writer.transaction).exists(), "Finish pending participant recovery first")
        require(configuration(root) == cfg, "Membership changed. Verify this folder before retrying.")
        if recovering:
            restore(root, transaction, pins, identity)
            raise ValueError("ROLLED_BACK. Interrupted upgrade restored. Retry the upgrade when ready.")
        report = io.StringIO()
        with redirect_stdout(report):
            failed = audit(root, who, writers_locked=True)
        if failed:
            raise ValueError(report.getvalue().strip().splitlines()[-1])
        # Verify the original installation and audit before asking the native
        # adapter to release its own watcher. Retain all writer locks throughout.
        if generation:
            adapter_owner(store, generation)
            print("PAUSE", generation, sep="\t", flush=True)
            require(select.select([sys.stdin], [], [], 5)[0] and sys.stdin.readline(34) == generation + "\n",
                    "The owning adapter did not confirm the pause")
        try:
            if generation:
                directory = store.directory / "watcher.lock"
                require(directory.resolve() == directory and directory.is_dir(), "Invalid watcher lock")
                locks.enter_context(lock(directory))
            backup = replace(root, prepared, transaction, pins, identity, previous)
        except Exception:
            if (generation and not os.path.lexists(transaction)
                    and recognized(root, pins)[0] == previous):
                print("RESTORED", generation, sep="\t", flush=True)
            raise
        print("UPGRADED", VERSION, pins[0]["commit"], sep="\t")
        print("BACKUP", backup / "old", sep="\t")
        print("VERIFIED\tNew software and backup match their respective revisions. Records and pauses unchanged. Watchers stopped.")
        print("No rechecks. Restore only monitoring paused for this upgrade, in each owning session.")


def upgrade(args, stage):
    root = args.folder.expanduser().absolute()
    config = root / "state/exchange/config.json"
    if (not str(root).isprintable() or config.resolve() != config or not config.is_file()
            or os.path.lexists(root / ".git") or any(os.path.lexists(p / ".git") or
                os.path.lexists(p / "state/exchange/config.json") for p in root.parents)):
        raise ValueError("Choose the original local SAMS folder outside checkouts and other conversations, without links")
    pins = json.loads((software.HERE / "software.json").read_bytes())
    # Both a current installation and a split, interrupted move can supply the
    # exact pinned bytes offline. Import only a fresh copy without bytecode.
    try:
        files = software.checkout(root, moved=root / ".sams-upgrade/new")
    except (OSError, ValueError):
        files = None
    if not files or software.digest(files) != pins[0]["sha256"]:
        _, files = software.load(pins[0]["commit"], args.download)
    with tempfile.TemporaryDirectory(dir=root, prefix=".sams-stage-") as tmp:
        prepared = Path(tmp)
        stage(prepared / "new", files)
        if software.digest(software.checkout(prepared / "new")) != pins[0]["sha256"]:
            raise ValueError("Staged software differs from the trusted skill")
        # Never import the conversation's scripts, stale bytecode or user extensions.
        sys.path.insert(0, str(prepared / "new/scripts"))
        try:
            install(root, args.self_id, prepared, pins, args.if_watcher)
        except (KeyError, TypeError, AttributeError) as error:
            raise ValueError("Check the original SAMS configuration and records") from error
