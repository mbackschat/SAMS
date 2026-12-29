"""Run a real T3 server, two threads and a deterministic ACP participant."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import secrets
import selectors
import shutil
import signal
import socket
import subprocess
import sys
import time

from isolation import require_trial

require_trial()
root = Path("/tmp/exchange")
fixture = Path(__file__).parent.resolve()
project = Path("/tmp/test-project")
turns = Path("/tmp/turns")


@contextmanager
def process(*command, **kwargs):
    with subprocess.Popen(command, **kwargs) as child:
        try:
            yield child
        finally:
            child.terminate()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()


def wait_for(predicate, seconds=25):
    deadline = time.monotonic() + seconds
    while not predicate():
        if time.monotonic() > deadline:
            raise TimeoutError(predicate.__name__)
        time.sleep(0.2)


def t3(*args):
    print("T3", *args[:2], flush=True)
    return json.loads(subprocess.check_output(["t3", *args, "--json"], cwd=project, timeout=30))


def mailbox(*args, body=""):
    return subprocess.run([sys.executable, "-B", root / "scripts/mailbox.py", *args],
                          timeout=8, input=body, text=True, stdout=subprocess.PIPE, check=True).stdout


def event(proc, expected):
    with selectors.DefaultSelector() as selector:
        selector.register(proc.stdout, selectors.EVENT_READ)
        assert selector.select(35), "bridge timeout"
        line = proc.stdout.readline().strip()
        assert line in expected, (line, expected)
        print("Bridge", line, flush=True)


def ready():
    try:
        with socket.create_connection(("127.0.0.1", 3773), timeout=1):
            return True
    except OSError:
        return False


def main():
    settings = Path(os.environ["T3CODE_HOME"]) / "userdata/settings.json"
    settings.parent.mkdir(parents=True, exist_ok=True)
    provider = dict(driver="acpRegistry", displayName="SAMS test", enabled=True,
                    config=dict(source="local", commandPath=sys.executable,
                                commandArgs=[str(fixture / "agent.py")]))
    settings.write_text(json.dumps(dict(providerInstances={"trial": provider},
                                         defaultRuntimeMode="approval-required")))
    project.mkdir()
    shutil.copytree("scripts", root / "scripts")
    (root / "docs").mkdir()
    shutil.copyfile("docs/COMMUNICATION.md", root / "docs/COMMUNICATION.md")
    mailbox("init", "--participants", "blue", "green")
    mailbox("take", "--self", "green")
    subprocess.run(["t3", "project", "add", str(project)], check=True, timeout=20, stdout=subprocess.DEVNULL)
    with process("t3", "serve", "--host", "127.0.0.1", "--port", "3773",
                 stdout=subprocess.DEVNULL, cwd=project) as server:
        def registered():
            if server.poll() is not None:
                raise RuntimeError("T3 exited during startup")
            return settings.with_name("server-runtime.json").is_file() and ready()

        wait_for(registered)
        ids = []
        for label in ("target", "control"):
            reply = t3("thread", "start", str(project), label, "--provider", "trial",
                       "--model", "default", "--wait")
            assert reply["status"] == "completed" and reply["reply"] == "initialized", reply
            ids.append(reply["threadId"])
        rows = t3("thread", "list", "--project", str(project))
        assert {r["threadId"] for r in rows} == set(ids)
        print("Thread modes", [r["runtimeMode"] for r in rows])
        project_id = next(r["projectId"] for r in rows if r["threadId"] == ids[0])
        base = turns.read_text().splitlines()
        assert len(base) == 2 and base[0] != base[1]
        args = [sys.executable, "-IB", "integrations/t3/watch.py", root, "green",
                project_id, ids[0], sys.executable, "-BS", fixture / "proxy.py"]

        def publish():
            nonce = secrets.token_hex(8)
            mailbox("send", "--self", "blue", "--to", "green", "--subject", "test",
                    body="TEST_PAYLOAD_" + nonce)
            return nonce

        def round_trip(bridge, *, busy=False):
            before = turns.read_text().splitlines()
            if busy:
                t3("thread", "send", ids[0], "SAMS_HOLD_TURN")
                wait_for(Path("/tmp/busy").exists)
            nonce = publish()
            if busy:
                event(bridge, ["queued"])
                assert turns.read_text().splitlines() == before
                Path("/tmp/release").touch()
            else:
                event(bridge, ["started"])
            verify(before, nonce, busy)

        def verify(before, nonce, busy=False):
            expected = ["processed " + nonce]
            if busy:
                expected.insert(0, "released")
            wait_for(lambda: len(turns.read_text().splitlines()) >= len(before) + len(expected))
            actual = turns.read_text().splitlines()[len(before):]
            assert actual == [base[0].split()[0] + " " + item for item in expected], actual
            reply = mailbox("check", "--self", "blue", "--describe", "--read")
            assert reply.count("ACK_" + nonce) == 1 and "FULL" in reply, reply
            wait_for(lambda: any(t["threadId"] == ids[0] and t["status"] in ("idle", "completed")
                                 for t in t3("thread", "list", "--project", str(project))))

        with process(*args, stdout=subprocess.PIPE, text=True, start_new_session=True) as bridge:
            event(bridge, ["Ready"])
            status = json.loads(mailbox("status", "--self", "green", "--watcher"))
            assert status["mode"] == "t3"
            group = Path(f"/proc/{bridge.pid}/task/{bridge.pid}/children")
            jobs = {int(child) for child in group.read_text().split()}
            assert status["pid"] in jobs and len(jobs) == 2, jobs
            for index in range(2):
                round_trip(bridge)
                print("Verified idle round trip", index + 1, flush=True)
            round_trip(bridge, busy=True)
            print("Verified queue while busy and processing after release", flush=True)
            os.killpg(bridge.pid, signal.SIGINT)
            assert bridge.wait(timeout=6) == 0
            wait_for(lambda: not any(Path(f"/proc/{pid}").exists() for pid in jobs), seconds=5)
            assert json.loads(mailbox("status", "--self", "green", "--watcher")) == {"state": "stopped"}
            print("Verified Ctrl-C released bridge, proxy, watcher and lock", flush=True)
        assert bridge.returncode == 0, "intentional stop failed"
        before = turns.read_text().splitlines()
        assert len(before) == 6
        nonce = publish()
        with process(*args, stdout=subprocess.PIPE, text=True) as bridge:
            event(bridge, ["Ready"])
            event(bridge, ["started"])
            verify(before, nonce)
            assert len(turns.read_text().splitlines()) == 7
            print("Verified offline recovery, control thread quiet", flush=True)

            def waiting():
                threads = t3("thread", "list", "--project", str(project))
                return any(t["threadId"] == ids[0] and t.get("waitingForInput") for t in threads)

            t3("thread", "send", ids[0], "SAMS_WAIT_APPROVAL")
            wait_for(waiting)
            pending = publish()
            assert bridge.wait(timeout=20) == 1
            assert waiting() and not Path("/tmp/answered").exists()
            assert len(turns.read_text().splitlines()) == 7
            preview = mailbox("check", "--self", "green", "--read")
            assert "TEST_PAYLOAD_" + pending in preview and "NEW\t1" in preview
            print("Verified pending approval remained unanswered and message recoverable", flush=True)


if __name__ == "__main__":
    main()
