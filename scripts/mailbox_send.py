"""Publish immutable messages and reconcile interrupted sends by original ID."""

from datetime import datetime, timezone
import os
import re
import secrets
import string
import sys

from mailbox_entries import ID, delivery, entry_id, lines, parse
from mailbox_retirement import archived
from mailbox_store import Store, atomic, digest, empty_boundary, lock, read, require, safe, stream_log, verified_prefix


def append(path, data):
    with path.open("ab", buffering=0) as f:
        require(f.write(data) == len(data), "Short index append. Retry with original ID.")
        os.fsync(f.fileno())


def can_complete(store, key, item):
    """A pending entry with a prior receipt was explicitly reopened."""
    bound = item.get("finalReply")
    return ((item["status"] == "pending" and ("incoming", key) not in store.done)
            or (item["status"] == "completed" and bound and item["ref"] == bound))


def resolve_reply(store, args):
    if args.reply_to is None:
        require(not args.thread, "--thread requires --reply-to")
        return None
    key = args.reply_to
    item = delivery(store, key)
    require(ID.fullmatch(key), "Take the original message before replying")
    if args.complete:
        bound = item.get("finalReply")
        require(can_complete(store, key, item), "Only a pending request or its identical final reply can be completed")
        require(args.id is None or args.id == bound, "Final reply ID mismatch")
        args.id = bound
    if args.to is None:
        args.to = store.sender(item)
    if args.subject is None:
        subject = item["subject"]
        args.subject = subject if subject.lower().startswith("re:") else "Re: " + subject
    name = key + ".md"
    require(store.sender(item) == args.to, "Reply must go to the original sender")
    message = read(store.inbox(args.to).parent / name)
    require(item["files"].get(name) == digest(message), "Reply target changed")
    blocks = message.decode().replace("\r\n", "\n").split("\n\n", 2)
    header = blocks[1] if len(blocks) == 3 and blocks[0].startswith("# ") else blocks[0]
    match = re.search(r"^- Thread: `([^`]+)`$", header, re.M)
    thread = match[1] if match else args.thread
    require(thread and ID.fullmatch(thread),
            "A reply needs a valid thread ID. If the message lacks a Thread header, supply --thread ORIGINAL_ID.")
    require(not args.thread or args.thread == thread, "Thread mismatch")
    return thread


def prepare(store, args, source, mid, stamp, thread, *, retry=False):
    subject = args.subject
    require(subject.strip() and subject.isprintable(), "Invalid subject")
    message = mid + ".md"
    files = {}
    links = []
    remaining = None
    if store.cfg["storage"] == "sync":
        from mailbox_sync import MAX_BYTES, validate_names
        validate_names([path.name for path in args.attach])
        remaining = MAX_BYTES
    for path in args.attach:
        name = mid + "-" + path.name
        require(name not in files and len(os.fsencode(name)) <= 255, "Invalid attachment name")
        if remaining is None:
            files[name] = path.read_bytes()
        else:
            require(path.is_file() and not path.is_symlink(), "Use a regular attachment file")
            with path.open("rb") as handle:
                files[name] = handle.read(remaining + 1)
            remaining -= len(files[name])
            require(remaining >= 0, "Synced message exceeds 8 MiB")
        links.append(f"[{path.name}]({name})")
    index = f"- {stamp} | {mid} | " + " ".join([f"[{subject}]({message})", *links]) + "\n"
    require(parse(index.encode(), store.who) == (subject, [message, *files]), "Ambiguous links")
    headers = [f"# {subject}\n", f"- Message ID: `{mid}`", f"- From: `{store.who}`",
               f"- To: `{args.to}`", f"- Sent: {stamp}", f"- Thread: `{thread or mid}`"]
    if args.reply_to:
        headers.append(f"- In reply to: `{args.reply_to}`")
    if links:
        headers.append("- Attachments: " + " ".join(links))
    body = source.read() if remaining is None else source.read(remaining + 1)
    text = body.decode()
    require(text.strip(), "A Markdown body is required")
    if not retry and store.cfg["storage"] in ("remote", "sync"):
        attached = {path.absolute() for path in args.attach}
        base = re.escape(str(store.root))
        refs = re.finditer(rf"""(?:^|[\s(\["'`<])(?:{base}/|(?:\.\.?/)*)material/([\w./-]+)""", text)
        for match in refs:
            relative = match[1].rstrip(".")
            require(store.root / "material" / relative in attached,
                    "Local material reference. Use --attach with the exact approved file or remove the path. "
                    "See docs/COMMUNICATION.md#exchange-material")
    files[message] = ("\n".join(headers) + "\n\n").encode() + body
    if remaining is not None:
        require(len(files[message]) <= remaining and len(index.encode()) <= 16384,
                "Synced message exceeds 8 MiB or 16 KiB index line")
    return index, files


def publication(data, mid, item):
    start = verified_prefix(item["before"], data)
    rest = data[start:]
    line = item["line"].encode()
    if rest.startswith(line):
        return True
    require(line.startswith(rest), f"Uncertain log tail for {mid}. Reconcile before appending.")
    return False


def recipient_snapshot(store, recipient):
    # A peer's writer must never contend with this query. The sealed state
    # binds both the receipt digest and the consumed prefix to one snapshot.
    peer = Store(store.root, recipient, store.cfg)
    peer.load(recover=False)
    boundary = peer.boundaries(peer.state).get(store.who, empty_boundary())
    data = read(store.outbox(recipient))
    return peer, data, verified_prefix(boundary, data)


def disposition(snapshot, sender, mid, item):
    peer, data, through = snapshot
    require(publication(data, mid, item), "Published entry missing")
    if through <= item["before"]["through"]:
        return "NOT_TAKEN"
    # A reopened delivery still has its previous completion receipt.
    record = peer.incoming.get(mid) or peer.done.get(("incoming", mid))
    require(record and peer.sender(record) == sender and record["entrySha256"] == digest(item["line"].encode()),
            "Recipient record missing or mismatched")
    if record["status"] != "blocked":
        require(record["files"] == item["files"], "Recipient recorded different files")
    return record["status"].upper()


def sent_status(store, message_id):
    """Report only the caller's settled publications without recovery or synchronization."""
    store.load(recover=False)
    sent = [(key, item) for (direction, key), item in reversed(store.done.items())
            if direction == "outgoing" and item["status"] == "published" and (not message_id or key == message_id)]
    require(not message_id or sent, "No such recorded publication. Check regular status for unfinished sends.")
    snapshots = {}
    rows = []
    if store.cfg["storage"] == "sync":
        from mailbox_sync import confirmations, transport
        records = confirmations(store)
    for mid, item in sent[:10]:
        recipient = store.destination(item)
        label = "UNKNOWN"
        if store.cfg["storage"] == "sync":
            rows.append((label, mid, recipient, transport(records, mid)))
            continue
        if store.cfg["storage"] != "remote":
            if recipient not in snapshots:
                snapshots[recipient] = recipient_snapshot(store, recipient)
            label = disposition(snapshots[recipient], store.who, mid, item)
        rows.append((label, mid, recipient))
    print("LOCAL", len(sent), sep="\t")
    for row in rows:
        print(*row, sep="\t")
    if len(sent) > len(rows):
        print("MORE", len(sent) - len(rows), sep="\t")


def reconcile(store):
    for key, item in list(store.outgoing.items()):
        try:
            data = read(store.outbox(store.destination(item)))
            published = publication(data, key, item)
        except ValueError as error:
            print(f"OUTGOING_UNCERTAIN\t{key}\t{error}", file=sys.stderr)
            continue
        if published:
            store.settle("outgoing", key, dict(item, status="published"))


def new_id(store, now, data):
    used = {entry_id(raw) for _, raw in lines(data)}
    for _ in range(32):
        suffix = "".join(secrets.choice(string.ascii_lowercase + string.digits) for _ in range(4))
        mid = f"{store.who}-{now:%Y%m%dT%H%M%SZ}-{suffix}"
        if mid not in used and mid not in store.outgoing and ("outgoing", mid) not in store.done:
            return mid
    raise ValueError("Could not allocate a unique message ID")


def send(store, args, source):
    thread = resolve_reply(store, args)
    if getattr(args, "permitted", False):
        from mailbox_permit import allowed, read_settings, settings
        path = settings()
        require(path.is_file() and not args.attach, "No current owner permit for this sender or attachments")
        with lock(path.parent, shared=True, timeout=5):
            require(args.to in allowed(store, read_settings(path)), "No current owner permit for this sender")
            return publish(store, args, source, thread)
    return publish(store, args, source, thread)


def publish(store, args, source, thread):
    log = stream_log(store.outbox(args.to))
    now = datetime.now(timezone.utc)
    data = read(log) if log.exists() else b""
    if args.id is None:
        require(all(store.destination(item) != args.to for item in store.outgoing.values()),
                "Reconcile the unfinished send in status first")
    mid = new_id(store, now, data) if args.id is None else args.id
    require(ID.fullmatch(mid) and mid.startswith(store.who + "-") and len(mid) <= 180, "Invalid sender ID")
    prior = store.outgoing.get(mid) or store.done.get(("outgoing", mid))
    require(args.id is None or prior, "--id must identify an existing SAMS publication or intention")
    require(not prior or prior.get("status") != "cancelled", "ID was cancelled")
    require(not prior or store.destination(prior) == args.to, "Retry recipient mismatch")
    stamp = prior["stamp"] if prior else now.strftime("%Y-%m-%dT%H:%M:%SZ")
    line, files = prepare(store, args, source, mid, stamp, thread, retry=bool(prior))
    hashes = {name: digest(data) for name, data in files.items()}
    path = log.parent / (mid + ".md")
    if prior:
        require(prior["line"] == line and prior["files"] == hashes, "Conflicting send retry")
        if publication(data, mid, prior):
            for name, checksum in hashes.items():
                target = safe(path.parent / name)
                if target == path or target.exists():
                    actual = digest(read(target))
                else:
                    actual, _ = archived(store, store.who, mid, name)
                require(actual == checksum, f"Published file changed: {name}")
            return False, mid, path
        require(mid in store.outgoing, "Published entry missing")
    else:
        require(not data or data.endswith(b"\n"), "Unrecognized partial index tail")
        prior = {"stamp": stamp, "subject": args.subject, "line": line, "files": hashes,
                 "before": {"through": len(data), "sha256": digest(data)}}
        if store.multi:
            prior["to"] = args.to
    for name in files:
        dest = safe(path.parent / name)
        if dest.exists():
            require(mid in store.outgoing and read(dest) == files[name], f"Existing file: {name}")
    if mid not in store.outgoing:
        if store.multi and not log.exists():
            atomic(log, b"")
        store.outgoing[mid] = prior
        if args.complete:
            # Bind the reply in the same durable intention, before any publication.
            # A restart after sending but before completion must find the same ID.
            store.incoming[args.reply_to]["finalReply"] = mid
            if store.cfg["storage"] == "sync":
                # Reservations created before this flag required an explicit retry.
                store.incoming[args.reply_to]["completeOnImport"] = True
        store.save()
    for name, payload in files.items():
        dest = path.parent / name
        if not dest.exists():
            atomic(dest, payload)
    require(read(log) == data, "Log changed during publication")
    written = len(data) - prior["before"]["through"]
    append(log, line.encode()[written:])
    store.settle("outgoing", mid, dict(prior, status="published"))
    return True, mid, path


def cancel(store, args):
    item = store.outgoing.get(args.id)
    require(item and args.note.strip(), "Expected an unpublished intention and --note REASON")
    log = store.outbox(store.destination(item))
    data = read(log)
    require(not publication(data, args.id, item), "Already published")
    start = item["before"]["through"]
    if len(data) > start:
        atomic(store.directory / (args.id + ".partial"), data[start:])
        with log.open("r+b") as f:
            require(f.read() == data, "Index changed during cancellation")
            f.truncate(start)
            os.fsync(f.fileno())
    receipt = {"status": "cancelled", "ref": args.note}
    if store.multi:
        receipt["to"] = store.destination(item)
    store.settle("outgoing", args.id, receipt)
    return True
