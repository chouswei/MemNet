"""Optional user-initiated session export/import — wire-format snapshot files."""

from __future__ import annotations

import copy
import gc
import json
import os
import secrets
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from memnet import record_decl
from memnet.acl import SessionAcl, acl_from_dict, acl_to_dict
from memnet.atomic_file import atomic_write_bytes
from memnet.config import (
    Caps,
    normalize_relation,
    raise_enabled,
    standard_relation,
    validate_snapshot_relation,
)
from memnet.exceptions import MemNetError
from memnet.fixed_tags import (
    EDG_FIELDS,
    EDG_OPTIONAL_FIELDS,
    FIXED_TAGS,
    capped_field_count,
    fixed_extra_refused,
)
from memnet.law_removed import notice_law_dropped, strip_law
from memnet.mem_store import MemStore, _split_suffix
from memnet.models import Record, SessionMeta, TagDef, TagMap
from memnet.output import emit_wrn
from memnet.record_decl import Declaration
from memnet.registry import SessionEntry
from memnet.session import (
    SessionStore,
    _next_touch_seq,
    claim_slot,
    purge_expired,
    register_claimed,
    release_claim,
    utc_now,
)
from memnet.tag_map import (
    check_value_bytes,
    leftover_wire_nick,
    load_persisted_map_from_lines,
    parse_line,
    parse_map_line,
    tag_map_to_lines,
    validate_id,
)
from memnet.verb_usage import touch_write
from memnet.wire import emit_snapshot_record_line, split_snapshot_lines

if TYPE_CHECKING:
    from memnet.session_bytes import SessionBytes
    from memnet.stale_index import StaleIndex

SNAPSHOT_MAGIC = "# memnet-snapshot-v1"
# @SNAP format version (MN-REQ-06.16). 2 = carries the #@ACL: line, which is required.
# 1 = written before the ACL was persisted; it loads with ACL off (@ACL: absent|off).
SNAPSHOT_FORMAT = 2
SUPPORTED_SNAPSHOT_FORMATS = (1, 2)
# Copy of a format 1 file, kept once before the first format 2 write (MN-REQ-06.16).
V1_BACKUP_SUFFIX = ".v1.bak"
# Session ACL line. A ``#`` line, so readers that predate it skip it.
_ACL_PREFIX = "#@ACL:"
# Per-prefix minted-id high-water, written only when it is above the live ids
# (a deleted id must not be re-minted after reload). A ``#`` line; optional.
_IDHW_PREFIX = "#@IDHW: "
# Per-session cap overrides (MN-REQ-05.6), written only when one is set, so every
# other file stays byte-identical. A ``#`` line: 0.20.8 skips it and loads with
# the process caps, which are never tighter than the override.
_LIM_PREFIX = "#@LIM: "
_LIM_KEYS = ("max_rows", "max_session_bytes")
_LIM_RAISED = "rows_raised"  # MN-REQ-14.5 opt-in, written only when true
_SECTION_MAP = "# map"
_SECTION_REL = "# relations"
_SECTION_REC = "# records"
# "1": every save, persist base save, checkpoint and copy also parses each emitted
# line back and compares it with the session (the reload check). Off by default:
# saveability is an invariant of accepted writes (lossless codec, write-time line
# check), and tests/test_snapshot_codec_property.py holds the codec to it.
ENV_DEBUG_VERIFY = "MEMNET_DEBUG_SNAPSHOT_VERIFY"


def _snapshot_emit_nick(rec: Record, used: set[str]) -> str:
    nick = rec.fields.get("id") or ""
    if nick:
        try:
            validate_id(nick)
            used.add(nick)
            return nick
        except MemNetError:
            pass
    if rec.tag == "EDG":
        # Legacy id-less edge: emit an empty id so it reloads id-less (no sn_edg_ nick).
        return ""
    return leftover_wire_nick(rec.hid, kind=rec.tag, used=used)


def _nick_of(rec: Record) -> str:
    return rec.fields.get("id") or rec.tag


def _canonical_tag(ss: SessionStore, tag: str) -> str:
    """SCHEMA key for a stored label. TagMap lookup is case-folding."""
    td = ss.tag_map.get(tag)
    if td is not None:
        return td.tag
    return tag.upper()


def _append_id_column(tag: str, fields: list[str]) -> list[str]:
    """Snapshot SCHEMA gains ``id`` when the live map omitted it (MN-REQ-01.9).

    Live SCHEMA is not rewritten. Fixed tags keep their declared columns.
    ``id`` is appended, not forced first.
    """
    if tag in FIXED_TAGS or "id" in fields:
        return fields
    return [*fields, "id"]


def collect_undeclared_extras(ss: SessionStore) -> dict[str, list[str]]:
    """Undeclared RAM keys per canonical tag, first-seen order (MN-REQ-01.9).

    Fixed-tag extras fail closed (``snapshot_unsaveable``), same as save.
    """
    extras: dict[str, list[str]] = {}
    for rid in ss.store.write_order:
        rec = ss.store._by_hid.get(rid)
        if not rec:
            continue
        canon = _canonical_tag(ss, rec.tag)
        td = ss.tag_map.get(canon)
        base = list(td.fields) if td else ["id"]
        known = set(base)
        extra = extras.setdefault(canon, [])
        for key in rec.fields:
            if key in known:
                continue
            if canon in FIXED_TAGS or rec.tag in FIXED_TAGS:
                if fixed_extra_refused(canon, key):
                    raise MemNetError(
                        "snapshot_unsaveable",
                        f"{rec.tag} nick={_nick_of(rec)} field={key} fixed_tag extra",
                    )
                # An optional EDG key (bind ports, carries, wire) is one column,
                # however many rows hold it (_snapshot_row_map reads it back).
                if key not in extra:
                    extra.append(key)
                continue
            extra.append(key)
            known.add(key)
    return extras


def effective_snapshot_fields(ss: SessionStore) -> dict[str, list[str]]:
    """Field lists snapshot save would emit (MN-REQ-05.4).

    Declared SCHEMA fields, plus undeclared extras on any row of that tag,
    plus ``id`` when save appends it. Mutate and save MUST share this helper.
    """
    extras = collect_undeclared_extras(ss)
    fields_by_tag: dict[str, list[str]] = {}
    for tag, td in ss.tag_map.tags.items():
        fields_by_tag[tag] = _append_id_column(tag, list(td.fields) + extras.get(tag, []))
    for tag, extra in extras.items():
        if tag in fields_by_tag or not extra:
            continue
        fields_by_tag[tag] = _append_id_column(tag, ["id"] + extra)
    return fields_by_tag


def first_over_field_cap(
    ss: SessionStore,
    *,
    skip_fixed: bool = False,
) -> tuple[str, int, int] | None:
    """First tag whose effective field count exceeds ``max_fields``, else None.

    Mutate skips fixed tags (EDG, PROXY): their declared width is engine-defined
    and is not a write the caller made. Save still checks every tag.
    """
    max_fields = ss.caps.max_fields
    for tag, fields in effective_snapshot_fields(ss).items():
        if skip_fixed and tag in FIXED_TAGS:
            continue
        if len(fields) > max_fields:
            return tag, len(fields), max_fields
    return None


def _indexed_field_counts(ss: SessionStore) -> tuple[dict[str, int], bool]:
    """Effective field count per canonical tag from the store's field-key index.

    Same counts as ``effective_snapshot_fields`` (an undeclared key counts once
    per row that carries it, as ``collect_undeclared_extras`` does) without a
    row walk. The flag is True when some fixed tag carries an undeclared key.
    """
    store = ss.store
    extra_n: dict[str, int] = {}
    extra_has_id: set[str] = set()
    fixed_extra = False
    for raw_tag, keys in store.field_keys_by_tag().items():
        canon = _canonical_tag(ss, raw_tag)
        td = ss.tag_map.get(canon)
        known = set(td.fields) if td else {"id"}
        undeclared = [k for k in keys if k not in known]
        if not undeclared:
            continue
        if (canon in FIXED_TAGS or raw_tag in FIXED_TAGS) and any(
            fixed_extra_refused(canon, k) for k in undeclared
        ):
            fixed_extra = True
        counts = store.field_key_counts(raw_tag)
        extra_n[canon] = extra_n.get(canon, 0) + sum(counts[k] for k in undeclared)
        if "id" in undeclared:
            extra_has_id.add(canon)
    out: dict[str, int] = {}
    for tag, td in ss.tag_map.tags.items():
        n = len(td.fields) + extra_n.get(tag, 0)
        if tag not in FIXED_TAGS and "id" not in td.fields and tag not in extra_has_id:
            n += 1
        out[tag] = n
    for tag, n in extra_n.items():
        if tag not in out:
            out[tag] = 1 + n
    return out, fixed_extra


def refuse_mutate_field_cap(ss: SessionStore) -> None:
    """Mutate: refuse when a user tag's effective fields could not save.

    Decided from the store's field-key index; the full row walk runs only to
    build the refusal (same code and message as before).
    """
    counts, fixed_extra = _indexed_field_counts(ss)
    cap = ss.caps.max_fields
    if not fixed_extra and not any(n > cap for tag, n in counts.items() if tag not in FIXED_TAGS):
        return
    over = first_over_field_cap(ss, skip_fixed=True)
    if over is None:
        return
    _tag, n, cap = over
    raise MemNetError("limit_exceeded", f"fields|{n}/{cap}")


def _snapshot_emit_tag_map(ss: SessionStore) -> TagMap:
    """Widen SCHEMA with undeclared RAM keys so extras round-trip (MN-REQ-01.9)."""
    field_lists = effective_snapshot_fields(ss)
    max_fields = ss.caps.max_fields
    tags: dict[str, TagDef] = {}
    for tag, fields in field_lists.items():
        width = capped_field_count(tag, fields)
        if width > max_fields:
            raise MemNetError(
                "snapshot_unsaveable",
                f"{tag} nick=- fields|{width}/{max_fields}",
            )
        td = ss.tag_map.get(tag)
        if td is not None:
            tags[tag] = TagDef(tag=td.tag, fields=fields, kind=td.kind, index=list(td.index))
        else:
            tags[tag] = TagDef(tag=tag, fields=fields, kind="node")
    return TagMap(tags=tags)


def _snapshot_nicks(ss: SessionStore) -> dict[str, str]:
    used: set[str] = set()
    hid_to_nick: dict[str, str] = {}
    for rid in ss.store.write_order:
        rec = ss.store._by_hid.get(rid)
        if rec:
            hid_to_nick[rec.hid] = _snapshot_emit_nick(rec, used)
    return hid_to_nick


def _emit_one_record_line(
    ss: SessionStore,
    rec: Record,
    hid_to_nick: dict[str, str],
    emit_map: TagMap,
) -> str:
    """One record line exactly as snapshot save writes it (payload edges escaped)."""
    return emit_snapshot_record_line(*_record_line_values(ss, rec, hid_to_nick, emit_map))


def _record_line_values(
    ss: SessionStore,
    rec: Record,
    hid_to_nick: dict[str, str],
    emit_map: TagMap,
) -> tuple[str, list[str]]:
    """Tag and values of ``rec``'s snapshot record line.

    The values ``emit_record`` would join for a copy of ``rec`` with the
    canonical tag and the substituted fields, without making that copy (the
    session byte ledger calls this once per row on a load). On an EDG row the
    copy's ``edge_handle`` is its non-empty ``id``, so the id column is ``id``.
    """
    fields = dict(rec.fields)
    fields["id"] = hid_to_nick[rec.hid]
    if rec.tag == "EDG":
        if fields.get("relation"):
            # Fold a raw stored name (pre-fix store) to the standard one.
            fields["relation"] = standard_relation(fields["relation"])
        for key in ("src", "dist"):
            token = fields.get(key, "")
            if token in hid_to_nick:
                fields[key] = hid_to_nick[token]
    tag = _canonical_tag(ss, rec.tag)
    td = emit_map.get(tag)
    if td is None:
        if rec.tag == "EDG" and not fields["id"]:
            # Id-less edge: write the stored (empty) id, not the _elN display handle.
            raise MemNetError(
                "snapshot_unsaveable",
                f"{tag} nick=- no emit row",
            )
        values = [fields["id"]]
        values.extend(v for k, v in fields.items() if k != "id")
        return tag, values
    return tag, [fields.get(f, "") for f in td.fields]


def _emit_record_lines(
    ss: SessionStore,
) -> tuple[list[str], dict[str, str], TagMap]:
    emit_map = _snapshot_emit_tag_map(ss)
    hid_to_nick = _snapshot_nicks(ss)
    rec_lines: list[str] = []
    for rid in ss.store.write_order:
        rec = ss.store._by_hid.get(rid)
        if rec:
            rec_lines.append(_emit_one_record_line(ss, rec, hid_to_nick, emit_map))
    return rec_lines, hid_to_nick, emit_map


def refuse_mutate_line_cap(ss: SessionStore, hids: set[str], *, budget: bool = True) -> None:
    """Mutate: refuse when a written record's whole escaped line could not save.

    Measures the full record line (all fields) as snapshot save would emit it,
    so no accepted write makes a snapshot unsaveable. ``budget=False`` skips the
    session byte budget (bypass-path deletes shrink the session; MN-REQ-14.11).
    """
    if not hids:
        return
    from memnet.session_bytes import (
        _debug,
        _sync_view,
        assert_consistent,
        check_budget,
        ledger_for,
    )

    # MN-REQ-14.12: sync the byte ledger first (always, so its total stays exact).
    view = _sync_view(ss, hids)
    if view is not None:
        hid_to_nick, emit_map = view
    else:
        try:
            emit_map = _snapshot_emit_tag_map(ss)
        except MemNetError as exc:
            if exc.code == "snapshot_unsaveable":
                return  # fixed-tag width; save reports it
            raise
        hid_to_nick = _snapshot_nicks(ss)
    cap = ss.caps.max_line_bytes
    total = 0
    # The SCHEMA lines: a write can widen them (undeclared keys on a record).
    for line in tag_map_to_lines(emit_map):
        n = len(line.encode("utf-8"))
        if n > cap:
            raise MemNetError("limit_exceeded", f"line_bytes|{n}/{cap}")
        total += n
    # Edges are written with endpoint nicks, so a node write or rename changes
    # every incident edge line as well.
    store = ss.store
    check = set(hids)
    for hid in hids:
        check |= store._edges_by_src.get(hid, set())
        check |= store._edges_by_dist.get(hid, set())
    for hid in check:
        rec = store._by_hid.get(hid)
        if rec is None:
            continue
        n = len(_emit_one_record_line(ss, rec, hid_to_nick, emit_map).encode("utf-8"))
        if n > cap:
            raise MemNetError("limit_exceeded", f"line_bytes|{n}/{cap}")
    # An undeclared key adds a column to every row of its tag (an empty one still
    # costs a separator), so every row of a tag whose emitted columns changed since
    # the last accepted check must fit. The ledger's width index answers that; the
    # full re-measure runs when it cannot, and names the row on a refusal. Callers
    # roll a refused write back, so the widths are kept only when the check passes.
    ledger = ledger_for(ss)
    widths = {tag: _width_sig(td.fields) for tag, td in emit_map.tags.items()}
    prior = ledger.checked_widths
    changed = {t for t, sig in widths.items() if prior is None or prior.get(t) != sig}
    if changed:
        fit = view is not None and _widened_rows_fit(ss, ledger, changed, check, cap)
        if not fit:
            _refuse_widened_rows(ss, changed, check, hid_to_nick, emit_map, cap)
        elif _debug():
            try:
                _refuse_widened_rows(ss, changed, check, hid_to_nick, emit_map, cap)
            except MemNetError as exc:
                raise AssertionError(f"widening index drift: {exc.message}") from exc
    if budget:
        check_budget(ss, total, hid_to_nick, emit_map)
    elif view is not None and _debug():
        assert_consistent(ss)
    ledger.checked_widths = widths


def _widened_rows_fit(
    ss: SessionStore, ledger, changed: set[str], check: set[str], cap: int
) -> bool:
    """True when every row of the ``changed`` tags fits ``cap``, from the ledger.

    Plain rows come from the ledger's width index; rows holding undeclared keys
    (at most ``max_fields`` per tag) are emitted. False when a row may not fit or
    the index cannot tell: the caller then runs :func:`_refuse_widened_rows`.
    Rows in ``check`` were measured already.
    """
    for tag in changed:
        widest = ledger.widest_plain(tag)
        if widest is None or widest > cap:
            return False
    store = ss.store
    for hid, (tag, _key, _trails) in ledger.xtrail.items():
        if tag in changed and hid not in check:
            line = _emit_one_record_line(ss, store._by_hid[hid], ledger.nick, ledger._emit_map)
            if len(line.encode("utf-8")) > cap:
                return False
    return True


def _refuse_widened_rows(
    ss: SessionStore,
    changed: set[str],
    check: set[str],
    hid_to_nick: dict[str, str],
    emit_map: TagMap,
    cap: int,
) -> None:
    """The full re-measure: emit every row of the ``changed`` tags but ``check``."""
    store = ss.store
    for raw, bucket in store._by_tag.items():
        tag = _canonical_tag(ss, raw)
        if tag not in changed:
            continue
        for hid in bucket:
            rec = store._by_hid.get(hid)
            if rec is None or hid in check:
                continue
            line = _emit_one_record_line(ss, rec, hid_to_nick, emit_map)
            n = len(line.encode("utf-8"))
            if n > cap:
                raise MemNetError(
                    "limit_exceeded", f"line_bytes|{n}/{cap} {tag} nick={hid_to_nick[hid]}"
                )


def _width_sig(fields: list[str]) -> tuple:
    """What a tag's emitted columns contribute to every row's line length.

    The column multiset sets the separators and the repeated undeclared values;
    the first and last columns take the payload-edge escapes. Order otherwise
    does not change a length.
    """
    return (fields[0], fields[-1], tuple(sorted(fields))) if fields else ()


def _refuse_session_bytes(
    ss: SessionStore,
    hid_to_nick: dict[str, str],
    emit_map: TagMap,
    total: int,
    budget: int | None = None,
) -> None:
    """MN-REQ-14.10: refuse when the session's escaped snapshot line bytes
    (schema + record + edge lines, UTF-8) would exceed the budget (default: the
    write-time budget in force, :func:`effective_session_bytes`)."""
    if budget is None:
        budget = effective_session_bytes(ss)
    for rid in ss.store.write_order:
        rec = ss.store._by_hid.get(rid)
        if rec:
            total += len(_emit_one_record_line(ss, rec, hid_to_nick, emit_map).encode("utf-8"))
            if total > budget:
                break
    if total > budget:
        raise MemNetError("limit_exceeded", f"session_bytes|{total}/{budget}")


def effective_session_bytes(ss: SessionStore) -> int:
    """The byte budget in force: min(session override, MEMNET_MAX_SESSION_BYTES)."""
    override = ss.meta.max_session_bytes
    if override is None:
        return ss.caps.max_session_bytes
    return min(override, ss.caps.max_session_bytes)


def refuse_session_budget(ss: SessionStore) -> None:
    """MN-REQ-14.10/14.11: refuse when the whole session exceeds its byte budget.

    Used by save (the file would be over budget); the write-time check lives in
    :func:`refuse_mutate_line_cap`.
    """
    try:
        emit_map = _snapshot_emit_tag_map(ss)
    except MemNetError as exc:
        if exc.code == "snapshot_unsaveable":
            return  # save reports it
        raise
    total = sum(len(line.encode("utf-8")) for line in tag_map_to_lines(emit_map))
    # The process cap, not a session override: this guards that the file reloads, and
    # load checks the process cap (MN-REQ-05.6 keeps an over-override session saveable).
    budget = ss.caps.max_session_bytes
    _refuse_session_bytes(ss, _snapshot_nicks(ss), emit_map, total, budget)


def _refuse_emitted_budget(schema_lines: list[str], rec_sizes: list[int], budget: int) -> None:
    """:func:`refuse_session_budget` on lines save has already emitted.

    Same sum and message: every SCHEMA line, then record lines in write order up to
    and including the first one that takes the total over the budget.
    """
    total = sum(len(line.encode("utf-8")) for line in schema_lines)
    for n in rec_sizes:
        total += n
        if total > budget:
            break
    if total > budget:
        raise MemNetError("limit_exceeded", f"session_bytes|{total}/{budget}")


def refuse_snapshot_text_budget(map_lines: list[str], rec_lines: list[str], caps: Caps) -> None:
    """Load: refuse a snapshot whose stored SCHEMA + record lines exceed the budget."""
    budget = caps.max_session_bytes
    total = 0
    for line in (*map_lines, *rec_lines):
        total += len(line.encode("utf-8"))
        if total > budget:
            raise MemNetError("limit_exceeded", f"session_bytes|{total}/{budget}")


def _emit_checked(
    ss: SessionStore | FrozenSessionView, *, warn: bool, budget: bool
) -> tuple[str, int]:
    """The one snapshot emission path: live session or frozen view.

    Optional ``snapshot_schema_drop`` warnings, emit, format, the load checks and,
    with ``budget``, the process byte budget (MN-REQ-14.11), in that order. The
    load checks are the header lines reloading and every record line within the
    line and value caps; with ``MEMNET_DEBUG_SNAPSHOT_VERIFY=1``, the full reload
    check instead (every record line parsed back and compared).
    """
    if warn:
        for msg in snapshot_locator_schema_warnings(ss):
            emit_wrn("snapshot_schema_drop", msg)
    rec_lines, hid_to_nick, emit_map = _emit_record_lines(ss)
    head = _format_header(ss, emit_map)
    text = "\n".join([*head, *rec_lines]) + "\n"
    sizes = [len(line.encode("utf-8")) for line in rec_lines]
    if os.environ.get(ENV_DEBUG_VERIFY) == "1":
        _verify_emitted_snapshot(ss, text, hid_to_nick, emit_map)
    else:
        _verify_header(ss, head, emit_map)
        _refuse_record_caps(ss, sizes)
    if budget:
        # MN-REQ-14.11: a file over budget would not reload. Same check as
        # refuse_session_budget, counted on the lines already emitted above.
        _refuse_emitted_budget(tag_map_to_lines(emit_map), sizes, ss.caps.max_session_bytes)
    return text, len(rec_lines)


def _refuse_record_caps(ss: SessionStore | FrozenSessionView, sizes: list[int]) -> None:
    """The load caps a record line can fail that a re-parse is not needed to see.

    Line bytes, and value bytes on a line long enough to hold an over-cap value
    (MN-REQ-05.3). Same refusal as the full check. The rest of what load checks
    per line (id, tag, field count, codec) holds for every accepted write.
    """
    caps = ss.caps
    if max(sizes, default=0) <= min(caps.max_line_bytes, caps.max_value_bytes):
        return
    by_hid = ss.store._by_hid
    rows = [rec for rid in ss.store.write_order if (rec := by_hid.get(rid))]
    for rec, n in zip(rows, sizes, strict=True):
        try:
            if n > caps.max_line_bytes:
                raise MemNetError("limit_exceeded", f"line_bytes|{n}/{caps.max_line_bytes}")
            if n > caps.max_value_bytes:
                for val in rec.fields.values():
                    check_value_bytes(val, caps)
        except MemNetError as exc:
            raise MemNetError(
                "snapshot_unsaveable",
                f"{rec.tag} nick={_nick_of(rec)} {exc.code} {exc.message}",
            ) from exc


def snapshot_text(ss: SessionStore) -> str:
    return _emit_checked(ss, warn=False, budget=False)[0]


class _FrozenRow:
    """A row as emission reads it: hid, tag and a private copy of the fields."""

    __slots__ = ("hid", "tag", "fields")

    def __init__(self, hid: str, tag: str, fields: dict[str, str]) -> None:
        self.hid = hid
        self.tag = tag
        self.fields = fields


class _FrozenStore:
    """The part of :class:`MemStore` that snapshot emission reads, captured."""

    __slots__ = ("write_order", "_by_hid", "_nicknames", "_high_water", "_rows_non_law")

    def __init__(
        self,
        write_order: tuple[str, ...],
        by_hid: dict[str, _FrozenRow],
        nicknames: tuple[str, ...],
        high_water: dict[str, int],
        rows_non_law: int,
    ) -> None:
        self.write_order = write_order
        self._by_hid = by_hid
        self._nicknames = nicknames
        self._high_water = high_water
        self._rows_non_law = rows_non_law

    def live_nicknames(self) -> tuple[str, ...]:
        return self._nicknames

    def id_high_water(self) -> dict[str, int]:
        return dict(self._high_water)

    def row_count_non_law(self) -> int:
        return self._rows_non_law


class FrozenSessionView:
    """Copy-on-write capture of everything snapshot emission reads from a session.

    Built by :func:`capture_view` under the session lock; emitted by
    :func:`snapshot_text_from_view` after the lock is released. Nothing here
    points back into the live session: rows, fields, header and indexes read
    by emission are copies, so later writes (including in-place edits such as
    ``rename_id``) do not reach it. Read-only by convention; it has no
    ``mark_saved`` (a caller that persists marks the live session itself).
    """

    __slots__ = ("store", "tag_map", "caps", "meta", "acl", "relations", "decl")

    def __init__(
        self,
        store: _FrozenStore,
        tag_map: TagMap,
        caps: Caps,
        meta: SessionMeta,
        acl: SessionAcl,
        relations: frozenset[str],
        decl: Declaration,
    ) -> None:
        self.store = store
        self.tag_map = tag_map
        self.caps = caps
        self.meta = meta
        self.acl = acl
        self.relations = relations
        self.decl = decl


def capture_view(ss: SessionStore) -> FrozenSessionView:
    """Capture ``ss`` for an off-lock save. The caller holds the session lock.

    O(rows): one shallow ``dict`` copy per row (field values are ``str``), in
    ``write_order``. The cyclic GC is paused for the copy, as on load: every
    object built here is acyclic and lives until the emit.
    """
    store = ss.store
    by_hid = store._by_hid
    gc_was_on = gc.isenabled()
    gc.disable()
    try:
        rows: dict[str, _FrozenRow] = {}
        for rid in store.write_order:
            rec = by_hid.get(rid)
            if rec is not None and rid not in rows:
                rows[rid] = _FrozenRow(rec.hid, rec.tag, dict(rec.fields))
        frozen = _FrozenStore(
            tuple(store.write_order),
            rows,
            tuple(store.live_nicknames()),
            store.id_high_water(),
            store.row_count_non_law(),
        )
    finally:
        if gc_was_on:
            gc.enable()
    return FrozenSessionView(
        frozen,
        ss.tag_map.model_copy(deep=True),
        copy.copy(ss.caps),
        ss.meta.model_copy(),
        copy.deepcopy(ss.acl),
        frozenset(ss.relations),
        ss.decl.copy(),
    )


def snapshot_text_from_view(view: FrozenSessionView, *, warn: bool = True) -> str:
    """The text :func:`write_snapshot` would write for the session at capture time.

    Same checks, order, errors and messages as ``write_snapshot`` (warnings,
    load checks, byte budget); no file, no ``mark_saved``. ``warn=False``
    skips the ``snapshot_schema_drop`` lines (a caller with no reply stream).
    """
    return _emit_checked(view, warn=warn, budget=True)[0]


def _acl_line(acl: SessionAcl) -> str:
    payload = json.dumps(acl_to_dict(acl), sort_keys=True, separators=(",", ":"))
    return f"{_ACL_PREFIX}{payload}"


def _idhw_line(ss: SessionStore) -> str | None:
    """``#@IDHW:`` line when some prefix's high-water is above its max live suffix."""
    hw = ss.store.id_high_water()
    if not hw:
        return None
    live: dict[str, int] = {}
    for nick in ss.store.live_nicknames():
        split = _split_suffix(nick)
        if split is not None and split[1] > live.get(split[0], -1):
            live[split[0]] = split[1]
    if not any(n > live.get(prefix, -1) for prefix, n in hw.items()):
        return None
    return _IDHW_PREFIX + json.dumps(hw, sort_keys=True, separators=(",", ":"))


def _limits_of(meta: SessionMeta) -> dict[str, int | bool]:
    """The cap overrides set on a session; empty when it runs on the process caps."""
    out: dict[str, int | bool] = {k: v for k in _LIM_KEYS if (v := getattr(meta, k)) is not None}
    if meta.rows_raised:
        out[_LIM_RAISED] = True
    return out


def _lim_line(meta: SessionMeta) -> str | None:
    limits = _limits_of(meta)
    if not limits:
        return None
    return _LIM_PREFIX + json.dumps(limits, sort_keys=True, separators=(",", ":"))


def _parse_lim(lines: list[str]) -> dict[str, int | bool]:
    """Cap overrides from the ``#@LIM:`` line. Absent: {}.

    Fail closed on a malformed line: dropping it would silently loosen the session.
    Unknown keys are ignored (forward compatible).
    """
    for raw in lines:
        line = raw.strip()
        if not line.startswith(_LIM_PREFIX.rstrip()):
            continue
        try:
            data = json.loads(line.removeprefix(_LIM_PREFIX.rstrip()))
        except ValueError as exc:
            raise MemNetError("bad_snapshot", "malformed LIM line") from exc
        if not isinstance(data, dict):
            raise MemNetError("bad_snapshot", "malformed LIM line")
        out: dict[str, int | bool] = {}
        if _LIM_RAISED in data:
            if data[_LIM_RAISED] is not True:
                raise MemNetError("bad_snapshot", "malformed LIM line")
            out[_LIM_RAISED] = True
        for key in _LIM_KEYS:
            if key not in data:
                continue
            val = data[key]
            if not isinstance(val, int) or isinstance(val, bool) or val < 1:
                raise MemNetError("bad_snapshot", "malformed LIM line")
            out[key] = val
        return out
    return {}


def _process_cap(caps: Caps, key: str) -> int:
    return caps.max_rows if key == "max_rows" else caps.max_session_bytes


def _clamped_limits(limits: dict[str, int | bool], caps: Caps) -> dict[str, int | bool]:
    """Clamp loaded overrides to this process's caps, warning on each clamp.

    An opt-in the process cannot honour (ceiling off) is dropped, not kept: the
    load then refuses rows over the normal cap rather than loosen it.
    """
    out: dict[str, int | bool] = {}
    raised = bool(limits.get(_LIM_RAISED)) and raise_enabled(caps)
    if limits.get(_LIM_RAISED) and not raised:
        emit_wrn("limit_clamped", f"{_LIM_RAISED}|1/0")
    if raised:
        out[_LIM_RAISED] = True
    for key, val in limits.items():
        if key == _LIM_RAISED:
            continue
        assert isinstance(val, int)
        cap = caps.max_rows_raised if key == "max_rows" and raised else _process_cap(caps, key)
        if val > cap:
            emit_wrn("limit_clamped", f"{key}|{val}/{cap}")
            val = cap
        out[key] = val
    return out


def apply_limits(entry: SessionEntry, limits: dict[str, int | bool | None]) -> None:
    """Set the cap overrides on a session entry: meta and the store's row cap."""
    for key, val in limits.items():
        setattr(entry.meta, key, val)
    prime_row_cap(entry.store, entry.meta.max_rows, entry.meta.rows_raised)


def prime_row_cap(store: MemStore, row_cap: int | None, rows_raised: bool) -> None:
    """Put the row cap on a store. Load calls it before the rows go in, so load obeys it."""
    store.row_cap = row_cap
    store.rows_raised = rows_raised


def _parse_idhw(lines: list[str]) -> dict[str, int] | None:
    """High-water from the ``#@IDHW:`` line. Absent or malformed: None (ignored)."""
    for raw in lines:
        line = raw.strip()
        if not line.startswith(_IDHW_PREFIX.rstrip()):
            continue
        try:
            data = json.loads(line.removeprefix(_IDHW_PREFIX.rstrip()))
        except ValueError:
            return None
        if not isinstance(data, dict):
            return None
        return {
            k: v
            for k, v in data.items()
            if isinstance(k, str) and isinstance(v, int) and not isinstance(v, bool) and v >= 0
        }
    return None


def _format_header(ss: SessionStore, emit_map: TagMap) -> list[str]:
    """Every snapshot line before the first record line."""
    lines = [SNAPSHOT_MAGIC]
    m = ss.meta
    hw = "1" if m.has_writes else "0"
    modified = m.modified_at or "-"
    lines.append(
        f"@SNAP: {SNAPSHOT_FORMAT}|{m.session_id}|{m.created_at}|{m.expires_at}|"
        f"{m.ttl_minutes}|{hw}|{modified}"
    )
    lines.append(_acl_line(ss.acl))
    idhw = _idhw_line(ss)
    if idhw is not None:
        lines.append(idhw)
    lim = _lim_line(m)
    if lim is not None:
        lines.append(lim)
    lines.extend(record_decl.header_lines(ss.decl))
    lines.append(_SECTION_MAP)
    lines.extend(tag_map_to_lines(emit_map))
    lines.append(_SECTION_REL)
    for rel in sorted({standard_relation(r) for r in ss.relations}):
        validate_snapshot_relation(rel)
        lines.append(f"@REL: {rel}")
    lines.append(_SECTION_REC)
    return lines


def _verify_emitted_snapshot(
    ss: SessionStore,
    text: str,
    hid_to_nick: dict[str, str],
    emit_map: TagMap,
) -> None:
    """Refuse save if the formatted blob would not load as the same values."""
    used_nicks: set[str] = set()
    loaded_map, rec_lines = _verify_header(ss, split_snapshot_lines(text), emit_map)
    rec_iter = iter(rec_lines)
    for rid in ss.store.write_order:
        rec = ss.store._by_hid.get(rid)
        if not rec:
            continue
        try:
            line = next(rec_iter)
        except StopIteration as exc:
            raise MemNetError(
                "snapshot_unsaveable",
                f"{rec.tag} nick={_nick_of(rec)} missing emit row",
            ) from exc
        try:
            parsed = parse_line(
                line,
                loaded_map,
                ss.caps,
                used_nicks=used_nicks,
                keep_edge_id_less=True,
            )
        except MemNetError as exc:
            raise MemNetError(
                "snapshot_unsaveable",
                f"{rec.tag} nick={_nick_of(rec)} {exc.code} {exc.message}",
            ) from exc
        if rec.tag == "EDG" and rec.fields.get("relation"):
            validate_snapshot_relation(standard_relation(rec.fields["relation"]))
        want_id = hid_to_nick.get(rec.hid) or rec.fields.get("id") or ""
        keys = list(rec.fields.keys())
        if "id" not in keys:
            keys = ["id", *keys]
        for key in keys:
            raw = rec.fields.get(key, "")
            if key == "id":
                expected = want_id
            elif rec.tag == "EDG" and key in ("src", "dist"):
                expected = hid_to_nick.get(raw, raw)
            elif rec.tag == "EDG" and key == "relation":
                expected = standard_relation(raw)
            else:
                expected = raw
            got = parsed.fields.get(key, "")
            if got != expected:
                raise MemNetError(
                    "snapshot_unsaveable",
                    f"{rec.tag} nick={_nick_of(rec)} field={key}",
                )
    leftover = list(rec_iter)
    if leftover:
        raise MemNetError(
            "snapshot_unsaveable",
            f"extra emit rows {len(leftover)}",
        )


def _verify_header(
    ss: SessionStore, lines: list[str], emit_map: TagMap
) -> tuple[TagMap, list[str]]:
    """Refuse save if the ACL, LIM or SCHEMA lines would not load back as the session's.

    O(tags) on the header alone. Returns the reloaded tag map and the record lines.
    """
    reloaded_acl = _parse_acl(lines)
    if reloaded_acl is None or acl_to_dict(reloaded_acl) != acl_to_dict(ss.acl):
        raise MemNetError("snapshot_unsaveable", "acl not reloadable")
    if _parse_lim(lines) != _limits_of(ss.meta):
        raise MemNetError("snapshot_unsaveable", "limits not reloadable")
    _, map_lines, _, rec_lines = _parse_sections(lines)
    try:
        loaded_map = load_persisted_map_from_lines(map_lines, ss.caps)
    except MemNetError as exc:
        raise MemNetError(
            "snapshot_unsaveable",
            f"map {exc.code} {exc.message}",
        ) from exc
    loaded_map = _snapshot_row_map(loaded_map, map_lines)
    for tag, td in emit_map.tags.items():
        if tag in FIXED_TAGS and tag != "EDG":
            continue
        loaded = loaded_map.get(tag)
        if loaded is None or list(loaded.fields) != list(td.fields):
            raise MemNetError(
                "snapshot_unsaveable",
                f"{tag} nick=- schema not reloadable",
            )
    return loaded_map, rec_lines


def _snapshot_row_map(tag_map: TagMap, map_lines: list[str]) -> TagMap:
    """The tag map that parses a snapshot's record lines.

    ``tag_map`` with EDG widened when the SCHEMA EDG line is ``EDG_FIELDS``
    followed by optional edge keys (bind ports, carries, wire), each once, as
    save writes them. Any other SCHEMA EDG line is skipped as before, so the
    rows parse against the fixed EDG fields. The session keeps the fixed EDG;
    the optional keys load as row keys (:func:`_drop_empty_edge_keys`).
    """
    for raw in map_lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        tag, fields = parse_map_line(line)
        if tag != "EDG":
            continue
        base, extra = fields[: len(EDG_FIELDS)], fields[len(EDG_FIELDS) :]
        if (
            base != EDG_FIELDS
            or not extra
            or len(set(extra)) != len(extra)
            or not set(extra) <= EDG_OPTIONAL_FIELDS
        ):
            return tag_map
        tags = dict(tag_map.tags)
        tags["EDG"] = TagDef(tag="EDG", fields=list(fields), kind="edge")
        return TagMap(tags=tags)
    return tag_map


def _drop_empty_edge_keys(rec: Record) -> Record:
    """A loaded EDG row keeps only the optional edge keys it holds a value for,
    so it has the same keys the write gave it (load, restore, checkpoint verify)."""
    if rec.tag == "EDG":
        for key in EDG_OPTIONAL_FIELDS:
            if key in rec.fields and not rec.fields[key]:
                del rec.fields[key]
    return rec


def snapshot_locator_schema_warnings(ss: SessionStore) -> list[str]:
    """Extras persist by widening snapshot SCHEMA. Warn only if save cannot.

    Fixed-tag extras (EDG / PROXY) cannot widen; save refuses instead. The
    optional EDG keys (``EDG_OPTIONAL_FIELDS``) do widen, so they do not warn.
    """
    msgs: list[str] = []
    seen: set[tuple[str, str]] = set()
    for rid in ss.store.write_order:
        rec = ss.store._by_hid.get(rid)
        if not rec or rec.tag not in FIXED_TAGS:
            continue
        td = ss.tag_map.get(rec.tag)
        schema_fields = set(td.fields) if td else set()
        for key, val in rec.fields.items():
            if not val or key in schema_fields or not fixed_extra_refused(rec.tag, key):
                continue
            pair = (rec.tag, key)
            if pair in seen:
                continue
            seen.add(pair)
            msgs.append(f"{rec.tag}.{key} fixed_tag extra cannot persist")
    return msgs


def _snap_format_of(raw: bytes) -> int | None:
    """@SNAP version of a snapshot blob, or None when there is no readable @SNAP line."""
    for line in raw.decode("utf-8", errors="replace").splitlines():
        if line.startswith("@SNAP:"):
            head = line.removeprefix("@SNAP:").strip().split("|", 1)[0]
            return int(head) if head.isdigit() else None
    return None


def backup_v1_before_v2(path: Path) -> None:
    """Keep the format 1 bytes once, before the first format 2 write over them (MN-REQ-06.16).

    Only a file whose @SNAP version is 1 is copied, to ``<file>.v1.bak`` at
    mode 0600. An existing backup is never overwritten. Nothing is dual-written:
    the snapshot itself is always format 2. A failed backup raises, so the v1
    file is not replaced without its copy.
    """
    if not path.is_file():
        return
    bak = path.with_name(path.name + V1_BACKUP_SUFFIX)
    if bak.exists():
        return
    raw = path.read_bytes()
    if _snap_format_of(raw) != 1:
        return
    atomic_write_bytes(bak, raw)


def write_snapshot(ss: SessionStore, path: str | Path, *, trailer: str = "") -> int:
    """Write the snapshot atomically at mode 0600 (MN-REQ-06.16).

    ``trailer`` is appended after the verified body. The caller passes only
    ``#`` lines (the upgrade passport), which readers skip. A format 1 file
    at ``path`` is backed up once to ``<file>.v1.bak`` before it is replaced.
    """
    text, n_rec = _emit_checked(ss, warn=True, budget=True)
    dest = Path(path)
    try:
        backup_v1_before_v2(dest)
        atomic_write_bytes(dest, (text + trailer).encode("utf-8"))
    except OSError as exc:
        # A real I/O failure is a refused save, not an internal error. Eviction
        # and session save both see the typed refusal.
        raise MemNetError("snapshot_unsaveable", f"write failed: {exc.strerror or 'I/O'}") from exc
    touch_write(n_rec)
    ss.mark_saved()
    return ss.store.row_count_non_law()


def push_snapshot(ss: SessionStore, send: Callable[[str], None]) -> int:
    """Emit the verified snapshot text and hand it to ``send`` (the shared store, 06.27).

    Same text as ``write_snapshot``; nothing is written here. If ``send`` raises, the
    session is not marked saved.
    """
    text, n_rec = _emit_checked(ss, warn=True, budget=True)
    send(text)
    touch_write(n_rec)
    ss.mark_saved()
    return ss.store.row_count_non_law()


def _parse_sections(lines: list[str]) -> tuple[SessionMeta, list[str], list[str], list[str]]:
    if not lines or lines[0].strip() != SNAPSHOT_MAGIC:
        raise MemNetError("bad_snapshot", "expected memnet-snapshot-v1 header")
    snap_line = ""
    map_lines: list[str] = []
    rel_lines: list[str] = []
    rec_lines: list[str] = []
    section = ""
    for raw in lines[1:]:
        line = raw.strip()
        if not line:
            continue
        if line in (_SECTION_MAP, _SECTION_REL, _SECTION_REC):
            section = line
            continue
        if line.startswith("#"):
            continue
        if line.startswith("@SNAP:"):
            snap_line = line
            continue
        if section == _SECTION_MAP:
            map_lines.append(line)
        elif section == _SECTION_REL:
            rel_lines.append(line)
        elif section == _SECTION_REC:
            rec_lines.append(line)
    if not snap_line:
        raise MemNetError("bad_snapshot", "missing @SNAP line")
    meta, version = _parse_snap(snap_line)
    # Format 2 always carries the ACL line. Its absence is a corrupt file, not ACL off.
    if version >= 2 and not any(raw.strip().startswith(_ACL_PREFIX) for raw in lines):
        raise MemNetError("bad_snapshot", "format 2 snapshot is missing the #@ACL line")
    return meta, map_lines, rel_lines, rec_lines


def _parse_snap(line: str) -> tuple[SessionMeta, int]:
    payload = line.removeprefix("@SNAP:").strip()
    parts = payload.split("|")
    if len(parts) < 5:
        raise MemNetError("bad_snapshot", "malformed @SNAP line")
    version = int(parts[0])
    if version not in SUPPORTED_SNAPSHOT_FORMATS:
        raise MemNetError("bad_snapshot", f"unsupported snapshot version {version}")
    has_writes = len(parts) > 5 and parts[5] == "1"
    modified_at = parts[6] if len(parts) > 6 and parts[6] not in ("", "-") else None
    meta = SessionMeta(
        session_id=parts[1],
        created_at=parts[2],
        expires_at=parts[3],
        ttl_minutes=int(parts[4]),
        has_writes=has_writes,
        modified_at=modified_at,
    )
    return meta, version


def _parse_acl(lines: list[str]) -> SessionAcl | None:
    """Session ACL from the ``#@ACL:`` header line. None when the snapshot has none.

    A malformed line fails the load. Dropping it would silently turn ACL off.
    """
    for raw in lines:
        line = raw.strip()
        if not line.startswith(_ACL_PREFIX):
            continue
        try:
            data = json.loads(line.removeprefix(_ACL_PREFIX))
        except json.JSONDecodeError as exc:
            raise MemNetError("bad_snapshot", "malformed ACL line") from exc
        if not isinstance(data, dict):
            raise MemNetError("bad_snapshot", "ACL line must be an object")
        return acl_from_dict(data)
    return None


def _parse_relations(rel_lines: list[str]) -> set[str]:
    relations: set[str] = set()
    for line in rel_lines:
        if line.startswith("@REL:"):
            name = line.removeprefix("@REL:").strip()
            if name:
                relations.add(normalize_relation(name))
        elif line and not line.startswith("#"):
            relations.add(normalize_relation(line))
    return relations


def snapshot_session_id(path: str | Path) -> str | None:
    """The session id a snapshot file names; None when it cannot be read (load says why)."""
    try:
        text = Path(path).read_text(encoding="utf-8")
        return _parse_sections(split_snapshot_lines(text))[0].session_id
    except (OSError, UnicodeDecodeError, MemNetError):
        return None


def load_snapshot(
    path: str | Path,
    *,
    caps: Caps | None = None,
    ttl_minutes: int | None = None,
    keep_id: bool = False,
    hide_path: bool = False,
    preserve_clocks: bool = False,
    admit: Callable[[SessionEntry], None] | None = None,
) -> SessionStore:
    caps = caps or Caps()
    purge_expired(caps)
    try:
        text = Path(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        cwd = os.getcwd()
        if hide_path:
            raise MemNetError("snapshot_not_found", "expire_snap", exit_code=2) from None
        raise MemNetError(
            "snapshot_not_found",
            f"{path}|serve_cwd={cwd}",
            example=(
                "path is resolved on the memnet serve host; "
                "use a path visible there or stream via session_load_lines"
            ),
        ) from None
    except OSError as exc:
        cwd = os.getcwd()
        if hide_path:
            raise MemNetError("snapshot_io_error", "expire_snap", exit_code=2) from exc
        raise MemNetError(
            "snapshot_io_error",
            f"{type(exc).__name__}|{path}|serve_cwd={cwd}",
        ) from exc
    return load_snapshot_text(
        text,
        caps=caps,
        ttl_minutes=ttl_minutes,
        keep_id=keep_id,
        preserve_clocks=preserve_clocks,
        admit=admit,
    )


def _unbound(decl: record_decl.Declaration) -> record_decl.Declaration:
    """A copy of a declaration without its record: a copied session has none."""
    out = decl.copy()
    out.record, out.permanent = None, False
    return out


def load_snapshot_text(
    text: str,
    *,
    caps: Caps | None = None,
    ttl_minutes: int | None = None,
    keep_id: bool = False,
    preserve_clocks: bool = False,
    admit: Callable[[SessionEntry], None] | None = None,
) -> SessionStore:
    """Register the snapshot ``text`` as a session.

    ``admit`` sees the built, unregistered entry; it may change it or refuse the load.
    """
    caps = caps or Caps()
    lines = split_snapshot_lines(text)
    meta, map_lines, rel_lines, rec_lines = _parse_sections(lines)
    decl = record_decl.parse_header(lines)  # a malformed line fails the load
    if not keep_id:  # a new session is not the one its record names (MN-REQ-21.1)
        decl.record, decl.permanent = None, False
    map_lines, rec_lines, law_dropped = strip_law(map_lines, rec_lines)  # MN-REQ-16.2
    acl = _parse_acl(lines)
    limits = _clamped_limits(_parse_lim(lines), caps)
    refuse_snapshot_text_budget(map_lines, rec_lines, caps)  # MN-REQ-14.11
    tag_map = load_persisted_map_from_lines(map_lines, caps)
    relations = _parse_relations(rel_lines)
    if not relations:
        from memnet.session import _seed_relations

        relations = set(_seed_relations())

    session_id = meta.session_id if keep_id else f"mn_{secrets.token_hex(4)}"
    now = utc_now()
    ttl = ttl_minutes if ttl_minutes is not None else meta.ttl_minutes
    if ttl < 1 or ttl > 1440:
        raise MemNetError("bad_ttl", "ttl must be 1..1440")
    # A load is a touch with a fresh TTL (MN-REQ-05.5). Upgrade restore keeps its clocks.
    if preserve_clocks:
        created_at = meta.created_at
        expires_at = meta.expires_at
        modified_at = meta.modified_at
    else:
        created_at = now.isoformat().replace("+00:00", "Z")
        expires_at = (now + timedelta(minutes=ttl)).isoformat().replace("+00:00", "Z")
        modified_at = created_at
    new_meta = SessionMeta(
        session_id=session_id,
        created_at=created_at,
        expires_at=expires_at,
        ttl_minutes=ttl,
        has_writes=meta.has_writes,
        modified_at=modified_at,
        acl_enabled=bool(acl and acl.enabled),
    )
    store = MemStore(tag_map, caps)
    prime_row_cap(store, None, bool(limits.get(_LIM_RAISED)))  # override applies after load
    row_map = _snapshot_row_map(tag_map, map_lines)  # EDG widened by bind ports etc.
    used_nicks: set[str] = set()
    parsed = [
        _drop_empty_edge_keys(
            parse_line(line, row_map, caps, used_nicks=used_nicks, keep_edge_id_less=True)
        )
        for line in rec_lines
    ]
    store.load_snapshot_rows(parsed, relations=relations)
    idhw = _parse_idhw(lines)
    if idhw:
        store.raise_id_high_water(idhw)
    entry = SessionEntry(
        meta=new_meta,
        tag_map=tag_map,
        store=store,
        relations=relations,
        acl=acl,
        touch_seq=_next_touch_seq(),
        decl=decl,
    )
    apply_limits(entry, limits)
    if admit is not None:
        admit(entry)
    _seed_write_state(entry)
    claim_slot(caps)
    try:
        register_claimed(session_id, entry)
    except BaseException:
        release_claim()  # never registered: the slot goes back, the error goes up
        raise
    loaded = SessionStore(session_id, caps)
    loaded.restored = True
    _freeze_loaded_heap()
    notice_law_dropped(law_dropped)  # once per load, never per row (MN-REQ-16.3)
    return loaded


class _SourceWriteState(NamedTuple):
    """The source's synced ledger and settled stale index at capture, or clones of them."""

    store: MemStore
    gen: int  # store._by_hid.write_state_gen at capture
    ledger: SessionBytes | None
    stale: StaleIndex | None

    def clone(self) -> tuple[SessionBytes | None, StaleIndex | None] | None:
        """Clones of both as they were at capture; None if either moved meanwhile.

        Session copy runs this off the source lock, so a write may land meanwhile.
        Every change to either one first bumps ``write_state_gen``, so an unchanged
        value after the clones means neither moved under them.
        """
        try:
            ledger = self.ledger.clone() if self.ledger is not None else None
            stale = self.stale.copy() if self.stale is not None else None
        except RuntimeError:  # a change resized a dict or set mid-copy
            return None
        if self.store._by_hid.write_state_gen != self.gen:
            return None
        if self.ledger is not None and self.ledger._store is not self.store:
            return None
        return ledger, stale


def _capture_source(
    source_id: str, caps: Caps, caller: str | None, agent: str | None, *, clone: bool = False
) -> tuple[FrozenSessionView, _SourceWriteState]:
    """Freeze the copy source under its lock without touching it (MN-REQ-01.11).

    No TTL slide, no touch, no expire drop: a missing or overdue source is refused
    and left as it was. The caller needs pin_map on the source (same who-check).
    Also syncs the source's byte ledger and settles its stale index for the same
    rows, under the same lock; the caller clones them after the lock is released,
    or here under the lock with ``clone=True`` (then the returned state holds the
    clones and nothing else can move them).
    """
    from memnet.acl import check_permission
    from memnet.registry import get_entry
    from memnet.session import _session_is_expired, raise_session_miss

    if get_entry(source_id) is None:
        raise_session_miss(source_id, caps)
    ss = SessionStore(source_id, caps)
    with ss.lock(exclusive=True):
        if _session_is_expired(ss._entry):
            raise MemNetError("session_expired", "overdue", exit_code=2)
        check_permission(ss.acl, caller=caller, permission="pin_map", agent=agent)
        view = capture_view(ss)
        table = ss.store._by_hid
        ledger = _synced_ledger(ss)
        stale = table._stale if table._stale.settle(table) else None
        state = _SourceWriteState(ss.store, table.write_state_gen, ledger, stale)
        if clone:
            clones = state.clone() or (None, None)
            state = _SourceWriteState(ss.store, state.gen, *clones)
        return view, state


def _recapture_cloned(
    source_id: str,
    caps: Caps,
    caller: str | None,
    agent: str | None,
    first: FrozenSessionView,
) -> tuple[FrozenSessionView, SessionBytes | None, StaleIndex | None]:
    """A change moved the source while the copy cloned its write state off the lock.

    Capture again and clone under the lock (one more hold of the source lock),
    so the copy still takes the source's write state instead of building it from
    every row. A refusal now (the source closed, expired or its ACL changed)
    keeps the first capture, and the copy builds its write state from its rows.
    """
    try:
        view, state = _capture_source(source_id, caps, caller, agent, clone=True)
    except MemNetError:
        return first, None, None
    return view, state.ledger, state.stale


def _synced_ledger(ss: SessionStore) -> SessionBytes | None:
    """The source ledger, synced as a write would; None if not valid.

    An unbuilt, invalid or tainted ledger, or one marked for a full rebuild, is
    not rebuilt here under the source lock: the copy seeds its own off-lock.
    """
    ledger = getattr(ss._entry, "bytes_ledger", None)
    if ledger is None or not ledger.valid or ledger._store is not ss.store:
        return None
    if ss.store._dirty_all:
        return None
    try:
        ledger._sync(ss)
    except MemNetError:
        return None  # _sync invalidated it; the next write rebuilds and refuses
    return ledger if ledger.valid else None


def _entry_from_view(view: FrozenSessionView, caps: Caps) -> SessionEntry:
    """A new, unregistered entry holding the frozen graph under a new id and fresh clocks.

    Built from the view's own copies (rows, tag map, ACL), never through snapshot
    text: field order, hids, nicknames and write order stay exactly the source's.
    """
    src = view.store
    rows = [
        Record.model_construct(tag=row.tag, fields=row.fields, hid=row.hid)
        for row in src._by_hid.values()
    ]
    store = MemStore(view.tag_map, caps)
    store.load_copied_rows(rows, src.id_high_water())
    now = utc_now()
    created = now.isoformat().replace("+00:00", "Z")
    m = view.meta
    meta = SessionMeta(
        session_id=f"mn_{secrets.token_hex(4)}",
        created_at=created,
        expires_at=(now + timedelta(minutes=m.ttl_minutes)).isoformat().replace("+00:00", "Z"),
        ttl_minutes=m.ttl_minutes,
        has_writes=m.has_writes,
        modified_at=created,
        acl_enabled=view.acl.enabled,
        product=m.product,
    )
    entry = SessionEntry(
        meta=meta,
        tag_map=view.tag_map,
        store=store,
        relations=set(view.relations),
        acl=view.acl,
        touch_seq=_next_touch_seq(),
        decl=_unbound(view.decl),
    )
    apply_limits(entry, _limits_of(m))
    return entry


def copy_session(
    source_id: str,
    *,
    caps: Caps | None = None,
    caller: str | None = None,
    agent: str | None = None,
) -> SessionStore:
    """``session copy --from``: register an exact in-memory copy under a new id (MN-REQ-01.11).

    The new entry is built and checked privately (the checks a save runs: header
    reload, line and value caps, byte budget; the full reload check under
    ``MEMNET_DEBUG_SNAPSHOT_VERIFY=1``) and registered only after the checks pass; on
    any failure the claimed slot goes back and nothing is registered. The cap never
    evicts the source.
    """
    from memnet.upgrade import refuse_new_session

    refuse_new_session()
    caps = caps or Caps()
    view, source_state = _capture_source(source_id, caps, caller, agent)
    purge_expired(caps, keep=source_id)
    claim_slot(caps, keep=frozenset({source_id}))
    # Clone, build, check and seed make the copy's heap; nothing there is garbage
    # until the freeze below, which collects once (as capture and load already do).
    gc_was_on = gc.isenabled()
    gc.disable()
    try:
        clones = source_state.clone()
        del source_state
        if clones is None:
            view, ledger, stale = _recapture_cloned(source_id, caps, caller, agent, view)
        else:
            ledger, stale = clones
        entry = _entry_from_view(view, caps)
        built = FrozenSessionView(
            entry.store,
            entry.tag_map,
            caps,
            entry.meta,
            entry.acl,
            frozenset(entry.relations),
            entry.decl,
        )
        _emit_checked(built, warn=False, budget=True)
        _seed_write_state(entry, ledger, stale)
        register_claimed(entry.meta.session_id, entry)
    except BaseException:
        release_claim()  # never registered: the slot goes back, the error goes up
        raise
    finally:
        if gc_was_on:
            gc.enable()
    del view, built
    _freeze_loaded_heap()
    return SessionStore(entry.meta.session_id, caps)


def _seed_write_state(
    entry: SessionEntry, ledger: SessionBytes | None = None, stale: StaleIndex | None = None
) -> None:
    """Build the byte ledger and stale index now, while the new entry is private.

    Without this the first write after a load rebuilt both from every row
    (seconds at 100k rows). The ledger state equals the first sync's
    ``_rebuild``; the stale index is the same full build a first read runs.
    A row the ledger cannot emit leaves it unbuilt, so the first write
    rebuilds it and refuses exactly as before. Session copy passes clones
    of the source's state for the same rows; either one, when given, is
    adopted instead of built (the same state; tests compare field by field).
    """
    from memnet.session_bytes import ledger_for

    # Every object built here outlives the load; the freeze that follows collects
    # once, so a cyclic GC pass over the young load heap mid-build is pure cost.
    gc_was_on = gc.isenabled()
    gc.disable()
    try:
        if ledger is not None:
            ledger.adopt(entry)
            entry.bytes_ledger = ledger
        else:
            ledger = ledger_for(entry)
            try:
                ledger.seed(entry)
            except MemNetError:
                ledger.invalidate()
        if stale is not None:
            entry.store._by_hid._stale = stale
        else:
            entry.store._by_hid.stale_counts()
    finally:
        if gc_was_on:
            gc.enable()


def _freeze_loaded_heap() -> None:
    """Move what the finished load built out of the cyclic GC's view.

    A 100k-row session is about 0.58M GC-tracked objects; a full collection
    over them takes about 120 ms and lands inside reads as 1 s pin_map tails
    (M2 study, bench_gc.py). Frozen objects are still freed by refcount when
    the session closes; only cycles among them wait for process exit. Collect
    first so parse garbage is not frozen. Each later load freezes its own new
    objects (earlier frozen ones are not scanned again), so no unfreeze.
    """
    gc.collect()
    gc.freeze()


def materialise_snapshot_text(text: str, *, caps: Caps | None = None) -> SessionEntry:
    """Parse a snapshot into a store that is not registered.

    Checkpoint verify uses this throwaway store. It does not mint an id,
    slide clocks, or touch the live registry.
    """
    caps = caps or Caps()
    lines = split_snapshot_lines(text)
    meta, map_lines, rel_lines, rec_lines = _parse_sections(lines)
    map_lines, rec_lines, _ = strip_law(map_lines, rec_lines)  # no notice: a throwaway verify
    # Parsed so checkpoint-verify fails on a corrupt ACL line; the throwaway entry keeps it.
    acl = _parse_acl(lines)
    limits = _parse_lim(lines)  # a corrupt LIM line fails checkpoint-verify too
    tag_map = load_persisted_map_from_lines(map_lines, caps)
    relations = _parse_relations(rel_lines)
    if not relations:
        from memnet.session import _seed_relations

        relations = set(_seed_relations())
    store = MemStore(tag_map, caps)
    prime_row_cap(store, None, bool(limits.get(_LIM_RAISED)))  # override applies after load
    row_map = _snapshot_row_map(tag_map, map_lines)  # EDG widened by bind ports etc.
    used_nicks: set[str] = set()
    parsed = [
        _drop_empty_edge_keys(
            parse_line(line, row_map, caps, used_nicks=used_nicks, keep_edge_id_less=True)
        )
        for line in rec_lines
    ]
    store.load_snapshot_rows(parsed, relations=relations)
    idhw = _parse_idhw(lines)
    if idhw:
        store.raise_id_high_water(idhw)
    entry = SessionEntry(
        meta=meta,
        tag_map=tag_map,
        store=store,
        relations=relations,
        acl=acl,
        decl=record_decl.parse_header(lines),  # a corrupt line fails checkpoint-verify too
    )
    apply_limits(entry, dict(limits))
    return entry
