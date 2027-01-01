"""Which nodes and edges differ between two snapshot texts (MN-REQ-21.3, 21.11).

Only the record lines the two texts do not share are parsed, with the loader's
own line parser, and compared field by field by item key. Empty values are not
compared, so a widened schema is not a change.
"""

from __future__ import annotations

from collections import Counter
from typing import NamedTuple

from memnet.config import Caps
from memnet.exceptions import MemNetError

_MAP_SECTION = "# map"
_REL_SECTION = "# relations"
_REC_SECTION = "# records"


class Item(NamedTuple):
    """One node or edge as a state holds it."""

    tag: str
    fields: dict[str, str]  # non-empty values only


class Diff(NamedTuple):
    """Items keyed ``n:<id>``, ``e:<id>`` or ``e:<src>|<relation>|<dist>``."""

    added: dict[str, Item]
    changed: dict[str, Item]  # the newer item
    removed: dict[str, Item]


def _split(lines: list[str]) -> tuple[list[str], list[str]]:
    """The schema lines and the record lines of a snapshot text."""
    try:
        records = lines.index(_REC_SECTION)
        start = lines.index(_MAP_SECTION)
        end = lines.index(_REL_SECTION)
    except ValueError:
        return [], []
    return lines[start + 1 : end], [line for line in lines[records + 1 :] if line]


def _items(map_lines: list[str], rec_lines: list[str], caps: Caps) -> dict[str, Item]:
    from memnet.law_removed import strip_law
    from memnet.snapshot import _snapshot_row_map
    from memnet.tag_map import load_persisted_map_from_lines, parse_line

    if not rec_lines:
        return {}
    map_lines, rec_lines, _ = strip_law(map_lines, rec_lines)
    row_map = _snapshot_row_map(load_persisted_map_from_lines(map_lines, caps), map_lines)
    out: dict[str, Item] = {}
    for line in rec_lines:
        try:
            rec = parse_line(line, row_map, caps, keep_edge_id_less=True)
        except MemNetError:
            continue  # a row these caps no longer parse: a log append must not fail on it
        fields = {key: value for key, value in rec.fields.items() if value}
        if rec.tag != "EDG":
            key = f"n:{fields.get('id', '')}"
        elif fields.get("id"):
            key = f"e:{fields['id']}"
        else:
            key = "e:" + "|".join(fields.get(part, "") for part in ("src", "relation", "dist"))
        out[key] = Item(rec.tag, fields)
    return out


def diff_states(old: list[str], new: list[str], caps: Caps) -> Diff:
    """What turns the items of snapshot ``old`` into those of ``new``, sorted by key."""
    old_map, old_recs = _split(old)
    new_map, new_recs = _split(new)
    gone = Counter(old_recs)
    gone.subtract(new_recs)
    before = _items(old_map, [line for line, n in gone.items() if n > 0], caps)
    after = _items(new_map, [line for line, n in gone.items() if n < 0], caps)
    return Diff(
        added={key: after[key] for key in sorted(after.keys() - before.keys())},
        changed={
            key: after[key]
            for key in sorted(after.keys() & before.keys())
            if after[key] != before[key]
        },
        removed={key: before[key] for key in sorted(before.keys() - after.keys())},
    )
