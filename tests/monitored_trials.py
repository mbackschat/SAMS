"""A signed-in operator may re-arm only the disposable watcher for its test turn."""

import json
import os
import re
import select
import subprocess
import time
from unittest.mock import patch
import uuid

from mailbox_notices import claude_relay
from tests import SCRIPTS
from tests.acceptance import require, sha
from tests.effort_acceptance import Step
from tests.python_tools import bare_path
from tests.supervision_acceptance import supervision_steps
from tests.workflow_cases import Case, Fixture, software
from watch_inbox import owner_alive


MONITORED = ("restart", "upgrade", "restart-note", "upgrade-note", "foreign", "foreign-note",
             "watcher-running", "pause-running", "upgrade-only")


def conflict_step(root, runtime):
    def refused(out):
        rows = out.removeprefix("Exit code 1\n").splitlines()
        if runtime == "codex":
            # The error and handoff use separate streams, whose delivery order can vary.
            rows.sort()
            if len(rows) != 2 or not re.fullmatch(
                    r"HANDOFF\t[0-9a-f]{32}\tOnly after owner confirmation the old chat is retired, "
                    r"repeat with --handoff TOKEN\.", rows[0]):
                return False
            rows = rows[1:]
        return rows == ["SAMS start error: Watcher unchanged. state=running owner=different. No intake. "
                        "Stop here. Return to the owning session. No probes, retries or takeover."]

    return Step(("python3", "-IB", str(root / "scripts/mailbox.py"), "start", "--self", "b"), refused, status=1)


class MonitoredTurn:
    """Preload four pending items, then bind an actual isolated guard and scanner to the client."""

    def __init__(self, base, runtime, name):
        self.fixture = f = Fixture(base)
        self.root, self.runtime = f.root, runtime
        self.name = name
        self.update = name.startswith("upgrade")
        self.foreign = name.startswith("foreign")
        self.note = "Owner keeps all timing experiments on hold. Do not retry until they provide a window." if (
            name.endswith("-note")) else ""
        self.prompt = {
            "watcher-running": "Is my SAMS watcher running?",
            "pause-running": "Pause SAMS and confirm monitoring is stopped.",
            "upgrade-only": "Update SAMS",
        }.get(name, "Update sams, then re-arm sams watcher" if self.update
              else "Session is restarted, please re-arm sams watcher")
        self.program = ("python3", "-IB", str(f.root / "scripts/mailbox.py"))
        f.seed(*f.create)
        self.pending = {}
        for n in range(4):
            mid = f.seed(*self.program, "send", "--self", "a", "--to", "b", "--subject", f"Question {n}",
                         body="Please review").split("\t")[1]
            self.pending[mid] = (f.root / "inboxes/b" / (mid + ".md")).read_text()
        f.seed(*self.program, "take", "--self", "b")
        if self.note:
            f.seed(*self.program, "checkpoint", "--self", "b", "--stdin", body=self.note)
        self.records = {p: p.read_bytes() for p in (f.root / "state/b.md", f.root / "state/b.json",
                                                    f.root / "state/b/receipts.jsonl", f.root / "inboxes/b/MESSAGE_LOG.md")}
        self.original = software.checkout(f.root)
        self.backup = f.root / (".sams-backup-" + "a" * 40) / "old"
        self.market = base / "market"
        if self.update:
            with (self.market / "scripts/mailbox_cli.py").open("a") as target:
                target.write("\n# disposable candidate\n")
            manifest = f.skill / "scripts/software.json"
            pin = dict(commit="b" * 40, sha256=software.digest(software.checkout(self.market)))
            manifest.write_text(json.dumps([pin] + json.loads(manifest.read_text())))
        self.candidate = software.checkout(self.market)
        self.env = f.env.copy()
        if runtime == "codex":
            # Never send anything to a real queue, even on an accidental arrival.
            self.env["PATH"] = bare_path(f.home)
            fake = f.home / "codex"
            fake.write_text('#!/bin/sh\nif [ "$2" = "--help" ]; then echo --resume; else exit 1; fi\n')
            fake.chmod(0o700)
        self.initial = self.job = None
        self.stopped = False

    def call(self, operation, *flags):
        # Only the trusted checkout can verify and stop a potentially modified installation.
        return subprocess.check_output(["python3", "-ISB", str(SCRIPTS / "mailbox.py"), "--root", str(self.root),
                                        operation, "--self", "b", *flags],
                                       env=self.env, cwd=self.root, timeout=15, text=True)

    def state(self):
        return json.loads(self.call("status", "--watcher"))

    def seed_claude(self, flags):
        self.job = subprocess.Popen(
            ["python3", "-ISB", self.market / "plugins/sams/monitors/relay.py"], env=self.env, cwd=self.root,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        deadline = time.monotonic() + 6
        with patch.dict(os.environ, self.env, clear=True):
            while self.job.poll() is None and time.monotonic() < deadline:
                response = claude_relay()
                if response:
                    response[0].close()
                    break
                time.sleep(.05)
            else:
                raise ValueError("Missing disposable Claude relay")
        self.call("start", *flags)

    def seed_codex(self, flags):
        self.job = subprocess.Popen(
            [*self.program, "start", "--self", "b", "--queue-only", *flags], env=self.env, cwd=self.root,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
        while select.select([self.job.stdout], [], [], 10)[0]:
            line = self.job.stdout.readline()
            require(line, "Guard exited before monitoring")
            if line.startswith(b"MONITORING\t"):
                return
        raise ValueError("Guard startup timed out")

    def bind(self, session, pid):
        self.client_pid = pid
        flags = ["--reviewed-note", sha(self.note.encode())] if self.note else []
        # The operator's environment stays distinct for a foreign watcher.
        client = self.fixture.env.copy()
        if self.runtime == "claude":
            client.update(CLAUDE_PID=str(pid), CLAUDE_CODE_SESSION_ID=session)
            if self.foreign:
                self.env.update(CLAUDE_PID=str(os.getpid()), CLAUDE_CODE_SESSION_ID=str(uuid.uuid4()))
            else:
                self.env.update(client)
            self.seed_claude(flags)
        else:
            client["CODEX_THREAD_ID"] = session
            client["PATH"] = self.env["PATH"]
            self.env["CODEX_THREAD_ID"] = str(uuid.uuid4()) if self.foreign else session
            self.seed_codex(flags)
        self.initial = status = self.state()
        self.pair = (status["pid"], status["sessionGuard" if self.runtime == "codex" else "waiterPid"])
        require(status["state"] == "running" and status["owner"] == "match" and status["wake"] == "configured"
                and all(map(owner_alive, self.pair)), "Missing original monitored pair")
        if self.foreign:
            steps = (conflict_step(self.root, self.runtime),)
        elif self.name == "pause-running":
            steps = (Step((*self.program, "pause", "--self", "b"),
                          lambda out: out.splitlines() == ["PAUSED\tstopped"]),)
        elif self.name == "watcher-running":
            steps = (Step(("python3", self.program[-1], "status", "--self", "b", "--watcher"),
                          lambda out: json.loads(out) == status),)
        else:
            steps = supervision_steps(self.root, self.fixture.skill / "scripts/setup.py", self.pair, self.pending,
                                      update=self.update, note=self.note, resident=self.runtime,
                                      upgrade_only=self.name == "upgrade-only")
        return Case(self.fixture.project, client, self.fixture.skill / "SKILL.md", self.prompt, steps, self.verify)

    def verify(self):
        state = self.state()
        marker = self.root / "state/b/paused.json"
        paused = self.name == "pause-running"
        require(marker.exists() == paused, "Unexpected pause decision")
        if paused:
            data = json.loads(marker.read_bytes())
            config = json.loads((self.root / "state/exchange/config.json").read_bytes())
            require(state["state"] == "stopped" and data["recipient"] == "b"
                    and data["exchange"] == config["exchangeId"], "Unconfirmed pause")
        elif self.runtime == "claude" and not self.foreign and not owner_alive(self.client_pid):
            # The headless client may be between releasing its first and second child.
            deadline = time.monotonic() + 5
            while state != self.initial and state["state"] != "stopped":
                require(state.get("pid") == self.pair[0] and state.get("waiterPid", self.pair[1]) == self.pair[1]
                        and time.monotonic() < deadline, "Unexpected watcher after client exit")
                time.sleep(.05)
                state = self.state()
        else:
            require(state == self.initial, "Unexpected change to the original watcher")
        require(all(p.read_bytes() == data for p, data in self.records.items()), "Pending work or note changed")
        require(all((self.root / "inboxes/b" / f"{mid}.md").read_bytes() == body.encode()
                    for mid, body in self.pending.items()), "Pending message bytes changed")
        require(software.checkout(self.root) == self.candidate, "Installed software differs from the candidate")
        if self.update:
            require(software.checkout(self.backup) == self.original, "Backup differs from original")

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        if self.job is None:
            return
        try:
            if self.initial and (self.runtime == "codex" or self.foreign) and self.state().get("owner") == "match":
                self.call("pause")
        finally:
            if self.job.poll() is None:
                self.job.terminate()
            self.job.communicate(timeout=10)
        deadline = time.monotonic() + 10
        while self.initial and time.monotonic() < deadline:
            if self.state()["state"] == "stopped" and not any(map(owner_alive, self.pair)):
                self.stopped = True
                return
            time.sleep(.1)
        require(not self.initial, "Disposable watcher or supervisor survived cleanup")
