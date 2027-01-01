"""Validate explicit processing decisions and commit them under one participant lock."""

import json
import sys

from mailbox_entries import ID
from mailbox_store import read, require, verified_prefix


MAX_ROWS = 100
MAX_BYTES = 65536
STATUSES = ("pending", "blocked", "completed")


def _object(pairs):
    fields = {}
    for key, value in pairs:
        require(key in ("id", "status", "note"), f"unexpected field {ascii(key[:40])}. Use id, status and optional note")
        require(key not in fields, f"duplicate field {key}")
        fields[key] = value
    return fields


def _parse_row(raw):
    try:
        fields = json.loads(raw.decode("utf-8"), object_pairs_hook=_object)
    except UnicodeDecodeError as exc:
        raise ValueError(f"expected UTF-8 at byte {exc.start + 1}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"expected one JSON object at column {exc.colno}") from exc
    except RecursionError as exc:
        raise ValueError("expected a flat JSON object") from exc
    require(isinstance(fields, dict), "expected a JSON object with id, status and optional note")
    return fields.get("id"), fields.get("status"), fields.get("note", "")


def selection(args, source):
    """Bound and parse the entire stream before acquiring the writer lock."""
    if args.ids:
        rows, label = args.ids, "--id position"
    elif args.batch:
        rows, label = [row.encode("utf-8") for row in args.batch], "argument"
        require(sum(map(len, rows)) <= MAX_BYTES, f"Batch exceeds {MAX_BYTES} bytes")
    else:
        if source is None:
            source = sys.stdin.buffer
        require(not source.isatty(), "Supply --batch with JSON Lines on stdin. See mark --help")
        data = source.read(MAX_BYTES + 1)
        require(data, "Empty batch. Supply JSON Lines on stdin. See mark --help")
        require(len(data) <= MAX_BYTES, f"Batch exceeds {MAX_BYTES} bytes")
        rows, label = data.removesuffix(b"\n").split(b"\n"), "line"
    require(len(rows) <= MAX_ROWS, f"Select at most {MAX_ROWS} messages")
    decisions = {}
    for number, row in enumerate(rows, 1):
        where = f"{label} {number}"
        try:
            key, status, note = (row, args.status, args.note) if args.ids else _parse_row(row)
            require(isinstance(key, str) and ID.fullmatch(key), "id must be a full message ID from check or status")
            require(key not in decisions, "duplicate id")
            require(status in STATUSES, "status must be pending, blocked or completed")
            require(isinstance(note, str), "note must be text")
            try:
                note.encode("utf-8")
            except UnicodeEncodeError as exc:
                raise ValueError("note must be valid UTF-8 text") from exc
            decisions[key] = (where, status, note)
        except ValueError as exc:
            raise ValueError(f"Batch {where}: {exc}. Nothing marked.") from exc
    return decisions


def apply(store, decisions):
    """Accept new decisions on pending deliveries and identical retries only."""
    from mailbox_audit import inspect_payload

    checked = set()
    boundaries = store.boundaries(store.state)
    active, completed = {}, {}
    settled = None
    for key, (where, status, note) in decisions.items():
        label = f"{where} ({key if len(key) <= 180 else key[:177] + '...'})"
        try:
            prior = store.done.get(("incoming", key))
            current = store.incoming.get(key)
            item = current or prior
            require(item, "unknown id. Use an incoming ID from check or status")
            require(not (prior and current), "reopened message. Review separately")
            require(not (item.get("finalReply") or item.get("completeOnImport")),
                    "final reply reserved. Reconcile it first")
            same = (item["status"], item["ref"]) == (status, note)
            if item["status"] != "pending":
                require(same, f"already {item['status']}. Review separately")
                settled = settled or label
            sender = store.sender(item)
            path = store.inbox(sender)
            if sender not in checked:
                require(sender in boundaries, "missing intake. Run doctor --audit")
                verified_prefix(boundaries[sender], read(path))
                checked.add(sender)
            require(item["files"].get(key + ".md"), "missing message evidence. Run doctor --audit")
            inspect_payload(store, sender, key, path.parent, item["files"])
            if not same:
                changes = completed if status == "completed" else active
                changes[key] = dict(item, status=status, ref=note)
        except (ValueError, OSError) as exc:
            raise ValueError(f"Batch {label}: {str(exc).rstrip('.')}. Nothing marked.") from exc
    if not (active or completed):
        return False
    # A recovered transaction already includes every decision. A partial match is stale.
    require(not settled, f"Batch {settled}: no longer pending. Review separately. Nothing marked.")
    store.incoming.update(active)
    try:
        if completed:
            store.settle_many("incoming", completed)
        else:
            store.save()
    except (OSError, ValueError):
        print("Batch save unconfirmed. Reconcile by ID before retrying identical decisions.", file=sys.stderr)
        raise
    return True
