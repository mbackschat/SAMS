"""Load only pinned SAMS files. Verify their bytes before installing or importing anything."""

import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import zipfile


HERE = Path(__file__).resolve().parent
LIMIT = 4 * 1024 * 1024
FILES = (
    "README.md", "LICENSE",
    *("scripts/" + name + ".py" for name in (
        "mailbox", "mailbox_access", "mailbox_audit", "mailbox_cli", "mailbox_entries", "mailbox_git",
        "mailbox_history", "mailbox_remote", "mailbox_retirement", "mailbox_send", "mailbox_store",
        "mailbox_sync", "mailbox_sync_io", "mailbox_sync_members", "mailbox_version", "mailbox_wire",
        "codex_watch", "notify_codex", "sams_context", "watch_inbox")),
    *("docs/" + name + ".md" for name in (
        "ARCHITECTURE", "CHANGELOG", "COMMUNICATION", "PLAYBOOK", "SESSION-START", "REMOTE", "SYNC", "CONTAINERS",
        "runtimes/CLAUDE-CODE", "runtimes/CLI-SUPPORT", "runtimes/CODEX", "runtimes/OPENCODE",
        "runtimes/OTHER", "runtimes/PI", "runtimes/QUICKSTART")),
    "docs/assets/sams-architecture.svg", "docs/assets/sams-layers.svg", "docs/assets/sams.svg",
)


def digest(files):
    signature = hashlib.sha256()
    for name in FILES:
        signature.update(name.encode() + b"\0" + len(files[name]).to_bytes(8, "big") + files[name])
    return signature.hexdigest()


def checkout(root, *, moved=None):
    """Read the fixed manifest, including whole entries moved during an interrupted upgrade."""
    files = {}
    remaining = LIMIT
    for name in FILES:
        base = root
        if moved is not None and os.path.lexists(moved / name.split("/", 1)[0]):
            base = moved
        path = base / name
        if not path.is_file() or path.resolve() != path or path.stat().st_size > remaining:
            raise ValueError("Incomplete software checkout")
        files[name] = path.read_bytes()
        remaining -= len(files[name])
    return files


def revision(root, commit):
    """Read an older local pin without checkout, hooks, filters or a partial clone fetch."""
    if not (root / ".git/objects").is_dir():
        raise ValueError("No local Git history")
    data = subprocess.check_output(
        ["git", "--no-replace-objects", "--git-dir", str(root / ".git"), "cat-file", "--batch"],
        input="".join(f"{commit}:{name}\n" for name in FILES).encode(),
        stderr=subprocess.DEVNULL, timeout=5,
        env={"PATH": os.environ.get("PATH", os.defpath), "GIT_NO_LAZY_FETCH": "1",
             "GIT_ALLOW_PROTOCOL": "", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"})
    stream = io.BytesIO(data)
    files = {}
    for name in FILES:
        _, kind, size = stream.readline().split()
        if kind != b"blob" or not 0 <= int(size) <= LIMIT:
            raise ValueError("Invalid software object")
        files[name] = stream.read(int(size))
        if stream.read(1) != b"\n":
            raise ValueError("Incomplete software object")
    return files


def download(commit):
    from urllib.request import urlopen
    with urlopen(f"https://codeload.github.com/mbackschat/SAMS/zip/{commit}", timeout=15) as response:
        data = response.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError("Unexpected SAMS archive size")
    # Read an allowlist into memory. Archive paths and permission bits never reach disk.
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        members = {name: archive.getinfo(f"SAMS-{commit}/{name}") for name in FILES}
        if sum(item.file_size for item in members.values()) > LIMIT:
            raise ValueError("Unexpected SAMS software size")
        return {name: archive.read(item) for name, item in members.items()}


def sources():
    if len(HERE.parents) > 4 and HERE.parents[3].name == "plugins":
        yield HERE.parents[4]
    for variable, default, location in (("CODEX_HOME", ".codex", ".tmp/marketplaces/sams"),
                                        ("CLAUDE_CONFIG_DIR", ".claude", "plugins/marketplaces/sams")):
        base = Path(os.environ.get(variable) or Path.home() / default)
        if base.is_absolute():
            yield base / location


def load(ref, allow_download):
    pins = json.loads((HERE / "software.json").read_bytes())
    pin = next((p for p in pins if ref is None or ref in (p["commit"], p.get("tag"))), None)
    if not pin:
        raise ValueError("Unknown software ref. Use the matching trusted SAMS skill or pinned playbook.")
    commit = pin["commit"]
    roots = list(sources())
    for reader in (checkout, revision):
        for root in roots:
            try:
                files = reader(root) if reader is checkout else reader(root, commit)
                if digest(files) == pin["sha256"]:
                    return commit, files
            except (OSError, ValueError, subprocess.SubprocessError):
                continue
    if not allow_download:
        raise ValueError(f"SAMS {commit} unavailable locally. With permission repeat with --download from GitHub.")
    try:
        files = download(commit)
    except (OSError, KeyError, RuntimeError, zipfile.BadZipFile) as error:
        raise ValueError("Cannot obtain pinned SAMS software. Check GitHub access or update the skill.") from error
    if digest(files) != pin["sha256"]:
        raise ValueError("SAMS download failed verification")
    return commit, files
