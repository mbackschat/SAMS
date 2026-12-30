"""Upgrade verified software with local watcher coordination and recoverable replacement."""

from contextlib import ExitStack, contextmanager, redirect_stdout
from dataclasses import dataclass
import importlib
import io
import json
import os
from pathlib import Path
import re
import select
import sys
import tempfile
import time
import uuid

import software


# Remove the old entry points first and expose the replacement scripts last.
PARTS = ("scripts", "docs", "README.md", "LICENSE")


def version(files):
    match = re.search(rb'^VERSION = "(\d+)\.(\d+)\.(\d+)"$', files["scripts/mailbox_version.py"], re.M)
    if not match:
        raise ValueError("Invalid software version")
    return tuple(map(int, match.groups()))


def recognized(root, pins, moved=None, *, files=None):
    if files is None:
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
    leader = min(active)
    if not own:
        raise ValueError(f"Busy: {leader} watcher. Leave your monitoring unchanged. Ask the other session ({leader}) "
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


def confirm(root, jobs, request, timeout):
    """Match both the process lifetime and the current request, never just a PID."""
    from mailbox_store import require
    from watch_inbox import live_record

    deadline = time.monotonic() + timeout
    while True:
        waiting = []
        for who, record in jobs.items():
            directory = root / "state" / who
            require(live_record(directory / "watcher.json") == record,
                    f"Monitoring changed for {who}. Check that session before continuing.")
            expected = (dict(token=request["token"], instance=record["instance"], resumed=request["resume"])
                        if request else None)
            if live_record(directory / "maintenance.json") != expected:
                waiting.append(who)
        if not waiting:
            return
        phase = "resume" if not request or request["resume"] else "pause"
        require(time.monotonic() < deadline,
                f"Watcher {phase} timed out for {', '.join(waiting)}. Check the owning session.")
        time.sleep(.05)


@contextmanager
def maintenance(root, cfg, jobs):
    """Hold the request through replacement and get a second response before reporting success."""
    from mailbox_store import safe
    from watch_inbox import locked_record

    if not jobs:
        yield None
        return
    path = safe(root / ".sams-maintenance")
    request = dict(exchange=cfg["exchangeId"], token=uuid.uuid4().hex, resume=False,
                   instances=[job["instance"] for job in jobs.values()])
    # Remote scans can be sleeping on the idle Git interval or finishing a fetch.
    timeout = 70 if cfg["storage"] == "remote" else 6
    try:
        with locked_record(path, request):
            confirm(root, jobs, request, timeout)
            try:
                yield request
            finally:
                if not os.path.lexists(root / ".sams-upgrade"):
                    # Replace the still-locked pause record atomically, without a gap.
                    request["resume"] = True
                    with locked_record(path, request):
                        confirm(root, jobs, request, 6)
    finally:
        if not os.path.lexists(root / ".sams-upgrade"):
            # A ready watcher still holds its acknowledgement until it observes
            # the release. Do not return control to the caller before that.
            confirm(root, jobs, None, 6)


def report_monitor(store, *, locked_stopped=False):
    """A maintenance acknowledgement proves scanner health, not the caller's wake route."""
    from watch_inbox import watcher_status
    # During replacement we hold the free slot exclusively. A fresh lock
    # probe would report our own lock as another job starting.
    status = {"state": "stopped"} if locked_stopped else watcher_status(store, notices=False)
    fields = [status["state"]]
    if "mode" in status:
        fields.extend((status["mode"], status["owner"], status["wake"]))
        if status.get("restartRequired"):
            fields.append("RESTART_REQUIRED")
        if status["mode"] == "claude" and status["owner"] == "match" and "waiterPid" not in status:
            fields.append("Honor pauses. Restore WAIT and verify before relying on wake-up.")
        if status.get("queueOnlyReason"):
            fields.extend(("idle-only", status["queueOnlyReason"]))
        elif status.get("activeTurn") and not status.get("restartRequired"):
            fields.append("active-turn")
    print("MONITOR", store.who, *fields, sep="\t")


@dataclass(frozen=True)
class Installation:
    """Carry the verified destination past lock release, including a same-version retry."""

    root: Path
    files: dict
    identity: tuple

    def verify(self):
        from mailbox_store import configuration, installation_id, require
        cfg = configuration(self.root)
        require(installation_id(self.root, cfg) == self.identity
                and software.checkout(self.root) == self.files,
                "SAMS folder or software changed after installation. No re-arm. Verify the selected folder.")
        return cfg


def install(root, who, prepared, pins, generation):
    from mailbox_audit import audit
    from mailbox_store import (Store, check_established_files, configuration, installation_id, local_writers,
                               lock, require, safe)
    from mailbox_version import VERSION
    from watch_inbox import live_record, maintenance_protocol, watcher_status

    with ExitStack() as locks:
        # Two simultaneous upgrade requests should both see the same handoff.
        locks.enter_context(lock(root, timeout=5))
        cfg = configuration(root)
        target = installation_id(root, cfg, prepared / "new/scripts")
        store = Store(root, who, cfg)
        writers = local_writers(cfg)
        if cfg["storage"] in ("remote", "sync"):
            store.require_replica()
        check_established_files(root, cfg)
        require(not safe(root / "state/exchange/adding.json").exists(), "Finish the roster change first")
        transaction = root / ".sams-upgrade"
        recovering = os.path.lexists(transaction)
        if generation:
            adapter_owner(store, generation)
        identity = (cfg["exchangeId"] + "\n" + who + "\n").encode()
        if not recovering:
            software.check_skill()
            current = installation_id(root, cfg)
            previous, installed = recognized(root, pins)
            require(os.access(root / "scripts/notify_codex.py", os.X_OK),
                    "Original software hook is not executable. Verify the installation and file permissions.")
            if previous["sha256"] == pins[0]["sha256"]:
                peers = [name for name in writers if name != who
                         and watcher_status(Store(root, name, cfg)).get("restartRequired")]
                print("CURRENT", VERSION, previous["commit"], "Verified. Follow MONITOR. No rechecks.", sep="\t")
                if peers:
                    print("RESTART_REQUIRED", *peers, sep="\t")
                report_monitor(store)
                return current
            require(installed <= tuple(map(int, VERSION.split("."))), "Refusing a software downgrade")

        active, records = {}, {}
        for participant in writers:
            writer = Store(root, participant, cfg)
            directory = writer.directory / "claude-waiter.lock"
            require(not os.path.lexists(directory) or directory.is_dir(), "Invalid waiter lock directory")
            status = watcher_status(writer)
            if status["state"] in ("running", "maintenance"):
                active[participant] = status
                record = live_record(writer.directory / "watcher.json")
                require(record and record["pid"] == status["pid"] and record["exchange"] == store.exchange_id
                        and record["recipient"] == participant, f"Busy: {participant} watcher changed")
                records[participant] = record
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

        if generation:
            require(records.get(who, {}).get("generation") == generation, "Stale adapter. Watcher changed")
        if who in active and active[who].get("owner") != "match":
            raise ValueError(f"Busy: {who} watcher ({active[who]['owner']}). Return to its owning session.")
        jobs = {name: record for name, record in records.items()
                if record.get("maintenance") == maintenance_protocol(cfg["storage"], record["mode"])
                and record.get("instance") and record.get("session")}
        native_pause = False
        if len(jobs) != len(records):
            require(not recovering, "Stop legacy monitoring before recovering the interrupted upgrade.")
            # Only incompatible jobs need a handoff. A surviving native adapter
            # releases its own watcher while the compatible jobs remain parked.
            coordinate(root, who, {name: active[name] for name in records if name not in jobs}, generation)
            native_pause = True
        if who in jobs and records[who]["mode"] == "codex":
            # M33. Final status can read a new queue result after replace()
            # moves the trusted import directory. Load its dependencies now.
            import codex_client
            import mailbox_notices

        # The root lock serializes upgrades. Release writer locks before permitting
        # scans again, since transports also acquire participant locks.
        with maintenance(root, cfg, jobs) as request, ExitStack() as writing:
            for participant in writers:
                writer = Store(root, participant, cfg)
                writing.enter_context(lock(writer.directory))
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
            # Only legacy adapters release their own watcher. Keep the writer locks.
            if native_pause:
                adapter_owner(store, generation)
                print("PAUSE", generation, sep="\t", flush=True)
                require(select.select([sys.stdin], [], [], 5)[0] and sys.stdin.readline(34) == generation + "\n",
                        "The owning adapter did not confirm the pause")
            try:
                if native_pause:
                    directory = store.directory / "watcher.lock"
                    require(directory.resolve() == directory and directory.is_dir(), "Invalid watcher lock")
                    writing.enter_context(lock(directory))
                if jobs:
                    # A peer can exit during the audit or the native pause.
                    # Detect it while the adapter can still resume the original.
                    confirm(root, jobs, request, 0)
                backup = replace(root, prepared, transaction, pins, identity, previous)
            except Exception:
                if (native_pause and not os.path.lexists(transaction)
                        and recognized(root, pins)[0] == previous):
                    print("RESTORED", generation, sep="\t", flush=True)
                raise
            print("UPGRADED", VERSION, pins[0]["commit"], sep="\t")
            print("BACKUP", backup / "old", sep="\t")
        if jobs:
            for participant, record in jobs.items():
                writer = Store(root, participant, cfg)
                require(live_record(writer.directory / "watcher.json") == record,
                        f"Check monitoring for {participant}. Its watcher changed after installation.")
                if "waiterPid" in active[participant]:
                    require(watcher_status(writer).get("waiterPid") == active[participant]["waiterPid"],
                            f"Check Claude wake-up for {participant}. The waiter changed during installation.")
            print("RESUMED", *sorted(jobs), sep="\t")
        report_monitor(store, locked_stopped=who not in active or native_pause)
        print("VERIFIED\tSoftware and backup verified. Preserve intentional pauses. No rechecks.")
        return target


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
            if args.rearm:
                # The staging directory moves during replacement. Load the complete
                # pinned runtime here, including lazy transport and monitoring imports.
                for name in files:
                    if name.startswith("scripts/"):
                        importlib.import_module(Path(name).stem)
            elif sys.platform == "darwin" and os.environ.get("CODEX_THREAD_ID"):
                import codex_login
                import mailbox_permit
            target = install(root, args.self_id, prepared, pins, args.if_watcher)
        except (KeyError, TypeError, AttributeError) as error:
            raise ValueError("Check the original SAMS configuration and records") from error
        finally:
            sys.path.pop(0)
    return Installation(root, files, target)
