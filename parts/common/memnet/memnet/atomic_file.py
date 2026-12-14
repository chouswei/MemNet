"""Atomic private file writes for snapshots and manifests (MN-REQ-06.16).

The temp file is created with mode 0600 (``mkstemp`` uses ``O_CREAT|O_EXCL``
and 0600), written, fsynced, then renamed over the destination. The
destination is never a partial write, and it is never readable by other
users, even when it replaces an older file created with a looser mode.

A crash before the rename leaves the destination as it was (the older file,
or none) plus an orphan ``<name>.<random>.tmp`` beside it; callers that own
the destination name may remove such orphans (:func:`remove_orphan_tmps`).
"""

from __future__ import annotations

import errno
import os
import re
import tempfile
from pathlib import Path

# Directory fsync errors that mean "this filesystem has no directory fsync".
# Any other error is a real I/O failure and raises (EIO, ENOSPC, EDQUOT, EROFS, ...).
_DIR_SYNC_UNSUPPORTED = frozenset({errno.EINVAL, errno.ENOTSUP, errno.EOPNOTSUPP})


def _fsync_fd(fd: int) -> None:
    os.fsync(fd)


def _crash_point(step: str, path: Path) -> None:
    """Fault-injection seam (issue #340): a no-op unless a test replaces it.

    :func:`atomic_write_bytes` calls it at each step of a write to ``path``:
    ``tmp_created`` (empty temp file), ``tmp_half`` (half the bytes written and
    flushed), ``tmp_written`` (all bytes flushed, not fsynced), ``tmp_synced``
    (fsynced, not renamed) and ``renamed`` (renamed, directory not fsynced). A
    test process replaces it with one that calls ``os._exit`` to simulate a
    kill at exactly that point.
    """
    return None


def _sync_dir(path: Path) -> None:
    """fsync the directory entry after rename. Unsupported filesystems are skipped."""
    try:
        dir_fd = os.open(path, os.O_RDONLY)
    except OSError as exc:
        if exc.errno in _DIR_SYNC_UNSUPPORTED:
            return
        raise
    try:
        _fsync_fd(dir_fd)
    except OSError as exc:
        if exc.errno in _DIR_SYNC_UNSUPPORTED:
            return
        raise
    finally:
        os.close(dir_fd)


def atomic_write_bytes(path: Path, data: bytes) -> None:
    """Write ``data`` via a 0600 temp file, fsync, and rename.

    A failure before rename leaves the destination untouched and removes
    the temp file. A failed directory fsync raises after the rename, so the
    caller treats the save as failed (eviction keeps the victim live). A
    directory fsync that the filesystem does not support (EINVAL, ENOTSUP,
    EOPNOTSUPP) is skipped.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        dir=path.parent,
        prefix=f"{path.name}.",
        suffix=".tmp",
    )
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            _crash_point("tmp_created", path)
            half = len(data) // 2
            handle.write(data[:half])
            handle.flush()
            _crash_point("tmp_half", path)
            handle.write(data[half:])
            handle.flush()
            _crash_point("tmp_written", path)
            _fsync_fd(handle.fileno())
            _crash_point("tmp_synced", path)
        os.replace(tmp, path)
    except OSError:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    _crash_point("renamed", path)
    _sync_dir(path.parent)


def remove_orphan_tmps(path: Path) -> int:
    """Delete temp files that a crashed :func:`atomic_write_bytes` to ``path`` left.

    Only ``<name>.<random>.tmp`` beside ``path`` (the exact ``mkstemp`` pattern)
    is removed; ``path`` itself and other names are never touched. The caller
    must be the only writer of ``path`` at the time (for example under the
    session lock), or it could remove another writer's live temp file.
    Returns how many were removed; errors are ignored.
    """
    pattern = re.compile(re.escape(path.name) + r"\.[A-Za-z0-9_]+\.tmp")
    try:
        names = os.listdir(path.parent)
    except OSError:
        return 0
    removed = 0
    for name in names:
        if not pattern.fullmatch(name):
            continue
        try:
            (path.parent / name).unlink()
        except OSError:
            continue
        removed += 1
    return removed
