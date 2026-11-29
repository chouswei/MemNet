"""Load / write index upkeep: the skipped unindex and re-read match the old path.

``RecordTable.__setitem__`` no longer unindexes a brand-new hid, ``_index`` no
longer builds an empty bucket per row, and ``MemStore._index_edge`` re-reads the
row only when its index snapshots differ from its fields. The reference here is
the old code, kept verbatim in ``_OldTable`` / ``_OldStore``. Random sequences of
upsert, in-place edit (with and without a following write), reindex, delete,
rename, merge, rollback restore and reload run on both, and after every step the
indexes, the stale-index queue (the exact hids it will look at), the stale
counts and ``verify_indexes()`` must be equal.
"""

from __future__ import annotations

import copy
import random
from collections import Counter

import pytest

from memnet.config import standard_relation
from memnet.mem_store import MemStore, RecordTable, _split_suffix
from memnet.models import Record
from memnet.tag_map import load_map_from_lines


class _OldTable(RecordTable):
    """RecordTable with the pre-change ``_index`` and ``__setitem__``."""

    def _index(self, hid: str, rec: Record) -> None:
        self.version += 1
        self._stale.touched.add(hid)
        nick = rec.fields.get("id") or ""
        keys = tuple(rec.fields)
        self._ix[hid] = (nick, rec.tag, keys)
        if nick:
            self._nick.setdefault(nick, set()).add(hid)
            split = _split_suffix(nick)
            if split is not None:
                prefix, n = split
                if n > self._hw.get(prefix, -1):
                    self._hw[prefix] = n
        self._tag_keys.setdefault(rec.tag, Counter()).update(keys)
        if rec.tag == "EDG":
            src = rec.fields.get("src") or ""
            dist = rec.fields.get("dist") or ""
            rel = standard_relation(rec.fields.get("relation") or "")
            self._eix[hid] = (src, dist, rel)
            if src:
                self._adj.setdefault((src, rel, "out"), set()).add(hid)
            if dist:
                self._adj.setdefault((dist, rel, "in"), set()).add(hid)

    def __setitem__(self, hid: str, rec: Record) -> None:
        self.version += 1
        if not dict.__contains__(self, hid):
            self._seq[hid] = self._next_seq
            self._next_seq += 1
        self._unindex(hid)
        dict.__setitem__(self, hid, rec)
        self._index(hid, rec)


class _OldStore(MemStore):
    """MemStore with the pre-change ``_index_edge`` (always re-reads the row)."""

    def __init__(self, tag_map, caps=None) -> None:
        super().__init__(tag_map, caps)
        self._by_hid = _OldTable()

    def _index_edge(self, edge: Record) -> None:
        self._version += 1
        src = edge.fields.get("src", "")
        dist = edge.fields.get("dist", "")
        if src:
            self._edges_by_src.setdefault(src, set()).add(edge.hid)
        if dist:
            self._edges_by_dist.setdefault(dist, set()).add(edge.hid)
        if dict.get(self._by_hid, edge.hid) is edge:
            self._by_hid.reindex(edge.hid)


_MAP = ["@PRT: id|name|recycle", "@CFG: id|name|recycle"]
_RECYCLE = ["persistent", "delete_on_settle", ""]
_RELS = ["dependsOn", "DEPENDS_ON", "hasPart", "uses"]


def _tm():
    return load_map_from_lines(_MAP)


def _state(store: MemStore) -> dict:
    """Everything the indexes hold, in a comparable form (orders that are read kept)."""
    t = store._by_hid
    return {
        "rows": [(h, r.tag, dict(r.fields)) for h, r in dict.items(t)],
        "write_order": list(store.write_order),
        "nick": {k: set(v) for k, v in t._nick.items()},
        "ix": dict(t._ix),
        "seq": dict(t._seq),
        "next_seq": t._next_seq,
        "tag_keys": {k: Counter(v) for k, v in t._tag_keys.items()},
        "hw": dict(t._hw),
        "adj": {k: set(v) for k, v in t._adj.items()},
        "eix": dict(t._eix),
        "by_src": {k: set(v) for k, v in store._edges_by_src.items()},
        "by_dist": {k: set(v) for k, v in store._edges_by_dist.items()},
        "by_tag": {k: set(v) for k, v in store._by_tag.items()},
        "dirty": set(store._dirty),
        "nick_hids": {n: t.nick_hids(n) for n in t._nick},
        "adjacent": {k: t.adjacent(k[0], k[1], k[2]) for k in t._adj},
        "verify": store.verify_indexes(),
    }


def _stale_queue(store: MemStore) -> tuple[set[str], bool]:
    s = store._by_hid._stale
    return set(s.touched), s.full


class _Pair:
    """The same operation on an old-path store and a new-path store."""

    def __init__(self) -> None:
        self.old = _OldStore(_tm())
        self.new = MemStore(_tm())
        self.hid_n = 0

    def both(self):
        return (self.old, self.new)

    def upsert(self, tag: str, fields: dict[str, str], hid: str | None = None) -> None:
        if hid is None:
            self.hid_n += 1
            hid = f"h{self.hid_n}"
        for s in self.both():
            s.upsert(Record(tag=tag, fields=dict(fields), hid=hid))


def _node_hids(store):
    return [h for h, r in dict.items(store._by_hid) if r.tag != "EDG"]


def _edge_hids(store):
    return [h for h, r in dict.items(store._by_hid) if r.tag == "EDG"]


def _token(rng, store) -> str:
    nodes = _node_hids(store)
    if nodes and rng.random() < 0.85:
        h = rng.choice(nodes)
        nick = dict.__getitem__(store._by_hid, h).fields.get("id")
        return nick if nick and rng.random() < 0.5 else h
    return f"MISSING{rng.randint(0, 2)}"


def _step(p: _Pair, rng: random.Random, n: int, trace: list[str]) -> None:
    ref = p.new
    op = rng.choice(
        ["node", "node", "edge", "edge", "edge", "update", "update_edge", "edit_write",
         "edit_edge_index", "edit_reindex", "edit_dirty", "del", "rename", "merge",
         "restore", "reload", "noop_reindex"]
    )  # fmt: skip
    trace.append(op)
    nodes, edges = _node_hids(ref), _edge_hids(ref)
    if op == "node":
        nick = rng.choice([f"N{n}", f"N{rng.randint(0, 9)}", ""])
        p.upsert(
            rng.choice(["PRT", "CFG"]),
            {"id": nick, "name": "x", "recycle": rng.choice(_RECYCLE)},
        )
    elif op == "edge":
        fields = {
            "id": rng.choice([f"E{n}", ""]),
            "src": _token(rng, ref),
            "dist": _token(rng, ref),
            "relation": rng.choice(_RELS),
        }
        p.upsert("EDG", fields)
    elif op == "update" and nodes:
        h = rng.choice(nodes)
        cur = dict.__getitem__(ref._by_hid, h)
        fields = dict(cur.fields)
        fields["name"] = f"v{n}"
        if rng.random() < 0.4:
            fields["extra"] = "y"
        p.upsert(cur.tag, fields, hid=h)
    elif op == "update_edge" and edges:
        h = rng.choice(edges)
        fields = dict(dict.__getitem__(ref._by_hid, h).fields)
        fields[rng.choice(["src", "dist", "relation"])] = (
            rng.choice(_RELS) if rng.random() < 0.3 else _token(rng, ref)
        )
        p.upsert("EDG", fields, hid=h)
    elif op in ("edit_write", "edit_edge_index", "edit_reindex", "edit_dirty") and (nodes or edges):
        h = rng.choice(nodes + edges)
        is_edge = h in edges
        if is_edge:
            key = rng.choice(["src", "dist", "relation", "recycle", "id", "name"])
        else:
            key = rng.choice(["id", "name", "recycle", "extra"])
        val = rng.choice([f"N{rng.randint(0, 9)}", "persistent", "delete_on_settle", ""])
        drop = rng.random() < 0.15
        endpoint_edit = is_edge and key in ("src", "dist", "relation")
        if op == "edit_edge_index" and not is_edge and not endpoint_edit:
            trace[-1] = op + "(nowrite)"  # an in-place edit only; no mutator runs
        for s in p.both():
            rec = dict.__getitem__(s._by_hid, h)
            if endpoint_edit:
                s._unindex_edge(rec)
            if drop:
                rec.fields.pop(key, None)
            else:
                rec.fields[key] = val
        for s in p.both():
            rec = dict.__getitem__(s._by_hid, h)
            if op == "edit_write":
                s.upsert(Record(tag=rec.tag, fields=dict(rec.fields), hid=h))
            elif op == "edit_edge_index" and is_edge:
                s.mark_dirty(h)
                s._index_edge(rec)
            elif op == "edit_reindex":
                s.reindex(h)
            elif op == "edit_dirty":
                s.mark_dirty(h)
            # else: left stale on purpose (both sides), until a later write.
    elif op == "noop_reindex" and edges:
        h = rng.choice(edges)
        for s in p.both():
            s._index_edge(dict.__getitem__(s._by_hid, h))
    elif op == "del" and (nodes or edges):
        h = rng.choice(nodes + edges)
        for s in p.both():
            s.delete(h)
    elif op in ("rename", "merge") and nodes:
        h = rng.choice(nodes)
        old_nick = dict.__getitem__(ref._by_hid, h).fields.get("id") or h
        new_nick = f"N{rng.randint(0, 12)}" if op == "merge" else f"R{n}"
        results = []
        for s in p.both():
            try:
                s.rename_id(old_nick, new_nick, merge=op == "merge")
                results.append("ok")
            except Exception as exc:  # noqa: BLE001 - both sides must refuse alike
                results.append(type(exc).__name__ + str(exc))
        assert results[0] == results[1], trace[-6:]
        if results[0] != "ok" or old_nick == new_nick:
            trace[-1] = op + "(nowrite)"  # refused or a no-op rename writes nothing
    elif op == "restore" and (nodes or edges):
        # Order-exact rollback of a delete (D8), on both sides.
        h = rng.choice(nodes + edges)
        for s in p.both():
            backup = copy.deepcopy(dict.__getitem__(s._by_hid, h))
            s.begin_order_journal()
            s.delete(h)
            journal = s.end_order_journal()
            s.restore_row(backup, journal)
            s.finish_restore(journal)
    elif op == "reload":
        for s in p.both():
            rows = [copy.deepcopy(s._by_hid[h]) for h in s.write_order if h in s._by_hid]
            s.load_records(rows)
    else:
        trace[-1] = op + "(skip)"


def _check(p: _Pair, trace: list[str], before: int) -> int:
    old_q, new_q = _stale_queue(p.old), _stale_queue(p.new)
    assert new_q == old_q, ("stale queue", trace[-6:])
    assert _state(p.new) == _state(p.old), trace[-6:]
    after = p.new.change_count
    if trace[-1].endswith("(skip)"):
        assert after == before, trace[-6:]
    elif trace[-1].endswith("(nowrite)"):
        assert after >= before, trace[-6:]
    else:
        assert after > before, ("change_count must move on every write", trace[-6:])
    return after


@pytest.mark.parametrize("seed", range(40))
def test_random_ops_match_old_path(seed):
    rng = random.Random(seed)
    p = _Pair()
    trace: list[str] = []
    count = p.new.change_count
    for n in range(120):
        _step(p, rng, n, trace)
        count = _check(p, trace, count)
        if rng.random() < 0.3:
            # Settle sometimes, so the stale queue both empties and accumulates.
            assert p.new._by_hid.stale_counts() == p.old._by_hid.stale_counts(), trace[-6:]
            assert _stale_queue(p.new) == _stale_queue(p.old), trace[-6:]
    assert p.new._by_hid.stale_counts() == p.old._by_hid.stale_counts()
    # Repair any row left edited in place, then both must verify clean.
    for s in p.both():
        for h in list(dict.keys(s._by_hid)):
            s.reindex(h)
    assert p.new.verify_indexes() == p.old.verify_indexes() == []
    assert _state(p.new) == _state(p.old)


def _edge_fields(nick: str, src: str, dist: str, rel: str) -> dict[str, str]:
    return {"id": nick, "src": src, "dist": dist, "relation": rel}


def _load_rows(n_nodes: int, n_edges: int, seed: int = 7) -> list[Record]:
    rng = random.Random(seed)
    rows = [
        Record(tag="PRT", fields={"id": f"P{i}", "name": "x", "recycle": "persistent"}, hid=f"n{i}")
        for i in range(n_nodes)
    ]
    for i in range(n_edges):
        rows.append(
            Record(
                tag="EDG",
                fields={
                    "id": f"E{i}" if i % 3 else "",
                    "src": f"P{rng.randrange(n_nodes)}",
                    "dist": f"P{rng.randrange(n_nodes + 5)}",  # a few dangling
                    "relation": rng.choice(_RELS),
                },
                hid=f"e{i}" if i % 3 == 0 else f"E{i}",
            )
        )
    # A row that reuses a loaded hid: it overwrites, so it alone is unindexed.
    rows.append(Record(tag="PRT", fields={"id": "P1", "name": "dup", "recycle": ""}, hid="n1"))
    return rows


def test_load_records_matches_old_path_and_verifies():
    old, new = _OldStore(_tm()), MemStore(_tm())
    rows = _load_rows(300, 900)
    old.load_records(copy.deepcopy(rows))
    new.load_records(copy.deepcopy(rows))
    assert _stale_queue(new) == _stale_queue(old)
    assert _state(new) == _state(old)
    # The repeated hid puts n1 in write_order twice (I1 gap on this test-only path;
    # test_order_invariant.py holds it as a strict xfail). Every index is exact.
    assert new.verify_indexes() == ["write_order differs from table order"]
    assert new._by_hid.stale_counts() == old._by_hid.stale_counts()


def test_load_skips_redundant_unindex_and_reread(monkeypatch):
    """Load indexes each row once: no unindex of a new hid, no edge re-read."""
    calls = Counter()
    real_unindex, real_reindex = RecordTable._unindex, RecordTable.reindex

    def unindex(self, hid):
        calls["unindex"] += 1
        return real_unindex(self, hid)

    def reindex(self, hid):
        calls["reindex"] += 1
        return real_reindex(self, hid)

    monkeypatch.setattr(RecordTable, "_unindex", unindex)
    monkeypatch.setattr(RecordTable, "reindex", reindex)
    store = MemStore(_tm())
    store.load_records(_load_rows(50, 120))
    # The one row that reuses a hid overwrites a live row: that unindex stays.
    assert calls == Counter({"unindex": 1})
    # The repeated hid is in write_order twice (I1 gap, test-only path; see above).
    assert store.verify_indexes() == ["write_order differs from table order"]


def test_in_place_endpoint_edit_then_index_edge_still_rereads():
    """The reason ``_index_edge`` re-reads: an in-place endpoint edit reaches the adjacency."""
    store = MemStore(_tm())
    for nick in ("A", "B", "C"):
        store.upsert(Record(tag="PRT", fields={"id": nick, "name": "x"}, hid=nick))
    store.upsert(Record(tag="EDG", fields=_edge_fields("E1", "A", "B", "uses"), hid="E1"))
    edge = dict.__getitem__(store._by_hid, "E1")
    store._unindex_edge(edge)
    edge.fields["dist"] = "C"
    before = store.change_count
    store._index_edge(edge)
    assert store.change_count > before
    assert store.typed_edges("C", "uses", "in") == [edge]
    assert store.typed_edges("B", "uses", "in") == []
    assert store.verify_indexes() == []


def test_in_place_relation_and_key_edits_reread():
    """Relation change and a field added in place are both seen by ``_index_edge``."""
    store = MemStore(_tm())
    for nick in ("A", "B"):
        store.upsert(Record(tag="PRT", fields={"id": nick}, hid=nick))
    store.upsert(Record(tag="EDG", fields=_edge_fields("E1", "A", "B", "uses"), hid="E1"))
    edge = dict.__getitem__(store._by_hid, "E1")
    edge.fields["relation"] = "HAS_PART"
    edge.fields["note"] = "n"
    store._index_edge(edge)
    assert store.typed_edges("A", "hasPart", "out") == [edge]
    assert store.typed_edges("A", "uses", "out") == []
    assert store.field_key_counts("EDG")["note"] == 1
    assert store.verify_indexes() == []


def test_value_only_edit_still_reaches_stale_index():
    """A recycle flip in place leaves the index snapshot equal; the stale index still hears."""
    store = MemStore(_tm())
    for nick in ("A", "B"):
        store.upsert(Record(tag="PRT", fields={"id": nick}, hid=nick))
    store.upsert(
        Record(
            tag="EDG",
            fields={"id": "E1", "src": "A", "dist": "B", "relation": "uses", "recycle": ""},
            hid="E1",
        )
    )
    assert store._by_hid.stale_counts() == (0, 0, 0)
    edge = dict.__getitem__(store._by_hid, "E1")
    edge.fields["recycle"] = "delete_on_settle"
    store._index_edge(edge)
    assert "E1" in store._by_hid._stale.touched
    assert store._by_hid.stale_counts()[0] == 1
