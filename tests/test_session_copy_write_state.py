"""Session copy takes the source's byte ledger and stale index instead of rebuilding them.

Claim under test: ``SessionBytes.clone()`` copies every field of the ledger and
shares nothing mutable with it; on a source whose ledger is valid, the clone equals
a fresh ``seed()`` of the same rows field by field. A copy's ledger and stale index
equal a fresh seed and a fresh build of the copy whether the source state was
valid (taken) or not (rebuilt), and later writes, refusals and the session byte cap
boundary on the copy are those of a freshly seeded copy. The cyclic GC is back in
its prior state after a copy, whether the copy registers or fails.
"""

from __future__ import annotations

import gc
import random
import re
from collections import Counter

import pytest
from pydantic import BaseModel

from memnet.housekeep import stale_counts
from memnet.in_process_engine import run_argv
from memnet.registry import get_entry
from memnet.session import SessionStore
from memnet.session_bytes import SessionBytes, _sync_view, full_recount_total, ledger_for
from memnet.snapshot import load_snapshot_text
from memnet.stale_index import StaleIndex
from test_seed_write_state import _BATCH, _rows, _text

# Writes on the copy after the source has run _BATCH (nicks from _rows).
_COPY_BATCH = [
    "CREATE (:DOC {id:'DNEW2', title:'x ', body:' y'})",
    "MATCH (a {id:'DNEW2'}), (b {id:'D21'}) CREATE (a)-[:contains {id:'ENEW2'}]->(b)",
    "MATCH (n {id:'D22'}) SET n.wide = 'w|1'",
    "MATCH (n {id:'D23'}) DETACH DELETE n",
    "MATCH (a {id:'DNEW2'}), (b {id:'D24'}) CREATE (a)-[:notARelation {id:'EBAD2'}]->(b)",
    "MATCH (n {id:'D31'}) SET n.id = 'D31x'",
    "MATCH (n {id:'D13'}) REMOVE n.extra",
    "MATCH (n {id:'D32'}) SET n.recycle = 'delete_on_settle'",
    "CREATE (:NOTE {title:'t2 ', body:'b2'})",
]

_TS = re.compile(r"\d{4}-\d\d-\d\dT[0-9:.]+Z|_el\d+")


# --- state, every attribute


def _norm(value):
    """Comparable form of one attribute. Counters drop zero entries: the incremental
    path decrements to zero and keeps the key, a seed never makes one."""
    if isinstance(value, Counter):
        return {k: v for k, v in value.items() if v}
    if isinstance(value, dict):
        return {k: _norm(v) for k, v in value.items()}
    if isinstance(value, BaseModel):
        return value.model_dump()
    return value


def _state(obj, *, skip: tuple[str, ...]) -> dict:
    """Every instance attribute, so a field added later is compared too."""
    return {name: _norm(v) for name, v in vars(obj).items() if name not in skip}


def _mutable(value) -> bool:
    return isinstance(value, (dict, set, list, BaseModel))


def _shared(a, b, *, skip: tuple[str, ...]) -> list[str]:
    """Attributes (and one level of nested values) that are the same mutable object."""
    out = []
    for name, va in vars(a).items():
        if name in skip:
            continue
        vb = getattr(b, name)
        if _mutable(va) and va is vb:
            out.append(name)
        elif isinstance(va, dict) and isinstance(vb, dict):
            out += [f"{name}[{k!r}]" for k, x in va.items() if _mutable(x) and vb.get(k) is x]
    return out


_LEDGER_SKIP = ("_store",)
_STALE_SKIP = ("_lock",)


def _seeded(ss) -> SessionBytes:
    led = SessionBytes()
    led.seed(get_entry(ss.session_id))
    return led


def _built_stale(table) -> StaleIndex:
    idx = StaleIndex()
    idx._build(table)
    return idx


# --- sources


def _run(sid: str, stmts: list[str]) -> list[tuple]:
    out = []
    for stmt in stmts:
        r = run_argv(["mutate", "--stdin", "--session", sid], stdin=stmt + "\n")
        out.append(
            (
                r["exit_code"],
                _TS.sub("TS", r["stdout"].replace(sid, "SID")),
                _TS.sub("TS", r["stderr"].replace(sid, "SID")),
            )
        )
    return out


def _source(seed: int = 11, n: int = 2_000) -> SessionStore:
    """A loaded session with a write history: inserts, deletes, renames, an undeclared
    key, a refused write. Its ledger and stale index are synced and settled."""
    ss = load_snapshot_text(_text(_rows(random.Random(seed), n)))
    replies = _run(ss.session_id, _BATCH)
    assert any(code != 0 for code, _, _ in replies), "the history includes a refusal"
    assert _sync_view(ss) is not None
    ss.store._by_hid.stale_counts()
    return ss


def _copy(src: SessionStore) -> SessionStore:
    r = run_argv(["session", "copy", "--from", src.session_id])
    assert r["exit_code"] == 0, r["stderr"]
    return SessionStore(r["stdout"].split("@SESSION:", 1)[1].split("|", 1)[0].strip())


def _assert_copy_state_is_fresh(cp: SessionStore) -> None:
    led = ledger_for(cp)
    assert led._store is cp.store
    assert cp.store._dirty == set() and cp.store._dirty_all is False
    assert _state(led, skip=_LEDGER_SKIP) == _state(_seeded(cp), skip=_LEDGER_SKIP)
    if led.valid:
        assert led._total(cp) == full_recount_total(cp)
    table = cp.store._by_hid
    idx = table._stale
    assert idx.full is False and idx.touched == set()
    assert _state(idx, skip=_STALE_SKIP) == _state(_built_stale(table), skip=_STALE_SKIP)
    assert table.stale_counts() == stale_counts(cp, use_cache=False)


# --- clone()


def test_clone_copies_every_field_and_shares_nothing_mutable(memnet_temp):
    led = ledger_for(_source())
    assert led.valid and led.extras, "the source has an undeclared key"
    clone = led.clone()
    assert set(vars(clone)) == set(vars(led))
    assert _state(clone, skip=()) == _state(led, skip=())
    assert _shared(clone, led, skip=_LEDGER_SKIP) == []


@pytest.mark.parametrize("seed", [3, 11, 29])
def test_clone_of_a_valid_ledger_equals_a_fresh_seed_field_by_field(memnet_temp, seed):
    ss = _source(seed)
    clone = ledger_for(ss).clone()
    seeded = _seeded(ss)
    assert set(vars(clone)) == set(vars(seeded))
    assert _state(clone, skip=_LEDGER_SKIP) == _state(seeded, skip=_LEDGER_SKIP)


def test_stale_clone_equals_a_fresh_build_and_shares_nothing_mutable(memnet_temp):
    ss = _source()
    table = ss.store._by_hid
    idx = table._stale
    clone = idx.clone(table)
    assert clone.touched == set() and clone.full is False
    assert _state(clone, skip=_STALE_SKIP + ("touched",)) == _state(
        _built_stale(table), skip=_STALE_SKIP + ("touched",)
    )
    assert _shared(clone, idx, skip=_STALE_SKIP) == []
    idx.invalidate()
    assert idx.clone(table) is None, "a full build is left to the caller, off the source lock"


# --- copy


def test_copy_from_a_valid_source_has_fresh_write_state_and_shares_none(memnet_temp):
    src = _source()
    cp = _copy(src)
    _assert_copy_state_is_fresh(cp)
    assert _shared(ledger_for(cp), ledger_for(src), skip=_LEDGER_SKIP) == []
    assert _shared(cp.store._by_hid._stale, src.store._by_hid._stale, skip=_STALE_SKIP) == []


def test_copy_from_an_invalid_source_falls_back_to_seed(memnet_temp):
    src = _source()
    ledger_for(src).invalidate()
    src.store._by_hid._stale.invalidate()
    cp = _copy(src)
    assert ledger_for(cp).valid
    _assert_copy_state_is_fresh(cp)


def test_copy_from_a_source_with_unknown_widths_marks_them_checked(memnet_temp):
    # None = no accepted line check yet: the source's next widening write scans
    # every row. The copy's reload check measured every line, as a seed assumes.
    src = _source()
    ledger_for(src).checked_widths = None
    cp = _copy(src)
    assert ledger_for(cp).checked_widths is not None
    _assert_copy_state_is_fresh(cp)


def test_copy_from_a_tainted_source_matches_a_tainted_seed(memnet_temp):
    # A user id equal to the leftover nick minted for an id-less row taints the ledger.
    src = load_snapshot_text(_text([]))
    _run(src.session_id, ["CREATE (:NOTE {title:'t', body:'b'})"])
    _sync_view(src)
    minted = next(iter(ledger_for(src).nick.values()))
    _run(src.session_id, [f"CREATE (:DOC {{id:'{minted}', title:'x', body:'y'}})"])
    _sync_view(src)
    assert ledger_for(src)._tainted
    cp = _copy(src)
    assert ledger_for(cp).valid is False
    _assert_copy_state_is_fresh(cp)


def test_writes_on_a_copy_reply_as_on_a_seeded_copy(memnet_temp):
    src = _source()
    taken = _copy(src)
    ledger_for(src).invalidate()
    src.store._by_hid._stale.invalidate()
    seeded = _copy(src)
    a = _run(taken.session_id, _COPY_BATCH)
    b = _run(seeded.session_id, _COPY_BATCH)
    assert a == b
    assert any(code != 0 for code, _, _ in a), "the batch includes a refusal"
    for cp in (taken, seeded):  # new rows get new hids, so each against its own seed
        assert _sync_view(cp) is not None
        assert _state(ledger_for(cp), skip=_LEDGER_SKIP) == _state(_seeded(cp), skip=_LEDGER_SKIP)
    assert taken.store._by_hid.stale_counts() == stale_counts(taken, use_cache=False)


_CAP_STMT = "CREATE (:DOC {id:'DCAP', title:'cap', body:'boundary'})\n"


def _cap_reply(src: SessionStore, cap: int, monkeypatch) -> tuple:
    with monkeypatch.context() as m:
        m.setenv("MEMNET_MAX_SESSION_BYTES", str(cap))
        cp = _copy(src)
        r = run_argv(["mutate", "--stdin", "--session", cp.session_id], stdin=_CAP_STMT)
        return r["exit_code"], r["stderr"].replace(cp.session_id, "SID")


def test_session_byte_cap_boundary_on_a_copy(memnet_temp, monkeypatch):
    src = _source(5, 1_500)
    # The reference walk on an uncapped copy gives the total after the write
    # (DOC carries the source's undeclared key, so the new line has its column).
    probe = _copy(src)
    r = run_argv(["mutate", "--stdin", "--session", probe.session_id], stdin=_CAP_STMT)
    assert r["exit_code"] == 0, r["stderr"]
    after = full_recount_total(probe)
    assert _cap_reply(src, after, monkeypatch)[0] == 0
    code, err = _cap_reply(src, after - 1, monkeypatch)
    assert code != 0
    assert f"@ERR: limit_exceeded|session_bytes {after}/{after - 1}" in err, err


# --- the cyclic GC


@pytest.mark.parametrize("was_on", [True, False])
def test_copy_leaves_the_gc_as_it_found_it(memnet_temp, monkeypatch, was_on):
    src = _source(3, 300)
    gc.enable() if was_on else gc.disable()
    try:
        _copy(src)
        assert gc.isenabled() is was_on
        monkeypatch.setenv("MEMNET_MAX_SESSION_BYTES", "64")  # the copy fails its budget check
        r = run_argv(["session", "copy", "--from", src.session_id])
        assert r["exit_code"] != 0
        assert gc.isenabled() is was_on
    finally:
        gc.enable()
