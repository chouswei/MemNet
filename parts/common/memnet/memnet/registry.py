"""In-memory session registry — pure RAM graph store."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING, Any, NamedTuple

from memnet.mem_store import MemStore
from memnet.models import SessionMeta, TagMap

if TYPE_CHECKING:
    from memnet.acl import SessionAcl
    from memnet.neighbourhood_reserve import NeighbourhoodReserveTable
    from memnet.session_bytes import SessionBytes

_registry_lock = threading.RLock()


class LoadCounters(NamedTuple):
    """Row and byte counts a session publishes for the load report (MN-REQ-06.23, #387).

    Written under the session lock (or while the entry is still private) by
    ``session.publish_load_counters``; read by the report without any lock (one
    attribute read). ``store``, ``change`` and ``schema`` say what state the counts
    are for, so an unchanged session skips the recount. ``bytes`` is None when the
    serve cannot compute it (an unsaveable snapshot): the report lists it unavailable.
    """

    store: Any
    change: int
    schema: tuple
    rows: int
    bytes: int | None


_sessions: dict[str, SessionEntry] = {}


@dataclass
class SessionEntry:
    meta: SessionMeta
    tag_map: TagMap
    store: MemStore
    relations: set[str]
    lock: threading.RLock = field(default_factory=threading.RLock)
    acl: SessionAcl | None = None
    reserves: NeighbourhoodReserveTable | None = None
    # Last expire-save failure code while RAM is held past TTL; None if not held.
    expire_save_failed: str | None = None
    # MN-REQ-05.5: process-wide touch counter value of the last touch (tie order).
    touch_seq: int = 0
    # Set while a cap eviction holds this session as its victim.
    evicting: bool = False
    # Set when an eviction save of this session failed; it stays live (sessions_unsaveable_held).
    evict_unsaveable: bool = False
    # MN-REQ-14.12: incremental session byte ledger (memnet.session_bytes.ledger_for).
    bytes_ledger: SessionBytes | None = None
    # MN-REQ-06.23 (#387): counts published for the lock-free load report.
    load_counters: LoadCounters | None = None
    # Depth of SessionStore.lock holds (changed only under ``lock``): publish at the outermost.
    lock_depth: int = 0

    def ensure_reserves(self) -> NeighbourhoodReserveTable:
        from memnet.neighbourhood_reserve import NeighbourhoodReserveTable

        if self.reserves is None:
            self.reserves = NeighbourhoodReserveTable()
        return self.reserves


def register(session_id: str, entry: SessionEntry) -> None:
    with _registry_lock:
        _sessions[session_id] = entry


def get_entry(session_id: str) -> SessionEntry | None:
    with _registry_lock:
        return _sessions.get(session_id)


def remove_entry(session_id: str) -> bool:
    with _registry_lock:
        return _sessions.pop(session_id, None) is not None


def contains(session_id: str) -> bool:
    with _registry_lock:
        return session_id in _sessions


def count() -> int:
    with _registry_lock:
        return len(_sessions)


def count_expire_snapshot_failed() -> int:
    with _registry_lock:
        return sum(1 for entry in _sessions.values() if entry.expire_save_failed)


def list_entries() -> list[SessionEntry]:
    with _registry_lock:
        return list(_sessions.values())


def clear_all() -> None:
    with _registry_lock:
        _sessions.clear()


def list_expired_ids(now: datetime) -> list[str]:
    expired: list[str] = []
    with _registry_lock:
        for sid, entry in _sessions.items():
            expires = datetime.fromisoformat(entry.meta.expires_at.replace("Z", "+00:00"))
            if expires < now:
                expired.append(sid)
    return expired


def purge_before(now: datetime) -> list[str]:
    expired: list[str] = []
    with _registry_lock:
        for sid, entry in list(_sessions.items()):
            expires = datetime.fromisoformat(entry.meta.expires_at.replace("Z", "+00:00"))
            if expires < now:
                _sessions.pop(sid, None)
                expired.append(sid)
    return expired
