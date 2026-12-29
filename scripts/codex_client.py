"""Use the Codex plugin's verified, pure-Python WebSocket client without installing it."""

from functools import lru_cache
import hashlib
import io
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import time


# Keep the PyPI artifact and review in plugins/sams/vendor together. A
# conversation pins the bytes it can use even when the plugin is updated.
WHEEL = "websockets-17.4-py3-none-any.whl"
SHA256 = "c6bd2c9781915592b209160d0f017d4c7c82ad53075e6b0c24d2a89299e7f9e9"
CLIENT_ISSUES = ("websockets-import", "websockets-incompatible", "websockets-integrity", "websockets-python")


class ClientUnavailable(RuntimeError):
    """Only client loading failures diagnose the optional dependency."""


def _trusted_python(entry):
    """A later PATH entry must not make a checkout or shared directory executable."""
    candidate = Path(entry) / "python3"
    if not candidate.is_absolute() or not os.access(candidate, os.X_OK):
        return False
    try:
        target = candidate.resolve(strict=True)
        if not target.is_file():
            return False
        excluded = (Path.cwd(), Path(__file__).resolve().parents[1])
        for path in (candidate.parent.resolve(strict=True), target):
            if any(path.is_relative_to(base) for base in excluded if base != base.parent):
                return False
            for part in (path, *path.parents):
                info = part.stat()
                if info.st_uid not in (0, os.geteuid()):
                    return False
                if info.st_mode & 0o022 and not (part != path and info.st_mode & stat.S_ISVTX):
                    return False
        return True
    except (OSError, RuntimeError):
        return False


def prefer_client_python():
    """M39. Only an old interpreter may select a later python3, before any submission."""
    if sys.argv[1:2] == ["--client-python"] and "_SAMS_CLIENT_PATH" in os.environ:
        # Restore the original search order for codex, git and every other child.
        os.environ["PATH"] = os.environ.pop("_SAMS_CLIENT_PATH")
        del sys.argv[1]
        return
    if sys.version_info >= (3, 11):
        return
    deadline = time.monotonic() + 2
    entries = iter(dict.fromkeys(os.get_exec_path()))
    next((p for p in entries if os.access(Path(p) / "python3", os.X_OK)), None)
    for entry in entries:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        if not _trusted_python(entry):
            continue
        env = dict(os.environ, PATH=entry, _SAMS_CLIENT_PATH=os.environ.get("PATH", os.defpath))
        try:
            probe = subprocess.run(["python3", "-ISB", "-c", "import sys; sys.exit(sys.version_info < (3, 11))"],
                                   env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, timeout=remaining)
            if not probe.returncode:
                os.execvpe("python3", ["python3", "-ISB", sys.argv[0], "--client-python", *sys.argv[1:]], env)
        except (OSError, subprocess.SubprocessError):
            continue


def verified_wheel():
    """Read the pinned wheel from this Codex profile, never from the conversation."""
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    if not home.is_absolute():
        raise ClientUnavailable("websockets-import")
    cache = home / "plugins/cache/sams/sams"
    try:
        versions = [v for v in cache.iterdir() if re.fullmatch(r"\d+\.\d+\.\d+", v.name)]
    except FileNotFoundError:
        versions = []
    for version in sorted(versions, key=lambda v: tuple(map(int, v.name.split("."))), reverse=True):
        candidate = version / "vendor" / WHEEL
        try:
            fd = os.open(candidate, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError:
            continue
        except OSError as error:
            raise ClientUnavailable("websockets-integrity") from error
        with os.fdopen(fd, "rb") as source:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ClientUnavailable("websockets-integrity")
            data = source.read(256 * 1024)
            if hashlib.sha256(data).hexdigest() != SHA256:
                raise ClientUnavailable("websockets-integrity")
            return data
    raise ClientUnavailable("websockets-import")


def load_client(data):
    """Let Python import sources from exactly the bytes checked, even across a cache replacement."""
    from importlib.abc import SourceLoader
    from importlib.util import spec_from_loader
    from zipfile import ZipFile

    class ClientSource(SourceLoader):
        def find_spec(self, name, path=None, target=None):
            if name == "websockets" or name.startswith("websockets."):
                return spec_from_loader(name, self)
            if name == "python_socks":
                # The upstream client tries an optional proxy import even for Unix sockets.
                raise ModuleNotFoundError(name)

        def get_filename(self, name):
            base = name.replace(".", "/")
            for suffix in (".py", "/__init__.py"):
                if base + suffix in names:
                    return base + suffix
            raise ModuleNotFoundError(name)

        def get_data(self, path):
            return archive.read(path)

    if any(key == "websockets" or key.startswith("websockets.") for key in sys.modules):
        raise ImportError("Unexpected preloaded WebSocket client")
    # Keep only memory-backed data available to tracebacks after import.
    archive = ZipFile(io.BytesIO(data))
    names = frozenset(archive.namelist())
    loader = ClientSource()
    sys.meta_path.insert(0, loader)
    try:
        from websockets.exceptions import InvalidMessage
        from websockets.sync.client import unix_connect
    finally:
        sys.meta_path.remove(loader)
    return unix_connect, InvalidMessage


@lru_cache(maxsize=1)
def websocket_api():
    """Check the API in the process that will open the local connection."""
    try:
        if sys.version_info < (3, 11):
            raise ClientUnavailable("websockets-python")
        connect, invalid = load_client(verified_wheel())
        if not callable(connect) or not issubclass(invalid, Exception):
            raise TypeError("Invalid WebSocket client API")
        return connect, invalid
    except ClientUnavailable:
        raise
    except (ImportError, OSError) as error:
        raise ClientUnavailable("websockets-import") from error
    except Exception as error:
        # Import-time failures are safe to queue. No daemon call has been attempted.
        raise ClientUnavailable("websockets-incompatible") from error
