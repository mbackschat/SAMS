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


def installation_id(root, cfg, scripts=None):
    """Keep the original folder and installed scripts bound across a staged rename and startup."""
    folder = root.lstat()
    try:
        info = (scripts or root / "scripts").lstat()
        installation = [info.st_dev, info.st_ino]
    except FileNotFoundError:
        if scripts is not None:
            raise
        installation = None
    return folder.st_dev, folder.st_ino, installation, cfg


def _unchanged(path, expected, through=None):
    """Verify all bytes in bounded chunks, including the LF boundary for a consumed log."""
    checksum = hashlib.sha256()
    with safe(path).open("rb") as stream:
        remaining = os.fstat(stream.fileno()).st_size if through is None else through
        data = b""
        while remaining:
            data = stream.read(min(remaining, 65536))
            if not data:
                break
            checksum.update(data)
            remaining -= len(data)
        valid = not remaining and checksum.hexdigest() == expected
        if through is None:
            return valid and not stream.read(1)
        require(valid and (not through or data.endswith(b"\n")),
                f"{path}: Consumed log prefix changed or incomplete. Reconcile before resuming.")
        return not stream.read(1)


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


def append_receipt(path, offset, data):
    with safe(path).open("r+b", buffering=0) as f:
        require(f.seek(0, os.SEEK_END) == offset, "Receipt file changed during settlement")
        require(f.write(data) == len(data), "Short receipt write. Resume with the same participant.")
        os.fsync(f.fileno())


class Busy(ValueError):
    """Another local operation currently owns this directory."""


class Closed(ValueError):
    """This local SAMS folder has been explicitly retired."""


@contextmanager
def lock(directory, timeout=0, *, shared=False):
    """Lock a stable directory inode so replacing a data file never releases its lock."""
    fd = os.open(directory, os.O_RDONLY)
    try:
        mode = fcntl.LOCK_SH if shared else fcntl.LOCK_EX
        deadline = time.monotonic() + timeout
        while True:
            try:
                fcntl.flock(fd, mode | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise Busy(f"Busy: {directory}")
                time.sleep(0.02)
        yield
    finally:
        os.close(fd)


def log_path(root, recipient, sender=None):
    folder = root / "inboxes" / recipient
    return (folder / sender if sender else folder) / "MESSAGE_LOG.md"


def stream_log(path):
    safe(path)
    if not path.exists() and path.parent.is_dir():
        # First publication installs the empty index before payloads. Recheck
        # after listing in case a sender created it during this scan.
        populated = any(p.name != ".DS_Store" and not p.name.startswith(".mailbox-")
                        for p in path.parent.iterdir())
        require(not populated or path.exists(), f"Missing index in existing stream: {path}")
    return path


def empty_boundary():
    return {"through": 0, "sha256": digest(b"")}


def imported_boundary(state, sender):
    """A branch can exist long before it publishes anything to this recipient."""
    record = state.get("replicas", {}).get(sender, {})
    return record if "through" in record else empty_boundary()


def parse_config(path):
    return validate_config(json.loads(read(path)))


def validate_config(cfg):
    if isinstance(cfg, dict) and "closed" in cfg:
        raise Closed("SAMS folder is closed. Stop here. Only with owner approval use reopen --self ID.")
    ids = cfg["participants"]
    require(cfg["storage"] in ("local", "git", "remote", "sync")
            and isinstance(cfg["exchangeId"], str) and uuid.UUID(cfg["exchangeId"]).hex == cfg["exchangeId"]
            and isinstance(ids, list) and len(ids) >= 2 and ids == sorted(set(ids))
            and cfg["version"] == (1 if len(ids) == 2 else 2)
            and all(participant_id(i) for i in ids), "Invalid exchange configuration")
    if "initialParticipants" in cfg:
        original = cfg["initialParticipants"]
        require(isinstance(original, list) and len(original) >= 2 and original == sorted(set(original))
                and set(original) < set(ids), "Invalid initial roster")
    if cfg["storage"] in ("remote", "sync"):
        require(cfg["self"] in ids and isinstance(cfg["remote"], str)
                and isinstance(cfg["ready"], bool), "Invalid remote configuration")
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


def local_writers(cfg):
    return [cfg["self"]] if cfg["storage"] in ("remote", "sync") else cfg["participants"]


def initial_roster(cfg):
    return cfg.get("initialParticipants", cfg["participants"])


def check_invited_roster(cfg, expected):
    require(expected is None or sorted(expected) == cfg["participants"],
            "Exchange differs from invitation roster. Verify the full list with the creator before retrying.")


def expanded(cfg, ids):
    members = sorted(set(cfg["participants"]).union(ids))
    if members == cfg["participants"]:
        return cfg
    return validate_config(dict(cfg, participants=members, initialParticipants=initial_roster(cfg), version=2))


def participant_files(root, cfg, who):
    intake = empty_boundary() if cfg["version"] == 1 else {}
    empty = {"intake": intake, "incoming": {}, "outgoing": {}, "receiptsSha256": digest(b"")}
    yield root / "state" / (who + ".md"), b""
    yield root / "state" / (who + ".json"), encode(sealed(empty, cfg["exchangeId"], who))
    yield root / "state" / who / "receipts.jsonl", b""
    if cfg["storage"] == "sync":
        ledger = {"sent": {}, "received": {}}
        yield root / "state" / who / "sync.json", encode(sealed(ledger, cfg["exchangeId"], who))


def initial_files(root, cfg):
    original = initial_roster(cfg)
    if len(original) == 2 and (cfg["storage"] not in ("remote", "sync") or cfg["self"] in original):
        for who in original:
            yield log_path(root, who), b""
    for who in local_writers(cfg):
        yield from participant_files(root, cfg, who)


def check_established_files(root, cfg):
    for path, _ in initial_files(root, cfg):
        require(safe(path).is_file(), f"Established file missing: {path}")


def add_local(root, cfg, ids):
    """Expose the new roster only after all fresh participant files are durable."""
    check_established_files(root, cfg)
    marker = safe(root / "state/exchange/adding.json")
    if marker.exists() and parse_config(marker) == cfg:
        marker.unlink()
    updated = expanded(cfg, ids)
    new = sorted(set(updated["participants"]) - set(cfg["participants"]))
    files = [entry for who in new for entry in participant_files(root, updated, who)]
    if marker.exists():
        require(parse_config(marker) == updated, "Finish the interrupted participant addition first")
    elif new:
        for who in new:
            paths = [root / folder / who for folder in ("state", "material", "inboxes")]
            paths.extend(root / "inboxes" / peer / who for peer in cfg["participants"])
            for path in paths:
                require(path.resolve() == path and not path.exists(), f"Existing participant data: {path}")
        for path, _ in files:
            require(not safe(path).exists(), f"Existing participant data: {path}")
        atomic(marker, encode(updated))
    else:
        return cfg
    for path, data in files:
        if safe(path).exists():
            require(read(path) == data, f"Unexpected data during participant addition: {path}")
        else:
            atomic(path, data)
    if cfg["storage"] == "git":
        from mailbox_history import History
        History(root, setup=True).capture([Store(root, who, updated) for who in new], roster=updated)
    atomic(root / "state/exchange/config.json", encode(updated))
    marker.unlink()
    return updated


def initialize(root, participants, remote=None):
    ids = sorted(participants)
    require(len(ids) >= 2 and len(set(ids)) == len(ids), "Supply at least two distinct participants")
    config = safe(root / "state/exchange/config.json")
    if config.exists():
        cfg = configuration(root)
        require(cfg["participants"] == ids, "Participant mismatch")
        require(cfg == remote if remote else cfg["storage"] not in ("remote", "sync"),
                "Use the original setup command for this remote exchange")
        check_established_files(root, cfg)
        for who in local_writers(cfg):
            store = Store(root, who, cfg)
            with lock(store.directory):
                store.load()
                for sender, boundary in store.boundaries(store.state).items():
                    verified_prefix(boundary, read(store.inbox(sender)))
        return cfg
    marker = safe(config.with_name("setup.json"))
    if marker.exists():
        cfg = parse_config(marker)
        require(cfg == remote if remote else cfg["participants"] == ids and cfg["storage"] == "local",
                "First setup belongs to a different exchange")
    else:
        cfg = remote or {"participants": ids, "version": 1 if len(ids) == 2 else 2,
                         "storage": "local", "exchangeId": uuid.uuid4().hex}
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


def covered(store, counts):
    """Suppress a batch only if every observed stream has a verified intake prefix."""
    if not counts:
        return True
    state = load_current(store.root, store.who, store.exchange_id)
    store.refresh()
    boundaries = store.boundaries(state)
    complete = True
    for sender, size in counts.items():
        boundary = boundaries.get(sender)
        if boundary is None or boundary["through"] < size:
            complete = False
        else:
            verified_prefix(boundary, read(store.inbox(sender)))
    return complete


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
        self.set_roster(cfg)
        self.directory = root / "state" / who
        self.path = self.directory.with_suffix(".json")
        self.snapshot = self.directory.with_suffix(".md")
        self.receipts = self.directory / "receipts.jsonl"
        self.transaction = self.directory / "transaction.json"

    def set_roster(self, cfg):
        require(cfg["exchangeId"] == self.exchange_id and self.who in cfg["participants"],
                "Exchange identity changed")
        self.cfg = cfg
        self.peers = tuple(i for i in cfg["participants"] if i != self.who)
        self.multi = cfg["version"] == 2
        original = initial_roster(cfg)
        # Preserve the original flat paths and implicit peer on old receipts.
        self.pair_peer = None
        if len(original) == 2 and self.who in original:
            self.pair_peer = original[1] if original[0] == self.who else original[0]

    def require_replica(self):
        require(self.cfg["ready"], "Repeat remote setup to finish initialization")
        require(self.who == self.cfg["self"], "Only the bound participant can use this replica")

    def paused(self):
        try:
            (self.directory / "paused.json").lstat()
            return True
        except FileNotFoundError:
            return False

    def require_active(self):
        require(not self.paused(), "SAMS paused. Wait for the owner's explicit resume.")

    def inbox(self, sender):
        require(sender in self.peers, "Unknown sender")
        return log_path(self.root, self.who, None if sender == self.pair_peer else sender)

    def outbox(self, recipient):
        require(recipient in self.peers, "Wrong recipient")
        return log_path(self.root, recipient, None if recipient == self.pair_peer else self.who)

    def destination(self, item):
        return item.get("to", self.pair_peer)

    def sender(self, item):
        return item.get("sender", self.pair_peer)

    def boundaries(self, state):
        intake = state["intake"]
        if not self.multi:
            return {self.peers[0]: intake}
        if self.pair_peer and type(intake.get("through")) is int:
            intake = state["intake"] = {self.pair_peer: intake}
        require(set(intake).issubset(self.peers), "Unexpected sender in intake")
        return intake

    def streams(self, state):
        boundaries = self.boundaries(state)
        for sender in self.peers:
            yield sender, stream_log(self.inbox(sender)), boundaries.get(sender)

    def refresh(self):
        """A concurrent admission can change a pair's intake shape before the participant lock is acquired."""
        cfg = configuration(self.root)
        require(initial_roster(cfg) == initial_roster(self.cfg)
                and set(self.cfg["participants"]) <= set(cfg["participants"]), "Roster changed unexpectedly")
        if self.cfg["storage"] in ("remote", "sync"):
            require(cfg["storage"] == self.cfg["storage"] and cfg["client"] == self.cfg["client"]
                    and cfg["anchor"] == self.cfg["anchor"]
                    and cfg["remote"] == self.cfg["remote"] and cfg["self"] == self.who
                    and cfg["ready"], "Replica binding changed")
        else:
            require(cfg["storage"] == self.cfg["storage"]
                    or (self.cfg["storage"], cfg["storage"]) == ("local", "git"), "Storage changed unexpectedly")
        self.set_roster(cfg)

    def _load_active(self, recover):
        if self.cfg["storage"] not in ("remote", "sync") or self.cfg["ready"]:
            self.refresh()
        return self._read_active(recover)

    def _read_active(self, recover):
        for path in (self.path, self.snapshot, self.receipts):
            require(safe(path).is_file(), f"Missing established file: {path}")
        recovering = safe(self.transaction).exists()
        if recovering:
            require(recover, f"Unfinished transaction for {self.who}. Resume that participant first.")
            self._recover(json.loads(read(self.transaction)))
        self.state = load_current(self.root, self.who, self.exchange_id)
        self.incoming = self.state["incoming"]
        self.outgoing = self.state["outgoing"]
        for sender in self.boundaries(self.state):
            path = safe(self.inbox(sender))
            require(path.is_file(), f"Missing established file: {path}")
        for item in self.incoming.values():
            require(item["status"] in ("pending", "blocked"), "Invalid disposition")
        return recovering

    def load(self, *, recover=True):
        self._load_active(recover)
        self._load_history()

    def verify_stopped(self):
        """Verify the locked configuration even when closed. Never recover writes during a transition."""
        self._read_active(False)
        self._load_history()
        require(not self.outgoing, f"Resolve unfinished publication for {self.who} before closing.")
        for sender, boundary in self.boundaries(self.state).items():
            end = boundary["through"]
            require(type(end) is int and end >= 0, "Invalid intake position")
            _unchanged(self.inbox(sender), boundary["sha256"], end)

    def load_for_check(self):
        """Return True for a verified idle local summary. Otherwise load all evidence for normal intake."""
        if not self._load_active(True) and self._verified_idle():
            return True
        self._load_history()
        return False

    def _receipt_routes(self, destinations):
        # Older writers can change receipts while preserving unknown active-state fields.
        return digest(encode([self.state["receiptsSha256"], sorted(destinations)]))

    def _verified_idle(self):
        proof = self.state.get("receiptRoutesSha256")
        if (self.cfg["storage"] != "local" or self.outgoing or "replicas" in self.state
                or not isinstance(proof, str)):
            return False
        # Rule out arrivals on any stream before reading history. Size alone never proves intake.
        logs = []
        for sender, path, boundary in self.streams(self.state):
            if boundary is None:
                if sender in self.state["intake"] or path.exists():
                    return False
                continue
            through = boundary["through"]
            if type(through) is not int or path.stat().st_size != through:
                return False
            logs.append((path, boundary))
        try:
            destinations = [peer for peer in self.peers if safe(self.outbox(peer)).is_file()]
        except (OSError, RuntimeError, ValueError):
            # Only the full receipts can distinguish an unused route from a damaged one.
            return False
        if proof != self._receipt_routes(destinations):
            return False
        require(_unchanged(self.receipts, self.state["receiptsSha256"]), "Damaged receipts")
        return all(_unchanged(path, boundary["sha256"], boundary["through"]) for path, boundary in logs)

    def _load_history(self):
        data = read(self.receipts)
        self.receipt_hash = hashlib.sha256(data)
        self.receipt_size = len(data)
        require(self.receipt_hash.hexdigest() == self.state["receiptsSha256"], "Damaged receipts")
        self.done = {}
        for line in data.splitlines():
            item = json.loads(line)
            key = (item.pop("direction"), item["id"])
            require(key not in self.done and key[0] in ("incoming", "outgoing"), "Invalid receipt")
            self.done[key] = item
        # No stream exists before the first send. Once recorded, a missing log
        # must never be treated as an invitation to start at byte zero again.
        destinations = {self.destination(item) for (direction, _), item in self.done.items()
                        if direction == "outgoing"}
        destinations.update(self.destination(item) for item in self.outgoing.values())
        if self.pair_peer:
            destinations.add(self.pair_peer)
        self._destinations = destinations
        for recipient in destinations:
            path = safe(self.outbox(recipient))
            require(path.is_file(), f"Missing established file: {path}")
        # A watcher may have imported a complete stream before the first take.
        for sender, record in self.state.get("replicas", {}).items():
            if "through" in record:
                verified_prefix(record, read(self.inbox(sender)))

    def save(self):
        atomic(self.path, encode(sealed(self.state, self.exchange_id, self.who)))

    def settle(self, direction, key, item):
        self.settle_many(direction, {key: item})

    def settle_many(self, direction, items):
        """Commit the active state and a single recoverable tail of new receipts."""
        replace = any((direction, key) in self.done for key in items)
        require(items and (not replace or len(items) == 1), "Replace existing receipts individually")
        for key, item in items.items():
            self.state[direction].pop(key, None)
            self.done[direction, key] = dict(item, id=key)
        change = {"previous": digest(read(self.path))}
        if replace:
            # Re-completion can change a reference. Keep one current receipt per key.
            change["rows"] = [dict(value, direction=d) for (d, _), value in self.done.items()]
            data = b"".join(map(encode, change["rows"]))
            self.receipt_hash = hashlib.sha256(data)
            self.receipt_size = len(data)
        else:
            change["offset"] = self.receipt_size
            rows = [dict(self.done[direction, key], direction=direction) for key in items]
            if len(rows) == 1:
                change["row"] = rows[0]
            else:
                change["append"] = rows
            data = b"".join(map(encode, rows))
            self.receipt_hash.update(data)
            self.receipt_size += len(data)
        self.state["receiptsSha256"] = self.receipt_hash.hexdigest()
        if self.cfg["storage"] == "local":
            if direction == "outgoing":
                self._destinations.update(self.destination(item) for item in items.values())
            self.state["receiptRoutesSha256"] = self._receipt_routes(self._destinations)
        change["state"] = sealed(self.state, self.exchange_id, self.who)
        atomic(self.transaction, encode(change))
        self._finish(change["state"], data, change.get("offset"))

    def _recover(self, change):
        state = change["state"]
        target = unseal(state, self.exchange_id, self.who)
        current = read(self.path)
        if "previous" in change:
            require(current == encode(state) or digest(current) == change["previous"],
                    "Stale recovery transaction")
        if "rows" in change:
            # Older versions also stored a complete replacement on first settlement.
            previous = unseal(json.loads(current), self.exchange_id, self.who)
            require(self.boundaries(previous) == self.boundaries(target)
                    and previous.get("replicas") == target.get("replicas")
                    and digest(read(self.receipts)) in (previous["receiptsSha256"], target["receiptsSha256"]),
                    "Stale receipt replacement")
            data = b"".join(map(encode, change["rows"]))
            require(digest(data) == state["receiptsSha256"], "Invalid recovery transaction")
            self._finish(state, data, None)
            return

        # A crash can leave any prefix, including whole rows and part of the next.
        data = read(self.receipts)
        start = change["offset"]
        if "append" in change:
            rows = change["append"]
            require("row" not in change and isinstance(rows, list) and len(rows) > 1, "Invalid receipt append")
            tail = b"".join(map(encode, rows))
        else:
            tail = encode(change["row"])
        require("previous" in change and type(start) is int and 0 <= start <= len(data)
                and tail.startswith(data[start:]) and digest(data[:start] + tail) == state["receiptsSha256"],
                "Damaged receipt prefix or conflicting tail")
        self._finish(state, tail[len(data)-start:], len(data))

    def _finish(self, state, data, offset):
        if offset is None:
            atomic(self.receipts, data)
        else:
            append_receipt(self.receipts, offset, data)
        atomic(self.path, encode(state))
        self.transaction.unlink()
        sync_directory(self.directory)
