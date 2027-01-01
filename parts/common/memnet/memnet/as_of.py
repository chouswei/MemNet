"""Reading a session as it stood at a named revision (MN-REQ-20.3).

The revision is replayed from the engine's own op log (:mod:`memnet.oplog`) into a
detached, read-only view: it is never registered, so the live session is not
touched. The live session's ACL governs the view. Cross-session links the session
held at that revision come back as rows of the view (MN-REQ-20.14, existing
links only).
"""

from __future__ import annotations

import copy

from memnet import oplog, paging
from memnet.exceptions import MemNetError
from memnet.persist import active_worker
from memnet.session import SessionStore
from memnet.snapshot import materialise_snapshot_text


def live_rev(ss: SessionStore, *, open_log: bool = False) -> int | None:
    """The revision of the live session; None when there is no op log to read.

    ``open_log`` opens the log of a session that has none yet (a recalled one), so
    that a cursor can name its revision (MN-REQ-20.5).
    """
    worker = active_worker()
    if worker is None:
        return None
    if open_log:
        try:
            oplog.ensure(ss, worker.io)
        except (OSError, MemNetError):
            return None  # the cursor then lasts only while the session is unchanged
    return oplog.current_rev(ss)


def view_at(ss: SessionStore, rev: int) -> SessionStore:
    """A detached view of ``ss`` at ``rev``. The caller holds the session lock.

    ``rev_unavailable`` when persist is off, the session has no op log or the log
    does not hold ``rev``.
    """
    if active_worker() is None:
        raise MemNetError("rev_unavailable", "persist_off", exit_code=2)
    entry = materialise_snapshot_text(oplog.text_at(ss.session_id, rev), caps=ss.caps)
    entry.detached = True
    entry.acl = copy.deepcopy(ss.acl)  # a revoked caller cannot read history
    entry.meta.acl_enabled = ss.meta.acl_enabled
    return SessionStore.for_entry(entry, ss.caps)


def reader(
    ss: SessionStore,
    *,
    as_of: int | None = None,
    cursor: str | None = None,
    paged: bool = False,
) -> tuple[SessionStore, int | None]:
    """The session to read from and its revision. The caller holds the session lock.

    ``as_of`` names a revision. A ``cursor`` reads the revision it was issued at
    (MN-REQ-20.5): the live session while nothing changed, else a view. ``paged``
    says the reply may carry a cursor.
    """
    if cursor is not None:
        cursor_rev, count = paging.cursor_position(ss.session_id, cursor)
        if as_of is not None and as_of != cursor_rev:
            raise MemNetError("cursor_mismatch", "as_of differs from the cursor's revision")
        if as_of is None:
            # No revision in the token: paging.decode_cursor checks the change counter.
            if cursor_rev is None or (
                count == ss.store.change_count and cursor_rev == live_rev(ss)
            ):
                return ss, cursor_rev
            as_of = cursor_rev
    if as_of is None:
        return ss, live_rev(ss, open_log=paged)
    return view_at(ss, as_of), as_of
