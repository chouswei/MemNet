"""Session-load advisory warnings."""

from __future__ import annotations

from memnet.config import Caps, effective_max_rows
from memnet.housekeep import stale_counts
from memnet.output import emit_wrn
from memnet.session import SessionStore, utc_now


def emit_cap_warnings(store: SessionStore, caps: Caps) -> None:
    max_rows = effective_max_rows(caps, store.store.row_cap, store.store.rows_raised)
    checks = [
        ("rows", store.store.row_count_non_law(), max_rows),
        ("law", store.store.law_count(), caps.max_law),
        ("relations", len(store.relations), caps.max_relations),
    ]
    for name, current, maximum in checks:
        if maximum <= 0:
            continue
        pct = current / maximum
        # The hint names no removed verb (#375): rows and law rows go with mutate.
        if name == "relations":
            hint = "few relation types left"
        elif pct >= 0.95:
            hint = "delete rows with mutate"
        else:
            hint = "consider deleting rows with mutate"
        if pct >= 0.95:
            emit_wrn("near_cap_critical", f"{name}|{current}/{maximum}|{hint}")
        elif pct >= 0.80:
            emit_wrn("near_cap", f"{name}|{current}/{maximum}|{hint}")


def emit_ttl_warning(store: SessionStore) -> None:
    from datetime import datetime

    expires = datetime.fromisoformat(store.meta.expires_at.replace("Z", "+00:00"))
    now = utc_now()
    total = store.meta.ttl_minutes
    left = max(0, int((expires - now).total_seconds() // 60))
    if total > 0 and left / total < 0.10:
        emit_wrn("ttl_expiring", str(left))


def emit_stale_warnings(store: SessionStore) -> None:
    # Plain counts. The 1.0 engine has no recycle / orphan prune verb (#375):
    # recyclable rows are hidden from pin-map, and a caller deletes rows with mutate.
    r, d, o = stale_counts(store)
    if r:
        emit_wrn("stale_in_store", f"{r}|query pin-map hides recyclable rows")
    if d:
        emit_wrn("stale_dangling", f"{d}|housekeep dangling or prune dangling --apply")
    if o:
        # Only true orphans (no edge endpoint, hid or nickname) reach here.
        emit_wrn("stale_orphans", f"{o}|nodes no edge names")
    if r or d or o:
        emit_wrn("stale_graph", f"{r}|{d}|{o}|housekeep stats")


def emit_session_warnings(store: SessionStore, caps: Caps | None = None) -> None:
    caps = caps or Caps()
    emit_cap_warnings(store, caps)
    emit_ttl_warning(store)
    emit_stale_warnings(store)
