"""Cooperate with one live local Codex scanner after the owner retires its chat."""

from contextlib import ExitStack, redirect_stdout
import os
from pathlib import Path
import stat
import sys
import uuid

from mailbox_store import Busy, digest, encode, lock, read, require
from watch_inbox import live_record, locked_record, replica_key, resume_monitors, session_key, unregistered_status


def binding(store, record):
    """Keep the request off shared storage and bind it to this account and directory."""
    location = store.directory.stat()
    temp = Path("/tmp").stat()
    scope = ["codex-handoff-1", os.geteuid(), temp.st_dev, temp.st_ino, str(store.root), location.st_dev, location.st_ino,
             store.exchange_id, store.who, record["session"], record["generation"]]
    return digest(encode(scope))


def request_path(record):
    return Path("/tmp").resolve() / ("sams-handoff-" + record["handoff"])


def ticket(store, record, target):
    # Notes are free text. The agent checks for a pause. A changed note
    # invalidates that decision, including while a delivery is in flight.
    return digest(encode([record, target, store.cfg, digest(read(store.snapshot))]))[:32]


def offer(store, record):
    """Return a one-generation confirmation for the replacement thread, never a stop command."""
    target = session_key(store, "codex")
    thread = os.environ.get("CODEX_THREAD_ID", "")
    try:
        if str(uuid.UUID(thread)) != thread:
            return None
    except ValueError:
        return None
    if (not record or record.get("mode") != "codex" or not record.get("sessionGuard")
            or not record.get("generation") or not record.get("session") or record.get("supervised")
            or os.environ.get("CLAUDE_CODE_SESSION_ID") or target == record["session"]
            or record.get("exchange") != store.exchange_id or record.get("recipient") != store.who
            or record.get("handoff") != binding(store, record)):
        return None
    if store.cfg["storage"] in ("remote", "sync") and record.get("replica") != replica_key(store):
        return None
    return ticket(store, record, target)


def acquire(store, directory, confirmation, held):
    """Replace only the scanner that accepted this still-live request between batches."""
    from mailbox_access import check_state_writes
    with lock(store.root):
        store.refresh()
        require(not live_record(store.root / ".sams-maintenance") and not (store.root / ".sams-upgrade").exists(),
                "Finish the upgrade before handoff")
        record = live_record(store.directory / "watcher.json")
        require(confirmation and confirmation == offer(store, record) and unregistered_status(store)["state"] == "busy",
                "Stale or unsupported handoff. Check the owner and recovery note again.")
        require(not os.path.lexists(store.transaction), "Finish interrupted work before handoff")
        # The scanner's stdout carries only JSON events to its supervisor.
        with redirect_stdout(sys.stderr):
            check_state_writes(store)
        resume_monitors(store.root, store.who)
        request = request_path(record)
        timeout = 60 if store.cfg["storage"] in ("remote", "sync") else 6
        data = dict(target=session_key(store, "codex"), ticket=confirmation)
        with locked_record(request, data):
            try:
                held.enter_context(lock(directory, timeout=timeout))
            except Busy:
                raise Busy("Handoff timed out. Check ownership before resuming.") from None
            require(not os.path.lexists(request), "Previous watcher exited without accepting the handoff")
        store.refresh()
        require(offer(store, record) == confirmation, "Handoff changed. Check the recovery note before restarting.")


def retiring(store, record, lifetime):
    """Check a local request only at a safe boundary. Never signal a recorded PID."""
    record["handoff"] = binding(store, record)
    path = request_path(record)

    def requested():
        try:
            info = path.lstat()
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.geteuid()
                    or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > 256):
                return False
            with ExitStack() as draining:
                draining.enter_context(lock(store.directory))
                request = live_record(path)
                if (not request or request["target"] == record["session"]
                        or live_record(store.directory / "watcher.json") != record
                        or binding(store, record) != record["handoff"]):
                    return False
                store.refresh()
                if request["ticket"] != ticket(store, record, request["target"]):
                    return False
                # Claim before the requester's timeout removes the request. Keep
                # intake locked until watcher.json is gone, invalidating old checks.
                path.unlink()
                lifetime.enter_context(draining.pop_all())
                return True
        except (OSError, ValueError, TypeError, KeyError):
            return False

    return requested
