"""Snapshot load seeds the session byte ledger and the stale index.

Claim under test: after a load, the ledger (``SessionBytes.seed``) and the stale
index (``StaleIndex._build``) hold exactly the state the first write used to
build from scratch: every per-row nick, byte count and extras entry, every
per-tag total and flag; every stale snapshot, owner, edge resolution, count and
set. It stays equal to a from-scratch rebuild after mixed writes, every load path
seeds, and the replies, warnings, refusals (the session byte cap boundary
included) and saved bytes are those of a load that does not seed.
"""

from __future__ import annotations

import random
import re

import pytest

from memnet import snapshot as snap_mod
from memnet.in_process_engine import run_argv
from memnet.registry import get_entry
from memnet.session import SessionStore
from memnet.session_bytes import SessionBytes, full_recount_total, ledger_for
from memnet.snapshot import (
    load_snapshot,
    load_snapshot_text,
    materialise_snapshot_text,
    snapshot_text,
)
from memnet.stale_index import StaleIndex

_HEAD = """# memnet-snapshot-v1
@SNAP: 2|mn_0000f157|2026-11-28T00:00:00Z|2026-11-29T00:00:00Z|600|1|2026-11-28T00:00:00Z
#@ACL:{"bind":null,"callers":[],"enabled":false}
# map
SCHEMA DOC ; fields=id title body
SCHEMA EDG ; fields=id src relation dist at attrs recycle
SCHEMA LAW ; fields=id name cycle mechanism constraint
SCHEMA NOTE ; fields=title body
SCHEMA TSK ; fields=id goal status note recycle
# relations
@REL: contains
@REL: dependsOn
@REL: governs
@REL: HAS_FACT
# records
"""

_WORDS = ["alpha", "beta", "a\\|b", "back\\\\slash", "line\\nbreak", "café", "☃", ""]
_WORDS += ["\\x20lead", "trail\\u3000", "\\x09"]  # edge whitespace, escaped on emit
_RELS = ["contains", "dependsOn", "governs", "HAS_FACT", "hasFact", ""]


def _text(rows: list[str]) -> str:
    return _HEAD + "\n".join(rows) + "\n"


def _rows(rng: random.Random, n: int) -> list[str]:
    """About ``n`` rows shaped like the bench snapshots: 3 edges per node, LAW,
    PROXY, an id-less tag, id-less and dangling edges, escapes, recycle marks."""
    nodes = max(4, n // 4)
    rows: list[str] = []
    nicks: list[str] = []
    for i in range(nodes):
        w = rng.choice(_WORDS)
        roll = i % 10
        if roll < 5:
            nick = f"D{i}" if rng.random() > 0.01 else "D0"  # a few repeated nicknames
            rows.append(f"@DOC: {nick}|{w} {i}|{rng.choice(_WORDS)}")
        elif roll < 8:
            nick = f"T{i}"
            rec = "delete_on_settle" if i % 7 == 0 else ""
            rows.append(f"@TSK: {nick}|g {w}|open|{rng.choice(_WORDS)}|{rec}")
        elif roll == 8:
            nick = f"P{i}"
            rows.append(f"@PROXY: {nick}|mn_other|X{i}|")
        elif i < 200:  # an id-less tag widens per row: keep it under the field cap
            nick = ""
            rows.append(f"@NOTE: {w}|n{i}")
        else:
            nick = f"D{i}"
            rows.append(f"@DOC: {nick}|{w}|x")
        if nick:
            nicks.append(nick)
    rows.append("@LAW: LAW01|n|c|law_scope|*")
    for j in range(n - len(rows)):
        eid = "" if j % 9 == 0 else f"E{j}"
        src = rng.choice(nicks)
        dist = rng.choice(nicks) if j % 23 else "nowhere"
        rel = rng.choice(_RELS)
        rec = "delete_on_settle" if j % 31 == 0 else ""
        rows.append(f"@EDG: {eid}|{src}|{rel}|{dist}|||{rec}")
    return rows


# --- state, field by field


def _nz(d) -> dict:
    return {k: v for k, v in d.items() if v}


def _ledger_state(led: SessionBytes, *, strict: bool = True) -> dict:
    """Every field of the ledger. ``strict=False`` drops zero counter entries: the
    incremental path decrements to zero and keeps the key (Counter equality does
    the same), a rebuild never makes one."""
    emit = led._emit_map
    c = dict if strict else _nz
    return {
        "valid": led.valid,
        "nick": dict(led.nick),
        "nick_kind": dict(led._nick_kind),
        "undecl": dict(led.undecl),
        "core": dict(led.core),
        "ctag": dict(led.ctag),
        "btrail": dict(led.btrail),
        "xtrail": dict(led.xtrail),
        "tag_n": c(led.tag_n),
        "tag_core": c(led.tag_core),
        "extras": {t: dict(r) for t, r in led.extras.items()},
        "extra_bytes": {t: c(s) for t, s in led.extra_bytes.items()},
        "nick_bytes": c(led.nick_bytes),
        "tag_btrail": c(led.tag_btrail),
        "tag_trail": dict(led.tag_trail),
        "no_id": led._no_id,
        "bases": dict(led._bases),
        "ndecl": dict(led._ndecl),
        "id_count": c(led.id_count),
        "leftover": c(led.leftover),
        "fixed_extra": led.fixed_extra,
        "opt": dict(led.opt),
        "opt_holders": {k: set(v) for k, v in led.opt_holders.items()},
        "opt_min": {k: v[:2] for k, v in led.opt_min.items()},
        "opt_trail": c(led.opt_trail),
        "opt_bytes": led.opt_bytes,
        "opt_last": led._opt_last,
        "schema_sig": led.schema_sig,
        "n_seen": led.n_seen,
        "schema_bytes": led._schema_bytes,
        "tainted": led._tainted,
        "emit_map": None if emit is None else {t: list(td.fields) for t, td in emit.tags.items()},
    }


def _rebuilt_ledger(ss) -> SessionBytes:
    """What the first sync after a load built before seeding: ``_rebuild``."""
    led = SessionBytes()
    led._store = ss.store
    sig = tuple((tag, tuple(td.fields)) for tag, td in ss.tag_map.tags.items())
    led._rebuild(ss, sig)
    return led


def _stale_state(idx: StaleIndex) -> dict:
    return {
        "full": idx.full,
        "snap": dict(idx.snap),
        "recyclable": idx.recyclable,
        "owners": {k: set(v) for k, v in idx.owners.items()},
        "tok_edges": {k: set(v) for k, v in idx.tok_edges.items()},
        "res": dict(idx.res),
        "refs": dict(idx.refs),
        "dangling": set(idx.dangling),
        "orphans": set(idx.orphans),
    }


def _settled_stale(table) -> StaleIndex:
    """What the first read after a load built before: ``_settle`` with every hid touched."""
    idx = StaleIndex()
    idx.full = False
    idx.touched.update(list(dict.keys(table)))
    idx._settle(table)
    return idx


def _assert_seeded_equals_rebuilt(ss, *, strict: bool = True) -> None:
    led = ledger_for(ss)
    if led.valid:
        want = _ledger_state(_rebuilt_ledger(ss), strict=strict)
        assert _ledger_state(led, strict=strict) == want
        assert led._total(ss) == full_recount_total(ss)
    table = ss.store._by_hid
    idx = table._stale
    assert idx.full is False
    assert _stale_state(idx) == _stale_state(_settled_stale(table))
    assert idx.counts(table) == table.stale_counts()


def _assert_live_equals_rebuilt(ss) -> None:
    """After writes: sync the live ledger and settle the live index, then compare."""
    from memnet.session_bytes import _sync_view

    _sync_view(ss)
    table = ss.store._by_hid
    table.stale_counts()
    _assert_seeded_equals_rebuilt(ss, strict=False)


# --- seeded == rebuilt at load


@pytest.mark.parametrize("n", [1_000, 10_000, 100_000], ids=["1k", "10k", "100k"])
def test_load_seed_equals_rebuild(memnet_temp, monkeypatch, n):
    monkeypatch.setenv("MEMNET_MAX_ROWS", str(2 * n))
    ss = load_snapshot_text(_text(_rows(random.Random(n), n)))
    led = ledger_for(ss)
    assert led.valid and led._store is ss.store
    assert ss.store._dirty == set() and ss.store._dirty_all is False
    assert ss.store._by_hid._stale.touched == set()
    _assert_seeded_equals_rebuilt(ss)


@pytest.mark.parametrize("seed", range(30))
def test_load_seed_equals_rebuild_random(memnet_temp, seed):
    rng = random.Random(seed)
    rows = _rows(rng, rng.randrange(5, 200))
    rng.shuffle(rows)  # forward references, edges before their ends
    ss = load_snapshot_text(_text(rows))
    _assert_seeded_equals_rebuilt(ss)


def test_seed_on_empty_and_on_leftover_collision(memnet_temp):
    _assert_seeded_equals_rebuilt(load_snapshot_text(_text([])))
    # A user id equal to a minted leftover nick taints the ledger: both builds give up.
    probe = load_snapshot_text(_text(["@NOTE: t|b"]))
    minted = ledger_for(probe).nick[probe.store.write_order[0]]
    ss = load_snapshot_text(_text(["@NOTE: t|b", f"@DOC: {minted}|x|y"]))
    # Same hid is not guaranteed across loads; a collision needs the same minted nick.
    led = ledger_for(ss)
    assert _ledger_state(led) == _ledger_state(_rebuilt_ledger(ss))
    _assert_seeded_equals_rebuilt(ss)


def test_seed_on_raw_stored_names_equals_rebuild(memnet_temp):
    """Load stores standard relation names; seed still folds a raw one as save does."""
    ss = load_snapshot_text(_text(_rows(random.Random(2), 300)))
    for rec in ss.store.list_records("EDG"):
        if rec.fields.get("relation") == "hasFact":
            rec.fields["relation"] = "HAS_FACT"  # a pre-fix store kept the raw name
    entry = get_entry(ss.session_id)
    seeded = SessionBytes()
    seeded.seed(entry)
    assert _ledger_state(seeded) == _ledger_state(_rebuilt_ledger(ss))
    assert seeded._total(ss) == full_recount_total(ss)


# --- every load path seeds; checkpoint verify does not


def _write(tmp_path, rows) -> str:
    path = tmp_path / "seed.snap"
    path.write_text(_text(rows), encoding="utf-8")
    return str(path)


def test_every_load_path_seeds(memnet_temp, tmp_path, monkeypatch):
    rows = _rows(random.Random(7), 600)
    path = _write(tmp_path, rows)
    # session load (CLI) and load_snapshot
    r = run_argv(["session", "load", "--file", path, "--ttl", "60"])
    assert r["exit_code"] == 0, r["stderr"]
    sid = re.search(r"@SESSION: (\S+?)\|", r["stdout"]).group(1)
    _assert_seeded_equals_rebuilt(SessionStore(sid))
    _assert_seeded_equals_rebuilt(load_snapshot(path))
    # upgrade / restart restore: same id, kept clocks
    ss = load_snapshot_text(_text(rows), keep_id=True, preserve_clocks=True)
    assert ss.session_id == "mn_0000f157"
    _assert_seeded_equals_rebuilt(ss)
    # expire restore by known id: save, drop from RAM, load by --session
    out = tmp_path / "exp"
    out.mkdir()
    monkeypatch.setenv("MEMNET_EXPIRE_SNAPSHOT_DIR", str(out))
    ss = load_snapshot_text(_text(rows), keep_id=True)
    from memnet.registry import remove_entry
    from memnet.session import expire_snap_path

    snap_mod.write_snapshot(ss, expire_snap_path(ss.session_id, ss.caps))
    remove_entry(ss.session_id)
    r = run_argv(["session", "load", "--session", ss.session_id, "--ttl", "60"])
    assert r["exit_code"] == 0, r["stderr"]
    _assert_seeded_equals_rebuilt(SessionStore(ss.session_id))
    # checkpoint verify materialises a throwaway store and reads neither
    entry = materialise_snapshot_text(_text(rows))
    assert entry.bytes_ledger is None
    assert entry.store._by_hid._stale.full is True


def test_bulk_and_per_row_loads_seed_alike(memnet_temp, monkeypatch):
    text = _text(_rows(random.Random(3), 400))
    bulk = load_snapshot_text(text)
    monkeypatch.setattr(
        snap_mod.MemStore,
        "load_snapshot_rows",
        lambda self, records, *, relations: self._upsert_each(records, relations),
    )
    per_row = load_snapshot_text(text)
    _assert_seeded_equals_rebuilt(per_row)
    assert ledger_for(bulk)._total(bulk) == ledger_for(per_row)._total(per_row)
    assert bulk.store._by_hid.stale_counts() == per_row.store._by_hid.stale_counts()


# --- writes after a load: same state as a rebuild, same replies as no seed

_BATCH = [
    "MATCH (n:TSK {id:'T5'}) SET n.status = 'x'",
    "CREATE (:DOC {id:'DNEW1', title:'a|b', body:'café \\\\ z'})",
    "MATCH (a {id:'DNEW1'}), (b {id:'D1'}) CREATE (a)-[:contains {id:'ENEW1'}]->(b)",
    "MATCH (a {id:'DNEW1'}), (b {id:'D2'}) CREATE (a)-[:dependsOn]->(b)",
    "MATCH (n {id:'D3'}) DETACH DELETE n",
    "CREATE (:LAW {id:'LAW09', name:'n', cycle:'c', mechanism:'m', constraint:'*'})",
    "MATCH (a {id:'DNEW1'}), (b {id:'D1'}) CREATE (a)-[:notARelation {id:'EBAD'}]->(b)",
    "MATCH (n {id:'D11'}) SET n.id = 'D11x'",
    "MATCH (n {id:'D13'}) SET n.extra = 'zz|y'",
    "MATCH (n {id:'D15'}) SET n.recycle = 'delete_on_settle'",
    "MATCH ()-[e {id:'ENEW1'}]->() DELETE e",
    "MATCH ()-[e {id:'E1'}]->() DELETE e",
    "CREATE (:NOTE {title:'t', body:'b'})",
]


_TS = re.compile(r"\d{4}-\d\d-\d\dT[0-9:.]+Z")


def _norm(text: str, sid: str) -> str:
    return _TS.sub("TS", text.replace(sid, "SID"))


def _run_batch(sid: str, check) -> list[tuple]:
    out = []
    for stmt in _BATCH:
        r = run_argv(["mutate", "--stdin", "--session", sid], stdin=stmt + "\n")
        out.append((r["exit_code"], _norm(r["stdout"], sid), _norm(r["stderr"], sid)))
        check()
    for argv in (["update", "--stdin", "--session", sid],):
        r = run_argv(argv, stdin="MATCH (n {id:'D11'}) SET n.id = 'D11y'\n")
        out.append((r["exit_code"], _norm(r["stdout"], sid), _norm(r["stderr"], sid)))
        check()
    return out


def _load_and_run(path: str, *, seed: bool, monkeypatch) -> tuple[list[tuple], str]:
    """One fresh-process-like run: hids (``_elN``, leftover nicks) restart at the same seq."""
    import itertools

    import memnet.models as models

    monkeypatch.setattr(models, "_HID_SEQ", itertools.count(10**6))
    with monkeypatch.context() as m:
        if not seed:
            m.setattr(snap_mod, "_seed_write_state", lambda entry: None)
        r = run_argv(["session", "load", "--file", path, "--ttl", "60"])
    sid = re.search(r"@SESSION: (\S+?)\|", r["stdout"]).group(1)
    ss = SessionStore(sid)
    replies = [(r["exit_code"], _norm(r["stdout"], sid), _norm(r["stderr"], sid))]
    replies += _run_batch(sid, lambda: _assert_live_equals_rebuilt(ss))
    body = "\n".join(ln for ln in snapshot_text(ss).splitlines() if not ln.startswith("@SNAP:"))
    return replies, _norm(body, sid)


def test_writes_after_load_match_rebuild_and_unseeded_replies(memnet_temp, tmp_path, monkeypatch):
    path = _write(tmp_path, _rows(random.Random(11), 2_000))
    seeded, seeded_body = _load_and_run(path, seed=True, monkeypatch=monkeypatch)
    plain, plain_body = _load_and_run(path, seed=False, monkeypatch=monkeypatch)
    assert seeded == plain
    assert seeded_body == plain_body
    assert any(code != 0 for code, _, _ in seeded), "the batch includes a refusal"
    assert any("@WRN: stale_" in err for _, _, err in seeded[1:2]), "first write warns stale_*"


# --- the session byte cap boundary


def _cap_reply(path: str, cap: int, *, seed: bool, monkeypatch) -> tuple:
    with monkeypatch.context() as m:
        m.setenv("MEMNET_MAX_SESSION_BYTES", str(cap))
        if not seed:
            m.setattr(snap_mod, "_seed_write_state", lambda entry: None)
        r = run_argv(["session", "load", "--file", path, "--ttl", "60"])
        assert r["exit_code"] == 0, r["stderr"]
        sid = re.search(r"@SESSION: (\S+?)\|", r["stdout"]).group(1)
        stmt = "CREATE (:DOC {id:'DCAP', title:'cap', body:'boundary'})\n"
        w = run_argv(["mutate", "--stdin", "--session", sid], stdin=stmt)
        return w["exit_code"], w["stdout"], w["stderr"].replace(sid, "SID")


def test_session_byte_cap_boundary_unchanged(memnet_temp, tmp_path, monkeypatch):
    path = _write(tmp_path, _rows(random.Random(5), 1_500))
    ss = load_snapshot(path)
    before = full_recount_total(ss)
    line = "@DOC: DCAP|cap|boundary"
    after = before + len(line.encode("utf-8"))
    at_cap = _cap_reply(path, after, seed=True, monkeypatch=monkeypatch)
    assert at_cap[0] == 0, at_cap
    assert at_cap == _cap_reply(path, after, seed=False, monkeypatch=monkeypatch)
    over = _cap_reply(path, after - 1, seed=True, monkeypatch=monkeypatch)
    assert over[0] != 0
    assert f"@ERR: limit_exceeded|session_bytes {after}/{after - 1}" in over[2], over[2]
    assert over == _cap_reply(path, after - 1, seed=False, monkeypatch=monkeypatch)
