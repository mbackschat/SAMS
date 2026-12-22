"""Exchange direct messages via a dedicated remote with one branch per writer."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import uuid

from mailbox_access import GUIDE
from mailbox_git import Repository
from mailbox_send import reconcile
from mailbox_store import (Store, atomic, check_invited_roster, encode, expanded, initial_roster, initialize, lock,
                           parse_config, require, safe, validate_config)
from mailbox_wire import export_messages, import_messages, pending_messages


class Offline(RuntimeError):
    """Network or authentication failure. The peer may have accepted a push."""


def git_hint(error):
    # Git's stderr may contain credentials, paths or arbitrary text from a remote.
    message = str(error).lower()
    if isinstance(error, FileNotFoundError):
        hint = "Check that Git is installed and on PATH."
    elif isinstance(error, PermissionError):
        hint = "Check permission to run Git and access its local files."
    elif isinstance(error, subprocess.TimeoutExpired) or any(t in message for t in (
            "could not resolve", "failed to connect", "could not connect", "network is unreachable", "connect to port",
            "connection timed out", "connection refused", "operation timed out", "no route to host")):
        hint = "Check network permission, DNS and connectivity in this session."
    elif any(t in message for t in ("authentication failed", "could not read username",
                                     "permission denied (publickey", "terminal prompts disabled")):
        hint = "Check noninteractive Git credentials or the SSH agent for this account."
    elif "host key verification failed" in message:
        hint = "Verify the SSH host key with the repository administrator."
    elif any(t in message for t in ("operation not permitted", "permission denied", "read-only file system")) and any(
            t in message for t in ("cannot open", "unable to create", "cannot lock", "unable to write", "could not open")):
        hint = "Check write access to the local Git store in this session."
    elif any(t in message for t in ("remote rejected", "protected branch", "pre-receive hook")):
        hint = "Check writer branch permissions and repository rules."
    else:
        hint = "Check repository access, network permission and the approved remote URL."
    return f"{hint} See {GUIDE}."


def endpoint(root, url):
    require(url and url.isprintable() and not url.startswith("-"), "Supply a dedicated Git remote")
    if url.startswith("/"):
        path = Path(url)
        require(path.resolve() == path and root != path and root not in path.parents
                and path not in root.parents and path.name != ".git",
                "Use an independent bare repository outside the SAMS folder")
        if path.exists():
            require((path / "HEAD").is_file() and (path / "objects").is_dir()
                    and (path / "config").is_file() and not (path / "sams-exchange").exists(),
                    "Expected a dedicated bare remote")
    else:
        require(re.fullmatch(r"(?:https://|ssh://(?:[\w.-]+@)?)[\w.-]+(?::\d+)?/[\w./-]+"
                             r"|[\w.-]+@[\w.-]+:[\w./-]+", url),
                "Use HTTPS without embedded credentials, SSH or an absolute bare repository path")
        require(not url.lower().rstrip("/").removesuffix(".git").endswith(("/mbackschat/sams", ":mbackschat/sams")),
                "Never use the SAMS software repository as a remote")
    return url


class Replica(Repository):
    """Local Git confirmations remain readable even if a remote mount disappears."""

    def __init__(self, root):
        super().__init__(root, "transport.git", 30)

    def environment(self):
        return dict(super().environment(), GIT_ALLOW_PROTOCOL="")

    def refs(self, prefix):
        rows = self.git("for-each-ref", "--format=%(refname) %(objectname)", prefix + "/")
        return {name[len(prefix)+1:]: oid for name, oid in
                (row.split() for row in rows.decode().splitlines())}

    def tree(self, commit):
        files = {}
        for row in self.git("ls-tree", "-rz", commit).split(b"\0"):
            if row:
                meta, name = row.split(b"\t", 1)
                mode, kind, oid = meta.split()
                require((mode, kind) == (b"100644", b"blob"), "Unexpected remote file mode")
                files[name.decode("ascii")] = oid.decode()
        return files

    def messages(self, names, *, tree=None, tip=None):
        # Import knows the blob IDs. Intake needs only the new paths at one
        # saved commit. Batch both to avoid one Git process per delivery.
        require((tree is None) != (tip is None), "Choose one Git message source")
        specs = (tree[name] if tree is not None else f"{tip}:{name}" for name in names)
        request = b"".join(spec.encode("ascii") + b"\n" for spec in specs)
        response = self.git("cat-file", "--batch", data=request)
        offset = 0
        for name in names:
            start = response.index(b"\n", offset) + 1
            header = response[offset:start].split()
            require(len(header) == 3, "Missing Git message. Verify the local replica.")
            oid, kind, size = header
            end = start + int(size)
            require((tree is None or oid.decode() == tree[name]) and kind == b"blob"
                    and response[end:end+1] == b"\n", "Incomplete Git message batch")
            yield name, response[start:end]
            offset = end + 1
        require(offset == len(response), "Unexpected Git message batch contents")


class Transport(Replica):
    def __init__(self, root, url):
        super().__init__(root)
        self.url = endpoint(root, url)

    def environment(self):
        env = super().environment()
        # Git credential helpers and the SSH agent stay on the owning machine.
        env.pop("GIT_CONFIG_GLOBAL")
        env.update({k: os.environ[k] for k in ("HOME", "SSH_AUTH_SOCK", "XDG_CONFIG_HOME") if k in os.environ})
        env["GIT_SSH_COMMAND"] = "ssh -o BatchMode=yes"
        env["GIT_ALLOW_PROTOCOL"] = "file" if self.url.startswith("/") else "ssh:https"
        return env

    def network(self, *args):
        try:
            return self.git(*args)
        except (ValueError, OSError, subprocess.SubprocessError) as error:
            raise Offline(f"Git {args[0]} failed. {git_hint(error)}") from error

    def fetch(self):
        self.network("fetch", "--quiet", "--prune", "--no-tags", "--no-recurse-submodules",
                     "--no-write-fetch-head", self.url, "+refs/heads/*:refs/remotes/mail/*")
        return self.refs("refs/remotes/mail")

    def push(self, branch):
        ref = "refs/heads/" + branch
        self.network("push", "--quiet", "--no-follow-tags", "--recurse-submodules=no", self.url, ref + ":" + ref)

    def blob(self, oid):
        return self.git("cat-file", "blob", oid)

    def remember(self, who, tip):
        self.git("update-ref", "refs/sams/seen/" + who, tip)


def manifest(cfg):
    return {"format": "sams-1", "participants": initial_roster(cfg), "exchangeId": cfg["exchangeId"]}


def check_heads(cfg, heads):
    allowed = {"main", "sams-roster"} | {"sams/" + who for who in cfg["participants"]}
    require(heads.get("main") == cfg["anchor"] and heads.keys() <= allowed,
            "Remote identity or branch layout changed")


def remote_roster(repo, cfg, heads):
    """Keep the original fingerprint pinned while following append-only admissions."""
    require(heads.get("main") == cfg["anchor"], "Remote identity changed")
    tip = heads.get("sams-roster")
    if tip != cfg.get("rosterTip"):
        require(tip, "Remote roster disappeared")
        if not cfg["joining"]:
            require(tip == repo.refs("refs/heads").get("sams-roster"),
                    "Roster update did not originate from this creator")
        previous = cfg.get("rosterTip", cfg["anchor"])
        repo.git("merge-base", "--is-ancestor", previous, tip)
        tree = repo.tree(tip)
        require(set(tree) == {"sams.json", "roster.json"}
                and repo.blob(tree["sams.json"]) == encode(manifest(cfg)), "Invalid roster branch")
        members = json.loads(repo.blob(tree["roster.json"]))
        require(isinstance(members, list) and members == sorted(set(members))
                and set(cfg["participants"]) < set(members), "Roster must only add participants")
        cfg = dict(expanded(cfg, members), rosterTip=tip)
    check_heads(cfg, heads)
    return cfg


def add_remote(root, cfg, ids):
    require(not cfg["joining"], "Add participants from the creator's SAMS folder")
    store = Store(root, cfg["self"], cfg)
    store.require_replica()
    with lock(store.directory, timeout=31):
        store.load()
        repo = Transport(root, cfg["remote"])
        repo.verify(store.exchange_id.encode())
        heads = repo.fetch()
        verify_writer(repo, store, repo.refs("refs/sams/seen")[store.who], heads)
        updated = expanded(store.cfg, ids)
        if updated == store.cfg:
            return updated
        parent = store.cfg.get("rosterTip", store.cfg["anchor"])
        staged = repo.refs("refs/heads").get("sams-roster")
        if staged != store.cfg.get("rosterTip"):
            # Only retry the same unconfirmed addition. Never fold it into a
            # later invitation without confirmation of the original request.
            require(staged and repo.blob(repo.tree(staged)["roster.json"]) == encode(updated["participants"]),
                    "Repeat the interrupted participant addition first")
        else:
            repo.commit("sams-roster", parent.encode(), {"roster.json": encode(updated["participants"])})
        repo.push("sams-roster")
        updated["rosterTip"] = repo.refs("refs/heads")["sams-roster"]
        atomic(root / "state/exchange/config.json", encode(updated))
        return updated


def new_config(root, args):
    joining = args.command == "join"
    cfg = {"storage": "remote", "self": args.who, "remote": args.remote, "ready": False,
           "joining": joining, "client": uuid.uuid4().hex}
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        probe = Transport(root, args.remote)
        probe.repo = Path(tmp) / "probe.git"
        probe.create(b"probe")
        advertised = probe.network("ls-remote", "--refs", probe.url)
        if joining:
            require(re.fullmatch("[0-9a-f]{40}", args.exchange)
                    and f"{args.exchange}\trefs/heads/main\n".encode() in advertised,
                    "Expected the exchange fingerprint supplied by the creator")
            heads = probe.fetch()
            require(heads.get("main") == args.exchange, "Remote identity changed during join")
            tree = probe.tree(args.exchange)
            require(set(tree) == {"sams.json"}, "Expected a SAMS exchange")
            data = json.loads(probe.blob(tree["sams.json"]))
            cfg.update(anchor=args.exchange, participants=data["participants"], exchangeId=data["exchangeId"])
            require(data == manifest(cfg), "Unknown remote format")
            cfg = remote_roster(probe, cfg, heads)
            check_invited_roster(cfg, args.expected_roster)
            require("sams/" + args.who not in heads, "ID already claimed. Resume the original SAMS folder.")
        else:
            require(not advertised, "Remote setup requires an empty dedicated repository")
            cfg.update(participants=sorted(args.participants), exchangeId=uuid.uuid4().hex)
    cfg["version"] = 1 if len(cfg["participants"]) == 2 else 2
    return validate_config(cfg)


def setup(root, args):
    require(args.who and args.remote, "Remote setup requires --self and --remote")
    config = safe(root / "state/exchange/config.json")
    marker = safe(config.with_name("setup.json"))
    if config.exists() or marker.exists():
        cfg = parse_config(config if config.exists() else marker)
        require(cfg["storage"] == "remote" and cfg["self"] == args.who and cfg["remote"] == args.remote
                and cfg["joining"] == (args.command == "join"), "Use the original remote setup command")
        if cfg["joining"]:
            require(cfg["anchor"] == args.exchange, "Exchange fingerprint mismatch")
        else:
            require(sorted(args.participants) in (initial_roster(cfg), cfg["participants"]), "Participant mismatch")
    else:
        cfg = new_config(root, args)
    initialize(root, cfg["participants"], remote=cfg)
    store = Store(root, args.who, cfg)
    with lock(store.directory):
        store.load()
        repo = Transport(root, cfg["remote"])
        if not cfg["ready"] and not repo.repo.exists():
            repo.create(store.exchange_id.encode())
        repo.verify(store.exchange_id.encode())
        if not cfg["ready"]:
            claim(repo, cfg, getattr(args, "expected_roster", None))
            cfg["ready"] = True
            atomic(config, encode(cfg))
        else:
            verify_writer(repo, store, repo.refs("refs/sams/seen")[store.who], repo.fetch())
            cfg = store.cfg
            check_invited_roster(cfg, getattr(args, "expected_roster", None))
    print("READY", *cfg["participants"], "remote", cfg["anchor"], sep="\t")


def claim(repo, cfg, expected_roster=None):
    """Resume setup using the exact same local commits after an uncertain push."""
    local = repo.refs("refs/heads")
    heads = repo.fetch()
    if not cfg["joining"]:
        if "main" not in local:
            repo.commit("main", None, {"sams.json": encode(manifest(cfg))})
            local = repo.refs("refs/heads")
        cfg["anchor"] = local["main"]
        if not heads:
            repo.push("main")
            heads = repo.fetch()
    cfg.update(remote_roster(repo, cfg, heads))
    check_invited_roster(cfg, expected_roster)
    who = cfg["self"]
    branch = "sams/" + who
    if branch not in local:
        owner = encode({"sender": who, "client": cfg["client"]})
        repo.commit(branch, cfg["anchor"].encode(), {"owner.json": owner})
        local = repo.refs("refs/heads")
    if branch not in heads:
        repo.push(branch)
    else:
        require(heads[branch] == local[branch], "Another installation claimed this participant")
    repo.remember(who, local[branch])


def verify_writer(repo, store, acknowledged, heads):
    updated = remote_roster(repo, store.cfg, heads)
    branch = "sams/" + store.who
    local = repo.refs("refs/heads")[branch]
    # The remote may already have the local commit after a lost push reply.
    require(heads.get(branch) in (acknowledged, local), "Writer branch diverged or disappeared")
    if local != acknowledged:
        repo.git("merge-base", "--is-ancestor", acknowledged, local)
    if updated != store.cfg:
        atomic(store.root / "state/exchange/config.json", encode(updated))
        store.set_roster(updated)
    return local


def publish(repo, store, acknowledged, local, remote, confirmed):
    branch = "sams/" + store.who
    staged = confirmed if acknowledged == local else repo.tree(local)
    # A second interrupted send must not strand the first successful push
    # between our last acknowledged tip and the next unpublished commit.
    if remote == local and acknowledged != local:
        repo.remember(store.who, local)
        acknowledged = local
        confirmed.update(staged)
    additions = export_messages(store, staged)
    if additions:
        repo.commit(branch, local.encode(), additions)
        local = repo.refs("refs/heads")[branch]
    if remote != local:
        repo.push(branch)
    if acknowledged != local:
        repo.remember(store.who, local)
        confirmed.update(staged)
        confirmed.update(additions)


def receive_messages(repo, store, heads):
    replicas = store.state.setdefault("replicas", {})
    for sender in store.peers:
        tip = heads.get("sams/" + sender)
        previous = replicas.get(sender, {})
        if tip == previous.get("tip"):
            continue
        require(tip, f"Remote branch disappeared: {sender}")
        base = previous.get("tip", store.cfg["anchor"])
        repo.git("merge-base", "--is-ancestor", base, tip)
        boundary = import_messages(repo, store, sender, repo.tree(base), repo.tree(tip))
        replicas[sender] = dict(boundary or previous, tip=tip)
        try:
            store.save()
        except OSError as error:
            # The in-memory tip is unsafe for intake until the snapshot commits.
            raise ValueError(f"Could not save imported stream from {sender}: {error}") from error


def confirmed_tree(repo, store):
    repo.verify(store.exchange_id.encode())
    acknowledged = repo.refs("refs/sams/seen")[store.who]
    return acknowledged, repo.tree(acknowledged)


def local_queue(store):
    """Inspect cached publication confirmations without fetching or pushing."""
    reconcile(store)
    try:
        _, confirmed = confirmed_tree(Replica(store.root), store)
    except (OSError, subprocess.SubprocessError) as error:
        print(f"SYNC_PENDING\t{error}", file=sys.stderr)
        return [(mid, None) for mid, _ in pending_messages(store, {})]
    return pending_messages(store, confirmed)


def synchronize(store, receive=True, quiet=False):
    """Report unconfirmed deliveries separately from successful local writes."""
    # A complete publication can outlive the sender process that would have
    # recorded its receipt. Export sees only settled publications.
    if receive:
        reconcile(store)
    confirmed = None
    try:
        repo = Transport(store.root, store.cfg["remote"])
        acknowledged, confirmed = confirmed_tree(repo, store)
        heads = repo.fetch()
        local = verify_writer(repo, store, acknowledged, heads)
        if receive:
            receive_messages(repo, store, heads)
        publish(repo, store, acknowledged, local, heads["sams/" + store.who], confirmed)
        return None
    except (Offline, OSError, subprocess.SubprocessError) as error:
        if not quiet:
            print(f"SYNC_PENDING\t{error}", file=sys.stderr)
    except (ValueError, KeyError, TypeError, RuntimeError, AttributeError) as error:
        if receive:
            raise ValueError(f"Remote sync blocked: {error}") from error
        print(f"SYNC_BLOCKED\t{error}", file=sys.stderr)
    if confirmed is None:
        return [(mid, None) for mid, _ in pending_messages(store, {})]
    return pending_messages(store, confirmed)


def watcher_sync(store, quiet):
    with lock(store.directory, timeout=31):
        store.load()
        return synchronize(store, quiet=quiet) is not None
