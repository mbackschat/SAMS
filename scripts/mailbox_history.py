"""Optional, isolated Git checkpoints of eligible exchange files."""

from contextlib import ExitStack
import hashlib
import subprocess
import sys
import time

from mailbox_git import Repository
from mailbox_entries import complete, lines, parse
from mailbox_retirement import material
from mailbox_store import Store, atomic, encode, lock, read, require, safe


TIMEOUT = 5
SETUP_TIMEOUT = 30


def owned_files(store):
    yield store.path, read(store.path)
    yield store.snapshot, read(store.snapshot)
    yield store.receipts, read(store.receipts)
    for recipient in store.peers:
        log = safe(store.outbox(recipient))
        if log.exists():
            yield from publications(log, store.who)
    yield from material_files(store)


def publications(log, sender):
    prefix = complete(read(log))
    yield log, prefix
    for _, line in lines(prefix):
        try:
            _, names = parse(line, sender)
        except ValueError:
            continue
        for name in names:
            path = safe(log.parent / name)
            if path.exists():
                yield path, read(path)


def material_files(store):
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
    if name.startswith("inboxes/"):
        parts = name.split("/")
        if len(parts) < 3 or parts[1] not in store.peers:
            return False
        return store.root / name == store.outbox(parts[1]).parent / parts[-1]
    return name in (f"state/{store.who}.json", f"state/{store.who}.md",
                    f"state/{store.who}/receipts.jsonl") or name.startswith(f"material/{store.who}/")


def blob_id(data):
    # Compare against ls-tree without writing objects on a read-only status check.
    h = hashlib.sha1(f"blob {len(data)}\0".encode(), usedforsecurity=False)
    h.update(data)
    return h.hexdigest()


class History(Repository):
    def __init__(self, root, *, setup=False):
        # Initial snapshots cover multiple writers before the roster is
        # published. Routine checkpoints must yield quickly on failure (G8).
        super().__init__(root, "history.git", SETUP_TIMEOUT if setup else TIMEOUT)

    def capture(self, stores, baseline=None, check=False, roster=None):
        identity = stores[0].exchange_id.encode()
        if baseline and not self.repo.exists():
            self.create(identity)
        self.verify(identity)
        with lock(self.repo, max(0, self.deadline - time.monotonic())):
            files = {path.relative_to(self.root).as_posix(): data
                     for store in stores for path, data in owned_files(store)}
            if baseline or roster:
                files["state/exchange/config.json"] = encode(baseline or roster)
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
            self.commit("main", refs, changed, removed)


def enable(root, config):
    cfg = dict(config, storage="git")
    stores = [Store(root, who, config) for who in config["participants"]]
    with ExitStack() as locks:
        for store in stores:
            locks.enter_context(lock(store.directory))
            store.load()
        History(root, setup=True).capture(stores, baseline=cfg)
        atomic(root / "state/exchange/config.json", encode(cfg))
    return cfg


def checkpoint(store, command):
    try:
        History(store.root).capture([store], check=command == "status")
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        print(f"HISTORY_PENDING\t{error}", file=sys.stderr)
        if command == "checkpoint":
            raise ValueError("History repair failed") from error
