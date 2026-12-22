"""memStore — session store, indexes, graph queries."""

from __future__ import annotations

import re
import time
from collections import Counter, deque
from collections.abc import Callable, KeysView

from memnet.config import (
    DEFAULT_QUERY_DEPTH,
    DEFAULT_QUERY_MAX_ROWS,
    Caps,
    effective_max_rows,
    normalize_relation,
    standard_relation,
)
from memnet.exceptions import MemNetError
from memnet.filter import record_matches
from memnet.models import SHAPE_DROP_KEYS, Record, TagMap, new_hid
from memnet.observable_rank import node_rank_key, ranked, record_rank_key
from memnet.output import emit_wrn
from memnet.stale_index import StaleIndex
from memnet.verb_usage import touch_write

# Nodes a shortest-path read (#439) may expand before it stops and says so.
PATH_MAX_EXAMINED = 200_000

_ENGINE_LAW_IDS = frozenset({"LAW01", "LAW02", "LAW03", "LAW04", "LAW05"})
_LAW_LINK_RELATIONS = frozenset({"governs", "features", "constrains", "applies_to"})
_ENGINE_LAW_ID_RE = re.compile(r"^LAW0[1-5]$")
_ID_TOKEN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_NUM_SUFFIX_RE = re.compile(r"^([A-Za-z_]+)(\d+)$")


def _split_suffix(nick: str) -> tuple[str, int] | None:
    m = _NUM_SUFFIX_RE.match(nick) if nick else None
    return (m.group(1), int(m.group(2))) if m else None


class RecordTable(dict):
    """``hid -> Record`` that keeps the nickname id index on every mutator.

    Indexes: nick -> hids, hid -> indexed (nick, tag, keys), hid -> first-insert
    seq (dict order), raw tag -> Counter(field key), per-prefix id high-water,
    and the adjacency (node hid, standard relation, "out"|"in") ->
    edge hids, with edge hid -> indexed (src, dist, relation).
    Unindexing uses the indexed snapshot, never the record's current fields, so
    an in-place edit followed by a write (or ``reindex``) stays consistent.
    The high-water is never lowered (``clear`` included): minted ids are burnt.
    No index is ever written to a snapshot; every one is rebuilt on load.
    """

    _MISSING = object()

    def __init__(self, *args, **kwargs) -> None:
        super().__init__()
        self._nick: dict[str, set[str]] = {}
        self._ix: dict[str, tuple[str, str, tuple[str, ...]]] = {}
        self._seq: dict[str, int] = {}
        self._next_seq = 0
        self._tag_keys: dict[str, Counter] = {}
        self._hw: dict[str, int] = {}
        self._adj: dict[tuple[str, str, str], set[str]] = {}
        self._eix: dict[str, tuple[str, str, str]] = {}
        # Declared locator index (#444): tag -> indexed field keys, then
        # (tag, key, value) -> hids, with hid -> the (tag, key, value) it is under.
        self._vkeys: dict[str, tuple[str, ...]] = {}
        self._vix: dict[tuple[str, str, str], set[str]] = {}
        self._vsnap: dict[str, tuple[tuple[str, str, str], ...]] = {}
        # Bumped by every mutator (and ``reindex``): a cheap "has anything changed" token.
        self.version = 0
        # Incremental stale counts (memnet.stale_index): every index/unindex notes its hid.
        self._stale = StaleIndex()
        # Bumped before every change to the write state derived from these rows (the
        # stale index above and the session byte ledger). Session copy clones both off
        # the source lock and keeps the clones only if this has not moved since.
        self.write_state_gen = 0
        self.update(*args, **kwargs)

    # --- index upkeep -------------------------------------------------------

    def _index(self, hid: str, rec: Record) -> None:
        self.version += 1
        self._stale.touched.add(hid)
        fields = rec.fields
        tag = rec.tag
        nick = fields.get("id") or ""
        keys = tuple(fields)
        self._ix[hid] = (nick, tag, keys)
        # Per-row hot path (every load row): look a bucket up before building one,
        # rather than setdefault, which allocates an empty set / Counter every call.
        if nick:
            bucket = self._nick.get(nick)
            if bucket is None:
                self._nick[nick] = {hid}
            else:
                bucket.add(hid)
            split = _split_suffix(nick)
            if split is not None:
                prefix, n = split
                if n > self._hw.get(prefix, -1):
                    self._hw[prefix] = n
        counter = self._tag_keys.get(tag)
        if counter is None:
            counter = self._tag_keys[tag] = Counter()
        counter.update(keys)
        vkeys = self._vkeys.get(tag)
        if vkeys:
            self._index_values(hid, tag, fields, vkeys)
        if tag == "EDG":
            src = fields.get("src") or ""
            dist = fields.get("dist") or ""
            rel = standard_relation(fields.get("relation") or "")
            self._eix[hid] = (src, dist, rel)
            adj = self._adj
            for node, direction in ((src, "out"), (dist, "in")):
                if node:
                    key = (node, rel, direction)
                    bucket = adj.get(key)
                    if bucket is None:
                        adj[key] = {hid}
                    else:
                        bucket.add(hid)

    def _index_values(
        self, hid: str, tag: str, fields: dict[str, str], vkeys: tuple[str, ...]
    ) -> None:
        entries: list[tuple[str, str, str]] = []
        for key in vkeys:
            val = fields.get(key) or ""
            if not val:
                continue
            entry = (tag, key, val)
            bucket = self._vix.get(entry)
            if bucket is None:
                self._vix[entry] = {hid}
            else:
                bucket.add(hid)
            entries.append(entry)
        if entries:
            self._vsnap[hid] = tuple(entries)

    def _unindex_values(self, hid: str) -> None:
        entries = self._vsnap.pop(hid, None)
        if not entries:
            return
        for entry in entries:
            bucket = self._vix.get(entry)
            if bucket is not None:
                bucket.discard(hid)
                if not bucket:
                    del self._vix[entry]

    def set_value_keys(self, vkeys: dict[str, tuple[str, ...]]) -> None:
        """Declare the locator index keys per tag (#444) and rebuild that index.

        Bumps ``version`` only when the declaration changes, so a store whose map
        declares no index starts at the same change count as before.
        """
        declared = {tag: tuple(keys) for tag, keys in vkeys.items() if keys}
        if declared == self._vkeys:
            return
        self.version += 1
        self._vkeys = declared
        self._vix.clear()
        self._vsnap.clear()
        if not self._vkeys:
            return
        for hid, rec in dict.items(self):
            keys = self._vkeys.get(rec.tag)
            if keys:
                self._index_values(hid, rec.tag, rec.fields, keys)

    def value_hids(self, tag: str, key: str, value: str) -> list[str] | None:
        """Hids of ``tag`` rows whose ``key`` is ``value``, in first-insert order.

        None when ``key`` is not a declared index key of ``tag`` (scan instead).
        """
        if key not in self._vkeys.get(tag, ()):
            return None
        bucket = self._vix.get((tag, key, value))
        if not bucket:
            return []
        if len(bucket) == 1:
            return list(bucket)
        return sorted(bucket, key=self._seq.__getitem__)

    def _unindex_adj(self, hid: str) -> None:
        self.version += 1
        esnap = self._eix.pop(hid, None)
        if esnap is None:
            return
        src, dist, rel = esnap
        for key in ((src, rel, "out"), (dist, rel, "in")):
            if not key[0]:
                continue
            bucket = self._adj.get(key)
            if bucket is not None:
                bucket.discard(hid)
                if not bucket:
                    del self._adj[key]

    def _unindex(self, hid: str) -> None:
        self.version += 1
        self._stale.touched.add(hid)
        self._unindex_adj(hid)
        self._unindex_values(hid)
        snap = self._ix.pop(hid, None)
        if snap is None:
            return
        nick, tag, keys = snap
        if nick:
            bucket = self._nick.get(nick)
            if bucket is not None:
                bucket.discard(hid)
                if not bucket:
                    del self._nick[nick]
        counter = self._tag_keys.get(tag)
        if counter is not None:
            counter.subtract(keys)
            for key in keys:
                if counter[key] <= 0:
                    del counter[key]
            if not counter:
                del self._tag_keys[tag]

    def reindex(self, hid: str) -> None:
        self.version += 1
        self._unindex(hid)
        rec = dict.get(self, hid)
        if rec is not None:
            self._index(hid, rec)

    # --- dict mutators ------------------------------------------------------

    def __setitem__(self, hid: str, rec: Record) -> None:
        self.version += 1
        if not dict.__contains__(self, hid):
            self._seq[hid] = self._next_seq
            self._next_seq += 1
            # A new hid has nothing to unindex: every index entry is dropped when
            # its row leaves the table (``__delitem__``, ``popitem``, ``clear``).
            # ``_index`` below still notes the hid for the stale index.
        else:
            self._unindex(hid)
        dict.__setitem__(self, hid, rec)
        self._index(hid, rec)

    def __delitem__(self, hid: str) -> None:
        self.version += 1
        dict.__delitem__(self, hid)
        self._unindex(hid)
        self._seq.pop(hid, None)

    def pop(self, hid, default=_MISSING):
        if dict.__contains__(self, hid):
            rec = dict.__getitem__(self, hid)
            del self[hid]
            return rec
        if default is RecordTable._MISSING:
            raise KeyError(hid)
        return default

    def popitem(self):
        self.version += 1
        hid, rec = dict.popitem(self)
        self._unindex(hid)
        self._seq.pop(hid, None)
        return hid, rec

    def clear(self) -> None:
        self.version += 1
        self._stale.invalidate()
        dict.clear(self)
        self._nick.clear()
        self._ix.clear()
        self._seq.clear()
        self._tag_keys.clear()
        self._adj.clear()
        self._eix.clear()
        self._vix.clear()
        self._vsnap.clear()
        # self._hw and self._vkeys are kept: the high-water is never lowered, and
        # the declared index keys belong to the map, not to the rows.

    def update(self, *args, **kwargs) -> None:
        for hid, rec in dict(*args, **kwargs).items():
            self[hid] = rec

    def setdefault(self, hid, default=None):
        if not dict.__contains__(self, hid):
            self[hid] = default
        return dict.__getitem__(self, hid)

    def __ior__(self, other):
        self.update(other)
        return self

    def __copy__(self) -> RecordTable:
        return _rebuild_record_table(dict(self), self._hw, self._vkeys)

    def __deepcopy__(self, memo) -> RecordTable:
        import copy

        return _rebuild_record_table(copy.deepcopy(dict(self), memo), self._hw, self._vkeys)

    def __reduce__(self):
        return (_rebuild_record_table, (dict(self), dict(self._hw), dict(self._vkeys)))

    # --- reads --------------------------------------------------------------

    def nick_hids(self, nick: str) -> list[str]:
        """Hids indexed under ``nick``, in dict (first-insert) order."""
        bucket = self._nick.get(nick)
        if not bucket:
            return []
        if len(bucket) == 1:
            return list(bucket)
        return sorted(bucket, key=self._seq.__getitem__)

    def stale_counts(self) -> tuple[int, int, int]:
        """(recyclable, dangling, orphans), settled from the rows touched since last read."""
        return self._stale.counts(self)

    def indexed_edge(self, hid: str) -> tuple[str, str, str] | None:
        """(src, dist, relation) as last indexed for edge ``hid`` (None if not indexed)."""
        return self._eix.get(hid)

    def adjacent(self, node_hid: str, relation: str, direction: str) -> list[str]:
        """Edge hids of type ``relation`` at ``node_hid``, in first-insert order.

        ``direction`` is "out" (src is the node), "in" (dist is the node) or
        "both" (merged; a self-loop once). Reads only those index buckets.
        """
        if direction == "both":
            out = self._adj.get((node_hid, relation, "out"))
            inn = self._adj.get((node_hid, relation, "in"))
            if out and inn:
                hids = out | inn
            else:
                hids = out or inn
        else:
            hids = self._adj.get((node_hid, relation, direction))
        if not hids:
            return []
        if len(hids) == 1:
            return list(hids)
        return sorted(hids, key=self._seq.__getitem__)

    def restore(self, hid: str, rec: Record, seq: int) -> None:
        """Re-insert a deleted row under its original first-insert ``seq``.

        Rollback only: dict order is put back to seq order, so the table is
        order-exact with its state before the delete (O(N) when it moves).
        """
        self.version += 1
        if dict.__contains__(self, hid):
            self[hid] = rec
            return
        prev_last = next(reversed(dict.keys(self)), None)
        dict.__setitem__(self, hid, rec)
        self._seq[hid] = seq
        if seq >= self._next_seq:
            self._next_seq = seq + 1
        self._index(hid, rec)
        if prev_last is not None and self._seq[prev_last] > seq:
            items = sorted(dict.items(self), key=lambda kv: self._seq[kv[0]])
            dict.clear(self)
            for key, val in items:
                dict.__setitem__(self, key, val)


def _rebuild_record_table(
    items: dict, hw: dict[str, int], vkeys: dict[str, tuple[str, ...]] | None = None
) -> RecordTable:
    out = RecordTable()
    if vkeys:
        out._vkeys = dict(vkeys)
    out.update(items)
    for prefix, n in hw.items():
        if n > out._hw.get(prefix, -1):
            out._hw[prefix] = n
    return out


def declared_value_keys(tag_map: TagMap) -> dict[str, tuple[str, ...]]:
    """tag -> declared locator index keys (#444) that are fields of the tag."""
    out: dict[str, tuple[str, ...]] = {}
    for tag, td in tag_map.tags.items():
        keys = tuple(k for k in (getattr(td, "index", None) or []) if k in td.fields and k != "id")
        if keys:
            out[tag] = keys
    return out


class MemStore:
    def __init__(self, tag_map: TagMap, caps: Caps | None = None) -> None:
        self.tag_map = tag_map
        self.caps = caps or Caps()
        # Per-session row cap override (MN-REQ-05.6), mirrored from SessionMeta.max_rows.
        self.row_cap: int | None = None
        # Opt-in to the raised ceiling (MN-REQ-14.5), mirrored from SessionMeta.rows_raised.
        self.rows_raised: bool = False
        # Graph is elements keyed by hidden handle (off the wire).
        # RecordTable keeps the nickname index on every write, rollbacks included.
        self._by_hid: RecordTable = RecordTable()
        self._by_hid.set_value_keys(declared_value_keys(tag_map))
        self.write_order: list[str] = []
        self._edges_by_src: dict[str, set[str]] = {}
        self._edges_by_dist: dict[str, set[str]] = {}
        self._by_tag: dict[str, set[str]] = {}
        # Dirty journal for the session byte ledger (MN-REQ-14.12): hids whose
        # record changed since the last drain; _dirty_all forces a full rebuild.
        self._dirty: set[str] = set()
        self._dirty_all: bool = True
        # Delete journal for an order-exact rollback: hid -> (first-insert seq,
        # write_order index) at its first delete while a batch is open.
        self._order_journal: dict[str, tuple[int, int]] | None = None
        # Change counter: every mutator bumps it, so a result derived from store
        # contents alone can be cached on ``change_count``.
        self._version = 0
        # Rank keys (observable_rank) by hid, valid for one ``change_count``.
        self._rank_cache: tuple[int, dict[str, tuple]] | None = None
        # match_nodes property index, valid for one ``change_count``:
        # (version, (tag, key) -> str(value) -> rows in ``_by_tag[tag]`` order,
        # (tag, key) pairs asked once at this version).
        self._prop_cache: (
            tuple[int, dict[tuple[str, str], dict[str, list[Record]]], set[tuple[str, str]]] | None
        ) = None

    @property
    def change_count(self) -> int:
        """Monotonic token: differs after any change to rows, edges, indexes or ids."""
        return self._version + self._by_hid.version

    def rank_key_function(self) -> Callable[[Record], tuple]:
        """``record_rank_key(rec, self.resolve_one)``, cached until the next write.

        One stamp for the whole store: the cache is ``change_count``, which every
        mutator bumps, so any write (to any row) throws every key away. A per-row
        stamp would be wrong: an edge's key holds its endpoints' keys. Only rows
        stored here are cached; any other record (a copy) is keyed fresh.
        Contract: code that edits a stored row's fields in place must call a
        mutator (``replace_row``, ``reindex``, ``mark_dirty``, ``_index_edge``)
        before the next read, or that read sees the old keys. (The stale index in
        ``memnet.stale_index`` needs the same call, with the edited hids.)
        """
        version = self.change_count
        cache = self._rank_cache
        if cache is None or cache[0] != version:
            cache = self._rank_cache = (version, {})
        keys = cache[1]
        by_hid = self._by_hid
        resolve = self.resolve_one

        def key(rec: Record) -> tuple:
            hid = rec.hid
            hit = keys.get(hid)
            if hit is not None and dict.get(by_hid, hid) is rec:
                return hit
            k = record_rank_key(rec, resolve)
            if dict.get(by_hid, hid) is rec:
                keys[hid] = k
            return k

        return key

    def mark_dirty(self, *hids: str) -> None:
        """Note hids whose stored record changed (over-marking is always safe)."""
        self._version += 1
        self._dirty.update(hids)
        # Rows edited in place and announced here reach the stale index; no hids = unknown.
        if hids:
            self._by_hid._stale.touched.update(hids)
        else:
            self._by_hid._stale.invalidate()

    def drain_dirty(self) -> tuple[set[str], bool]:
        dirty, dirty_all = self._dirty, self._dirty_all
        self._dirty = set()
        self._dirty_all = False
        return dirty, dirty_all

    def load_records(self, records: list[Record]) -> None:
        self._version += 1
        self._by_hid.clear()
        self.write_order.clear()
        self._edges_by_src.clear()
        self._edges_by_dist.clear()
        self._by_tag.clear()
        self._dirty_all = True
        nick_to_hid: dict[str, str] = {}
        loaded: list[Record] = []
        for rec in records:
            nick = rec.fields.get("id", "")
            if not rec.hid:
                rec.hid = nick or new_hid()
            if nick and nick not in nick_to_hid:
                nick_to_hid[nick] = rec.hid
            loaded.append(rec)
        for rec in loaded:
            if rec.tag == "EDG":
                for key in ("src", "dist"):
                    token = rec.fields.get(key, "")
                    if token and token not in self._by_hid and token in nick_to_hid:
                        rec.fields[key] = nick_to_hid[token]
            self._by_hid[rec.hid] = rec
            self.write_order.append(rec.hid)
            self._index_tag(rec)
            if rec.tag == "EDG":
                self._index_edge(rec)
        touch_write(len(loaded))

    def row_count_non_law(self) -> int:
        return sum(len(s) for t, s in self._by_tag.items() if t != "LAW")

    def effective_max_rows(self) -> int:
        """The row cap in force (MN-REQ-05.6, MN-REQ-14.5)."""
        return effective_max_rows(self.caps, self.row_cap, self.rows_raised)

    def law_count(self) -> int:
        return len(self._by_tag.get("LAW", set()))

    def upsert(
        self,
        record: Record,
        *,
        agent: str | None = None,
        allow_new_relation: bool = False,
        relations: set[str] | None = None,
    ) -> list[str]:
        warnings: list[str] = []
        if record.tag == "EDG":
            for key in ("src", "dist"):
                token = record.fields.get(key, "")
                resolved = self.resolve_one(token) if token else None
                if resolved is not None:
                    record.fields[key] = resolved.hid
        rid = record.hid
        existing = self._by_hid.get(rid)
        if existing and existing.tag != record.tag:
            raise MemNetError(
                "id_conflict",
                f"id {rid} already used by tag {existing.tag}",
            )
        if record.tag == "LAW" and not existing:
            if self.law_count() >= self.caps.max_law:
                raise MemNetError(
                    "limit_exceeded",
                    f"law|{self.law_count() + 1}/{self.caps.max_law}",
                )
        elif record.tag != "LAW" and not existing:
            max_rows = self.effective_max_rows()
            if self.row_count_non_law() >= max_rows:
                raise MemNetError(
                    "limit_exceeded",
                    f"rows|{self.row_count_non_law() + 1}/{max_rows}",
                )
        if record.tag == "EDG" and record.fields.get("relation"):
            record.fields["relation"] = normalize_relation(record.fields["relation"])
        if record.tag == "EDG" and relations is not None:
            rel = record.fields.get("relation", "")
            if rel and rel not in relations:
                if not allow_new_relation:
                    known = ",".join(sorted(relations)) or "none"
                    raise MemNetError(
                        "unknown_relation",
                        f"{rel}|known: {known}",
                    )
                if len(relations) >= self.caps.max_relations:
                    raise MemNetError(
                        "limit_exceeded",
                        f"relations|{len(relations) + 1}/{self.caps.max_relations}",
                    )
                relations.add(rel)
        if record.tag == "EDG":
            for endpoint_key in ("src", "dist"):
                eid = record.fields.get(endpoint_key, "")
                if eid and self.resolve_one(eid) is None and eid not in self._by_hid:
                    warnings.append(f"dangling_endpoint|{endpoint_key} {eid} not found")
        if agent:
            record.agent = agent
        record.written_at = time.time()
        if existing and existing.tag == "EDG":
            self._unindex_edge(existing)
        if not existing:
            self.write_order.append(rid)
            self._index_tag(record)
        self._by_hid[rid] = record
        self.mark_dirty(rid)
        if record.tag == "EDG":
            self._index_edge(record)
        touch_write()
        return warnings

    def load_snapshot_rows(self, records: list[Record], *, relations: set[str] | None) -> bool:
        """Insert parsed snapshot rows: the same state as ``upsert`` on each, in order.

        Snapshot load and restore use this. One pass checks and resolves every
        row against the rows before it (as the per-row path does: an endpoint
        nickname resolves only to a unique earlier row), then every index is
        built once. Nothing changes until all rows pass. A row that ``upsert``
        would refuse (caps, relation), a repeated hid or a non-empty store
        falls back to ``upsert`` per row, which raises the same error at the
        same row. Returns True when the bulk path ran.
        """
        by_hid = self._by_hid
        if dict.__len__(by_hid) or self.write_order or self._by_tag:
            return self._upsert_each(records, relations)
        max_rows = self.effective_max_rows()
        max_law = self.caps.max_law
        seen: set[str] = set()
        # nickname -> hid of the only earlier row that has it ("" once two do)
        nick_first: dict[str, str] = {}
        rows = laws = 0
        rel_memo: dict[str, str] = {}
        edge_fix: list[tuple[Record, str | None, str | None, str | None]] = []
        for rec in records:
            hid = rec.hid
            if hid in seen:
                return self._upsert_each(records, relations)
            fields = rec.fields
            tag = rec.tag
            if tag == "EDG":
                ends: list[str | None] = []
                for key in ("src", "dist"):
                    token = fields.get(key, "")
                    if not token:
                        ends.append(None)
                    elif token in seen:
                        ends.append(token)
                    else:
                        ends.append(nick_first.get(token) or None)
            if tag == "LAW":
                if laws >= max_law:
                    return self._upsert_each(records, relations)
                laws += 1
            else:
                if rows >= max_rows:
                    return self._upsert_each(records, relations)
                rows += 1
            if tag == "EDG":
                rel = fields.get("relation")
                if rel:
                    norm = rel_memo.get(rel)
                    if norm is None:
                        try:
                            norm = normalize_relation(rel)
                        except MemNetError:
                            return self._upsert_each(records, relations)
                        rel_memo[rel] = norm
                    if relations is not None and norm not in relations:
                        return self._upsert_each(records, relations)
                else:
                    norm = None
                edge_fix.append((rec, ends[0], ends[1], norm))
            seen.add(hid)
            nick = fields.get("id") or ""
            if nick:
                nick_first[nick] = "" if nick in nick_first else hid
        # Every row passes: apply the endpoint and relation fixes, then index once.
        for rec, src, dist, norm in edge_fix:
            fields = rec.fields
            if src is not None:
                fields["src"] = src
            if dist is not None:
                fields["dist"] = dist
            if norm is not None:
                fields["relation"] = norm
        self._bulk_index(records)
        touch_write(len(records))
        return True

    def load_copied_rows(self, records: list[Record], high_water: dict[str, int]) -> None:
        """Session copy (MN-REQ-01.11): index another store's rows into this empty store.

        ``records`` are that store's rows in write order, hids kept. Its upserts already
        checked caps, resolved endpoints to hids and folded relations, so the check pass
        of ``load_snapshot_rows`` is skipped: nothing is re-resolved or rewritten.
        The target must be empty (``_is_empty``): bulk indexing overwrites per-tag key
        counts and appends to the write order, so over live rows it would corrupt them.
        A store whose rows were all deleted is empty; its id high-water marks and next
        sequence number survive deletes by design, and the bulk pass only raises them.
        Raises ``MemNetError("store_not_empty")`` with nothing changed otherwise.
        """
        if not self._is_empty():
            raise MemNetError(
                "store_not_empty",
                "load_copied_rows needs an empty store; copy builds a new one",
            )
        self._bulk_index(records)
        self.raise_id_high_water(high_water)
        touch_write(len(records))

    def _is_empty(self) -> bool:
        """No rows and no row-derived index (high-water marks and next seq may remain)."""
        by_hid = self._by_hid
        return not (
            dict.__len__(by_hid)
            or self.write_order
            or self._by_tag
            or self._edges_by_src
            or self._edges_by_dist
            or by_hid._seq
            or by_hid._ix
            or by_hid._nick
            or by_hid._adj
            or by_hid._eix
            or by_hid._tag_keys
        )

    def _upsert_each(self, records: list[Record], relations: set[str] | None) -> bool:
        for rec in records:
            self.upsert(rec, relations=relations)
        return False

    def _bulk_index(self, records: list[Record]) -> None:
        """Index rows into an empty store in one pass (``load_snapshot_rows``).

        Dict and set insertion order follows the rows, as ``upsert`` per row
        leaves it, and the change counters advance by the same amounts
        (per node: store 2, table 2; per edge: store 3, table 2). The table's
        2 is ``__setitem__`` plus ``_index`` for a new hid; ``_index_edge`` skips
        its re-read because the row was just indexed. ``change_count`` reaches
        the wire in paging cursors, so these must stay equal to ``upsert``'s.
        """
        by_hid = self._by_hid
        seq = by_hid._seq
        ix = by_hid._ix
        nick_ix = by_hid._nick
        vkeys_of = by_hid._vkeys
        hw = by_hid._hw
        adj = by_hid._adj
        eix = by_hid._eix
        touched = by_hid._stale.touched
        by_tag = self._by_tag
        src_ix = self._edges_by_src
        dist_ix = self._edges_by_dist
        write_order = self.write_order
        dirty = self._dirty
        key_groups: dict[str, dict[tuple[str, ...], int]] = {}
        split_memo: dict[str, tuple[str, int] | None] = {}
        clock = time.time
        n = by_hid._next_seq
        edges = 0
        for rec in records:
            hid = rec.hid
            fields = rec.fields
            tag = rec.tag
            rec.written_at = clock()
            write_order.append(hid)
            bucket = by_tag.get(tag)
            if bucket is None:
                bucket = by_tag[tag] = set()
            bucket.add(hid)
            seq[hid] = n
            n += 1
            dict.__setitem__(by_hid, hid, rec)
            nick = fields.get("id") or ""
            keys = tuple(fields)
            ix[hid] = (nick, tag, keys)
            if nick:
                nb = nick_ix.get(nick)
                if nb is None:
                    nb = nick_ix[nick] = set()
                nb.add(hid)
                if nick in split_memo:
                    split = split_memo[nick]
                else:
                    split = split_memo[nick] = _split_suffix(nick)
                if split is not None:
                    prefix, num = split
                    if num > hw.get(prefix, -1):
                        hw[prefix] = num
            groups = key_groups.get(tag)
            if groups is None:
                groups = key_groups[tag] = {}
            groups[keys] = groups.get(keys, 0) + 1
            if vkeys_of:
                vkeys = vkeys_of.get(tag)
                if vkeys:
                    by_hid._index_values(hid, tag, fields, vkeys)
            if tag == "EDG":
                edges += 1
                src = fields.get("src", "")
                dist = fields.get("dist", "")
                if src:
                    src_ix.setdefault(src, set()).add(hid)
                if dist:
                    dist_ix.setdefault(dist, set()).add(hid)
                # Already standard: the check pass stored normalize_relation's result.
                rel = fields.get("relation") or ""
                eix[hid] = (src or "", dist or "", rel)
                if src:
                    adj.setdefault((src, rel, "out"), set()).add(hid)
                if dist:
                    adj.setdefault((dist, rel, "in"), set()).add(hid)
            dirty.add(hid)
            touched.add(hid)
        by_hid._next_seq = n
        tag_keys = by_hid._tag_keys
        for tag, groups in key_groups.items():
            counter: Counter = Counter()
            for keys, count in groups.items():
                for key in keys:
                    counter[key] += count
            tag_keys[tag] = counter
        nodes = len(records) - edges
        self._version += 2 * nodes + 3 * edges
        by_hid.version += 2 * len(records)

    def add_row(
        self,
        record: Record,
        *,
        agent: str | None = None,
        allow_new_relation: bool = False,
        relations: set[str] | None = None,
    ) -> list[str]:
        existing = self._by_hid.get(record.hid)
        if existing:
            raise MemNetError(
                "id_exists",
                f"element {record.hid} exists @{existing.tag}|use mutate MATCH ... SET",
            )
        return self.upsert(
            record,
            agent=agent,
            allow_new_relation=allow_new_relation,
            relations=relations,
        )

    def replace_row(
        self,
        record: Record,
        *,
        agent: str | None = None,
        allow_new_relation: bool = False,
        relations: set[str] | None = None,
    ) -> list[str]:
        if record.hid not in self._by_hid:
            raise MemNetError("not_found", f"element {record.hid}|use add")
        return self.upsert(
            record,
            agent=agent,
            allow_new_relation=allow_new_relation,
            relations=relations,
        )

    def delete(self, record_id: str) -> Record | None:
        target = self.resolve_one(record_id)
        hid = target.hid if target is not None else record_id
        existing = self._by_hid.get(hid)
        if existing is None:
            return None
        if existing.tag == "EDG":
            self._unindex_edge(existing)
        self._unindex_tag(existing)
        journal = self._order_journal
        if journal is not None and hid not in journal:
            seq = self._by_hid._seq.get(hid, -1)
            try:
                pos = self.write_order.index(hid)
            except ValueError:
                pos = -1
            journal[hid] = (seq, pos)
        rec = self._by_hid.pop(hid, None)
        self.mark_dirty(hid)
        if rec and hid in self.write_order:
            self.write_order.remove(hid)
        touch_write()
        return rec

    # --- order-exact rollback (D8) --------------------------------------------

    def begin_order_journal(self) -> None:
        """Start noting deletes so a refused batch can put rows back in place."""
        self._order_journal = {}

    def end_order_journal(self) -> dict[str, tuple[int, int]]:
        """Stop noting deletes; return what was noted (empty when none was open)."""
        journal = self._order_journal or {}
        self._order_journal = None
        return journal

    def restore_row(self, rec: Record, journal: dict[str, tuple[int, int]]) -> None:
        """Rollback: put ``rec`` back as the stored row for ``rec.hid``.

        A live row is replaced in place (its position never moved). A row the
        batch deleted goes back under its first-insert seq from ``journal``;
        call ``finish_restore(journal)`` once afterwards to put write_order back.
        """
        hid = rec.hid
        cur = self._by_hid.get(hid)
        if cur is not None:
            if cur.tag == "EDG":
                self._unindex_edge(cur)
            self._unindex_tag(cur)
            self._by_hid[hid] = rec
        else:
            mark = journal.get(hid)
            if mark is not None and mark[0] >= 0:
                self._by_hid.restore(hid, rec, mark[0])
            else:
                self._by_hid[hid] = rec
            if mark is None or mark[1] < 0:
                if hid not in self.write_order:
                    self.write_order.append(hid)
        self.mark_dirty(hid)
        self._index_tag(rec)
        if rec.tag == "EDG":
            self._index_edge(rec)

    def finish_restore(self, journal: dict[str, tuple[int, int]]) -> None:
        """Put restored rows back at their write_order index (undo in reverse)."""
        if not journal:
            return
        self._version += 1
        present = set(self.write_order)
        for hid, (_seq, pos) in reversed(list(journal.items())):
            if pos < 0 or hid in present or hid not in self._by_hid:
                continue
            self.write_order.insert(pos, hid)
            present.add(hid)

    def rename_id(
        self,
        old_id: str,
        new_id: str,
        *,
        merge: bool = False,
    ) -> list[str]:
        """Leftover nickname SET. Identity stays the hidden handle.
        merge=true still collapses by nickname (leftover; not SameThingAbsorb).
        """
        warnings: list[str] = []
        if old_id == new_id:
            return warnings
        if new_id == "NEW" or not _ID_TOKEN_RE.match(new_id):
            raise MemNetError("invalid_id", f"id {new_id}")
        old = self.resolve_one(old_id)
        if old is None:
            raise MemNetError("not_found", f"id {old_id}|use add")
        target = self.resolve_one(new_id)
        if target is None and new_id not in self._by_hid:
            taken = [h for h in self.match_nickname(new_id) if h.hid != old.hid]
            if len(taken) > 1:
                raise MemNetError(
                    "cue_conflict",
                    f"rename to {new_id} |Q|={len(taken)}; nickname held by more than one node",
                )
        if target is not None and target.hid != old.hid and not merge:
            raise MemNetError(
                "id_occupied",
                f"id {new_id} occupied @{target.tag}|use merge=true to merge into existing",
            )
        if target is not None and target.hid != old.hid and merge:
            if old.tag == "EDG" or target.tag == "EDG":
                raise MemNetError(
                    "invalid_merge",
                    "merge=true applies to nodes only (not EDG)",
                )
            if old.tag != target.tag:
                raise MemNetError(
                    "id_conflict",
                    f"merge {old_id}@{old.tag} into {new_id}@{target.tag} tag mismatch",
                )
            self._retarget_endpoints(old.hid, target.hid)
            self.delete(old.hid)
            warnings.append(f"merged|{old.fields.get('id') or old.hid}->{new_id}")
            return warnings

        old.fields["id"] = new_id
        self.reindex(old.hid)
        self.mark_dirty(old.hid)
        return warnings

    def _retarget_endpoints(self, old_hid: str, new_hid: str) -> None:
        affected = set(self._edges_by_src.get(old_hid, ())) | set(
            self._edges_by_dist.get(old_hid, ())
        )
        for eid in affected:
            edge = self._by_hid.get(eid)
            if edge is None or edge.tag != "EDG":
                continue
            self._unindex_edge(edge)
            self.mark_dirty(eid)
            if edge.fields.get("src") == old_hid:
                edge.fields["src"] = new_hid
            if edge.fields.get("dist") == old_hid:
                edge.fields["dist"] = new_hid
            self._index_edge(edge)

    def match_value(self, tag: str, key: str, value: str) -> list[Record] | None:
        """``tag`` rows whose ``key`` is ``value`` by the declared index (#444). O(hits).

        None when ``key`` is not a declared index key of ``tag``.
        """
        hids = self._by_hid.value_hids(tag, key, value)
        if hids is None:
            return None
        by_hid = self._by_hid
        return [dict.__getitem__(by_hid, h) for h in hids if dict.__contains__(by_hid, h)]

    def match_nickname(self, nick: str) -> list[Record]:
        """Rows whose ``fields['id']`` is ``nick``, in ``_by_hid`` order. O(hits)."""
        if not nick:
            return []
        by_hid = self._by_hid
        out: list[Record] = []
        for hid in by_hid.nick_hids(nick):
            rec = dict.get(by_hid, hid)
            if rec is not None and rec.fields.get("id") == nick:
                out.append(rec)
        return out

    def nickname_set(self) -> set[str]:
        """Every live nickname, plus ``{prefix}{high-water}`` for each id prefix.

        Read from the nickname index (no row scan). The high-water entries keep
        an IdAllocator seeded from this set from re-minting a deleted id.
        """
        by_hid = self._by_hid
        out = set(by_hid._nick)
        out.update(f"{p}{n}" for p, n in by_hid._hw.items())
        return out

    def live_nicknames(self) -> KeysView[str]:
        """Every nickname some stored row is indexed under (no high-water entries)."""
        return self._by_hid._nick.keys()

    def reindex(self, hid: str) -> None:
        """Re-read one row into the indexes after an in-place field edit.

        For an edge, the src/dist sets are moved off the endpoints last indexed.
        """
        self._version += 1
        by_hid = self._by_hid
        old = by_hid.indexed_edge(hid)
        if old is not None:
            for node, index in ((old[0], self._edges_by_src), (old[1], self._edges_by_dist)):
                bucket = index.get(node) if node else None
                if bucket is not None:
                    bucket.discard(hid)
                    if not bucket:
                        del index[node]
        by_hid.reindex(hid)
        rec = dict.get(by_hid, hid)
        if rec is not None and rec.tag == "EDG":
            src = rec.fields.get("src", "")
            dist = rec.fields.get("dist", "")
            if src:
                self._edges_by_src.setdefault(src, set()).add(hid)
            if dist:
                self._edges_by_dist.setdefault(dist, set()).add(hid)

    def relation_present(self, relation: str) -> bool:
        """True when some stored edge has type ``relation`` (standard name)."""
        return any(snap[2] == relation for snap in self._by_hid._eix.values())

    def typed_edges(self, node_hid: str, relation: str, direction: str) -> list[Record]:
        """Edges of type ``relation`` (already standard) at ``node_hid``.

        ``direction``: "out" (src is the node), "in" (dist is the node) or "both"
        (merged; a self-loop once). Order: edge first-insert sequence. Reads only
        the adjacency buckets for (node, relation, direction), never other edges.
        """
        by_hid = self._by_hid
        return [dict.__getitem__(by_hid, h) for h in by_hid.adjacent(node_hid, relation, direction)]

    def id_high_water(self) -> dict[str, int]:
        """Per-prefix highest numeric id suffix ever stored (never lowered)."""
        return dict(self._by_hid._hw)

    def raise_id_high_water(self, hw: dict[str, int]) -> None:
        """Raise per-prefix high-water marks (snapshot ``#@IDHW``); never lowers."""
        self._version += 1
        cur = self._by_hid._hw
        for prefix, n in hw.items():
            if n > cur.get(prefix, -1):
                cur[prefix] = n

    def field_keys_by_tag(self) -> dict[str, set[str]]:
        """Raw stored tag -> every field key some row of that tag carries."""
        return {tag: set(counter) for tag, counter in self._by_hid._tag_keys.items()}

    def field_key_counts(self, tag: str) -> Counter:
        """Raw stored tag -> rows per field key (read-only view of the index)."""
        return self._by_hid._tag_keys.get(tag) or Counter()

    def verify_indexes(self) -> list[str]:
        """Problems between the indexes and the rows ([] = consistent). O(N)."""
        by_hid = self._by_hid
        if not isinstance(by_hid, RecordTable):
            return ["_by_hid is not a RecordTable"]
        problems: list[str] = []
        nick_want: dict[str, set[str]] = {}
        keys_want: dict[str, Counter] = {}
        live_max: dict[str, int] = {}
        last_seq = -1
        for hid, rec in dict.items(by_hid):
            nick = rec.fields.get("id") or ""
            snap = by_hid._ix.get(hid)
            if snap != (nick, rec.tag, tuple(rec.fields)):
                problems.append(f"stale index row {hid}: indexed={snap!r} nick={nick!r}")
            seq = by_hid._seq.get(hid)
            if seq is None or seq <= last_seq:
                problems.append(f"insert seq out of order at {hid}")
            else:
                last_seq = seq
            if nick:
                nick_want.setdefault(nick, set()).add(hid)
                split = _split_suffix(nick)
                if split is not None:
                    live_max[split[0]] = max(live_max.get(split[0], -1), split[1])
            keys_want.setdefault(rec.tag, Counter()).update(rec.fields.keys())
        # I1: write_order is the table (first-insert seq) order, hid for hid.
        if self.write_order != list(dict.keys(by_hid)):
            problems.append("write_order differs from table order")
        live = set(dict.keys(by_hid))
        if set(by_hid._ix) - live:
            problems.append("index holds rows not in the store")
        if set(by_hid._seq) != live:
            problems.append("insert seq keys differ from the store")
        if by_hid._nick != nick_want:
            bad = sorted(set(by_hid._nick) ^ set(nick_want)) or sorted(
                n for n in nick_want if by_hid._nick.get(n) != nick_want[n]
            )
            problems.append(f"nickname index differs: {bad[:5]}")
        if by_hid._tag_keys != keys_want:
            problems.append("field-key counters differ")
        adj_want: dict[tuple[str, str, str], set[str]] = {}
        eix_want: dict[str, tuple[str, str, str]] = {}
        for hid, rec in dict.items(by_hid):
            if rec.tag != "EDG":
                continue
            src = rec.fields.get("src") or ""
            dist = rec.fields.get("dist") or ""
            rel = standard_relation(rec.fields.get("relation") or "")
            eix_want[hid] = (src, dist, rel)
            if src:
                adj_want.setdefault((src, rel, "out"), set()).add(hid)
            if dist:
                adj_want.setdefault((dist, rel, "in"), set()).add(hid)
        if by_hid._adj != adj_want or by_hid._eix != eix_want:
            bad = sorted(
                h for h in set(by_hid._eix) | set(eix_want) if by_hid._eix.get(h) != eix_want.get(h)
            )
            if not bad:
                bad = sorted(
                    f"{k[0]}:{k[1]}:{k[2]}"
                    for k in set(by_hid._adj) | set(adj_want)
                    if by_hid._adj.get(k) != adj_want.get(k)
                )
            problems.append(f"adjacency index differs: {bad[:5]}")
        for prefix, n in live_max.items():
            if by_hid._hw.get(prefix, -1) < n:
                problems.append(f"id high-water {prefix}={by_hid._hw.get(prefix)} < live {n}")
        return problems

    def resolve_one(self, token: str | None) -> Record | None:
        """Unique hid or unique nickname. None if missing or CueConflict cardinality."""
        if not token:
            return None
        if token in self._by_hid:
            return self._by_hid[token]
        hits = self.match_nickname(token)
        if len(hits) == 1:
            return hits[0]
        return None

    def match_nodes(
        self,
        *,
        tag: str | None = None,
        props: dict[str, str] | None = None,
    ) -> list[Record]:
        """Pattern lookup (labels + properties the node actually has)."""
        tag_u = tag.upper() if tag else None
        id_val = str(props["id"]) if props and props.get("id") is not None else ""
        want = [(k, str(v)) for k, v in (props or {}).items() if v is not None]
        if id_val:
            # Nickname index: candidates are the id hits, not the whole store.
            rows = self.match_nickname(id_val)
            if tag_u:
                rows = [r for r in rows if r.tag == tag_u]
        elif tag_u:
            # Every relationship end of a CREATE batch lands here: read a
            # property-index bucket, not every row of the tag.
            rows = self._prop_rows(tag_u, want) if want else None
            if rows is None:
                by_hid = self._by_hid
                rows = [by_hid[i] for i in self._by_tag.get(tag_u, set()) if i in by_hid]
        else:
            rows = [r for r in self._by_hid.values() if r.tag != "EDG"]
        out: list[Record] = []
        # Plain loop with early exit instead of all() over a generator per record.
        for rec in rows:
            if rec.tag == "EDG":
                continue
            fields = rec.fields
            for k, val in want:
                if str(fields.get(k, "")) != val:
                    break
            else:
                out.append(rec)
        return ranked(out, resolve=self.resolve_one)

    def _prop_rows(self, tag_u: str, want: list[tuple[str, str]]) -> list[Record] | None:
        """Candidate rows for ``match_nodes`` from the property index, or None to scan.

        A bucket holds the non-EDG rows of ``tag_u`` with ``str(fields.get(key, ""))``
        equal to its value, in ``_by_tag[tag_u]`` iteration order: the scan's rows,
        in the scan's order. The smallest built bucket of the wanted pairs wins.
        An index is built only for a (tag, key) asked twice at one ``change_count``
        (a batch of relationship ends), so a write between every lookup (import
        keep policy) still scans once per lookup. Every write drops the index whole,
        under the contract of ``rank_key_function`` (in-place field edits go
        through a mutator before the next read). Only queried keys are held.
        """
        version = self.change_count
        cache = self._prop_cache
        if cache is None or cache[0] != version:
            cache = self._prop_cache = (version, {}, set())
        built, asked = cache[1], cache[2]
        best: list[Record] | None = None
        for k, val in want:
            ix = built.get((tag_u, k))
            if ix is not None:
                rows = ix.get(val, [])
                if best is None or len(rows) < len(best):
                    best = rows
        if best is not None:
            return best
        key, val = want[0]
        if (tag_u, key) not in asked:
            asked.add((tag_u, key))
            return None
        ix = built[(tag_u, key)] = {}
        by_hid = self._by_hid
        for i in self._by_tag.get(tag_u, ()):
            rec = dict.get(by_hid, i)
            if rec is None or rec.tag == "EDG":
                continue
            v = str(rec.fields.get(key, ""))
            bucket = ix.get(v)
            if bucket is None:
                ix[v] = [rec]
            else:
                bucket.append(rec)
        return ix.get(val, [])

    def get(self, record_id: str) -> Record | None:
        """Leftover engine lookup (nickname or hid). Not a product command."""
        return self.resolve_one(record_id)

    def list_records(
        self,
        tag: str | None = None,
        *,
        active_only: bool = False,
        where: list[tuple[str, str]] | None = None,
    ) -> list[Record]:
        if tag:
            ids = self._by_tag.get(tag.upper(), set())
            rows = [self._by_hid[i] for i in ids if i in self._by_hid]
        else:
            rows = list(self._by_hid.values())
        if active_only:
            rows = [r for r in rows if not r.is_recyclable()]
        if where:
            rows = [r for r in rows if record_matches(r, where)]
        return ranked(rows, resolve=self.resolve_one)

    def _index_tag(self, rec: Record) -> None:
        self._version += 1
        self._by_tag.setdefault(rec.tag, set()).add(rec.hid)

    def _unindex_tag(self, rec: Record) -> None:
        self._version += 1
        bucket = self._by_tag.get(rec.tag)
        if bucket:
            bucket.discard(rec.hid)
            if not bucket:
                del self._by_tag[rec.tag]

    def _index_edge(self, edge: Record) -> None:
        self._version += 1
        src = edge.fields.get("src", "")
        dist = edge.fields.get("dist", "")
        if src:
            self._edges_by_src.setdefault(src, set()).add(edge.hid)
        if dist:
            self._edges_by_dist.setdefault(dist, set()).add(edge.hid)
        # Re-read the row too, so an in-place endpoint edit reaches the adjacency.
        # Skip the re-read when the row's index snapshots already match its fields
        # (every load row and every fresh write: ``__setitem__`` just indexed it);
        # the stale index still hears about the hid, as it did through ``reindex``.
        by_hid = self._by_hid
        hid = edge.hid
        if dict.get(by_hid, hid) is edge:
            fields = edge.fields
            if by_hid._ix.get(hid) == (
                fields.get("id") or "",
                edge.tag,
                tuple(fields),
            ) and by_hid._eix.get(hid) == (
                src or "",
                dist or "",
                standard_relation(fields.get("relation") or ""),
            ):
                by_hid._stale.touched.add(hid)
            else:
                by_hid.reindex(hid)

    def _unindex_edge(self, edge: Record) -> None:
        self._version += 1
        src = edge.fields.get("src", "")
        dist = edge.fields.get("dist", "")
        if src:
            bucket = self._edges_by_src.get(src)
            if bucket:
                bucket.discard(edge.hid)
                if not bucket:
                    del self._edges_by_src[src]
        if dist:
            bucket = self._edges_by_dist.get(dist)
            if bucket:
                bucket.discard(edge.hid)
                if not bucket:
                    del self._edges_by_dist[dist]

    def _edge_records(self, edge_ids: set[str] | None) -> list[Record]:
        if not edge_ids:
            return []
        rows = [self._by_hid[eid] for eid in edge_ids if eid in self._by_hid]
        return ranked(rows, resolve=self.resolve_one)

    def _edges_from(self, node_id: str) -> list[Record]:
        rec = self.resolve_one(node_id)
        hid = rec.hid if rec is not None else node_id
        return self._edge_records(self._edges_by_src.get(hid))

    def _edges_to(self, node_id: str) -> list[Record]:
        rec = self.resolve_one(node_id)
        hid = rec.hid if rec is not None else node_id
        return self._edge_records(self._edges_by_dist.get(hid))

    def _clamp_fanout(
        self,
        current: str,
        edges: list[Record],
        fanout_warnings: list[str] | None,
    ) -> list[Record]:
        """At most ``max_fanout`` of one direction's edges at ``current`` (#441).

        Outgoing and incoming edges are clamped alike, each with its own
        ``fanout_clamped`` warning, so a high in-degree hub is clamped and
        Truncation-marked too. ``edges`` are already ranked by observables.
        """
        if len(edges) <= self.caps.max_fanout:
            return edges
        if fanout_warnings is not None:
            fanout_warnings.append(f"fanout_clamped|{current}|{len(edges)}/{self.caps.max_fanout}")
        return edges[: self.caps.max_fanout]

    def _walk_edges(
        self,
        current: str,
        want: str,
        relations: frozenset[str] | None,
    ) -> list[Record]:
        """Edges at ``current`` in direction ``want`` ("out" or "in"), ranked.

        With ``relations`` (standard names) only edges of those types are read,
        from the adjacency index buckets (MemStore.typed_edges), never the rest.
        """
        if relations is None:
            edges = self._edges_from(current) if want == "out" else self._edges_to(current)
            return ranked(edges, resolve=self.resolve_one)
        rec = self.resolve_one(current)
        hid = rec.hid if rec is not None else current
        picked: list[Record] = []
        for rel in sorted(relations):
            picked.extend(self.typed_edges(hid, rel, want))
        return ranked(picked, resolve=self.resolve_one)

    def neighbors(
        self,
        node_id: str,
        depth: int = 1,
        *,
        fanout_warnings: list[str] | None = None,
        relations: frozenset[str] | None = None,
        direction: str = "both",
    ) -> list[Record]:
        """BFS neighbourhood of ``node_id`` within ``depth`` hops.

        ``relations`` (standard relation names) keeps only edges of those types
        and the nodes reached through them; ``direction`` "out" follows edges
        whose src is the current node, "in" edges whose dist is, "both" either
        (#436, #437, MN-REQ-04.13). Both filters apply during the walk, before
        the fan-out clamp, which applies to each direction (#441, MN-REQ-05.2).
        """
        depth = min(depth, self.caps.max_depth)
        want_out = direction in ("out", "both")
        want_in = direction in ("in", "both")
        rec0 = self.resolve_one(node_id)
        if rec0 is None:
            return []
        node_id = rec0.hid
        if node_id not in self._by_hid:
            return []
        visited: set[str] = {node_id}
        node_results: list[Record] = []
        edge_results: list[Record] = []
        edge_seen: set[str] = set()
        queue: deque[tuple[str, int]] = deque([(node_id, 0)])
        while queue:
            current, d = queue.popleft()
            if d >= depth:
                continue
            out_edges: list[Record] = []
            in_edges: list[Record] = []
            if want_out:
                out_edges = self._clamp_fanout(
                    current, self._walk_edges(current, "out", relations), fanout_warnings
                )
            if want_in:
                in_edges = self._clamp_fanout(
                    current, self._walk_edges(current, "in", relations), fanout_warnings
                )
            for edge in ranked(out_edges + in_edges, resolve=self.resolve_one):
                if edge.hid in edge_seen:
                    continue
                edge_seen.add(edge.hid)
                edge_results.append(edge)
                for endpoint in (edge.fields.get("src"), edge.fields.get("dist")):
                    if not endpoint or endpoint in visited:
                        continue
                    if endpoint not in self._by_hid:
                        continue
                    visited.add(endpoint)
                    node_results.append(self._by_hid[endpoint])
                    queue.append((endpoint, d + 1))
        if node_id in self._by_hid:
            seed = self._by_hid[node_id]
            others = ranked(
                [r for r in node_results if r.hid != node_id],
                resolve=self.resolve_one,
            )
            node_results = [seed] + others
        return node_results + ranked(edge_results, resolve=self.resolve_one)

    def shortest_path(
        self,
        src: str,
        dst: str,
        *,
        max_hops: int,
        relations: frozenset[str] | None = None,
        direction: str = "both",
        budget: int | None = None,
        active_only: bool = True,
    ) -> tuple[list[Record] | None, bool]:
        """One shortest path ``src`` .. ``dst`` within ``max_hops`` (#439, MN-REQ-04.14).

        BFS from ``src`` over the walk filters (``relations``, ``direction`` as
        in ``neighbors``); no fan-out clamp, since a clamp would hide paths, but
        at most ``budget`` nodes are examined. Returns ``(path, exhausted)``:
        ``path`` alternates node, edge, node, ... from src to dst, or None when
        no path exists within the bound; ``exhausted`` is True when the budget
        ran out first (so None does not prove there is no path). Ties between
        equally short paths go to the first edge in observable rank order
        (MN-REQ-04.11), never hid or CREATE order.
        """
        if budget is None:
            budget = PATH_MAX_EXAMINED  # read at call time (tests may lower it)
        start = self.resolve_one(src)
        goal = self.resolve_one(dst)
        if start is None or goal is None:
            return None, False
        if start.hid == goal.hid:
            return [start], False
        want_out = direction in ("out", "both")
        want_in = direction in ("in", "both")
        parent: dict[str, tuple[str, Record]] = {}
        visited: set[str] = {start.hid}
        frontier: list[str] = [start.hid]
        examined = 0
        for _hop in range(max(0, max_hops)):
            nxt: list[str] = []
            for current in frontier:
                examined += 1
                if examined > budget:
                    return None, True
                edges: list[Record] = []
                if want_out:
                    edges.extend(self._walk_edges(current, "out", relations))
                if want_in:
                    edges.extend(self._walk_edges(current, "in", relations))
                for edge in ranked(edges, resolve=self.resolve_one):
                    if active_only and edge.is_recyclable():
                        continue
                    a = edge.fields.get("src") or ""
                    b = edge.fields.get("dist") or ""
                    other = b if a == current else a
                    if not other or other in visited or other not in self._by_hid:
                        continue
                    node = self._by_hid[other]
                    if active_only and node.is_recyclable():
                        continue
                    visited.add(other)
                    parent[other] = (current, edge)
                    if other == goal.hid:
                        path: list[Record] = [node]
                        at = other
                        while at != start.hid:
                            prev, via = parent[at]
                            path.extend([via, self._by_hid[prev]])
                            at = prev
                        path.reverse()
                        return path, False
                    nxt.append(other)
            if not nxt:
                break
            frontier = nxt
        return None, False

    def context_walk_hops(
        self,
        *,
        anchor_id: str | None = None,
        depth: int = DEFAULT_QUERY_DEPTH,
        max_rows: int = DEFAULT_QUERY_MAX_ROWS,
        active_only: bool = False,
    ) -> list[tuple[str, str, str]]:
        """BFS walk hops from anchor: (src, relation, dst) tuples."""
        return self.context_walk(
            anchor_id=anchor_id, depth=depth, max_rows=max_rows, active_only=active_only
        )[0]

    def context_walk(
        self,
        *,
        anchor_id: str | None = None,
        depth: int = DEFAULT_QUERY_DEPTH,
        max_rows: int = DEFAULT_QUERY_MAX_ROWS,
        active_only: bool = False,
    ) -> tuple[list[tuple[str, str, str]], bool]:
        """BFS walk hops plus ``clipped``: True when a further hop was cut by max_rows."""
        depth = min(depth, self.caps.max_depth)
        rec0 = self.resolve_one(anchor_id) if anchor_id else None
        if rec0 is None:
            return [], False
        anchor_id = rec0.hid
        hops: list[tuple[str, str, str]] = []
        seen_edges: set[str] = set()
        visited: set[str] = {anchor_id}
        queue: deque[tuple[str, int]] = deque([(anchor_id, 0)])
        clipped = False
        while queue and not clipped:
            current, d = queue.popleft()
            if d >= depth:
                continue
            out_edges = self._clamp_fanout(current, self._walk_edges(current, "out", None), None)
            in_edges = self._clamp_fanout(current, self._walk_edges(current, "in", None), None)
            for edge in ranked(out_edges + in_edges, resolve=self.resolve_one):
                if active_only and edge.is_recyclable():
                    continue
                if edge.hid in seen_edges:
                    continue
                seen_edges.add(edge.hid)
                src = edge.fields.get("src", "")
                dst = edge.fields.get("dist", "")
                rel = standard_relation(edge.fields.get("relation", ""))
                if not rel or not src or not dst:
                    continue
                if src not in self._by_hid or dst not in self._by_hid:
                    continue
                if current not in (src, dst):
                    continue
                if len(hops) >= max_rows:
                    clipped = True
                    break
                hops.append((src, rel, dst))
                for endpoint in (src, dst):
                    if endpoint in visited:
                        continue
                    node = self._by_hid.get(endpoint)
                    if not node or (active_only and node.is_recyclable()):
                        continue
                    visited.add(endpoint)
                    queue.append((endpoint, d + 1))

        def _hop_key(t: tuple[str, str, str]) -> tuple:
            src, rel, dst = t
            src_rec = self._by_hid.get(src)
            dst_rec = self._by_hid.get(dst)
            return (
                node_rank_key(src_rec) if src_rec is not None else ("", ()),
                rel,
                node_rank_key(dst_rec) if dst_rec is not None else ("", ()),
            )

        return sorted(hops, key=_hop_key), clipped

    def default_anchor(self) -> str | None:
        for rid in reversed(self.write_order):
            rec = self._by_hid.get(rid)
            if rec and rec.tag != "LAW":
                return rid
        return None

    def _law_scope_mode(self) -> str:
        """Return ``linked`` when LAW06 requests EDG-scoped warm; else ``all``."""
        for rid in self._by_tag.get("LAW", set()):
            rec = self._by_hid.get(rid)
            if rec and rec.fields.get("mechanism") == "law_scope":
                mode = rec.fields.get("constraint", "all")
                return "linked" if mode == "linked_from_anchor" else "all"
        return "all"

    @staticmethod
    def _is_engine_law_id(law_id: str) -> bool:
        return law_id in _ENGINE_LAW_IDS or bool(_ENGINE_LAW_ID_RE.match(law_id))

    @staticmethod
    def _is_universal_law(rec: Record) -> bool:
        return rec.fields.get("constraint") == "*"

    def _collect_linked_law_ids(
        self,
        anchor_id: str | None,
        context_node_ids: set[str],
        *,
        link_depth: int,
        active_only: bool,
    ) -> set[str]:
        law_ids: set[str] = set()
        for rid in self._by_tag.get("LAW", set()):
            rec = self._by_hid.get(rid)
            if not rec:
                continue
            if self._is_engine_law_id(rec.id) or self._is_universal_law(rec):
                law_ids.add(rid)

        seeds = set(context_node_ids)
        if anchor_id:
            seeds.add(anchor_id)

        queue: deque[tuple[str, int]] = deque()
        seen: set[str] = set()
        for sid in seeds:
            if sid in self._by_hid and sid not in seen:
                seen.add(sid)
                queue.append((sid, 0))

        while queue:
            nid, d = queue.popleft()
            rec = self._by_hid.get(nid)
            if rec and rec.tag == "LAW":
                law_ids.add(nid)
            if d >= link_depth:
                continue
            for edge in self._edges_from(nid) + self._edges_to(nid):
                if active_only and edge.is_recyclable():
                    continue
                rel = standard_relation(edge.fields.get("relation", ""))
                if rel not in _LAW_LINK_RELATIONS:
                    continue
                src = edge.fields.get("src", "")
                dist = edge.fields.get("dist", "")
                other = dist if src == nid else src if dist == nid else None
                if not other or other not in self._by_hid:
                    continue
                if other not in seen:
                    seen.add(other)
                    queue.append((other, d + 1))
        return law_ids

    def _law_rows_for_context(
        self,
        *,
        anchor_id: str | None,
        context_node_ids: set[str],
        depth: int,
        active_only: bool,
    ) -> list[Record]:
        if self._law_scope_mode() == "linked":
            link_depth = max(depth + 2, 4)
            linked = self._collect_linked_law_ids(
                anchor_id,
                context_node_ids,
                link_depth=link_depth,
                active_only=active_only,
            )
            return ranked(
                (self._by_hid[i] for i in linked if i in self._by_hid),
                resolve=self.resolve_one,
            )
        return ranked(
            (self._by_hid[i] for i in self._by_tag.get("LAW", set()) if i in self._by_hid),
            resolve=self.resolve_one,
        )

    def context_pack(
        self,
        *,
        anchor_id: str | None = None,
        anchor_ids: list[str] | None = None,
        depth: int = DEFAULT_QUERY_DEPTH,
        max_rows: int = DEFAULT_QUERY_MAX_ROWS,
        active_only: bool = False,
        stale_warnings: list[tuple[Record, str]] | None = None,
        clip_notes: list[dict] | None = None,
        relations: frozenset[str] | None = None,
        direction: str = "both",
        page: dict | None = None,
    ) -> list[Record]:
        """Bounded neighbourhood of the anchors (LAW rows first), max_rows rows.

        ``page`` turns on neighbourhood paging (#438, MN-REQ-14.13): pass
        ``{"offset": n}``; the rows kept are ``offset .. offset + max_rows`` of
        the one ranked neighbourhood (seeds, other nodes, edges) instead of the
        first ``max_rows``, LAW rows come on the first page only, a page clip is
        not a Truncation, and ``page["next"]`` is set to the next offset, or
        None on the last page. Pages joined give the rows of one read with a
        large enough max_rows while the store is unchanged.
        """
        if clip_notes is not None and depth > self.caps.max_depth:
            clip_notes.append(
                {
                    "reason": "depth",
                    "offered": depth,
                    "kept": self.caps.max_depth,
                }
            )
        depth = min(depth, self.caps.max_depth)
        ids: list[str] = []
        for aid in list(anchor_ids or []):
            rec = self.resolve_one(aid) if aid else None
            if rec is not None and rec.hid not in ids:
                ids.append(rec.hid)
        if anchor_id:
            rec = self.resolve_one(anchor_id)
            if rec is not None and rec.hid not in ids:
                ids.append(rec.hid)
        if not ids:
            fallback = self.default_anchor()
            if fallback:
                ids = [fallback]
        ids = [
            r.hid
            for r in ranked(
                (self._by_hid[i] for i in ids if i in self._by_hid),
                resolve=self.resolve_one,
            )
        ]
        payload: list[Record] = []
        context_node_ids: set[str] = set()
        seen: set[str] = set()
        for aid in ids:
            if aid not in self._by_hid:
                continue
            fanout: list[str] = []
            subgraph = self.neighbors(
                aid, depth, fanout_warnings=fanout, relations=relations, direction=direction
            )
            for w in fanout:
                emit_wrn(*w.split("|", 1))
                if clip_notes is not None:
                    parts = w.split("|")
                    offered = kept = None
                    if len(parts) >= 3 and "/" in parts[2]:
                        raw_n, raw_cap = parts[2].split("/", 1)
                        try:
                            offered, kept = int(raw_n), int(raw_cap)
                        except ValueError:
                            offered, kept = None, None
                    note: dict = {"reason": "fanout"}
                    if offered is not None and kept is not None:
                        note["offered"] = offered
                        note["kept"] = kept
                    clip_notes.append(note)
            for rec in subgraph:
                if rec.hid in seen:
                    continue
                if active_only and rec.is_recyclable():
                    if stale_warnings is not None:
                        stale_warnings.append((rec, "stale_in_context"))
                    continue
                seen.add(rec.hid)
                payload.append(rec)
                if rec.kind == "node":
                    context_node_ids.add(rec.hid)
        seed_set = set(ids)
        nodes = [r for r in payload if r.kind == "node"]
        edges = [r for r in payload if r.kind == "edge"]
        seed_nodes = [r for r in nodes if r.hid in seed_set]
        seed_nodes = ranked(seed_nodes, resolve=self.resolve_one)
        other_nodes = ranked(
            [r for r in nodes if r.hid not in seed_set],
            resolve=self.resolve_one,
        )
        combined = seed_nodes + other_nodes + ranked(edges, resolve=self.resolve_one)
        offered = len(combined)
        if page is not None:
            start = max(0, int(page.get("offset") or 0))
            end = start + max(1, max_rows)
            page["next"] = end if end < offered else None
            combined = combined[start:end]
        elif offered > max_rows:
            if clip_notes is not None:
                clip_notes.append({"reason": "max_rows", "offered": offered, "kept": max_rows})
            combined = combined[:max_rows]
        if not active_only and stale_warnings is not None:
            for rec in combined:
                if rec.is_recyclable():
                    stale_warnings.append((rec, "stale_in_context"))
        law_anchor = ids[0] if ids else None
        law_rows = self._law_rows_for_context(
            anchor_id=law_anchor,
            context_node_ids=context_node_ids,
            depth=depth,
            active_only=active_only,
        )
        if self._law_scope_mode() == "linked":
            law_ids = {r.hid for r in law_rows}
            combined = [r for r in combined if r.tag != "LAW" or r.hid not in law_ids]
        if page is not None and int(page.get("offset") or 0) > 0:
            return combined
        return law_rows + combined

    def to_jsonl_rows(self) -> list[dict]:
        rows: list[dict] = []
        for rid in self.write_order:
            rec = self._by_hid.get(rid)
            if rec:
                dump = rec.model_dump()
                dump.pop("hid", None)
                fields = dump.get("fields")
                if isinstance(fields, dict):
                    for key in SHAPE_DROP_KEYS:
                        fields.pop(key, None)
                rows.append(dump)
        return rows

    @classmethod
    def from_jsonl_rows(
        cls, rows: list[dict], tag_map: TagMap, caps: Caps | None = None
    ) -> MemStore:
        store = cls(tag_map, caps)
        records = [Record.model_validate(r) for r in rows]
        store.load_records(records)
        return store
