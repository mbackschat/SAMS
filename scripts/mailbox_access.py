"""Diagnose access in the current agent process without sending or taking messages."""

import errno
import os
import re
import shlex
import sys
import tempfile
from pathlib import Path

from mailbox_store import Store, configuration, require, safe

GUIDE = "docs/PLAYBOOK.md#access"


def denied(error):
    return isinstance(error, PermissionError) or getattr(error, "errno", None) == errno.EROFS


def file_hint(error, *, guarded=False):
    if denied(error):
        hint = f"Check folder access in this session with mailbox.py doctor. See {GUIDE}."
        if guarded:
            hint += " Report this check separately from prior work. After recovery keep the same guard and reconcile IDs."
        return hint
    return ""


def write_probe(directory):
    # os.access can succeed even when a sandbox rejects the actual open.
    require(directory.resolve(strict=True) == directory, "Unexpected directory link")
    with tempfile.TemporaryFile(dir=directory) as handle:
        handle.write(b"SAMS")
        handle.flush()
        os.fsync(handle.fileno())


def check_state_writes(store, *, reviewing=False):
    """Test foreground intake and settlement paths without taking or settling anything."""
    # Empty intake never replaces state. A watcher can also run with a different
    # sandbox grant from the agent that will later handle the notice (A9, A10).
    path = store.path.parent
    try:
        write_probe(path)
        path = store.directory
        write_probe(path)
        path = safe(store.receipts)
        # Settlement appends to an existing file. Never create a missing ledger.
        with path.open("r+b"):
            pass
    except OSError as error:
        failure("SAMS_FOLDER", path, error.strerror or str(error))
        if reviewing and denied(error):
            raise ValueError("Foreground writes denied. Use approved write access to this SAMS folder "
                             f"for the reviewed retry. See {GUIDE}.") from error
        if isinstance(error, PermissionError):
            access_hints([store.root])
        raise ValueError(f"Foreground state writes unverified. Check access before intake. See {GUIDE}.") from error


def failure(label, *details):
    # A filename can contain tabs or newlines. Keep it inside one FAIL field
    # so it cannot produce a second diagnostic or a fake RESTART command.
    fields = [str(detail) for detail in details]
    print("FAIL", label, *(field if field.isprintable() else repr(field) for field in fields), sep="\t")


def access_hints(blocked, *, synced=False, network=False):
    """Keep optional Codex recovery separate from the result of each actual probe."""
    if synced:
        print("HINT\tSYNC_FOLDER\tAgent and watcher need both folders writable. "
              "Select Always Keep on This Device in OneDrive. Keep ownCloud files available offline.")
    if network:
        print("HINT\tGIT_READ\tRemote Git needs network access and noninteractive credentials.")
    if not (synced or network or blocked):
        return
    print("HINT\tCodex\t/permissions controls approvals. Approve for me reviews eligible requests only.")
    if blocked:
        print("HINT\tCodex\tIf the sandbox blocks external folders, verify these paths, "
              "start fresh from your project and rerun doctor.")
        # A diagnostic path may come from local configuration. Never turn a control
        # character, traversal or a request for the entire home into a shell action.
        home = Path.home()
        if all(path.is_absolute() and ".." not in path.parts and str(path).isprintable()
               and path != home and path not in home.parents and path.parent != path for path in blocked):
            command = ["codex", "--sandbox", "workspace-write"]
            for path in blocked:
                command.extend(["--add-dir", str(path)])
            print("RESTART", shlex.join(command), sep="\t")
        else:
            print("HINT\tCodex\tVerify the dedicated folder. See docs/runtimes/CODEX.md#minimum-access")
    elif synced:
        print('HINT\tCodex\tFor restricted external folders start fresh with codex --sandbox workspace-write --add-dir "<external folder>"')


def check_new_sync(root, folder, who, token):
    """Check the intended role before touching either directory with a write probe."""
    from mailbox_sync_io import check_folder, inventory
    from mailbox_sync_members import new_config

    check_folder(root, folder)
    files = inventory(folder)
    if token is None:
        require(not files, "Creator needs an empty folder. For a first join supply --exchange.")
        return "empty"
    require("manifest.json" in files, "Wait for the creator's manifest to download")
    proposed = new_config(who, folder, files, token=token)
    return " ".join(proposed["participants"])


def diagnose(root, args):
    from mailbox_remote import Offline, Transport
    from mailbox_sync_io import bounded_probe, sync_folder

    print("OK", "PYTHON", "python3 " + ".".join(map(str, sys.version_info[:3])), sep="\t")
    folder = None
    repo = None
    anchor = None
    directories = [root]
    if safe(root / "state/exchange/config.json").exists():
        require(args.sync_folder is None, "Use doctor without --sync-folder for an existing SAMS folder")
        cfg = configuration(root)
        store = Store(root, args.who, cfg)
        directories = [root / "state", store.directory]
        inboxes = root / "inboxes"
        directories.append(inboxes if inboxes.exists() else root)
        if cfg["storage"] == "sync":
            store.require_replica()
            require(args.remote is None, "Use the configured sync folder")
            folder = sync_folder(cfg)
        elif cfg["storage"] == "remote":
            store.require_replica()
            require(args.remote is None or args.remote == cfg["remote"], "Use the configured remote")
            anchor = cfg.get("anchor")
            require(isinstance(anchor, str) and re.fullmatch("[0-9a-f]{40}", anchor),
                    "Invalid exchange fingerprint. Verify the original SAMS folder.")
            repo = Transport(root, cfg["remote"])
            repo.verify(store.exchange_id.encode())
            directories.extend([repo.repo / "objects", repo.repo / "refs"])
        else:
            require(args.remote is None, "This conversation uses local storage")
    elif (root / "state").exists() or (root / "inboxes").exists():
        raise ValueError("Missing established configuration. Check the original SAMS folder before retrying setup.")
    elif args.remote is not None:
        repo = Transport(root, args.remote)

    blocked = []
    checks = [("SAMS_FOLDER", directories, "temporary write")]
    if args.sync_folder is not None:
        trial = args.sync_folder.expanduser().absolute()
        try:
            roster = check_new_sync(root, trial, args.who, args.exchange)
        except (OSError, ValueError) as error:
            if isinstance(error, FileNotFoundError) and args.exchange:
                error = "Confirm the full local path and wait for sync. Joiners must never create the folder."
            failure("SYNC_FOLDER", trial, error, "See docs/SYNC.md#create-or-join")
            if isinstance(error, PermissionError):
                access_hints([trial], synced=True)
            return 1
        checks.append(("SYNC_FOLDER", [trial], f"{roster}\ttemporary write, delivery untested"))
    if args.test_dir is not None:
        trial = args.test_dir.expanduser().absolute()
        require(trial != root and root not in trial.parents and trial not in root.parents,
                "Choose a separate test directory outside the SAMS folder")
        checks.append(("TEST_DIR", [trial], "temporary write"))
    failed = False
    for label, paths, success in checks:
        try:
            for path in paths:
                if label == "SAMS_FOLDER":
                    write_probe(path)
                else:
                    bounded_probe(path, write_probe)
        except (OSError, ValueError) as error:
            failed = True
            reason = getattr(error, "strerror", None) or str(error)
            if isinstance(error, TimeoutError):
                action = "Check provider status and offline availability before retrying."
            elif denied(error):
                if isinstance(error, PermissionError):
                    blocked.append(root if label == "SAMS_FOLDER" else path)
                target = {
                    "SAMS_FOLDER": f"SAMS folder: {root}",
                    "SYNC_FOLDER": f"synced folder: {path}",
                    "TEST_DIR": f"test folder: {path}",
                }[label]
                action = f"Check this session's write access to the {target}"
            else:
                action = "Verify the existing directory and available space."
            failure(label, f"{path} ({reason}). {action}")
        else:
            print("OK", label, success, sep="\t")
    synced = args.sync_folder is not None
    if folder is not None:
        from mailbox_sync_io import check_folder, inventory, read_record
        from mailbox_store import digest
        try:
            check_folder(root, folder)
            inventory(folder)
            require(digest(read_record(folder, "manifest.json", 65536)) == cfg["anchor"],
                    "Wrong manifest fingerprint")
            if not bounded_probe(folder, lambda path: os.access(path, os.W_OK)):
                raise PermissionError("Folder does not appear writable")
        except (ValueError, OSError) as error:
            if isinstance(error, PermissionError):
                blocked.append(folder)
                synced = True
            failure("SYNC_FOLDER", folder, error, "Check access and offline availability. See docs/SYNC.md")
            failed = True
        else:
            synced = True
            print("OK", "SYNC_FOLDER", "manifest readable, write permission indicated, publication untested", sep="\t")
    if repo is not None:
        try:
            advertised = repo.network("ls-remote", "--refs", repo.url)
        except Offline as error:
            failed = True
            failure("GIT_READ", error)
        else:
            if anchor and f"{anchor}\trefs/heads/main".encode() not in advertised.splitlines():
                failure("GIT_READ", "Wrong exchange fingerprint. Verify the original remote.")
                failed = True
            else:
                print("OK", "GIT_READ", "push untested", sep="\t")
    if args.codex:
        from notify_codex import environment_issue
        issue = environment_issue()
        if issue:
            failed = True
            failure("CODEX_ENV", issue, "Active delivery unavailable. Check idle-only fallback. See docs/runtimes/CODEX.md#active-turns")
        else:
            print("OK", "CODEX_ENV", "unix_connect callable, delivery untested", sep="\t")
    access_hints(blocked, synced=synced, network=repo is not None and not repo.url.startswith("/"))
    if failed:
        print(f"See {GUIDE} for the next step. Keep existing message IDs.")
    return int(failed)
