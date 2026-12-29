"""Compare-and-set over mutate.

A CAS write of the form
``MATCH (c:CTR {acct:'A1'}) WHERE c.view = 8 AND c.rev = 41 ... SET ...``
needs: exactly one match or the batch fails, a miss writes nothing, and an
earlier line in the same batch is undone when a later CAS misses. These tests
pin what the engine does today.
"""

from __future__ import annotations

import pytest

from memnet.exceptions import MemNetError
from memnet.mutate_gate import MutateGate
from memnet.session import open_session

_MAP = ["SCHEMA CTR ; fields=id acct rev seq view", "SCHEMA PRT ; fields=id name"]


def _cas(*, view, rev, seq) -> str:
    return (
        f"MATCH (c:CTR {{acct: 'A1'}}) WHERE c.view = {view} AND c.rev = {rev} "
        f"AND c.seq = {seq} SET c.rev = 43, c.seq = 12, c.view = 9"
    )


def _apply(ss, *stmts):
    return MutateGate(ss).apply(list(stmts), mode="mutate")


def _session():
    ss = open_session(map_lines=_MAP)
    _apply(ss, "CREATE (:CTR {id: 'C1', acct: 'A1', rev: 41, seq: 11, view: 8})")
    return ss


def _ctr(ss) -> dict[str, str]:
    rec = ss.store.get("C1")
    assert rec is not None
    return {k: rec.fields[k] for k in ("rev", "seq", "view")}


def _names(ss) -> list[str]:
    return sorted(r.fields.get("name", "") for r in ss.store.list_records("PRT"))


def test_cas_hit_updates_the_counter():
    ss = _session()
    _apply(ss, _cas(view=8, rev=41, seq=11))
    assert _ctr(ss) == {"rev": "43", "seq": "12", "view": "9"}


@pytest.mark.parametrize(
    "expect",
    [
        {"view": 7, "rev": 41, "seq": 11},  # stale view
        {"view": 8, "rev": 40, "seq": 11},  # stale rev
        {"view": 8, "rev": 41, "seq": 10},  # stale seq
    ],
)
def test_cas_miss_is_not_found_and_writes_nothing(expect):
    ss = _session()
    with pytest.raises(MemNetError) as ei:
        _apply(ss, _cas(**expect))
    assert ei.value.code == "not_found"
    assert _ctr(ss) == {"rev": "41", "seq": "11", "view": "8"}


def test_cas_miss_rolls_back_earlier_lines_of_the_same_batch():
    ss = _session()
    with pytest.raises(MemNetError) as ei:
        _apply(
            ss,
            "CREATE (:PRT {id: 'P1', name: 'first'})",
            _cas(view=7, rev=41, seq=11),  # stale: misses
        )
    assert ei.value.code == "not_found"
    assert _names(ss) == []
    assert _ctr(ss) == {"rev": "41", "seq": "11", "view": "8"}


def test_batch_wheres_see_the_pre_batch_state():
    """Pinned current behaviour: every line of a batch is resolved against the store as
    it was before the batch, so a second CAS in the same batch still hits. The design
    must therefore use one CAS per batch (see design.md section 4)."""
    ss = _session()
    _apply(ss, _cas(view=8, rev=41, seq=11), _cas(view=8, rev=41, seq=11))
    assert _ctr(ss) == {"rev": "43", "seq": "12", "view": "9"}


def test_two_sets_on_one_node_in_one_batch_both_apply():
    ss = _session()
    _apply(
        ss,
        "MATCH (c:CTR {acct: 'A1'}) SET c.rev = 50",
        "MATCH (c:CTR {acct: 'A1'}) SET c.seq = 99",
    )
    assert _ctr(ss) == {"rev": "50", "seq": "99", "view": "8"}


def test_cas_equality_is_numeric_for_number_literals_and_exact_text_otherwise():
    ss = _session()
    _apply(ss, "MATCH (c:CTR {acct: 'A1'}) SET c.seq = '000011'")
    with pytest.raises(MemNetError):  # 11 does not match the text '000011'
        _apply(ss, _cas(view=8, rev=41, seq=11))
    _apply(
        ss,
        "MATCH (c:CTR {acct: 'A1'}) WHERE c.seq = '000011' SET c.seq = 12",
    )
    assert _ctr(ss)["seq"] == "12"


_M = "MATCH (c:CTR {acct: 'A1'}) "


def test_three_sets_on_one_node_all_apply():
    ss = _session()
    _apply(ss, _M + "SET c.rev = 50", _M + "SET c.seq = 99", _M + "SET c.view = 9")
    assert _ctr(ss) == {"rev": "50", "seq": "99", "view": "9"}


def test_last_set_of_a_property_wins():
    ss = _session()
    _apply(ss, _M + "SET c.rev = 50", _M + "SET c.rev = 60", _M + "SET c.seq = 99")
    assert _ctr(ss) == {"rev": "60", "seq": "99", "view": "8"}


def test_increments_accumulate_across_lines():
    ss = _session()
    _apply(ss, _M + "SET c.rev += 1", _M + "SET c.rev += 1", _M + "SET c.seq -= 1")
    assert _ctr(ss) == {"rev": "43", "seq": "10", "view": "8"}


@pytest.mark.parametrize(
    "lines",
    [
        ["MERGE (c:CTR {acct: 'A1'}) SET c.rev = 50", _M + "SET c.seq = 99"],
        [_M + "SET c.rev = 50", "MERGE (c:CTR {acct: 'A1'}) SET c.seq = 99"],
        [
            "MERGE (c:CTR {acct: 'A1'}) SET c.rev = 50",
            "MERGE (c:CTR {acct: 'A1'}) SET c.seq = 99",
        ],
    ],
    ids=["merge-then-set", "set-then-merge", "merge-twice"],
)
def test_merge_and_set_on_one_stored_node_both_apply(lines):
    ss = _session()
    _apply(ss, *lines)
    assert _ctr(ss) == {"rev": "50", "seq": "99", "view": "8"}
    assert len(ss.store.list_records("CTR")) == 1


@pytest.mark.parametrize(
    ("first", "second", "want"),
    [
        ("SET c.rev = 50", "SET c.id = 'C2', c.seq = 99", ("50", "99")),
        ("SET c.id = 'C2', c.rev = 50", "SET c.seq = 99", ("50", "99")),
        ("SET c.id = 'C2', c.rev = 50", "SET c.rev = 60", ("60", "11")),
        ("SET c.id = 'C2', c.rev = 50", "SET c.rev += 1", ("51", "11")),
    ],
    ids=["set-then-rename", "rename-then-set", "rename-then-same", "rename-then-add"],
)
def test_set_and_rename_on_one_node_apply_in_line_order(first, second, want):
    ss = _session()
    _apply(ss, _M + first, _M + second)
    (rec,) = ss.store.list_records("CTR")
    assert (rec.fields["id"], rec.fields["rev"], rec.fields["seq"]) == ("C2", *want)


_ABSORB = "MATCH (a:CTR {acct: 'A1'}), (b:CTR {acct: 'A9'}) SET a += b"


@pytest.mark.parametrize(
    ("lines", "want"),
    [
        ([_ABSORB + ", a.rev = 50", _M + "SET c.seq = 99"], ("50", "99")),
        ([_M + "SET c.rev = 50", _ABSORB + ", a.rev = 60"], ("60", "11")),
    ],
    ids=["absorb-then-set", "set-then-absorb"],
)
def test_set_and_same_thing_absorb_apply_in_line_order(lines, want):
    ss = _session()
    _apply(ss, "CREATE (:CTR {id: 'C9', acct: 'A9'})")
    _apply(ss, *lines)
    assert (_ctr(ss)["rev"], _ctr(ss)["seq"]) == want


def test_dry_run_of_two_sets_shows_both_and_writes_nothing():
    ss = _session()
    res = MutateGate(ss).apply(
        [_M + "SET c.rev = 50", _M + "SET c.seq = 99"], mode="mutate", dry_run=True
    )
    last = res.records[-1].fields
    assert (last["rev"], last["seq"]) == ("50", "99")
    assert _ctr(ss) == {"rev": "41", "seq": "11", "view": "8"}


def test_refused_batch_after_two_sets_rolls_back_fully():
    ss = _session()
    _apply(ss, "CREATE (:CTR {id: 'C9', acct: 'A9'})")
    before = dict(ss.store.get("C1").fields)
    with pytest.raises(MemNetError) as ei:
        _apply(
            ss,
            _M + "SET c.rev = 50",
            _M + "SET c.seq = 99",
            _M + "SET c.id = 'C9'",  # taken: refused after both SETs are written
        )
    assert ei.value.code == "id_occupied"
    assert ss.store.get("C1").fields == before
