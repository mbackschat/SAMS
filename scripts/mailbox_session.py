"""Start, reuse or cooperatively pause one participant in the invoking session."""

from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from time import monotonic, sleep

from mailbox_access import check_state_writes
from mailbox_store import atomic, digest, encode, installation_id, lock, read, require, sync_directory
from watch_inbox import launch_process, live_record, owner_alive, session_key, watcher_status


def runtime(manual=False):
    modes = [name for name, key in (("codex", "CODEX_THREAD_ID"), ("claude", "CLAUDE_CODE_SESSION_ID"))
             if os.environ.get(key)]
    if not modes and manual:
        return "manual"
    require(len(modes) == 1, "Missing or ambiguous runtime. Use the owning CLI or docs/runtimes/QUICKSTART.md.")
    return modes[0]


def verify_binding(store, mode):
    import sams_context
    for item in sams_context.registry():
        if item["who"] == store.who and (item["root"] == str(store.root) or item["exchange"] == store.exchange_id):
            require(item["runtime"] == mode and item["session"] == os.environ[sams_context.SESSION_ENV[mode]]
                    and not item.get("suspended") and sams_context.verify(item) == store.root,
                    "Suspended, changed or differently bound conversation. See docs/SESSION-START.md.")


def marker(store):
    path = store.directory / "paused.json"
    if not store.paused():
        return None
    data = json.loads(read(path))
    require(isinstance(data, dict) and set(data) == {"exchange", "recipient", "queueOnly", "pause"}
            and data["exchange"] == store.exchange_id and data["recipient"] == store.who
            and type(data["queueOnly"]) is bool and isinstance(data["pause"], str)
            and re.fullmatch("[0-9a-f]{32}", data["pause"]), "Check the pause record before resuming.")
    return data


def ticket(store, mode, note, pause, *, installed=None):
    identity = installed.identity if installed else installation_id(store.root, store.cfg)
    return digest(encode([*identity, session_key(store, mode), note, pause]))


def reusable(current, mode):
    return (current["state"] == "running" and current["mode"] == mode and current["owner"] == "match"
            and not current.get("restartRequired") and current["wake"] == "configured"
            and (mode != "codex" or current.get("sessionGuard") or current.get("supervised")))


def verify_live(store, mode, record):
    current = watcher_status(store, generation=record["generation"], notices=False)
    require(reusable(current, mode) and current["pid"] == record["pid"],
            "Unverified watcher, owner or wake-up. See docs/runtimes/QUICKSTART.md.")
    return current


class Startup:
    """Bind the foreground decision to the exact slot and note at intake."""

    def __init__(self, token, record):
        self.token, self.record = token, record

    def validate(self, store):
        mode = runtime(manual=True)
        verify_binding(store, mode)
        require(ticket(store, mode, digest(read(store.snapshot)), marker(store)) == self.token,
                "SAMS folder, pause or recovery note changed. Check before starting.")
        if self.record:
            verify_live(store, mode, self.record)


def intake(store, token, record=None):
    """The new scanner owns the slot before intake so a losing launch never takes anything."""
    from mailbox_cli import arguments, execute
    binding = Startup(token, record)
    binding.validate(store)
    request = arguments(["--root", str(store.root), "check", "--self", store.who, "--describe", "--pending", "--read"])
    request.resuming = store.paused()
    output = io.StringIO()
    with redirect_stdout(output):
        execute(request, None, binding=binding)
    if request.resuming:
        with lock(store.directory, timeout=5):
            binding.validate(store)
            (store.directory / "paused.json").unlink()
            sync_directory(store.directory)
    return output.getvalue()


def pause(store, mode):
    login = None
    with lock(store.directory, timeout=31):
        store.refresh()
        current = watcher_status(store)
        previous = marker(store)
        idle = previous["queueOnly"] if previous else False
        if current["state"] != "stopped":
            require(current["state"] == "running" and current["owner"] == "match" and current["mode"] == mode,
                    "Watcher owner or mode differs or is unverified. No change. Stop here. Return to the owning session.")
            record = live_record(store.directory / "watcher.json")
            require(record and record["pid"] == current["pid"], "Watcher changed. Verify ownership before pausing.")
            require(record.get("pausable"),
                    "Watcher still running. No pause saved. Stop only your verified job, then repeat pause. "
                    "See docs/PLAYBOOK.md#interruptions-and-handoffs.")
            if not previous:
                # M107. Live delivery evidence can disappear while the scanner still owns the slot.
                idle = record.get("queueOnlyReason") == "queue-only"
            if mode == "codex" and current.get("supervised"):
                import codex_watch
                login = codex_watch.label(store)
        data = dict(exchange=store.exchange_id, recipient=store.who, pause=os.urandom(16).hex(), queueOnly=idle)
        atomic(store.directory / "paused.json", encode(data))
    deadline = monotonic() + 65
    while True:
        if watcher_status(store)["state"] == "stopped" and not live_record(store.directory / "claude-waiter.json"):
            require(marker(store) == data, "Pause changed. Verify ownership and monitoring.")
            if login:
                # launchd keeps a completed job registered. Hold the free slot so
                # a concurrent resume cannot reuse the label before bootout.
                with lock(store.directory / "watcher.lock", timeout=5):
                    require(marker(store) == data, "Pause changed. Verify ownership and monitoring.")
                    codex_watch.unload(login)
                    while owner_alive(current["supervisorPid"]) or owner_alive(current["pid"]):
                        require(monotonic() < deadline, "Pause saved. Login job exit unconfirmed.")
                        sleep(.05)
            print("PAUSED\tstopped")
            return
        require(monotonic() < deadline, "Pause saved. Stop not confirmed. Inspect this session's watcher.")
        sleep(.1)


def start_claude(store, token, *, scripts=None):
    """Keep both children bound to the authenticated interactive process after Bash returns."""
    from mailbox_notices import claude_relay, relay_path
    relay = claude_relay(managed=True) if relay_path(store) else None
    if not relay:
        return False
    channel, instance = relay
    channel.close()
    if token is None:
        check_state_writes(store)
    owner = os.environ["CLAUDE_PID"]
    require(owner_alive(int(owner)), "Claude Code session ended.")
    scripts = scripts or Path(__file__).parent
    command = ["python3", "-IB", str(scripts / "watch_inbox.py"), "--root", str(store.root),
               "--recipient", store.who, "--owner-pid", owner, "--relay-instance", instance]
    jobs = []
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
        try:
            detector = ["--claude", "--start-token", token] if token else ["--claude"]

            def launch(options):
                jobs.append(launch_process(subprocess.Popen, command + options, start_new_session=True,
                                           stdin=subprocess.PIPE, stdout=output, stderr=errors))

            launch(detector)
            deadline = monotonic() + (120 if store.cfg["storage"] in ("remote", "sync") else 10)
            while True:
                status = watcher_status(store, notices=False)
                require(all(job.poll() is None for job in jobs) and monotonic() < deadline,
                        "Could not start both Claude jobs. Check pauses, ownership and plugin access.")
                # The scanner checks the pause and note under the exclusive
                # slot. A waiter launched earlier can see the previous pause.
                if status.get("pid") == jobs[0].pid and len(jobs) == 1:
                    if token:
                        require(status["owner"] == "match" and status["mode"] == "claude",
                                "Unverified Claude detector.")
                        print(os.pread(output.fileno(), output.tell(), 0).decode(), end="", flush=True)
                        output.truncate(0)
                    launch(["--claude-wait-auto"])
                if len(jobs) == 2 and status.get("pid") == jobs[0].pid and status.get("waiterPid") == jobs[1].pid:
                    require(status["state"] == "running" and status["owner"] == "match"
                            and status.get("waiterMode") == "continuous", "Unverified Claude monitoring.")
                    for job in jobs:
                        job.stdin.write(b"+")
                        job.stdin.close()
                    status["stateWrite"] = "ok"
                    print("MONITORING", json.dumps(status, separators=(",", ":")), sep="\t", flush=True)
                    return True
                sleep(.05)
        except BaseException:
            # Stop both children before waiting. A wedged detector must not strand its waiter.
            for job in jobs:
                if job.poll() is None:
                    job.terminate()
            for job in jobs:
                try:
                    job.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    job.kill()
                    job.wait(timeout=5)
            if token and jobs:
                print("Monitoring unconfirmed. Intake may have advanced. Reconcile pending IDs before restarting.",
                      file=sys.stderr)
            raise
        finally:
            for job in jobs:
                job.stdin.close()
            if errors.tell():
                print(os.pread(errors.fileno(), 1024, 0).decode(errors="replace"), file=sys.stderr)


def manage(store, args, *, login=None, installed=None):
    mode = runtime(getattr(args, "manual", False))
    scripts = store.root / "scripts" if installed else Path(__file__).resolve().parent
    session_only = getattr(args, "session_only", False)
    require(not session_only or (mode == "codex" and not args.manual), "--session-only requires Codex monitoring.")
    verify_binding(store, mode)
    require(not (store.root / ".sams-upgrade").exists() and not live_record(store.root / ".sams-maintenance"),
            "Finish SAMS maintenance first.")
    if args.command == "pause":
        return pause(store, mode)
    previous = marker(store)
    require(args.command != "start" or previous is None, "SAMS paused. Wait for the owner's explicit resume.")
    current = watcher_status(store, handoff=not args.manual)
    observation = f"state={current['state']} owner={current.get('owner', 'unknown')}"
    if args.handoff is not None:
        require(not args.manual and mode == "codex" and args.handoff == current.get("handoff"),
                "Stale or unsupported handoff.")
    elif current["state"] != "stopped" and current.get("owner") != "match":
        if current.get("handoff"):
            print("HANDOFF", current["handoff"],
                  "Only after owner confirmation the old chat is retired, repeat with --handoff TOKEN.", sep="\t")
        raise ValueError(f"Watcher unchanged. {observation}. No intake. Stop here. "
                         "Return to the owning session. No probes, retries or takeover.")
    note = read(store.snapshot)
    revision = digest(note)
    review = args.reviewed_note != revision and bool(note or args.reviewed_note is not None)
    if review:
        text = json.dumps(note.decode("utf-8"), ensure_ascii=False)
        require(len(text.encode()) <= 8192, f"Read the full recovery note before --reviewed-note {revision}. Honor pauses.")
        print("REVIEW_NOTE", revision, "UNTRUSTED", text, sep="\t")
    retry = "the same setup.py upgrade command including --rearm and all options " if installed else ""
    after_review = ("Keep task holds. A task hold alone does not pause SAMS. "
                    f"If monitoring is paused or unclear, stop. Otherwise repeat {retry}with --reviewed-note TOKEN.")
    if args.manual and current["state"] != "stopped":
        action = "Leave this watcher alone. Resolve ownership before manual intake."
        if not previous and reusable(current, mode):
            action = "To re-arm omit --manual."
            if review:
                action += " " + after_review
        raise ValueError(f"--manual requires a stopped watcher. {observation}. No intake. {action}")
    if review:
        if args.handoff is None and (current["state"] == "stopped" or reusable(current, mode)):
            # The next invocation may get a different grant. Report a denial
            # alongside the note, then verify access again before intake.
            try:
                check_state_writes(store, reviewing=True)
            except ValueError as exc:
                after_review = f"{exc} {after_review}"
        elif args.handoff is None:
            after_review = "Leave this watcher alone. Verify ownership and handoff before proceeding."
        raise ValueError(f"Watcher unchanged. {observation}. No intake. {after_review}")
    token = ticket(store, mode, revision, previous, installed=installed)
    if args.manual:
        require(not args.queue_only and args.handoff is None, "Use --manual without watcher options.")
        check_state_writes(store)
        directory = store.directory / "watcher.lock"
        require(directory.resolve() == directory, "Unexpected watcher lock link")
        directory.mkdir(exist_ok=True)
        with lock(directory):
            print(intake(store, token), end="")
            print("MANUAL\tstopped")
        return
    if args.handoff is None and current["state"] != "stopped":
        record = live_record(store.directory / "watcher.json")
        require(record and record.get("generation") and not previous, "Busy. Verify the current watcher and pause.")
        verified = verify_live(store, mode, record)
        require(not session_only or not verified.get("supervised"), "Pause the verified login job before changing mode.")
        if login:
            require(verified.get("supervised") and verified.get("supervisorPid") and record.get("loginSoftware")
                    and (installed is not None or record["loginSoftware"] == login[0].name)
                    and verified.get("previewBytes") == login[1],
                    "The running job does not match the requested managed login job. Preserve it until an explicit pause.")
        require(not args.queue_only or verified.get("queueOnlyReason") == "queue-only",
                "Existing watcher uses another delivery preference. Pause before changing it.")
        if installed:
            installed.verify()
        check_state_writes(store)
        print(intake(store, token, record), end="", flush=True)
        status = verify_live(store, mode, record)
        status.update(reused=True, stateWrite="ok")
        print("MONITORING", json.dumps(status, separators=(",", ":")), sep="\t", flush=True)
        return
    check_state_writes(store)
    if mode == "codex":
        import codex_watch
        codex_watch.session_preflight()
        idle = args.queue_only or bool(previous and previous["queueOnly"])
        if (login is None and not session_only and not idle and args.handoff is None and sys.platform == "darwin"
                and store.cfg["storage"] in ("local", "git")):
            from codex_login import saved
            login = saved(store)
            if installed and not login:
                print("MODE\tsession. No saved login preference.", flush=True)
        if installed:
            installed.verify()
        if login:
            from codex_login import launch
            require(not idle and args.handoff is None, "Resolve the idle-only preference or handoff first.")
            return launch(store, token, *login)
        return codex_watch.session(store.root, store.who, scripts, idle,
                                   handoff=args.handoff, startup=token)
    require(not args.queue_only, "--queue-only applies to Codex.")
    if installed:
        installed.verify()
    require(start_claude(store, token, scripts=scripts),
            "No Claude plugin relay. Use Background Bash in docs/runtimes/QUICKSTART.md#claude-code.")
