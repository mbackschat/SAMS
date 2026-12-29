"""Correlate a bounded, local record of wake-ups with verified owner checks."""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import socket
import stat
import sys
import uuid

from mailbox_store import atomic, digest, encode, require, safe


LIMIT = 4
MAX_SEQUENCE = 0xffffffff
ROUTES = ("queue", "active", "claude")
UNAVAILABLE = (OSError, ValueError, RuntimeError, TypeError, KeyError, RecursionError)


def new_guard(directory, generation):
    """A watcher submits serially, but clients may check in any order."""
    try:
        rows = _read(directory / "notice-sent.json", generation)
    except UNAVAILABLE:
        rows = []
    number = rows[0]["number"] % MAX_SEQUENCE + 1 if rows else 1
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
                and type(row["number"]) is int and 0 < row["number"] <= MAX_SEQUENCE
                and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z", row["at"]),
                "Unexpected notice record")
        if path.name == "notice-sent.json":
            require(row.get("route") in ROUTES, "Invalid notice route")
            if "resume" in row:
                require(row["resume"] == "unconfirmed" and row["route"] == "queue", "Invalid resume result")
            if "queueOnlyReason" in row:
                from codex_client import CLIENT_ISSUES
                require(row["queueOnlyReason"] in (*CLIENT_ISSUES, "daemon-unavailable", "steer-rejected")
                        and row["route"] == "queue", "Invalid client result")
            if "activeTurn" in row:
                require(row["activeTurn"] is True and "queueOnlyReason" not in row
                        and row["route"] == "queue", "Invalid turn lookup")
        else:
            require(all(type(n) is int and n >= 0 for n in (row["new"], row.get("blocked", 0))),
                    "Invalid notice result")
    return rows


def remember(directory, guard, *, route=None, arrivals=None, blocked=0, resume_unconfirmed=False, reason=None):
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
        event = dict(route=route) if route else dict(new=arrivals, blocked=blocked)
        if resume_unconfirmed:
            event["resume"] = "unconfirmed"
        if route == "queue" and reason:
            if reason.startswith("websockets-"):
                event["queueOnlyReason"] = reason
            elif reason.startswith("preflight-"):
                event["queueOnlyReason"] = "daemon-unavailable"
            elif reason.startswith("steer-rejected:"):
                event["queueOnlyReason"] = "steer-rejected"
            elif reason == "no-turn" or reason.startswith("turn-"):
                event["activeTurn"] = True
        number = int(token[:8], 16)
        rows.insert(0, dict(id=key, number=number, at=now, **event))
        if not route:
            # Submissions are serial. Checks may arrive on either side of
            # rollover, so order the short window relative to this return.
            origin = number - MAX_SEQUENCE // 2
            rows.sort(key=lambda row: (row["number"] - origin) % MAX_SEQUENCE, reverse=True)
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
        if "resume" in row:
            event["resume"] = row["resume"]
        if "queueOnlyReason" in row:
            event["queueOnlyReason"] = row["queueOnlyReason"]
        if row.get("activeTurn"):
            event["activeTurn"] = True
        match = returned.get(row["id"])
        if match:
            event.update(checkedAt=match["at"], new=match["new"], stage="verified" if match["new"] else "empty")
            if match.get("blocked"):
                event.update(stage="blocked", blocked=match["blocked"])
        results.append(event)
    return results


def claude_key():
    """Derive a per-process session address and proof as in plugins/sams/monitors/relay.py."""
    try:
        session = str(uuid.UUID(os.environ["CLAUDE_CODE_SESSION_ID"]))
        pid = int(os.environ["CLAUDE_PID"])
        if pid > 0:
            return digest(f"sams-claude-v1:{session}:{pid}".encode())
    except (ValueError, KeyError):
        pass
    return None


def claude_process():
    key = claude_key()
    return key[:32] if key else None


def claude_relay(*, managed=False):
    """Return a connected socket and monitor instance ID before accepting notices."""
    key = claude_key()
    if not key:
        return None
    channel = None
    try:
        endpoint = Path("/tmp").resolve() / ("sams-" + key[:32]) / "relay"
        parent = endpoint.parent.lstat()
        if (stat.S_ISDIR(parent.st_mode) and parent.st_uid == os.geteuid()
                and stat.S_IMODE(parent.st_mode) == 0o700 and stat.S_ISSOCK(endpoint.lstat().st_mode)):
            channel = socket.socket(socket.AF_UNIX)
            channel.settimeout(2)
            channel.connect(str(endpoint))
            # An older plugin rejects this probe before either job is detached.
            channel.sendall((b"managed " if managed else b"") + key[32:].encode() + b"\n")
            instance = b""
            while len(instance) < 16:
                data = channel.recv(16 - len(instance))
                if not data:
                    break
                instance += data
            if len(instance) == 16:
                return channel, instance.hex()
    except OSError:
        pass
    if channel:
        channel.close()
    return None


def manage_claude(channel, who, generation):
    channel.sendall(f"watch {who} {generation}\n".encode("ascii"))
    require(channel.recv(1) == b"+", "Could not register managed monitoring with the Claude plugin.")


def relay_path(store):
    root = str(store.root)
    return (root.isprintable() and "<" not in root and ">" not in root
            and len(encode([root, store.who, "0" * 49])) <= 4096)


class SessionEnded(Exception):
    """The authenticated relay explicitly acknowledged a switch of sessions."""


def submit_claude(channel, store, generation):
    guard = new_guard(store.directory, generation)
    data = encode([str(store.root), store.who, guard])
    require(len(data) <= 4096, "Path too long for plugin notice. Use --claude-wait.")
    try:
        channel.sendall(data)
        response = channel.recv(1)
        if response == b"!":
            raise SessionEnded
        if response == b"+":
            remember(store.directory, guard, route="claude")
            return
    except OSError:
        pass
    raise RuntimeError("Claude relay outcome uncertain. Check intake before restarting WAIT.")
