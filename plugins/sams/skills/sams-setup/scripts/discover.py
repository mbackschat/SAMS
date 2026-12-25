"""Find setup candidates without importing project code or opening message records."""

import argparse
import json
import os
from pathlib import Path
import re
import stat
import sys


def closed(folder):
    # Discovery is a hint. Only the trusted CLI validates the enclosed configuration.
    config = folder / "state/exchange/config.json"
    if config.resolve() != config:
        raise ValueError
    try:
        if not stat.S_ISREG(config.lstat().st_mode):
            raise ValueError
        prefix = b'{"closed":'
        with config.open("rb", buffering=0) as stream:
            return stream.read(len(prefix)) == prefix
    except FileNotFoundError:
        return False


def registrations(runtime):
    if runtime == "other":
        return
    path = Path.home() / ".config/sams/contexts.json"
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        return
    if not stat.S_ISREG(mode):
        raise ValueError
    records = json.loads(path.read_bytes())
    if not isinstance(records, list):
        raise ValueError
    session = os.getenv("CODEX_THREAD_ID" if runtime == "codex" else "CLAUDE_CODE_SESSION_ID")
    for item in records:
        if item["runtime"] != runtime or item["project"] != os.getcwd():
            continue
        name = item.get("name", "default")
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", name):
            raise ValueError
        if item["paused"] is not False or item.get("suspended"):
            status = "PAUSED"
        elif not session or item["session"] != session:
            status = "HANDOFF"
        elif closed(Path(item["root"])):
            status = "CLOSED " + name
        else:
            status = "REGISTERED " + name
        yield Path(item["root"]), status


def candidate(folder):
    # A partial setup also needs attention. Never treat a redirected state path as empty.
    for part in ("state", "exchange"):
        folder = folder / part
        try:
            mode = folder.lstat().st_mode
        except FileNotFoundError:
            return False
        if stat.S_ISLNK(mode):
            raise ValueError
        if not stat.S_ISDIR(mode):
            return False
    if not stat.S_ISREG((folder / "config.json").lstat().st_mode):
        raise ValueError
    return True


def local_folders(project):
    if candidate(project):
        yield project
    elif project != Path.home() and project != project.parent:
        with os.scandir(project) as entries:
            for entry in entries:
                if entry.name.startswith(".") or not entry.is_dir(follow_symlinks=False):
                    continue
                folder = Path(entry.path)
                if candidate(folder):
                    yield folder


def discover(runtime):
    project = Path.cwd()
    known = list(registrations(runtime))
    registered = {folder for folder, _ in known}
    matches = [status for _, status in known]
    for folder in local_folders(project):
        if folder not in registered:
            status = "CLOSED " if closed(folder) else "CANDIDATE (storage unknown) "
            matches.append(status + json.dumps(str(folder.relative_to(project))))
    return sorted(matches)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime", choices=("codex", "claude", "other"))
    try:
        print("\n".join(discover(parser.parse_args().runtime)) or "NONE")
    except (OSError, ValueError, TypeError, KeyError):
        sys.exit("Cannot check this project or its SAMS registrations. Verify access and the original folder.")
