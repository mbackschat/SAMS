"""Local exchange identity and recoverable participant records."""

from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time
import uuid

from watch_inbox import participant_id


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True) + "\n").encode()


def safe(path):
    require(path.resolve() == path, f"Unexpected link: {path}")
    require(not path.exists() or path.is_file(), f"Not a regular file: {path}")
    return path


def read(path):
    return safe(path).read_bytes()


def sync_directory(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic(path, data):
    safe(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".mailbox-", delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
            os.replace(temp, path)
            sync_directory(path.parent)
        finally:
            temp.unlink(missing_ok=True)


@contextmanager
def lock(directory, timeout=0):
    """Lock a stable directory inode so replacing a data file never releases its lock."""
    fd = os.open(directory, os.O_RDONLY)
    try:
        deadline = time.monotonic() + timeout
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                require(time.monotonic() < deadline, f"Busy: {directory}")
                time.sleep(0.02)
        yield
    finally:
        os.close(fd)


def log_path(root, who):
    return root / "inboxes" / who / "MESSAGE_LOG.md"


def parse_config(path):
    cfg = json.loads(read(path))
    ids = cfg["participants"]
    require(cfg["version"] == 1 and cfg["storage"] in ("local", "git")
            and isinstance(cfg["exchangeId"], str) and uuid.UUID(cfg["exchangeId"]).hex == cfg["exchangeId"]
            and isinstance(ids, list) and len(ids) == 2 and ids[0] < ids[1]
            and all(participant_id(i) for i in ids), "Invalid exchange configuration")
    return cfg


def configuration(root):
    return parse_config(root / "state/exchange/config.json")


def state_checksum(state, exchange_id, who):
    return digest(encode([exchange_id, who, state]))


def sealed(state, exchange_id, who):
    return dict(state, stateSha256=state_checksum(state, exchange_id, who))


def unseal(record, exchange_id, who):
    require(isinstance(record, dict), "Invalid participant state")
    state = record.copy()
    checksum = state.pop("stateSha256")
    require(checksum == state_checksum(state, exchange_id, who), "Damaged or misplaced participant state")
    return state


def initial_files(root, cfg):
    empty = {"intake": {"through": 0, "sha256": digest(b"")}, "incoming": {},
             "outgoing": {}, "receiptsSha256": digest(b"")}
    for who in cfg["participants"]:
        yield log_path(root, who), b""
        yield root / "state" / (who + ".md"), b""
        yield root / "state" / (who + ".json"), encode(sealed(empty, cfg["exchangeId"], who))
        yield root / "state" / who / "receipts.jsonl", b""


def initialize(root, participants):
    ids = sorted(participants)
    require(ids[0] != ids[1], "Participants must be distinct")
    config = safe(root / "state/exchange/config.json")
    if config.exists():
        cfg = configuration(root)
        require(cfg["participants"] == ids, "Participant mismatch")
        for path, _ in initial_files(root, cfg):
            require(safe(path).is_file(), f"Established file missing: {path}")
        for who in ids:
            store = Store(root, who, cfg)
            with lock(store.directory):
                store.load()
                verified_prefix(store.state["intake"], read(store.inbox))
        return cfg
    marker = safe(config.with_name("setup.json"))
    if marker.exists():
        cfg = parse_config(marker)
        require(cfg["participants"] == ids and cfg["storage"] == "local",
                "First setup belongs to a different exchange")
    else:
        cfg = {"participants": ids, "version": 1, "storage": "local", "exchangeId": uuid.uuid4().hex}
        for folder in ("inboxes", "state", "material"):
            base = root / folder
            require(base.resolve() == base and not any(
                p.is_symlink() or (not p.is_dir() and p.name != ".DS_Store")
                for p in base.rglob("*")), f"Existing exchange data in {base}")
        atomic(marker, encode(cfg))
    for path, data in initial_files(root, cfg):
        if safe(path).exists():
            require(read(path) == data, f"Unexpected data during first setup: {path}")
        else:
            atomic(path, data)
    os.replace(marker, config)
    sync_directory(config.parent)
    return cfg


def verified_prefix(boundary, data):
    n = boundary["through"]
    require(type(n) is int and 0 <= n <= len(data) and (not n or data[n-1] == 10)
            and digest(data[:n]) == boundary["sha256"],
            "Consumed log prefix changed or incomplete. Reconcile before resuming.")
    return n


def load_current(root, who, exchange_id):
    state = unseal(json.loads(read(root / "state" / (who + ".json"))), exchange_id, who)
    require(isinstance(state["incoming"], dict) and isinstance(state["outgoing"], dict)
            and isinstance(state["intake"], dict) and isinstance(state["receiptsSha256"], str),
            "Invalid participant state")
    return state


class Store:
    def __init__(self, root, who, cfg):
        require(who in cfg["participants"], "Participant not in this exchange")
        self.root, self.who = root, who
        self.exchange_id = cfg["exchangeId"]
        self.peer = next(i for i in cfg["participants"] if i != who)
        self.directory = root / "state" / who
        self.path = self.directory.with_suffix(".json")
        self.snapshot = self.directory.with_suffix(".md")
        self.receipts = self.directory / "receipts.jsonl"
        self.transaction = self.directory / "transaction.json"
        self.inbox = log_path(root, who)
        self.outbox = log_path(root, self.peer)

    def load(self):
        for path in (self.path, self.snapshot, self.receipts, self.inbox, self.outbox):
            require(safe(path).is_file(), f"Missing established file: {path}")
        if safe(self.transaction).exists():
            self._finish(json.loads(read(self.transaction)))
        self.state = load_current(self.root, self.who, self.exchange_id)
        data = read(self.receipts)
        require(digest(data) == self.state["receiptsSha256"], "Damaged receipts")
        self.done = {}
        for line in data.splitlines():
            item = json.loads(line)
            key = (item.pop("direction"), item["id"])
            require(key not in self.done and key[0] in ("incoming", "outgoing"), "Invalid receipt")
            self.done[key] = item
        self.incoming = self.state["incoming"]
        self.outgoing = self.state["outgoing"]
        for item in self.incoming.values():
            require(item["status"] in ("pending", "blocked"), "Invalid disposition")

    def save(self):
        atomic(self.path, encode(sealed(self.state, self.exchange_id, self.who)))

    def settle(self, direction, key, item):
        self.state[direction].pop(key, None)
        self.done[direction, key] = dict(item, id=key)
        rows = [dict(value, direction=d) for (d, _), value in self.done.items()]
        self.state["receiptsSha256"] = digest(b"".join(map(encode, rows)))
        # A single rename cannot publish both files. Retain the full next pair until
        # both renames are durable so reopening a receipt cannot revive stale work.
        change = {"state": sealed(self.state, self.exchange_id, self.who), "rows": rows}
        atomic(self.transaction, encode(change))
        self._finish(change)

    def _finish(self, change):
        unseal(change["state"], self.exchange_id, self.who)
        data = b"".join(map(encode, change["rows"]))
        require(digest(data) == change["state"]["receiptsSha256"], "Invalid recovery transaction")
        atomic(self.receipts, data)
        atomic(self.path, encode(change["state"]))
        self.transaction.unlink()
        sync_directory(self.directory)
