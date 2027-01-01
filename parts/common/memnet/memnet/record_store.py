"""Records: history that outlives a session (MN-REQ-21.1, 21.2).

``<state dir>/records/<sha256(record id)>/`` holds ``record.json`` (owner, the
bound session, flags) and the record's op log (``base.snap``, ``base.json``,
``ops.jsonl``), plus ``head.snap``, written when a session lets go of it. The log
is the truth; ``record.json`` is the binding and a recoverable copy.

A record is never set aside or re-seeded. Only a torn last log line is cut; any
other damage refuses ``record_corrupt``.

Lock order: the record lock first, then the session lock. A caller that already
holds a session lock (expiry, eviction) only try-locks the record.
"""

from __future__ import annotations

import errno
import hashlib
import json
import os
import re
import shutil
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from memnet import oplog, record_decl
from memnet.config import Caps
from memnet.exceptions import MemNetError
from memnet.record_decl import Declaration
from memnet.registry import get_entry, remove_entry

RECORDS_DIR = "records"
RECORD_NAME = "record.json"
HEAD_NAME = "head.snap"
PERMANENT_EXPIRES = "9999-12-31T00:00:00Z"
_NEW_PREFIX = ".new-"
_PAST_MAX = 1000
_ID_RE = re.compile(r"[!-~]{1,128}")
_VOLATILE = ("@SNAP:", "#@DECL", "#@RETIRED")

_locks: dict[str, threading.RLock] = {}
_locks_guard = threading.Lock()


@dataclass
class Record:
    """``record.json``. ``past`` names every session ever bound, for deletion."""

    record: str
    owner: str | None = None
    session: str | None = None
    permanent: bool = False
    stable_ids: bool = False
    unique: dict[str, list[str]] = field(default_factory=dict)
    deleted: bool = False
    past: list[str] = field(default_factory=list)
    v: int = 1

    def bind(self, session_id: str) -> None:
        self.session = session_id
        if session_id not in self.past:
            self.past = [*self.past, session_id][-_PAST_MAX:]


# --- layout -------------------------------------------------------------------------


def _state_dir() -> Path:
    from memnet.upgrade import state_dir

    return state_dir()


def records_root() -> Path:
    return _state_dir() / RECORDS_DIR


def _hash(record_id: str) -> str:
    return hashlib.sha256(record_id.encode("utf-8")).hexdigest()


def record_dir(record_id: str) -> Path:
    return records_root() / _hash(record_id)


def is_record_dir(path: Path) -> bool:
    return path.parent == records_root()


def validate_id(record_id: str) -> str:
    if not _ID_RE.fullmatch(record_id) or record_id.startswith("mn_"):
        raise MemNetError("invalid_field", "record")
    return record_id


def record_lock(record_id: str) -> threading.RLock:
    with _locks_guard:
        return _locks.setdefault(record_id, threading.RLock())


def _io() -> Any:
    from memnet.persist import PersistIO, active_worker

    worker = active_worker()
    return PersistIO() if worker is None else worker.io


def _durable(exc: OSError) -> MemNetError:
    return MemNetError("durable_failed", errno.errorcode.get(exc.errno or 0, "oserror"))


def _warn(code: str, detail: str = "") -> None:
    sys.stderr.write(f"@WRN: record|{code}{'|' + detail if detail else ''}\n")


# --- record.json --------------------------------------------------------------------


def _read_file(path: Path) -> Record:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        known = {key: data[key] for key in Record.__dataclass_fields__ if key in data}
        return Record(**known)
    except (OSError, ValueError, TypeError) as exc:
        raise MemNetError("record_corrupt", RECORD_NAME) from exc


def load(record_id: str) -> Record | None:
    """The record, or None when the id was never used."""
    directory = record_dir(record_id)
    if not directory.exists():
        return None
    rec = _read_file(directory / RECORD_NAME)
    if rec.record != record_id:
        raise MemNetError("record_corrupt", RECORD_NAME)
    return rec


def _write(io: Any, path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    io.write_file(tmp, data, "record")
    io.rename(tmp, path, "record")
    io.sync_dir(path.parent, "record")


def save(rec: Record, io: Any, directory: Path | None = None) -> None:
    directory = directory or record_dir(rec.record)
    data = json.dumps(asdict(rec), sort_keys=True, separators=(",", ":")) + "\n"
    _write(io, directory / RECORD_NAME, data.encode("utf-8"))


def _note_decl(rec: Record, decl: Declaration) -> None:
    rec.permanent = decl.permanent
    rec.stable_ids = decl.stable_ids
    rec.unique = {kind: list(props) for kind, props in decl.unique.items()}


# --- checks ---------------------------------------------------------------------------


def check_owner(rec: Record, owner: str | None) -> None:
    """A gateway-stamped caller must own the record. Direct engine access is trusted."""
    if owner is not None and rec.owner != owner:
        raise MemNetError("record_forbidden", "not owned by this product")


def require(record_id: str, owner: str | None) -> Record | None:
    """The record a caller may use; None when the id is free."""
    rec = load(record_id)
    if rec is None:
        return None
    check_owner(rec, owner)
    if rec.deleted:
        raise MemNetError("record_deleted", "deleted by the operator")
    return rec


def head_log(record_id: str) -> Any:
    """The strict replay of a record's log."""
    log = oplog._read_log(record_dir(record_id))
    if log is None:
        raise MemNetError("record_corrupt", "base")
    return log


def head_entry(log: Any, caps: Caps) -> Any:
    """The head state as a detached entry: its ACL, declaration and rows."""
    from memnet.snapshot import materialise_snapshot_text

    return materialise_snapshot_text("\n".join(log.head.lines), caps=caps)


def check_access(acl: Any, caller: str | None, permissions: tuple[str, ...]) -> None:
    from memnet.acl import check_permission

    for permission in permissions:
        check_permission(
            acl,
            caller=caller or os.environ.get("MEMNET_CALLER"),
            permission=permission,  # type: ignore[arg-type]
            agent=os.environ.get("MEMNET_AGENT"),
        )


def bound_entry(rec: Record) -> Any:
    """The live session attached to this record, or None."""
    if rec.session is None:
        return None
    entry = get_entry(rec.session)
    return entry if entry is not None and entry.decl.record == rec.record else None


def set_permanent(entry: Any) -> None:
    entry.meta.expires_at = PERMANENT_EXPIRES


# --- detach -----------------------------------------------------------------------


def detach(entry: Any) -> None:
    """Let go of the record. The caller holds the session lock and drops the entry next.

    In order: the log holds the state, ``head.snap`` is written, ``record.json``
    forgets the session. A failure raises and the session stays bound.
    """
    from memnet.session import SessionStore

    sid = entry.meta.session_id
    rec = load(entry.decl.record)
    if rec is None or rec.deleted or rec.session != sid:
        return
    ss = SessionStore(sid, entry.store.caps)
    lines = oplog._session_lines(ss)
    io = _io()
    path = record_dir(rec.record)
    try:
        head = head_log(rec.record).head
        if not oplog.same_body(lines, head.lines):
            head = oplog._append(path, head, lines, io, oplog._RECOVER, ss)
        entry.op_log = head
        _write(io, path / HEAD_NAME, "\n".join(lines).encode("utf-8"))
        rec.session = None
        _note_decl(rec, entry.decl)
        save(rec, io)
    except OSError as exc:
        raise _durable(exc) from exc


def drop_live(session_id: str) -> None:
    """Remove a detached session's live dir. Call with no session lock held."""
    from memnet.persist import active_worker

    worker = active_worker()
    if worker is None:
        return
    try:
        worker.sync_removal(session_id)
    except MemNetError as exc:
        _warn(exc.code, "live")  # the next persist pass retries


def release(record_id: str, session_id: str) -> bool:
    """Detach and drop one live session (close, takeover). False when it is already gone."""
    from memnet.session import SessionStore

    with record_lock(record_id):
        entry = get_entry(session_id)
        if entry is None:
            return False
        with SessionStore(session_id, entry.store.caps).lock(exclusive=True):
            detach(entry)
            remove_entry(session_id)
    drop_live(session_id)
    return True


# --- create and attach ----------------------------------------------------------------


def create(ss: Any, rec: Record, meta: Any) -> int:
    """Make a new record from a registered session whose declaration names it.

    Built beside the final name and renamed, so a half-made record never shows.
    """
    io = _io()
    root = records_root()
    tmp = root / f"{_NEW_PREFIX}{_hash(rec.record)}"
    try:
        with ss.lock(exclusive=True):
            lines = oplog._session_lines(ss)
            io.mkdir(root)
            shutil.rmtree(tmp, ignore_errors=True)
            head = oplog._seed(tmp, lines, io, meta)
            rec.bind(ss.session_id)
            _note_decl(rec, ss.decl)
            save(rec, io, tmp)
            io.rename(tmp, record_dir(rec.record), "record")
            io.sync_dir(root, "record")
            ss.entry.op_log = head
    except OSError as exc:
        shutil.rmtree(tmp, ignore_errors=True)
        raise _durable(exc) from exc
    return head.rev


def _confirm(ss: Any) -> None:
    """Wait for the live base of a new session."""
    from memnet.persist import active_worker

    worker = active_worker()
    if worker is not None:
        worker.sync_session(ss.session_id, worker.current_seq())


def open_record(
    record_id: str,
    *,
    new_session: Callable[[], Any],
    caps: Caps,
    ttl: int | None,
    product: str | None,
    meta: Any,
    declare: Callable[[Any], bool],
    declares: bool,
    permanent: bool,
    takeover: bool,
    owner: str | None,
    caller: str | None,
    has_map: bool,
) -> tuple[Any, int | None]:
    """``session open --record``: create the record, or attach a new session at its head.

    ``new_session`` opens a session from the caller's map; ``declare`` adds the
    caller's declaration to a session under its lock. Returns the session and rev.
    """
    from memnet.session import purge_expired

    record_decl.require_persist()
    validate_id(record_id)
    purge_expired(caps)  # an overdue session no longer holds its record
    with record_lock(record_id):
        rec = require(record_id, owner)
        if rec is None:
            return _create_new(record_id, new_session, meta, declare, permanent, owner)
        log = head_log(record_id)
        view = head_entry(log, caps)
        live = bound_entry(rec)
        writes = takeover or permanent or declares
        needed = ("pin_map", "mutate") if writes else ("pin_map",)
        check_access(view.acl, caller, needed)
        if live is not None:
            if not takeover:
                raise MemNetError("record_busy", "a session holds this record")
            release(record_id, live.meta.session_id)
            log = head_log(record_id)
        ss = _attach(rec, log, caps=caps, ttl=ttl, product=product)
        try:
            with ss.lock(exclusive=True):
                changed = declare(ss)
                if permanent and not ss.decl.permanent:
                    decl = ss.decl.copy()
                    decl.permanent = True
                    ss.decl = decl
                    changed = True
                if ss.decl.permanent:
                    set_permanent(ss.entry)
                if changed:
                    ss.mark_written()
                    oplog.record(ss, _io(), meta=meta)
                rec = load(record_id)
                rec.bind(ss.session_id)
                _note_decl(rec, ss.decl)
                save(rec, _io())
            _confirm(ss)
        except (OSError, MemNetError) as exc:
            _undo_attach(record_id, ss.session_id)
            raise (_durable(exc) if isinstance(exc, OSError) else exc) from exc
        if has_map:
            from memnet.output import emit_wrn

            emit_wrn("record_map_ignored", "the record head wins", force=True)
        return ss, oplog.current_rev(ss)


def _create_new(
    record_id: str,
    new_session: Callable[[], Any],
    meta: Any,
    declare: Callable[[Any], bool],
    permanent: bool,
    owner: str | None,
) -> tuple[Any, int]:
    ss = new_session()
    try:
        with ss.lock(exclusive=True):
            declare(ss)
            decl = ss.decl.copy()
            decl.record = record_id
            decl.permanent = permanent
            ss.decl = decl
            if permanent:
                set_permanent(ss.entry)
        rev = create(ss, Record(record_id, owner=owner), meta)
        _confirm(ss)
    except BaseException:
        _undo_attach(record_id, ss.session_id)
        raise
    return ss, rev


def _undo_attach(record_id: str, session_id: str) -> None:
    """A failed open leaves no session behind; the record stays, detached."""
    remove_entry(session_id)
    try:
        rec = load(record_id)
        if rec is not None and rec.session == session_id:
            rec.session = None
            save(rec, _io())
    except (OSError, MemNetError) as exc:
        _warn(getattr(exc, "code", type(exc).__name__), "unbind")


def _attach(rec: Record, log: Any, *, caps: Caps, ttl: int | None, product: str | None) -> Any:
    from memnet.admin_usage import validate_product_label
    from memnet.session import default_ttl_minutes
    from memnet.snapshot import load_snapshot_text
    from memnet.upgrade import refuse_new_session

    refuse_new_session()
    label = validate_product_label(product)

    def admit(entry: Any) -> None:
        entry.decl.record = rec.record
        entry.decl.permanent = rec.permanent
        entry.meta.product = label
        entry.op_log = log.head
        if rec.permanent:
            set_permanent(entry)

    return load_snapshot_text(
        "\n".join(log.head.lines),
        caps=caps,
        ttl_minutes=default_ttl_minutes() if ttl is None else ttl,
        admit=admit,
    )


# --- session load --record ------------------------------------------------------------


def load_into(
    record_id: str,
    path: Path,
    *,
    caps: Caps,
    ttl: int | None,
    meta: Any,
    revive: list[str] | None,
    owner: str | None,
    caller: str | None,
    warnings: list[str],
) -> tuple[Any, int]:
    """``session load --file F --record``: F becomes one revision of kind ``load``.

    The record's ACL, declaration and retired ids win over F's header.
    """
    from memnet.session import purge_expired
    from memnet.snapshot import load_snapshot

    record_decl.require_persist()
    validate_id(record_id)
    purge_expired(caps)
    with record_lock(record_id):
        rec = require(record_id, owner)
        log = view = None
        if rec is not None:
            log = head_log(record_id)
            view = head_entry(log, caps)
            check_access(view.acl, caller, ("pin_map", "mutate"))
            if bound_entry(rec) is not None:
                raise MemNetError("record_busy", "a session holds this record")

        def admit(entry: Any) -> None:
            loaded = entry.decl.copy()  # the file's record binding is already dropped
            if view is None:
                decl, found = record_decl.check_loaded(loaded, entry.store, None, revive)
            else:
                old_live = record_decl.live_items(view.store)
                merged = view.decl.merged(loaded)
                decl, found = record_decl.check_loaded(merged, entry.store, old_live, revive)
                twice = record_decl.duplicates(entry.store, decl.unique)
                if twice:
                    raise MemNetError("unique_violation", twice[0])
                entry.acl = view.acl
                entry.meta.acl_enabled = bool(view.acl and view.acl.enabled)
                entry.op_log = log.head
            warnings.extend(found)
            decl.record = record_id
            entry.decl = decl
            if decl.permanent:
                set_permanent(entry)

        ss = load_snapshot(path, caps=caps, ttl_minutes=ttl, keep_id=False, admit=admit)
        try:
            if rec is None:
                rev = create(ss, Record(record_id, owner=owner), meta)
            else:
                with ss.lock(exclusive=True):
                    io = _io()
                    lines = oplog._session_lines(ss)
                    head = oplog._append(record_dir(record_id), log.head, lines, io, meta, ss)
                    ss.entry.op_log = head
                    rec.bind(ss.session_id)
                    _note_decl(rec, ss.decl)
                    save(rec, io)
                    rev = head.rev
            _confirm(ss)
        except (OSError, MemNetError) as exc:
            _undo_attach(record_id, ss.session_id)
            raise (_durable(exc) if isinstance(exc, OSError) else exc) from exc
        return ss, rev


# --- session declare --record (migration) ---------------------------------------------


def claim_check(record_id: str, owner: str | None) -> None:
    """``declare --record`` takes a free id only."""
    validate_id(record_id)
    if require(record_id, owner) is not None:
        raise MemNetError("record_exists", "the record id is already in use")


def migrate(ss: Any, record_id: str, owner: str | None) -> None:
    """Rename the session's log dir to the record's. Under the record and session locks.

    ``ss.decl`` already names the record; the log must exist.
    """
    io = _io()
    source = oplog.oplog_root() / ss.session_id
    root = records_root()
    rec = Record(record_id, owner=owner)
    rec.bind(ss.session_id)
    _note_decl(rec, ss.decl)
    try:
        io.mkdir(root)
        save(rec, io, source)
        io.rename(source, record_dir(record_id), "record")
        io.sync_dir(root, "record")
        io.sync_dir(source.parent, "record")
    except OSError as exc:
        if source.is_dir():
            (source / RECORD_NAME).unlink(missing_ok=True)
        raise _durable(exc) from exc


def update(ss: Any) -> None:
    """Copy the session's declaration into ``record.json``."""
    rec = load(ss.decl.record)
    if rec is None or rec.session != ss.session_id:
        return
    _note_decl(rec, ss.decl)
    try:
        save(rec, _io())
    except OSError as exc:
        raise _durable(exc) from exc


# --- serve start ----------------------------------------------------------------------


def bind_all(io: Any) -> None:
    """Before sessions are reconciled: finish half-done steps and bind records.

    ``record.json`` names the session even when an older release dropped
    ``#@DECL``. A named session that no longer exists leaves the record detached.
    """
    _finish_migrations(io)
    root = records_root()
    if not root.is_dir():
        return
    for item in sorted(root.iterdir()):
        if item.name.startswith(_NEW_PREFIX):
            shutil.rmtree(item, ignore_errors=True)
            continue
        try:
            _bind_one(_read_file(item / RECORD_NAME), io)
        except (OSError, MemNetError) as exc:
            _warn(getattr(exc, "code", type(exc).__name__), item.name)


def _finish_migrations(io: Any) -> None:
    source_root = oplog.oplog_root()
    if not source_root.is_dir():
        return
    for item in sorted(source_root.iterdir()):
        if not (item / RECORD_NAME).is_file():
            continue
        try:
            rec = _read_file(item / RECORD_NAME)
            target = record_dir(rec.record)
            if target.exists():
                continue
            io.mkdir(records_root())
            io.rename(item, target, "record")
            io.sync_dir(records_root(), "record")
        except (OSError, MemNetError) as exc:
            _warn(getattr(exc, "code", type(exc).__name__), item.name)


def _bind_one(rec: Record, io: Any) -> None:
    from memnet.persist import set_aside

    if rec.deleted:
        _erase(rec, io)  # finishes a delete that stopped half way
        return
    if rec.session is None:
        return
    entry = get_entry(rec.session)
    if entry is None:
        log = head_log(rec.record)
        _write(io, record_dir(rec.record) / HEAD_NAME, "\n".join(log.head.lines).encode("utf-8"))
        rec.session = None
        save(rec, io)
        return
    entry.decl.record = rec.record
    stray = oplog.oplog_root() / rec.session
    if stray.is_dir():
        set_aside(stray, "stale", io)


def _stable_body(lines: list[str]) -> list[str]:
    return [line for line in lines if not line.startswith(_VOLATILE)]


def recover(entry: Any, io: Any) -> None:
    """Reconcile a restored session with its record. The record head wins.

    A session the record does not name, or whose record cannot be read, is not
    served. A state that differs from the head is kept as ``unmerged-<time>.snap``.
    """
    sid, record_id = entry.meta.session_id, entry.decl.record
    try:
        rec = load(record_id)
        if rec is None or rec.deleted or rec.session != sid:
            remove_entry(sid)
            _warn("session_unbound")
            return
        log = head_log(record_id)
        decl = record_decl.parse_header(log.head.lines)
    except MemNetError as exc:
        remove_entry(sid)
        _warn(exc.code)
        return
    from memnet.session import SessionStore

    ss = SessionStore(sid, entry.store.caps)
    with ss.lock(exclusive=True):
        lines = oplog._session_lines(ss)
    if decl.record is None:  # stopped between the rename and the declare revision
        decl = entry.decl.copy()
    decl.record = record_id
    if _stable_body(lines) != _stable_body(log.head.lines):
        stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
        kept = record_dir(record_id) / f"unmerged-{stamp}.snap"
        try:
            _write(io, kept, "\n".join(lines).encode("utf-8"))
        except OSError:
            # Never serve a state the record does not hold.
            remove_entry(sid)
            _warn("unmerged_unsaved")
            return
        _warn("unmerged", str(kept))
        entry = oplog._replace_with(sid, log.head.lines)
    entry.decl = decl
    entry.op_log = log.head
    if decl.permanent:
        set_permanent(entry)


# --- operator delete ------------------------------------------------------------------


def _erase(rec: Record, io: Any) -> None:
    """Remove everything of a deleted record but its tombstone."""
    from memnet.persist import _SET_ASIDE_RE, active_worker, sid_dir_name

    directory = record_dir(rec.record)
    for item in sorted(directory.iterdir()):
        if item.name == RECORD_NAME:
            continue
        if item.is_dir() and not item.is_symlink():
            shutil.rmtree(item)
        else:
            item.unlink(missing_ok=True)
    worker = active_worker()
    live_root = _state_dir() / "live" if worker is None else worker.config.live_dir
    names = {name for name in rec.past if sid_dir_name(name) is not None}
    for root in (live_root, oplog.oplog_root()):
        if not root.is_dir():
            continue
        for item in sorted(root.iterdir()):
            if _SET_ASIDE_RE.sub("", item.name) in names and item.is_dir():
                shutil.rmtree(item)
    io.sync_dir(directory, "record")
    if rec.past:
        rec.past = []
        save(rec, io)


def delete(record_id: str, *, force_detach: bool, dry_run: bool) -> dict[str, Any]:
    """``admin record-delete``. The tombstone is written first, then the data goes."""
    from memnet.session import SessionStore

    validate_id(record_id)
    with record_lock(record_id):
        rec = load(record_id)
        if rec is None:
            raise MemNetError("record_not_found", "unknown record")
        if rec.deleted:
            raise MemNetError("record_deleted", "deleted by the operator")
        live = bound_entry(rec)
        if live is not None and not force_detach:
            raise MemNetError("record_busy", "a session holds this record", example="--detach")
        directory = record_dir(record_id)
        try:
            log = oplog._read_log(directory)
            revisions = 0 if log is None else log.head.rev + 1
        except MemNetError:
            revisions = -1  # damaged: still deletable
        size = sum(f.stat().st_size for f in directory.rglob("*") if f.is_file())
        info = {"record": record_id, "revisions": revisions, "bytes": size}
        if dry_run:
            return info
        sid = None if live is None else live.meta.session_id
        io = _io()
        try:
            tombstone = Record(record_id, owner=rec.owner, deleted=True, past=rec.past)
            if sid is None:
                save(tombstone, io)
            else:
                with SessionStore(sid, live.store.caps).lock(exclusive=True):
                    save(tombstone, io)
                    remove_entry(sid)
                drop_live(sid)
            _erase(tombstone, io)
        except OSError as exc:
            raise _durable(exc) from exc
        return info


# --- checkpoint -----------------------------------------------------------------------


def checkpoint_records() -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Write each attached record's ``head.snap``; list every record that is not deleted.

    Returns the manifest rows and the records that could not be read or written.
    """
    from memnet.session import SessionStore

    rows: list[dict[str, Any]] = []
    failed: list[dict[str, str]] = []
    root = records_root()
    for item in sorted(root.iterdir()) if root.is_dir() else []:
        if item.name.startswith(".") or not item.is_dir():
            continue
        try:
            found = _read_file(item / RECORD_NAME)
            if found.deleted:
                continue
            with record_lock(found.record):
                rec = load(found.record)
                if rec is None or rec.deleted:
                    continue
                entry = bound_entry(rec)
                if entry is not None:
                    ss = SessionStore(rec.session, entry.store.caps)
                    with ss.lock(exclusive=True):
                        text = "\n".join(oplog._session_lines(ss))
                        _write(_io(), record_dir(rec.record) / HEAD_NAME, text.encode("utf-8"))
                rows.append({"record": rec.record, "rev": head_log(rec.record).head.rev})
        except (OSError, MemNetError) as exc:
            code = exc.code if isinstance(exc, MemNetError) else "snapshot_io_error"
            failed.append({"session_id": "-", "code": code, "detail": f"record {item.name}"})
    return rows, failed


def verify_session_row(root: Path, text: str, rev: int) -> list[str] | None:
    """A record session's snapshot names its record: that log's lines at ``rev``."""
    record_id = record_decl.parse_header(text.split("\n")).record
    return None if record_id is None else oplog.verify_log(_hash(record_id), root, rev)


def verify_records(root: Path, listed: list[dict[str, Any]]) -> None:
    """Replay every record under ``root``; every listed, undeleted record must be there."""
    seen: set[str] = set()
    for row in listed:
        record_id, rev = str(row["record"]), int(row["rev"])
        name = _hash(record_id)
        seen.add(name)
        directory = root / name
        if (directory / RECORD_NAME).is_file() and _read_file(directory / RECORD_NAME).deleted:
            continue
        try:
            found = oplog.verify_log(name, root, rev)
        except MemNetError as exc:
            raise MemNetError("record_corrupt", exc.message) from exc
        if found is None:
            raise MemNetError("record_corrupt", "log_missing")
    if not root.is_dir():
        return
    for directory in sorted(root.iterdir()):
        if not directory.is_dir() or directory.name in seen or directory.name.startswith("."):
            continue
        if _read_file(directory / RECORD_NAME).deleted:
            continue
        if oplog.verify_log(directory.name, root) is None:
            raise MemNetError("record_corrupt", "log_missing")
