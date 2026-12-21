"""Incremental session byte budget (MN-REQ-14.12).

One :class:`SessionBytes` ledger per registry entry keeps the escaped snapshot
byte total (schema + every record line) so the write-time budget check costs
O(changed rows + incident edges) instead of re-emitting the whole session.

A record line is ``"@" + TAG + ": " + "|".join(escaped values over the emit
field list)``; its length is ``core + (k_T - 1)`` where ``k_T`` is the emit
field count of the tag. Field order does not change the length, and a key a
record lacks emits an empty value. ``collect_undeclared_extras`` lists an
undeclared key once per row holding it, so with ``m`` rows holding key ``x``
the emit list has ``x`` m times and each such row emits its ``x`` value m
times. ``core`` is therefore kept as ``base`` (the line without separators and
without undeclared values) plus ``m * value bytes`` per undeclared key, summed
per tag (``extra_bytes``), so widening or narrowing a tag costs O(1) per tag:

    total = schema + sum_T(tag_core[T] + sum_x m_T[x] * S_T[x] + c_T * N_T + tag_n[T] * (k_T - 1))

``c_T * N_T`` covers a declared tag without ``id`` in its fields: every row
emits its nick in each of the ``c_T`` id columns (``m_T["id"]``, or the one
column ``_append_id_column`` adds).

Emit escapes whitespace at the two ends of a payload (``wire.edge_escape_extra``).
The first column is declared or the nick, so its bytes stay in ``core``. The last
column moves when extras come and go, so ``core`` leaves its bytes out. ``btrail``
keeps, per row, what the last declared column would add, summed per tag in
``tag_btrail`` and counted while the tag has no extras. With extras, save's last
column is the last undeclared key of the tag's last row (write order) holding one,
or the ``id`` it appends. ``xtrail`` keeps, per row holding undeclared keys, its
last such key and what each of its undeclared values would add as the last column;
the emit map puts that key last, and ``tag_trail`` sums its escapes per tag. Rows
holding undeclared keys number at most ``max_fields`` per tag (each adds a column),
so this is O(max_fields) per tag when extras change. Declared columns are counted
with repeats (``_ndecl``): save writes a key once per row holding it, so a reloaded
SCHEMA can declare ``xx xx``.

The store marks changed hids in its dirty journal (``MemStore.mark_dirty``);
:meth:`SessionBytes._sync` drains it, re-emits the dirty rows plus every edge
incident to a row whose nick or presence changed (a hot node costs its degree),
and falls back to a full rebuild when the journal says so, the schema changed,
or the row count disagrees. Lines are emitted by ``snapshot._emit_one_record_line``
so relation folding, endpoint nick substitution and id-less edges match save.

For the widening line-cap check the ledger also keeps a width index of the
"plain" rows (no undeclared key, no fixed-tag extra): such a row's line is
``core + enick + (k_T - 1)`` plus its ``btrail`` while the last declared column
ends the line, so per tag one Counter of ``core + enick`` and one of
``core + enick + btrail`` give the longest plain line for any column count in
O(distinct widths). Rows holding undeclared keys number at most ``max_fields``
per tag; the check emits those.

The optional EDG keys (``fixed_tags.EDG_OPTIONAL_FIELDS``: bind ports, carries,
wire) are one column each, however many rows hold one (``collect_undeclared_extras``),
after ``EDG_FIELDS`` in first-seen order. So unlike an undeclared key, a row's
value counts once (``opt_bytes``), and only the column that ends the line takes a
trailing escape (``opt_trail`` of the key whose first holder came last,
``opt_min``). A row holding one is indexed as plain at an upper bound of its width
(its values plus the largest trailing escape any of them could take).

``snapshot`` is imported lazily: snapshot -> session -> registry -> here.
"""

from __future__ import annotations

import copy
import os
from collections import Counter
from typing import TYPE_CHECKING

from memnet.config import standard_relation
from memnet.exceptions import MemNetError
from memnet.fixed_tags import FIXED_TAGS, capped_field_count, fixed_extra_refused
from memnet.models import Record, TagDef, TagMap
from memnet.tag_map import leftover_wire_nick, tag_map_to_lines, validate_id
from memnet.wire import edge_escape_extra, emit_snapshot_record_line, escaped_utf8_len

if TYPE_CHECKING:
    from memnet.mem_store import MemStore
    from memnet.session import SessionStore

ENV_DEBUG = "MEMNET_DEBUG_SESSION_BYTES"  # "1" => every check also recounts and asserts equality

# Nick kinds: a valid ``id``, a minted leftover nick, or the empty id-less EDG nick.
_ID, _LEFT, _NONE = 0, 1, 2


def _debug() -> bool:
    return os.environ.get(ENV_DEBUG) == "1"


def _nick_for(rec: Record) -> tuple[str, int]:
    """Same nick as ``snapshot._snapshot_emit_nick`` when no leftover nick collides."""
    nick = rec.fields.get("id") or ""
    if nick:
        try:
            validate_id(nick)
            return nick, _ID
        except MemNetError:
            pass
    if rec.tag == "EDG":
        return "", _NONE
    return leftover_wire_nick(rec.hid, kind=rec.tag, used=set()), _LEFT


class SessionBytes:
    """Running escaped byte total of one session (see module doc)."""

    def __init__(self) -> None:
        self.valid = False
        self._store: MemStore | None = None
        # Per-tag emit width signature at the last accepted line-cap check
        # (snapshot.refuse_mutate_line_cap); None = unknown, re-measure every row.
        # Not part of _reset: a rebuild during that check must not lose it.
        self.checked_widths: dict[str, tuple] | None = None
        self._reset()

    def _reset(self) -> None:
        # Per hid.
        self.nick: dict[str, str] = {}
        self._nick_kind: dict[str, int] = {}
        # (canonical tag, undeclared keys but id, their escaped value bytes,
        #  has an undeclared id, fixed-tag extra, escaped nick bytes on a no-id tag)
        self.undecl: dict[str, tuple[str, tuple[str, ...], tuple[int, ...], bool, bool, int]] = {}
        self.core: dict[str, int] = {}
        self.ctag: dict[str, str] = {}
        self.btrail: dict[str, int] = {}  # edge escape bytes of the last declared value
        # hid -> (tag, last undeclared key, ((key, its edge escape bytes as the last column), ...))
        self.xtrail: dict[str, tuple[str, str, tuple[tuple[str, int], ...]]] = {}
        # Per canonical tag.
        self.tag_n: Counter[str] = Counter()
        self.tag_core: Counter[str] = Counter()
        self.extras: dict[str, dict[str, int]] = {}  # key -> rows holding it (m)
        self.extra_bytes: dict[str, Counter[str]] = {}  # key -> sum of escaped values (S)
        self.nick_bytes: Counter[str] = Counter()  # N_T for declared tags without id
        self.tag_btrail: Counter[str] = Counter()
        self.tag_trail: dict[str, int] = {}  # escapes of the undeclared column ending the line
        # Width index of plain rows: hid -> (core + enick, btrail); per tag, how
        # many rows have each width without and with the btrail (widest_plain).
        self.plain_w: dict[str, tuple[int, int]] = {}
        self.tag_widths: dict[str, Counter[int]] = {}
        self.tag_widths_bt: dict[str, Counter[int]] = {}
        self._no_id: frozenset[str] = frozenset()
        self._bases: dict[str, frozenset[str]] = {}
        self._ndecl: dict[str, int] = {}  # declared column count, repeats included
        # Nick bookkeeping for the leftover-collision taint.
        self.id_count: Counter[str] = Counter()
        self.leftover: Counter[str] = Counter()
        self.fixed_extra = 0
        # Optional EDG keys (module doc). hid -> ((key, escaped bytes, trailing
        # escape as the last column), ...) in the row's key order; key -> holder
        # hids, its first holder (write order, then key order in that row),
        # summed trailing escapes.
        self.opt: dict[str, tuple[tuple[str, int, int], ...]] = {}
        self.opt_holders: dict[str, set[str]] = {}
        self.opt_min: dict[str, tuple[int, int, str]] = {}  # (seq, column in row, hid)
        self.opt_trail: Counter[str] = Counter()
        self.opt_bytes = 0
        self._opt_last = ""  # optional key ending the EDG line in _emit_map ("" = none)
        self.schema_sig: tuple = ()
        self.n_seen = 0
        self._emit_map: TagMap | None = None
        self._schema_bytes = 0
        self._tainted = False

    def clone(self) -> SessionBytes:
        """A copy of this ledger that shares nothing mutable with it.

        Session copy takes the source's state under the source lock instead of
        seeding the new entry (same rows, hids and nicks); :meth:`adopt` binds it.
        Every attribute is copied, so a field added to ``__init__`` or ``_reset``
        comes along; tests compare a clone with :meth:`seed` field by field.
        """
        new = copy.copy(self)
        for name, value in vars(self).items():
            if isinstance(value, (dict, set, list)):
                setattr(new, name, copy.copy(value))
        new.extras = {tag: dict(refs) for tag, refs in self.extras.items()}
        new.extra_bytes = {tag: Counter(sums) for tag, sums in self.extra_bytes.items()}
        new.tag_widths = {tag: Counter(w) for tag, w in self.tag_widths.items()}
        new.tag_widths_bt = {tag: Counter(w) for tag, w in self.tag_widths_bt.items()}
        new.opt_holders = {key: set(hids) for key, hids in self.opt_holders.items()}
        emit_map = self._emit_map  # read once: session copy clones off the source lock
        if emit_map is not None:
            new._emit_map = emit_map.model_copy(deep=True)
        return new

    def adopt(self, ss) -> None:
        """Bind a :meth:`clone` to ``ss``, a new entry holding the source's rows.

        Leaves the state :meth:`seed` would build: the entry's store, an empty
        dirty journal and every emitted width marked checked (the copy's reload
        check measured every line against the caps in force).
        """
        _changing(ss.store)
        self._store = ss.store
        ss.store.drain_dirty()
        if self.valid:
            self._mark_widths_checked()

    def _mark_widths_checked(self) -> None:
        sig = _snap()._width_sig
        self.checked_widths = {tag: sig(td.fields) for tag, td in self._emit_map.tags.items()}

    def invalidate(self) -> None:
        """The next sync does a full rebuild."""
        _changing(self._store)
        self.valid = False
        if self._store is not None:
            self._store._dirty_all = True

    # --- sync ------------------------------------------------------------

    def _sync(self, ss: SessionStore, hids=()) -> None:
        _changing(self._store)
        _changing(ss.store)
        try:
            self._sync_body(ss, hids)
        except BaseException:
            # The journal is already drained: never keep a half-updated ledger.
            self.invalidate()
            raise

    def _sync_body(self, ss: SessionStore, hids) -> None:
        store = ss.store
        if store is not self._store:
            self._store = store
            self.valid = False
        dirty, dirty_all = store.drain_dirty()
        sig = tuple((tag, tuple(td.fields)) for tag, td in ss.tag_map.tags.items())
        if not self.valid or dirty_all or sig != self.schema_sig:
            self._rebuild(ss, sig)
            return
        dirty.update(hids)
        if dirty:
            self._apply(ss, dirty)
        if self.valid and len(store._by_hid) != self.n_seen:
            self._rebuild(ss, sig)

    def _rebuild(self, ss: SessionStore, sig: tuple) -> None:
        self._reset()
        self.schema_sig = sig
        tags = ss.tag_map.tags
        self._bases = {tag: frozenset(td.fields) for tag, td in tags.items()}
        self._ndecl = {tag: len(td.fields) for tag, td in tags.items()}
        self._no_id = frozenset(
            tag for tag, td in tags.items() if "id" not in td.fields and tag not in FIXED_TAGS
        )
        store = ss.store
        order = [rid for rid in store.write_order if rid in store._by_hid]
        for rid in order:
            self._set_meta(ss, rid, store._by_hid[rid])
        self._tainted = any(n > 1 or self.id_count[nick] for nick, n in self.leftover.items() if n)
        self.n_seen = len(self.nick)
        # A leftover nick collision needs the ``used``-order bump: full path, rebuild next sync.
        self.valid = not self._tainted
        if self._tainted:
            return
        emit_map = self._refresh_emit_map(ss)
        for rid in order:
            self._set_line(ss, rid, store._by_hid[rid], emit_map)

    def seed(self, ss) -> None:
        """Build at load the state the first sync's ``_rebuild`` would build.

        Snapshot load calls this once on the new entry, so the first write after
        a load syncs incrementally instead of re-emitting every row. Same dicts,
        counters and flags as ``_rebuild`` (tests compare them field by field);
        the per-tag and per-key-set work is memoised, and each line's length is
        measured over the same values ``snapshot._emit_one_record_line`` joins.
        ``ss`` needs ``tag_map`` and ``store`` (the registry entry will do).
        """
        store = ss.store
        _changing(store)
        self._store = store
        store.drain_dirty()
        tag_map = ss.tag_map
        sig = tuple((tag, tuple(td.fields)) for tag, td in tag_map.tags.items())
        self._reset()
        self.schema_sig = sig
        tags = tag_map.tags
        self._bases = bases = {tag: frozenset(td.fields) for tag, td in tags.items()}
        self._ndecl = {tag: len(td.fields) for tag, td in tags.items()}
        self._no_id = no_id = frozenset(
            tag for tag, td in tags.items() if "id" not in td.fields and tag not in FIXED_TAGS
        )
        by_hid = store._by_hid
        order = [rid for rid in store.write_order if rid in by_hid]
        canonical = _snap()._canonical_tag
        nick_of, kind_of, undecl = self.nick, self._nick_kind, self.undecl
        id_count, leftover, nick_bytes = self.id_count, self.leftover, self.nick_bytes
        tag_info: dict[str, tuple[str, frozenset[str], bool]] = {}
        key_info: dict[tuple[str, tuple[str, ...]], tuple[tuple[str, ...], bool, bool]] = {}
        extra_rows: list[str] = []
        for rid in order:
            rec = by_hid[rid]
            fields = rec.fields
            raw_tag = rec.tag
            nick, kind = _nick_for(rec)
            nick_of[rid] = nick
            kind_of[rid] = kind
            if kind == _ID:
                id_count[nick] += 1
            elif kind == _LEFT:
                leftover[nick] += 1
            info = tag_info.get(raw_tag)
            if info is None:
                canon = canonical(ss, raw_tag)
                td = tag_map.get(canon)
                base = bases.get(td.tag) or frozenset(td.fields) if td else frozenset(("id",))
                fixed_tag = canon in FIXED_TAGS or raw_tag in FIXED_TAGS
                info = tag_info[raw_tag] = (canon, base, fixed_tag)
            canon, base, fixed_tag = info
            shape = (raw_tag, tuple(fields))
            kinfo = key_info.get(shape)
            if kinfo is None:
                keys = [k for k in fields if k not in base]
                fixed = bool(keys) and fixed_tag and _refused(canon, keys)
                optional = () if fixed or not fixed_tag else tuple(keys)
                if optional:
                    keys = []
                has_id = "id" in keys
                if has_id:
                    keys.remove("id")
                kinfo = key_info[shape] = (tuple(keys), has_id, fixed, optional)
            keys, has_id, fixed, optional = kinfo
            values = tuple(escaped_utf8_len(fields[k]) for k in keys) if keys and not fixed else ()
            enick = escaped_utf8_len(nick) if canon in no_id else 0
            undecl[rid] = (canon, keys, values, has_id, fixed, enick)
            if fixed:
                self.fixed_extra += 1
                continue
            if optional:
                self._add_opt(rid, rec, optional, by_hid._seq.get(rid, -1))
            nick_bytes[canon] += enick
            if keys or has_id:
                self._mark_xtrail(rid, canon, rec, base)
                extra_rows.append(rid)
        for rid in extra_rows:  # rare: undeclared keys, same counts as _set_meta
            canon, keys, values, has_id, _fixed, _enick = undecl[rid]
            refs = self.extras.setdefault(canon, {})
            sums = self.extra_bytes.setdefault(canon, Counter())
            for key, n in zip(keys, values, strict=True):
                refs[key] = refs.get(key, 0) + 1
                sums[key] += n
            if has_id:
                refs["id"] = refs.get("id", 0) + 1
        self._tainted = any(n > 1 or id_count[nick] for nick, n in leftover.items() if n)
        self.n_seen = len(nick_of)
        self.valid = not self._tainted
        if self._tainted:
            return
        emit_map = self._refresh_emit_map(ss)
        self._seed_lines(ss, order, emit_map)
        # Load checked every line against the caps in force: these widths are safe.
        self._mark_widths_checked()

    def _seed_lines(self, ss, order: list[str], emit_map: TagMap) -> None:
        """``_set_line`` for every row in ``order``, without a per-row record copy.

        The values are the ones ``snapshot._emit_one_record_line`` hands to
        ``emit_record_line``: ``"@" + tag + ": "`` then each value escaped and
        joined with ``|``. Escaping the raw ``"|".join(values)`` instead costs one
        extra byte per separator (``|`` escapes to two), so the line length is
        ``prefix + escaped_utf8_len(raw) - (len(values) - 1)``.
        """
        by_hid = ss.store._by_hid
        nick_of, undecl = self.nick, self.undecl
        core_of, ctag = self.core, self.ctag
        tag_n, tag_core = self.tag_n, self.tag_core
        relation_memo: dict[str, str] = {}
        # canon -> (emit fields or None, prefix bytes, k - 1,
        #           indexes of the id, src/dist and relation columns)
        plan: dict[str, tuple] = {}
        for rid in order:
            rec = by_hid[rid]
            entry = undecl[rid]
            if entry[4]:
                continue  # fixed-tag key: no line, as _set_line
            tag = entry[0]
            p = plan.get(tag)
            if p is None:
                td = emit_map.get(tag)
                efields = list(td.fields) if td is not None else None
                cols = efields or ()
                p = plan[tag] = (
                    efields,
                    len(f"@{tag}: ".encode()),
                    self._k(tag) - 1,
                    [i for i, f in enumerate(cols) if f == "id"],
                    [i for i, f in enumerate(cols) if f in ("src", "dist")],
                    [i for i, f in enumerate(cols) if f == "relation"],
                )
            efields, prefix, seps, id_cols, end_cols, rel_cols = p
            fields = rec.fields
            nick = nick_of[rid]
            if efields is None:
                values = self._seed_values_unmapped(rec, nick, tag)
            else:
                get = fields.get
                values = [get(f, "") for f in efields]
                for i in id_cols:
                    values[i] = nick
                if rec.tag == "EDG":
                    # Same folds as the record copy save emits: relation, end nicks.
                    for i in rel_cols:
                        rel = values[i]
                        if rel:
                            std = relation_memo.get(rel)
                            if std is None:
                                std = relation_memo[rel] = standard_relation(rel)
                            values[i] = std
                    for i in end_cols:
                        token = values[i]
                        values[i] = nick_of.get(token, token)
            core = prefix + escaped_utf8_len("|".join(values)) - (len(values) - 1) - seps
            if entry[1] or entry[5]:
                core -= self._extra_line_bytes(rid)
            opt = self.opt.get(rid)
            if opt is not None:
                core -= sum(n for _key, n, _trail in opt)  # no edge escape in core here
            lead, _trail = edge_escape_extra(values)
            core += lead
            core_of[rid] = core
            ctag[rid] = tag
            tag_n[tag] += 1
            tag_core[tag] += core
            self._set_btrail(rid, tag, values)
            self._index_width(rid, tag, core)

    def _seed_values_unmapped(self, rec: Record, nick: str, tag: str) -> list[str]:
        """Line values of a row whose tag has no emit row (``emit_record``'s fallback)."""
        fields = dict(rec.fields)
        fields["id"] = nick
        if rec.tag == "EDG":
            if not nick:
                raise MemNetError("snapshot_unsaveable", f"{tag} nick=- no emit row")
            if fields.get("relation"):
                fields["relation"] = standard_relation(fields["relation"])
            for key in ("src", "dist"):
                token = fields.get(key, "")
                if token in self.nick:
                    fields[key] = self.nick[token]
        return [nick, *(v for k, v in fields.items() if k != "id")]

    def _apply(self, ss: SessionStore, dirty: set[str]) -> None:
        store = ss.store
        by_hid = store._by_hid
        todo = set(dirty)
        seen: set[str] = set()
        lines: set[str] = set()
        while todo:
            hid = todo.pop()
            seen.add(hid)
            lines.add(hid)
            if not self._update_meta(ss, hid, by_hid.get(hid)):
                continue
            # Edge lines embed endpoint nicks.
            for eid in (*store._edges_by_src.get(hid, ()), *store._edges_by_dist.get(hid, ())):
                lines.add(eid)
                if eid not in seen and eid not in self.nick and eid in by_hid:
                    todo.add(eid)
        self.n_seen = len(self.nick)
        if any(self._collides(hid) for hid in seen):
            self._tainted = True
            self.valid = False  # leftover nick collision: full path; next sync rebuilds
            return
        emit_map = self._refresh_emit_map(ss)
        for hid in lines:
            self._drop_line(hid)
            rec = by_hid.get(hid)
            if rec is not None and hid in self.nick:
                self._set_line(ss, hid, rec, emit_map)

    def _collides(self, hid: str) -> bool:
        kind = self._nick_kind.get(hid)
        if kind is None or kind == _NONE:
            return False
        nick = self.nick[hid]
        if kind == _ID:
            return self.leftover[nick] > 0
        return self.leftover[nick] > 1 or self.id_count[nick] > 0

    # --- per-row state -----------------------------------------------------

    def _update_meta(self, ss, hid: str, rec: Record | None) -> bool:
        """Replace hid's nick/extras entries. True when its nick or presence changed."""
        old = self.nick.get(hid)
        if old is not None:
            self._drop_meta(hid)
        if rec is None:
            return old is not None
        self._set_meta(ss, hid, rec)
        return self.nick[hid] != old

    def _set_meta(self, ss, hid: str, rec: Record) -> None:
        nick, kind = _nick_for(rec)
        self.nick[hid] = nick
        self._nick_kind[hid] = kind
        if kind == _ID:
            self.id_count[nick] += 1
        elif kind == _LEFT:
            self.leftover[nick] += 1
        canon = _snap()._canonical_tag(ss, rec.tag)
        td = ss.tag_map.get(canon)
        base = self._bases.get(td.tag) or frozenset(td.fields) if td else frozenset(("id",))
        keys = [k for k in rec.fields if k not in base]
        fixed_tag = canon in FIXED_TAGS or rec.tag in FIXED_TAGS
        fixed = bool(keys) and fixed_tag and _refused(canon, keys)
        optional = () if fixed or not fixed_tag else tuple(keys)
        if optional:
            keys = []
        has_id = "id" in keys
        if has_id:
            keys.remove("id")
        values = tuple(escaped_utf8_len(rec.fields[k]) for k in keys) if not fixed else ()
        enick = escaped_utf8_len(nick) if canon in self._no_id else 0
        self.undecl[hid] = (canon, tuple(keys), values, has_id, fixed, enick)
        if fixed:
            self.fixed_extra += 1
            return
        if optional:
            self._add_opt(hid, rec, optional, ss.store._by_hid._seq.get(hid, -1))
        self.nick_bytes[canon] += enick
        if not keys and not has_id:
            return
        self._mark_xtrail(hid, canon, rec, base)
        refs = self.extras.setdefault(canon, {})
        sums = self.extra_bytes.setdefault(canon, Counter())
        for key, n in zip(keys, values, strict=True):
            refs[key] = refs.get(key, 0) + 1
            sums[key] += n
        if has_id:
            refs["id"] = refs.get("id", 0) + 1
        self._emit_map = None  # k_T and the SCHEMA line changed

    def _drop_meta(self, hid: str) -> None:
        nick = self.nick.pop(hid)
        kind = self._nick_kind.pop(hid)
        if kind == _ID:
            self.id_count[nick] -= 1
        elif kind == _LEFT:
            self.leftover[nick] -= 1
        canon, keys, values, has_id, fixed, enick = self.undecl.pop(hid)
        self.xtrail.pop(hid, None)
        if fixed:
            self.fixed_extra -= 1
            return
        if hid in self.opt:
            self._drop_opt(hid)
        self.nick_bytes[canon] -= enick
        if not keys and not has_id:
            return
        refs = self.extras[canon]
        sums = self.extra_bytes[canon]
        for key, n in zip(keys, values, strict=True):
            sums[key] -= n
            refs[key] -= 1
            if not refs[key]:
                del refs[key], sums[key]
        if has_id:
            refs["id"] -= 1
            if not refs["id"]:
                del refs["id"]
        if not refs:
            del self.extras[canon], self.extra_bytes[canon]
        self._emit_map = None

    def _extra_line_bytes(self, hid: str) -> int:
        """Bytes of hid's undeclared values (and no-id nick columns) on its line."""
        canon, keys, values, _has_id, _fixed, enick = self.undecl[hid]
        refs = self.extras.get(canon, {})
        n = sum(refs[key] * v for key, v in zip(keys, values, strict=True))
        if enick:
            n += (refs.get("id") or 1) * enick
        return n

    def _add_opt(self, hid: str, rec: Record, keys: tuple[str, ...], seq: int) -> None:
        """Count ``hid``'s optional EDG keys (module doc)."""
        entry = []
        for pos, key in enumerate(keys):
            value = rec.fields[key]
            trail = edge_escape_extra(["", value])[1] if value[-1:].isspace() else 0
            entry.append((key, escaped_utf8_len(value), trail))
            self.opt_bytes += entry[-1][1]
            if trail:
                self.opt_trail[key] += trail
            holders = self.opt_holders.get(key)
            if holders is None:
                self.opt_holders[key] = {hid}
                self.opt_min[key] = (seq, pos, hid)
                self._emit_map = None  # a new EDG column
                continue
            holders.add(hid)
            if (seq, pos) < self.opt_min[key][:2]:
                self.opt_min[key] = (seq, pos, hid)
                self._emit_map = None  # column order may change
        self.opt[hid] = tuple(entry)

    def _drop_opt(self, hid: str) -> None:
        for key, n, trail in self.opt.pop(hid):
            self.opt_bytes -= n
            if trail:
                self.opt_trail[key] -= trail
                if not self.opt_trail[key]:
                    del self.opt_trail[key]
            holders = self.opt_holders[key]
            holders.discard(hid)
            if not holders:
                del self.opt_holders[key], self.opt_min[key]
                self._emit_map = None  # the EDG column goes
            elif self.opt_min[key][2] == hid:
                seq = self._store._by_hid._seq
                self.opt_min[key] = min(
                    (seq.get(h, -1), [k for k, _n, _t in self.opt[h]].index(key), h)
                    for h in holders
                )
                self._emit_map = None  # column order may change

    def _opt_line_bytes(self, hid: str) -> int:
        """Bytes of hid's optional EDG values plus the trailing escape its line takes."""
        last = self._opt_last
        return sum(n + (trail if key == last else 0) for key, n, trail in self.opt[hid])

    def _set_line(self, ss, hid: str, rec: Record, emit_map: TagMap) -> None:
        if self.undecl[hid][4]:
            # A fixed-tag key save refuses (not an optional EDG key): the ledger is
            # not exact while such a row exists (``_total`` is None) and callers
            # take the full path, where save's refusal is reported.
            return
        tag, values = _snap()._record_line_values(ss, rec, self.nick, emit_map)
        line = emit_snapshot_record_line(tag, values)
        _lead, trail = edge_escape_extra(values)
        core = len(line.encode("utf-8")) - (self._k(tag) - 1) - self._extra_line_bytes(hid) - trail
        if hid in self.opt:
            # _opt_line_bytes counts the trailing escape too: add back what trail took.
            core -= self._opt_line_bytes(hid) - trail
        self.core[hid] = core
        self.ctag[hid] = tag
        self.tag_n[tag] += 1
        self.tag_core[tag] += core
        self._set_btrail(hid, tag, values)
        self._index_width(hid, tag, core)

    def _set_btrail(self, hid: str, tag: str, values: list[str]) -> None:
        """Edge escape bytes the last declared value adds when it ends the line."""
        nb = max(1, self._ndecl.get(tag, 1))
        if not values[nb - 1][-1:].isspace():
            return
        n = edge_escape_extra(values[:nb])[1]
        if n:
            self.btrail[hid] = n
            self.tag_btrail[tag] += n

    def _index_width(self, hid: str, tag: str, core: int) -> None:
        _canon, keys, _values, has_id, fixed, enick = self.undecl[hid]
        if keys or has_id or fixed:
            return  # widest_plain's caller emits these rows
        w = core + enick
        bt = self.btrail.get(hid, 0)
        opt = self.opt.get(hid)
        if opt is not None:
            # An upper bound: the line's trailing escape depends on the column order.
            w += sum(n for _key, n, _trail in opt) + max(trail for _key, _n, trail in opt)
        self.plain_w[hid] = (w, bt)
        self.tag_widths.setdefault(tag, Counter())[w] += 1
        self.tag_widths_bt.setdefault(tag, Counter())[w + bt] += 1

    def _mark_xtrail(self, hid: str, canon: str, rec: Record, base) -> None:
        keys = [k for k in rec.fields if k not in base]
        # As the last of two or more columns: only the trailing escape counts.
        trails = tuple(
            (k, n) for k in keys if k != "id" and (n := edge_escape_extra(["", rec.fields[k]])[1])
        )
        self.xtrail[hid] = (canon, keys[-1], trails)

    def _drop_line(self, hid: str) -> None:
        core = self.core.pop(hid, None)
        if core is None:
            return
        tag = self.ctag.pop(hid)
        self.tag_n[tag] -= 1
        self.tag_core[tag] -= core
        n = self.btrail.pop(hid, 0)
        if n:
            self.tag_btrail[tag] -= n
        plain = self.plain_w.pop(hid, None)
        if plain is not None:
            w, bt = plain
            _uncount(self.tag_widths, tag, w)
            _uncount(self.tag_widths_bt, tag, w + bt)

    # --- per-tag state -----------------------------------------------------

    def _k(self, tag: str) -> int:
        td = self._emit_map.tags.get(tag) if self._emit_map is not None else None
        return len(td.fields) if td is not None else 1

    def _refresh_emit_map(self, ss: SessionStore) -> TagMap:
        """Same TagDefs as ``snapshot._snapshot_emit_tag_map`` in O(#tags + extras).

        Extras order may differ from first-seen except at the end: the key save
        writes last is last, since its value takes the trailing edge escape.
        """
        if self._emit_map is not None:
            return self._emit_map
        append_id = _snap()._append_id_column
        seq = ss.store._by_hid._seq
        last: dict[str, tuple[int, str]] = {}
        for hid, (tag, key, _trails) in self.xtrail.items():
            at = seq.get(hid, -1)
            if tag not in last or at > last[tag][0]:
                last[tag] = (at, key)
        extras: dict[str, list[str]] = {}
        for tag, refs in self.extras.items():
            keys = [key for key, m in refs.items() for _ in range(m)]
            if tag in last:
                keys.remove(last[tag][1])
                keys.append(last[tag][1])
            extras[tag] = keys
        # Optional EDG keys: one column each, in first-seen order (collect_undeclared_extras).
        optional = sorted(self.opt_min, key=lambda key: self.opt_min[key][:2])
        if optional:
            extras.setdefault("EDG", []).extend(optional)
        self._opt_last = optional[-1] if optional else ""
        fields_by_tag: dict[str, list[str]] = {}
        for tag, td in ss.tag_map.tags.items():
            fields_by_tag[tag] = append_id(tag, list(td.fields) + extras.get(tag, []))
        for tag, extra in extras.items():
            if tag in fields_by_tag or not extra:
                continue
            fields_by_tag[tag] = append_id(tag, ["id", *extra])
        tags: dict[str, TagDef] = {}
        for tag, fields in fields_by_tag.items():
            td = ss.tag_map.get(tag)
            if td is not None:
                tags[tag] = TagDef(tag=td.tag, fields=fields, kind=td.kind, index=list(td.index))
            else:
                tags[tag] = TagDef(tag=tag, fields=fields, kind="node")
        self._emit_map = TagMap(tags=tags)
        self.tag_trail = {}
        for tag, _key, trails in self.xtrail.values():
            n = sum(b for key, b in trails if key == tags[tag].fields[-1])
            if n:
                self.tag_trail[tag] = self.tag_trail.get(tag, 0) + n
        self._schema_bytes = sum(
            len(line.encode("utf-8")) for line in tag_map_to_lines(self._emit_map)
        )
        return self._emit_map

    def widest_plain(self, tag: str) -> int | None:
        """Longest record line among ``tag``'s plain rows under the current emit map.

        0 when the tag has no plain row; None when the index cannot tell (a no-id
        tag whose nick fills two or more ``id`` columns). Call after a sync that
        left the ledger exact (:func:`_sync_view` not None).
        """
        refs = self.extras.get(tag) or {}
        if tag in self._no_id and refs.get("id", 0) > 1:
            return None
        k = self._k(tag)
        td = self._emit_map.tags.get(tag)
        last_declared = td is None or len(td.fields) == self._ndecl.get(tag, 1)
        widths = (self.tag_widths_bt if last_declared else self.tag_widths).get(tag)
        return max(widths) + k - 1 if widths else 0

    def _total(self, ss: SessionStore) -> int | None:
        if not self.valid or self._tainted or self.fixed_extra or self._emit_map is None:
            return None
        max_fields = ss.caps.max_fields
        if any(
            capped_field_count(tag, td.fields) > max_fields
            for tag, td in self._emit_map.tags.items()
        ):
            return None  # snapshot_unsaveable width; save reports it
        total = self._schema_bytes
        for tag, n in self.tag_n.items():
            if not n:
                continue
            total += self.tag_core[tag] + n * (self._k(tag) - 1)
            td = self._emit_map.tags.get(tag)
            if td is None or len(td.fields) == self._ndecl.get(tag, 1):
                total += self.tag_btrail[tag]  # the last declared column ends the line
            else:
                total += self.tag_trail.get(tag, 0)  # an undeclared key or ``id`` ends it
                if tag == "EDG" and self._opt_last:
                    total += self.opt_trail[self._opt_last]  # an optional EDG key ends it
            if tag == "EDG":
                total += self.opt_bytes
            refs = self.extras.get(tag)
            if refs:
                sums = self.extra_bytes[tag]
                total += sum(m * sums[key] for key, m in refs.items() if key != "id")
            if self.nick_bytes[tag]:
                total += ((refs or {}).get("id") or 1) * self.nick_bytes[tag]
        return total


def _refused(tag: str, keys: list[str]) -> bool:
    """True when a fixed-tag row's undeclared ``keys`` make it unsaveable."""
    return any(fixed_extra_refused(tag, k) for k in keys)


def _changing(store: MemStore | None) -> None:
    """Every ledger change calls this first (``RecordTable.write_state_gen``)."""
    if store is not None:
        store._by_hid.write_state_gen += 1


def _uncount(index: dict[str, Counter[int]], tag: str, w: int) -> None:
    widths = index[tag]
    widths[w] -= 1
    if not widths[w]:
        del widths[w]
        if not widths:
            del index[tag]


def _snap():
    from memnet import snapshot

    return snapshot


def ledger_for(ss: SessionStore) -> SessionBytes:
    """The ledger of ``ss``'s registry entry (created lazily; dies with the entry)."""
    entry = getattr(ss, "_entry", ss)
    ledger = getattr(entry, "bytes_ledger", None)
    if ledger is None:
        ledger = SessionBytes()
        entry.bytes_ledger = ledger
    return ledger


def _sync_view(ss: SessionStore, hids=()) -> tuple[dict[str, str], TagMap] | None:
    """Sync and return (hid_to_nick, emit_map) when the ledger is exact, else None."""
    ledger = ledger_for(ss)
    try:
        ledger._sync(ss, hids)
    except MemNetError as exc:
        if exc.code == "snapshot_unsaveable":
            return None
        raise
    if ledger._total(ss) is None:
        return None
    return ledger.nick, ledger._emit_map


def incremental_total(ss: SessionStore) -> int | None:
    """Sync the ledger; return the FULL escaped total (schema + all record lines, no early break).

    None when the ledger cannot be exact (tainted / unsaveable fixed-tag width); caller falls back.
    """
    if _sync_view(ss) is None:
        return None
    return ledger_for(ss)._total(ss)


def full_recount_total(ss: SessionStore) -> int:
    """Reference: tag_map_to_lines(_snapshot_emit_tag_map) bytes + every _emit_one_record_line.

    No early break. Pure old code. Raises MemNetError snapshot_unsaveable exactly like
    _snapshot_emit_tag_map.
    """
    from memnet import snapshot as snap

    emit_map = snap._snapshot_emit_tag_map(ss)
    hid_to_nick = snap._snapshot_nicks(ss)
    total = sum(len(line.encode("utf-8")) for line in tag_map_to_lines(emit_map))
    store = ss.store
    for rid in store.write_order:
        rec = store._by_hid.get(rid)
        if rec:
            line = snap._emit_one_record_line(ss, rec, hid_to_nick, emit_map)
            total += len(line.encode("utf-8"))
    return total


def _drift(inc: int, full: int) -> AssertionError:
    return AssertionError(f"session_bytes ledger drift: incremental={inc} full={full}")


def assert_consistent(ss: SessionStore) -> None:
    """Test hook: AssertionError('session_bytes ledger drift: incremental=<a> full=<b>')."""
    inc = incremental_total(ss)
    if inc is None:
        return
    full = full_recount_total(ss)
    if inc != full:
        raise _drift(inc, full)


def check_budget(ss: SessionStore, schema_total: int, hid_to_nick, emit_map) -> None:
    """Called by snapshot.refuse_mutate_line_cap when budget=True.

    Raises limit_exceeded session_bytes|<partial>/<budget>.
    """
    from memnet import snapshot as snap

    t = incremental_total(ss)
    if t is None:
        snap._refuse_session_bytes(ss, hid_to_nick, emit_map, schema_total)
        return
    debug = _debug()
    if debug:
        full = full_recount_total(ss)
        if t != full:
            raise _drift(t, full)
    if t <= snap.effective_session_bytes(ss):
        return
    # Refusal path: the old walk reports the partial sum in write_order.
    snap._refuse_session_bytes(ss, snap._snapshot_nicks(ss), emit_map, schema_total)
    if debug:
        raise _drift(t, full_recount_total(ss))
    ledger_for(ss).invalidate()
