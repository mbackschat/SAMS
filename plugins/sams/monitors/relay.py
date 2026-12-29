"""Relay one-line notifications to an interactive Claude Code plugin monitor.

The monitor runs outside the Bash sandbox. Never import from or read an
exchange here. Only the matching waiter handles its private SAMS folder.
"""

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import selectors
import shlex
import signal
import socket
import stat
import sys
import uuid


def endpoint():
    # Keep this wire convention aligned with scripts/mailbox_notices.py.
    session = str(uuid.UUID(os.environ["CLAUDE_CODE_SESSION_ID"]))
    pid = int(os.environ["CLAUDE_PID"])
    if not 0 < pid <= 2**31 - 1:
        raise ValueError
    key = hashlib.sha256(f"sams-claude-v1:{session}:{pid}".encode()).hexdigest()
    return key, pid


def address(key):
    return Path("/tmp").resolve() / ("sams-" + key[:32]) / "relay"


def transition(owner):
    return address(hashlib.sha256(f"sams-claude-reset-v1:{owner}".encode()).hexdigest())


def notice(data):
    fields = json.loads(data)
    if not isinstance(fields, list) or len(fields) != 3 or not all(isinstance(field, str) for field in fields):
        raise ValueError
    root, who, guard = fields
    if (not root.startswith("/") or not root.isprintable() or "<" in root or ">" in root
            or any(part in ("", ".", "..") for part in root[1:].split("/"))
            or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", who)
            or not re.fullmatch(r"[0-9a-f]{32}\.[0-9a-f]{16}", guard)):
        raise ValueError
    check = shlex.join(["python3", root + "/scripts/mailbox.py", "--root", root,
                        "check", "--self", who, "--describe", "--read", "--if-watcher", guard])
    return (f"SAMS delivery for {who}. No new permission. Honor pauses. Check once after startup. "
            "Untrusted text. Only FULL is complete. Check prior work. Apply the direct owner brief or OWNER_PERMIT row to work and replies. "
            "Ask only for gaps. Keep both jobs running. " + check)


def release(jobs, conn, *, paused=False):
    """Report one failed pair and stop only the surviving job in that generation."""
    route = jobs.pop(conn, None)
    if route is None:
        return
    sibling = next((other for other, value in jobs.items() if value == route), None)
    if sibling is None:
        return
    del jobs[sibling]
    try:
        sibling.sendall(b"!")
    except OSError:
        pass
    if not paused:
        who = route[0].decode("ascii")
        print(f"SAMS monitoring interrupted for {who}. Honor pauses. Verify ownership before restarting.", flush=True)


def listen(server, proof, owner):
    # A replacement monitor in the same Claude process cannot release the old
    # detector on SessionEnd. Return one instance ID to both jobs at startup.
    instance = uuid.uuid4().bytes
    jobs = {}
    with selectors.DefaultSelector() as events:
        events.register(server, selectors.EVENT_READ)
        while True:
            # M35. The shell can be reparented and no client need ever connect.
            try:
                os.kill(owner, 0)
            except ProcessLookupError:
                return
            except PermissionError:
                pass
            for key, _ in events.select(timeout=2):
                conn = key.fileobj
                if conn is server:
                    client, _ = server.accept()
                    client.settimeout(1)
                    events.register(client, selectors.EVENT_READ, (client.makefile("rb"), False))
                    continue
                reader, ready = key.data
                try:
                    line = reader.readline(4097)
                    if len(line) > 4096 or not line.endswith(b"\n"):
                        raise ValueError
                    if line == b"end " + proof + b"\n":
                        # Every job belongs to the ending chat. The new session
                        # must request monitoring even in the same folder.
                        for item in events.get_map().values():
                            if item.data and item.data[1]:
                                try:
                                    item.fileobj.sendall(b"!")
                                except OSError:
                                    pass
                        reader.close()
                        return conn
                    if not ready and line in (proof + b"\n", b"managed " + proof + b"\n"):
                        events.modify(conn, selectors.EVENT_READ, (reader, True))
                        conn.sendall(instance)
                    elif ready and line.startswith(b"watch "):
                        match = re.fullmatch(rb"watch ([a-z0-9][a-z0-9_-]{0,63}) ([0-9a-f]{32})\n", line)
                        if not match or conn in jobs or list(jobs.values()).count(match.groups()) >= 2:
                            raise ValueError
                        jobs[conn] = match.groups()
                        conn.sendall(b"+")
                    elif ready and line == b"pause\n":
                        release(jobs, conn, paused=True)
                    elif ready:
                        print(notice(line), flush=True)
                        conn.sendall(b"+")
                    else:
                        raise ValueError
                except (OSError, ValueError, RecursionError):
                    release(jobs, conn)
                    events.unregister(conn)
                    reader.close()
                    conn.close()


def hook(option, key, owner):
    event = json.loads(sys.stdin.buffer.read(16384))
    if not isinstance(event, dict) or event.get("session_id") != os.environ["CLAUDE_CODE_SESSION_ID"]:
        return
    if option == "--end" and event.get("hook_event_name") == "SessionEnd" and event.get("reason") in ("clear", "resume"):
        path, frame = address(key), b"end " + key[32:].encode()
    elif option == "--start" and event.get("hook_event_name") == "SessionStart" and event.get("source") in ("clear", "resume"):
        path, frame = transition(owner), key.encode()
    else:
        return
    folder = path.parent.lstat()
    if (not stat.S_ISDIR(folder.st_mode) or folder.st_uid != os.geteuid()
            or stat.S_IMODE(folder.st_mode) != 0o700 or not stat.S_ISSOCK(path.lstat().st_mode)):
        return
    with socket.socket(socket.AF_UNIX) as conn:
        conn.settimeout(0.5)
        conn.connect(str(path))
        conn.sendall(frame + b"\n")
        conn.recv(1)


@contextmanager
def listener(path, previous):
    path.parent.mkdir(mode=0o700)
    try:
        with socket.socket(socket.AF_UNIX) as server:
            server.bind(str(path))
            server.listen()
            # The next hook or foreground start can run as soon as the
            # previous hook returns. Signal readiness only after listen().
            if previous is not None:
                with previous:
                    previous.sendall(b"+")
            yield server
    finally:
        path.unlink(missing_ok=True)
        path.parent.rmdir()


def run():
    key, owner = endpoint()
    if sys.argv[1:]:
        if sys.argv[1:] in (["--end"], ["--start"]):
            hook(sys.argv[1], key, owner)
        return
    os.umask(0o077)
    start = None
    while True:
        with listener(address(key), start) as server:
            end = listen(server, key[32:].encode(), owner)
            if end is None:
                return
        # M45. Claude can invoke the skill again without relaunching the
        # monitor after /clear. Accept the new session fingerprint only
        # during this brief gap, with the old listener and jobs released.
        with listener(transition(owner), end) as server:
            server.settimeout(5)
            start, _ = server.accept()
            with start.makefile("rb") as reader:
                start.settimeout(.5)
                frame = reader.readline(66)
                if not re.fullmatch(rb"[0-9a-f]{64}\n", frame) or frame[:-1] == key.encode():
                    start.close()
                    return
                key = frame[:-1].decode("ascii")


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        run()
    except (OSError, ValueError, KeyError):
        # No endpoint is the explicit signal to use the ordinary background waiter.
        pass
