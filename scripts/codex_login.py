"""Keep a verified macOS watcher independent of conversations and plugin replacement."""

import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile

from mailbox_store import atomic, digest, encode, lock, require, sync_directory


INVALID = ("Check private SAMS watcher software. Preserve running jobs. "
           "Use the trusted setup skill to restore a missing copy.")


def directory(root, *, create=False):
    home = Path.home()
    base = home / ".local/state/sams"
    require(base.is_absolute() and base.resolve() == base and not base.is_relative_to(root)
            and not root.is_relative_to(base), INVALID)
    if create:
        require(not any(os.path.lexists(p / ".git") or os.path.lexists(p / "state/exchange/config.json")
                        for p in (base, *base.parents)), INVALID)
    for path in (home, home / ".local", home / ".local/state", base):
        if create and path != home:
            path.mkdir(mode=0o700, exist_ok=True)
        info = path.lstat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid()
                and not info.st_mode & (0o077 if path == base else 0o022), INVALID)
    return base


def signature(scripts):
    checksum = hashlib.sha256()
    for name, data in sorted(scripts.items()):
        require(re.fullmatch(r"[a-z_]+\.py", name), INVALID)
        checksum.update(name.encode() + b"\0" + len(data).to_bytes(8, "big") + data)
    return checksum.hexdigest()


def check_folder(path):
    info = path.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid() and not info.st_mode & 0o077, INVALID)


def check_tree(path, key):
    check_folder(path)
    scripts = {}
    remaining = 4 * 1024 * 1024
    for item in path.iterdir():
        info = item.lstat()
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == os.geteuid()
                and not info.st_mode & 0o022 and info.st_size <= remaining, INVALID)
        scripts[item.name] = item.read_bytes()
        remaining -= len(scripts[item.name])
    require(signature(scripts) == key, INVALID)
    return path


def verified(root, key):
    require(isinstance(key, str) and re.fullmatch("[0-9a-f]{64}", key), INVALID)
    try:
        parent = directory(root) / "watchers"
        check_folder(parent)
        return check_tree(parent / key, key)
    except FileNotFoundError as error:
        raise ValueError(INVALID) from error


def match_installed(root, cache):
    scripts = root / "scripts"
    changed = ("Conversation software changed during startup. Use the owning skill's "
               "setup.py upgrade FOLDER SELF to refresh the saved login job before restarting.")
    require(scripts.resolve() == scripts and {p.name for p in scripts.glob("*.py")}
            == {p.name for p in cache.iterdir()}, changed)
    for item in cache.iterdir():
        path = scripts / item.name
        require(not path.is_symlink() and path.is_file() and path.stat().st_size == item.stat().st_size
                and path.read_bytes() == item.read_bytes(), changed)


def verify_runtime(root, *, initial=False):
    """Recheck the cache before relaunch and bind first intake to the installed scripts under the slot."""
    cache = Path(__file__).parent
    require(verified(root, cache.name) == cache, INVALID)
    if initial:
        match_installed(root, cache)
    return cache.name


def prepare(root, files):
    """Publish only the skill's pinned script bytes, once per distinct set on this account."""
    scripts = {name[len("scripts/"):]: data for name, data in files.items() if name.startswith("scripts/")}
    key = signature(scripts)
    parent = directory(root, create=True) / "watchers"
    parent.mkdir(mode=0o700, exist_ok=True)
    check_folder(parent)
    path = parent / key
    # A previous revision may still own a live launchd job. Never replace or prune it here.
    with lock(parent, timeout=5):
        if not os.path.lexists(path):
            with tempfile.TemporaryDirectory(dir=parent) as tmp:
                stage = Path(tmp) / "scripts"
                stage.mkdir(mode=0o700)
                for name, data in scripts.items():
                    item = stage / name
                    item.write_bytes(data)
                    item.chmod(0o600)
                check_tree(stage, key).rename(path)
                sync_directory(parent)
        return verified(root, key)


def binding(store):
    """Keep local login approval specific to one folder, participant, Codex profile and thread."""
    from mailbox_permit import identity
    from watch_inbox import session_key
    key = identity(store)
    thread = session_key(store, "codex")
    require(thread and os.environ.get("CODEX_THREAD_ID") and not os.environ.get("CLAUDE_CODE_SESSION_ID"),
            "Use the owning Codex session.")
    profile = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").resolve()
    return "login-" + key + ".json", digest(encode([key, thread, str(profile)]))


def begin_change(store, scripts, preview):
    """Prevent a failed mode change or interrupted save from reviving a stale preference."""
    name, owner = binding(store)
    path = directory(store.root) / name
    with lock(path.parent, timeout=5):
        desired = dict(owner=owner, software=scripts.name, preview=preview)
        if os.path.lexists(path):
            from mailbox_permit import private
            private(path)
            if path.read_bytes() != encode(desired):
                atomic(path, encode({"unconfirmed": owner}))


def remember(store, scripts, preview, *, previous=None):
    """Record a verified launch, without putting process details or paths in the exchange."""
    require(verified(store.root, scripts.name) == scripts, INVALID)
    name, owner = binding(store)
    path = directory(store.root) / name
    with lock(path.parent, timeout=5):
        if previous is None or preference(store) == previous:
            atomic(path, encode(dict(owner=owner, software=scripts.name, preview=preview)))
    return path


def preference(store):
    from mailbox_permit import private
    name, owner = binding(store)
    path = Path.home() / ".local/state/sams" / name
    try:
        path.lstat()
    except FileNotFoundError:
        return None
    require(directory(store.root) == path.parent, INVALID)
    private(path)
    data = json.loads(path.read_bytes())
    require(not isinstance(data, dict) or "unconfirmed" not in data, "Unconfirmed login change. "
            "Check the approved settings and repeat setup.py start FOLDER SELF --macos or use --session-only.")
    require(isinstance(data, dict) and set(data) == {"owner", "software", "preview"}
            and isinstance(data["software"], str) and re.fullmatch("[0-9a-f]{64}", data["software"])
            and (data["preview"] is None or (type(data["preview"]) is int and data["preview"] in (1024, 2048))),
            "Invalid private login settings. Verify the approved mode before restarting.")
    require(data["owner"] == owner, "Login supervision belongs to another session. "
            "Use --session-only or ask the owner before enabling a new login job.")
    return data


def saved(store):
    data = preference(store)
    if data:
        return verified(store.root, data["software"]), data["preview"]


def refresh(store, files, *, verify=None):
    """An active watcher can keep its old code. Bind the next start to the newly verified revision."""
    if store.cfg["storage"] in ("local", "git"):
        data = preference(store)
        if data:
            scripts = prepare(store.root, files)
            if scripts.name != data["software"]:
                match_installed(store.root, scripts)
                if verify:
                    verify()
                remember(store, scripts, data["preview"], previous=data)


def launch(store, token, scripts, preview):
    """Start only from the verified copy. Let the client choose a compatible python3 on PATH."""
    require(verified(store.root, scripts.name) == scripts, INVALID)
    match_installed(store.root, scripts)
    args = ["python3", "-ISB", str(scripts / "codex_watch.py"), "start", "--root", str(store.root),
            "--self", store.who, "--start-token", token]
    if preview:
        args.extend(["--preview-bytes", str(preview)])
    sys.stdout.flush()
    os.execvp("python3", args)
