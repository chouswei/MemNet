"""Session lifecycle — in-memory registry only."""

from __future__ import annotations

import itertools
import os
import re
import secrets
import stat
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import NoReturn

try:  # POSIX advisory locks pin a snapshot across processes (#326).
    import fcntl
except ImportError:  # pragma: no cover - Windows: the in-process pin only
    fcntl = None  # type: ignore[assignment]

from memnet.acl import SessionAcl, WorkerWriteScope, acl_globally_enabled, parse_write_scope
from memnet.atomic_file import remove_orphan_tmps
from memnet.config import (
    Caps,
    default_ttl_minutes,
    effective_max_rows,
    examples_dir,
    expire_snapshot_dir,
    expire_store_node,
    expire_store_remote,
    normalize_relation,
    raise_enabled,
    reload_expired_on_use,
    save_on_expire,
)
from memnet.exceptions import MemNetError
from memnet.mem_store import MemStore
from memnet.models import SessionMeta
from memnet.output import emit_wrn
from memnet.record_decl import Declaration
from memnet.registry import (
    LoadCounters,
    SessionEntry,
    clear_all,
    count,
    count_expire_snapshot_failed,
    get_entry,
    list_entries,
    list_expired_ids,
    register,
    remove_entry,
)
from memnet.tag_map import TagMap, load_map_from_file, load_map_from_lines

_now_override: datetime | None = None
# Session id is a capability secret. Filename stem only; no path separators.
_EXPIRE_SID_SAFE = re.compile(r"^[A-Za-z0-9_.-]+$")
# MN-REQ-05.5 cap state. _cap_lock covers the count, the victim pick and the slot claim.
# _pending_slots counts opens that hold a claimed slot and are not yet registered. A
# victim stays in the registry until it is dropped, so its picking open holds a pending slot.
_cap_lock = threading.Lock()
_pending_slots = 0
_evicted_total = 0
_last_evicted_product: str | None = None
_touch_seq_counter = itertools.count(1)
_touch_seq_lock = threading.Lock()


def set_now_override(dt: datetime | None) -> None:
    global _now_override
    _now_override = dt


def utc_now() -> datetime:
    return _now_override or datetime.now(UTC)


def iso_timestamp(dt: datetime | None = None) -> str:
    when = dt or utc_now()
    return when.isoformat().replace("+00:00", "Z")


def _seed_relations() -> list[str]:
    seed_file = examples_dir() / "relations.seed.txt"
    if not seed_file.exists():
        return ["seeks_help", "binds", "produces", "links"]
    lines = []
    for line in seed_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            lines.append(normalize_relation(line))
    return lines


class SessionStore:
    # True when this handle came from a snapshot load (MN-REQ-05.5 reopen).
    restored: bool = False

    def __init__(self, session_id: str, caps: Caps | None = None) -> None:
        self.session_id = session_id
        self.caps = caps or Caps()
        entry = get_entry(session_id)
        if entry is None:
            raise MemNetError("session_not_found", "unknown session", exit_code=2)
        self._entry = entry

    @classmethod
    def for_entry(cls, entry: SessionEntry, caps: Caps | None = None) -> SessionStore:
        """A handle on ``entry`` without the registry lookup (an entry not yet registered)."""
        ss = cls.__new__(cls)
        ss.session_id = entry.meta.session_id
        ss.caps = caps or entry.store.caps
        ss._entry = entry
        return ss

    @property
    def entry(self) -> SessionEntry:
        return self._entry

    @property
    def meta(self) -> SessionMeta:
        return self._entry.meta

    @property
    def tag_map(self) -> TagMap:
        return self._entry.tag_map

    @property
    def relations(self) -> set[str]:
        return self._entry.relations

    @relations.setter
    def relations(self, value: set[str]) -> None:
        self._entry.relations = value

    @property
    def store(self) -> MemStore:
        return self._entry.store

    @property
    def decl(self) -> Declaration:
        return self._entry.decl

    @decl.setter
    def decl(self, value: Declaration) -> None:
        self._entry.decl = value

    @property
    def acl(self) -> SessionAcl:
        if self._entry.acl is None:
            self._entry.acl = SessionAcl()
        return self._entry.acl

    def touch(self) -> None:
        """Record a touch: last activity time and a fresh touch_seq (MN-REQ-05.5)."""
        self.meta.modified_at = iso_timestamp()
        self._entry.touch_seq = _next_touch_seq()

    def mark_written(self) -> None:
        self.meta.has_writes = True
        self.touch()
        publish_load_counters(self)

    @contextmanager
    def lock(self, exclusive: bool) -> Iterator[None]:
        entry = self._entry
        with entry.lock:
            # The handle was read before this wait. An eviction drops its victim while
            # holding the victim lock, so the entry may be gone now: refuse, never write.
            # A detached as-of view (MN-REQ-20.3) is never in the registry.
            if not entry.detached and (get_entry(self.session_id) is not entry or entry.evicting):
                raise_session_miss(self.session_id, self.caps)
            entry.lock_depth += 1
            try:
                yield
            finally:
                entry.lock_depth -= 1
                if not entry.lock_depth and not entry.detached:
                    # Outermost release, still under the lock: publish the counts the
                    # load report reads without it (MN-REQ-06.23). Cheap when unchanged.
                    publish_load_counters(self)

    def mark_saved(self) -> None:
        """A successful save clears the unsaveable-held mark (MN-REQ-05.5 R3)."""
        self._entry.evict_unsaveable = False

    def drop_if_overdue_locked(self) -> bool:
        """Drop this session after an expired save, under its lock. True when dropped.

        The caller holds the lock and wrote the snapshot in that same hold, so no write
        can land between the save and the drop. Same entry and still overdue, so a TTL
        renewed since the scan is kept.
        """
        if get_entry(self.session_id) is not self._entry or not _session_is_expired(self._entry):
            return False
        if self._entry.decl.record:
            return _detach_and_remove(self._entry)
        return remove_entry(self.session_id)

    def enable_acl(self) -> None:
        self.acl.enable()
        self.meta.acl_enabled = True

    def grant_caller(
        self,
        caller: str,
        *,
        can_pin_map: bool = True,
        can_mutate: bool = True,
        write_scope: WorkerWriteScope | str | None = None,
    ) -> None:
        scope = parse_write_scope(write_scope) if isinstance(write_scope, str) else write_scope
        self.acl.grant(
            caller,
            can_pin_map=can_pin_map,
            can_mutate=can_mutate,
            write_scope=scope,
        )
        self.meta.acl_enabled = True

    def set_bind(self, mission_id: str, lease: str) -> None:
        self.acl.set_bind(mission_id, lease)
        self.meta.acl_enabled = True


def _session_is_expired(entry: SessionEntry) -> bool:
    expires = datetime.fromisoformat(entry.meta.expires_at.replace("Z", "+00:00"))
    return expires < utc_now()


def expire_snap_filename(session_id: str) -> str | None:
    """Return ``{sid}.snap`` when *session_id* is a safe filename stem.

    MUST NOT echo the sid. Reject path separators / ``..``.
    """
    if not session_id or not _EXPIRE_SID_SAFE.fullmatch(session_id):
        return None
    if session_id != Path(session_id).name or ".." in session_id:
        return None
    return f"{session_id}.snap"


def expire_snap_path(session_id: str, caps: Caps | None = None) -> Path | None:
    """Expire-dir path for a known sid, or None if dir unset / sid unsafe."""
    name = expire_snap_filename(session_id)
    if name is None:
        return None
    dest_dir = getattr(caps, "expire_snapshot_dir", None) if caps is not None else None
    dest_dir = dest_dir if dest_dir is not None else expire_snapshot_dir()
    if dest_dir is None:
        return None
    return dest_dir / name


def store_remote(caps: Caps | None = None) -> tuple[str, int] | None:
    """The store node's serve when this node is not the store node (MN-REQ-06.27.1)."""
    found = getattr(caps, "expire_store_remote", None) if caps is not None else None
    return found if found is not None else expire_store_remote()


def expire_snap_exists(session_id: str, caps: Caps | None = None) -> bool:
    remote = store_remote(caps)
    if remote is not None:
        if expire_snap_filename(session_id) is None:
            return False
        from memnet.expire_store import remote_exists

        return remote_exists(remote, session_id)  # a store that is down raises, loudly
    path = expire_snap_path(session_id, caps)
    return bool(path is not None and path.is_file())


def recall_expired_from_store(
    session_id: str, caps: Caps, *, ttl_minutes: int | None = None
) -> SessionStore:
    """Recall an expired session from the shared store; the loading node owns it (06.27.2).

    The store hands the copy over once (claim), so two nodes never recall one session.
    A snapshot that fails to load (bad or missing ACL line) goes back to the store. After
    the load the store copy is removed; if that fails the load is undone, so the session
    is never both live and expired. A store that is down raises ``expire_store_unreachable``.
    """
    from memnet.expire_store import remote_claim, remote_commit
    from memnet.snapshot import load_snapshot_text

    remote = store_remote(caps)
    if remote is None or expire_snap_filename(session_id) is None:
        raise MemNetError("session_not_found", "unknown session", exit_code=2)
    text = remote_claim(remote, session_id)
    try:
        loaded = load_snapshot_text(text, caps=caps, ttl_minutes=ttl_minutes, keep_id=True)
    except BaseException:
        _release_quietly(remote, session_id)
        raise
    try:
        remote_commit(remote, session_id)
    except MemNetError:
        remove_entry(loaded.session_id)
        _release_quietly(remote, session_id)
        raise
    emit_wrn("session_recalled", "shared_store")
    return loaded


def _release_quietly(remote: tuple[str, int], session_id: str) -> None:
    from memnet.expire_store import remote_release

    try:
        remote_release(remote, session_id)
    except MemNetError:
        pass  # the copy stays as {sid}.snap.claim on the store node


def drop_store_copy_after_local_load(path: Path) -> None:
    """On the store node, a recall removes the store copy after the load (06.27.2)."""
    if not expire_store_node():
        return
    try:
        path.unlink(missing_ok=True)
    except OSError as exc:
        emit_wrn("expire_snap_remove_failed", type(exc).__name__)
    remove_orphan_tmps(path)


def raise_session_miss(
    session_id: str,
    caps: Caps | None = None,
    *,
    saw_expire: bool = False,
) -> NoReturn:
    """Honest miss for a sid the caller already passed. MUST NOT echo the sid.

    ``session_expired|snap_available`` / ``session_expired|snap_missing`` /
    ``session_not_found|unknown session``.
    """
    if expire_snap_exists(session_id, caps):
        raise MemNetError("session_expired", "snap_available", exit_code=2)
    if saw_expire:
        raise MemNetError("session_expired", "snap_missing", exit_code=2)
    raise MemNetError("session_not_found", "unknown session", exit_code=2)


def resolve_expire_load_path(session_id: str, caps: Caps | None = None) -> Path:
    """Resolve ``MEMNET_EXPIRE_SNAPSHOT_DIR/{sid}.snap`` for load-by-sid.

    File present → path. Save-on-expire armed + dir set + no file →
    ``snapshot_not_found|expire_snap``. Else ``session_expired|snap_missing``.
    MUST NOT echo the sid or dump the directory.
    """
    caps = caps or Caps()
    if expire_snap_filename(session_id) is None:
        raise MemNetError("session_not_found", "unknown session", exit_code=2)
    path = expire_snap_path(session_id, caps)
    if path is not None and path.is_file():
        return path
    enabled = bool(getattr(caps, "save_on_expire", False))
    dest = getattr(caps, "expire_snapshot_dir", None)
    dest = dest if dest is not None else expire_snapshot_dir()
    if enabled and dest is not None:
        raise MemNetError("snapshot_not_found", "expire_snap", exit_code=2)
    raise MemNetError("session_expired", "snap_missing", exit_code=2)


# --- expire-snapshot folder bound (issue #322) -------------------------------------

_pin_lock = threading.Lock()
_pinned: dict[str, int] = {}  # snapshot file name -> loads in progress
_prune_lock = threading.Lock()


def _lock_shared(path: Path) -> int | None:
    """Open *path* and hold a shared ``flock`` on it: the cross-process pin (#326).

    A prune in any process takes an exclusive lock, without waiting, before it
    deletes a snapshot, so it skips a file that a load anywhere holds. Returns the
    open descriptor, or None when there is nothing to lock (no ``fcntl``, no file).
    Retries when a prune deleted or replaced the file between our open and our
    lock, so the lock is on the file that *path* names.
    """
    if fcntl is None:
        return None
    for _ in range(3):
        try:
            fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        except OSError:
            return None
        try:
            fcntl.flock(fd, fcntl.LOCK_SH)
            held = os.fstat(fd)
            now = os.stat(path, follow_symlinks=False)
        except OSError:
            os.close(fd)
            continue
        if (held.st_dev, held.st_ino) == (now.st_dev, now.st_ino):
            return fd
        os.close(fd)
    emit_wrn("expire_snap_lock_gave_up", "3 tries")
    return None


@contextmanager
def pin_expire_snap(path: Path | None) -> Iterator[None]:
    """Keep *path* out of every prune while a load of it runs (reload, load by sid).

    In this process the pin is a count by file name. Across processes (#326) it is
    a shared ``flock`` on the file, so a separate ``memnet session load --session``
    is safe from a serve's prune, and the other way round. The lock is advisory and
    POSIX only; on Windows only the in-process pin applies.
    """
    if path is None:
        yield
        return
    name = path.name
    fd = None
    counted = False
    try:
        with _pin_lock:
            _pinned[name] = _pinned.get(name, 0) + 1
            counted = True
        fd = _lock_shared(path)
        yield
    finally:
        if fd is not None:
            os.close(fd)  # closing the descriptor releases the lock
        if counted:
            with _pin_lock:
                left = _pinned.get(name, 1) - 1
                if left:
                    _pinned[name] = left
                else:
                    _pinned.pop(name, None)


def _locked_by_a_load(path: Path, listed: os.stat_result) -> tuple[bool, int | None]:
    """Try an exclusive lock on *path* before deleting it (#326).

    Returns ``(pinned, fd)``. ``pinned`` is True when a load in some process holds
    the file, or when *path* is no longer the file that was listed (a newer save
    replaced it), so the prune must skip it. ``fd`` holds the lock until closed.
    """
    if fcntl is None:
        return False, None
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    except OSError:
        return False, None  # gone, or cannot be opened to lock: go on as before #326
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        return True, None
    try:
        held = os.fstat(fd)
    except OSError:
        os.close(fd)
        return False, None
    if (held.st_dev, held.st_ino) != (listed.st_dev, listed.st_ino):
        os.close(fd)
        return True, None
    return False, fd


def _snap_files(dest_dir: Path) -> list[tuple[float, str, int, os.stat_result]]:
    """``(mtime, name, size, stat)`` of every ``{sid}.snap`` the engine could have written.

    Only regular files: a symlink, a directory or any other entry with a ``.snap``
    name is neither counted nor deleted, and nor is a name the engine never writes.
    """
    out: list[tuple[float, str, int, os.stat_result]] = []
    try:
        names = os.listdir(dest_dir)
    except OSError:
        return out
    for name in names:
        if not name.endswith(".snap") or expire_snap_filename(name[: -len(".snap")]) != name:
            continue
        try:
            st = os.stat(dest_dir / name, follow_symlinks=False)
        except OSError:
            continue
        if not stat.S_ISREG(st.st_mode):
            continue
        out.append((st.st_mtime, name, st.st_size, st))
    return out


def prune_expire_snaps(dest_dir: Path, keep: Path, caps: Caps | None = None) -> int:
    """Delete the oldest snapshots (by mtime) until the folder is within its bound.

    Issue #322. Runs after each expire-save and evict-save. ``keep`` (the file just
    written) and any snapshot a load is reading are never deleted, so the folder can
    stay over the bound when nothing else may go. Only ``{sid}.snap`` files are
    counted or deleted. A load in another process pins its file too (#326): the
    prune skips a file it cannot lock exclusively. Returns how many were deleted. Warns
    ``expire_snap_pruned|{n} files {bytes} bytes``; names no session and no path.
    """
    caps = caps or Caps()
    max_files = int(getattr(caps, "expire_snapshot_max_files", 0) or 0)
    max_bytes = int(getattr(caps, "expire_snapshot_max_bytes", 0) or 0)
    if max_files <= 0 and max_bytes <= 0:
        return 0
    removed = 0
    freed = 0
    with _prune_lock:
        files = sorted(_snap_files(dest_dir), key=lambda f: (f[0], f[1]))
        count_now = len(files)
        bytes_now = sum(f[2] for f in files)
        for _, name, size, listed in files:
            over_files = max_files > 0 and count_now > max_files
            over_bytes = max_bytes > 0 and bytes_now > max_bytes
            if not (over_files or over_bytes):
                break
            if name == keep.name:
                continue
            with _pin_lock:
                if name in _pinned:
                    continue
                pinned, fd = _locked_by_a_load(dest_dir / name, listed)
                if pinned:
                    continue
                try:
                    (dest_dir / name).unlink()
                except FileNotFoundError:
                    pass
                except OSError as exc:
                    emit_wrn("expire_snap_prune_failed", type(exc).__name__)
                    break
                else:
                    removed += 1
                    freed += size
                finally:
                    if fd is not None:
                        os.close(fd)
            count_now -= 1
            bytes_now -= size
    if removed:
        emit_wrn("expire_snap_pruned", f"{removed} files {freed} bytes")
    return removed


_reload_lock = threading.Lock()


def reload_expired_enabled(caps: Caps | None = None) -> bool:
    if caps is not None:
        return bool(getattr(caps, "reload_expired", False))
    return reload_expired_on_use()


def reload_expired_session(session_id: str, caps: Caps | None = None) -> SessionEntry | None:
    """Load an expired id's expire snapshot under the same id (``MEMNET_RELOAD_EXPIRED``).

    Issue #314: a use of an expired id brings it back as ``session load --session``
    would, instead of refusing ``session_expired|snap_available``. None when reload
    is off or there is no snapshot (the caller refuses as before). One reload at a
    time: a request that waited finds the id already back and uses it. The file is
    left in place (a later expiry overwrites it; ``session close`` removes it).
    MUST NOT echo the sid or the path.
    """
    if not reload_expired_enabled(caps):
        return None
    if store_remote(caps) is not None:
        with _reload_lock:
            entry = get_entry(session_id)
            if entry is not None:
                return entry
            if not expire_snap_exists(session_id, caps):
                return None
            loaded = recall_expired_from_store(session_id, caps or Caps())
        emit_wrn("session_reloaded", "expire_snap")
        return loaded._entry
    path = expire_snap_path(session_id, caps)
    if path is None:
        return None
    from memnet.snapshot import load_snapshot

    with _reload_lock, pin_expire_snap(path):
        entry = get_entry(session_id)
        if entry is not None:
            return entry
        if not path.is_file():
            return None
        loaded = load_snapshot(path, caps=caps, keep_id=True, hide_path=True)
        drop_store_copy_after_local_load(path)
    emit_wrn("session_reloaded", "expire_snap")
    return loaded._entry


def drop_expire_snap_on_close(session_id: str, caps: Caps | None = None) -> None:
    """With reload on, a closed session's expire snapshot goes too, so it stays closed."""
    if not reload_expired_enabled(caps):
        return
    path = expire_snap_path(session_id, caps)
    if path is None:
        return
    try:
        path.unlink(missing_ok=True)
    except OSError as exc:
        emit_wrn("expire_snap_remove_failed", type(exc).__name__)
    remove_orphan_tmps(path)


def _mark_expire_save_failed(session_id: str, code: str) -> None:
    entry = get_entry(session_id)
    if entry is None:
        return
    entry.expire_save_failed = code
    emit_wrn("expire_snapshot_failed", code, force=True)


def _clear_expire_save_failed(session_id: str) -> None:
    entry = get_entry(session_id)
    if entry is not None:
        entry.expire_save_failed = None


def expire_save_enabled(caps: Caps | None = None) -> bool:
    if caps is not None:
        return bool(getattr(caps, "save_on_expire", False))
    return save_on_expire()


def snapshot_expired_session(session_id: str, caps: Caps | None = None) -> str | None:
    """Configurable expire ``session_save``. Off unless ``MEMNET_SAVE_ON_EXPIRE``.

    Writes to ``MEMNET_EXPIRE_SNAPSHOT_DIR`` (or its alias ``MEMNET_SNAPSHOT_DIR``);
    with neither set, to ``<state dir>/expire-snapshots`` (issue #314), so save-on-expire
    always has a directory. Entry must remain. On write failure the session stays
    live and ``expire_save_failed`` is set.
    """
    enabled = expire_save_enabled(caps)
    if not enabled:
        return None
    remote = store_remote(caps)
    dest_dir = getattr(caps, "expire_snapshot_dir", None) if caps is not None else None
    if dest_dir is None and remote is None:
        dest_dir = expire_snapshot_dir(save_on=True)
    entry = get_entry(session_id)
    if entry is None:
        return None
    name = expire_snap_filename(session_id)
    if name is None:
        _mark_expire_save_failed(session_id, "unsafe_sid")
        return None
    from memnet.snapshot import push_snapshot, write_snapshot

    if remote is not None:
        # MN-REQ-06.27.1/3: the store node's serve writes it. A store that cannot be
        # reached keeps the session in RAM; no per-node file is written.
        from memnet.expire_store import remote_put

        try:
            push_snapshot(
                SessionStore(session_id, caps), lambda text: remote_put(remote, session_id, text)
            )
        except MemNetError as exc:
            _mark_expire_save_failed(session_id, exc.code)
            return None
        _clear_expire_save_failed(session_id)
        emit_wrn("expire_snapshot", "written")
        return "shared_store"

    try:
        dest_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        _mark_expire_save_failed(session_id, type(exc).__name__)
        return None
    path = dest_dir / name
    # A kill during an earlier write of this file left its temp file (#340). This
    # session's lock is held, so no other writer of this name is running.
    remove_orphan_tmps(path)
    ss = SessionStore(session_id, caps)
    try:
        write_snapshot(ss, path)
    except OSError as exc:
        _mark_expire_save_failed(session_id, type(exc).__name__)
        return None
    except MemNetError as exc:
        _mark_expire_save_failed(session_id, exc.code)
        return None
    _clear_expire_save_failed(session_id)
    emit_wrn("expire_snapshot", "written")
    prune_expire_snaps(dest_dir, path, caps)
    return str(path)


def expire_save_should_drop(session_id: str, caps: Caps | None = None) -> bool:
    """Try expire-save. True means drop RAM; False means keep live after a write failure."""
    if not expire_save_enabled(caps):
        return True
    path = snapshot_expired_session(session_id, caps)
    if path is not None:
        return True
    entry = get_entry(session_id)
    return not (entry is not None and entry.expire_save_failed)


class ExpireOutcome(Enum):
    """What one overdue check under the entry lock did. Callers branch on it."""

    DROPPED = "dropped"  # expire-saved (or not needed) and removed from RAM
    RENEWED = "renewed"  # TTL was extended before the lock was taken: still live
    BUSY = "busy"  # lock held by another thread, or by the calling thread
    UNSAVEABLE = "unsaveable"  # expire-save failed: RAM kept
    GONE = "gone"  # not registered, or the registered entry was replaced


def _expire_drop_if_overdue(session_id: str, caps: Caps | None = None) -> ExpireOutcome:
    """Expire-save and drop one overdue session under its entry lock.

    Never blocks. A lock held by another thread, or by the calling thread (its own
    session in use), gives BUSY and the session waits for the next sweep. Under the lock
    the entry must still be the registered object; if it is still overdue the result is
    DROPPED or UNSAVEABLE, otherwise a renewed TTL gives RENEWED and the session is kept.
    An unsaveable expire keeps RAM (expire_save_should_drop).
    """
    entry = get_entry(session_id)
    if entry is None:
        return ExpireOutcome.GONE
    if entry.lock._is_owned() or not entry.lock.acquire(blocking=False):
        return ExpireOutcome.BUSY
    record_id = None
    try:
        if get_entry(session_id) is not entry:
            return ExpireOutcome.GONE
        if not _session_is_expired(entry):
            return ExpireOutcome.RENEWED
        record_id = entry.decl.record
        if record_id:
            # The record keeps the state, so no expire snapshot is written.
            if not _detach_and_remove(entry):
                record_id = None
                return ExpireOutcome.UNSAVEABLE
            return ExpireOutcome.DROPPED
        if not expire_save_should_drop(session_id, caps):
            return ExpireOutcome.UNSAVEABLE
        return ExpireOutcome.DROPPED if remove_entry(session_id) else ExpireOutcome.GONE
    finally:
        entry.lock.release()
        if record_id:
            from memnet.record_store import drop_live

            drop_live(session_id)


def _detach_and_remove(entry: SessionEntry) -> bool:
    """Drop a record session under its entry lock. False when it must be kept.

    The record lock is only tried: the order is record first, then session.
    """
    from memnet import record_store

    lock = record_store.record_lock(entry.decl.record)
    if not lock.acquire(blocking=False):
        return False
    try:
        record_store.detach(entry)
        return remove_entry(entry.meta.session_id)
    except (MemNetError, OSError):
        return False
    finally:
        lock.release()


def purge_expired(caps: Caps | None = None, *, keep: str | None = None) -> None:
    for sid in list_expired_ids(utc_now()):
        if keep is not None and sid == keep:
            continue
        _expire_drop_if_overdue(sid, caps)


def count_sessions(caps: Caps | None = None) -> int:
    purge_expired(caps)
    return count()


def expire_hold_count() -> int:
    """Sessions kept in RAM because expire-save failed. Peek; does not purge."""
    return count_expire_snapshot_failed()


def _next_touch_seq() -> int:
    with _touch_seq_lock:
        return next(_touch_seq_counter)


def _instant(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def _victim_key(entry: SessionEntry) -> tuple[datetime, int]:
    """LRU order: last touch as a parsed instant, then touch_seq (oldest first)."""
    return (_instant(entry.meta.modified_at or entry.meta.created_at), entry.touch_seq)


def _exempt_from_eviction(entry: SessionEntry) -> bool:
    """An open bind or a permanent record exempts its session."""
    if entry.evicting or entry.decl.permanent:
        return True
    return entry.acl is not None and entry.acl.bind is not None


def _pick_victim_locked(skipped: set[str], *, records_only: bool) -> SessionEntry | None:
    """Oldest-touched evictable session, with its victim lock taken. Caller holds _cap_lock.

    A session whose lock is held by live writes is exempt: another thread's hold fails
    the try-lock, and a hold by the calling thread is refused by _is_owned (RLock re-entry).
    """
    candidates = [
        entry
        for entry in list_entries()
        if entry.meta.session_id not in skipped
        and not _exempt_from_eviction(entry)
        and (entry.decl.record or not records_only)
    ]
    candidates.sort(key=_victim_key)
    for entry in candidates:
        if not entry.lock._is_owned() and entry.lock.acquire(blocking=False):
            entry.evicting = True
            return entry
    return None


def save_evict_victim(session_id: str, caps: Caps) -> None:
    """MAINTENANCE-SAVES evict_save: write the victim's snapshot. Not a touch."""
    from memnet.snapshot import push_snapshot, write_snapshot

    remote = store_remote(caps)
    if remote is not None:
        from memnet.expire_store import remote_put

        push_snapshot(
            SessionStore(session_id, caps), lambda text: remote_put(remote, session_id, text)
        )
        return
    dest = expire_snap_path(session_id, caps)
    if dest is None:
        raise MemNetError("snapshot_unsaveable", "evict dir")
    remove_orphan_tmps(dest)  # as in snapshot_expired_session (#340); victim lock held
    write_snapshot(SessionStore(session_id, caps), dest)
    prune_expire_snaps(dest.parent, dest, caps)


def _evict_victim(entry: SessionEntry, caps: Caps) -> bool:
    """Save, then drop, one victim. Caller holds its victim lock. True when dropped."""
    global _evicted_total, _last_evicted_product
    sid = entry.meta.session_id
    if entry.decl.record:
        # The record keeps the state: detach instead of writing an expire snapshot.
        if not _detach_and_remove(entry):
            entry.evict_unsaveable = True
            return False
    else:
        try:
            save_evict_victim(sid, caps)
        except (MemNetError, OSError):
            entry.evict_unsaveable = True
            return False
        remove_entry(sid)
    with _cap_lock:
        _evicted_total += 1
        _last_evicted_product = entry.meta.product
    return True


def claim_slot(caps: Caps, *, keep: frozenset[str] = frozenset()) -> None:
    """Claim one slot for an open or load; at cap, evict the oldest saveable session.

    Returns with the slot claimed. The caller registers it with register_claimed.
    Raises limit_exceeded "all sessions are in use" when nothing can be evicted;
    nothing is dropped and nothing is written then. Sessions in ``keep`` are never
    the victim (a copy's source, MN-REQ-01.11).
    """
    global _pending_slots
    skipped: set[str] = set(keep)
    while True:
        with _cap_lock:
            if count() + _pending_slots < caps.max_sessions:
                _pending_slots += 1
                return
            # Without a place to save, only a record session can be evicted.
            has_sink = caps.expire_snapshot_dir is not None or store_remote(caps) is not None
            victim = _pick_victim_locked(skipped, records_only=not has_sink)
            if victim is None:
                raise MemNetError("limit_exceeded", "all sessions are in use")
            _pending_slots += 1
        dropped = False
        try:
            dropped = _evict_victim(victim, caps)
        finally:
            victim.evicting = False
            victim.lock.release()
            if not dropped:
                with _cap_lock:
                    _pending_slots -= 1
        if dropped:
            if victim.decl.record:
                from memnet.record_store import drop_live

                drop_live(victim.meta.session_id)
            return  # the victim's slot is ours; the caller registers it
        skipped.add(victim.meta.session_id)


def register_claimed(session_id: str, entry: SessionEntry) -> None:
    """Register an entry whose slot came from claim_slot, and release that claim.

    If register fails, the claim is not released here: the caller releases it with
    release_claim (the open and load paths do, on any error after claim_slot).
    """
    global _pending_slots
    # The entry is still private: publish its load-report counts before anyone sees it.
    publish_load_counters(SessionStore.for_entry(entry))
    with _cap_lock:
        register(session_id, entry)
        _pending_slots -= 1


def release_claim() -> None:
    """Give back a claim_slot claim whose entry was never registered."""
    global _pending_slots
    with _cap_lock:
        _pending_slots -= 1


def eviction_status() -> dict[str, int | str | None]:
    """Admin counters for serve_status. Names only: never a session id."""
    with _cap_lock:
        evicted = _evicted_total
        last_product = _last_evicted_product
    held = sum(1 for entry in list_entries() if entry.evict_unsaveable)
    return {
        "sessions_evicted": evicted,
        "sessions_unsaveable_held": held,
        "last_evicted_product": last_product,
    }


# Guards the (ttl_minutes, expires_at) pair. A slide reads the TTL and writes the
# expiry outside the entry lock, so without this a read racing set-limits could write
# an expiry from the old TTL after the new one was set (MN-REQ-05.6).
_slide_lock = threading.Lock()


def _slide_expiry(meta: SessionMeta, ttl_minutes: int | None = None) -> None:
    """Set ``expires_at = now + ttl`` (optionally setting a new TTL first), atomically.

    A permanent session (MN-REQ-21.2) keeps its far expiry; only the TTL is noted.
    """
    from memnet.record_store import PERMANENT_EXPIRES

    with _slide_lock:
        if ttl_minutes is not None:
            meta.ttl_minutes = ttl_minutes
        if meta.expires_at == PERMANENT_EXPIRES:
            return
        expires = utc_now() + timedelta(minutes=meta.ttl_minutes)
        meta.expires_at = expires.isoformat().replace("+00:00", "Z")


def open_session(
    map_lines: list[str] | None = None,
    map_file: str | None = None,
    ttl_minutes: int | None = None,
    caps: Caps | None = None,
    product: str | None = None,
) -> SessionStore:
    from memnet.upgrade import refuse_new_session

    refuse_new_session()
    caps = caps or Caps()
    purge_expired(caps)
    if ttl_minutes is None:
        ttl_minutes = default_ttl_minutes()
    if ttl_minutes < 1 or ttl_minutes > 1440:
        raise MemNetError("bad_ttl", "ttl must be 1..1440")
    if map_file:
        tag_map = load_map_from_file(map_file, caps)
    elif map_lines:
        tag_map = load_map_from_lines(map_lines, caps)
    else:
        raise MemNetError("no_map", "provide --map-file or --map")
    from memnet.admin_usage import validate_product_label

    product_label = validate_product_label(product)
    session_id = f"mn_{secrets.token_hex(4)}"
    now = utc_now()
    expires = now + timedelta(minutes=ttl_minutes)
    acl_default = bool(getattr(caps, "acl_default_enabled", False) or acl_globally_enabled())
    acl = SessionAcl(enabled=acl_default)
    created = now.isoformat().replace("+00:00", "Z")
    meta = SessionMeta(
        session_id=session_id,
        created_at=created,
        expires_at=expires.isoformat().replace("+00:00", "Z"),
        ttl_minutes=ttl_minutes,
        acl_enabled=acl.enabled,
        product=product_label,
        # Open is the first touch: a never-read session has a defined last touch.
        modified_at=created,
    )
    entry = SessionEntry(
        meta=meta,
        tag_map=tag_map,
        store=MemStore(tag_map, caps),
        relations=set(_seed_relations()),
        acl=acl,
        touch_seq=_next_touch_seq(),
    )
    claim_slot(caps)
    try:
        register_claimed(session_id, entry)
    except BaseException:
        release_claim()  # never registered: the slot goes back, the error goes up
        raise
    return SessionStore(session_id, caps)


def get_session(session_id: str, caps: Caps | None = None, *, touch: bool = True) -> SessionStore:
    """Live session by id. A read is a touch unless ``touch`` is False (a refused write)."""
    caps = caps or Caps()
    entry = get_entry(session_id)
    if entry is None:
        purge_expired(caps)
        entry = reload_expired_session(session_id, caps)
        if entry is None:
            # session id is a capability secret — do not echo it in errors
            raise_session_miss(session_id, caps, saw_expire=False)
    elif _session_is_expired(entry):
        outcome = _expire_drop_if_overdue(session_id, caps)
        if outcome is ExpireOutcome.DROPPED:
            purge_expired(caps)
            entry = reload_expired_session(session_id, caps)
            if entry is None:
                raise_session_miss(session_id, caps, saw_expire=True)
        elif outcome is not ExpireOutcome.RENEWED:
            purge_expired(caps, keep=session_id)
            raise MemNetError("session_expired", "overdue", exit_code=2)
        # RENEWED: the TTL was extended before the lock was taken, so the session is live.
    # Sliding TTL: extend on access (avoids silent expiry for long sessions)
    _slide_expiry(entry.meta)
    purge_expired(caps)
    ss = SessionStore(session_id, caps)
    if touch:
        ss.touch()
    return ss


def get_session_for_save(session_id: str, caps: Caps | None = None) -> tuple[SessionStore, bool]:
    """Load a session for ``session_save``.

    Expired save is on unless ``MEMNET_SAVE_ON_EXPIRE=0`` (Caps.save_on_expire).
    Live sessions slide TTL. Other expired ids still purge.
    """
    caps = caps or Caps()
    entry = get_entry(session_id)
    if entry is None:
        purge_expired(caps)
        raise_session_miss(session_id, caps, saw_expire=False)
    expired = _session_is_expired(entry)
    if expired and not bool(getattr(caps, "save_on_expire", False)):
        outcome = _expire_drop_if_overdue(session_id, caps)
        if outcome is ExpireOutcome.DROPPED:
            purge_expired(caps)
            raise_session_miss(session_id, caps, saw_expire=True)
        if outcome is not ExpireOutcome.RENEWED:
            # Busy under another thread's lock or unsaveable: left for the next sweep.
            raise MemNetError("session_expired", "overdue", exit_code=2)
        expired = False  # renewed under the lock: a live save
    if not expired:
        _slide_expiry(entry.meta)
        purge_expired(caps)
    else:
        purge_expired(caps, keep=session_id)
    return SessionStore(session_id, caps), expired


def list_sessions(caps: Caps | None = None) -> list[tuple[str, str, int, str]]:
    caps = caps or Caps()
    purge_expired(caps)
    now = utc_now()
    out: list[tuple[str, str, int, str]] = []
    for entry in list_entries():
        expires = datetime.fromisoformat(entry.meta.expires_at.replace("Z", "+00:00"))
        overdue = expires < now
        if overdue and not entry.expire_save_failed:
            continue
        ttl_left = 0 if overdue else max(0, int((expires - now).total_seconds() // 60))
        modified = entry.meta.modified_at or "-"
        out.append((entry.meta.session_id, entry.meta.expires_at, ttl_left, modified))
    out.sort(key=lambda row: row[0])
    return out


def get_session_for_close(session_id: str, caps: Caps | None = None) -> SessionStore:
    """Load a session for ``session_close``, including overdue expire-save holds."""
    caps = caps or Caps()
    entry = get_entry(session_id)
    if entry is None:
        purge_expired(caps)
        raise_session_miss(session_id, caps, saw_expire=False)
    purge_expired(caps, keep=session_id)
    return SessionStore(session_id, caps)


def close_session(session_id: str, caps: Caps | None = None) -> None:
    caps = caps or Caps()
    ss = get_session_for_close(session_id, caps)
    entry = get_entry(session_id)
    if entry is not None and entry.decl.record:
        from memnet.record_store import release

        if not release(entry.decl.record, session_id):
            raise MemNetError("session_not_found", "unknown session", exit_code=2)
        return
    with ss.lock(exclusive=True):
        if not remove_entry(session_id):
            raise MemNetError("session_not_found", "unknown session", exit_code=2)
        drop_expire_snap_on_close(session_id, caps)


def resolve_session_id(cli_session: str | None) -> str:
    import os

    if cli_session:
        return cli_session
    env = os.environ.get("MEMNET_SESSION")
    if env:
        return env
    raise MemNetError("no_session", "set --session or MEMNET_SESSION", exit_code=2)


def reset_registry() -> None:
    """Test helper — drop all in-memory sessions and the eviction counters."""
    global _pending_slots, _evicted_total, _last_evicted_product
    with _cap_lock:
        _pending_slots = 0
        _evicted_total = 0
        _last_evicted_product = None
    clear_all()


# --- live session limits (MN-REQ-05.6) -------------------------------------------

_DEFAULT_LIMIT = "default"


def _parse_ttl_arg(raw: int | str) -> int:
    try:
        ttl = int(str(raw).strip())
    except ValueError:
        raise MemNetError("bad_ttl", "ttl must be 1..1440") from None
    if ttl < 1 or ttl > 1440:
        raise MemNetError("bad_ttl", "ttl must be 1..1440")
    return ttl


def _parse_cap_arg(raw: int | str, name: str, process_cap: int) -> int | None:
    """One cap override: an int 1..process cap, or ``default`` (None = the process cap)."""
    text = str(raw).strip()
    if text == _DEFAULT_LIMIT:
        return None
    try:
        val = int(text)
    except ValueError:
        val = 0
    if val < 1 or val > process_cap:
        raise MemNetError("limit_out_of_range", f"{name} must be 1..{process_cap}")
    return val


def session_bytes_used(ss: SessionStore) -> int:
    """The session's escaped snapshot byte total, as the byte cap counts it."""
    from memnet.session_bytes import full_recount_total, incremental_total

    total = incremental_total(ss)
    return full_recount_total(ss) if total is None else total


def publish_load_counters(ss: SessionStore) -> None:
    """Publish ``ss``'s row and byte counts for the load report (MN-REQ-06.23, #387).

    The caller holds the session lock, or the entry is not registered yet. Writers
    call this at the end of a write (``mark_written``) and on every lock release,
    so the report sums these with no lock, no ledger sync and no recount. Skipped
    (O(tags)) when the store, its change count and the schema are those of the last
    publish. After a write the ledger was just synced by the write's own budget
    check, so the byte total costs O(tags); a ledger left for a rebuild (a refused
    bypass write) is rebuilt here, as the next write would have done. Never raises:
    a byte total the serve cannot compute is published as None (unavailable).
    """
    entry = ss._entry
    try:
        store = entry.store
        change = store.change_count
        schema = tuple((tag, tuple(td.fields)) for tag, td in ss.tag_map.tags.items())
        pub = entry.load_counters
        if pub is not None and pub.store is store and pub.change == change and pub.schema == schema:
            return
        rows = store.row_count_non_law()
        try:
            used: int | None = session_bytes_used(ss)
        except Exception:  # noqa: BLE001 — unsaveable or unreadable: unavailable, never zero
            used = None
        entry.load_counters = LoadCounters(store, change, schema, rows, used)
    except Exception:  # noqa: BLE001 — publishing must never fail the caller's write or read
        entry.load_counters = None


def set_session_limits(
    ss: SessionStore,
    *,
    ttl: int | str | None = None,
    max_rows: int | str | None = None,
    max_bytes: int | str | None = None,
    raise_rows: bool | None = None,
) -> None:
    """Change a live session's TTL and cap overrides, all or nothing (MN-REQ-05.6).

    ``raise_rows`` opts the session in (True) or out (False) of the raised row
    ceiling MEMNET_MAX_ROWS_RAISED (MN-REQ-14.5). None leaves it as it is.

    The caller holds the session lock exclusively. Every argument is checked before
    anything changes. A cap below current usage refuses ``limit_below_usage``: rows
    are never dropped. The TTL restarts at the call (the call is a touch), so the
    call itself can never make a session overdue.
    """
    from memnet.snapshot import apply_limits

    if ttl is None and max_rows is None and max_bytes is None and raise_rows is None:
        raise MemNetError("no_limit", "give --ttl, --max-rows or --max-bytes")
    caps = ss.caps
    if raise_rows and not raise_enabled(caps):
        raise MemNetError(
            "limit_out_of_range",
            "raise_rows needs MEMNET_MAX_ROWS_RAISED set above MEMNET_MAX_ROWS",
        )
    raised = ss.meta.rows_raised if raise_rows is None else raise_rows
    row_ceiling = caps.max_rows_raised if raised and raise_enabled(caps) else caps.max_rows
    new_ttl = _parse_ttl_arg(ttl) if ttl is not None else None
    changes: dict[str, int | None] = {}
    if max_rows is not None:
        changes["max_rows"] = _parse_cap_arg(max_rows, "max_rows", row_ceiling)
    if max_bytes is not None:
        changes["max_session_bytes"] = _parse_cap_arg(
            max_bytes, "max_session_bytes", caps.max_session_bytes
        )
    if raise_rows is not None:
        changes["rows_raised"] = raise_rows  # type: ignore[assignment]
    # The cap that will be in force once applied; refuse if usage is over it.
    new_override = changes["max_rows"] if "max_rows" in changes else ss.meta.max_rows
    new_cap = effective_max_rows(caps, new_override, raised)
    if "max_rows" in changes or raise_rows is not None:
        rows = ss.store.row_count_non_law()
        if new_cap < rows:
            raise MemNetError("limit_below_usage", f"rows|{rows}/{new_cap}")
    bytes_cap = changes.get("max_session_bytes")
    if bytes_cap is not None:
        used = session_bytes_used(ss)
        if bytes_cap < used:
            raise MemNetError("limit_below_usage", f"session_bytes|{used}/{bytes_cap}")
    # Validated: apply everything.
    _slide_expiry(ss.meta, new_ttl)
    if changes:
        apply_limits(ss._entry, changes)
