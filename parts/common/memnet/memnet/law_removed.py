"""The LAW tag is removed (MN-REQ-16).

LAW was Layer-era rule text, not graph memory. It is no longer a built-in tag:

* an old snapshot or map that carries LAW loads; the LAW rows, their SCHEMA line
  and every edge touching a dropped LAW row are dropped, and the load reports the
  number of dropped rows once (``@WRN: law_dropped|<n>``), never per row;
* a new LAW write (``CREATE/MERGE (:LAW ..)``, ``@LAW:`` add, ``SCHEMA LAW``) is
  refused ``law_removed`` before anything is written.
"""

from __future__ import annotations

import re

from memnet.exceptions import MemNetError
from memnet.output import emit_wrn
from memnet.wire import split_payload

LAW_REMOVED = "law_removed"

_ROW_RE = re.compile(r"^\s*@LAW\s*:\s*(.*)$", re.IGNORECASE)
_EDG_RE = re.compile(r"^\s*@EDG\s*:\s*(.*)$", re.IGNORECASE)
_SCHEMA_RE = re.compile(r"^\s*SCHEMA\s+LAW\b", re.IGNORECASE)
# CREATE / MERGE / MATCH label position: ``(:LAW`` or ``(n:LAW``.
_LABEL_RE = re.compile(r"\(\s*[A-Za-z_][A-Za-z0-9_]*\s*:\s*LAW\b|\(\s*:\s*LAW\b")


def refuse_law_write() -> MemNetError:
    return MemNetError(
        LAW_REMOVED,
        "the LAW tag was removed; keep rule text in a user tag of your own",
    )


def refuse_law_lines(lines: list[str]) -> None:
    """Raise ``law_removed`` if any write line declares or writes a LAW row."""
    for raw in lines:
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        if _ROW_RE.match(s) or _SCHEMA_RE.match(s) or _LABEL_RE.search(s):
            raise refuse_law_write()


def drop_law_map_lines(map_lines: list[str]) -> list[str]:
    """``map_lines`` without a SCHEMA LAW (or legacy ``@LAW:`` map) line."""
    return [ln for ln in map_lines if not (_SCHEMA_RE.match(ln) or _ROW_RE.match(ln))]


def drop_law_rows(rec_lines: list[str]) -> tuple[list[str], int]:
    """Record lines without LAW rows or edges touching one, and the LAW row count."""
    law_ids: set[str] = set()
    n = 0
    for ln in rec_lines:
        m = _ROW_RE.match(ln)
        if m:
            n += 1
            fields = split_payload(m.group(1))
            if fields and fields[0]:
                law_ids.add(fields[0])
    if not n:
        return rec_lines, 0
    keep: list[str] = []
    for ln in rec_lines:
        if _ROW_RE.match(ln):
            continue
        if law_ids:
            m = _EDG_RE.match(ln)
            if m:
                f = split_payload(m.group(1))  # id|src|relation|dist|...
                if (len(f) > 1 and f[1] in law_ids) or (len(f) > 3 and f[3] in law_ids):
                    continue
        keep.append(ln)
    return keep, n


def strip_law(map_lines: list[str], rec_lines: list[str]) -> tuple[list[str], list[str], int]:
    """Drop LAW from a loaded snapshot's map and record sections; ``n`` is the row count."""
    rows, n = drop_law_rows(rec_lines)
    return drop_law_map_lines(map_lines), rows, n


def has_law_rows(text: str) -> bool:
    """True when snapshot ``text`` holds a LAW row (a restore then loads fewer edges)."""
    return re.search(r"^\s*@LAW\s*:", text, re.IGNORECASE | re.MULTILINE) is not None


def notice_law_dropped(n: int) -> None:
    """One counted notice for a load that dropped ``n`` LAW rows; silent when ``n`` is 0."""
    if n > 0:
        # force: the per-command warning cap (12) must not swallow the one notice (MN-REQ-16.3).
        emit_wrn("law_dropped", str(n), force=True)
