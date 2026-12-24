"""Bounded access to a flat directory replicated by a desktop sync client.

Run nice -n 10 python3 -B -m unittest tests.test_sync_io
on macOS and Linux to exercise each platform's exclusive rename with a race.
The tests use disposable directories and cannot prove provider replication.
"""

from concurrent.futures import Future
from contextlib import contextmanager
import ctypes
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
import sys
import threading
import time


TIMEOUT = 2.0
_active = {}
_guard = threading.Lock()


ACCOUNT = re.compile(r"(owncloud|onedrive)/[a-z][a-z0-9_-]{0,39}")


def _settings():
    return Path.home() / ".config/sams/roots.json"


def _accounts():
    from mailbox_store import read, require
    try:
        accounts = json.loads(read(_settings()))
    except FileNotFoundError:
        return {}
    require(isinstance(accounts, dict) and all(ACCOUNT.fullmatch(key) and isinstance(path, str)
            and Path(path).is_absolute() and ".." not in Path(path).parts and path.isprintable()
            and Path(path) != Path("/") for key, path in accounts.items()), "Invalid SAMS root settings")
    return accounts


def account_root(key):
    path = _accounts().get(key)
    if path is None:
        raise ValueError("Missing cloud root. Configure SAMS or use a verified full path. See docs/SYNC.md")
    return Path(path)


def configure(key=None, folder=None, replace=None):
    """Only explicit configuration writes settings. Compare the old path under the writer lock."""
    from mailbox_store import atomic, encode, lock, require, safe
    if key is None:
        accounts = _accounts()
        if not accounts:
            print("NONE")
        for name, path in sorted(accounts.items()):
            try:
                folder_signature(Path(path))
                status = "AVAILABLE"
            except (OSError, ValueError):
                status = "CHECK_PATH"
            print(status, name, path, sep="\t")
        return
    require(ACCOUNT.fullmatch(key), "Use owncloud/NAME or onedrive/NAME with a short lowercase account name")
    path = folder.expanduser()
    require(path.is_absolute() and path != path.parent and str(path).isprintable(), "Supply an absolute cloud root")
    folder_signature(path)
    config = safe(_settings())
    config.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with lock(config.parent):
        accounts = _accounts()
        previous = accounts.get(key)
        require(previous == str(path) or previous == replace,
                "Check the current mapping. To change it confirm --replace OLD_PATH, then rebind each replica.")
        if previous != str(path):
            accounts[key] = str(path)
            atomic(config, encode(accounts))
    print("SAVED", key, sep="\t")


def bind_folder(folder, key, local):
    if not key:
        return str(folder)
    root = account_root(key)
    if local.is_relative_to(root):
        raise ValueError("Keep the local SAMS folder outside the configured cloud root")
    if not folder.is_relative_to(root) or folder == root:
        raise ValueError("Choose a subfolder under the configured cloud root")
    relative = folder.relative_to(root)
    if not str(relative).isprintable() or any(part.startswith(".") for part in relative.parts):
        raise ValueError("Choose a visible subfolder without traversal")
    return f"@{key}/{hashlib.sha256(bytes(root)).hexdigest()}/{relative}"


def sync_folder(cfg, *, previous_root=None):
    """Never let an edited local account redirect an existing writer."""
    location = cfg["remote"]
    if not location.startswith("@"):
        if not Path(location).is_absolute():
            raise ValueError("Expected an absolute sync path or a configured account")
        return Path(location)
    provider, name, fingerprint, share = location[1:].split("/", 3)
    key = provider + "/" + name
    root = previous_root or account_root(key)
    if (not ACCOUNT.fullmatch(key) or not root.is_absolute() or ".." in root.parts
            or hashlib.sha256(bytes(root)).hexdigest() != fingerprint):
        raise ValueError("Cloud root changed. Configure SAMS to restore it or verify a rebind. See docs/SYNC.md")
    if not share.isprintable() or any(not part or part.startswith(".") for part in share.split("/")):
        raise ValueError("Invalid relative sync folder")
    return root / share


def _bounded(key, operation):
    """Keep provider stalls out of local locks. Callers must tolerate a late rename."""
    deadline = time.monotonic() + TIMEOUT
    result = Future()

    def run():
        try:
            result.set_result(operation(deadline))
        except Exception as error:
            result.set_exception(error)
        finally:
            with _guard:
                del _active[result]

    # A provider may block even in stat(). Pool threads would hold up interpreter
    # shutdown. Cap stuck daemon threads and never pile retries onto a stalled path.
    worker = threading.Thread(target=run, daemon=True)
    with _guard:
        if len(_active) >= 8 or any(path == key and end <= time.monotonic() for path, end in _active.values()):
            raise TimeoutError("Sync provider still busy. Check local availability.")
        _active[result] = key, deadline
        try:
            worker.start()
        except Exception:
            del _active[result]
            raise
    worker.join(TIMEOUT)
    if not result.done() or time.monotonic() >= deadline:
        raise TimeoutError("Sync provider timed out. Check local availability.")
    return result.result()


def bounded_probe(folder, probe):
    """Apply the provider deadline to a diagnostic that may block in the filesystem."""
    return _bounded(folder, lambda deadline: probe(folder))


def _validate(name):
    if (len(name) > 200 or not re.fullmatch(r"[a-z0-9][a-z0-9_-]*\.json", name)
            or re.fullmatch(r"(con|prn|aux|nul|com[1-9]|lpt[1-9])\.json", name)):
        raise ValueError("Unsafe sync record name")


def _open_child(fd, name, flags):
    try:
        return os.open(name, flags, dir_fd=fd)
    except OSError as error:
        if error.errno in (errno.ENOTDIR, errno.ELOOP):
            raise ValueError("Expected directories without links") from error
        raise


@contextmanager
def _directory(path, *, create_below=None, deadline=None):
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError("Choose an absolute sync path without traversal")
    # Anchor every lookup to an opened directory, including the final move.
    flags = os.O_DIRECTORY | os.O_NOFOLLOW
    # Some macOS Python builds omit O_SEARCH. Darwin sys/fcntl.h defines it as
    # O_EXEC | O_DIRECTORY. O_RDONLY would require read access to every parent.
    fallback = 0x40000000 | os.O_DIRECTORY if sys.platform == "darwin" else os.O_RDONLY
    search = getattr(os, "O_PATH", getattr(os, "O_SEARCH", fallback))
    fd = os.open("/", flags | search)
    parents = set()
    try:
        for index, component in enumerate(path.parts[1:], 1):
            info = os.fstat(fd)
            parents.add((info.st_dev, info.st_ino))
            access = os.O_RDONLY if index == len(path.parts) - 1 else search
            try:
                child = _open_child(fd, component, flags | access)
            except FileNotFoundError:
                if create_below is None:
                    raise
                if index < len(create_below.parts):
                    raise ValueError("Confirm the existing offline provider root before creating a share")
                if time.monotonic() >= deadline:
                    raise TimeoutError("Sync provider timed out. Check local availability.")
                os.mkdir(component, 0o700, dir_fd=fd)
                child = _open_child(fd, component, flags | access)
            os.close(fd)
            fd = child
        yield fd, parents
    finally:
        os.close(fd)


def prepare_share(folder, provider_root):
    """Create only the creator's confirmed path below an existing sync root."""
    relative = folder.relative_to(provider_root)
    if (provider_root == provider_root.parent or not relative.parts
            or any(part.startswith(".") for part in relative.parts)):
        raise ValueError("Choose a visible subfolder inside the provider root")

    def prepare(deadline):
        with _directory(folder, create_below=provider_root, deadline=deadline):
            pass

    _bounded(folder, prepare)


@contextmanager
def _pair(root, folder):
    with _directory(root) as (src, ancestors), _directory(folder) as (dst, parents):
        private, shared = os.fstat(src), os.fstat(dst)
        if (os.path.samestat(private, shared) or (private.st_dev, private.st_ino) in parents
                or (shared.st_dev, shared.st_ino) in ancestors):
            raise ValueError("Keep the synced folder and local SAMS folder separate")
        if private.st_dev != shared.st_dev:
            raise OSError(errno.EXDEV, "Keep private staging and sync folder on the same filesystem")
        yield src, dst


def check_folder(root, folder):
    def check(deadline):
        with _pair(root, folder):
            _rename_api()

    _bounded(folder, check)


def _signature(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink, info.st_size,
            info.st_mtime_ns, info.st_ctime_ns, getattr(info, "st_flags", 0))


def folder_signature(folder):
    """Return a cheap hint for idle scans. File content can change without altering this."""
    def inspect(deadline):
        with _directory(folder) as (fd, _):
            return _signature(os.fstat(fd))

    return _bounded(folder, inspect)


def inventory(folder):
    """Include placeholders and conflict copies. An empty tuple cannot validate a cache hit."""
    def scan(deadline, *, metadata=True):
        with _directory(folder) as (fd, _):
            result = dict.fromkeys(os.listdir(fd), ())
            result.pop(".DS_Store", None)
            if metadata:
                for name in result:
                    if time.monotonic() >= deadline:
                        break
                    try:
                        result[name] = _signature(os.stat(name, dir_fd=fd, follow_symlinks=False))
                    except OSError:
                        continue
            return result

    try:
        return _bounded((folder, "metadata"), scan)
    except TimeoutError:
        # A single stalled stat must not prevent discovery on unrelated routes.
        return _bounded(folder, lambda deadline: scan(deadline, metadata=False))


def _read(fd, name, limit):
    info = os.stat(name, dir_fd=fd, follow_symlinks=False)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError("Expected a regular sync record without links")
    if info.st_size > limit:
        raise ValueError("Oversized sync record")
    with os.fdopen(os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd), "rb") as handle:
        before = os.fstat(handle.fileno())
        if not os.path.samestat(info, before) or before.st_nlink != 1 or before.st_size > limit:
            raise OSError("Sync record replaced before read")
        data = handle.read(before.st_size + 1)
        after = os.stat(name, dir_fd=fd, follow_symlinks=False)
        if len(data) != before.st_size or _signature(before) != _signature(after):
            raise OSError("Sync record changed during read")
        return data


def read_record(folder, name, limit):
    _validate(name)
    if limit < 0:
        raise ValueError("Invalid size limit")

    def read(deadline):
        with _directory(folder) as (fd, _):
            return _read(fd, name, limit)

    return _bounded(folder / name, read)


def _rename_api():
    libc = ctypes.CDLL(None, use_errno=True)
    if sys.platform == "darwin" and hasattr(libc, "renameatx_np"):
        return libc.renameatx_np, 4  # Darwin sys/stdio.h RENAME_EXCL
    if sys.platform == "linux" and hasattr(libc, "renameat2"):
        return libc.renameat2, 1  # Linux renameat2(2) RENAME_NOREPLACE
    raise OSError(errno.ENOTSUP, "Exclusive rename unavailable")


def _move(src, temp, dst, name):
    rename, flags = _rename_api()
    if rename(src, os.fsencode(temp), dst, os.fsencode(name), flags):
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code))


def publish(root, folder, name, data, anchor=None):
    """Stage privately and atomically expose the closed file without replacing a winner."""
    _validate(name)

    def write(deadline):
        with _pair(root, folder) as (src, dst):
            # A suffix placeholder is an existing provider record under a
            # different local name. Wait for hydration before attempting repair.
            for suffix in (".ownCloud", ".owncloud"):
                try:
                    os.stat(name + suffix, dir_fd=dst, follow_symlinks=False)
                except FileNotFoundError:
                    continue
                raise OSError("Sync placeholder present. Keep the folder available locally.")
            temp = ".sams-" + secrets.token_hex(16)
            fd = os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=src)
            try:
                with os.fdopen(fd, "wb") as handle:
                    handle.write(data)
                    handle.flush()
                    os.fsync(handle.fileno())
                # The provider may replace the whole directory between discovery
                # and publication. Verify via the same descriptor used for rename.
                if anchor is not None:
                    manifest = _read(dst, "manifest.json", 65536)
                    if hashlib.sha256(manifest).hexdigest() != anchor:
                        raise ValueError("Wrong sync manifest before publication")
                if time.monotonic() >= deadline:
                    raise TimeoutError("Sync publication timed out before rename")
                try:
                    _move(src, temp, dst, name)
                except FileExistsError:
                    if _read(dst, name, len(data)) != data:
                        raise ValueError("Conflicting sync record")
                os.fsync(dst)
            finally:
                try:
                    os.unlink(temp, dir_fd=src)
                except FileNotFoundError:
                    pass

    _bounded(folder / name, write)
