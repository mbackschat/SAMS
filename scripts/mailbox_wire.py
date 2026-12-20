"""Immutable remote envelopes. Never check out a peer's tree or trust its paths."""

from base64 import b64decode, b64encode
import json
import re

from mailbox_entries import entry_id, parse
from mailbox_store import atomic, digest, encode, imported_boundary, read, require, safe, stream_log, verified_prefix


def envelope_name(recipient, offset, mid):
    return f"messages/{recipient}/{offset:020}-{mid}.json"


def publications(store):
    for (direction, mid), item in store.done.items():
        if direction == "outgoing" and item["status"] == "published":
            recipient = store.destination(item)
            offset = item["before"]["through"]
            yield envelope_name(recipient, offset, mid), mid, item


def pending_messages(store, confirmed):
    return [(mid, store.destination(item)) for name, mid, item in publications(store) if name not in confirmed]


def export_message(store, item, logs):
    path = store.outbox(store.destination(item))
    if path not in logs:
        logs[path] = read(path)
    start = verified_prefix(item["before"], logs[path])
    require(logs[path].startswith(item["line"].encode(), start), "Queued publication changed")
    files = {}
    for filename, checksum in item["files"].items():
        data = read(path.parent / filename)
        require(digest(data) == checksum, f"Queued file changed: {filename}")
        files[filename] = b64encode(data).decode("ascii")
    return {"line": item["line"], "before": item["before"], "files": files}


def export_messages(store, staged):
    additions = {}
    logs = {}
    expected = {"sams.json", "owner.json"}
    for name, mid, item in publications(store):
        expected.add(name)
        if name in staged:
            continue
        additions[name] = encode(export_message(store, item, logs))
    require(staged.keys() <= expected, "Outgoing history disagrees with local receipts")
    return additions


def decode_message(data, sender, recipient, name):
    message = json.loads(data)
    line = message["line"].encode()
    require(line.endswith(b"\n") and line.count(b"\n") == 1, "Invalid remote publication line")
    subject, names = parse(line, sender)
    mid = entry_id(line)
    offset = message["before"]["through"]
    require(type(offset) is int and name == envelope_name(recipient, offset, mid)
            and re.fullmatch(re.escape(sender) + r"-[0-9]{8}T[0-9]{6}Z-[a-z0-9]{4}", mid),
            "Remote message identity mismatch")
    require(isinstance(message["files"], dict) and set(names) == message["files"].keys(),
            "Missing or unexpected remote payload")
    files = {key: b64decode(message["files"][key], validate=True) for key in names}
    header = f"# {subject}\n\n- Message ID: `{mid}`\n- From: `{sender}`\n- To: `{recipient}`\n"
    require(files[names[0]].decode().startswith(header), "Remote sender or recipient mismatch")
    return message["before"], line, files


def expected_files(repo, store, sender, entries):
    """Verify only unread deliveries against the imported commit, even offline."""
    tip = store.state["replicas"][sender]["tip"]
    require(re.fullmatch("[0-9a-f]{40}", tip), "Invalid imported Git tip")
    unread = {envelope_name(store.who, offset, entry_id(line)): (offset, line) for offset, line in entries}
    expected = {}
    for name, envelope in repo.messages(unread, tip=tip):
        offset, line = unread[name]
        _, published, files = decode_message(envelope, sender, store.who, name)
        require(published == line, "Imported index disagrees with local Git history")
        expected[offset] = {key: digest(data) for key, data in files.items()}
    require(len(expected) == len(unread), "Missing imported Git message")
    return expected


def install_files(path, files):
    for filename, data in files.items():
        dest = safe(path.parent / filename)
        if dest.exists():
            require(read(dest) == data, f"Conflicting local payload: {filename}")
        else:
            if not path.exists():
                atomic(path, b"")
            atomic(dest, data)


def import_messages(repo, store, sender, previous, current):
    require(previous.items() <= current.items(), f"Remote rewrote an existing publication from {sender}")
    owner = json.loads(repo.blob(current["owner.json"]))
    require(owner["sender"] == sender, "Unexpected remote branch owner")
    prefix = f"messages/{store.who}/"
    incoming = sorted(name for name in current.keys() - previous.keys() if name.startswith(prefix))
    if not incoming:
        return
    path = stream_log(store.inbox(sender))
    original = read(path) if path.exists() else b""
    # A crash can install the log before the replica snapshot. Replay only
    # from the saved prefix and account for every byte before advancing it.
    log = original[:verified_prefix(imported_boundary(store.state, sender), original)]
    for name, envelope in repo.messages(incoming, tree=current):
        before, line, files = decode_message(envelope, sender, store.who, name)
        start = verified_prefix(before, log)
        require(start == len(log), "Conflicting remote delivery")
        install_files(path, files)
        log += line
    require(log.startswith(original), "Local index disagrees with remote delivery")
    if log != original:
        atomic(path, log)
    return {"through": len(log), "sha256": digest(log)}
