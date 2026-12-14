"""Parse the shared LF-delimited index and reconcile inbound deliveries."""

from datetime import datetime
import json
import re

from mailbox_store import digest, read, require, safe, verified_prefix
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


def inspect_entry(store, offset, line):
    key = entry_id(line) or f"offset:{offset}"
    previous = store.incoming.get(key) or store.done.get(("incoming", key))
    item = {"entrySha256": digest(line), "files": {}, "subject": "", "ref": "", "status": "pending"}
    result = "NEW"
    try:
        subject, names = parse(line, store.peer)
        item["subject"] = subject
    except ValueError as exc:
        result = "BLOCKED" if isinstance(exc, UnsafeLink) else "MALFORMED"
        item.update(status="blocked", ref=str(exc))
    else:
        errors = []
        for name in names:
            try:
                path = safe(store.inbox.parent / name)
                if name != names[0] and not path.exists():
                    checksum, ref = archived(store, key, name)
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
            return result, key, item["subject"], store.inbox.parent / (key + ".md"), json.dumps(item["archives"])
        return (result, key, item["subject"], store.inbox.parent / (key + ".md"))
    return result, key, json.dumps(item["ref"])


def take(store):
    data = read(store.inbox)
    start = verified_prefix(store.state["intake"], data)
    prefix = complete(data)
    if len(prefix) > start:
        rows = [inspect_entry(store, offset, line) for offset, line in lines(prefix, start)]
        store.state["intake"] = {"through": len(prefix), "sha256": digest(prefix)}
        store.save()
        for row in rows:
            if row:
                print(*row, sep="\t")
    print("THROUGH", len(prefix), sep="\t")
    return len(prefix) != start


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


def status(store):
    print("PROCESSED", store.state["intake"]["through"], sep="\t")
    for key, item in store.incoming.items():
        path = "" if key.startswith("offset:") else store.inbox.parent / (key + ".md")
        archives = [json.dumps(item["archives"])] if "archives" in item else []
        print(item["status"].upper(), key, item["subject"], path, *archives, json.dumps(item["ref"]), sep="\t")
