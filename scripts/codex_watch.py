"""Supervise one local Codex thread's watcher in-session or during a macOS login."""

import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import select
import shutil
import signal
import subprocess
import sys
import tempfile
from time import gmtime, monotonic, sleep, strftime
import uuid

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    if os.path.lexists(Path(__file__).with_name("__pycache__")):
        sys.pycache_prefix = os.devnull
    if sys.flags.isolated:
        sys.path.insert(0, str(Path(__file__).resolve().parent))

from codex_client import websocket_api
from mailbox_entries import PREVIEW_SIZES
from mailbox_store import Store, configuration, covered, encode, lock, require, safe
from notify_codex import QUEUE_ONLY_HINT, active_target, connect_local, environment_issue, main as notify
from watch_inbox import PATH_MAINTENANCE_PROTOCOL, launch_process, owner_alive, participant_id, watcher_status


def local_store(root, who):
    store = Store(root, who, configuration(root))
    require(store.cfg["storage"] not in ("remote", "sync"), "Supervision requires a shared folder")
    return store


def label(store, previous=None):
    thread = str(uuid.UUID(os.environ.get("CODEX_THREAD_ID", "") if previous is None else previous))
    scope = [str(store.root), store.exchange_id, store.who, thread]
    return "dev.sams.watch." + hashlib.sha256(json.dumps(scope).encode()).hexdigest()


def notice_arguments(store, counts, generation):
    for sender in counts:
        safe(store.inbox(sender))
    if store.multi:
        target = ["--streams", str(store.root / "inboxes" / store.who), json.dumps(counts)]
    else:
        sender, = counts
        target = [str(store.inbox(sender)), str(counts[sender])]
    guard = ["--if-watcher", generation] if generation else []
    return ["--exchange-id", store.exchange_id, *guard, *target]


def dispatch(store, counts, job, generation=None, *, preview_bytes=None):
    """Wait for a replacement daemon only before any submission has been attempted."""
    waiting = False
    while True:
        if store.paused():
            return
        try:
            connection = connect_local()
            break
        except (FileNotFoundError, ConnectionError, TimeoutError):
            require(job.poll() is None, "Watcher stopped during daemon recovery")
            if not waiting:
                print("WAITING_FOR_CODEX\tNo submission.", flush=True)
                waiting = True
            job.stdin.write(b"waiting\n")
            sleep(1)
    with connection:
        require(job.poll() is None, "Watcher stopped before dispatch")
        if store.paused() or covered(store, counts):
            return
        require(not notify(["--active", *notice_arguments(store, counts, generation)],
                           connection=connection, preview_bytes=preview_bytes),
                "Inspect the target before restarting")


class WatcherStalled(TimeoutError):
    """Only silence on the child's event pipe permits stall recovery."""


def events(pipe, timeout):
    buffer = b""
    while True:
        deadline = monotonic() + timeout
        while b"\n" not in buffer:
            left = deadline - monotonic()
            if left <= 0 or not select.select([pipe], [], [], left)[0]:
                raise WatcherStalled("Watcher stalled")
            data = os.read(pipe.fileno(), 8192)
            if not data:
                require(not buffer, "Incomplete watcher output")
                return
            buffer += data
            require(len(buffer) <= 1024 * 1024, "Oversized watcher output")
        line, buffer = buffer.split(b"\n", 1)
        yield json.loads(line)


def submit(command, timeout=50):
    """Keep the adapter and its queue subprocess inside one cancellable job."""
    with launch_process(subprocess.Popen, command, start_new_session=True, stdout=subprocess.PIPE, text=True) as adapter:
        try:
            report, _ = adapter.communicate(timeout=timeout)
        except (KeyboardInterrupt, subprocess.TimeoutExpired) as error:
            try:
                os.killpg(adapter.pid, signal.SIGTERM)
                adapter.wait(timeout=5)
            except ProcessLookupError:
                pass
            except subprocess.TimeoutExpired:
                os.killpg(adapter.pid, signal.SIGKILL)
            raise ValueError("Submission interrupted. Delivery uncertain. Inspect the target before restarting.") from error
        # A caller may stop the session as soon as it sees the acceptance line.
        require(adapter.returncode == 0, "Delivery uncertain. Inspect the target before restarting.")
        print(report, end="", flush=True)


def supervise(store, command, timeout=10, ready=None, *, preview_bytes=None, session_hook=None, handoff=None,
              startup=None):
    """Wait for local progress without invoking Codex or polling the model."""
    pending = {}
    launcher = os.getppid() if session_hook else None
    managed_login = ready is not None and startup is not None
    restart_after = None
    while True:
        generation = None
        announced = False
        retired = False
        store.refresh()
        launch = command if handoff is None else [*command, "--handoff", handoff]
        if startup:
            launch = [*launch, "--start-token", startup]
        result = None
        if managed_login:
            from codex_login import verify_runtime
            verify_runtime(store.root)
        with launch_process(subprocess.Popen, launch, stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0) as job:
            try:
                for event in events(job.stdout, timeout):
                    if session_hook and os.getppid() != launcher:
                        return 0
                    if event["event"] == "ready":
                        handoff = None
                        generation = event.get("generation")
                        if startup:
                            result = event["startup"]
                        if ready is not None:
                            # The launcher's private file carries startup text only until confirmation.
                            # Clear the token here so idle recovery cannot take a second batch.
                            payload = (encode(dict(generation=generation, startup=result)).decode()
                                       if startup else generation)
                            # A late response cannot recreate a file the launcher removed.
                            with ready.open("r+", encoding="utf-8") as response:
                                fcntl.flock(response, fcntl.LOCK_EX)
                                require(not response.read(1), "Unexpected login response")
                                response.write(payload)
                            startup = None
                            ready = None
                    elif event["event"] == "handoff":
                        require(session_hook and generation and event.get("generation") == generation,
                                "Unverified handoff")
                        retired = True
                    elif event["event"] == "arrival":
                        pending.update(event["counts"])
                        if session_hook:
                            store.refresh()
                            require(job.poll() is None and generation, "Watcher stopped before dispatch")
                            submit([*session_hook, *notice_arguments(store, event["counts"], generation)])
                        else:
                            dispatch(store, event["counts"], job, generation, preview_bytes=preview_bytes)
                        job.stdin.write(b"ok\n")
                    else:
                        require(event["event"] == "heartbeat", "Unexpected watcher output")
                        if session_hook and not announced:
                            status = watcher_status(store, generation=generation, notices=False)
                            require(status.get("sessionGuard") == os.getpid() and status["pid"] == job.pid
                                    and status["owner"] == "match" and status["mode"] == "codex",
                                    "Unverified session watcher")
                            if startup:
                                require(result is not None, "Missing startup intake. Reconcile pending work.")
                                startup = None
                                print(result, end="")
                                status["stateWrite"] = "ok"
                            print("MONITORING", json.dumps(status, separators=(",", ":")), sep="\t", flush=True)
                            announced = True
                code = job.wait(timeout=5)
            except WatcherStalled:
                stamp = strftime("%Y-%m-%dT%H:%M:%SZ", gmtime())
                phase = "scan" if generation else "startup"
                print(f"{stamp} Watcher stalled pid={job.pid} phase={phase} timeout={timeout}s", file=sys.stderr)
                job.kill()
                code = job.wait(timeout=5)
            finally:
                if job.poll() is None:
                    job.terminate()
                    try:
                        job.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        job.kill()
                        job.wait(timeout=5)
                # M109. Report confirmed intake only to the session, never the login log.
                # Reap the child first in case the output pipe has already closed.
                if session_hook and startup:
                    if result is not None:
                        print(result, end="", flush=True)
                    print("Monitoring unconfirmed. Intake may have advanced. Reconcile pending IDs before restarting.",
                          file=sys.stderr)
        if session_hook and startup:
            return 1
        if retired:
            require(code == 0, "Handoff interrupted. Verify the replacement in the new chat.")
            print("HANDOFF\tRetired this watcher. Do not restart it in this chat.", flush=True)
            return 0
        if code == 0 or (session_hook and os.getppid() != launcher):
            return 0
        # A previous prompt may still be queued. Never replay it on a blind restart.
        now = monotonic()
        repeated = restart_after is not None and (not session_hook or now < restart_after)
        if (startup or handoff is not None or repeated or code not in (-signal.SIGKILL, -signal.SIGSEGV, -signal.SIGABRT)
                or not covered(store, pending)):
            print("Watcher stopped. Inspect the session before restarting.", file=sys.stderr)
            return 1
        restart_after = now + max(60, timeout * 2)
        print("Restarting failed idle watcher", file=sys.stderr)


def session_preflight():
    """Bind only the invoking local thread and check queue support without sending."""
    for name in ("MAILBOX_CODEX_REMOTE", "MAILBOX_CODEX_REMOTE_AUTH_TOKEN_ENV"):
        os.environ.pop(name, None)
    os.environ["MAILBOX_CODEX_THREAD_ID"] = os.environ.get("CODEX_THREAD_ID", "")
    try:
        active_target()
        help_text = subprocess.check_output(["codex", "queue", "--help"], stderr=subprocess.DEVNULL, timeout=5)
        require(b"--resume" in help_text, "Missing codex queue --resume")
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        raise ValueError("Check CODEX_THREAD_ID and codex queue --resume in this local session") from error


def session(root, who, scripts, queue_only=False, *, handoff=None, startup=None):
    store = Store(root, who, configuration(root))
    if handoff is not None:
        prior = watcher_status(store, handoff=True)
        require(prior.get("handoff") == handoff, "Stale or unsupported handoff. Check ownership and pauses.")
        queue_only = queue_only or prior.get("queueOnlyReason") == "queue-only"
    # Setup imports this module before it moves the staged scripts into place.
    adapter = str(scripts / "notify_codex.py")
    wake = "queue-only" if queue_only else environment_issue(adapter) or "active"
    if wake not in ("queue-only", "active"):
        print(QUEUE_ONLY_HINT, file=sys.stderr, flush=True)
    command = ["python3", "-IB", str(scripts / "watch_inbox.py"), "--root", str(root),
               "--recipient", who, "--after-state", "--notice-json", "--runtime", "codex",
               "--owner-pid", str(os.getpid()), "--guard-protocol", str(PATH_MAINTENANCE_PROTOCOL),
               "--session-control", "--session-wake", wake]
    hook = ["python3", "-ISB", adapter]
    # M27: a repaired plugin can become available on the next arrival.
    if not queue_only:
        hook.append("--active")
    # A replica scan may wait for synchronization and a remote's idle interval.
    timeout = 120 if store.cfg["storage"] in ("remote", "sync") else 10

    def stop(signum, frame):
        raise KeyboardInterrupt

    previous = signal.signal(signal.SIGTERM, stop)
    try:
        return supervise(store, command, timeout=timeout, session_hook=hook, handoff=handoff, startup=startup)
    except KeyboardInterrupt:
        return 0
    finally:
        signal.signal(signal.SIGTERM, previous)


def job_config(name, command, log):
    # launchctl submit implicitly restarts failed jobs, including uncertain submissions.
    # Adaptive relies on XPC transactions (launchd.plist(5)). Pipe heartbeats cannot
    # promote a throttled watcher, so it can miss its own deadline under load.
    return dict(Label=name, ProgramArguments=command, RunAtLoad=True, KeepAlive=False,
                StandardOutPath=str(log), StandardErrorPath=str(log), ProcessType="Standard")


def registration_slot(name):
    from codex_login import check_folder
    require(re.fullmatch(r"dev\.sams\.watch\.[0-9a-f]{64}", name), "Invalid login job label")
    folder = Path.home() / ".local/state/sams"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(folder.resolve() == folder, "Expected private SAMS log directory")
    check_folder(folder)
    slot = folder / (name + ".lock")
    slot.mkdir(mode=0o700, exist_ok=True)
    check_folder(slot)
    return slot


def _bootout(name):
    subprocess.run(["/bin/launchctl", "bootout", f"gui/{os.getuid()}/{name}"], check=True, timeout=10)


def unload(name):
    # Pause may hold the watcher slot here. Never wait for a starter whose
    # child still needs that slot to finish startup.
    with lock(registration_slot(name)):
        _bootout(name)


def inspect_registration(store, name, *, ready=None):
    details = subprocess.check_output(["/bin/launchctl", "print", f"gui/{os.getuid()}/{name}"],
                                      timeout=5, text=True, stderr=subprocess.DEVNULL)
    raw = details.splitlines()
    lines = [line.strip() for line in raw]
    invalid = "Unverified login registration. Leave jobs unchanged."
    require(lines.count("arguments = {") == 1, invalid)
    start = lines.index("arguments = {")
    require("}" in lines[start + 1:], invalid)
    end = lines.index("}", start + 1)
    args = lines[start + 1:end]
    pairs = list(zip(args, args[1:]))
    expected = {"--job": name, "--root": str(store.root), "--self": store.who}
    if ready is not None:
        expected["--ready"] = ready
    require(all(args.count(key) == 1 and (key, value) in pairs for key, value in expected.items()), invalid)
    profile = os.environ.get("CODEX_HOME") or Path.home() / ".codex"
    environment = [arg for arg in args if arg.startswith(("CODEX_THREAD_ID=", "CODEX_HOME="))]
    require(len(environment) == 2 and set(environment) == {
        f"CODEX_THREAD_ID={os.environ['CODEX_THREAD_ID']}", f"CODEX_HOME={profile}"
    }, invalid)
    # launchctl print can show active coalitions nested under an inactive job.
    # Only fields at the same level as the argument list describe the job.
    prefix = raw[start].split("arguments", 1)[0]
    return [line for text, line in zip(raw[:start] + raw[end + 1:], lines[:start] + lines[end + 1:])
            if text == prefix + line]


def recover_registration(store):
    """Release a completed job only for this exact thread, exchange and participant."""
    name = label(store)
    with lock(registration_slot(name)):
        require(watcher_status(store)["state"] == "stopped", "Monitoring is busy. No registration change.")
        slot = store.directory / "watcher.lock"
        require(slot.resolve() == slot, "No verified watcher slot. Leave jobs unchanged.")
        slot.mkdir(exist_ok=True)
        with lock(slot):
            store.refresh()
            require(name == label(store), "Changed SAMS folder. Leave jobs unchanged.")
            lines = inspect_registration(store, name)
            require([line for line in lines if line.startswith("state = ")] == ["state = not running"]
                    and not any(line.startswith("pid = ") for line in lines),
                    "No inactive matching login job. Leave jobs unchanged.")
            _bootout(name)
    print("UNLOADED\tInactive login registration only. Reconcile pending work before restarting.")


def confirm(store, name, ready, timeout=15, *, managed=False):
    """A watcher holds its lock before it verifies the saved prefix."""
    deadline = monotonic() + timeout
    while monotonic() < deadline:
        try:
            with ready.open(encoding="utf-8") as handle:
                fcntl.flock(handle, fcntl.LOCK_SH | fcntl.LOCK_NB)
                response = handle.read()
        except BlockingIOError:
            response = ""
        if response:
            if managed:
                data = json.loads(response)
                require(isinstance(data, dict) and isinstance(data.get("generation"), str)
                        and data["generation"] and isinstance(data.get("startup"), str), "Invalid login response")
                generation = data["generation"]
            else:
                generation = response
            info = watcher_status(store, generation=generation, notices=False)
            require(info.get("supervised") and info.get("owner") == "match", "Unexpected watcher")
            if managed:
                require(info["state"] == "running" and info["mode"] == "codex" and info.get("activeTurn")
                        and info["wake"] == "configured" and info.get("supervisorPid")
                        and owner_alive(info["supervisorPid"]), "Unverified login supervisor")
                return info, data["startup"]
            return info
        sleep(0.1)
    raise RuntimeError(f"No login readiness response. See ~/.local/state/sams/{name}.log")


def launch(store, name, *, preview_bytes=None, startup=None):
    websocket_api()
    for tool in ("codex", "python3"):
        require(os.path.isabs(shutil.which(tool) or ""), f"Check {tool} on PATH")
    # A login job starts in a different directory. Ignore relative search entries.
    path = os.pathsep.join(p for p in os.get_exec_path() if os.path.isabs(p))
    home = Path.home()
    slot = registration_slot(name)
    folder = slot.parent
    log = folder / (name + ".log")
    require(not log.is_symlink(), "Unexpected log link")
    thread = active_target()
    command = ["/usr/bin/env", "-i", f"HOME={home}", f"PATH={path}",
               f"CODEX_HOME={os.environ.get('CODEX_HOME') or home / '.codex'}", f"CODEX_THREAD_ID={thread}",
               f"MAILBOX_CODEX_THREAD_ID={thread}", "python3", "-ISB", str(Path(__file__).resolve()),
               "run", "--root", str(store.root), "--self", store.who, "--job", name]
    if preview_bytes is not None:
        command.extend(["--preview-bytes", str(preview_bytes)])
    if startup:
        command.extend(["--start-token", startup])
        from codex_login import begin_change, remember
    with lock(slot), tempfile.NamedTemporaryFile(dir=folder, suffix=".plist") as profile, \
            tempfile.NamedTemporaryFile(dir=folder) as ready:
        require(watcher_status(store)["state"] == "stopped", "Resolve the current watcher before starting")
        if startup:
            begin_change(store, Path(__file__).parent, preview_bytes)
        command.extend(["--ready", ready.name])
        plistlib.dump(job_config(name, command, log), profile)
        profile.flush()
        try:
            subprocess.run(["/bin/launchctl", "bootstrap", f"gui/{os.getuid()}", profile.name],
                           check=True, timeout=10)
        except (OSError, subprocess.SubprocessError, KeyboardInterrupt) as error:
            raise RuntimeError("Login bootstrap uncertain. Intake may have advanced. Reconcile pending work. "
                               "If the job is inactive, use setup.py recover FOLDER SELF --macos in its owning thread.") from error
        try:
            verified = confirm(store, name, Path(ready.name), managed=bool(startup))
        except (OSError, ValueError, RuntimeError, KeyboardInterrupt) as error:
            try:
                inspect_registration(store, name, ready=ready.name)
                _bootout(name)
            except (OSError, ValueError, subprocess.SubprocessError):
                print("LOGIN_UNCONFIRMED\tNo verified cleanup. Reconcile pending work and inspect monitoring.", file=sys.stderr)
            raise RuntimeError(f"Unconfirmed login start. Intake may have advanced. Reconcile pending work. {error}") from error
        if startup:
            info, result = verified
            try:
                remember(store, Path(__file__).parent, preview_bytes)
            except (OSError, ValueError) as error:
                print(f"LOGIN_UNSAVED\tRunning. Confirm preferences next time. {error}", file=sys.stderr)
            info["stateWrite"] = "ok"
            print(result, end="")
            print("MONITORING", json.dumps(info, separators=(",", ":")), sep="\t", flush=True)
        else:
            print(json.dumps(verified), "log", log)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("action", choices=("session", "start", "stop", "run"))
    parser.add_argument("--queue-only", action="store_true", help="Use idle delivery for this session")
    parser.add_argument("--handoff", metavar="TOKEN", help="Replace a retired chat's session guard only with owner approval")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--self", dest="who", required=True, type=participant_id)
    parser.add_argument("--job", help=argparse.SUPPRESS)
    parser.add_argument("--ready", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--start-token", help=argparse.SUPPRESS)
    parser.add_argument("--previous", metavar="UUID", help="stop a verified former thread after an authorized handoff")
    parser.add_argument("--preview-bytes", type=int, choices=PREVIEW_SIZES,
                        help="preview size for the suggested check command on start")
    args = parser.parse_args()
    if args.start_token is not None and (not args.start_token or args.action not in ("start", "run")):
        parser.error("Use the owning setup skill to enable login monitoring")
    if args.action == "session":
        if args.previous or args.preview_bytes or args.ready or args.job:
            parser.error("Use separate login job options only for macOS supervision")
        session_preflight()
        return session(args.root.resolve(strict=True), args.who, Path(__file__).resolve().parent, args.queue_only,
                       handoff=args.handoff)
    if args.handoff is not None:
        parser.error("--handoff requires session")
    if args.queue_only:
        parser.error("--queue-only requires session")
    if args.previous is not None and args.action != "stop":
        parser.error("--previous is only valid for stop")
    if args.preview_bytes is not None and args.action == "stop":
        parser.error("--preview-bytes is not valid for stop")
    store = local_store(args.root.resolve(strict=True), args.who)
    name = label(store, args.previous)
    if args.action == "run":
        require(args.job == name and args.ready and args.ready.parent == Path.home() / ".local/state/sams"
                and safe(args.ready).is_file(), "Changed exchange, thread or startup path")
        active_target()
        websocket_api()
        login = ["--login-preview", str(args.preview_bytes or "auto")] if args.start_token else []
        return supervise(store, ["python3", "-I", "-B", str(Path(__file__).with_name("watch_inbox.py")),
                                 "--root", str(store.root), "--recipient", store.who, "--after-state",
                                 "--notice-json", "--runtime", "codex", "--owner-pid", str(os.getpid()),
                                 "--guard-protocol", str(PATH_MAINTENANCE_PROTOCOL), *login],
                         ready=args.ready, preview_bytes=args.preview_bytes, startup=args.start_token)
    require(sys.platform == "darwin", "Login-session jobs require macOS")
    if args.action == "start":
        launch(store, name, preview_bytes=args.preview_bytes, startup=args.start_token)
    else:
        unload(name)
        print("Stop requested. Verify status --watcher before handoff.")
    return 0


if __name__ == "__main__":
    try:
        if sys.argv[1:2] and sys.argv[1] in ("start", "run", "--client-python"):
            from codex_client import prefer_client_python
            prefer_client_python()
        sys.exit(main())
    except (OSError, RuntimeError, ValueError, ImportError, TypeError, SyntaxError, subprocess.SubprocessError) as error:
        sys.exit(f"SAMS supervision failed: {error}")
