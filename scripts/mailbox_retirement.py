"""Verify an archived attachment without extracting any peer-supplied path."""

import hashlib
import json
from pathlib import PurePosixPath
import stat
import zipfile
import zlib

from mailbox_store import digest, read, require, safe


def relative(name):
    path = PurePosixPath(name)
    require(not path.is_absolute() and ".." not in path.parts and path.parts
            and str(path) == name and "\\" not in name and ":" not in name
            and name.isprintable(), "Unsafe archive path")
    return path


def material(root, producer, name):
    path = relative(name)
    require(path.parts[:2] == ("material", producer), "Wrong material owner")
    return safe(root / path)


def stream_digest(source):
    h = hashlib.sha256()
    for chunk in iter(lambda: source.read(1024 * 1024), b""):
        h.update(chunk)
    return h.hexdigest()


def archived(store, sender, key, name):
    index = store.root / "material" / sender / "INDEX.md"
    require(index.exists(), f"Missing attachment: {name}")
    prefix = f"- RETIREMENT {key} {name} "
    rows = [line[len(prefix):] for line in read(index).decode().splitlines() if line.startswith(prefix)]
    require(len(rows) == 1, f"Expected one retirement for {name}")
    path, checksum = rows[0].split()
    data = read(material(store.root, sender, path))
    require(digest(data) == checksum, "Retirement mapping digest mismatch")
    try:
        record = json.loads(data)
        require(record["id"] == key and record["name"] == name and record["release"].strip(),
                "Missing release reference or mismatched attachment")
        archive = material(store.root, sender, record["archive"])
        member = str(relative(record["member"]))
        with archive.open("rb") as source:
            require(stream_digest(source) == record["archiveSha256"], "Archive digest mismatch")
            with zipfile.ZipFile(source) as zip_file:
                matches = [z for z in zip_file.infolist() if z.filename == member]
                require(len(matches) == 1, "Missing or ambiguous member")
                info = matches[0]
                require(info.orig_filename == member and not info.is_dir()
                        and stat.S_IFMT(info.external_attr >> 16) in (0, stat.S_IFREG),
                        "Unsafe archive member")
                with zip_file.open(info) as payload:
                    actual = stream_digest(payload)
                require(actual == record["sha256"], "Member digest mismatch")
        return actual, f"{record['archive']}#{member}"
    except (KeyError, TypeError, AttributeError, zipfile.BadZipFile, zlib.error, EOFError) as error:
        raise ValueError(f"Invalid retirement for {name}: {error}") from error
