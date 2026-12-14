"""Optional, isolated Git checkpoints of eligible exchange files."""

import hashlib
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from mailbox_entries import complete, lines, parse
from mailbox_retirement import material
from mailbox_store import Store, atomic, encode, lock, read, require, safe, sync_directory


TIMEOUT = 5


def owned_files(store):
    yield store.path, read(store.path)
    yield store.snapshot, read(store.snapshot)
    yield store.receipts, read(store.receipts)
    prefix = complete(read(store.outbox))
    yield store.outbox, prefix
    for _, line in lines(prefix):
        try:
            _, names = parse(line, store.who)
        except ValueError:
            continue
        for name in names:
            path = safe(store.outbox.parent / name)
            if path.exists():
                yield path, read(path)
    folder = store.root / "material" / store.who
    index = safe(folder / "INDEX.md")
    if index.exists():
        data = read(index)
        yield index, data
        for line in data.decode().splitlines():
            if line.startswith("- RETIREMENT "):
                _, _, _, _, name, _ = line.split()
                path = material(store.root, store.who, name)
                require(path.suffix == ".json", "Expected JSON retirement mapping")
                yield path, read(path)
        for manifest in folder.rglob("MANIFEST.sha256"):
            yield manifest, read(manifest)


def owns(store, name):
    return name in (f"state/{store.who}.json", f"state/{store.who}.md",
                    f"state/{store.who}/receipts.jsonl") or name.startswith(
                        (f"inboxes/{store.peer}/", f"material/{store.who}/"))


def blob_id(data):
    # Compare against ls-tree without writing objects on a read-only status check.
    h = hashlib.sha1(f"blob {len(data)}\0".encode(), usedforsecurity=False)
    h.update(data)
    return h.hexdigest()


class History:
    def __init__(self, root):
        self.root = root
        self.repo = root / "state/exchange/history.git"
        require(self.repo.resolve() == self.repo, "Unexpected link in history directory")
        self.deadline = time.monotonic() + TIMEOUT

    def git(self, *args, data=b"", repo=None):
        env = {"PATH": os.environ.get("PATH", os.defpath), "GIT_CONFIG_NOSYSTEM": "1",
               "GIT_CONFIG_GLOBAL": os.devnull, "GIT_TERMINAL_PROMPT": "0"}
        command = ["git", "-c", "core.hooksPath=" + os.devnull, "--git-dir", str(repo or self.repo), *args]
        remaining = self.deadline - time.monotonic()
        require(remaining > 0, "History deadline exceeded")
        result = subprocess.run(command, input=data, capture_output=True, timeout=remaining, env=env,
                                cwd=self.root)
        require(not result.returncode, result.stderr.decode(errors="replace").strip() or "Git failed")
        return result.stdout

    def create(self, identity):
        with tempfile.TemporaryDirectory(dir=self.repo.parent) as tmp:
            repo = Path(tmp) / "history.git"
            self.git("init", "--bare", "--template=", "--object-format=sha1", "-b", "main",
                     str(repo), repo=repo)
            atomic(repo / "sams-exchange", identity)
            repo.rename(self.repo)
            sync_directory(self.repo.parent)

    def capture(self, stores, baseline=None, check=False):
        identity = stores[0].exchange_id.encode()
        if baseline and not self.repo.exists():
            self.create(identity)
        require(self.repo.is_dir() and read(self.repo / "sams-exchange") == identity,
                "Missing or unrelated SAMS history repository")
        # A Git worktree can redirect refs to another checkout even with --git-dir.
        require(not os.path.lexists(self.repo / "commondir") and
                not os.path.lexists(self.repo / "objects/info/alternates"), "Shared Git storage refused")
        for name in ("config", "HEAD", "refs", "refs/heads", "refs/heads/main", "objects", "objects/pack"):
            path = self.repo / name
            require(path.resolve() == path, f"Redirected Git path: {path}")
        with lock(self.repo, max(0, self.deadline - time.monotonic())):
            require(self.git("rev-parse", "--is-bare-repository").strip() == b"true",
                    "SAMS history requires a dedicated bare repository")
            files = {path.relative_to(self.root).as_posix(): data
                     for store in stores for path, data in owned_files(store)}
            if baseline:
                files["state/exchange/config.json"] = encode(baseline)
            refs = self.git("for-each-ref", "--format=%(objectname)", "refs/heads/main").strip()
            require(refs or baseline, "Missing history baseline")
            previous = {}
            if refs:
                for row in self.git("ls-tree", "-rz", refs.decode()).split(b"\0"):
                    if row:
                        meta, name = row.split(b"\t", 1)
                        previous[name.decode()] = meta.split()[2].decode()
            removed = {name for name in previous.keys() - files.keys()
                       if any(owns(store, name) for store in stores)}
            changed = {name: data for name, data in files.items() if previous.get(name) != blob_id(data)}
            if not changed and not removed:
                return
            require(not check, "Checkpoint required")
            # Fast-import consumes a single byte stream and advances the ref only
            # after 'done'. No checkout, filters or shared index participate.
            stream = bytearray(b"commit refs/heads/main\ncommitter SAMS <sams@localhost> now\n"
                               b"data <<END\nchore(mailbox): preserve exchange state\nEND\n")
            if refs:
                stream.extend(b"from " + refs + b"\n")
            for name in sorted(removed):
                stream.extend(b"D " + quoted(name) + b"\n")
            for name, data in sorted(changed.items()):
                stream.extend(b"M 100644 inline " + quoted(name) + b"\n")
                stream.extend(f"data {len(data)}\n".encode() + data + b"\n")
            stream.extend(b"\ndone\n")
            self.git("fast-import", "--quiet", "--done", "--date-format=now", data=bytes(stream))


def quoted(name):
    return b'"' + b"".join(b"\\%03o" % b for b in name.encode()) + b'"'


def enable(root, config):
    cfg = dict(config, storage="git")
    stores = [Store(root, who, cfg) for who in cfg["participants"]]
    with lock(stores[0].directory), lock(stores[1].directory):
        History(root).capture(stores, baseline=cfg)
        atomic(root / "state/exchange/config.json", encode(cfg))
    return cfg


def checkpoint(store, command):
    try:
        History(store.root).capture([store], check=command == "status")
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        print(f"HISTORY_PENDING\t{error}", file=sys.stderr)
        if command == "checkpoint":
            raise ValueError("History repair failed") from error
