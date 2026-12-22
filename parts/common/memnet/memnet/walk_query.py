"""WalkQuery — anchored walk hop lines over NODE|EDGE."""

from __future__ import annotations

from memnet.config import DEFAULT_QUERY_DEPTH, DEFAULT_QUERY_MAX_ROWS
from memnet.context_view import format_walk_hop
from memnet.exceptions import MemNetError

_FULL_WALK_ROWS = 1_000_000


class WalkQuery:
    def __init__(self, session_store) -> None:
        self.ss = session_store

    def _label(self, hid: str) -> str:
        """Display nickname of a node; never the hidden ``_elN`` handle."""
        rec = self.ss.store._by_hid.get(hid)
        if rec is None:
            return "?"
        for key in ("id", "name"):
            val = rec.fields.get(key)
            if val:
                return str(val)
        return str(getattr(rec, "tag", "") or "NODE")

    def hops(
        self,
        *,
        anchor: str,
        depth: int = DEFAULT_QUERY_DEPTH,
        max_rows: int = DEFAULT_QUERY_MAX_ROWS,
    ) -> list[str]:
        """``@WALK:`` lines by display label; ends with ``## Truncation`` when clipped."""
        if not anchor:
            raise MemNetError("no_anchor", "query walk requires --anchor")
        store = self.ss.store
        raw, clipped = store.context_walk(
            anchor_id=anchor, depth=depth, max_rows=max_rows, active_only=True
        )
        lines = [format_walk_hop(self._label(s), rel, self._label(d)) for s, rel, d in raw]
        if clipped:
            full, _ = store.context_walk(
                anchor_id=anchor, depth=depth, max_rows=_FULL_WALK_ROWS, active_only=True
            )
            omitted = max(1, len(full) - len(raw))
            lines.append(
                f"## Truncation truncated=true M={max_rows} omitted={omitted} reason=max_rows"
            )
        return lines
