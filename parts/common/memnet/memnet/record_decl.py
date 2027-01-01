"""What a session declared about its record, and the checks that hold writes to it.

A product declares stable ids (MN-REQ-21.12) and unique keys (MN-REQ-21.13). Both
are one-way: they can be added, never removed. The declaration travels in the
snapshot header as ``#@DECL: {json}`` plus one ``#@RETIRED: {json}`` line per
retired id. Releases that do not know these lines read past them.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

from memnet.config import standard_relation
from memnet.exceptions import MemNetError

DECL_PREFIX = "#@DECL: "
RETIRED_PREFIX = "#@RETIRED: "
_RECORDS_SECTION = "# records"
_UNIQUE_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)$")


@dataclass
class Declaration:
    """One session's declaration. ``retired`` maps an id to its signature."""

    record: str | None = None
    permanent: bool = False
    stable_ids: bool = False
    unique: dict[str, list[str]] = field(default_factory=dict)
    retired: dict[str, dict] = field(default_factory=dict)

    @property
    def declared(self) -> bool:
        return bool(self.record or self.permanent or self.stable_ids or self.unique)

    def copy(self) -> Declaration:
        return Declaration(
            record=self.record,
            permanent=self.permanent,
            stable_ids=self.stable_ids,
            unique={kind: list(props) for kind, props in self.unique.items()},
            retired={key: dict(sig) for key, sig in self.retired.items()},
        )

    def merged(self, other: Declaration) -> Declaration:
        """This declaration plus everything ``other`` declares (nothing is removed)."""
        out = self.copy()
        out.record = out.record or other.record
        out.permanent = out.permanent or other.permanent
        out.stable_ids = out.stable_ids or other.stable_ids
        for kind, props in other.unique.items():
            have = out.unique.setdefault(kind, [])
            have.extend(p for p in props if p not in have)
        for key, sig in other.retired.items():
            out.retired.setdefault(key, dict(sig))
        return out

    def public(self) -> dict[str, Any]:
        out: dict[str, Any] = {"stable_ids": self.stable_ids, "unique": self.unique}
        if self.record:
            out["record"] = self.record
        if self.permanent:
            out["permanent"] = True
        return out


def _dumps(value: Any) -> str:
    return json.dumps(value, separators=(",", ":"), sort_keys=True)


def public_json(decl: Declaration) -> str:
    return _dumps(decl.public())


def header_lines(decl: Declaration) -> list[str]:
    """The snapshot header lines; none for a session that declared nothing."""
    if not decl.declared:
        return []
    lines = [DECL_PREFIX + _dumps(decl.public())]
    # One line per id, so a delete adds one line to the op log delta.
    lines.extend(
        RETIRED_PREFIX + _dumps({"id": key, "sig": decl.retired[key]})
        for key in sorted(decl.retired)
    )
    return lines


def _payload(line: str, prefix: str) -> dict:
    try:
        data = json.loads(line[len(prefix.rstrip()) :])
    except ValueError as exc:
        raise MemNetError("bad_snapshot", f"malformed {prefix.rstrip()} line") from exc
    if not isinstance(data, dict):
        raise MemNetError("bad_snapshot", f"malformed {prefix.rstrip()} line")
    return data


def parse_header(lines: Iterable[str]) -> Declaration:
    """The declaration of a snapshot text. A malformed line fails (never dropped)."""
    decl = Declaration()
    for line in lines:
        if line == _RECORDS_SECTION:
            break
        if line.startswith(DECL_PREFIX.rstrip()):
            data = _payload(line, DECL_PREFIX)
            unique = data.get("unique", {})
            if not isinstance(unique, dict) or not all(
                isinstance(props, list) and all(isinstance(p, str) for p in props)
                for props in unique.values()
            ):
                raise MemNetError("bad_snapshot", "malformed #@DECL: unique")
            decl.stable_ids = data.get("stable_ids") is True
            decl.unique = {kind: list(props) for kind, props in unique.items()}
            decl.record = data.get("record") or None
            decl.permanent = data.get("permanent") is True
        elif line.startswith(RETIRED_PREFIX.rstrip()):
            data = _payload(line, RETIRED_PREFIX)
            key, sig = data.get("id"), data.get("sig")
            if not isinstance(key, str) or not key or not isinstance(sig, dict):
                raise MemNetError("bad_snapshot", "malformed #@RETIRED line")
            decl.retired[key] = sig
    return decl


def retired_in(lines: Iterable[str]) -> set[str]:
    """The ids a snapshot text holds as retired."""
    return set(parse_header(lines).retired)


def parse_unique(specs: Sequence[str] | None) -> dict[str, list[str]]:
    """``KIND.prop`` values of ``--unique``; ``invalid_field`` for anything else."""
    out: dict[str, list[str]] = {}
    for spec in specs or ():
        match = _UNIQUE_RE.match(spec)
        if match is None or match[1] == "EDG" or match[2] == "id":
            raise MemNetError("invalid_field", f"unique|{spec}", example="--unique PRT.name")
        props = out.setdefault(match[1], [])
        if match[2] not in props:
            props.append(match[2])
    return out


def require_persist() -> None:
    """A declaration, and every write to a declared session, needs ``MEMNET_PERSIST=full``."""
    from memnet.persist import active_worker

    if active_worker() is None:
        raise MemNetError("record_unavailable", "persist_off")


def require_writable(decl: Declaration) -> None:
    if decl.declared:
        require_persist()


# --- signatures -----------------------------------------------------------------------


def names_of(store: Any, extra: Iterable[Any] = ()) -> dict[str, str]:
    """Element handle to id, for edge ends. ``extra`` adds rows no longer stored."""
    names: dict[str, str] = {}
    for rec in [*extra, *store.list_records()]:
        if rec.fields.get("id"):
            names[rec.hid] = rec.fields["id"]
    return names


def signature(tag: str, fields: dict[str, str], names: dict[str, str]) -> dict[str, str]:
    """A node's kind, or an edge's source, relation and target."""
    if tag != "EDG":
        return {"kind": tag}
    src, dist = fields.get("src", ""), fields.get("dist", "")
    return {
        "src": names.get(src, src),
        "relation": standard_relation(fields.get("relation", "")),
        "dist": names.get(dist, dist),
    }


def live_items(store: Any) -> dict[str, dict[str, str]]:
    """Id to signature of every stored node and edge that has an id."""
    names = names_of(store)
    return {
        rec.fields["id"]: signature(rec.tag, rec.fields, names)
        for rec in store.list_records()
        if rec.fields.get("id")
    }


def unnamed_count(store: Any) -> int:
    return sum(1 for rec in store.list_records() if not rec.fields.get("id"))


def _admit(
    decl: Declaration, key: str, sig: dict[str, str], revive: set[str], revived: set[str]
) -> None:
    """An id that comes (back) to life: refused when retired and not rightly revived."""
    if key not in decl.retired:
        return
    if key not in revive:
        raise MemNetError("id_stable", f"retired|{key}", example=f"--revive {key}")
    if decl.retired[key] != sig:
        raise MemNetError("id_stable", f"revive_mismatch|{key}")
    revived.add(key)


def check_revive_ids(decl: Declaration, revive: Sequence[str] | None) -> set[str]:
    wanted = set(revive or ())
    for key in sorted(wanted):
        if key not in decl.retired:
            raise MemNetError("invalid_field", f"revive|not_retired|{key}")
    return wanted


# --- unique keys ----------------------------------------------------------------------


def duplicates(store: Any, unique: dict[str, list[str]]) -> list[str]:
    """Every declared ``KIND.prop`` on which two live nodes hold one value."""
    out: list[str] = []
    for kind in sorted(unique):
        rows = store.list_records(kind)
        for prop in unique[kind]:
            values = [r.fields.get(prop, "") for r in rows]
            held = [v for v in values if v]
            if len(held) != len(set(held)):
                out.append(f"{kind}.{prop}")
    return out


def check_unique(decl: Declaration, store: Any, hids: Iterable[str]) -> None:
    """Refuse when a touched node shares a declared value with another of its kind."""
    if not decl.unique:
        return
    counts: dict[tuple[str, str], Counter] = {}
    for hid in hids:
        rec = store._by_hid.get(hid)
        if rec is None or rec.tag == "EDG":
            continue
        for prop in decl.unique.get(rec.tag, ()):
            value = rec.fields.get(prop, "")
            if not value:
                continue
            key = (rec.tag, prop)
            if key not in counts:
                counts[key] = Counter(r.fields.get(prop, "") for r in store.list_records(rec.tag))
            if counts[key][value] > 1:
                raise MemNetError("unique_violation", f"{rec.tag}.{prop}")


# --- write checks ---------------------------------------------------------------------


def check_batch(
    decl: Declaration,
    store: Any,
    *,
    added: Iterable[str],
    deleted: Sequence[Any],
    touched: Iterable[str],
    revive: Sequence[str] | None = None,
) -> dict[str, dict]:
    """Check an applied, not yet committed batch and return the new retired map.

    ``added`` are the handles of rows the batch created, ``deleted`` the rows it
    removed. Nothing here is changed: the caller assigns the result on success.
    """
    wanted = check_revive_ids(decl, revive)
    check_unique(decl, store, touched)
    if not decl.stable_ids:
        return decl.retired
    names = names_of(store, deleted)
    gone = {rec.fields["id"] for rec in deleted if rec.fields.get("id")}
    revived: set[str] = set()
    for hid in added:
        rec = store._by_hid.get(hid)
        if rec is None:
            continue
        key = rec.fields.get("id", "")
        if not key:
            raise MemNetError("id_stable", "missing")
        if key in gone:
            raise MemNetError("id_stable", f"retired|{key}")
        _admit(decl, key, signature(rec.tag, rec.fields, names), wanted, revived)
        if len(store.match_nickname(key)) > 1:
            raise MemNetError("id_occupied", f"id {key} already names a node or edge")
    retired = {key: sig for key, sig in decl.retired.items() if key not in revived}
    for rec in deleted:
        key = rec.fields.get("id", "")
        if key and not store.match_nickname(key):
            retired[key] = signature(rec.tag, rec.fields, names)
    return retired


def check_loaded(
    decl: Declaration,
    store: Any,
    old_live: dict[str, dict[str, str]] | None = None,
    revive: Sequence[str] | None = None,
) -> tuple[Declaration, list[str]]:
    """The declaration and warnings of a loaded state.

    ``decl`` is the loaded file's declaration, already merged with that of the
    session being replaced (if any), whose live items are ``old_live``. Duplicate
    unique values only warn; later writes that touch them are refused.
    """
    wanted = check_revive_ids(decl, revive)
    out = decl.copy()
    warnings = [f"unique_violated|{name}" for name in duplicates(store, out.unique)]
    if not out.stable_ids:
        return out, warnings
    if unnamed_count(store):
        raise MemNetError("id_stable", "missing")
    live = live_items(store)
    old = old_live or {}
    revived: set[str] = set()
    # A file may carry an id that the replaced session has since retired.
    for key, sig in live.items():
        if key not in old:
            _admit(out, key, sig, wanted, revived)
    for key in revived:
        del out.retired[key]
    for key, sig in old.items():
        if key not in live:
            out.retired[key] = sig
    return out, warnings
