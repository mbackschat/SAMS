"""SAMS — Simple Agent Messaging System. Publish messages and recover outstanding work."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

import mailbox_batch
import mailbox_history
from mailbox_entries import PREVIEW_SIZES, check, incoming_summary, mark, status, summary, take
from mailbox_send import cancel, reconcile, send, sent_status
from mailbox_store import Store, add_local, atomic, configuration, initialize, lock, require, safe
from mailbox_version import VERSION
from watch_inbox import participant_id, watcher_status


def arguments(argv):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--version", action="version", version=f"SAMS {VERSION}")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent,
                        help="SAMS folder containing docs/COMMUNICATION.md")
    commands = parser.add_subparsers(dest="command", required=True)
    update = commands.add_parser("check-update", allow_abbrev=False, help="compare SAMS with the latest GitHub release")
    update.add_argument("--via-gh", action="store_true", help="use your configured GitHub CLI account")
    init = commands.add_parser("init", help="initialize or verify an exchange for two or more participants")
    init.add_argument("--participants", nargs="+", type=participant_id, required=True, metavar="ID",
                      help="initial roster of at least two distinct IDs")
    init.add_argument("--storage", choices=("local", "git"))
    location = init.add_mutually_exclusive_group()
    location.add_argument("--sync-folder", type=Path, help="empty dedicated replicated folder outside the SAMS folder")
    location.add_argument("--remote", help="empty dedicated Git remote for an exchange across machines")
    init.add_argument("--self", dest="who", type=participant_id, help="local writer for --remote or --sync-folder")
    add = commands.add_parser("add", help="add participant IDs to the current exchange")
    add.add_argument("--self", dest="who", type=participant_id, help="verify the existing caller before adding IDs")
    add.add_argument("--participants", nargs="+", required=True, type=participant_id, metavar="ID")
    join = commands.add_parser("join", help="claim an ID in a remote exchange from a fresh SAMS folder")
    location = join.add_mutually_exclusive_group(required=True)
    location.add_argument("--remote")
    location.add_argument("--sync-folder", type=Path, help="local replica of the creator's synced folder")
    join.add_argument("--self", dest="who", type=participant_id, required=True)
    move = commands.add_parser("rebind", allow_abbrev=False, help="verify a moved synced folder without initializing")
    move.add_argument("--self", dest="who", type=participant_id, required=True)
    move.add_argument("--sync-folder", required=True, type=Path)
    move.add_argument("--previous-root", type=Path, help="former provider root if its saved mapping changed")
    move.add_argument("--apply", action="store_true", help="save the verified location in this replica")
    for command in (init, join, move):
        command.add_argument("--sync-root", help="optional configured account, e.g. owncloud/work")
    join.add_argument("--exchange", required=True, help="fingerprint printed by the creator")
    join.add_argument("--participants", dest="expected_roster", type=participant_id, nargs="+", metavar="ID",
                      help="require the invitation's complete participant list before claiming this ID")
    doctor = commands.add_parser("doctor", help="check access or audit records without exchanging messages")
    doctor.add_argument("--self", dest="who", type=participant_id, required=True)
    doctor.add_argument("--audit", action="store_true", help="inspect one participant's records without syncing or repairing")
    doctor.add_argument("--remote", help="approved Git URL before setup (uses configured remote after setup)")
    doctor.add_argument("--sync-folder", type=Path, help="check a fresh creator or joiner before synced setup")
    doctor.add_argument("--exchange", help="with --sync-folder, verify a join invitation without claiming the ID")
    doctor.add_argument("--test-dir", type=Path, help="also try a temporary write in a separate existing directory")
    doctor.add_argument("--codex", action="store_true", help="also test the optional Codex WebSocket client with python3 on PATH")
    help_text = {"take": "record complete incoming entries", "status": "list outstanding work",
                 "start": "recover work and verify or start this session's monitoring",
                 "pause": "save a pause and wait for this session's jobs to stop",
                 "resume": "release an owner-approved pause and start monitoring",
                 "close": "retire this SAMS folder after all local participants pause",
                 "reopen": "restore a closed SAMS folder without starting monitors",
                 "check": "take new messages and show counts with up to ten changes",
                 "checkpoint": "save a prepared snapshot or repair optional history",
                 "send": "publish a Markdown body from stdin", "reply": "reply to a recorded incoming message",
                 "mark": "record a status and note for one or more messages without replying"}
    for name, description in help_text.items():
        cmd = commands.add_parser(name, help=description, allow_abbrev=name not in ("start", "pause", "resume"))
        cmd.add_argument("--self", dest="who", type=participant_id, required=True,
                         action="append" if name == "mark" else "store")
        if name in ("start", "resume"):
            cmd.add_argument("--manual", action="store_true",
                             help="one-time intake with monitoring stopped. Omit to start or reuse a watcher")
            cmd.add_argument("--queue-only", action="store_true", help="use only idle Codex notifications")
            cmd.add_argument("--session-only", action="store_true",
                             help="start in Codex without restoring a saved login job this time")
            cmd.add_argument("--reviewed-note", metavar="TOKEN", help="confirm the unchanged recovery note after review")
            cmd.add_argument("--handoff", metavar="TOKEN", help="replace a retired Codex chat with owner approval")
        if name in ("check", "take"):
            cmd.add_argument("--describe", action="store_true",
                             help="identify new messages by sender, number, subject and UTC send time")
        if name == "check":
            cmd.add_argument("--if-watcher", metavar="GENERATION",
                             help="require the live watcher from the notice and use locally verified arrivals")
            cmd.add_argument("--read", nargs="?", choices=("auto", *map(str, PREVIEW_SIZES)), const="auto",
                             help="include untrusted Markdown (adaptive with --describe, 8 KiB per check)")
            cmd.add_argument("--pending", action="store_true", help="also recover earlier outstanding work")
        if name == "status":
            cmd.add_argument("--check-access", action="store_true",
                             help="with --watcher at startup, test foreground state writes with temporary files")
            cmd.add_argument("--notices", action="store_true", help="include the last four wake-up results with --watcher")
            cmd.add_argument("--wait", action="store_true", help="wait for both Claude jobs with --watcher and verify ownership")
            view = cmd.add_mutually_exclusive_group()
            view.add_argument("--watcher", action="store_true", help="inspect the local watcher as JSON without syncing")
            view.add_argument("--sent", nargs="?", const="", metavar="ID",
                              help="check recipient records for one or the last ten publications without syncing")
            view.add_argument("--summary", action="store_true", help="show outstanding counts without details")
            view.add_argument("--limit", type=int, help="show 1 to 100 locally recorded rows without syncing")
            cmd.add_argument("--after", help="continue a local page using its NEXT token")
        if name == "checkpoint":
            note = cmd.add_mutually_exclusive_group()
            note.add_argument("--snapshot", type=Path, help="replace your recovery note with this UTF-8 file")
            note.add_argument("--stdin", action="store_true", help="replace your recovery note with UTF-8 from stdin")
        if name in ("send", "reply"):
            if name == "reply":
                cmd.add_argument("reply_to", metavar="ID", help="incoming ID already recorded by take or check")
                cmd.set_defaults(command="send", to=None)
                cmd.add_argument("--complete", action="store_true", help="settle the request once this reply is sent")
                cmd.add_argument("--permitted", action="store_true", help="require a current local permit for this sender")
            else:
                cmd.set_defaults(complete=False)
                cmd.add_argument("--to", type=participant_id, required=True)
                cmd.add_argument("--reply-to", help="incoming ID already recorded by take or check")
            cmd.add_argument("--subject", help="required for a new thread, otherwise defaults to Re: original subject")
            cmd.add_argument("--attach", type=Path, action="append", default=[], help="attach a file (repeatable)")
            cmd.add_argument("--thread", help="original thread ID when the message lacks a Thread header")
            cmd.add_argument("--id", help="retry an existing SAMS send with identical inputs")
        if name == "mark":
            cmd.description = description.capitalize() + ". Use full IDs from check or status."
            cmd.formatter_class = argparse.RawDescriptionHelpFormatter
            cmd.epilog = f"""One shared decision
  python3 -IB scripts/mailbox.py mark --self b --id a-1 a-2 --status completed --note "Reviewed"

Different decisions, one quoted JSON object per ID
  python3 -IB scripts/mailbox.py mark --self b --batch '{{"id":"a-1","status":"completed","note":"Reviewed"}}' '{{"id":"a-2","status":"blocked","note":"Waiting"}}'

For longer lists use the same objects on stdin, one per line
  python3 -IB scripts/mailbox.py mark --self b --batch <<'JSONL'
{{"id":"a-1","status":"completed","note":"Reviewed"}}
{{"id":"a-2","status":"blocked","note":"Waiting for input"}}
JSONL

Or use --batch < decisions.jsonl with an already reviewed file.
Use id and status (pending, blocked or completed). The optional note is text.
Limit {mailbox_batch.MAX_ROWS} pending messages, {mailbox_batch.MAX_BYTES} bytes of UTF-8 for --batch.
One invalid decision rejects the batch. Identical retries are safe.
MARKED counts confirmed decisions. PENDING and BLOCKED count remaining work."""
            selection = cmd.add_mutually_exclusive_group(required=True)
            selection.add_argument("--id", dest="ids", metavar="ID", action="extend", nargs="+",
                                   help="one ID or several pending IDs sharing a status and note")
            selection.add_argument("--batch", nargs="*", action="append", metavar="JSON",
                                   help="individual decisions as arguments or, with no arguments, JSON Lines on stdin")
            cmd.add_argument("--status", choices=(*mailbox_batch.STATUSES, "cancelled"), action="append",
                             help="required with --id. Only one unpublished send may be cancelled")
            cmd.add_argument("--note", "--ref", action="append", metavar="TEXT",
                             help="save a next step, blocker, result or cancellation reason without sending it")
    args = parser.parse_args(argv)
    if args.command == "mark":
        if len(args.who) != 1:
            parser.error("Use exactly one --self for all decisions")
        args.who = args.who[0]
        if args.batch is not None:
            if len(args.batch) != 1 or args.status or args.note:
                parser.error("Use --batch once with status and optional note in each JSON object. See mark --help")
            args.batch = args.batch[0]
        elif len(args.status or []) != 1:
            parser.error("Use exactly one --status with --id. For different decisions use --batch")
        if args.note and len(args.note) != 1:
            parser.error("Use one --note. --ref is an alias for --note. For different notes use --batch")
        args.note = args.note[0] if args.note else ""
        if args.ids:
            args.status = args.status[0]
            if len(args.ids) == 1:
                args.id = args.ids[0]
            elif args.status == "cancelled":
                parser.error("Cancel one unpublished send at a time")
    if args.command == "check" and args.read:
        if args.read != "auto":
            args.read = int(args.read)
        elif not args.describe:
            args.read = PREVIEW_SIZES[0]
    if args.command == "send" and not args.reply_to and (not args.to or args.subject is None):
        parser.error("A new message requires --to and --subject")
    if args.command == "status":
        if args.check_access and (not args.watcher or args.wait or args.notices):
            parser.error("Use --check-access with --watcher alone at startup")
        if args.wait and (not args.watcher or args.notices):
            parser.error("Use --wait with --watcher alone for Claude startup")
        if args.notices and not args.watcher:
            parser.error("--notices requires --watcher")
        if args.limit is not None and not 1 <= args.limit <= 100:
            parser.error("--limit must be between 1 and 100")
        if args.after is not None and args.limit is None:
            parser.error("--after requires --limit")
    return args


def execute(args, source, *, binding=None):
    root = args.root.resolve(strict=True)
    # Older layouts kept the protocol beside scripts/. Reject a modern
    # docs/ path so it cannot become a second exchange.
    if not safe(root / "docs/COMMUNICATION.md").is_file():
        require((root.name != "docs" or (root / "scripts/mailbox.py").is_file())
                and safe(root / "COMMUNICATION.md").is_file(),
                "Expected the SAMS folder containing docs/COMMUNICATION.md")
    if args.command in ("close", "reopen"):
        from mailbox_closure import set_closed
        set_closed(root, args.who, args.command == "close")
        print("CLOSED" if args.command == "close" else "REOPENED")
        return
    if args.command == "doctor":
        require(args.exchange is None or args.sync_folder is not None, "Use --exchange with --sync-folder")
        require(args.sync_folder is None or not (args.audit or args.remote is not None or args.test_dir),
                "Check --sync-folder separately from --audit, --remote and --test-dir")
        if args.audit:
            from mailbox_audit import audit
            require(not (args.remote or args.test_dir or args.codex), "Run access probes separately from --audit")
            return audit(root, args.who)
        from mailbox_access import diagnose
        return diagnose(root, args)
    if args.command == "add":
        require(len(set(args.participants)) == len(args.participants), "Supply distinct participant IDs")
        with lock(root):
            cfg = configuration(root)
            if args.who is not None:
                caller = Store(root, args.who, cfg)
                if cfg["storage"] in ("remote", "sync"):
                    caller.require_replica()
                caller.require_active()
            if cfg["storage"] == "sync":
                from mailbox_sync_members import add
                return add(root, cfg, args.participants)
            if cfg["storage"] == "remote":
                from mailbox_remote import add_remote
                cfg = add_remote(root, cfg, args.participants)
            else:
                cfg = add_local(root, cfg, args.participants)
            suffix = [cfg["anchor"]] if cfg["storage"] == "remote" else []
            print("READY", *cfg["participants"], cfg["storage"], *suffix, sep="\t")
        return
    if args.command in ("init", "join"):
        require(args.sync_folder is not None or not args.sync_root, "Use --sync-root with --sync-folder")
        with lock(root):
            if args.sync_folder is not None:
                from mailbox_sync_members import setup
                require(args.who and getattr(args, "storage", None) is None,
                        "Use --sync-folder with --self and without --storage")
                setup(root, args)
                return
            if args.command == "join" or args.remote is not None:
                from mailbox_remote import setup
                require(args.command == "join" or args.storage is None, "Choose --remote or --storage")
                setup(root, args)
                return
            require(not args.who, "--self is only used for remote setup")
            cfg = initialize(root, args.participants)
            if args.storage == "git" and cfg["storage"] == "local":
                require(not safe(root / "state/exchange/adding.json").exists(), "Finish participant addition first")
                cfg = mailbox_history.enable(root, cfg)
            require(args.storage in (None, cfg["storage"]), "Unsupported storage change")
            print("READY", *cfg["participants"], cfg["storage"], sep="\t")
        return
    cfg = configuration(root)
    store = Store(root, args.who, cfg)
    remote = cfg["storage"] == "remote"
    synced = cfg["storage"] == "sync"
    if remote or synced:
        store.require_replica()
    if args.command in ("start", "pause", "resume"):
        from mailbox_session import manage
        return manage(store, args)
    changes = args.command in ("take", "check", "send", "mark") or (
        args.command == "status" and not args.limit and not args.watcher and args.sent is None and (remote or synced))
    require_active = changes and not getattr(args, "resuming", False)
    if synced and require_active:
        store.require_active()
    if args.command == "rebind":
        require(synced, "Only a synced folder can be rebound")
        from mailbox_sync import rebind
        return rebind(store, args)
    if remote:
        from mailbox_remote import local_queue, synchronize
    if synced:
        import mailbox_sync
    if args.command == "status" and (args.watcher or args.sent is not None):
        if binding:
            binding.validate(store)
        if args.wait:
            from watch_inbox import claude_startup_status
            status_info, ready = claude_startup_status(store)
            print(json.dumps(status_info))
            require(ready, "Verify both Claude tasks and ownership. Honor pauses. Check WAIT for INBOX_CHANGED.")
        elif args.watcher:
            status_info = watcher_status(store, notices=args.notices, handoff=args.check_access)
            if store.paused():
                status_info["paused"] = True
            if args.check_access:
                from mailbox_access import check_state_writes
                status_info["stateWrite"] = "unchecked"
                if status_info["state"] == "stopped" or (
                        status_info["state"] == "running" and status_info["owner"] == "match"):
                    require(not (root / ".sams-upgrade").exists(), "Interrupted upgrade. Recover the SAMS folder first.")
                    check_state_writes(store)
                    status_info["stateWrite"] = "ok"
            print(json.dumps(status_info))
        else:
            sent_status(store, args.sent)
        return
    guarded = args.command == "check" and args.if_watcher is not None
    decisions = None
    if args.command == "mark" and (args.batch is not None or len(args.ids) > 1):
        decisions = mailbox_batch.selection(args, source)
    if synced and not guarded and (args.command in ("take", "check") or
                                   (args.command == "status" and not args.limit)):
        if binding:
            binding.validate(store)
        mailbox_sync.synchronize(store)
    if synced and args.command == "send":
        # Keep close from hiding an already committed ID across the two
        # participant-lock windows of a synced publication.
        with lock(root / "state/exchange", shared=True):
            return mailbox_sync.publish_message(store, args, source or sys.stdin.buffer, binding)
    with lock(store.directory, timeout=31 if remote or synced else 5 if guarded else 0):
        require(not (root / ".sams-upgrade").exists(), "Interrupted upgrade. Recover the SAMS folder first.")
        if binding:
            binding.validate(store)
        if require_active:
            store.require_active()
        if guarded:
            from mailbox_notices import split_guard
            generation, token = split_guard(args.if_watcher)
            watcher = watcher_status(store, generation=generation)
            # A parked watcher keeps the same generation. The writer lock
            # excludes replacement while an already accepted notice is taken.
            require(watcher["state"] in ("running", "maintenance"), "Stale notice. Verify monitoring before intake")
            if watcher["mode"] == "claude":
                require(token and watcher["owner"] == "match" and watcher.get("waiterMode") == "continuous",
                        "Stale notice. Verify the owning Claude session before intake")
            elif watcher["mode"] == "codex" or token or remote or synced:
                require(watcher["mode"] == "codex" and watcher["owner"] == "match",
                        "Stale notice. Verify the owning Codex thread before intake")
        if args.command == "check":
            idle = store.load_for_check()
        else:
            store.load()
        if args.command in ("take", "check") and os.environ.get("CLAUDE_CODE_SESSION_ID"):
            monitor = watcher_status(store)
            if (monitor.get("mode") == "claude" and monitor["owner"] == "match"
                    and monitor["state"] == "running" and monitor["wake"] == "detection-only"):
                print("CLAUDE_WAITER\tDetection only. Honor pauses. Restart only WAIT in Background Bash "
                      "and verify both jobs. See docs/runtimes/CLAUDE-CODE.md#cycle", file=sys.stderr)
        if args.command == "send" or (args.command in ("status", "check") and not remote):
            reconcile(store)
        pending = []
        if remote and (guarded or (args.command == "status" and args.limit)):
            pending = local_queue(store)
        elif remote and args.command in ("take", "status", "check"):
            pending = synchronize(store) or []
        extra_bytes = 0
        if synced and args.command in ("check", "status"):
            pending, extra_bytes = mailbox_sync.local_queue(
                store, details=not getattr(args, "limit", None), summary=args.command == "check" or args.summary)
        changed = False
        if args.command == "take":
            changed = take(store, describe=args.describe)
        elif args.command == "check":
            changed, arrivals, blocked = check(store, pending, idle=idle, preview_bytes=args.read,
                                               from_watcher=(remote or synced) and guarded, extra_bytes=extra_bytes,
                                               describe=args.describe, include_pending=args.pending)
            if guarded and token:
                from mailbox_notices import remember
                remember(store.directory, args.if_watcher, arrivals=arrivals, blocked=blocked)
        elif args.command == "status" and args.summary:
            summary(store, pending)
        elif args.command == "status":
            status(store, pending, args.limit, args.after)
        elif args.command == "mark":
            if decisions is not None:
                changed = mailbox_batch.apply(store, decisions)
            elif args.status == "cancelled":
                changed = cancel(store, args)
            else:
                changed = mark(store, args.id, args.status, args.note)
        elif args.command == "send":
            if remote and args.to and args.to != store.who and args.to not in store.peers:
                synchronize(store, receive=False)
            changed, mid, path = send(store, args, source or sys.stdin.buffer)
            if remote:
                pending = synchronize(store, receive=False) or []
            result = "QUEUED" if any(key == mid for key, _ in pending) else "SENT"
            print(result, mid, path, sep="\t")
            if args.complete and result == "QUEUED":
                print("Pending. After Git publication retry with identical input and the original request ID. "
                      "Require SENT then MARKED.", file=sys.stderr)
            if args.complete and result == "SENT":
                changed = mark(store, args.reply_to, "completed", mid) or changed
                print("MARKED", args.reply_to, "completed", sep="\t")
        elif args.command == "checkpoint":
            data = ((source or sys.stdin.buffer).read() if args.stdin
                    else (args.snapshot or store.snapshot).read_bytes())
            data.decode("utf-8")
            if args.snapshot or args.stdin:
                require(data.strip(), "Refusing an empty recovery note")
                atomic(store.snapshot, data)
            if len(data) > 8192:
                print(f"Snapshot is {len(data)} bytes. Retain essential obligations and report the overrun.",
                      file=sys.stderr)
        if store.cfg["storage"] == "git" and (changed or args.command in ("checkpoint", "status", "check")):
            mailbox_history.checkpoint(store, "status" if args.command == "check" and not changed else args.command)
        if args.command == "mark":
            if decisions is None:
                print("MARKED", args.id, args.status, sep="\t")
            else:
                print("MARKED", len(decisions), sep="\t")
                incoming_summary(store)
        elif args.command == "checkpoint":
            print("CHECKPOINT", len(data), sep="\t")


def main(argv=None, source=None):
    args = arguments(argv)
    if args.command == "check-update":
        from mailbox_version import check_update
        return check_update(via_gh=args.via_gh)
    try:
        return execute(args, source) or 0
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, argparse.ArgumentTypeError, subprocess.SubprocessError) as error:
        print(f"SAMS {args.command} error: {error}", file=sys.stderr)
        from mailbox_access import file_hint
        hint = file_hint(error, guarded=args.command == "check" and args.if_watcher is not None)
        if hint:
            print(hint, file=sys.stderr)
        return 1
