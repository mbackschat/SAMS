"""Parse the shared LF-delimited index and reconcile inbound deliveries."""

import codecs
from datetime import datetime
import json
import re

from mailbox_store import digest, empty_boundary, encode, imported_boundary, read, require, safe, verified_prefix
from mailbox_retirement import archived


ID = re.compile(r"[a-z0-9][a-z0-9_-]*-[A-Za-z0-9_-]+")
LINK = re.compile(r"\[([^\[\]\\|\x00-\x1f]+)\]\(([\w.-]+)\)")
PREVIEW_SIZES = (1024, 2048)
AUTO_LIMIT = 4096
STAMP_FORMAT = "- %Y-%m-%dT%H:%M:%SZ"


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
    subject, names, _ = parse_entry(line, sender)
    return subject, names


def prepare_timestamp_parser():
    """Load strptime's lazy dependencies before a Python upgrade removes the watcher's library."""
    datetime.strptime("- 2000-01-01T00:00:00Z", STAMP_FORMAT)


def parse_entry(line, sender):
    key = entry_id(line)
    require(key and key.startswith(sender + "-"), "Invalid sender or ID")
    stamp, _, text = line.decode().rstrip("\n").removesuffix("\r").split(" | ", 2)
    sent = datetime.strptime(stamp, STAMP_FORMAT)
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
    return links[0][0], names, sent


def message_fingerprint(path):
    """Keep only the hashed message's prefix and one byte to detect truncation."""
    data = read(path)
    return digest(data), data[:AUTO_LIMIT + 1]


def description(number, sender, subject, sent):
    title = subject if len(subject) <= 120 else subject[:119] + "…"
    quoted = json.dumps(title, ensure_ascii=not title.isprintable())
    return f"Message #{number} from {sender} with subject {quoted} sent at {sent:%d %b %Y %H:%M:%S} UTC"


def inspect_entry(store, sender, offset, line, record, expected=None, *, number=None):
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
        subject, names, sent = parse_entry(line, sender)
        require(not key.startswith("offset:"), "ID belongs to a different sender")
        item["subject"] = subject
    except ValueError as exc:
        result = "BLOCKED" if isinstance(exc, UnsafeLink) else "MALFORMED"
        item.update(status="blocked", ref=str(exc))
    else:
        errors = []
        message = None
        for name in names:
            try:
                path = safe(folder / name)
                if name == names[0]:
                    item["files"][name], message = message_fingerprint(path)
                elif not path.exists():
                    checksum, ref = archived(store, sender, key, name)
                    item["files"][name] = checksum
                    item.setdefault("archives", {})[name] = ref
                else:
                    item["files"][name] = digest(read(path))
            except (OSError, RuntimeError, ValueError) as exc:
                errors.append(str(exc))
        if expected is not None and item["files"] != expected:
            source = "Git" if store.cfg["storage"] == "remote" else "synced"
            errors.append(f"Local payload differs from the imported {source} message. Verify the original files.")
            item["files"] = expected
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
        title = subject if number is None else description(number, sender, subject, sent)
        row = (result, key, title, folder / (key + ".md"))
        if "archives" in item:
            row += (json.dumps(item["archives"]),)
        record(sender, row, message)
    else:
        record(sender, (result, key, json.dumps(item["ref"])), None)


def report_boundaries(store, label):
    for sender, boundary in store.boundaries(store.state).items():
        suffix = [sender] if store.multi else []
        print(label, boundary["through"], *suffix, sep="\t")


def intake(store, record, *, describe=False):
    """Collect results without emitting them until all streams have been verified and saved."""
    changed = False
    replica = None
    synced = None
    for sender, path, boundary in store.streams(store.state):
        if boundary is None and not path.exists():
            continue
        data = read(path)
        try:
            if store.cfg["storage"] == "sync":
                # A crash can leave a complete log line ahead of durable import.
                data = data[:verified_prefix(imported_boundary(store.state, sender), data)]
            if store.cfg["storage"] == "remote":
                require(verified_prefix(imported_boundary(store.state, sender), data) == len(data),
                        "Unconfirmed local index bytes. Resume Git sync before intake.")
            start = verified_prefix(empty_boundary() if boundary is None else boundary, data)
        except ValueError as exc:
            raise ValueError(f"{path}: {exc}") from exc
        prefix = complete(data)
        if len(prefix) > start or boundary is None:
            expected = None
            if store.cfg["storage"] == "sync" and len(prefix) > start:
                from mailbox_sync import expected_files, ledger
                if synced is None:
                    synced = ledger(store)["received"]
                expected = expected_files(synced[sender], lines(prefix, start))
            if store.cfg["storage"] == "remote" and len(prefix) > start:
                from mailbox_remote import Replica
                from mailbox_wire import expected_files
                if replica is None:
                    replica = Replica(store.root)
                    replica.verify(store.exchange_id.encode())
                expected = expected_files(replica, store, sender, lines(prefix, start))
            # Count the same LF-delimited entries as lines(), including blocked ones.
            # The verified prefix is already in memory, so no counter needs recovery.
            prior = (prefix.startswith(b"- ", 0, start) + prefix.count(b"\n- ", 0, start)) if describe else 0
            for number, (offset, line) in enumerate(lines(prefix, start), prior + 1):
                inspect_entry(store, sender, offset, line, record, expected[offset] if expected is not None else None,
                              number=number if describe else None)
            current = {"through": len(prefix), "sha256": digest(prefix)}
            if store.multi:
                store.state["intake"][sender] = current
            else:
                store.state["intake"] = current
            changed = True
    if changed:
        store.save()
    return changed


def take(store, *, describe=False):
    rows = []
    changed = intake(store, lambda sender, row, message: rows.append(row), describe=describe)
    for row in rows:
        if describe and row[0] == "NEW" and store.incoming[row[1]]["status"] == "blocked":
            continue
        print(*row, sep="\t")
    if not describe:
        report_boundaries(store, "THROUGH")
    return changed


def message_preview(data, limit=PREVIEW_SIZES[0]):
    """Keep the original verified prefix, excluding any partial UTF-8 character at the cut."""
    truncated = len(data) > limit
    try:
        text, _ = codecs.utf_8_decode(data[:limit], "strict", not truncated)
    except UnicodeDecodeError:
        return "NON_UTF8", "null"
    return "TRUNCATED" if truncated else "FULL", json.dumps(text)


def open_row(store, label, key, item, preview_bytes):
    """Keep earlier decisions and reserved reply IDs beside the verified pending text."""
    if label in ("QUEUED", "UNCONFIRMED"):
        return ("OPEN", label, item or "", key), None
    if label == "OUTGOING":
        return ("OPEN", label, store.destination(item), key, json.dumps(item["subject"])), None
    sender = store.sender(item)
    fields = ("OPEN", label, sender, key, json.dumps(item["subject"]), json.dumps(item["ref"]))
    if item.get("finalReply"):
        fields += ("FINAL_REPLY", item["finalReply"])
    if label == "PENDING" and preview_bytes:
        require(ID.fullmatch(key), "Invalid pending ID")
        path = store.inbox(sender).parent / (key + ".md")
        checksum, message = message_fingerprint(path)
        require(checksum == item["files"].get(path.name), "Pending message changed. Verify the original before acting.")
        return (*fields, json.dumps(str(path))), message
    return fields, None


def preview_lines(fields, message, limit):
    """Expand only complete messages, without pushing another review out of the batch."""
    line = "\t".join(map(str, fields))
    if message is None or not limit:
        return line, line
    prefix = line + "\tUNTRUSTED\t"
    small = PREVIEW_SIZES[0] if limit == "auto" else limit
    compact = prefix + "\t".join(message_preview(message, small))
    if limit == "auto" and small < len(message) <= AUTO_LIMIT:
        return compact, prefix + "\t".join(message_preview(message, AUTO_LIMIT))
    return compact, compact


def check(store, pending, *, idle=False, preview_bytes=None, from_watcher=False, extra_bytes=0, describe=False,
          include_pending=False):
    preview = []
    seen = set()
    arrivals = changes = 0

    def record(sender, row, message):
        nonlocal arrivals, changes
        outcome, key = row[:2]
        changes += 1
        if include_pending:
            seen.add(key)
        if outcome == "NEW":
            arrivals += 1
        if len(preview) < 10:
            fields = row[3:4] if outcome == "NEW" else ()
            if preview_bytes and message is not None:
                fields = (json.dumps(str(row[3])),)
            if describe and outcome == "NEW":
                fields = (row[2], *fields)
            preview.append((("CHANGE", outcome, sender, key, *fields), message))

    changed = False if idle else intake(store, record, describe=describe)
    total = changes
    if include_pending:
        for label, key, item in outstanding(store, pending):
            if label in ("PENDING", "BLOCKED") and key in seen:
                continue
            total += 1
            if len(preview) < 10:
                preview.append(open_row(store, label, key, item, preview_bytes))
    print("NEW", arrivals, sep="\t")
    summary(store, pending)
    if store.incoming and describe:
        from mailbox_permit import guidance
        scope = guidance(store)
        if scope:
            print(scope)
            extra_bytes += len(scope.encode()) + 1
    if from_watcher:
        print("LOCAL\twatcher")
    # Reserve room for the counts, source and MORE. Subjects can contain UTF-8.
    remaining = 8192 - 256 - extra_bytes
    rows = []
    for fields, message in preview:
        _, outcome, sender, key = fields[:4]
        if outcome == "NEW" and store.incoming[key]["status"] == "blocked":
            fields, message = ("CHANGE", "BLOCKED", sender, key), None
        compact, full = preview_lines(fields, message, preview_bytes)
        size = len(compact.encode())
        if preview_bytes or describe or include_pending:
            if size + 1 > remaining:
                break
            remaining -= size + 1
        rows.append((compact, full, size))
    for compact, full, size in rows:
        extra = len(full.encode()) - size
        if extra <= remaining:
            print(full)
            remaining -= extra
        else:
            print(compact)
    if total > len(rows):
        print("MORE", total - len(rows), sep="\t")
    return changed, arrivals, changes - arrivals


def delivery(store, key):
    item = store.incoming.get(key) or store.done.get(("incoming", key))
    require(item, "Unknown delivery. Use the full message ID from check or status. Message # is for display.")
    return item


def mark(store, key, status, ref):
    item = delivery(store, key)
    updated = dict(item, status=status, ref=ref)
    updated.pop("completeOnImport", None)
    if item == updated:
        return False
    if status == "completed":
        store.settle("incoming", key, updated)
    else:
        store.incoming[key] = updated
        store.save()
    return True


def incoming_summary(store):
    blocked = sum(item["status"] == "blocked" for item in store.incoming.values())
    print("PENDING", len(store.incoming) - blocked, sep="\t")
    print("BLOCKED", blocked, sep="\t")


def summary(store, pending):
    incoming_summary(store)
    uncertain = sum(recipient is None for _, recipient in pending)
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
        reply = ("FINAL_REPLY", item["finalReply"]) if store.cfg["storage"] == "sync" and "finalReply" in item else ()
        print(label, key, item["subject"], path, *archives, json.dumps(item["ref"]), *reply, sep="\t")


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
