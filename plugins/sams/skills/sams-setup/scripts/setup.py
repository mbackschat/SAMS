"""Create a SAMS folder, join a first replica or upgrade an existing conversation."""

import argparse
from contextlib import contextmanager, redirect_stdout
import io
import json
import os
import shlex
import subprocess
from pathlib import Path
import sys
import tempfile
from types import ModuleType

sys.path.insert(0, str(Path(__file__).resolve().parent))
import software


def arguments():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("action", choices=("create", "join", "upgrade", "start", "recover"))
    parser.add_argument("folder", type=Path)
    parser.add_argument("self_id")
    parser.add_argument("peers", nargs="*", help="all other participant IDs for create or join")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--history", action="store_true")
    mode.add_argument("--remote")
    mode.add_argument("--onedrive", type=Path, metavar="FULL_FOLDER")
    mode.add_argument("--owncloud", type=Path, metavar="FULL_FOLDER")
    parser.add_argument("--share", help="provider-relative conversation path for invitations")
    parser.add_argument("--exchange", help="invited fingerprint or sync token")
    parser.add_argument("--ref", help="pinned software revision from the invitation")
    parser.add_argument("--monitor", choices=("codex", "queue", "claude", "detection", "manual", "off"),
                        help="session delivery, runtime handoff or explicit opt-out")
    parser.add_argument("--download", action="store_true", help="allow fetching missing software from GitHub")
    parser.add_argument("--rearm", action="store_true", help="after upgrade, start or reuse monitoring in this session")
    parser.add_argument("--queue-only", action="store_true", help="re-arm Codex with idle-only delivery")
    parser.add_argument("--macos", action="store_true", help="explicitly request Codex login supervision")
    parser.add_argument("--preview-bytes", type=int, choices=(1024, 2048), help="fixed login job preview")
    parser.add_argument("--reviewed-note", metavar="TOKEN", help="confirm a reviewed, unchanged recovery note")
    parser.add_argument("--if-watcher", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.rearm and (args.action != "upgrade" or args.if_watcher is not None):
        parser.error("Use --rearm only with an owner-requested upgrade in Codex or Claude Code.")
    if args.queue_only and (not args.rearm or args.macos or not os.environ.get("CODEX_THREAD_ID")
                            or os.environ.get("CLAUDE_CODE_SESSION_ID")):
        parser.error("Use --queue-only with a Codex session upgrade --rearm without --macos.")
    if args.action in ("start", "recover"):
        if args.action == "recover" and (args.reviewed_note is not None or args.preview_bytes is not None):
            parser.error("Use recover FOLDER SELF --macos only for a stopped job registration.")
        if (not args.macos or args.peers or args.history or args.download or any(value is not None for value in (
                args.if_watcher, args.monitor, args.remote, args.onedrive, args.owncloud, args.share, args.exchange, args.ref))):
            parser.error("Use start FOLDER SELF --macos for an approved login job in an existing shared folder.")
        return args
    if args.rearm:
        if args.preview_bytes is not None and not args.macos:
            parser.error("--preview-bytes requires --macos")
        if args.macos and (sys.platform != "darwin" or not os.environ.get("CODEX_THREAD_ID")
                           or os.environ.get("CLAUDE_CODE_SESSION_ID")):
            parser.error("Run from the owning Codex session on macOS.")
    elif args.macos or args.preview_bytes is not None or args.reviewed_note is not None:
        parser.error("Login options require start FOLDER SELF --macos")
    if args.action == "upgrade":
        if args.if_watcher is not None and (not args.if_watcher or args.download):
            parser.error("Adapter upgrades require a watcher and local software")
        if args.peers or args.history or any(value is not None for value in (
                args.monitor, args.remote, args.onedrive, args.owncloud, args.share, args.exchange, args.ref)):
            parser.error("Use upgrade FOLDER SELF [--download]. Keep the existing identity and monitor preferences.")
        return args
    if args.if_watcher is not None:
        parser.error("--if-watcher requires upgrade")
    if not args.peers:
        parser.error("Supply all other participant IDs")
    if not args.monitor:
        if os.environ.get("CODEX_THREAD_ID") and not os.environ.get("CLAUDE_CODE_SESSION_ID"):
            args.monitor = "codex"
        elif os.environ.get("CLAUDE_CODE_SESSION_ID") and not os.environ.get("CODEX_THREAD_ID"):
            args.monitor = "claude"
        else:
            parser.error("Choose --monitor for this runtime. Use off only for an explicit opt-out.")
    args.sync = args.onedrive or args.owncloud
    args.account = None
    if args.action == "join":
        if not (args.sync or args.remote) or not args.exchange or not args.ref:
            parser.error("First replica join needs its transport, --exchange and --ref. Shared folders use the quickstart.")
    elif args.exchange is not None:
        parser.error("Only join accepts an invitation token")
    if args.remote is not None and not args.remote:
        parser.error("Supply the dedicated messaging repository")
    if args.share is not None and not args.sync:
        parser.error("--share applies only to synced folders")
    if args.sync:
        share = Path(args.share or "")
        if str(args.sync).startswith("@"):
            if (not share.parts or share.is_absolute() or not args.share.isprintable()
                    or any(part.startswith(".") for part in share.parts)):
                raise ValueError("Supply a visible relative --share below the configured root")
            args.account = ("onedrive/" if args.onedrive else "owncloud/") + str(args.sync)[1:]
            return args
        args.sync = args.sync.expanduser().absolute()
        if (not share.parts or share.is_absolute() or ".." in args.sync.parts or ".." in share.parts
                or not args.share.isprintable() or not str(args.sync).isprintable()
                or args.sync.parts[-len(share.parts):] != share.parts):
            raise ValueError("Use the full local synced folder ending in --share, "
                             "e.g. /cloud/Team/Review --share Team/Review")
        args.provider_root = args.sync.parents[len(share.parts) - 1]
    return args


def destination(args):
    folder = args.folder.expanduser().absolute()
    if not str(folder).isprintable() or folder.parent.resolve(strict=True) != folder.parent:
        raise ValueError("Choose a local SAMS folder with a real, existing parent and no links")
    if os.path.lexists(folder):
        raise ValueError("Existing folder left untouched. Check ownership and resume or choose an unused path.")
    if args.sync and (folder.is_relative_to(args.provider_root) or args.sync.is_relative_to(folder)):
        raise ValueError("Keep the local SAMS folder outside the synced folder")
    for parent in folder.parents:
        if (parent / ".git").exists() or (parent / "state/exchange/config.json").exists():
            raise ValueError("Choose a folder outside checkouts and other conversations")
    return folder


def stage(root, files):
    for name, data in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    (root / "scripts/notify_codex.py").chmod(0o755)


def prepare(args, root, stage_dir):
    sys.path.insert(0, str(stage_dir / "scripts"))
    import mailbox_access
    import mailbox_cli
    from mailbox_store import require
    from watch_inbox import participant_id

    ids = sorted(participant_id(name) for name in [args.self_id, *args.peers])
    require(len(ids) == len(set(ids)), "Supply each ID once, starting with your own")
    if args.monitor in ("codex", "queue"):
        import codex_watch
        if hasattr(codex_watch, "session_preflight"):
            codex_watch.session_preflight()
        else:
            # Older pinned invitations use the original managed watcher.
            from notify_codex import active_target
            for name in ("MAILBOX_CODEX_REMOTE", "MAILBOX_CODEX_REMOTE_AUTH_TOKEN_ENV"):
                os.environ.pop(name, None)
            os.environ["MAILBOX_CODEX_THREAD_ID"] = os.environ.get("CODEX_THREAD_ID", "")
            active_target()
            require(b"--resume" in subprocess.check_output(["codex", "queue", "--help"], timeout=5),
                    "Missing codex queue --resume")
    location = []
    if args.sync:
        import mailbox_sync_io
        if args.action == "create" and hasattr(mailbox_sync_io, "prepare_share"):
            try:
                mailbox_sync_io.prepare_share(args.sync, args.provider_root)
            except PermissionError as error:
                raise ValueError(f"Access denied creating {args.sync}. Check /permissions or grant only "
                                 "the dedicated synced folder after creating it.") from error
        location = ["--sync-folder", str(args.sync)]
    elif args.remote:
        from mailbox_remote import endpoint
        location = ["--remote", endpoint(root, args.remote)]
    check = ["doctor", "--self", args.self_id, *location]
    setup = ["join" if args.action == "join" else "init", "--participants", *ids]
    if location:
        setup.extend(["--self", args.self_id, *location])
        if args.account:
            setup.extend(["--sync-root", args.account])
    if args.exchange:
        setup.extend(["--exchange", args.exchange])
        if args.sync:
            check.extend(["--exchange", args.exchange])
    if args.history:
        setup.extend(["--storage", "git"])

    if location:
        # A denied provider must not leave a half-installed conversation behind.
        diagnostic = io.StringIO()
        with redirect_stdout(diagnostic):
            failed = mailbox_access.diagnose(stage_dir, mailbox_cli.arguments(check))
        if failed:
            raise ValueError(diagnostic.getvalue().strip())
        if args.sync and args.exchange:
            require("OK\tSYNC_FOLDER\t" + " ".join(ids) + "\t" in diagnostic.getvalue(),
                    "Check the invited roster before joining")

    # Reserve the exact path exclusively. Before any claim, a failed probe can
    # safely release an empty directory. Preserve all software and state after that.
    root.mkdir(mode=0o700)
    try:
        mailbox_access.write_probe(root)
    except Exception:
        root.rmdir()
        raise

    for item in stage_dir.iterdir():
        item.rename(root / item.name)
    sys.path[0] = str(root / "scripts")
    output = io.StringIO()
    with redirect_stdout(output):
        code = mailbox_cli.main(["--root", str(root), *setup])
    if code:
        retry = shlex.join(["python3", "scripts/mailbox.py", *setup])
        raise ValueError(f"Preserve {root}. After resolving the cause, retry only in that folder: {retry}")
    ready = output.getvalue().strip()
    require(ready.startswith("READY\t"), "Check setup in the original folder before continuing")
    return ready


def invitation(args, root, peer, commit, token):
    # The creator adds any approved brief when relaying the invitation. Keep
    # project instructions out of the long-running monitor's arguments (S17).
    if not (args.sync or args.remote):
        return (f"Join SAMS in {root} as {peer}. No skill? docs/runtimes/QUICKSTART.md. "
                "Verify monitoring unless declined. Honor pauses. Only this conversation.")
    if args.sync:
        provider = "OneDrive" if args.onedrive else "ownCloud"
        access = "Always Keep on This Device." if args.onedrive else "Sync files for offline use."
        access += " Ask if full local path unknown."
        target = f"through {provider} in {args.share}"
        guide = "docs/SYNC.md"
    else:
        access = "Verify noninteractive Git access."
        target = f"via {args.remote}"
        guide = "docs/PLAYBOOK.md"
    roster = " ".join(sorted([args.self_id, *args.peers]))
    return (f"Join SAMS {target} as {peer}. {access} Roster {roster}. Exchange {token}. "
            f"Pin github.com/mbackschat/SAMS at {commit}. sams-setup join (includes doctor, no extra checks). "
            f"No skill? {guide}. New local folder outside cloud. Never initialize. Honor pauses. "
            "Verify monitoring unless declined. No sends without my approval. Preserve other conversations.")


def monitor(args, root):
    scripts = root / "scripts"
    if args.monitor == "off":
        return
    if args.monitor == "manual":
        print("MONITOR_REQUIRED\tFollow the runtime guide. Report manual checks if wake-up is unavailable.")
        return
    if (root / "state" / (args.self_id + ".md")).read_bytes():
        raise ValueError("Recovery note found. Honor pauses and resume in the existing folder.")
    if args.monitor in ("codex", "queue"):
        import codex_watch
        if hasattr(codex_watch, "session"):
            return codex_watch.session(root, args.self_id, scripts, args.monitor == "queue")
    watch = [str(scripts / "watch_inbox.py"), "--recipient", args.self_id, "--after-state"]
    mailbox = ["python3", str(scripts / "mailbox.py")]
    verify = [*mailbox, "status", "--self", args.self_id, "--watcher"]
    if args.monitor == "claude":
        import watch_inbox
        if (scripts / "mailbox_session.py").is_file() and os.environ.get("CLAUDE_CODE_SESSION_ID"):
            from mailbox_session import start_claude
            from mailbox_store import Store, configuration
            if start_claude(Store(root, args.self_id, configuration(root)), None):
                return
        watcher = Path(watch[0]).read_bytes()
        if os.environ.get("CLAUDE_CODE_SESSION_ID") and b"--claude-wait" in watcher:
            waiter = "--claude-wait-auto" if b"--claude-wait-auto" in watcher else "--claude-wait"
            if waiter == "--claude-wait-auto":
                watch.remove("--after-state")
                verify.append("--wait")
            print("WATCH", shlex.join(["python3", *watch, "--claude"]), sep="\t")
            print("WAIT", shlex.join(["python3", *watch, waiter]), sep="\t")
            # Current waiters provide TAKE and REARM only when a one-shot
            # notice arrives. Older releases still need their startup recipe.
            if waiter == "--claude-wait":
                print("One-shot WAIT exit 0 with INBOX_CHANGED only: honor pauses, TAKE, restart WAIT and VERIFY.")
                describe = ["--describe"] if b"--describe" in watcher else []
                intake = (watch_inbox.claude_intake(root, args.self_id) if hasattr(watch_inbox, "claude_intake")
                          else shlex.join([*mailbox, "take", "--self", args.self_id, *describe]))
                print("TAKE", intake, sep="\t")
        else:
            print("WATCH", shlex.join(["python3", *watch, "--until-notice"]), sep="\t")
        print("VERIFY", shlex.join(verify), sep="\t")
        return
    if args.monitor == "detection" and b"--announce-start" in Path(watch[0]).read_bytes():
        watch.append("--announce-start")
    else:
        print("VERIFY", shlex.join(verify), sep="\t", flush=True)
    if args.monitor == "codex":
        watch.append("--codex-auto")
    elif args.monitor == "queue":
        watch.extend(["--notify", str(scripts / "notify_codex.py")])
    os.execvp("python3", ["python3", "-IB", *watch])


@contextmanager
def settings(files, module_name="mailbox_sync_io"):
    """Load only the pinned modules needed for settings, even in a read-only session."""
    # software.load has verified the entire manifest. Never import from the
    # caller's project or reopen paths between verification and execution.
    modules = {}
    try:
        for name in ("watch_inbox", "mailbox_store", module_name):
            if name in sys.modules:
                raise ValueError("Run setup.py in a fresh isolated Python process")
            path = "scripts/" + name + ".py"
            module = modules[name] = ModuleType(name)
            sys.modules[name] = module
            exec(compile(files[path], path, "exec"), module.__dict__)
        yield modules[module_name]
    finally:
        for name in modules:
            del sys.modules[name]


def configure(argv):
    parser = argparse.ArgumentParser(description="Inspect local cloud roots or save one confirmed account.")
    parser.add_argument("key", nargs="?", help="owncloud/NAME or onedrive/NAME")
    parser.add_argument("path", nargs="?", type=Path)
    parser.add_argument("--replace", metavar="OLD_PATH")
    args = parser.parse_args(argv)
    if bool(args.key) != bool(args.path) or (args.replace and not args.key):
        parser.error("Use configure [PROVIDER/NAME PATH [--replace OLD_PATH]]")
    _, files = software.load(None, False)
    with settings(files) as cloud:
        cloud.configure(args.key, args.path, args.replace)


def resolve_account(args, files):
    # Resolve before staging anything beside a proposed local SAMS folder.
    with settings(files) as mailbox_sync_io:
        if not hasattr(mailbox_sync_io, "account_root"):
            raise ValueError("The invitation’s scripts do not support saved roots. "
                             "Supply the full local path to the synced folder.")
        args.provider_root = mailbox_sync_io.account_root(args.account)
        args.sync = args.provider_root / args.share


def start_login(args):
    """Use a verified copy of the exact software already installed in this conversation."""
    from upgrade import recognized
    if sys.platform != "darwin" or not os.environ.get("CODEX_THREAD_ID") or os.environ.get("CLAUDE_CODE_SESSION_ID"):
        raise ValueError("Run from the owning Codex session on macOS.")
    root = args.folder.expanduser().absolute()
    if root.resolve(strict=True) != root or os.path.lexists(root / ".sams-upgrade"):
        raise ValueError("Check the original SAMS folder and finish any interrupted upgrade.")
    pins = json.loads((software.HERE / "software.json").read_bytes())
    files = software.checkout(root)
    if recognized(root, pins, files=files)[0] != pins[0]:
        raise ValueError("Use the matching setup skill or upgrade this conversation before enabling supervision.")
    if args.action == "recover":
        # A failed job may have left a damaged cache. Use only the verified
        # installation bytes for registration inspection and leave the cache alone.
        with tempfile.TemporaryDirectory(prefix="sams-recover-") as temporary:
            verified = Path(temporary)
            stage(verified, files)
            sys.path.insert(0, str(verified / "scripts"))
            try:
                from codex_watch import local_store, participant_id, recover_registration
                return recover_registration(local_store(root, participant_id(args.self_id)))
            finally:
                sys.path.pop(0)
    with settings(files, "codex_login") as login:
        from mailbox_store import Store, configuration, require
        store = Store(root, args.self_id, configuration(root))
        require(store.cfg["storage"] in ("local", "git"), "Supervision requires a shared folder")
        store.require_active()
        scripts = login.prepare(root, files)
    sys.path.insert(0, str(scripts))
    from codex_watch import local_store, participant_id
    from mailbox_session import manage
    store = local_store(root, participant_id(args.self_id))
    request = argparse.Namespace(command="start", manual=False, handoff=None, queue_only=False,
                                 reviewed_note=args.reviewed_note)
    return manage(store, request, login=(scripts, args.preview_bytes))


def rearm(args, installed, store):
    """Begin intake only after a fully verified update and release of the maintenance locks."""
    from mailbox_session import manage
    print("REARM\tChecking.", flush=True)
    if store.cfg["storage"] in ("remote", "sync"):
        store.require_replica()
    store.require_active()
    login = None
    if args.macos:
        import codex_login
        from mailbox_store import require
        require(store.cfg["storage"] in ("local", "git"), "Supervision requires a shared folder")
        login = codex_login.prepare(installed.root, installed.files), args.preview_bytes
    request = argparse.Namespace(command="start", manual=False, handoff=None, queue_only=args.queue_only,
                                 reviewed_note=args.reviewed_note)
    return manage(store, request, login=login, installed=installed)


def main():
    if sys.version_info < (3, 9):
        raise ValueError("SAMS requires Python 3.9+ as python3 on PATH. See PATHS.md")
    if sys.argv[1:2] == ["configure"]:
        return configure(sys.argv[2:])
    if sys.argv[1:2] and sys.argv[1] in ("permit", "revoke", "permissions"):
        _, files = software.load(None, False)
        with settings(files, "mailbox_permit") as permit:
            return permit.manage(sys.argv[1:])
    args = arguments()
    if args.action in ("start", "recover"):
        software.check_skill()
        return start_login(args)
    if args.action == "upgrade":
        # An interrupted upgrade needs its original skill for rollback.
        if not os.path.lexists(args.folder.expanduser() / ".sams-upgrade"):
            software.check_skill()
        from upgrade import upgrade
        installed = upgrade(args, stage)
        codex = (sys.platform == "darwin" and os.environ.get("CODEX_THREAD_ID")
                 and not os.environ.get("CLAUDE_CODE_SESSION_ID"))
        if not (codex or args.rearm):
            return
        from mailbox_store import Store
        store = Store(installed.root, args.self_id, installed.verify())
        if codex:
            from codex_login import refresh
            try:
                refresh(store, installed.files, verify=installed.verify)
            except (OSError, ValueError) as error:
                print(f"LOGIN_UNCHANGED\tCheck the saved preference before the next login start. {error}")
        if args.rearm:
            return rearm(args, installed, store)
        return
    if args.account:
        commit, files = software.load(args.ref, args.download)
        resolve_account(args, files)
    root = destination(args)
    if not args.account:
        commit, files = software.load(args.ref, args.download)
    with tempfile.TemporaryDirectory(dir=root.parent, prefix=".sams-") as tmp:
        stage_dir = Path(tmp)
        stage(stage_dir, files)
        ready = prepare(args, root, stage_dir)
    phase = "FOLDER_ONLY" if args.monitor == "off" else "MONITOR_PENDING"
    header = ready.removeprefix("READY")
    if args.monitor != "off" and args.action == "create" and (args.sync or args.remote):
        # Every invitation already contains the full roster and exchange token.
        header = "\t" + ready.split("\t")[-2]
    print(phase + header)
    if args.action == "create":
        for peer in args.peers:
            print(invitation(args, root, peer, commit, ready.split("\t")[-1]))
    sys.stdout.flush()
    return monitor(args, root)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, argparse.ArgumentTypeError) as error:
        sys.exit(f"Setup stopped: {error}")
