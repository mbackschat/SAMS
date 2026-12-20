"""Measure a synthetic round trip between two desktop sync replicas."""

import argparse
import base64
import json
from pathlib import Path
import re
import secrets
import stat
import sys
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
        mode = path.lstat().st_mode
    except FileNotFoundError:
        if any(path.with_name(path.name + suffix).exists() for suffix in (".ownCloud", ".owncloud")):
            return "placeholder"
        return "missing"
    if not stat.S_ISREG(mode) or path.resolve(strict=True) != path:
        raise ValueError("unexpected trial file or link")
    with path.open("rb") as data:
        return "verified" if data.read(len(expected) + 1) == expected else "mismatch"


def publish(folder, step, token):
    check_folder(folder)
    with (folder / (step + ".json")).open("xb") as target:
        target.write(record(step, token))
    print("WROTE", step, flush=True)


def wait_for(folder, step, token, timeout):
    expected = record(step, token)
    deadline = time.monotonic() + timeout
    previous = None
    while True:
        try:
            check_folder(folder)
            reason = inspect_record(folder / (step + ".json"), expected)
        except FileNotFoundError:
            reason = "missing"
        except OSError as error:
            reason = f"unavailable (errno {error.errno})"
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            detail = "late" if reason == "verified" else reason
            raise TimeoutError(f"{step} {detail}")
        if reason == "verified":
            return
        if reason != previous and reason != "missing":
            print("WAIT", step, reason, file=sys.stderr, flush=True)
        previous = reason
        time.sleep(min(0.25, remaining))


def run(args):
    parent = args.parent.expanduser().resolve(strict=True)
    if not parent.is_dir():
        raise ValueError("choose an existing sync directory")
    token = args.token if args.action == "join" else secrets.token_hex(8)
    if not re.fullmatch("[0-9a-f]{16}", token):
        raise ValueError("expected the 16 lowercase hex digits printed by start")
    folder = parent / ("sams-probe-" + token)
    if args.action == "start":
        folder.mkdir()
        print("TRIAL", token, flush=True)
        publish(folder, "hello", token)
        wait_for(folder, "ready", token, args.timeout)
        # Exclude the time spent handing the trial code to the other operator.
        start = time.monotonic()
        publish(folder, "sample", token)
        wait_for(folder, "reply", token, args.timeout)
        print(f"PASS round_trip_seconds={time.monotonic() - start:.2f}")
    else:
        wait_for(folder, "hello", token, args.timeout)
        publish(folder, "ready", token)
        wait_for(folder, "sample", token, args.timeout)
        publish(folder, "reply", token)
        print("REPLIED")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("start", "join"):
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
        if isinstance(error, PermissionError):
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
