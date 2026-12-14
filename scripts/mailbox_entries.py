"""Parse the shared LF-delimited index and reconcile inbound deliveries."""

from datetime import datetime
import json
import re

from mailbox_store import digest, empty_boundary, encode, read, require, safe, verified_prefix
from mailbox_retirement import archived


ID = re.compile(r"[a-z0-9][a-z0-9_-]*-[A-Za-z0-9_-]+")
LINK = re.compile(r"\[([^\[\]\\|\x00-\x1f]+)\]\(([\w.-]+)\)")


class UnsafeLink(ValueError):
    """The index would direct a reader outside this publication."""


def complete(data):
    return data[:data.rfind(b"\n") + 1]


def lines(data, start=0):
    while start < len(data):
        end = data.find(b"\n", start) + 1
        if not end:
            break
        if data.startswith(b"- ", start):
            yield start, data[start:end]
        start = end


def entry_id(line):
    parts = line.split(b" | ", 2)
    if len(parts) == 3:
        key = parts[1].decode("ascii", "replace")
        if ID.fullmatch(key):
            return key


def parse(line, sender):
    key = entry_id(line)
    require(key and key.startswith(sender + "-"), "Invalid sender or ID")
    stamp, _, text = line.decode().rstrip("\n").removesuffix("\r").split(" | ", 2)
    datetime.strptime(stamp, "- %Y-%m-%dT%H:%M:%SZ")
    links = []
    pos = 0
    while pos < len(text):
        link = LINK.match(text, pos)
        if not link:
            raise UnsafeLink("Unsafe or malformed index link")
        links.append(link.groups())
        pos = link.end()
        if pos < len(text):
            require(text[pos] == " " and pos + 1 < len(text), "Invalid link separator")
            pos += 1
    if not links or links[0][1] != key + ".md":
        raise UnsafeLink("Message filename mismatch")
    names = [name for _, name in links]
    if any(not name.startswith(key + "-") for name in names[1:]):
        raise UnsafeLink("Unsafe attachment")
    require(len(set(name.casefold() for name in names)) == len(names), "Duplicate link")
    return links[0][0], names


def inspect_entry(store, sender, offset, line):
    key = entry_id(line) or f"offset:{offset}"
    previous = store.incoming.get(key) or store.done.get(("incoming", key))
    item = {"entrySha256": digest(line), "files": {}, "subject": "", "ref": "", "status": "pending"}
    if store.multi:
        item["sender"] = sender
        # A bad line on one stream must not claim another sender's delivery.
        owner = max((peer for peer in store.peers if key.startswith(peer + "-")), key=len, default=None)
        if owner != sender:
            key = f"offset:{sender}:{offset}"
            previous = None
    folder = store.inbox(sender).parent
    result = "NEW"
    try:
        subject, names = parse(line, sender)
        require(not key.startswith("offset:"), "ID belongs to a different sender")
        item["subject"] = subject
    except ValueError as exc:
        result = "BLOCKED" if isinstance(exc, UnsafeLink) else "MALFORMED"
        item.update(status="blocked", ref=str(exc))
    else:
        errors = []
        for name in names:
            try:
                path = safe(folder / name)
                if name != names[0] and not path.exists():
                    checksum, ref = archived(store, sender, key, name)
                    item["files"][name] = checksum
                    item.setdefault("archives", {})[name] = ref
                else:
                    item["files"][name] = digest(read(path))
            except (OSError, RuntimeError, ValueError) as exc:
                errors.append(str(exc))
        if errors:
            result = "BLOCKED"
            item.update(status="blocked", ref=", ".join(errors))
    if previous:
        if (previous["entrySha256"], previous["files"]) == (item["entrySha256"], item["files"]):
            return None
        item = dict(previous, status="blocked", ref="Delivery conflict. Verify original entry and linked bytes.")
        result = "BLOCKED"
    store.incoming[key] = item
    if result == "NEW":
        if "archives" in item:
            return result, key, item["subject"], folder / (key + ".md"), json.dumps(item["archives"])
        return (result, key, item["subject"], folder / (key + ".md"))
    return result, key, json.dumps(item["ref"])


def report_boundaries(store, label):
    for sender, boundary in store.boundaries(store.state).items():
        suffix = [sender] if store.multi else []
        print(label, boundary["through"], *suffix, sep="\t")


def intake(store, record):
    """Collect results without emitting them until all streams have been verified and saved."""
    changed = False
    for sender, path, boundary in store.streams(store.state):
        if boundary is None and not path.exists():
            continue
        data = read(path)
        try:
            start = verified_prefix(empty_boundary() if boundary is None else boundary, data)
        except ValueError as exc:
            raise ValueError(f"{path}: {exc}") from exc
        prefix = complete(data)
        if len(prefix) > start or boundary is None:
            for offset, line in lines(prefix, start):
                row = inspect_entry(store, sender, offset, line)
                if row:
                    record(sender, row)
            current = {"through": len(prefix), "sha256": digest(prefix)}
            if store.multi:
                store.state["intake"][sender] = current
            else:
                store.state["intake"] = current
            changed = True
    if changed:
        store.save()
    return changed


def take(store):
    rows = []
    changed = intake(store, lambda sender, row: rows.append(row))
    for row in rows:
        print(*row, sep="\t")
    report_boundaries(store, "THROUGH")
    return changed


def check(store, pending):
    preview = []
    arrivals = changes = 0

    def record(sender, row):
        nonlocal arrivals, changes
        outcome, key = row[:2]
        changes += 1
        if outcome == "NEW":
            arrivals += 1
        if len(preview) < 10:
            path = row[3:4] if outcome == "NEW" else ()
            preview.append((outcome, sender, key, *path))

    changed = intake(store, record)
    print("NEW", arrivals, sep="\t")
    summary(store, pending)
    for row in preview:
        print("CHANGE", *row, sep="\t")
    if changes > len(preview):
        print("MORE", changes - len(preview), sep="\t")
    return changed


def mark(store, args):
    key = args.id
    item = store.incoming.get(key) or store.done.get(("incoming", key))
    require(item, "Unknown delivery")
    updated = dict(item, status=args.status, ref=args.ref)
    if item == updated:
        return False
    if args.status == "completed":
        store.settle("incoming", key, updated)
    else:
        store.incoming[key] = updated
        store.save()
    return True


def summary(store, pending):
    blocked = sum(item["status"] == "blocked" for item in store.incoming.values())
    uncertain = sum(recipient is None for _, recipient in pending)
    print("PENDING", len(store.incoming) - blocked, sep="\t")
    print("BLOCKED", blocked, sep="\t")
    print("OUTGOING", len(store.outgoing), sep="\t")
    print("QUEUED", len(pending) - uncertain, sep="\t")
    print("UNCONFIRMED", uncertain, sep="\t")


def outstanding(store, pending):
    for key, item in store.incoming.items():
        yield item["status"].upper(), key, item
    for key, recipient in pending:
        yield "QUEUED" if recipient else "UNCONFIRMED", key, recipient
    for key, item in store.outgoing.items():
        yield "OUTGOING", key, item


def print_detail(store, label, key, item):
    if label in ("QUEUED", "UNCONFIRMED"):
        print(label, key, item or "", sep="\t")
    elif label == "OUTGOING":
        print(label, key, item["subject"], store.destination(item), sep="\t")
    else:
        folder = store.inbox(store.sender(item)).parent
        path = "" if key.startswith("offset:") else folder / (key + ".md")
        archives = [json.dumps(item["archives"])] if "archives" in item else []
        print(label, key, item["subject"], path, *archives, json.dumps(item["ref"]), sep="\t")


def status(store, pending, limit, after):
    rows = outstanding(store, pending)
    if limit is None:
        report_boundaries(store, "PROCESSED")
        for row in rows:
            print_detail(store, *row)
        return

    priority = {"BLOCKED": 0, "UNCONFIRMED": 1, "OUTGOING": 2, "QUEUED": 3, "PENDING": 4}
    page = sorted(rows, key=lambda row: (priority[row[0]], row[1]))
    # Bind the offset to the actual listing, including changed references and
    # confirmations, without storing a second copy of the inbox between calls.
    def cursor(offset):
        context = [store.exchange_id, store.who, store.cfg["participants"], page, offset]
        return f"{offset}-{digest(encode(context))}"

    start = 0
    if after is not None:
        error = "Invalid or stale cursor. Restart the listing without --after."
        require(re.fullmatch(r"[1-9][0-9]{0,18}-[a-f0-9]{64}", after), error)
        start = int(after.split("-")[0])
        require(start < len(page) and cursor(start) == after, error)
    print("LOCAL", len(page), sep="\t")
    for row in page[start:start+limit]:
        print_detail(store, *row)
    if start + limit < len(page):
        print("NEXT", cursor(start + limit), sep="\t")
