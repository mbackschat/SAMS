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
# Earlier pins cover the original manifest. A missing addition can only match
# an older digest, never the trusted digest for the current release.
ADDITIONS = ("scripts/mailbox_notices.py", "scripts/mailbox_closure.py", "scripts/codex_handoff.py",
             "scripts/codex_client.py", "scripts/mailbox_permit.py", "scripts/mailbox_session.py",
             "scripts/codex_login.py", "scripts/mailbox_batch.py")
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
) + ADDITIONS


def digest(files):
    signature = hashlib.sha256()
    for name in FILES:
        if name in ADDITIONS and name not in files:
            continue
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
        if name in ADDITIONS and not os.path.lexists(path):
            continue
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
        header = stream.readline()
        if name in ADDITIONS and header == f"{commit}:{name} missing\n".encode():
            continue
        _, kind, size = header.split()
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
        names = set(archive.namelist())
        members = {name: archive.getinfo(f"SAMS-{commit}/{name}") for name in FILES
                   if name not in ADDITIONS or f"SAMS-{commit}/{name}" in names}
        if sum(item.file_size for item in members.values()) > LIMIT:
            raise ValueError("Unexpected SAMS software size")
        return {name: archive.read(item) for name, item in members.items()}


def profiles():
    for host, variable, location in (("codex", "CODEX_HOME", ".tmp/marketplaces/sams"),
                                     ("claude", "CLAUDE_CONFIG_DIR", "plugins/marketplaces/sams")):
        base = Path(os.environ.get(variable) or Path.home() / ("." + host))
        if base.is_absolute():
            yield host, base, base / location


def sources():
    if len(HERE.parents) > 4 and HERE.parents[3].name == "plugins":
        yield HERE.parents[4]
    for _, _, market in profiles():
        yield market


def plugin_metadata(path):
    if path.resolve() != path or not path.is_file():
        raise ValueError("Missing local plugin metadata")
    with path.open("rb") as stream:
        data = stream.read(1024 * 1024 + 1)
    if len(data) > 1024 * 1024:
        raise ValueError("Oversized local plugin metadata")
    return json.loads(data)


def check_skill():
    """Refuse a known older cache entry without selecting or executing another plugin."""
    import re

    def version(value):
        if len(value) > 255 or not re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}", value):
            raise ValueError("Invalid local plugin version")
        return tuple(map(int, value.split(".")))

    def manifest(plugin, host):
        item = plugin_metadata(plugin / f".{host}-plugin/plugin.json")
        if item["name"] != "sams":
            raise ValueError("Unexpected plugin")
        return item["version"]

    skill = Path("skills/sams-setup/scripts")
    if not HERE.match("plugins/cache/sams/sams/*/skills/sams-setup/scripts"):
        return
    loaded = HERE.parents[2]
    for host, base, market in profiles():
        try:
            cache = base / "plugins/cache/sams/sams"
            if loaded.parent != cache.resolve() or manifest(loaded, host) != loaded.name:
                continue
            if host == "claude":
                # Claude retains older versions. Only the active installation is evidence.
                registry = plugin_metadata(base.resolve() / "plugins/installed_plugins.json")
                entry, = registry["plugins"]["sams@sams"]
                latest = entry["version"]
                if entry["scope"] != "user" or entry["installPath"] != str(cache / latest):
                    return
            else:
                source = market.resolve() / "plugins/sams"
                latest = manifest(source, host)
            if version(latest) <= version(loaded.name):
                return
            installed = loaded.parent / latest
            helper = installed / skill / "setup.py"
            if manifest(installed, host) != latest or not helper.is_file() or helper.is_symlink():
                return
            pin = plugin_metadata(installed / skill / "software.json")[0]
            if host == "codex" and pin != plugin_metadata(source / skill / "software.json")[0]:
                return
            if not re.fullmatch("[0-9a-f]{40}", pin["commit"]) or not re.fullmatch("[0-9a-f]{64}", pin["sha256"]):
                return
        except (OSError, RuntimeError, ValueError, TypeError, KeyError, IndexError):
            continue
        raise ValueError(f"STALE_SKILL loaded={loaded.name} installed={latest}. "
                         "Leave monitoring unchanged. Open a fresh session to load the installed SAMS plugin.")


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
