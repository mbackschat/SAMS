#!/usr/bin/env python3
"""Notice complete inbox log entries without invoking a model or reading payloads."""

import argparse
from contextlib import contextmanager, ExitStack, nullcontext
import fcntl
import json
import math
import os
from pathlib import Path
import re
import select
import shlex
import subprocess
import sys
import tempfile
from time import monotonic, sleep


# The standalone scanner also loads through mailbox_store before any exchange write.
if sys.version_info < (3, 9):
    raise SystemExit("SAMS requires Python 3.9+ as python3 on PATH. See docs/PLAYBOOK.md#python-recovery")


# Change this whenever a resident scanner, waiter or bridge cannot safely
# continue across a software replacement. Older jobs use the manual handoff.
MAINTENANCE_PROTOCOL = 1
PATH_MAINTENANCE_PROTOCOL = 3
REPLICA_MAINTENANCE_PROTOCOL = 4
SHARED_ADAPTERS = ("pi", "opencode", "t3")


def maintenance_protocol(storage, mode):
    # Replica scanners recover interrupted receipt batches during import.
    # A shared-folder scanner only reads the intake position.
    if storage in ("remote", "sync"):
        return REPLICA_MAINTENANCE_PROTOCOL
    if mode == "codex":
        return PATH_MAINTENANCE_PROTOCOL
    return MAINTENANCE_PROTOCOL


def poll_interval(storage, requested):
    if requested is not None:
        return requested
    return 2 if storage in ("local", "git", "sync") else 30


def wait_for_interrupt(seconds, channel, claude_pid):
    """Notice Claude loss during long idle delays without polling the transport more often."""
    while seconds > 0:
        delay = min(seconds, 2) if claude_pid else seconds
        if channel:
            if select.select([channel], [], [], delay)[0]:
                return True
        else:
            sleep(delay)
        if claude_pid and not owner_alive(claude_pid):
            return True
        seconds -= delay
    return False


class RemotePolling:
    """Keep fetching promptly around local publications and incoming messages."""

    active_interval = 3
    idle_interval = 30

    def __init__(self, receipts):
        self.receipts = receipts
        self.signature = self.receipt_signature()
        self.active_at = monotonic()

    def receipt_signature(self):
        # A send settles a receipt even when its push is queued. This is only
        # a scheduling hint. The normal locked sync still verifies delivery.
        info = self.receipts.lstat()
        return info.st_ino, info.st_size, info.st_mtime_ns

    def wait(self, *, received, offline, interrupt=None, claude_pid=None):
        if offline:
            wait_for_interrupt(self.idle_interval, interrupt, claude_pid)
            return
        now = monotonic()
        if received:
            self.active_at = now
        age = now - self.active_at
        if age < 30:
            delay = self.active_interval
        elif age < 120:
            delay = 10
        else:
            delay = self.idle_interval
        deadline = now + delay
        while now < deadline:
            if wait_for_interrupt(min(self.active_interval, deadline - now), interrupt, claude_pid):
                return
            now = monotonic()
            signature = self.receipt_signature()
            if signature != self.signature:
                self.signature = signature
                self.active_at = now
                return


@contextmanager
def local_events(paths):
    """Arm before scanning so publication during or immediately after a scan also wakes us."""
    with ExitStack() as stack:
        events = None
        if hasattr(select, "kqueue"):
            try:
                events = select.kqueue()
                stack.callback(events.close)
                registered = set()
                for path in paths:
                    # A stream may have no log or even no sender directory until its first message.
                    while not path.exists():
                        if path == path.parent:
                            raise FileNotFoundError(path)
                        path = path.parent
                    if path in registered:
                        continue
                    registered.add(path)
                    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
                    stack.callback(os.close, fd)
                    changes = select.KQ_NOTE_WRITE | select.KQ_NOTE_RENAME | select.KQ_NOTE_DELETE
                    event = select.kevent(fd, filter=select.KQ_FILTER_VNODE,
                                          flags=select.KQ_EV_ADD | select.KQ_EV_CLEAR, fflags=changes)
                    events.control([event], 0, 0)
            except OSError:
                stack.close()
                events = None
        yield events


def wait_for_change(events, interval):
    if events is not None:
        try:
            events.control(None, 1, interval)
            return
        except OSError:
            pass
    sleep(interval)


class LogChanged(RuntimeError):
    """Previously observed complete log bytes were removed or rewritten."""


class Monitor:
    def __init__(self, log, required=False):
        self.log = log
        self.target = log.resolve()
        self.required = required
        self.observed = b""
        self.imported = None
        self.fast = False
        self.signature = None
        self.verify_at = 0

    def skip(self, processed):
        """Treat the first `processed` bytes as observed; they must be a complete-entry prefix of the log."""
        if processed == 0:
            return
        try:
            data = self.log.read_bytes()
        except FileNotFoundError:
            raise LogChanged(f"Processed log disappeared: {self.log}")
        if len(data) < processed or data[processed - 1:processed] != b"\n":
            raise LogChanged(f"Processed prefix of {processed} bytes is not a complete-entry prefix of {self.log}")
        self.observed = data[:processed]

    def scan(self):
        if self.log.resolve() != self.target:
            raise LogChanged(f"Unexpected link: {self.log}")
        try:
            if self.fast:
                info = self.log.stat()
                signature = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
                now = monotonic()
                # Never skip an uncommitted append after a failed hook or another stream's failure.
                if signature == self.signature and info.st_size == len(self.observed) and now < self.verify_at:
                    return self.observed, False
            data = self.log.read_bytes()
        except FileNotFoundError:
            if self.required or self.observed:
                raise LogChanged(f"Observed log disappeared: {self.log}")
            return b"", False
        self.required = True
        if self.imported is not None:
            from mailbox_store import verified_prefix
            data = data[:verified_prefix(self.imported, data)]
        if not data.startswith(self.observed):
            raise LogChanged(f"Append-only log was rewritten or truncated: {self.log}")
        if self.fast:
            self.signature = signature
            self.verify_at = now + 30
        complete = data[:data.rfind(b"\n") + 1]
        added = complete[len(self.observed):]
        # Split on LF only, like the completeness and --after checks: splitlines() would also
        # break at a bare CR and announce "- " text inside a non-entry line.
        return complete, any(line.startswith(b"- ") for line in added.split(b"\n"))

    def poll(self, deliver):
        complete, changed = self.scan()
        if changed:
            deliver(self.log, len(complete))
        self.observed = complete


def poll_streams(monitors, inbox, hook):
    from mailbox_store import stream_log
    scanned = {}
    for sender, monitor in monitors.items():
        stream_log(monitor.log)
        scanned[sender] = monitor.scan()
    sizes = {sender: len(data) for sender, (data, changed) in scanned.items() if changed}
    if sizes:
        counts = json.dumps(sizes, separators=(",", ":"))
        if callable(hook):
            hook(sizes)
        else:
            if hook:
                run_hook(hook, "--streams", str(inbox), counts)
            print(f"INBOX_CHANGED\t{counts}\t{inbox}", flush=True)
    # A failed scan or hook leaves the whole batch eligible for replay.
    for sender, (data, _) in scanned.items():
        monitors[sender].observed = data
    return bool(sizes)


def resume_monitors(root, recipient):
    from mailbox_store import Store, configuration, load_current, read, verified_prefix
    store = Store(root, recipient, configuration(root))
    if store.cfg["storage"] in ("remote", "sync"):
        store.require_replica()
    state = load_current(root, recipient, store.exchange_id)
    # Read the roster after the snapshot so it includes every recorded sender.
    store.refresh()
    monitors = {}
    for sender, path, boundary in store.streams(state):
        monitor = Monitor(path, required=boundary is not None)
        if boundary is not None:
            data = read(path)
            try:
                monitor.observed = data[:verified_prefix(boundary, data)]
            except ValueError as exc:
                raise LogChanged(f"{path}: {exc}") from exc
        monitors[sender] = monitor
    return monitors, store


class BatchedNotices:
    """Let one accepted wake cover all streams read by the next check."""

    def __init__(self, store, deliver):
        self.store = store
        self.deliver = deliver
        self.announced = {}
        self.later = {}
        self.deadline = 0

    def __call__(self, changes):
        from mailbox_store import covered
        if not self.later:
            if not changes:
                return
            if covered(self.store, self.announced):
                self.deliver(changes)
                self.announced = changes
                return
            # Start the deadline with the first additional arrival. A busy sender
            # must never postpone a follow-up indefinitely if a runtime misses a wake.
            self.deadline = monotonic() + 30
            self.later = changes
            return
        self.later.update(changes)
        if monotonic() < self.deadline and not covered(self.store, self.announced):
            return
        # A concurrent check can commit an older snapshot after a newer scan.
        # Only the verified intake prefix can retire the additional arrivals.
        if covered(self.store, self.later):
            self.announced = {}
        else:
            self.deliver(self.later)
            self.announced = self.later
        self.later = {}


def stream_notice(counts):
    """Wait for the local bridge to accept the batch before advancing detection."""
    print(json.dumps(dict(event="arrival", counts=counts)), flush=True)
    buffer = b""
    deadline = monotonic() + 60
    while select.select([sys.stdin], [], [], max(0, deadline - monotonic()))[0]:
        chunk = os.read(sys.stdin.fileno(), 128)
        if not chunk:
            break
        buffer += chunk
        while b"\n" in buffer:
            line, buffer = buffer.split(b"\n", 1)
            if line == b"ok" and not buffer:
                return
            if line != b"waiting":
                raise RuntimeError("Unexpected bridge response")
            deadline = monotonic() + 60
        if len(buffer) > 7:
            break
    raise RuntimeError("Notice acceptance uncertain. Inspect the target session before restarting")


def launch_process(start, command, **options):
    """Bridge a brief package-manager relink only when the child never started."""
    for attempt in range(7):
        try:
            return start(command, **options)
        except FileNotFoundError as error:
            if command[0] != "python3":
                raise
            if attempt == 6:
                raise RuntimeError("Restore python3 on PATH. The job did not start. See docs/PLAYBOOK.md#python-recovery") from error
            if not attempt:
                print("PYTHON_WAIT\tpython3 unavailable. Waiting up to three seconds for PATH recovery.",
                      file=sys.stderr, flush=True)
            sleep(0.5)


def run_hook(hook, *arguments):
    command = [hook] if isinstance(hook, str) else hook
    launch_process(subprocess.run, [*command, *arguments], check=True)


def notify(log, complete_bytes, hook=None):
    if hook:
        run_hook(hook, str(log), str(complete_bytes))
    print(f"INBOX_CHANGED\t{complete_bytes}\t{log}", flush=True)


def rearm_command(root, recipient, after, interval):
    """Return the command that starts the next single-notice watcher after `after` processed bytes.

    Single-notice watchers end by design, and nothing restarts them; printing the exact command in the
    exit output keeps the re-arm step in front of an agent whose context lost the runtime instructions.
    The owner PID is omitted because the next launch has a different parent.
    """
    script = Path(__file__).resolve()
    resume = ["--after-state"] if after is None else ["--after", str(after)]
    if interval is not None:
        resume.extend(["--interval", str(interval)])
    return shlex.join(["python3", str(script), "--root", str(root), "--recipient", recipient, *resume, "--until-notice"])


def owner_alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def owners_alive(args):
    # M35. A Background Bash wrapper can survive the Claude process that started it.
    return owner_alive(args.owner_pid) and (not args.claude_pid or owner_alive(args.claude_pid))


def participant_id(value):
    """Accept one portable mailbox name, never a path or an inferred identity."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", value):
        raise argparse.ArgumentTypeError("participant ID must be 1–64 lowercase ASCII letters, digits, hyphens or underscores, starting with a letter or digit")
    return value


@contextmanager
def watcher_lock(root, args, binding=None):
    """Keep live jobs and notification hooks exclusive without blocking intake or local diagnostics."""
    if not (root / "state/exchange/config.json").exists():
        yield
        return
    from mailbox_store import Store, configuration, lock, require
    store = Store(root, args.recipient, configuration(root))
    if store.cfg["storage"] in ("remote", "sync"):
        store.require_replica()
    elif args.once and not args.notify and not args.notice_json:
        yield
        return
    # State files can be replaced during recovery. Use a separate stable inode
    # so the participant lock remains available to take, status and remote sync.
    directory = store.directory / "watcher.lock"
    require(directory.resolve() == directory, "Unexpected watcher lock link")
    with ExitStack() as held:
        if args.handoff is not None:
            from codex_handoff import acquire
            acquire(store, directory, args.handoff, held)
        else:
            directory.mkdir(exist_ok=True)
            held.enter_context(lock(directory))
        # A close may have won the race since the initial lookup.
        store.refresh()
        if store.cfg["storage"] == "sync":
            from mailbox_sync_io import sync_folder
            sync_folder(store.cfg)
        require(not live_record(root / ".sams-maintenance"), "SAMS maintenance in progress. Retry after the upgrade.")
        require(not (root / ".sams-upgrade").exists(), "Interrupted upgrade. Recover before starting a watcher.")
        if binding:
            binding.validate(store)
        if not args.start_token:
            store.require_active()
        if args.once:
            yield
        else:
            with register_watcher(store, args):
                yield


def session_key(store, mode, *, launching=False):
    from mailbox_store import digest, encode
    claude = os.environ.get("CLAUDE_CODE_SESSION_ID")
    codex = os.environ.get("CODEX_THREAD_ID")
    if mode in SHARED_ADAPTERS:
        owner = os.environ.get("SAMS_SESSION_ID")
        return digest(encode([store.exchange_id, store.who, mode, owner])) if owner else None
    if mode == "codex":
        target = os.environ.get("MAILBOX_CODEX_THREAD_ID") if launching else codex
        if not target or (launching and codex and target != codex):
            return None
        codex = target
    if not claude and not codex:
        return None
    return digest(encode([store.exchange_id, store.who, claude, codex]))


def replica_key(store):
    from mailbox_store import digest, encode
    return digest(encode([store.cfg[k] for k in ("remote", "anchor", "client")]))


@contextmanager
def register_watcher(store, args):
    """Lock a fresh record before publication so a restart never revives a stale PID."""
    from mailbox_store import require
    mode = "exit" if args.until_notice else "detection"
    if args.claude:
        mode = "claude"
    elif args.notice_json:
        mode = args.runtime
    elif args.notify:
        mode = "codex" if args.codex_hook else "hook"
    record = dict(exchange=store.exchange_id, recipient=store.who, pid=os.getpid(),
                  mode=mode, session=session_key(store, mode, launching=True))
    if args.session_wake or args.claude or args.login_preview:
        record["pausable"] = True
    # M26. An interval override still identifies its code, but only jobs with
    # a session and a live instance can acknowledge maintenance requests.
    record["maintenance"] = maintenance_protocol(store.cfg["storage"], mode)
    if (MAINTENANCE_PROTOCOL and args.after_state and not args.until_notice and not args.interval
            and record["session"] and mode != "hook"):
        args.instance = record["instance"] = os.urandom(16).hex()
    if args.announce_start and mode == "codex":
        # An existing backlog can invoke the hook before the startup line.
        require(record["session"] and record["session"] == session_key(store, mode),
                "Could not verify Codex watcher owner")
    if args.claude:
        from mailbox_notices import claude_process
        record["claudeProcess"] = claude_process()
        args.generation = record["generation"] = os.urandom(16).hex()
        if store.cfg["storage"] in ("remote", "sync"):
            record["replica"] = replica_key(store)
    elif args.notice_json:
        record["generation"] = args.generation
        if args.session_wake:
            record["sessionGuard"] = args.owner_pid
            if store.cfg["storage"] in ("remote", "sync"):
                record["replica"] = replica_key(store)
    elif mode == "codex" and args.after_state and not args.until_notice and record["session"]:
        from notify_codex import active_target
        try:
            active_target()
        except ValueError:
            # External queue targets cannot attest to this local watcher.
            pass
        else:
            args.generation = record["generation"] = os.urandom(16).hex()
            if store.cfg["storage"] in ("remote", "sync"):
                record["replica"] = replica_key(store)
    if args.session_wake and args.session_wake != "active":
        record["queueOnlyReason"] = args.session_wake
    elif args.codex_active or args.runtime == "codex":
        record["activeTurn"] = True
    elif args.queue_only_reason:
        record["queueOnlyReason"] = args.queue_only_reason
    if args.runtime == "codex" and not args.session_wake:
        record["supervised"] = True
        if args.login_preview:
            from codex_login import binding, verify_runtime
            record["loginSoftware"] = verify_runtime(store.root, initial=bool(args.start_token))
            record["loginOwner"] = binding(store)[1]
            record["supervisorPid"] = args.owner_pid
            if args.login_preview != "auto":
                record["previewBytes"] = int(args.login_preview)
    with ExitStack() as jobs:
        if args.claude and record["claudeProcess"]:
            from mailbox_notices import claude_relay
            relay = claude_relay()
            if relay:
                args.claude_events, record["relay"] = relay
                jobs.enter_context(args.claude_events)
        if args.relay_instance:
            require(record.get("relay") == args.relay_instance, "Claude session relay changed during startup.")
            from mailbox_notices import manage_claude
            manage_claude(args.claude_events, store.who, record["generation"])
        if args.start_token:
            from mailbox_session import intake
            args.startup = intake(store, args.start_token)
            store.require_active()
            if args.claude:
                # Publish the complete result before the parent sees our record and starts the waiter.
                print(args.startup, end="", flush=True)
        # A supervisor loaded before an upgrade can restart a newer scanner.
        # Only send new events to a guard that explicitly understands them.
        if args.session_control and not os.environ.get("CLAUDE_CODE_SESSION_ID"):
            from codex_handoff import retiring
            args.retire = retiring(store, record, jobs)
        with locked_record(store.directory / "watcher.json", record):
            yield


@contextmanager
def locked_record(path, record):
    from mailbox_store import encode, safe
    safe(path)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".watcher-", delete=False) as handle:
        cleanup_path = Path(handle.name)
        try:
            handle.write(encode(record))
            handle.flush()
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            os.replace(cleanup_path, path)
            cleanup_path = path
            yield
        except BaseException:
            # Losing folder access can break both the scan and removal of its record.
            try:
                cleanup_path.unlink(missing_ok=True)
            except OSError as cleanup:
                print(f"Watcher cleanup also failed: {cleanup}", file=sys.stderr)
            raise
        else:
            cleanup_path.unlink(missing_ok=True)


def unregistered_status(store):
    """Distinguish a free slot from an older watcher or launch in progress."""
    from mailbox_store import require
    directory = store.directory / "watcher.lock"
    require(directory.resolve() == directory, "Unexpected watcher lock link")
    try:
        fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    except FileNotFoundError:
        return {"state": "stopped"}
    try:
        fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        return {"state": "stopped"}
    except BlockingIOError:
        return {"state": "busy", "owner": "unknown"}
    finally:
        os.close(fd)


def live_record(path):
    from mailbox_store import safe
    try:
        handle = safe(path).open("rb")
    except FileNotFoundError:
        return None
    except ValueError:
        # A release can unlink the record between safe()'s two metadata checks.
        if not os.path.lexists(path):
            return None
        raise
    with handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return json.load(handle)
    return None


def maintenance_point(store, args, binding):
    """Park between accepted batches, retaining the generation and all in-memory notice cursors."""
    from mailbox_store import require
    root = store.root
    request_path = root / ".sams-maintenance"
    if not os.path.lexists(request_path) and not os.path.lexists(root / ".sams-upgrade"):
        return
    heartbeat = 0
    ack = None
    with ExitStack() as acknowledgements:
        while owners_alive(args):
            request = live_record(request_path)
            interrupted = os.path.lexists(root / ".sams-upgrade")
            if not interrupted and not request:
                return
            if request and request["exchange"] == store.exchange_id and args.instance in request["instances"]:
                # Never run against a split installation. After an updater crash
                # a new recovery request must be able to replace the old nonce.
                resumed = request["resume"] and not interrupted
                response = dict(token=request["token"], instance=args.instance, resumed=resumed)
                if response != ack:
                    if resumed:
                        require(ack and ack["token"] == request["token"], "Missing maintenance pause")
                        store.refresh()
                        if binding:
                            binding.validate(store)
                    acknowledgements.close()
                    acknowledgements.enter_context(locked_record(store.directory / "maintenance.json", response))
                    ack = response
            if args.notice_json and monotonic() >= heartbeat:
                print('{"event":"heartbeat"}', flush=True)
                heartbeat = monotonic() + 2
            sleep(.05 if request else .5)
        raise ValueError("Watcher owner exited during maintenance")


def watcher_status(store, *, generation=None, notices=None, handoff=False):
    """Inspect only this SAMS folder's watcher, without taking messages or contacting a remote."""
    from mailbox_store import require
    record = live_record(store.directory / "watcher.json")
    if record is None:
        return unregistered_status(store)
    require(record["exchange"] == store.exchange_id and record["recipient"] == store.who,
            "Misplaced watcher record")
    if generation is not None:
        require(generation == record.get("generation"), "Stale notice. Watcher changed")
        if store.cfg["storage"] in ("remote", "sync") or "replica" in record:
            require(store.cfg["storage"] in ("remote", "sync") and record.get("replica") == replica_key(store),
                    "Stale notice. Replica changed")
    mode = record["mode"]
    key = session_key(store, mode)
    owner = "unknown"
    if key and record["session"]:
        owner = "match" if key == record["session"] else "different"
        if owner == "match" and record.get("loginOwner"):
            from codex_login import binding
            if record["loginOwner"] != binding(store)[1]:
                owner = "different"
    result = dict(state="running", pid=record["pid"], owner=owner, mode=mode,
                  wake="detection-only" if mode == "detection" else "configured")
    protocol = maintenance_protocol(store.cfg["storage"], mode)
    if protocol != MAINTENANCE_PROTOCOL and record.get("maintenance") != protocol:
        result["restartRequired"] = True
    if (store.root / ".sams-upgrade").exists():
        result["state"] = "maintenance"
    elif (store.directory / "maintenance.json").exists() and live_record(store.directory / "maintenance.json"):
        result["state"] = "maintenance"
    if record.get("activeTurn"):
        result["activeTurn"] = True
        result["delivery"] = "active-and-idle"
    elif mode == "codex":
        result["queueOnlyReason"] = record.get("queueOnlyReason", "queue-only")
        result["delivery"] = "idle-only"
    if record.get("supervised"):
        result["supervised"] = True
        if record.get("supervisorPid"):
            result["supervisorPid"] = record["supervisorPid"]
            if record.get("previewBytes"):
                result["previewBytes"] = record["previewBytes"]
    # M75. The scanner can retain its lock during a slow replica scan after its supervisor exits.
    parents = [record[k] for k in ("sessionGuard", "supervisorPid") if k in record]
    lost_parent = mode == "codex" and any(
        type(pid) is not int or not 0 < pid < 2**31 or not owner_alive(pid) for pid in parents)
    if record.get("sessionGuard"):
        result["sessionGuard"] = record["sessionGuard"]
        if handoff and not lost_parent and result["state"] == "running" and owner == "different":
            from codex_handoff import offer
            confirmation = offer(store, record)
            if confirmation:
                result["handoff"] = confirmation
    if mode == "claude":
        from mailbox_notices import claude_process
        if owner == "match" and record.get("claudeProcess") and record["claudeProcess"] != claude_process():
            result["owner"] = "different"
        waiter = live_record(store.directory / "claude-waiter.json")
        if waiter and waiter["generation"] == record["generation"] and waiter["session"] == record["session"]:
            result["waiterPid"] = waiter["pid"]
            result["waiterMode"] = "continuous" if waiter.get("continuous") else "once"
        else:
            result["wake"] = "detection-only"
    if notices is not None and record.get("generation") and mode in ("codex", "claude"):
        from mailbox_notices import history
        rows = history(store.directory, record["generation"])
        if rows:
            result["wakeEvidence"] = rows[0]
            # A different minor can see different packages. Use the latest
            # submission without starting an extra interpreter on every status.
            if mode == "codex" and result.get("queueOnlyReason") != "queue-only":
                if "queueOnlyReason" in rows[0]:
                    result.pop("activeTurn", None)
                    result.update(delivery="idle-only", queueOnlyReason=rows[0]["queueOnlyReason"])
                elif rows[0]["route"] == "active" or rows[0].get("activeTurn"):
                    result.pop("queueOnlyReason", None)
                    result.update(delivery="active-and-idle", activeTurn=True)
        if notices:
            result["notices"] = rows
    if lost_parent:
        # M108. A matching generation alone no longer proves a live notice route.
        require(generation is None,
                "Stale notice. The supervisor exited. Wait for scanner exit before restarting. No takeover.")
        result.update(wake="detection-only", supervisorStopped=True, restartRequired=True)
        for field in ("activeTurn", "delivery", "queueOnlyReason"):
            result.pop(field, None)
    return result


def claude_startup_status(store):
    """Wait for the two background jobs to register, without touching intake or their locks."""
    from mailbox_store import require
    require(os.environ.get("CLAUDE_CODE_SESSION_ID"), "Verify from the owning Claude session")
    deadline = monotonic() + (30 if store.cfg["storage"] in ("remote", "sync") else 5)
    interval = 0.05
    while True:
        status = watcher_status(store)
        if status["state"] == "running":
            if status["mode"] != "claude" or status["owner"] != "match":
                return status, False
            if status.get("waiterPid") and status["wake"] == "configured":
                return status, True
        elif status["state"] not in ("stopped", "busy"):
            return status, False
        remaining = deadline - monotonic()
        if remaining <= 0:
            return status, False
        sleep(min(remaining, interval))
        interval = min(0.5, interval * 2)
        store.refresh()


def claude_intake(root, recipient):
    """Provide the intake command when the one-shot notification actually arrives."""
    return shlex.join(["python3", str(root / "scripts/mailbox.py"), "check", "--self", recipient, "--describe", "--read"])


def confirm_foreground():
    """Keep neither half of a detached pair if the launcher disappears during setup."""
    if not select.select([sys.stdin], [], [], 125)[0] or os.read(sys.stdin.fileno(), 1) != b"+":
        raise RuntimeError("Foreground startup interrupted. Verify both jobs before resuming.")
    # Once verified the relay reports interruptions. Do not retain the launcher's
    # temporary output files, including the first intake, for the entire session.
    with open(os.devnull, "r+b") as sink:
        for stream in (sys.stdin, sys.stdout, sys.stderr):
            os.dup2(sink.fileno(), stream.fileno())


def claude_wait(root, args):
    """Keep the plugin informed, or exit once for runtimes using background task completion."""
    from mailbox_notices import SessionEnded, claude_process, claude_relay, relay_path, submit_claude
    from mailbox_store import Store, configuration, covered, lock, read, require
    store = Store(root, args.recipient, configuration(root))
    if store.cfg["storage"] in ("remote", "sync"):
        store.require_replica()
    watcher = store.directory / "watcher.json"
    notice = store.directory / "claude-notice.json"
    owner = session_key(store, "claude")
    deadline = monotonic() + (120 if store.cfg["storage"] in ("remote", "sync") else 10)
    while True:
        if store.paused():
            return 0
        record = live_record(watcher)
        if record:
            require(record["mode"] == "claude" and record["session"] == owner
                    and (not record.get("claudeProcess") or record["claudeProcess"] == claude_process())
                    and record["exchange"] == store.exchange_id and record["recipient"] == store.who,
                    "Expected the current Claude session's watcher")
            if notice.exists() and json.loads(read(notice))["generation"] == record["generation"]:
                break
        require(monotonic() < deadline and owners_alive(args), "Start the Claude watcher first")
        sleep(0.1)
    folder = store.directory / "claude-waiter.lock"
    require(folder.resolve() == folder, "Unexpected waiter lock link")
    folder.mkdir(exist_ok=True)
    waiter = dict(session=owner, generation=record["generation"], pid=os.getpid())
    with lock(folder), ExitStack() as tasks:
        store.refresh()
        require(live_record(watcher) == record, "Claude watcher stopped or changed")
        # Older detectors can survive an upgrade. Their waiters must retain
        # the previous route until a new detector binds the process and replica.
        relay = claude_relay() if args.claude_wait_auto and record.get("relay") and relay_path(store) else None
        channel = None
        if relay:
            channel, instance = relay
            tasks.enter_context(channel)
            require(instance == record["relay"],
                    "Claude relay changed. Honor pauses, verify ownership and restart both jobs after intake.")
            waiter["continuous"] = True

            def deliver(counts):
                if not covered(store, counts):
                    require(live_record(watcher) == record, "Claude watcher stopped or changed")
                    submit_claude(channel, store, record["generation"])

            wake = BatchedNotices(store, deliver)
        require(not args.relay_instance or (channel and record["relay"] == args.relay_instance),
                "Missing Claude relay for this session.")
        if args.relay_instance:
            from mailbox_notices import manage_claude
            manage_claude(channel, store.who, record["generation"])
        tasks.enter_context(locked_record(store.directory / "claude-waiter.json", waiter))
        if args.relay_instance:
            confirm_foreground()
        previous = None
        while owners_alive(args):
            with local_events([notice, watcher]) as events:
                active = live_record(watcher) == record
                if store.paused():
                    if args.relay_instance:
                        channel.sendall(b"pause\n")
                    return 0
                if channel and select.select([channel], [], [], 0)[0]:
                    require(channel.recv(1) == b"!", "Claude relay stopped. Verify session ownership before resuming.")
                    raise SessionEnded
                require(active, "Claude watcher stopped or changed")
                info = notice.stat()
                signature = info.st_ino, info.st_mtime_ns
                counts = {}
                if signature != previous:
                    batch = json.loads(read(notice))
                    require(batch["generation"] == record["generation"], "Stale Claude notice")
                    counts = batch["counts"]
                    store.refresh()
                    require(isinstance(counts, dict) and all(sender in store.peers and type(n) is int and n > 0
                                                            for sender, n in counts.items()), "Invalid Claude notice")
                    if not channel and not covered(store, counts):
                        require(live_record(watcher) == record, "Claude watcher stopped or changed")
                        print("INBOX_CHANGED", root / "inboxes" / store.who, sep="\t")
                        print("TAKE", claude_intake(root, store.who), sep="\t")
                        print("REARM", shlex.join(["python3", str(Path(__file__).resolve()), "--root", str(root),
                                                   "--recipient", store.who, "--after-state", "--claude-wait"]), sep="\t")
                        return 0
                    previous = signature
                if channel:
                    wake(counts)
                wait_for_change(events, 2)
    return 3


def main(argv=None, *, binding=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recipient", type=participant_id, required=True, help="Your participant ID, covering all incoming streams")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--interval", type=float, help="Use a fixed interval of at least 30s (defaults: 2s local, 3–30s remote, 30s manual)")
    # docker exec can report PPID 0 when its parent is outside the PID namespace.
    parser.add_argument("--owner-pid", type=int, default=os.getppid() or 1,
                        help="Stop when this process exits (parent, or PID 1 if the parent is invisible)")
    resume = parser.add_mutually_exclusive_group()
    # Python 3.9 argparse treats an explicit zero as absent during mutual
    # exclusion if zero is also the default (test_option_errors_exit_two).
    resume.add_argument("--after", type=int, help="Complete byte count already processed; only later entries are announced")
    resume.add_argument("--after-state", action="store_true", help="Verify and resume recorded intake, required with three or more participants")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--once", action="store_true", help="Check once using the selected resume mode")
    mode.add_argument("--until-notice", action="store_true", help="Exit 0 after the first notice, for runtimes woken by job exit; exit 3 if stopped without one")
    parser.add_argument("--announce-start", action="store_true", help="Print the verified watcher status after the first scan")
    delivery = parser.add_mutually_exclusive_group()
    delivery.add_argument("--notify", type=Path, help="Executable receiving LOG BYTES or --streams INBOX COUNTS_JSON")
    delivery.add_argument("--codex-auto", action="store_true", help="Prefer active delivery when python3 can load the WebSocket client, otherwise queue")
    delivery.add_argument("--codex-active", action="store_true", help="Notify the current local Codex turn or use the idle queue")
    delivery.add_argument("--notice-json", action="store_true", help="Stream notices to a local runtime bridge over stdio")
    delivery.add_argument("--claude", action="store_true", help="Keep scanning from recorded intake across Claude task exits")
    delivery.add_argument("--claude-wait", action="store_true", help="Wake Claude once for the persistent watcher's next batch")
    delivery.add_argument("--claude-wait-auto", action="store_true", help="Use the session plugin monitor or fall back to a single wake")
    parser.add_argument("--runtime", choices=[*SHARED_ADAPTERS, "codex"])
    parser.add_argument("--session-wake", help=argparse.SUPPRESS)
    parser.add_argument("--login-preview", choices=("auto", "1024", "2048"), help=argparse.SUPPRESS)
    parser.add_argument("--guard-protocol", type=int, help=argparse.SUPPRESS)
    parser.add_argument("--session-control", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--handoff", help=argparse.SUPPRESS)
    parser.add_argument("--start-token", help=argparse.SUPPRESS)
    parser.add_argument("--relay-instance", help=argparse.SUPPRESS)
    parser.set_defaults(generation=None, queue_only_reason=None, instance=None, claude_events=None, retire=None)
    args = parser.parse_args(argv)
    args.claude_wait = args.claude_wait or args.claude_wait_auto
    args.claude_pid = None
    if args.login_preview and (args.runtime != "codex" or args.session_wake or args.once
                               or args.owner_pid != os.getppid()):
        parser.error("Use a managed Codex login job")
    if args.start_token is not None and (not args.start_token or not (args.session_wake or args.claude or args.login_preview)):
        parser.error("Use mailbox.py start from the owning session")
    if (args.claude or args.claude_wait or args.until_notice) and "CLAUDE_PID" in os.environ:
        try:
            args.claude_pid = int(os.environ["CLAUDE_PID"])
            if not 0 < args.claude_pid <= 2**31 - 1:
                raise ValueError
        except ValueError:
            parser.error("Invalid CLAUDE_PID. Start monitoring from the owning Claude session.")
    if args.claude or args.claude_wait:
        if (not os.environ.get("CLAUDE_CODE_SESSION_ID") or args.after is not None or args.until_notice
                or args.once or binding or args.interval or args.announce_start):
            parser.error("Claude monitoring needs CLAUDE_CODE_SESSION_ID and always uses --after-state")
        args.after_state = True
    if args.relay_instance is not None and not (args.relay_instance and (args.claude or args.claude_wait_auto)
                                                and args.claude_pid == args.owner_pid):
        parser.error("Use a verified Claude session for managed monitoring")
    if args.session_wake is not None and (not args.session_wake or args.runtime != "codex"
                                          or args.owner_pid != os.getppid() or args.once):
        parser.error("Expected a managed Codex watcher")
    if (args.handoff is not None and not args.session_control) or (args.session_control and not args.session_wake):
        parser.error("Handoff requires a managed Codex watcher")
    if args.announce_start and (not args.after_state or args.once or args.notice_json):
        parser.error("--announce-start requires --after-state without --once or --notice-json")
    if args.notice_json or args.runtime:
        args.generation = os.urandom(16).hex()
        if not (args.notice_json and args.runtime and args.after_state) or args.until_notice or binding or args.interval:
            parser.error("Use --notice-json --runtime with --after-state and default polling")
        if args.runtime == "codex":
            # A pre-upgrade parent can relaunch this scanner after a crash.
            if args.guard_protocol != PATH_MAINTENANCE_PROTOCOL:
                parser.error("The guard and scanner are incompatible. "
                             "Restart the owning Codex guard and watcher together. Keep the chat open.")
            from notify_codex import active_target
            try:
                active_target()
            except ValueError as error:
                parser.error(str(error))
        elif not os.environ.get("SAMS_SESSION_ID"):
            parser.error("Missing SAMS_SESSION_ID")
    if args.after is None:
        args.after = 0
    if args.after < 0:
        parser.error("--after must not be negative")
    if args.interval is not None and (not math.isfinite(args.interval) or args.interval < 30):
        parser.error("--interval must be finite and at least 30 seconds")
    if args.owner_pid <= 0:
        parser.error("--owner-pid must be positive")
    builtin = Path(__file__).resolve().with_name("notify_codex.py")
    if args.codex_active or args.codex_auto:
        if args.until_notice or not args.after_state:
            parser.error("Codex delivery requires --after-state without --until-notice")
        try:
            from notify_codex import QUEUE_ONLY_HINT, active_target, environment_issue
            active_target()
        except ValueError as error:
            parser.error(f"Cannot enable active Codex delivery: {error}")
        issue = environment_issue()
        if issue:
            if not args.codex_auto:
                parser.error(f"Cannot enable active Codex delivery: {issue}. See docs/runtimes/CODEX.md#active-turns")
            args.queue_only_reason = issue
            print(f"CODEX_QUEUE_ONLY\treason={issue}\t{QUEUE_ONLY_HINT}",
                  file=sys.stderr, flush=True)
        else:
            args.codex_active = True
        args.notify = builtin
    hook = str(args.notify.resolve()) if args.notify else None
    args.codex_hook = hook == str(builtin)
    if (args.codex_active or args.codex_auto) and not args.codex_hook:
        parser.error("Expected the local Codex adapter")
    if hook and (not Path(hook).is_file() or not os.access(hook, os.X_OK)):
        parser.error("--notify must name an executable file")
    root = args.root.resolve()
    try:
        if args.claude_wait:
            from mailbox_notices import SessionEnded
            try:
                return claude_wait(root, args)
            except SessionEnded:
                print("SESSION_ENDED\tNo intake. Honor handoff.")
                return 0
        with watcher_lock(root, args, binding):
            if args.codex_hook:
                hook = ["python3", "-ISB", hook]
                if args.codex_active or args.codex_auto:
                    hook.append("--active")
            if binding and hook:
                hook = [hook] if isinstance(hook, str) else hook
                hook.extend(["--context-check", binding.command("run", "check", "--describe", "--read")])
            return watch(root, args, hook, binding)
    except (OSError, RuntimeError, subprocess.SubprocessError, ValueError, KeyError, TypeError, argparse.ArgumentTypeError) as error:
        print(f"Watcher stopped: {error}", file=sys.stderr)
        return 1


def watch(root, args, hook, binding=None):
    inbox = root / "inboxes" / args.recipient
    delivered = None

    def deliver(log, size):
        nonlocal delivered
        notify(log, size, hook)
        delivered = size

    try:
        if args.after_state:
            from mailbox_store import configuration, require
            monitors, store = resume_monitors(root, args.recipient)
            if store.cfg["storage"] in ("remote", "sync"):
                from mailbox_entries import prepare_timestamp_parser
                prepare_timestamp_parser()
            if args.codex_hook:
                hook.extend(["--exchange-id", store.exchange_id])
                if args.generation:
                    hook.extend(["--if-watcher", args.generation])
            if args.notice_json:
                require(args.session_wake or store.cfg["storage"] not in ("remote", "sync"), "Notice streams require local storage")
                hook = BatchedNotices(store, stream_notice) if args.runtime == "codex" else stream_notice
                ready = dict(event="ready")
                if args.start_token:
                    ready["startup"] = args.startup
                if not args.once:
                    ready["generation"] = args.generation
                    if args.runtime in SHARED_ADAPTERS:
                        ready["describe"] = True
                print(json.dumps(ready), flush=True)
            if binding:
                binding.validate(store)
                print(f"CONVERSATION\t{binding.tag}", flush=True)
        else:
            if (root / "state/exchange/config.json").exists():
                from mailbox_store import configuration, require
                cfg = configuration(root)
                require(cfg["version"] == 1 and cfg["storage"] not in ("remote", "sync"),
                        "Use --after-state for remote or multi-sender exchanges")
            monitor = Monitor(inbox / "MESSAGE_LOG.md")
            monitor.skip(args.after)
            monitors = {None: monitor}
            store = None
        quiet = False
        interval = poll_interval(store.cfg["storage"] if store else None, args.interval)
        remote_polling = None
        if store and store.cfg["storage"] == "remote" and args.interval is None and not args.once:
            remote_polling = RemotePolling(store.receipts)
        announce_start = args.announce_start
        synchronized = bool(args.start_token)
        if args.claude:
            from mailbox_store import atomic, encode
            counts = {}

            def signal_batch(changes):
                counts.update(changes)
                atomic(store.directory / "claude-notice.json", encode(dict(generation=args.generation, counts=counts)))

            hook = signal_batch
            first_scan = True
        while args.once or owners_alive(args):
            if args.claude_events and select.select([args.claude_events], [], [], 0)[0]:
                try:
                    if args.claude_events.recv(1) == b"!":
                        print("SESSION_ENDED\tNo intake. Honor handoff.")
                        return 0
                except OSError:
                    pass
                if args.relay_instance:
                    return 1
                args.claude_events = None
            delivered = None
            if store:
                if store.paused():
                    if args.relay_instance:
                        args.claude_events.sendall(b"pause\n")
                    return 0
                if args.instance:
                    maintenance_point(store, args, binding)
                if args.retire and args.retire():
                    print(json.dumps(dict(event="handoff", generation=args.generation)), flush=True)
                    return 0
                if store.cfg["storage"] == "sync" and not synchronized:
                    from mailbox_sync import watcher_sync
                    watcher_sync(store)
                if store.cfg["storage"] == "remote" and not synchronized:
                    from mailbox_remote import watcher_sync
                    quiet = watcher_sync(store, quiet)
                synchronized = False
                cfg = configuration(root)
                require(cfg["exchangeId"] == store.exchange_id, "Exchange identity changed")
                if args.notice_json:
                    require(args.session_wake or cfg["storage"] not in ("remote", "sync"), "Notice streams require local storage")
                if set(cfg["participants"]) != set(monitors) | {args.recipient}:
                    store.refresh()
                    refreshed, updated = resume_monitors(root, args.recipient)
                    require(updated.exchange_id == store.exchange_id, "Exchange identity changed")
                    if args.notice_json:
                        require(args.session_wake or updated.cfg["storage"] not in ("remote", "sync"), "Notice streams require local storage")
                    store = updated
                    # Already delivered notices may still be awaiting intake.
                    for sender, monitor in monitors.items():
                        require(sender in refreshed and refreshed[sender].log == monitor.log,
                                "An established stream changed")
                        refreshed[sender] = monitor
                    monitors = refreshed
                if store.cfg["storage"] in ("remote", "sync"):
                    # A concurrent or interrupted import can leave the log ahead
                    # of the last saved replica. Only announce the saved bytes.
                    from mailbox_store import imported_boundary, load_current
                    state = load_current(root, args.recipient, store.exchange_id)
                    for sender, monitor in monitors.items():
                        monitor.imported = imported_boundary(state, sender)
            if interval < 30:
                for monitor in monitors.values():
                    monitor.fast = True
            paths = [root / "state/exchange/config.json", *(m.log for m in monitors.values())]
            with local_events(paths) if interval < 30 and not args.once else nullcontext() as events:
                if len(monitors) == 1 and not (args.notice_json or args.claude):
                    next(iter(monitors.values())).poll(deliver)
                elif poll_streams(monitors, inbox, hook):
                    delivered = True
                elif args.runtime == "codex":
                    hook({})
                if args.claude and first_scan:
                    if not counts:
                        signal_batch({})
                    if args.relay_instance:
                        confirm_foreground()
                    first_scan = False
                if args.once or (args.until_notice and delivered is not None):
                    break
                if announce_start:
                    status = watcher_status(store, notices=False)
                    require(status["state"] == "running" and status["pid"] == os.getpid(),
                            "Could not verify watcher registration")
                    require(status["mode"] != "codex" or status["owner"] == "match",
                            "Could not verify Codex watcher owner")
                    print("MONITORING", json.dumps(status, separators=(",", ":")), sep="\t", flush=True)
                    announce_start = False
                if args.notice_json:
                    print('{"event":"heartbeat"}', flush=True)
                if remote_polling:
                    remote_polling.wait(received=delivered is not None, offline=quiet,
                                        interrupt=args.claude_events, claude_pid=args.claude_pid)
                elif args.claude_pid and interval > 2:
                    wait_for_interrupt(interval, args.claude_events, args.claude_pid)
                else:
                    wait_for_change(events, interval)
    except KeyboardInterrupt:
        pass
    # A job-exit wake-up must not look like delivery when the owner vanished or the wait was interrupted.
    if args.until_notice and delivered is None:
        print("Watcher stopped without a notice: owner exited or interrupted", file=sys.stderr)
        if not binding:
            print(f"REARM\t{rearm_command(root, args.recipient, None if args.after_state else args.after, args.interval)}", file=sys.stderr)
        return 3
    if args.until_notice and binding:
        print("TAKE", binding.command("run", "take", "--describe"), sep="\t")
        print("REARM", binding.command("watch", "--until-notice"), sep="\t", flush=True)
    elif args.until_notice and args.after_state:
        command = shlex.join(["python3", str(root / "scripts/mailbox.py"), "--root", str(root), "take", "--self", args.recipient, "--describe"])
        print(f"TAKE\t{command}")
        print(f"REARM\t{rearm_command(root, args.recipient, None, args.interval)}", flush=True)
    elif args.until_notice:
        state = root / "state" / f"{args.recipient}.md"
        print(f"NEXT\tRecord these entries in {state}, then re-arm in the background with:\t{rearm_command(root, args.recipient, delivered, args.interval)}", flush=True)
    return 0


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    # M64. -B suppresses writes, but a prior installation can leave importable bytecode.
    if os.path.lexists(Path(__file__).with_name("__pycache__")):
        sys.pycache_prefix = os.devnull
    if sys.flags.isolated:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.exit(main())
