"""Read local SAMS delegation. Only the trusted setup skill changes these settings."""

import argparse
import json
import os
from pathlib import Path
import re
import stat

from mailbox_store import Store, atomic, configuration, digest, encode, lock, require


SCOPE = ("Handle pending and future routine requests and same-thread replies without asking again. "
         "Respect owner limits and project rules. No new access, edits, secrets or external actions.")


def settings():
    path = Path.home() / ".config/sams/permissions.json"
    require(path.is_absolute() and path.resolve() == path, "Use a private SAMS permissions file without links")
    return path


def private(path, *, folder=False):
    info = path.lstat()
    kind = stat.S_ISDIR if folder else stat.S_ISREG
    require(kind(info.st_mode) and info.st_uid == os.geteuid()
            and not info.st_mode & (0o022 if folder else 0o077)
            and (folder or (info.st_nlink == 1 and info.st_size <= 1024 * 1024)),
            "Check the owner, access and size of local SAMS permissions")


def read_settings(path):
    try:
        private(path)
    except FileNotFoundError:
        return {"version": 1, "all": False, "roles": {}}
    private(path.parent, folder=True)
    data = json.loads(path.read_bytes())
    require(isinstance(data, dict) and set(data) == {"version", "all", "roles"}
            and data["version"] == 1 and type(data["all"]) is bool and isinstance(data["roles"], dict)
            and all(re.fullmatch("[0-9a-f]{64}", key) and isinstance(peers, list)
                    and all(isinstance(p, str) and re.fullmatch("[a-z0-9][a-z0-9_-]{0,63}", p) for p in peers)
                    for key, peers in data["roles"].items()), "Invalid SAMS permissions")
    return data


def identity(store):
    # A same-volume rename preserves identity. Copying exchangeId and the
    # participant files into a second folder cannot copy a local decision.
    info = store.root.stat()
    return digest(encode([info.st_dev, info.st_ino, store.exchange_id, store.who,
                          store.cfg.get("anchor"), store.cfg.get("client")]))


def allowed(store, data):
    local = data["roles"].get(identity(store))
    if local is None:
        return store.peers if data["all"] else ()
    return tuple(peer for peer in store.peers if peer in local)


def guidance(store):
    """Report only a fixed policy and validated IDs, never free text from settings."""
    try:
        data = read_settings(settings())
        peers = allowed(store, data)
        if not peers:
            return ""
        scope = "all" if data["all"] and identity(store) not in data["roles"] else "from=" + ",".join(peers)
        if len(scope) > 512:
            return "PERMIT_UNVERIFIED\tToo many senders. Verify scope with the owner."
        return (f"OWNER_PERMIT\t{scope}\t{SCOPE} Use stdin and the full ID with the same CLI\t"
                f"reply --self {store.who} ID --complete --permitted")
    except (OSError, ValueError, RuntimeError, RecursionError):
        return "PERMIT_UNVERIFIED\tCheck private settings. No saved approval established."


def report(store, *, saved=False):
    """Distinguish a saved decision from an old folder that cannot read it."""
    row = guidance(store)
    scripts = store.root / "scripts"
    if (row.startswith("OWNER_PERMIT\t") and (scripts / "mailbox.py").is_file()
            and not (scripts / "mailbox_permit.py").is_file()):
        print(f"UPGRADE_REQUIRED\t{store.who}\tSaved locally. Say “Update SAMS” in this folder before relying on the permit.")
    else:
        if saved and row.startswith("OWNER_PERMIT\t"):
            print("PERMITTED", store.who, sep="\t")
        print(row or "NO_PERMIT")


def manage(argv):
    """Apply one direct owner decision without executing anything from the chosen exchange."""
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("action", choices=("permit", "revoke", "permissions"))
    parser.add_argument("folder", type=Path, nargs="?")
    parser.add_argument("who", nargs="?")
    parser.add_argument("--all", action="store_true", help="all current and future conversations on this account")
    parser.add_argument("--from", dest="peer", help="limit a conversation permit to one sender")
    args = parser.parse_args(argv)
    if (args.all and (args.folder or args.who or args.peer)) or (not args.all and not (args.folder and args.who)):
        parser.error("Choose FOLDER SELF or --all")
    if args.peer is not None and args.action != "permit":
        parser.error("--from requires permit FOLDER SELF")
    path = settings()
    require(not (Path.home() / "state/exchange/config.json").exists(), "Keep settings outside SAMS folders")
    store = None
    if not args.all:
        root = args.folder.expanduser().absolute()
        require(root.resolve(strict=True) == root and root not in path.parents, "Choose the original SAMS folder")
        cfg = configuration(root)
        store = Store(root, args.who, cfg)
        if cfg["storage"] in ("remote", "sync"):
            store.require_replica()
        require(args.peer is None or args.peer in store.peers, "Select another participant in this conversation")
        key = identity(store)
    if args.action == "permissions":
        if store:
            report(store)
        else:
            data = read_settings(path)
            print("ALL" if data["all"] else "NO_GLOBAL_PERMIT", "local rules", len(data["roles"]), sep="\t")
        return
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    private(path.parent, folder=True)
    enable = args.action == "permit"
    with lock(path.parent, timeout=5):
        data = read_settings(path)
        if store:
            grant = [args.peer] if args.peer else list(store.peers)
            data["roles"][key] = grant if enable else []
        else:
            data["all"] = enable
            if not enable:
                data["roles"].clear()
        payload = encode(data)
        require(len(payload) <= 1024 * 1024, "Too many SAMS permissions")
        atomic(path, payload)
    if not enable:
        print("REVOKED", "all" if args.all else args.who, sep="\t")
    elif store:
        report(store, saved=True)
    else:
        print("PERMITTED\tall")
        print(SCOPE + " Existing local exceptions still apply. "
              "Say “Update SAMS” only in folders that cannot read permits.")
