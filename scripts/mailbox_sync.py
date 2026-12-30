"""Reconcile immutable cloud records with one private SAMS replica."""

from collections import defaultdict
from contextlib import ExitStack
from datetime import datetime, timezone
import json
import os
import re
import sys
import time

from mailbox_entries import entry_id, mark
from mailbox_send import can_complete, reconcile, send
from mailbox_store import (Busy, atomic, digest, encode, imported_boundary, lock, read, require,
                           sealed, stream_log, unseal, verified_prefix)
from mailbox_sync_io import check_folder, folder_signature, inventory, publish, read_record, sync_folder
from mailbox_sync_members import refresh
from mailbox_wire import decode_message, envelope_name, export_message, install_files, publications


MAX_BYTES = 8 * 1024**2
RECORD_LIMIT = 12 * 1024**2
RECORD = re.compile(r"(msg|ack)-([0-9a-f]{24})-([0-9]{20})-([0-9a-f]{64})\.json")
ERRORS = (OSError, ValueError, KeyError, TypeError, RecursionError, AttributeError, RuntimeError)


def validate_names(names):
    require(len(names) <= 16, "At most 16 attachments in a synced message")
    for name in names:
        require(re.fullmatch(r"[a-zA-Z0-9_.-]{1,120}", name)
                and not name.endswith(".")
                and not re.fullmatch(r"con|prn|aux|nul|com[1-9]|lpt[1-9]", name.split(".")[0], re.I),
                "Use portable attachment names. See docs/SYNC.md")


def ledger(store):
    data = json.loads(read(store.directory / "sync.json"))
    return unseal(data, store.exchange_id, store.who)


def confirmations(store):
    try:
        return ledger(store)["sent"]
    except ERRORS:
        print("SYNC_BLOCKED\tVerify the original local sync.json before retrying.", file=sys.stderr)
        return None


def transport(records, mid):
    if records is None:
        return "UNCONFIRMED"
    return "IMPORTED" if records.get(mid, {}).get("confirmed") else "QUEUED"


def local_queue(store, details, *, summary):
    records = confirmations(store)
    pending = []
    oldest = None
    for _, mid, item in publications(store):
        if transport(records, mid) != "IMPORTED":
            pending.append((mid, store.destination(item) if records is not None else None))
            oldest = min(oldest or item["stamp"], item["stamp"])
    rows = []
    if details:
        if oldest:
            stamp = datetime.strptime(oldest, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            age = max(0, int(time.time() - stamp.timestamp()))
            rows.append(f"OLDEST_QUEUED\t{age}")
            if age >= 120:
                print("SYNC_PENDING\tNo verified import acknowledgement yet. Delay location unknown. "
                      "Keep the ID. Do not resend. See docs/SYNC.md", file=sys.stderr)
        if summary:
            replies = [(key, item["finalReply"]) for key, item in store.incoming.items() if "finalReply" in item]
            for key, mid in replies[:10]:
                rows.append(f"FINAL_REPLY\t{key}\t{mid}\t{transport(records, mid)}")
            if len(replies) > 10:
                rows.append(f"MORE\t{len(replies) - 10}")
    for row in rows:
        print(row)
    return pending, sum(len(row) + 1 for row in rows)


def expected_files(records, entries):
    expected = {}
    for offset, line in entries:
        item = records[str(offset)]
        require(item["id"] == entry_id(line), "Sync import disagrees with local log")
        expected[offset] = item["files"]
    return expected


def verify_final(store, key, item, sent, logs):
    mid = item["finalReply"]
    reply = store.done.get(("outgoing", mid))
    peer = store.sender(item)
    require(reply and reply["status"] == "published" and store.destination(reply) == peer,
            "Final reply publication changed")
    name = key + ".md"
    require(digest(read(store.inbox(peer).parent / name)) == item["files"][name], "Reply target changed")
    envelope = export_message(store, reply, logs)
    require(digest(message(store.cfg, store.who, peer, store.cfg["client"], envelope)) == sent[mid]["sha"],
            "Final reply differs from confirmed message")


def publish_message(store, args, source, binding):
    """Commit first, then release the participant lock before contacting the provider."""
    if binding:
        binding.validate(store)
    if args.to and args.to not in store.peers:
        synchronize(store)
    with lock(store.directory, timeout=31):
        if binding:
            binding.validate(store)
        store.require_active()
        store.load()
        reconcile(store)
        _, mid, path = send(store, args, source)
        if args.complete:
            original = store.incoming.get(args.reply_to)
    verified = synchronize(store)
    with lock(store.directory, timeout=31):
        store.load()
        sent = confirmations(store)
        delivered = transport(sent, mid) == "IMPORTED"
        print("SENT" if delivered else "QUEUED", mid, path, sep="\t")
        if not delivered and not args.complete and args.reply_to and not store.sync_issues:
            print("Intermediate reply queued. An open request stays open. Keep the ID and watcher. "
                  "No polling or resend.", file=sys.stderr)
        if args.complete:
            request = store.incoming.get(args.reply_to) or store.done.get(("incoming", args.reply_to))
            if not delivered:
                if store.sync_issues:
                    print("Resolve sync warnings first. Keep the reply ID. Do not resend.", file=sys.stderr)
                elif (request and request.get("completeOnImport") and request["status"] == "pending"
                        and request.get("finalReply") == mid):
                    print("Report queued, request pending. Keep the reply ID and watcher running. "
                          "SAMS automatically completes on verified import and records the reply ID on the request. "
                          "No lookups, polling, manual mark or resend. Stop work on this request only. "
                          "Continue independent authorized work.",
                          file=sys.stderr)
                else:
                    print("Check request status before retrying with identical input.", file=sys.stderr)
                return
            if binding:
                binding.validate(store)
            require(request and request.get("finalReply") == mid and can_complete(store, args.reply_to, request)
                    and (request["status"] == "completed" or request == original),
                    "Request changed while confirming. Check status.")
            if request["status"] != "completed":
                require(not request.get("completeOnImport"), "Completion pending. Resolve sync warnings before retry.")
                require(verified.get(args.reply_to) == mid, "Verify the current import acknowledgement before retry.")
                verify_final(store, args.reply_to, request, sent, {})
                mark(store, args.reply_to, "completed", mid)
            print("MARKED", args.reply_to, "completed", sep="\t")


def route(sender, recipient):
    return digest(encode([sender, recipient]))[:24]


def filename(kind, key, offset, checksum):
    return f"{kind}-{key}-{offset:020d}-{checksum}.json"


def message(cfg, sender, recipient, client, envelope):
    return encode(dict(format="sams-message-1", exchange=cfg["anchor"], sender=sender,
                       recipient=recipient, client=client, envelope=envelope))


def acknowledgement(cfg, sender, recipient, client, record, offset):
    return encode(dict(format="sams-ack-1", exchange=cfg["anchor"], sender=sender, recipient=recipient,
                       client=client, message=record["sha"], id=record["id"], offset=offset))


def decode(cfg, sender, client, offset, data):
    recipient = cfg["self"]
    payload = json.loads(data)["envelope"]
    require(data == message(cfg, sender, recipient, client, payload), "Wrong writer, exchange or recipient")
    require(set(payload) == {"before", "line", "files"} and set(payload["before"]) == {"through", "sha256"}
            and len(payload["line"].encode()) <= 16384 and len(payload["files"]) <= 17, "Invalid envelope")
    mid = entry_id(payload["line"].encode())
    before, line, files = decode_message(encode(payload), sender, recipient, envelope_name(recipient, offset, mid))
    validate_names([key[len(mid)+1:] for key in files if key != mid + ".md"])
    require(sum(map(len, files.values())) <= MAX_BYTES, "Oversized synced message")
    return mid, before, line, files


class Pending(OSError):
    """A missing dependency can arrive during a later reconciliation."""


def warning(error):
    if isinstance(error, Busy):
        return "SYNC_PENDING\tAnother local operation is active. Retry with the same ID."
    if isinstance(error, Pending):
        return f"SYNC_PENDING\t{error}. Check both clients. See docs/SYNC.md"
    if isinstance(error, PermissionError):
        return "SYNC_PENDING\tAccess denied. Check agent and OS access to both folders. See docs/SYNC.md"
    if isinstance(error, FileNotFoundError):
        return "SYNC_PENDING\tMissing path. Check sync location and downloads. Do not recreate the conversation. See docs/SYNC.md"
    if isinstance(error, OSError):
        return "SYNC_PENDING\tCheck folder access, available space and downloads. See docs/SYNC.md"
    reason = str(error) if type(error) is ValueError else "Invalid sync record"
    return f"SYNC_BLOCKED\t{reason}. Preserve the originals. See docs/SYNC.md"


class Exchange:
    """One reconciliation holds the SAMS folder lock, with short participant locks only for local changes."""

    def __init__(self, store):
        self.store = store
        store.refresh()
        self.folder = sync_folder(store.cfg)
        check_folder(store.root, self.folder)
        self.files = inventory(self.folder)
        self.cfg, self.claims, self.issues = refresh(store.root, store.cfg, self.files)
        self.who = store.who
        if self.who not in self.claims and self.who not in self.claims.blocked:
            raise Pending("Waiting for this writer declaration")
        require(self.claims.get(self.who) == self.cfg["client"], "Verify this writer declaration")
        with lock(store.directory, timeout=5):
            store.load()
            reconcile(store)
            self.records = ledger(store)
        self.original = encode(self.records)
        self.reserved = {item["finalReply"]: key for key, item in store.incoming.items()
                         if "finalReply" in item and item["status"] == "pending"}
        self.ready = {}
        self.conflicts = set()
        self.routes = defaultdict(lambda: defaultdict(list))
        for name in self.files:
            match = RECORD.fullmatch(name)
            if match:
                kind, key, offset, checksum = match.groups()
                self.routes[kind, key][int(offset)].append(checksum)
            elif name.lower().endswith(".owncloud"):
                self.issues.append("SYNC_PENDING\tMake this conversation available offline.")
            elif not name.startswith(("claim-", "roster-", "manifest")):
                prefix = re.match(r"(msg|ack)-([0-9a-f]{24})-", name)
                if prefix:
                    self.conflicts.add(prefix[2])
                self.issues.append("SYNC_BLOCKED\tUnrecognized file. Check for provider conflict copies.")

    def save(self):
        data = encode(self.records)
        if data != self.original:
            store = self.store
            atomic(store.directory / "sync.json", encode(sealed(self.records, store.exchange_id, self.who)))
            self.original = data

    def verify(self, name, checksum, record, kind):
        signature = list(self.files[name])
        if signature and record.get(kind) == signature:
            return
        data = read_record(self.folder, name, RECORD_LIMIT if kind == "msg" else 4096)
        if digest(data) != checksum:
            if kind in record:
                raise ValueError("Verified record changed")
            raise Pending("Incomplete record")
        record[kind] = signature

    def put(self, name, data):
        publish(self.store.root, self.folder, name, data, self.cfg["anchor"])

    def exports(self, peer, items):
        key = route(self.who, peer)
        if key in self.conflicts:
            return
        logs = {}
        messages = self.routes["msg", key]
        acks = self.routes["ack", key]
        sent = self.records["sent"]
        for mid, item in items:
            offset = item["before"]["through"]
            record = sent.get(mid)
            if record is None or (not messages[offset] and not record.get("confirmed")):
                data = message(self.cfg, self.who, peer, self.cfg["client"], export_message(self.store, item, logs))
                checksum = digest(data)
                record = sent.setdefault(mid, dict(id=mid, sha=checksum))
                require(record["sha"] == checksum, "Local publication changed")
                if not messages[offset]:
                    self.put(filename("msg", key, offset, checksum), data)
            if messages[offset]:
                require(messages[offset] == [record["sha"]], "Competing exported messages")
                self.verify(filename("msg", key, offset, record["sha"]), record["sha"], record, "msg")
            if acks[offset]:
                if peer not in self.claims:
                    raise Pending("Waiting for writer")
                data = acknowledgement(self.cfg, self.who, peer, self.claims[peer], record, offset)
                checksum = digest(data)
                require(acks[offset] == [checksum], "Conflicting import acknowledgement")
                self.verify(filename("ack", key, offset, checksum), checksum, record, "ack")
                record["confirmed"] = True
                if mid in self.reserved:
                    self.ready[self.reserved[mid]] = mid

    def finish_replies(self):
        """Recover even if the previous sync stopped just after persisting the acknowledgement."""
        store = self.store
        sent = self.records["sent"]
        if not self.ready:
            return
        with lock(store.directory, timeout=5):
            store.load()
            logs = {}
            for key, mid in self.ready.items():
                item = store.incoming.get(key)
                if (not item or item.get("completeOnImport") is not True or item.get("finalReply") != mid
                        or not can_complete(store, key, item)):
                    continue
                try:
                    verify_final(store, key, item, sent, logs)
                except ERRORS as error:
                    self.issues.append(warning(error))
                    continue
                mark(store, key, "completed", mid)

    def acknowledge(self, sender, key, offset, record, *, fresh=False):
        data = acknowledgement(self.cfg, sender, self.who, self.cfg["client"], record, offset)
        checksum = digest(data)
        name = filename("ack", key, offset, checksum)
        acks = self.routes["ack", key][offset]
        if acks:
            require(acks == [checksum], "Competing acknowledgement")
            self.verify(name, checksum, record, "ack")
        else:
            if not fresh:
                for file, expected in record["files"].items():
                    try:
                        actual = digest(read(self.store.inbox(sender).parent / file))
                    except FileNotFoundError:
                        from mailbox_retirement import archived
                        actual, _ = archived(self.store, sender, record["id"], file)
                    require(actual == expected, "Cannot repair acknowledgement for changed local payload")
            self.put(name, data)

    def install(self, sender, records, batch):
        store = self.store
        with lock(store.directory, timeout=5):
            store.load()
            path = stream_log(store.inbox(sender))
            original = read(path) if path.exists() else b""
            through = imported_boundary(store.state, sender)["through"]
            log = original[:through]
            for offset, record, before, line, files in batch:
                require(verified_prefix(before, log) == offset == len(log), "Conflicting import boundary")
                log += line
            require(log.startswith(original), "Local log disagrees with interrupted import")
            for _, _, _, _, files in batch:
                install_files(path, files)
            if original != log:
                atomic(path, log)
            # A crash before this boundary commits leaves an invisible tail.
            # Replay must verify the same log and payloads before acknowledging.
            records.update({str(offset): record for offset, record, *_ in batch})
            self.save()
            store.state.setdefault("replicas", {})[sender] = dict(through=len(log), sha256=digest(log))
            store.save()

    def imports(self, peer):
        key = route(peer, self.who)
        messages = self.routes["msg", key]
        records = self.records["received"].get(peer, {})
        if key in self.conflicts or (not messages and not records):
            return
        if peer not in self.claims:
            raise Pending("Waiting for writer")
        self.records["received"][peer] = records
        through = imported_boundary(self.store.state, peer)["through"]
        batch = []
        used = {item["id"]: int(offset) for offset, item in records.items()}
        committed = through
        size = 0
        for offset in sorted(set(messages) | set(map(int, records))):
            require(len(messages[offset]) <= 1, "Competing messages at one offset")
            prior = records.get(str(offset))
            if prior and messages[offset]:
                require(messages[offset] == [prior["sha"]], "Changed accepted message")
            if offset < committed:
                require(prior, "Unexpected earlier message offset")
                if messages[offset]:
                    self.verify(filename("msg", key, offset, prior["sha"]), prior["sha"], prior, "msg")
                self.acknowledge(peer, key, offset, prior)
                continue
            if offset != through or not messages[offset]:
                self.issues.append(warning(Pending("Waiting for earlier message")))
                break
            checksum, = messages[offset]
            name = filename("msg", key, offset, checksum)
            try:
                data = read_record(self.folder, name, RECORD_LIMIT)
                if digest(data) != checksum:
                    raise Pending("Incomplete message")
                mid, before, line, files = decode(self.cfg, peer, self.claims[peer], offset, data)
                require(used.setdefault(mid, offset) == offset, "Reused message ID")
            except ERRORS as error:
                self.issues.append(warning(error))
                break
            record = dict(id=mid, sha=checksum, msg=list(self.files[name]),
                          files={filename: digest(raw) for filename, raw in files.items()})
            batch.append((offset, record, before, line, files))
            through += len(line)
            size += len(data)
            if len(batch) >= 32 or size >= RECORD_LIMIT:
                if through in messages:
                    self.issues.append("SYNC_PENDING\tBacklog remaining. Continue synchronization.")
                break
        if batch:
            self.install(peer, records, batch)
            for offset, record, *_ in batch:
                self.acknowledge(peer, key, offset, record, fresh=True)

    def run(self):
        outgoing = defaultdict(list)
        for _, mid, item in publications(self.store):
            outgoing[self.store.destination(item)].append((mid, item))
        for peer in self.store.peers:
            if peer in self.claims.blocked:
                continue
            for operation, args in ((self.imports, (peer,)), (self.exports, (peer, outgoing[peer]))):
                try:
                    operation(*args)
                except ERRORS as error:
                    self.issues.append(warning(error))
        self.save()
        self.finish_replies()
        return self.issues


def verify_move(store, candidate, folder):
    """Check the existing writer and its durable transport history without repairing the destination."""
    from mailbox_audit import inspect_indexes, inspect_membership, inspect_payload
    from mailbox_sync_members import CLAIM, ROSTER

    check_folder(store.root, folder)
    files = inventory(folder)
    claims, issues = inspect_membership(store, candidate, files)
    require(not issues, "Wait for all roster and writer declarations. Resolve conflicts before moving.")
    available = {}
    for name in files:
        if name == "manifest.json" or CLAIM.fullmatch(name) or ROSTER.fullmatch(name):
            continue
        match = RECORD.fullmatch(name)
        require(match, "Unexpected file. Resolve placeholders and conflicts before rebinding.")
        kind, key, offset, checksum = match.groups()
        slot = kind, key, int(offset)
        require(slot not in available, "Competing sync records")
        available[slot] = checksum

    def verify(sender, recipient, offset, record, confirmed):
        key = route(sender, recipient)
        for kind in ("msg", "ack"):
            found = available.get((kind, key, offset))
            if kind == "ack" and not confirmed and not found:
                continue
            checksum = record["sha"] if kind == "msg" else digest(
                acknowledgement(candidate, sender, recipient, claims[recipient], record, offset))
            require(found == checksum, "Missing or conflicting sync history. Wait for the complete folder.")
            data = read_record(folder, filename(kind, key, offset, checksum), RECORD_LIMIT if kind == "msg" else 4096)
            require(digest(data) == checksum, "Changed sync history")

    records = ledger(store)
    for sender, mid, parent, payloads in inspect_indexes(store, records):
        inspect_payload(store, sender, mid, parent, payloads)
    for sender, stream in records["received"].items():
        for offset, record in stream.items():
            verify(sender, store.who, int(offset), record, True)
    for _, mid, item in publications(store):
        record = records["sent"].get(mid)
        if record:
            verify(store.who, store.destination(item), item["before"]["through"], record, record.get("confirmed"))
    require(inventory(folder) == files, "Sync folder changed during verification. Wait for sync to settle.")


def rebind(store, args):
    from mailbox_access import check_state_writes, write_probe
    from mailbox_audit import inspect_material
    from mailbox_store import configuration
    from mailbox_sync_io import bind_folder, bounded_probe
    from mailbox_sync_members import save
    from watch_inbox import live_record, watcher_status

    root = store.root
    folder = args.sync_folder.expanduser().absolute()
    # A synced send releases the writer lock between local commit and
    # transport confirmation. Its folder binding must span both phases.
    with lock(root), lock(root / "state/exchange"), lock(store.directory), ExitStack() as locks:
        store.load(recover=False)
        require(not (root / ".sams-upgrade").exists() and not live_record(root / ".sams-maintenance")
                and "adding" not in store.cfg and not store.outgoing, "Finish interrupted work before moving")
        require(watcher_status(store)["state"] == "stopped", "Stop this replica's watcher before rebinding")
        for name in ("watcher.lock", "claude-waiter.lock"):
            slot = store.directory / name
            require(slot.resolve() == slot, "Unexpected watcher lock link")
            if args.apply and name == "watcher.lock":
                slot.mkdir(exist_ok=True)
            if slot.exists():
                require(slot.is_dir(), "Invalid watcher lock directory")
                locks.enter_context(lock(slot))
        old = sync_folder(store.cfg, previous_root=args.previous_root)
        identity = folder_signature(folder)[:2]
        def check_original():
            try:
                existing = folder_signature(old)[:2]
            except FileNotFoundError:
                return
            require(existing == identity, "The original sync folder still exists. Do not fork this exchange.")

        check_original()
        candidate = dict(store.cfg, remote=bind_folder(folder, args.sync_root, root))
        if args.apply:
            check_state_writes(store)
            write_probe(root / "inboxes")
            inspect_material(store)
            blocked = sum(item["status"] == "blocked" for item in store.incoming.values())
            if blocked:
                print("WARN", "BLOCKED", blocked, "Review status before resuming.", sep="\t")
        verify_move(store, candidate, folder)
        require(bounded_probe(folder, lambda path: os.access(path, os.W_OK)), "Check write access before rebinding")
        if args.apply:
            check_original()
            require(sync_folder(candidate) == folder and folder_signature(folder)[:2] == identity,
                    "Destination changed during verification")
            try:
                save(root, candidate)
                # The root mapping and sync directory can change independently of our replica locks.
                installed = configuration(root)
                require(installed == candidate and sync_folder(installed) == folder
                        and folder_signature(folder)[:2] == identity, "Binding changed")
                check_original()
            except ERRORS as error:
                raise ValueError(f"Rebind may have been saved. Keep monitoring paused. Verify the destination "
                                 f"and run doctor --self {store.who} --audit before retrying.") from error
            print("OK\tREBIND\tLocal access, records and target checked. Transfer untested. No rechecks.")
        print("REBOUND" if args.apply else "VERIFIED", store.who, candidate["anchor"], sep="\t")


def synchronize(store, *, watch=False):
    verified = {}
    try:
        with lock(store.root):
            exchange = Exchange(store)
            issues = exchange.run()
            verified = exchange.ready
    except ERRORS as error:
        issues = [warning(error)]
    issues = tuple(dict.fromkeys(issues))
    if not watch or issues != getattr(store, "sync_issues", ()):
        for issue in issues[:5]:
            print(issue, file=sys.stderr, flush=True)
    store.sync_issues = issues
    return verified


def watcher_sync(store):
    """Amortize full scans while still catching replacements and missing events."""
    try:
        signal = (folder_signature(sync_folder(store.cfg)), store.receipts.stat().st_mtime_ns)
    except ERRORS:
        signal = None
    now = time.monotonic()
    if signal != getattr(store, "sync_signal", None) or now >= getattr(store, "sync_due", 0):
        store.sync_signal = signal
        synchronize(store, watch=True)
        store.sync_due = now + (5 if store.sync_issues else 30)
