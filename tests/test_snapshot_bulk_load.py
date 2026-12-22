"""Snapshot bulk load (``MemStore.load_snapshot_rows``) against the per-row path.

The per-row path is ``upsert`` on each parsed row, in file order, which is what
load and restore did before the bulk path. Both must leave the same store:
rows, every index, insert order, change counters, stale counts and the bytes a
save writes; and a refused load must refuse with the same error.
"""

from __future__ import annotations

import copy
import random
import re

import pytest

from memnet.config import Caps
from memnet.exceptions import MemNetError
from memnet.mem_store import MemStore
from memnet.session import list_sessions
from memnet.snapshot import load_snapshot_text, materialise_snapshot_text, snapshot_text

_HEAD = """# memnet-snapshot-v1
@SNAP: 2|mn_0000b01c|2026-11-28T00:00:00Z|2026-11-29T00:00:00Z|600|1|2026-11-28T00:00:00Z
#@ACL:{"bind":null,"callers":[],"enabled":false}
# map
SCHEMA DOC ; fields=id title body
SCHEMA EDG ; fields=id src relation dist at attrs recycle
SCHEMA LAW ; fields=id name cycle mechanism constraint
SCHEMA TSK ; fields=id goal status note recycle
# relations
@REL: contains
@REL: dependsOn
@REL: governs
@REL: HAS_FACT
# records
"""


def _snap(rows: list[str]) -> str:
    return _HEAD + "\n".join(rows) + "\n"


def _per_row(monkeypatch: pytest.MonkeyPatch) -> None:
    """Route load_snapshot_rows to the old loop (upsert per row)."""
    monkeypatch.setattr(
        MemStore,
        "load_snapshot_rows",
        lambda self, records, *, relations: self._upsert_each(records, relations),
    )


def _state(store: MemStore, *, same_hids: bool = False) -> dict:
    """Everything the store holds, with hids renamed by insert position."""
    bh = store._by_hid
    names = {h: f"#{i}" for i, h in enumerate(dict.keys(bh))}

    def c(x):
        if isinstance(x, str):
            return names.get(x, x)
        if isinstance(x, tuple):
            return tuple(c(y) for y in x)
        return x

    def setl(s):  # set contents (order is hash-dependent across different hids)
        return sorted(c(h) for h in s) if not same_hids else [c(h) for h in s]

    rows = [
        (c(h), r.tag, [(k, c(v)) for k, v in r.fields.items()], r.agent, c(r.hid))
        for h, r in dict.items(bh)
    ]
    stamps = [r.written_at for r in dict.values(bh)]
    assert all(isinstance(t, float) for t in stamps)
    assert stamps == sorted(stamps)
    out = {
        "rows": rows,
        "write_order": [c(h) for h in store.write_order],
        "seq": [(c(h), n) for h, n in bh._seq.items()],
        "next_seq": bh._next_seq,
        "ix": [(c(h), v) for h, v in bh._ix.items()],
        "nick": [(k, setl(v)) for k, v in bh._nick.items()],
        "tag_keys": [(t, list(cn.items())) for t, cn in bh._tag_keys.items()],
        "hw": list(bh._hw.items()),
        # bucket layout may differ (a per-row reindex discards and re-adds);
        # every read sorts a bucket by insert seq, so compare contents.
        "adj": [(c(k), sorted(c(h) for h in v)) for k, v in bh._adj.items()],
        "eix": [(c(h), c(v)) for h, v in bh._eix.items()],
        "by_tag": [(t, setl(v)) for t, v in store._by_tag.items()],
        "src": [(c(k), setl(v)) for k, v in store._edges_by_src.items()],
        "dist": [(c(k), setl(v)) for k, v in store._edges_by_dist.items()],
        "dirty": sorted(c(h) for h in store._dirty),
        "dirty_all": store._dirty_all,
        "touched": sorted(c(h) for h in bh._stale.touched),
        "stale_full": bh._stale.full,
        "counters": (store._version, bh.version, store.change_count),
        "hw_api": store.id_high_water(),
        "nicknames": sorted(store.nickname_set()),
        "verify": store.verify_indexes(),
    }
    out["stale_counts"] = store._by_hid.stale_counts()
    return out


def _both(text: str, monkeypatch: pytest.MonkeyPatch):
    """(bulk, per-row) result of materialise_snapshot_text: entry or MemNetError."""

    def run():
        try:
            return materialise_snapshot_text(text)
        except MemNetError as exc:
            return exc

    bulk = run()
    with monkeypatch.context() as m:
        _per_row(m)
        old = run()
    return bulk, old


def _err(exc: MemNetError) -> tuple:
    return (exc.code, exc.message, exc.exit_code, str(exc))


def _save_body(ss) -> str:
    text = snapshot_text(ss)
    return "\n".join(line for line in text.splitlines() if not line.startswith("@SNAP:"))


def _assert_same(text: str, monkeypatch: pytest.MonkeyPatch) -> None:
    bulk, old = _both(text, monkeypatch)
    if isinstance(old, MemNetError):
        assert isinstance(bulk, MemNetError), "bulk loaded what per-row refused"
        assert _err(bulk) == _err(old)
        return
    assert not isinstance(bulk, MemNetError), f"bulk refused: {bulk}"
    assert _state(bulk.store) == _state(old.store)
    assert bulk.store.verify_indexes() == []
    assert bulk.relations == old.relations


def _assert_same_load(text: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Registered load: same save bytes; a refusal registers nothing."""
    before = len(list_sessions())

    def run():
        try:
            return load_snapshot_text(text)
        except MemNetError as exc:
            return exc

    bulk = run()
    with monkeypatch.context() as m:
        _per_row(m)
        old = run()
    if isinstance(old, MemNetError):
        assert isinstance(bulk, MemNetError)
        assert _err(bulk) == _err(old)
        assert len(list_sessions()) == before
        return
    assert _save_body(bulk) == _save_body(old)
    assert _state(bulk.store) == _state(old.store)


# --- hand-written edge cases ---------------------------------------------------

_FORWARD = [
    "@EDG: E1|D1|contains|D2|||",  # both ends defined later: stay tokens
    "@DOC: D1|a|b",
    "@EDG: E2|D1|contains|D2|||",  # D2 still later
    "@DOC: D2|c|d",
    "@EDG: E3|D1|contains|D2|||",  # both resolve
]
_DUP_NICK = [
    "@DOC: D1|first|x",
    "@EDG: E1|D1|contains|D1|||",  # unique so far: resolves to the first D1
    "@DOC: D1|second|y",
    "@EDG: E2|D1|dependsOn|D1|||",  # now ambiguous: stays the token
    "@DOC: D1|third|z",
    "@EDG: E3|D1|dependsOn|D9|||",
]
_MIXED = [
    "@LAW: LAW01|n|c|law_scope|*",
    "@DOC: D1|a|b",
    "@PROXY: P1|mn_other|X1|",
    "@EDG: E1|D1|governs|P1|||",
    "@EDG: |P1|dependsOn|D404|||",  # id-less edge, missing end
    "@EDG: |E1|HAS_FACT|LAW01|||",  # ends are an edge id and a LAW id
    "@EDG: E9|E9|contains|E9|||",  # its own id: not yet stored, stays a token
    "@TSK: T1|g|open||delete_on_settle",
    "@EDG: E10|T1|contains|nowhere|||recycle",
    "@EDG: E11|D1||T1|||",  # no relation
]


@pytest.mark.parametrize(
    "rows",
    [_FORWARD, _DUP_NICK, _MIXED, []],
    ids=["forward_refs", "duplicate_nicknames", "mixed_law_proxy_dangling", "empty"],
)
def test_bulk_equals_per_row(memnet_temp, monkeypatch, rows):
    _assert_same(_snap(rows), monkeypatch)
    _assert_same_load(_snap(rows), monkeypatch)


def test_forward_ref_resolution_matches_per_row(memnet_temp):
    """Pin the per-row rule itself: an endpoint resolves only to an earlier row."""
    store = materialise_snapshot_text(_snap(_FORWARD)).store
    by_id = {r.fields.get("id"): r for r in dict.values(store._by_hid) if r.tag == "EDG"}
    d1 = store.match_nickname("D1")
    assert by_id["E1"].fields["src"] == "D1" and by_id["E1"].fields["dist"] == "D2"
    assert by_id["E2"].fields["src"] == d1[0].hid and by_id["E2"].fields["dist"] == "D2"
    assert by_id["E3"].fields["dist"] == store.match_nickname("D2")[0].hid


def test_unknown_relation_refused_same(memnet_temp, monkeypatch):
    text = _snap(["@DOC: D1|a|b", "@EDG: E1|D1|contains|D1|||", "@EDG: E2|D1|bogusRel|D1|||"])
    bulk, old = _both(text, monkeypatch)
    assert isinstance(old, MemNetError) and old.code == "unknown_relation"
    assert _err(bulk) == _err(old)
    _assert_same_load(text, monkeypatch)


@pytest.mark.parametrize("cap", [1, 2, 3])
def test_row_cap_refused_at_same_row(memnet_temp, monkeypatch, cap):
    monkeypatch.setenv("MEMNET_MAX_ROWS", str(cap))
    rows = ["@LAW: LAW01|n|c|m|*", "@DOC: D1|a|b", "@DOC: D2|a|b", "@EDG: E1|D1|contains|D2|||"]
    rows += ["@LAW: LAW02|n|c|m|*", "@DOC: D3|a|b"]
    bulk, old = _both(_snap(rows), monkeypatch)
    assert isinstance(old, MemNetError) and old.code == "limit_exceeded"
    assert _err(bulk) == _err(old)
    _assert_same_load(_snap(rows), monkeypatch)


def test_row_cap_exactly_full_loads(memnet_temp, monkeypatch):
    monkeypatch.setenv("MEMNET_MAX_ROWS", "3")
    rows = ["@DOC: D1|a|b", "@LAW: LAW01|n|c|m|*", "@DOC: D2|a|b", "@EDG: E1|D1|contains|D2|||"]
    _assert_same(_snap(rows), monkeypatch)
    _assert_same_load(_snap(rows), monkeypatch)


def test_law_rows_dropped_same_and_cap_ignored(memnet_temp, monkeypatch):
    """Old LAW rows are dropped on load by both paths; MEMNET_MAX_LAW no longer refuses."""
    monkeypatch.setenv("MEMNET_MAX_LAW", "1")
    rows = ["@LAW: LAW01|n|c|m|*", "@DOC: D1|a|b", "@LAW: LAW02|n|c|m|*"]
    bulk, old = _both(_snap(rows), monkeypatch)
    assert not isinstance(old, MemNetError)
    assert not isinstance(bulk, MemNetError)
    _assert_same_load(_snap(rows), monkeypatch)
    store = materialise_snapshot_text(_snap(rows)).store
    assert [r.tag for r in store.list_records(active_only=True)] == ["DOC"]


def test_fallbacks_and_bulk_flag(memnet_temp, monkeypatch):
    """Bulk runs on a clean file; a refused row or a non-empty store uses upsert."""
    entry = materialise_snapshot_text(_snap(_MIXED))
    fresh = MemStore(entry.tag_map, entry.store.caps)
    recs = copy.deepcopy(
        [dict.__getitem__(entry.store._by_hid, h) for h in entry.store.write_order]
    )
    assert fresh.load_snapshot_rows(recs, relations=set(entry.relations)) is True
    # A second call on a non-empty store is the per-row path (an upsert of the same hids).
    assert fresh.load_snapshot_rows(copy.deepcopy(recs), relations=set(entry.relations)) is False
    assert fresh.verify_indexes() == []
    # A repeated hid falls back too: upsert replaces, it does not duplicate.
    again = MemStore(entry.tag_map, entry.store.caps)
    dup = copy.deepcopy(recs[:2]) + copy.deepcopy(recs[:2])
    assert again.load_snapshot_rows(dup, relations=set(entry.relations)) is False
    assert len(again._by_hid) == 2 and again.write_order == [r.hid for r in recs[:2]]


def test_hid_token_resolves_like_per_row(memnet_temp, monkeypatch):
    """An endpoint token that is an earlier row's hid stays that hid; a later one does not."""
    entry = materialise_snapshot_text(_snap(["@DOC: D1|a|b", "@DOC: D2|a|b"]))
    tag_map, rels = entry.tag_map, set(entry.relations)
    d1, d2 = (dict.__getitem__(entry.store._by_hid, h) for h in entry.store.write_order)
    later = d2.model_copy(deep=True)
    later.hid = "_el_later"
    edge = materialise_snapshot_text(_snap(["@EDG: E1|x|contains|y|||"])).store
    e = next(iter(dict.values(edge._by_hid))).model_copy(deep=True)
    e.fields["src"], e.fields["dist"] = d1.hid, "_el_later"
    recs = [d1.model_copy(deep=True), e, later]

    def run(per_row: bool):
        store = MemStore(tag_map, entry.store.caps)
        batch = copy.deepcopy(recs)
        if per_row:
            store._upsert_each(batch, set(rels))
        else:
            assert store.load_snapshot_rows(batch, relations=set(rels)) is True
        return store

    a, b = run(False), run(True)
    assert _state(a) == _state(b)
    stored = dict.__getitem__(a._by_hid, e.hid)
    assert stored.fields["src"] == d1.hid and stored.fields["dist"] == "_el_later"


# --- generated snapshots -----------------------------------------------------

_RELS = ["contains", "dependsOn", "governs", "HAS_FACT", "hasFact"]


def _random_rows(rng: random.Random, n: int) -> list[str]:
    nicks = [f"D{i}" for i in range(max(2, n // 3))] + ["LAW01", "LAW02", "P1", "E1", "E7"]
    rows: list[str] = []
    for _ in range(n):
        roll = rng.random()
        if roll < 0.35:
            rows.append(f"@DOC: {rng.choice(nicks[:-5])}|t{rng.randrange(9)}|b")
        elif roll < 0.42:
            rows.append(f"@TSK: T{rng.randrange(5)}|g|open||{rng.choice(['', 'delete_on_settle'])}")
        elif roll < 0.46:
            rows.append(f"@LAW: LAW0{rng.randrange(1, 4)}|n|c|m|{rng.choice(['*', 'x'])}")
        elif roll < 0.50:
            rows.append(f"@PROXY: P{rng.randrange(3)}|mn_other|X{rng.randrange(3)}|")
        else:
            eid = rng.choice(["", "", f"E{rng.randrange(12)}"])
            src = rng.choice(nicks + ["", "Z9", "T1"])
            dist = rng.choice(nicks + ["", "Q404"])
            rel = rng.choice(_RELS + [""])
            rec = rng.choice(["", "delete_on_settle"])
            rows.append(f"@EDG: {eid}|{src}|{rel}|{dist}|||{rec}")
    return rows


@pytest.mark.parametrize("seed", range(40))
def test_bulk_equals_per_row_generated(memnet_temp, monkeypatch, seed):
    rng = random.Random(seed)
    rows = _random_rows(rng, rng.randrange(1, 120))
    if seed % 5 == 4:
        monkeypatch.setenv("MEMNET_MAX_ROWS", str(rng.randrange(1, 60)))
    if seed % 7 == 6:
        monkeypatch.setenv("MEMNET_MAX_LAW", "1")
    if seed % 9 == 8:
        rows.insert(rng.randrange(len(rows) + 1), "@EDG: |D1|notARelation|D2|||")
    text = _snap(rows)
    _assert_same(text, monkeypatch)
    _assert_same_load(text, monkeypatch)


def test_round_trip_save_is_stable(memnet_temp):
    """A save of a bulk-loaded session loads back to the same bytes."""
    text = _snap(_MIXED + _FORWARD)
    saved = snapshot_text(load_snapshot_text(text))
    again = snapshot_text(load_snapshot_text(saved))
    strip = re.compile(r"(?m)^@SNAP:.*$")
    assert strip.sub("", again) == strip.sub("", saved)


@pytest.mark.parametrize("seed", range(10))
def test_same_records_same_iteration_order(memnet_temp, seed):
    """Fed the very same records, both paths build sets and dicts in the same order."""
    from memnet.snapshot import _parse_relations, _parse_sections
    from memnet.tag_map import load_persisted_map_from_lines, parse_line

    rng = random.Random(1000 + seed)
    text = _snap(_random_rows(rng, 400 if seed else 3000))
    from memnet.law_removed import strip_law

    _meta, map_lines, rel_lines, rec_lines = _parse_sections(text.splitlines())
    # The loader drops old LAW rows, SCHEMA LAW and their edges before parsing (MN-REQ-16.2).
    map_lines, rec_lines, _ = strip_law(map_lines, rec_lines)
    caps = Caps()
    tag_map = load_persisted_map_from_lines(map_lines, caps)
    rels = _parse_relations(rel_lines)
    used: set[str] = set()
    parsed = [
        parse_line(x, tag_map, caps, used_nicks=used, keep_edge_id_less=True) for x in rec_lines
    ]
    a, b = MemStore(tag_map, caps), MemStore(tag_map, caps)
    try:
        bulk = a.load_snapshot_rows(copy.deepcopy(parsed), relations=set(rels))
    except MemNetError:
        bulk = None
    try:
        b._upsert_each(copy.deepcopy(parsed), set(rels))
    except MemNetError:
        assert bulk is None or bulk is False
        return
    assert bulk is True
    assert _state(a, same_hids=True) == _state(b, same_hids=True)
    assert list(a.nickname_set()) == list(b.nickname_set())


def test_clean_load_takes_the_bulk_path(memnet_temp, monkeypatch):
    """Load, restore and checkpoint-verify do not go row by row on a clean file."""
    calls = []
    real = MemStore.load_snapshot_rows

    def spy(self, records, *, relations):
        calls.append(real(self, records, relations=relations))
        return calls[-1]

    monkeypatch.setattr(MemStore, "load_snapshot_rows", spy)
    monkeypatch.setattr(MemStore, "upsert", lambda *a, **k: pytest.fail("per-row upsert"))
    text = _snap(_MIXED + _FORWARD)
    materialise_snapshot_text(text)
    load_snapshot_text(text)
    load_snapshot_text(text, keep_id=True, preserve_clocks=True)
    assert calls == [True, True, True]


def test_direct_records_mixed_keys_and_raw_relations(memnet_temp):
    """Rows built in code (not parsed): key orders vary per row, relations are raw."""
    from memnet.models import Record

    def recs():
        return [
            Record(tag="DOC", fields={"id": "D1", "title": "a", "body": "b"}),
            Record(tag="DOC", fields={"body": "b", "id": "D2"}),
            Record(tag="DOC", fields={"zz": "1", "title": "t", "id": "D3", "extra": "x"}),
            Record(
                tag="EDG",
                fields={"id": "E1", "src": "D1", "relation": "HAS_FACT", "dist": "D2"},
            ),
            Record(
                tag="EDG",
                fields={"relation": "Contains", "dist": "D3", "src": "D2", "id": ""},
            ),
            Record(tag="EDG", fields={"src": "D3", "dist": "D1", "relation": ""}),
            Record(tag="DOC", fields={"title": "t", "id": "D7"}),
        ]

    base = recs()
    rels = {"hasFact", "contains"}
    tag_map = materialise_snapshot_text(_snap([])).tag_map
    a, b = MemStore(tag_map, Caps()), MemStore(tag_map, Caps())
    assert a.load_snapshot_rows(copy.deepcopy(base), relations=set(rels)) is True
    b._upsert_each(copy.deepcopy(base), set(rels))
    assert _state(a, same_hids=True) == _state(b, same_hids=True)
    rows = list(dict.values(a._by_hid))
    assert [r.fields.get("relation") for r in rows if r.tag == "EDG"] == [
        "hasFact",
        "contains",
        "",
    ]
