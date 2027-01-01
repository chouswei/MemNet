"""Per-session revisions and the engine's append-only op log (MN-REQ-20.4).

Persist stage 2. One directory per session under ``<MEMNET_STATE_DIR>/oplog/``::

    <sid>/base.snap   snapshot format 2, revision 0
    <sid>/ops.jsonl   one JSON object per committed write, revisions 1..N

An entry is ``{"rev": n, "ts": ..., "sha": ..., "ops": [[start, end, [line, ...]]]}``.
``ops`` replace line ranges of the snapshot text at revision ``n - 1``, so the
base plus entries 1..n is exactly the format-2 snapshot at revision ``n``: rows,
SCHEMA, relations, ACL, limits and id high-water. ``sha`` is the SHA-256 of that
text without its ``@SNAP:`` line (ids and clocks). The snapshot format itself
does not change.

A refused write or a dry run appends nothing. Entries are fsynced before the
write is acknowledged (MN-REQ-20.1, see :class:`WriteAck`). The log runs only
where live persist runs; with ``MEMNET_PERSIST=off`` there are no revisions.
"""

from __future__ import annotations

import errno
import hashlib
import json
import os
import shutil
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from memnet.exceptions import MemNetError

OPLOG_DIR = "oplog"
BASE_NAME = "base.snap"
LOG_NAME = "ops.jsonl"

Ops = list[list[Any]]


@dataclass
class _Head:
    """The newest logged revision of one session (cached on its registry entry)."""

    rev: int
    lines: list[str]
    size: int  # bytes of ops.jsonl that hold revisions 1..rev


@dataclass
class _Log:
    """One log as read from disk."""

    head: _Head
    shas: dict[str, int]  # body digest -> newest revision with it


def oplog_root() -> Path:
    from memnet.upgrade import state_dir

    return state_dir() / OPLOG_DIR


def session_log_dir(session_id: str) -> Path | None:
    """The log directory of a session id, or None when the id is not a safe name."""
    from memnet.persist import sid_dir_name

    name = sid_dir_name(session_id)
    return None if name is None else oplog_root() / name


# --- line delta ---------------------------------------------------------------------


def _delta(old: list[str], new: list[str], offset: int) -> Ops:
    head = 0
    limit = min(len(old), len(new))
    while head < limit and old[head] == new[head]:
        head += 1
    tail = 0
    while tail < limit - head and old[-1 - tail] == new[-1 - tail]:
        tail += 1
    a = old[head : len(old) - tail]
    b = new[head : len(new) - tail]
    start = offset + head
    if not a and not b:
        return []
    if not a or not b:
        return [[start, start + len(a), b]]
    matcher = SequenceMatcher(None, a, b, autojunk=False)
    return [
        [start + i1, start + i2, b[j1:j2]]
        for tag, i1, i2, j1, j2 in matcher.get_opcodes()
        if tag != "equal"
    ]


def diff_lines(old: list[str], new: list[str]) -> Ops:
    """The line-range replacements that turn ``old`` into ``new``, in ascending order."""
    # Line 1 (``@SNAP:``) changes on almost every write. Diffing it on its own keeps
    # the common prefix of the rest, so an append stays cheap on a large session.
    if len(old) > 2 and len(new) > 2 and old[0] == new[0] and old[1] != new[1]:
        return [[1, 2, [new[1]]], *_delta(old[2:], new[2:], 2)]
    return _delta(old, new, 0)


def apply_ops(lines: list[str], ops: Ops) -> list[str]:
    """Apply :func:`diff_lines` output. Raises ValueError on a range that does not fit."""
    out: list[str] = []
    pos = 0
    for start, end, insert in ops:
        if not pos <= start <= end <= len(lines):
            raise ValueError("op range out of order")
        out += lines[pos:start]
        out += insert
        pos = end
    out += lines[pos:]
    return out


def _body_sha(lines: list[str]) -> str:
    body = [line for line in lines if not line.startswith("@SNAP:")]
    return hashlib.sha256("\n".join(body).encode("utf-8")).hexdigest()


def _modified(lines: list[str]) -> datetime:
    """``modified_at`` from the ``@SNAP:`` line; the minimum time when there is none."""
    try:
        stamp = lines[1].split("|")[6]
        return datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except (IndexError, ValueError):
        return datetime.min.replace(tzinfo=UTC)


# --- disk ---------------------------------------------------------------------------


def _session_lines(ss: Any) -> list[str]:
    """The session's snapshot text, split. The caller holds the session lock."""
    from memnet.snapshot import snapshot_text

    return snapshot_text(ss).split("\n")


def _seed(path: Path, lines: list[str], io: Any) -> _Head:
    """Write ``lines`` as revision 0 of a new log, durably."""
    io.mkdir(path.parent)
    io.mkdir(path)
    io.write_file(path / LOG_NAME, b"", "oplog_log")
    tmp = path / f"{BASE_NAME}.tmp"
    io.write_file(tmp, "\n".join(lines).encode("utf-8"), "oplog_base")
    io.rename(tmp, path / BASE_NAME, "oplog_base")  # the base names the log: written last
    io.sync_dir(path, "oplog_base")
    io.sync_dir(path.parent, "oplog_base")
    return _Head(0, lines, 0)


def _parse_entry(raw: bytes, rev: int, lines: list[str]) -> tuple[dict[str, Any], list[str]]:
    entry = json.loads(raw.decode("utf-8"))
    if entry["rev"] != rev:
        raise ValueError("revision gap")
    return entry, apply_ops(lines, entry["ops"])


def _read_log(path: Path, upto: int | None = None) -> _Log | None:
    """Replay a log. None when there is none; MemNetError when the base is unreadable.

    Replay stops at the first entry that does not parse or fit (a torn last line
    after a crash was never acknowledged); ``head.size`` is the good prefix.
    """
    base = path / BASE_NAME
    if not base.is_file():
        return None
    try:
        lines = base.read_bytes().decode("utf-8").split("\n")
        data = (path / LOG_NAME).read_bytes()
    except UnicodeDecodeError as exc:
        raise MemNetError("oplog_corrupt", "base") from exc
    head = _Head(0, lines, 0)
    shas = {_body_sha(lines): 0}
    while head.size < len(data) and (upto is None or head.rev < upto):
        end = data.find(b"\n", head.size)
        if end < 0:
            break
        try:
            entry, new_lines = _parse_entry(data[head.size : end], head.rev + 1, head.lines)
            sha = str(entry["sha"])
        except (ValueError, KeyError, TypeError):
            break
        head = _Head(head.rev + 1, new_lines, end + 1)
        shas[sha] = head.rev
    return _Log(head, shas)


def _keep_bad_tail(path: Path, size: int) -> None:
    """Copy a damaged log aside before the next append truncates it to its good prefix."""
    data = (path / LOG_NAME).read_bytes()
    if b"\n" not in data[size:]:
        return  # clean, or one torn line
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    shutil.copyfile(path / LOG_NAME, path / f"{LOG_NAME}.bad.{stamp}")
    _warn("oplog_corrupt")


def _warn(code: str) -> None:
    import sys

    sys.stderr.write(f"@WRN: persist_oplog|{code}\n")


def _append(path: Path, head: _Head, lines: list[str], io: Any) -> _Head:
    """Append revision ``head.rev + 1`` and fsync it. Nothing advances on failure."""
    entry = {
        "rev": head.rev + 1,
        "ts": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "sha": _body_sha(lines),
        "ops": diff_lines(head.lines, lines),
    }
    data = (json.dumps(entry, separators=(",", ":")) + "\n").encode("utf-8")
    fd = os.open(path / LOG_NAME, os.O_WRONLY | os.O_NOFOLLOW)
    try:
        os.ftruncate(fd, head.size)  # drop whatever a failed or torn append left
        try:
            io.step("oplog_write")
            offset = head.size
            view = memoryview(data)
            while view:
                n = os.pwrite(fd, view, offset)
                offset += n
                view = view[n:]
            io.step("oplog_fsync")
            os.fsync(fd)
        except OSError:
            os.ftruncate(fd, head.size)
            raise
    finally:
        os.close(fd)
    return _Head(head.rev + 1, lines, head.size + len(data))


def _open_log(path: Path) -> _Log | None:
    """:func:`_read_log`, setting an unreadable log aside (the caller then seeds anew)."""
    from memnet.persist import set_aside

    try:
        log = _read_log(path)
        if log is not None:
            _keep_bad_tail(path, log.head.size)
    except (MemNetError, FileNotFoundError):
        _warn("oplog_corrupt")
        set_aside(path, "failed")
        return None
    return log


# --- the session API ------------------------------------------------------------------


def ensure(ss: Any, io: Any, lines: list[str] | None = None) -> None:
    """Give a session its log. The caller holds the session lock.

    ``lines`` is the state to record (default: the current one). An existing log
    is resumed at its newest revision; a state the log does not hold (reloaded
    from a snapshot) becomes one new revision. A session without a log is seeded
    with the state as revision 0.
    """
    entry = ss.entry
    path = session_log_dir(ss.session_id)
    if path is None or entry.op_log is not None:
        return
    if lines is None:
        lines = _session_lines(ss)
    log = _open_log(path)
    if log is None:
        entry.op_log = _seed(path, lines, io)
    elif _body_sha(log.head.lines) != _body_sha(lines):
        entry.op_log = _append(path, log.head, lines, io)
    else:
        entry.op_log = log.head


def record(ss: Any, io: Any, before: list[str] | None = None) -> int | None:
    """Log one committed write and return its revision. The caller holds the session lock.

    ``before`` is the state ahead of the write, for a session whose log is not open
    yet, so nothing is seeded or reconciled until a write commits.
    """
    entry = ss.entry
    path = session_log_dir(ss.session_id)
    if path is None:
        return None
    if entry.op_log is None:
        ensure(ss, io, before)
        if before is None:  # the state before was unsaveable: this one is the base
            return entry.op_log.rev
    entry.op_log = _append(path, entry.op_log, _session_lines(ss), io)
    return entry.op_log.rev


def current_rev(ss: Any) -> int | None:
    """The session's newest logged revision; None when no log is open for it."""
    head = ss.entry.op_log
    return None if head is None else head.rev


def text_at(session_id: str, rev: int | None = None) -> str:
    """The format-2 snapshot text at ``rev`` (default: newest), replayed from the log."""
    path = session_log_dir(session_id)
    log = None if path is None else _read_log(path, upto=rev)
    if log is None:
        raise MemNetError("rev_unavailable", "no op log", exit_code=2)
    if rev is not None and (rev < 0 or log.head.rev != rev):
        raise MemNetError("rev_unavailable", str(rev), exit_code=2)
    return "\n".join(log.head.lines)


def verify_log(session_id: str, root: Path, rev: int | None = None) -> list[str] | None:
    """Strict replay of one session's log under ``root`` (restore drill, MN-REQ-20.15).

    Every complete entry must parse, apply and match its sha; a torn last line was
    never acknowledged. Returns the lines at ``rev`` (default: newest), or None
    when ``root`` holds no log for the session. Raises ``oplog_corrupt``.
    """
    from memnet.persist import sid_dir_name

    name = sid_dir_name(session_id)
    if name is None or not (root / name / BASE_NAME).is_file():
        return None
    try:
        lines = (root / name / BASE_NAME).read_bytes().decode("utf-8").split("\n")
        data = (root / name / LOG_NAME).read_bytes()
        found = lines if rev == 0 else None
        for number, raw in enumerate(data.split(b"\n")[:-1], start=1):
            entry, lines = _parse_entry(raw, number, lines)
            if entry["sha"] != _body_sha(lines):
                raise MemNetError("oplog_corrupt", f"sha|rev={number}")
            if number == rev:
                found = lines
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise MemNetError("oplog_corrupt", type(exc).__name__) from exc
    if rev is None:
        return lines
    if found is None:
        raise MemNetError("oplog_corrupt", f"rev_missing|{rev}")
    return found


def same_body(a: list[str], b: list[str]) -> bool:
    """True when two snapshot texts hold the same state (ids and clocks apart)."""
    return _body_sha(a) == _body_sha(b)


def remove(session_id: str) -> None:
    """Delete a closed session's log, base first (a dir without a base is no log)."""
    from memnet.atomic_file import _sync_dir

    path = session_log_dir(session_id)
    if path is None or not path.is_dir():
        return
    (path / BASE_NAME).unlink(missing_ok=True)
    _sync_dir(path)
    shutil.rmtree(path)
    _sync_dir(path.parent)


# --- serve start ----------------------------------------------------------------------


def _replace_with(session_id: str, lines: list[str]) -> Any:
    """Load the logged head over a restored session; returns its new registry entry."""
    from memnet.config import Caps
    from memnet.registry import get_entry, register, remove_entry
    from memnet.snapshot import load_snapshot_text

    old = get_entry(session_id)
    remove_entry(session_id)
    try:
        load_snapshot_text("\n".join(lines), caps=Caps(), keep_id=True, preserve_clocks=True)
    except BaseException:
        register(session_id, old)
        raise
    new = get_entry(session_id)
    new.meta.product = old.meta.product
    # TTL touches are not logged: the restored clocks may be the later ones.
    new.meta.expires_at = max(
        old.meta.expires_at,
        new.meta.expires_at,
        key=lambda s: datetime.fromisoformat(s.replace("Z", "+00:00")),
    )
    return new


def recover(session_id: str, io: Any) -> None:
    """Reconcile one restored session with its log, before serving (MN-REQ-20.4).

    Log ahead of the restored snapshot (its state is an earlier revision): the
    logged head is replayed over it. Matching: the log is resumed. Anything else
    (changed without the log): the restored state becomes a new revision. A
    session with no log, from an older release, is seeded at revision 0.
    """
    from memnet.registry import get_entry
    from memnet.session import SessionStore

    entry = get_entry(session_id)
    path = session_log_dir(session_id)
    if entry is None or path is None:
        return
    ss = SessionStore(session_id, entry.store.caps)
    with ss.lock(exclusive=True):
        entry.op_log = None
        lines = _session_lines(ss)
        log = _open_log(path)
    if log is None:
        entry.op_log = _seed(path, lines, io)
        return
    restored, newest = _body_sha(lines), _body_sha(log.head.lines)
    if restored == newest:
        entry.op_log = log.head
    elif restored in log.shas and _modified(log.head.lines) >= _modified(lines):
        _replace_with(session_id, log.head.lines).op_log = log.head
    else:
        entry.op_log = _append(path, log.head, lines, io)


# --- durable acknowledgement ----------------------------------------------------------


def _durable_error(exc: BaseException) -> MemNetError:
    if isinstance(exc, MemNetError):
        return MemNetError("durable_failed", exc.code)
    code = errno.errorcode.get(getattr(exc, "errno", None) or 0, "oserror")
    return MemNetError("durable_failed", code)


class WriteAck:
    """Durability of one write command (MN-REQ-20.1): log it, then save the live base.

    Call :meth:`before` and :meth:`record` under the session lock, around the
    write, and :meth:`confirm` after releasing it. A refused write or a dry run
    calls neither ``record`` nor ``confirm``, so it changes no log and no
    revision. Without a persist worker
    (``MEMNET_PERSIST=off``, or no serve) every call does nothing.
    """

    def __init__(self) -> None:
        from memnet.persist import active_worker

        self.worker = active_worker()
        self.rev: int | None = None
        self.error: MemNetError | None = None
        self.pre: list[str] | None = None

    def before(self, ss: Any) -> None:
        """Keep the state ahead of the write when no log is open. Writes nothing."""
        if self.worker is None or ss.entry.op_log is not None:
            return
        try:
            self.pre = _session_lines(ss)
        except MemNetError:
            pass  # unsaveable as it stands: a write that repairs it must still run

    def seed(self, ss: Any) -> None:
        """Start the log of a new session. A disk failure raises ``durable_failed``."""
        if self.worker is None:
            return
        try:
            ensure(ss, self.worker.io)
        except OSError as exc:
            raise _durable_error(exc) from exc
        except MemNetError:
            pass  # unsaveable: the first committed write starts the log

    def record(self, ss: Any) -> None:
        """Append the committed write. A failure is kept for :meth:`confirm`."""
        if self.worker is None:
            return
        try:
            self.rev = record(ss, self.worker.io, self.pre)
        except (OSError, MemNetError) as exc:
            self.error = _durable_error(exc)

    def confirm(self, ss: Any) -> MemNetError | None:
        """Wait for the live base to hold the write. Returns the error, or None."""
        if self.worker is None:
            return None
        try:
            self.worker.sync_session(ss.session_id, self.worker.current_seq())
        except MemNetError as exc:
            return exc
        return self.error

    def emit_rev(self) -> None:
        """``@STAT: rev|n`` on stderr: the revision this write made."""
        if self.rev is not None:
            import sys

            sys.stderr.write(f"@STAT: rev|{self.rev}\n")
