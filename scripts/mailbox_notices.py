"""Correlate a bounded, local record of wake-ups with verified owner checks."""

from datetime import datetime, timezone
import json
import os
import re
import sys

from mailbox_store import atomic, digest, encode, require, safe


LIMIT = 4
ROUTES = ("queue", "active", "claude")
UNAVAILABLE = (OSError, ValueError, RuntimeError, TypeError, KeyError, RecursionError)


def new_guard(directory, generation):
    """A watcher submits serially, but clients may check in any order."""
    try:
        rows = _read(directory / "notice-sent.json", generation)
    except UNAVAILABLE:
        rows = []
    number = rows[0]["number"] % 0xffffffff + 1 if rows else 1
    return generation + f".{number:08x}" + os.urandom(4).hex()


def split_guard(guard):
    generation, sep, token = guard.partition(".")
    require(not sep or (re.fullmatch(r"[a-f0-9]{16}", token) and int(token[:8], 16)),
            "Invalid notice. Check watcher ownership.")
    return generation, token


def _read(path, generation):
    try:
        with safe(path).open("rb") as source:
            data = source.read(2049)
    except FileNotFoundError:
        return []
    require(len(data) <= 2048, "Unexpected notice record size")
    record = json.loads(data)
    if not isinstance(record, dict) or record.get("generation") != generation:
        return []
    rows = record["rows"]
    # A check may return before its submission is recorded. Keep the four
    # visible results intact while that single submission is in flight.
    limit = LIMIT if path.name == "notice-sent.json" else LIMIT + 1
    require(isinstance(rows, list) and len(rows) <= limit, "Unexpected notice history")
    for row in rows:
        require(isinstance(row, dict) and re.fullmatch(r"[a-f0-9]{12}", row["id"])
                and type(row["number"]) is int and 0 < row["number"] < 2**32
                and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z", row["at"]),
                "Unexpected notice record")
        require(row.get("route") in ROUTES if path.name == "notice-sent.json"
                else type(row["new"]) is int and row["new"] >= 0, "Invalid notice event")
    return rows


def remember(directory, guard, *, route=None, arrivals=None):
    """Keep independent single-writer lists because intake may beat adapter acceptance."""
    try:
        generation, token = split_guard(guard)
        if not token:
            return
        path = directory / ("notice-sent.json" if route else "notice-checked.json")
        rows = _read(path, generation)
        key = digest(token.encode())[:12]
        if any(row["id"] == key for row in rows):
            return
        now = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        event = dict(route=route) if route else dict(new=arrivals)
        rows.append(dict(id=key, number=int(token[:8], 16), at=now, **event))
        rows.sort(key=lambda row: row["number"], reverse=True)
        limit = LIMIT if route else LIMIT + 1
        if len(rows) <= limit or rows[-1]["id"] != key:
            atomic(path, encode(dict(generation=generation, rows=rows[:limit])))
    except UNAVAILABLE:
        # A diagnostic write must never turn a delivered notice into a retry.
        print("WAKE_EVIDENCE\tUnavailable. Do not retry delivery.", file=sys.stderr)


def history(directory, generation):
    try:
        issued = _read(directory / "notice-sent.json", generation)
        if not issued:
            return []
        returned = {row["id"]: row for row in _read(directory / "notice-checked.json", generation)}
    except UNAVAILABLE:
        print("WAKE_EVIDENCE\tUnavailable. Check local records.", file=sys.stderr)
        return []
    results = []
    for row in issued:
        event = dict(id=row["id"], route=row["route"], submittedAt=row["at"], stage="submitted")
        match = returned.get(row["id"])
        if match:
            event.update(checkedAt=match["at"], new=match["new"], stage="verified" if match["new"] else "empty")
        results.append(event)
    return results
