"""Check exit before a disposable profile or its parent server is torn down."""

import errno
import fcntl
import os
from pathlib import Path
import pty
import re
import select
import struct
import subprocess
import termios
import time


def controlling_terminal():
    os.setsid()
    fcntl.ioctl(0, termios.TIOCSCTTY, 0)


class Terminal:
    """Keep reading the real terminal until the CLI, including its exit dialog, is finished."""

    def __init__(self, case, command, cwd, env):
        self.output = bytearray()
        self.master, slave = pty.openpty()
        case.addCleanup(os.close, self.master)
        try:
            fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 44, 160, 0, 0))
            self.job = subprocess.Popen(command, cwd=cwd, env=env, stdin=slave, stdout=slave, stderr=slave,
                                        preexec_fn=controlling_terminal)
        finally:
            os.close(slave)
        case.addCleanup(self.close)

    def close(self):
        if self.job.poll() is None:
            self.job.terminate()
            # M44. On an early test failure the foreground CLI can still be
            # writing its exit screen. Waiting without a reader stalls a full PTY.
            self.pump(5)
            try:
                self.job.wait(timeout=.5)
            except subprocess.TimeoutExpired:
                self.job.kill()
                self.pump(2)
                self.job.wait(timeout=3)

    def pump(self, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end and self.job.poll() is None:
            if not select.select([self.master], [], [], min(.1, max(0, end - time.monotonic())))[0]:
                continue
            try:
                data = os.read(self.master, 65536)
                if not data:
                    return
                self.output.extend(data)
                if b"\x1b[6n" in data:
                    os.write(self.master, b"\x1b[1;1R")
                if b"\x1b]11;?" in data:
                    os.write(self.master, b"\x1b]11;rgb:0000/0000/0000\x1b\\")
            except OSError as error:
                if error.errno != errno.EIO:
                    raise
                return

    def enter(self, text):
        os.write(self.master, text.encode())
        self.pump(.25)
        os.write(self.master, b"\r")

    def control_c(self):
        os.write(self.master, b"\x03")

    def tail(self):
        text = re.sub(rb"\x1b\[[0-9;:?<>]*[a-zA-Z~=]", b"", self.output)
        return " ".join(text.decode(errors="replace").split())[-600:]


def assert_released(case, watcher, pids, timeout=6):
    """An unlocked record alone wouldn't catch a surviving shell or relay."""
    end = time.monotonic() + timeout
    live = set(pids)
    while live and time.monotonic() < end:
        for pid in tuple(live):
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                live.remove(pid)
        if live:
            time.sleep(.05)
    case.assertFalse(live, f"Still alive before cleanup: {live}")
    case.assertEqual(watcher(), {"state": "stopped"})


def hosted_exit(case, command, cwd, event, *, shared_server=False):
    case.assertEqual(case.watcher(), {"state": "stopped"})
    env = dict(case.env, TERM="xterm-256color")
    env.pop("CI", None)
    env.pop("SAMS_SESSION_ID", None)
    terminal = Terminal(case, command, cwd, env)
    terminal.pump(2)
    case.assertIsNone(terminal.job.poll(), terminal.tail())
    terminal.enter(f"/sams-start green {case.root}")
    end = time.monotonic() + 8
    while True:
        terminal.pump(.2)
        status = case.watcher()
        if status["state"] == "running":
            break
        case.assertLess(time.monotonic(), end, terminal.tail())
        case.assertIsNone(terminal.job.poll(), terminal.tail())
    case.assertEqual(status["mode"], command[0])
    owner = int(Path(f"/proc/{status['pid']}/stat").read_text().rsplit(")", 1)[1].split()[1])
    if shared_server:
        case.assertNotEqual(owner, terminal.job.pid)
    terminal.pump(.3)
    if event.startswith("/"):
        terminal.enter(event)
    elif event == "Ctrl-D":
        os.write(terminal.master, b"\x04")
    else:
        terminal.control_c()
        terminal.pump(.25)
        if terminal.job.poll() is None:
            terminal.control_c()
    terminal.pump(8)
    # A PTY can close just before the OS publishes the client's exit code.
    case.assertEqual(terminal.job.wait(timeout=2), 0, terminal.tail())
    print(command[0], event, "CLI exited", terminal.job.pid, "owner", owner, "watcher", status["pid"], flush=True)
    if shared_server:
        # A TUI can detach while the shared service keeps its session alive.
        time.sleep(2.5)
        case.assertEqual(case.watcher()["pid"], status["pid"])
        subprocess.run(["opencode", "service", "set", "disabled", "true"], env=env, cwd=cwd,
                       check=True, timeout=15)
        print("Stopped the disposable OpenCode service", flush=True)
    assert_released(case, case.watcher, [status["pid"], owner])
    case.assertTrue(case.calls.empty())
