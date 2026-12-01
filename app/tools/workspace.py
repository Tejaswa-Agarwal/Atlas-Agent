"""Flat text workspaces in service-owned directories, rooted at open directory descriptors."""
from contextlib import contextmanager
import ctypes
import errno
import hashlib
import os
from pathlib import Path
import re
import stat

from pydantic import Field
from app.tools.registry import NoArguments

NAME = r"^[A-Za-z0-9][A-Za-z0-9_-]{0,70}\.(txt|md|csv|json)$"
MAX_BYTES = 16384


class FileName(NoArguments):
    name: str = Field(pattern=NAME)


class FileWrite(FileName):
    content: str = Field(max_length=3500)
    replace_existing: bool = False


@contextmanager
def directory(database: Path, uid: str, pid: str | None):
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    parent = os.open(database.parent, flags)
    try:
        database_id = hashlib.sha256(os.fsencode(database.name)).hexdigest()[:32]
        for name in ("workspaces", database_id, "project-" + pid if pid else "user-" + uid):
            if not re.fullmatch(r"[A-Za-z0-9-]+", name):
                raise ValueError("Invalid workspace identifier")
            try:
                os.mkdir(name, 0o700, dir_fd=parent)
            except FileExistsError:
                pass
            child = os.open(name, flags, dir_fd=parent)
            os.close(parent)
            parent = child
        yield parent
    finally:
        os.close(parent)


def read_text(fd, name):
    if not re.fullmatch(NAME, name):
        raise ValueError("Invalid filename")
    raw = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=fd)
    with os.fdopen(raw, "rb") as stream:
        info = os.fstat(raw)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > MAX_BYTES:
            raise ValueError("File unavailable")
        data = stream.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError("File too large")
        return data.decode("utf-8")


def listing(fd):
    found = []
    with os.scandir(fd) as entries:
        for entry in entries:
            if re.fullmatch(NAME, entry.name) and entry.is_file(follow_symlinks=False):
                info = entry.stat(follow_symlinks=False)
                if info.st_nlink == 1 and info.st_size <= MAX_BYTES:
                    found.append(entry.name)
                    if len(found) == 100:
                        break
    return sorted(found)


def publish(fd, proposal_id, name, content, original=None):
    """Publish reviewed text atomically under the approval transaction."""
    if not re.fullmatch(NAME, name):
        raise ValueError("Invalid filename")
    temp = "." + proposal_id
    # The caller serializes approvals with SQLite BEGIN IMMEDIATE.
    try:
        os.unlink(temp, dir_fd=fd)
    except FileNotFoundError:
        pass
    raw = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=fd)
    try:
        with os.fdopen(raw, "wb") as stream:
            stream.write(content.encode())
            stream.flush()
            os.fsync(stream.fileno())
        if original is not None:
            current = read_text(fd, name)
            if current not in (original, content):
                raise FileExistsError(errno.EEXIST, "File changed since review")
            os.replace(temp, name, src_dir_fd=fd, dst_dir_fd=fd)
            os.fsync(fd)
            return
        libc = ctypes.CDLL(None, use_errno=True)
        if libc.renameat2(fd, temp.encode(), fd, name.encode(), 1):  # RENAME_NOREPLACE
            error = ctypes.get_errno()
            if error != errno.EEXIST:
                raise OSError(error, os.strerror(error))
            if read_text(fd, name) != content:
                raise FileExistsError(errno.EEXIST, "File has different content")
    finally:
        try:
            os.unlink(temp, dir_fd=fd)
        except FileNotFoundError:
            pass
    os.fsync(fd)
