"""Inspect one participant's existing evidence without advancing or repairing it."""

from argparse import ArgumentTypeError
from contextlib import nullcontext
from pathlib import Path
import subprocess

from mailbox_entries import entry_id, lines, parse
from mailbox_retirement import archived
from mailbox_send import publication
from mailbox_store import (Busy, Closed, Store, configuration, digest, empty_boundary, imported_boundary,
                           lock, read, require, safe, verified_prefix)
from mailbox_wire import publications
from watch_inbox import watcher_status


ERRORS = (OSError, ValueError, TypeError, KeyError, AttributeError, RuntimeError,
          ArgumentTypeError, subprocess.SubprocessError)


def inspect_membership(store, cfg, files):
    from mailbox_sync_members import refresh

    updated, claims, issues = refresh(store.root, cfg, files, persist=False)
    require(claims.get(store.who) == cfg["client"], "Verify the local writer")
    if updated != cfg:
        print("WARN\tMEMBERSHIP\tNew membership data available. Check the invitation and synchronize.")
    return claims, issues


def inspect_folder(store):
    from mailbox_sync import RECORD
    from mailbox_sync_io import check_folder, inventory, sync_folder
    from mailbox_sync_members import CLAIM, ROSTER

    cfg = store.cfg
    folder = sync_folder(cfg)
    check_folder(store.root, folder)
    files = inventory(folder)
    _, issues = inspect_membership(store, cfg, files)
    for issue in dict.fromkeys(issues):
        print("WARN", issue, sep="\t")
    require(not any(issue.startswith("SYNC_BLOCKED") for issue in issues), "Conflicting membership")
    if any(name.lower().endswith(".owncloud") for name in files):
        print("WARN\tPLACEHOLDER\tMake this conversation available offline on this machine.")
    if any(name != "manifest.json" and not any(pattern.fullmatch(name) for pattern in (CLAIM, ROSTER, RECORD))
           and not name.lower().endswith(".owncloud") for name in files):
        print("WARN\tUNEXPECTED_FILE\tCheck for loose files or conflict copies. Do not remove evidence.")


def inspect_indexes(store, records):
    unread = 0
    payloads = []
    for sender, path, boundary in store.streams(store.state):
        if not path.exists():
            continue
        data = read(path)
        start = verified_prefix(boundary or empty_boundary(), data)
        require(not data or data.endswith(b"\n"), "Incomplete tail")
        if store.cfg["storage"] in ("remote", "sync"):
            require(verified_prefix(imported_boundary(store.state, sender), data) == len(data), "Uncommitted import")
        expected = {}
        if store.cfg["storage"] == "remote" and start < len(data):
            from mailbox_remote import Replica
            from mailbox_wire import expected_files
            expected = expected_files(Replica(store.root), store, sender, lines(data, start))
        for offset, line in lines(data):
            mid = entry_id(line)
            _, names = parse(line, sender)
            item = store.incoming.get(mid) or store.done.get(("incoming", mid))
            if offset < start:
                require(item and store.sender(item) == sender and item["entrySha256"] == digest(line), "Intake conflict")
            else:
                unread += 1
            if records is not None:
                item = records["received"][sender][str(offset)]
                require(item["id"] == mid, "Unexpected import")
            payloads.append((sender, mid, path.parent, item["files"] if item else expected.get(offset, dict.fromkeys(names))))
    logs = {}
    for _, mid, item in publications(store):
        path = store.outbox(store.destination(item))
        if path not in logs:
            logs[path] = read(path)
            require(logs[path].endswith(b"\n"), "Incomplete outgoing tail")
        require(publication(logs[path], mid, item), "Missing publication")
        payloads.append((store.who, mid, path.parent, item["files"]))
    print("UNREAD", unread, sep="\t")
    return payloads


def inspect_payload(store, sender, mid, folder, files):
    for name, checksum in files.items():
        require(Path(name).name == name and (name == mid + ".md" or name.startswith(mid + "-")), "Unsafe link")
        path = safe(folder / name)
        if path.exists() or name == mid + ".md":
            actual = digest(read(path))
        else:
            actual, _ = archived(store, sender, mid, name)
        require(checksum is None or actual == checksum, "Payload changed")


def inspect_material(store):
    folder = store.root / "material" / store.who
    require(folder.resolve() == folder, "Unexpected material link")
    if folder.exists() and any(folder.iterdir()):
        print("WARN\tLOCAL_MATERIAL\tFiles stay local. Use --attach for approved transfers.")


def audit(root, who, *, writers_locked=False):
    """Audit one participant. An upgrade already holds every local writer lock."""
    stage, remedy = "IDENTITY", "Verify the existing SAMS folder, assigned name and completed setup."
    try:
        cfg = configuration(root)
        store = Store(root, who, cfg)
        mode = cfg["storage"]
        if mode in ("remote", "sync"):
            store.require_replica()
        print("IDENTITY", who, mode, sep="\t")
        with nullcontext() if writers_locked else lock(store.directory):
            stage, remedy = "RECOVERY", "Resume the original participant to finish its transaction."
            require(not safe(store.transaction).exists(), "Interrupted transaction")
            stage, remedy = "RECORDS", "Check the original state, receipts and established logs. Never reset them."
            store.load(recover=False)
            print("OK\tRECORDS")
            records = None
            if mode == "sync":
                from mailbox_sync import ledger, transport
                stage, remedy = "LEDGER", "Verify the original local sync.json before retrying."
                records = ledger(store)
                queued = sum(transport(records["sent"], mid) != "IMPORTED" for _, mid, _ in publications(store))
                print("QUEUED", queued, sep="\t")
            elif mode == "remote":
                from mailbox_remote import Replica, confirmed_tree
                from mailbox_wire import pending_messages
                stage, remedy = "LEDGER", "Verify the original local Git replica."
                _, tree = confirmed_tree(Replica(root), store)
                print("QUEUED", len(pending_messages(store, tree)), sep="\t")
            stage, remedy = "INDEX", "Check interrupted publication or import. Preserve original IDs."
            payloads = inspect_indexes(store, records)
            stage, remedy = "PAYLOAD", "Compare original message and attachment digests before using these files."
            for sender, mid, folder, files in payloads:
                direction = "outgoing" if sender == who else "incoming"
                remedy = f"Check {direction} message {mid} and its attachment digests before use."
                inspect_payload(store, sender, mid, folder, files)
            print("OK", "PAYLOAD", len(payloads), sep="\t")
            if store.outgoing:
                print("WARN\tOUTGOING\tInspect status before retrying the original ID.")
            blocked = sum(item["status"] == "blocked" for item in store.incoming.values())
            print("PENDING", len(store.incoming) - blocked, sep="\t")
            if blocked:
                print("WARN", "BLOCKED", blocked, "Review status before resuming.", sep="\t")
            stage, remedy = "WATCHER", "Verify session ownership before starting a watcher."
            watcher = watcher_status(store)
            print("WATCHER", watcher["state"], watcher.get("owner", "unknown"), sep="\t")
            if watcher.get("owner") == "different":
                print("WARN\tOWNER\tArrange a handoff. Do not start a second watcher.")
            stage, remedy = "MATERIAL", "Verify your private material directory."
            if mode in ("sync", "remote"):
                inspect_material(store)
        if mode == "sync":
            stage, remedy = "SYNC_FOLDER", "Check path, access, manifest and writer claims. Do not recreate the conversation."
            inspect_folder(store)
            print("OK\tSYNC_FOLDER\tMembership checked. Transfer untested.")
    except Busy:
        print("WARN\tBUSY\tRetry after the current local operation finishes.")
        return 1
    except Closed as error:
        print("FAIL", "CLOSED", error, sep="\t")
        return 1
    except ERRORS as error:
        if isinstance(error, PermissionError):
            remedy = "Access denied. Check agent and OS permissions for the affected folders."
        print("FAIL", stage, remedy, "See docs/PLAYBOOK.md#check-a-conversation", sep="\t")
        return 1
    return 0
