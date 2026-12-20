"""Diagnose access in the current agent process without sending or taking messages."""

import errno
import os
import re
import tempfile
from pathlib import Path

from mailbox_store import Store, configuration, require, safe

GUIDE = "docs/PLAYBOOK.md#access"


def denied(error):
    return isinstance(error, PermissionError) or getattr(error, "errno", None) == errno.EROFS


def file_hint(error):
    if denied(error):
        return f"Check folder access in this session with mailbox.py doctor. See {GUIDE}."
    return ""


def write_probe(directory):
    # os.access can succeed even when a sandbox rejects the actual open.
    require(directory.resolve(strict=True) == directory, "Unexpected directory link")
    with tempfile.TemporaryFile(dir=directory) as handle:
        handle.write(b"SAMS")
        handle.flush()
        os.fsync(handle.fileno())


def diagnose(root, args):
    from mailbox_remote import Offline, Transport

    folder = None
    repo = None
    anchor = None
    directories = [root]
    if safe(root / "state/exchange/config.json").exists():
        cfg = configuration(root)
        store = Store(root, args.who, cfg)
        directories = [root / "state", store.directory]
        inboxes = root / "inboxes"
        directories.append(inboxes if inboxes.exists() else root)
        if cfg["storage"] == "sync":
            store.require_replica()
            require(args.remote is None, "Use the configured sync folder")
            folder = Path(cfg["remote"])
        elif cfg["storage"] == "remote":
            store.require_replica()
            require(args.remote is None or args.remote == cfg["remote"], "Use the configured remote")
            anchor = cfg.get("anchor")
            require(isinstance(anchor, str) and re.fullmatch("[0-9a-f]{40}", anchor),
                    "Invalid exchange fingerprint. Verify the original bundle.")
            repo = Transport(root, cfg["remote"])
            repo.verify(store.exchange_id.encode())
            directories.extend([repo.repo / "objects", repo.repo / "refs"])
        else:
            require(args.remote is None, "This bundle uses local storage")
    elif (root / "state").exists() or (root / "inboxes").exists():
        raise ValueError("Missing established configuration. Check the original bundle before retrying setup.")
    elif args.remote is not None:
        repo = Transport(root, args.remote)

    checks = {"BUNDLE": directories}
    if args.test_dir is not None:
        trial = args.test_dir.expanduser().absolute()
        require(trial.resolve() == trial and trial != root and root not in trial.parents and trial not in root.parents,
                "Choose a separate test directory outside the SAMS bundle")
        checks["TEST_DIR"] = [trial]
    failed = False
    for label, paths in checks.items():
        try:
            for path in paths:
                write_probe(path)
        except (OSError, ValueError) as error:
            failed = True
            reason = error.strerror if isinstance(error, OSError) else str(error)
            if denied(error):
                target = f"whole bundle: {root}" if label == "BUNDLE" else f"test folder: {path}"
                action = f"Check this session's write access to the {target}"
            else:
                action = "Verify the existing directory and available space."
            print("FAIL", label, f"{path} ({reason}). {action}", sep="\t")
        else:
            print("OK", label, "temporary write", sep="\t")
    if folder is not None:
        from mailbox_sync_io import check_folder, inventory, read_record
        from mailbox_store import digest
        try:
            check_folder(root, folder)
            inventory(folder)
            require(digest(read_record(folder, "manifest.json", 65536)) == cfg["anchor"],
                    "Wrong manifest fingerprint")
            require(os.access(folder, os.W_OK), "Folder does not appear writable")
        except (ValueError, OSError) as error:
            print("FAIL", "SYNC_FOLDER", error, "Check access and offline availability. See docs/SYNC.md", sep="\t")
            failed = True
        else:
            print("OK", "SYNC_FOLDER", "manifest readable, sync and publication untested", sep="\t")
    if repo is not None:
        try:
            advertised = repo.network("ls-remote", "--refs", repo.url)
        except Offline as error:
            failed = True
            print("FAIL", "GIT_READ", error, sep="\t")
        else:
            if anchor and f"{anchor}\trefs/heads/main".encode() not in advertised.splitlines():
                print("FAIL", "GIT_READ", "Wrong exchange fingerprint. Verify the original remote.", sep="\t")
                failed = True
            else:
                print("OK", "GIT_READ", "push untested", sep="\t")
    if args.codex:
        from notify_codex import environment_issue, private_python
        issue = environment_issue(private_python())
        if issue:
            failed = True
            print("FAIL", "CODEX_ENV", issue, "See docs/runtimes/CODEX.md#active-turns", sep="\t")
        else:
            print("OK", "CODEX_ENV", "private interpreter and websockets import only", sep="\t")
    if failed:
        print(f"See {GUIDE} for the next step. Keep existing message IDs.")
    return int(failed)
