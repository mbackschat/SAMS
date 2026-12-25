"""Pin one local writer and follow immutable admissions in a replicated folder."""

from argparse import ArgumentTypeError
from functools import lru_cache
import json
import re
import uuid

from mailbox_store import (atomic, check_established_files, check_invited_roster, digest, encode, initial_roster,
                           initialize, parse_config, require, safe, validate_config)
from mailbox_sync_io import bind_folder, check_folder, inventory, publish, read_record, sync_folder
from watch_inbox import participant_id


LIMIT = 65536
ROSTER = re.compile(r"roster-([0-9]{8})-([0-9a-f]{64})\.json")
CLAIM_PREFIX = re.compile(r"claim-[0-9a-f]{64}-")
CLAIM = re.compile(CLAIM_PREFIX.pattern + r"[0-9a-f]{64}\.json")


class Writers(dict):
    """Only verified writers may deliver. An unclaimed ID can still receive offline sends."""

    def __init__(self):
        super().__init__()
        self.blocked = set()


@lru_cache(maxsize=256)
def cached_metadata(folder, name, signature):
    """Reuse only immutable membership bytes from an unchanged file in this watcher."""
    return read_record(folder, name, LIMIT)


def metadata(cfg, files, name):
    folder = sync_folder(cfg)
    signature = files[name]
    return cached_metadata(folder, name, signature) if signature else read_record(folder, name, LIMIT)


def decode(data, *keys):
    try:
        record = json.loads(data)
        return tuple(record[k] for k in keys)
    except (RecursionError, TypeError, KeyError, ValueError) as error:
        raise ValueError("Malformed sync membership record") from error


def manifest(cfg):
    return encode(dict(format="sams-sync-1", exchangeId=cfg["exchangeId"],
                       participants=initial_roster(cfg), creator=cfg["creator"],
                       client=cfg["claims"][cfg["creator"]]))


def declaration(cfg, who, client):
    return encode(dict(format="sams-claim-1", anchor=cfg["anchor"], who=who, client=client))


def claim_prefix(who):
    return "claim-" + digest(who.encode()) + "-"


def addition(cfg, ids):
    revisions = cfg["revisions"]
    return encode(dict(format="sams-roster-1", anchor=cfg["anchor"], creator=cfg["creator"],
                       client=cfg["claims"][cfg["creator"]], revision=len(revisions) + 1,
                       previous=revisions[-1]["hash"] if revisions else cfg["anchor"], add=ids))


def verify_ids(ids):
    try:
        require(isinstance(ids, list) and ids and all(isinstance(i, str) and participant_id(i) for i in ids)
                and ids == sorted(set(ids)), "Invalid membership list")
    except ArgumentTypeError as error:
        raise ValueError("Invalid participant name") from error


def extend(cfg, ids, checksum):
    verify_ids(ids)
    require(set(ids).isdisjoint(cfg["participants"]), "Roster must only add new participants")
    return dict(cfg, version=2, initialParticipants=initial_roster(cfg),
                participants=sorted(cfg["participants"] + ids),
                revisions=cfg["revisions"] + [dict(hash=checksum, add=ids)])


def follow(cfg, files, issues):
    """Keep earlier routes usable through gaps, but never choose between competing histories."""
    seen = {}
    for name in files:
        match = ROSTER.fullmatch(name)
        if match:
            revision = int(match[1])
            require(revision and revision not in seen, "Competing or invalid roster revisions")
            seen[revision] = name
        elif name.startswith(("roster-", "manifest")) and name != "manifest.json":
            if name.lower().endswith(".owncloud"):
                issues.append("SYNC_PENDING\tDownload the sync membership records.")
            else:
                raise ValueError("Unexpected manifest or roster copy. Preserve and inspect both versions.")
    for revision, record in enumerate(cfg["revisions"], 1):
        name = seen.pop(revision, None)
        data = None
        if name is not None:
            require(name.endswith(record["hash"] + ".json"), "Roster revision changed")
            try:
                data = metadata(cfg, files, name)
            except OSError:
                pass
        if data is None:
            require(cfg["ready"], "Wait for the approved roster before joining")
            issues.append("SYNC_PENDING\tPreviously verified roster revision unavailable")
        else:
            require(digest(data) == record["hash"], "Roster record changed")
    if issues:
        return cfg
    while seen:
        revision = len(cfg["revisions"]) + 1
        name = seen.get(revision)
        if not name:
            issues.append("SYNC_PENDING\tWaiting for the previous roster revision")
            break
        try:
            data = metadata(cfg, files, name)
        except OSError:
            issues.append("SYNC_PENDING\tRoster unavailable. Check folder access and downloads.")
            break
        checksum = digest(data)
        if not name.endswith(checksum + ".json"):
            issues.append("SYNC_PENDING\tIncomplete roster. Check synchronization.")
            break
        ids, = decode(data, "add")
        require(data == addition(cfg, ids), "Wrong roster creator, exchange or predecessor")
        if not cfg["joining"]:
            require(cfg.get("adding") == ids, "Unexpected roster change outside the creator's SAMS folder")
            break
        cfg = extend(cfg, ids, checksum)
        del seen[revision]
    return cfg


def writers(cfg, files, issues):
    visible = Writers()
    by_prefix = {claim_prefix(who): [] for who in cfg["participants"]}
    for name in files:
        if name.startswith("claim-"):
            match = CLAIM_PREFIX.match(name)
            prefix = match[0] if match else None
            if prefix in by_prefix:
                by_prefix[prefix].append(name)
            elif CLAIM.fullmatch(name) or name.lower().endswith(".owncloud"):
                issues.append("SYNC_PENDING\tWaiting for the writer's roster revision")
            else:
                issues.append("SYNC_BLOCKED\tUnexpected writer declaration name")
    for who in cfg["participants"]:
        names = by_prefix[claim_prefix(who)]
        if not names:
            if who in cfg["claims"]:
                issues.append(f"SYNC_PENDING\tWaiting for writer declaration for {who}")
            continue
        visible.blocked.add(who)
        try:
            if any(name.lower().endswith(".owncloud") for name in names):
                issues.append(f"SYNC_PENDING\tDownload the writer declaration for {who}")
                continue
            require(len(names) == 1, "Competing writers")
            name, = names
            require(CLAIM.fullmatch(name), "Unexpected writer declaration name")
            data = metadata(cfg, files, name)
            if not name.endswith(digest(data) + ".json"):
                require(who not in cfg["claims"], "Writer declaration changed")
                issues.append(f"SYNC_PENDING\tIncomplete writer declaration for {who}")
                continue
            client, = decode(data, "client")
            require(isinstance(client, str) and re.fullmatch("[a-f0-9]{32}", client)
                    and declaration(cfg, who, client) == data
                    and cfg["claims"].get(who, client) == client, "Writer identity changed")
        except OSError:
            issues.append(f"SYNC_PENDING\tWriter declaration unavailable for {who}")
        except ValueError:
            issues.append(f"SYNC_BLOCKED\tInvalid or competing writer for {who}. Check the original SAMS folders.")
        else:
            visible[who] = client
            visible.blocked.remove(who)
    return visible


def save(root, cfg):
    atomic(root / "state/exchange/config.json", encode(validate_config(cfg)))


def refresh(root, cfg, files, *, persist=True):
    folder = sync_folder(cfg)
    data = read_record(folder, "manifest.json", LIMIT)
    require(digest(data) == cfg["anchor"] and data == manifest(cfg), "Sync manifest changed")
    issues = []
    # Resolve a named root once per scan, even with many writer declarations.
    updated = follow(dict(cfg, remote=str(folder)), files, issues)
    claims = writers(updated, files, issues)
    updated["remote"] = cfg["remote"]
    if cfg["joining"] and not cfg["ready"]:
        require(cfg["creator"] in claims, "Wait for the creator's verified writer declaration")
    updated = dict(updated, claims={**updated["claims"], **claims})
    if persist and updated != cfg:
        save(root, updated)
    return updated, claims, issues


def verify_invitation(cfg, token):
    members = list(initial_roster(cfg))
    if token != cfg["anchor"]:
        for revision in cfg["revisions"]:
            members.extend(revision["add"])
            if token == cfg["anchor"] + "." + revision["hash"]:
                break
        else:
            raise ValueError("Check invitation fingerprint and wait for roster synchronization")
    require(cfg["self"] in members, "Get the creator's current invitation for this ID")


def new_config(who, folder, files, *, token=None, participants=None):
    """Validate a proposed replica in memory before any local or synced writes."""
    cfg = dict(storage="sync", remote=str(folder), ready=False, self=who,
               client=uuid.uuid4().hex, joining=token is not None, revisions=[])
    if cfg["joining"]:
        data = read_record(folder, "manifest.json", LIMIT)
        require(token.split(".")[0] == digest(data), "Exchange fingerprint mismatch")
        creator, client, ids, exchange = decode(data, "creator", "client", "participants", "exchangeId")
        verify_ids(ids)
        require(len(ids) >= 2 and creator in ids, "Invalid manifest roster")
        cfg.update(anchor=digest(data), creator=creator, participants=ids,
                   claims={creator: client}, exchangeId=exchange)
        require(data == manifest(cfg), "Invalid sync manifest")
        cfg = follow(cfg, files, [])
        verify_invitation(cfg, token)
        require(creator in writers(cfg, files, []), "Wait for the creator's verified writer declaration")
        require(who != creator and not any(n.startswith(claim_prefix(who)) for n in files),
                "ID already claimed. Resume the original SAMS folder.")
        cfg["claims"][who] = cfg["client"]
    else:
        require(not files, "Choose an empty dedicated sync folder")
        cfg.update(creator=who, claims={who: cfg["client"]},
                   exchangeId=uuid.uuid4().hex, participants=sorted(participants))
        require(len(manifest(cfg)) <= LIMIT, "Initial roster is too large")
        cfg["anchor"] = digest(manifest(cfg))
    cfg["version"] = 1 if len(cfg["participants"]) == 2 else 2
    return validate_config(cfg)


def ready(cfg):
    token = cfg["anchor"]
    if cfg["revisions"]:
        token += "." + cfg["revisions"][-1]["hash"]
    print("READY", *cfg["participants"], "sync", token, sep="\t")


def setup(root, args):
    require(args.who, "Sync folder setup requires --self")
    expected = getattr(args, "expected_roster", None)
    config = safe(root / "state/exchange/config.json")
    marker = safe(config.with_name("setup.json"))
    existing = config if config.exists() else marker
    cfg = parse_config(existing) if existing.exists() else None
    folder = args.sync_folder.expanduser().absolute()
    location = bind_folder(folder, getattr(args, "sync_root", None), root)
    check_folder(root, folder)
    files = inventory(folder)
    if cfg is not None:
        require(cfg["storage"] == "sync" and cfg["self"] == args.who and cfg["remote"] == location
                and cfg["joining"] == (args.command == "join"), "Use the original setup command")
        if cfg["joining"]:
            verify_invitation(cfg, args.exchange)
        else:
            require(initial_roster(cfg) == sorted(args.participants), "Participant mismatch")
    elif args.command == "join":
        cfg = new_config(args.who, folder, files, token=args.exchange)
        check_invited_roster(cfg, expected)
    else:
        cfg = new_config(args.who, folder, files, participants=args.participants)
    cfg["remote"] = location
    initialize(root, cfg["participants"], remote=cfg)
    if not cfg["ready"]:
        if cfg["joining"]:
            # A setup marker preserves the writer ID, but the provider can lose
            # the declaration or admission between attempts to publish it.
            files = inventory(folder)
            cfg, _, _ = refresh(root, cfg, files, persist=False)
            check_invited_roster(cfg, expected)
        else:
            if "manifest.json" not in files:
                require(not files, "Sync folder is no longer empty")
                publish(root, folder, "manifest.json", manifest(cfg))
            require(read_record(folder, "manifest.json", LIMIT) == manifest(cfg), "Sync manifest changed")
        claim = declaration(cfg, args.who, cfg["client"])
        prefix = claim_prefix(args.who)
        name = prefix + digest(claim) + ".json"
        require(all(n == name or not n.startswith(prefix) for n in files), "Competing writer declaration")
        publish(root, folder, name, claim, cfg["anchor"])
    cfg, claims, _ = refresh(root, cfg, inventory(folder))
    check_invited_roster(cfg, expected)
    require(claims.get(args.who) == cfg["client"], "Verify this writer declaration before resuming")
    if not cfg["ready"]:
        cfg["ready"] = True
        save(root, cfg)
    ready(cfg)


def add(root, cfg, ids):
    require(cfg["ready"] and not cfg["joining"], "Add participants from the creator's SAMS folder")
    check_established_files(root, cfg)
    folder = sync_folder(cfg)
    check_folder(root, folder)
    cfg, claims, issues = refresh(root, cfg, inventory(folder))
    require(cfg["self"] in claims and not issues, "Resolve sync membership warnings before adding participants")
    new = sorted(set(ids) - set(cfg["participants"]))
    require(cfg.get("adding", new) == new, "Repeat the interrupted participant addition first")
    if new:
        data = addition(cfg, new)
        require(len(data) <= LIMIT, "Admission too large")
        checksum = digest(data)
        updated = extend(cfg, new, checksum)
        updated.pop("adding", None)
        save(root, dict(cfg, adding=new))
        name = f"roster-{len(updated['revisions']):08d}-{checksum}.json"
        publish(root, folder, name, data, cfg["anchor"])
        cfg, claims, issues = refresh(root, updated, inventory(folder))
        require(cfg["self"] in claims and not issues, "Verify published roster and repeat the addition")
        save(root, cfg)
    ready(cfg)
