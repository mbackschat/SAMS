"""Isolated Git plumbing shared by local history and remote transport."""

import os
from pathlib import Path
import subprocess
import tempfile
import time

from mailbox_store import atomic, read, require, sync_directory


class Repository:
    def __init__(self, root, name, timeout):
        self.root = root
        self.repo = root / "state/exchange" / name
        require(self.repo.resolve() == self.repo, "Unexpected link in Git directory")
        self.deadline = time.monotonic() + timeout

    def environment(self):
        return {"PATH": os.environ.get("PATH", os.defpath), "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_CONFIG_GLOBAL": os.devnull, "GIT_TERMINAL_PROMPT": "0"}

    def git(self, *args, data=b"", repo=None):
        command = ["git", "-c", "core.hooksPath=" + os.devnull, "--git-dir", str(repo or self.repo), *args]
        remaining = self.deadline - time.monotonic()
        require(remaining > 0, "Git deadline exceeded")
        result = subprocess.run(command, input=data, capture_output=True, timeout=remaining, env=self.environment(),
                                cwd=self.root)
        require(not result.returncode, result.stderr.decode(errors="replace").strip() or "Git failed")
        return result.stdout

    def create(self, identity):
        with tempfile.TemporaryDirectory(dir=self.repo.parent) as tmp:
            repo = Path(tmp) / self.repo.name
            self.git("init", "--bare", "--template=", "--object-format=sha1", "-b", "main",
                     str(repo), repo=repo)
            atomic(repo / "sams-exchange", identity)
            repo.rename(self.repo)
            sync_directory(self.repo.parent)

    def verify(self, identity):
        require(self.repo.is_dir() and read(self.repo / "sams-exchange") == identity,
                "Missing or unrelated SAMS Git repository")
        # A Git worktree can redirect refs to another checkout even with --git-dir.
        require(not os.path.lexists(self.repo / "commondir") and
                not os.path.lexists(self.repo / "objects/info/alternates"), "Shared Git storage refused")
        for name in ("config", "HEAD", "refs", "refs/heads", "refs/heads/main", "objects", "objects/pack"):
            path = self.repo / name
            require(path.resolve() == path, f"Redirected Git path: {path}")
        require(self.git("rev-parse", "--is-bare-repository").strip() == b"true",
                "SAMS requires a dedicated bare repository")

    def commit(self, branch, parent, changed, removed=()):
        # Fast-import consumes a single byte stream and advances the ref only
        # after 'done'. No checkout, filters or shared index participate.
        stream = bytearray(f"commit refs/heads/{branch}\ncommitter SAMS <sams@localhost> now\n".encode() +
                           b"data <<END\nchore(mailbox): preserve exchange state\nEND\n")
        if parent:
            stream.extend(b"from " + parent + b"\n")
        for name in sorted(removed):
            stream.extend(b"D " + quoted(name) + b"\n")
        for name, data in sorted(changed.items()):
            stream.extend(b"M 100644 inline " + quoted(name) + b"\n")
            stream.extend(f"data {len(data)}\n".encode() + data + b"\n")
        stream.extend(b"\ndone\n")
        self.git("fast-import", "--quiet", "--done", "--date-format=now", data=bytes(stream))


def quoted(name):
    return b'"' + b"".join(b"\\%03o" % b for b in name.encode()) + b'"'
