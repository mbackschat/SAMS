"""Reversible retirement of a shared folder or one local replica."""

from contextlib import ExitStack
import json
import os

from mailbox_store import (Busy, Store, atomic, check_established_files, digest, encode, local_writers,
                           lock, read, require, safe, sync_directory, validate_config)
from watch_inbox import live_record


def configuration_bytes(data):
    value = json.loads(data)
    if isinstance(value, dict) and "closed" in value:
        require(set(value) == {"closed", "sha256"} and isinstance(value["closed"], str),
                "Invalid closed configuration")
        original = value["closed"].encode()
        require(digest(original) == value["sha256"], "Damaged closed configuration")
        return validate_config(json.loads(original)), original, True
    return validate_config(value), data, False


def hold_writer(locks, store):
    locks.enter_context(lock(store.directory))
    for job in ("watcher", "claude-waiter"):
        slot = store.directory / (job + ".lock")
        require(slot.resolve() == slot, "Unexpected monitor lock link")
        slot.mkdir(exist_ok=True)
        locks.enter_context(lock(slot))
        if live_record(store.directory / (job + ".json")) is not None:
            raise Busy("Active monitor")
    store.verify_stopped()
    if store.cfg["storage"] == "sync":
        from mailbox_sync import ledger
        ledger(store)
    elif store.cfg["storage"] == "remote":
        from mailbox_remote import Replica
        repo = Replica(store.root)
        repo.verify(store.exchange_id.encode())
        if not store.cfg["joining"]:
            require(repo.refs("refs/heads").get("sams-roster") == store.cfg.get("rosterTip"),
                    "Finish the interrupted participant addition first")


def set_closed(root, who, closed):
    """Replace the configuration atomically so even older readers cannot mistake a retired folder for a live one."""
    with lock(root), ExitStack() as locks:
        path = root / "state/exchange/config.json"
        snapshot = read(path)
        cfg, data, was_closed = configuration_bytes(snapshot)
        writers = local_writers(cfg)
        require(who in writers, "Use a participant assigned to this SAMS folder")
        require(cfg.get("ready", True) and "adding" not in cfg
                and not safe(path.with_name("setup.json")).exists()
                and not safe(path.with_name("adding.json")).exists(), "Finish setup or participant addition first")
        require(not os.path.lexists(root / ".sams-upgrade") and live_record(root / ".sams-maintenance") is None,
                "Finish the software upgrade first")
        check_established_files(root, cfg)
        try:
            if cfg["storage"] == "sync":
                locks.enter_context(lock(path.parent))
            for writer in writers:
                hold_writer(locks, Store(root, writer, cfg))
        except Busy as error:
            raise Busy("Wait for writes to finish and have each owner pause their own monitor.") from error
        # A Git fetch can advance the roster under the participant lock alone.
        require(read(path) == snapshot, "Configuration changed during the operation. Verify membership and retry.")
        if cfg["storage"] == "git":
            from mailbox_history import History
            History(root).verify(cfg["exchangeId"].encode())
        if closed != was_closed:
            atomic(path, encode(dict(closed=data.decode(), sha256=digest(data))) if closed else data)
        else:
            # A retried transition might have been interrupted after the rename.
            sync_directory(path.parent)
