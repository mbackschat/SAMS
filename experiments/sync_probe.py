"""Measure a synthetic round trip between two desktop sync replicas."""

import argparse
import base64
import errno
import json
import os
from pathlib import Path
import re
import secrets
import stat
import sys
import tempfile
import time


def record(step, token):
    # The second transfer in each direction includes a known 64 KiB binary fixture.
    value = {"step": step, "trial": token}
    if step in ("sample", "reply"):
        value["data"] = base64.b64encode(bytes(range(256)) * 256).decode("ascii")
    return (json.dumps(value, sort_keys=True) + "\n").encode("ascii")


def check_folder(folder):
    if not stat.S_ISDIR(folder.lstat().st_mode) or folder.resolve(strict=True) != folder:
        raise ValueError("unexpected trial directory or link")


def inspect_record(path, expected):
    try:
        info = path.lstat()
    except FileNotFoundError:
        if any(path.with_name(path.name + suffix).exists() for suffix in (".ownCloud", ".owncloud")):
            return "placeholder"
        return "missing"
    if not stat.S_ISREG(info.st_mode) or path.resolve(strict=True) != path:
        raise ValueError("unexpected trial file or link")
    operation = "open"
    try:
        with path.open("rb") as data:
            operation = "read"
            contents = data.read(len(expected) + 1)
            operation = "close"
        return "verified" if contents == expected else "mismatch"
    except OSError as error:
        # Darwin sys/stat.h SF_DATALESS is absent in older Python versions.
        dataless = sys.platform == "darwin" and info.st_flags & getattr(stat, "SF_DATALESS", 0x40000000)
        detail = ", dataless" if dataless else ""
        return f"file {operation} unavailable (errno {error.errno}{detail})"


def move_exclusive(source, dest):
    """Expose a complete file in one operation without replacing a competing publication."""
    if os.name == "nt":
        # Python os.rename on Windows always refuses an existing destination.
        os.rename(source, dest)
        return
    import ctypes
    libc = ctypes.CDLL(None, use_errno=True)
    src, dst = os.fsencode(source), os.fsencode(dest)
    if sys.platform == "darwin" and hasattr(libc, "renamex_np"):
        # Darwin sys/stdio.h defines RENAME_EXCL as 0x4.
        result = libc.renamex_np(src, dst, 4)
    elif sys.platform == "linux" and hasattr(libc, "renameat2"):
        # Linux renameat2(2) with AT_FDCWD and RENAME_NOREPLACE.
        result = libc.renameat2(-100, src, -100, dst, 1)
    else:
        raise OSError(errno.ENOTSUP, "exclusive rename unavailable")
    if result:
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code))


def staging_root(parent):
    scratch = Path(tempfile.gettempdir()).resolve(strict=True)
    if scratch == parent or parent in scratch.parents:
        raise ValueError("choose a private temporary directory outside the synced folder")
    if parent.stat().st_dev != scratch.stat().st_dev:
        raise OSError(errno.EXDEV, "staging and sync directories are on different filesystems")
    return scratch


def prepare(path, data):
    with path.open("xb") as target:
        target.write(data)
        target.flush()
        os.fsync(target.fileno())


def publish(folder, step, staging):
    check_folder(folder)
    name = step + ".json"
    move_exclusive(staging / name, folder / name)
    print("WROTE", step, flush=True)


def wait_for(folder, step, token, timeout):
    expected = record(step, token)
    deadline = time.monotonic() + timeout
    previous = None
    while True:
        operation = "folder metadata"
        try:
            check_folder(folder)
            operation = "file metadata"
            reason = inspect_record(folder / (step + ".json"), expected)
        except FileNotFoundError:
            reason = "missing"
        except OSError as error:
            reason = f"{operation} unavailable (errno {error.errno})"
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            detail = "late" if reason == "verified" else reason
            raise TimeoutError(f"{step} {detail}")
        if reason == "verified":
            return
        if reason != previous and (reason != "missing" or timeout - remaining >= 30):
            if reason == "missing":
                advice = "Check sender upload in the provider web view."
            elif "unavailable" in reason:
                advice = "Check the receiving app's access and local file availability."
            else:
                advice = "Check local availability."
            print("WAIT", step, reason, advice, file=sys.stderr, flush=True)
            previous = reason
        time.sleep(min(0.25, remaining))


def run(args):
    parent = args.parent.expanduser().resolve(strict=True)
    if not parent.is_dir():
        raise ValueError("choose an existing sync directory")
    with tempfile.TemporaryDirectory(dir=staging_root(parent), prefix="sams-stage-") as tmp:
        staging = Path(tmp)
        if args.action == "preflight":
            prepare(staging / "test", b"SAMS")
            move_exclusive(staging / "test", staging / "moved")
            with tempfile.TemporaryFile(dir=parent) as handle:
                handle.write(b"SAMS")
                handle.flush()
            print("OK local staging, exclusive rename in staging, parent write. Sync untested.")
            return
        exchange(args, parent, staging)


def exchange(args, parent, staging):
    token = args.token if args.action == "join" else secrets.token_hex(8)
    if not re.fullmatch("[0-9a-f]{16}", token):
        raise ValueError("expected the 16 lowercase hex digits printed by start")
    outgoing = ("hello", "sample") if args.action == "start" else ("ready", "reply")
    for step in outgoing:
        prepare(staging / (step + ".json"), record(step, token))
    # ownCloud 6.0.1 defers very recent files. Age both before timing (docs/SYNC-PROBE.md).
    time.sleep(2.25)
    folder = parent / ("sams-probe-" + token)
    if args.action == "start":
        folder.mkdir()
        print("TRIAL", token, flush=True)
        publish(folder, "hello", staging)
        wait_for(folder, "ready", token, args.timeout)
        # Exclude the time spent handing the trial code to the other operator.
        start = time.monotonic()
        publish(folder, "sample", staging)
        wait_for(folder, "reply", token, args.timeout)
        print(f"PASS round_trip_seconds={time.monotonic() - start:.2f}")
    else:
        wait_for(folder, "hello", token, args.timeout)
        publish(folder, "ready", staging)
        wait_for(folder, "sample", token, args.timeout)
        publish(folder, "reply", staging)
        print("REPLIED")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("preflight", "start", "join"):
        command = commands.add_parser(action)
        command.add_argument("parent", type=Path, help="existing synced parent directory")
        if action == "join":
            command.add_argument("token", help="trial code from start")
        command.add_argument("--timeout", type=int, default=600, help="seconds per wait, default 600")
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error("timeout must be positive")
    try:
        run(args)
    except (OSError, ValueError) as error:
        detail = error.strerror if isinstance(error, OSError) and error.errno is not None else str(error)
        print("STOP", detail, file=sys.stderr)
        if isinstance(error, OSError) and error.errno in (errno.EXDEV, errno.ENOTSUP, errno.ENOSYS):
            action = "Use private staging on the same volume with exclusive rename support. Do not copy."
        elif isinstance(error, PermissionError):
            action = "Check folder access in the agent session before another trial."
        elif isinstance(error, FileExistsError):
            action = "Check the original job. Keep existing files intact."
        elif isinstance(error, TimeoutError):
            action = "Compare both outputs and check sync activity on both devices."
        else:
            action = "Check the folder and trial code on both devices."
        print(action, "See docs/SYNC-PROBE.md", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
