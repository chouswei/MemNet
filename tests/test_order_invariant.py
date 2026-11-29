"""Order invariant I1: ``MemStore.write_order`` is the RecordTable (first-insert seq) order.

Snapshot emission walks ``write_order``; walks and nickname lookups use table
order. Persistence (planned) keys rows by table seq and needs both to be the
same sequence, hid for hid. ``verify_indexes`` reports "write_order differs
from table order" when they part. These tests run it after every operation of
random write scripts (mutate batches, refused batches that roll back through
the order journal, bypass-guard rollback, rename, merge, SameThingAbsorb,
delete, re-create) and after load.
"""

from __future__ import annotations

import random

import pytest

from memnet.models import Record
from memnet.mutate_gate import MutateGate
from memnet.output import capture_request_stdio
from memnet.session import open_session
from memnet.snapshot import load_snapshot_text, snapshot_text
from session_ops_lib import MAP, Script

I1 = "write_order differs from table order"


def _table_order(store) -> list[str]:
    return list(dict.keys(store._by_hid))


@pytest.mark.parametrize("seed", range(40))
def test_write_order_is_table_order_after_every_step(memnet_temp, seed):
    ss = open_session(map_lines=list(MAP))
    script = Script(ss, random.Random(seed))
    with capture_request_stdio(None):
        for _ in range(150):
            script.step()
            assert ss.store.write_order == _table_order(ss.store), script.trace[-6:]
            assert ss.store.verify_indexes() == [], script.trace[-6:]
    # And a save + load keeps it (bulk load numbers rows in file order).
    loaded = load_snapshot_text(snapshot_text(ss))
    assert loaded.store.verify_indexes() == []


def test_refused_batch_rollback_restores_order(memnet_temp):
    """Deletes in the middle, then a refusal after the writes: rows go back in place."""
    ss = open_session(map_lines=list(MAP))
    gate = MutateGate(ss)
    gate.apply(
        [f"CREATE (:PRT {{id: 'P{i}', name: 'n', role: 'r'}})" for i in range(8)], mode="mutate"
    )
    gate.apply(
        ["MATCH (a {id: 'P1'}), (b {id: 'P6'}) CREATE (a)-[:links {id: 'E1'}]->(b)"], mode="mutate"
    )
    before = list(ss.store.write_order)
    big = "y" * 30000
    with pytest.raises(Exception, match="line_bytes"):
        gate.apply(
            [
                "MATCH (n {id: 'P2'}) DETACH DELETE n",
                "MATCH (n {id: 'P6'}) DETACH DELETE n",
                "CREATE (:PRT {id: 'P2', name: 'again', role: 'r'})",
                f"CREATE (:PRT {{id: 'BIG', name: '{big}', role: '{big}', a: '{big}', "
                f"b: '{big}', c: '{big}'}})",
            ],
            mode="mutate",
        )
    assert ss.store.write_order == before == _table_order(ss.store)
    assert ss.store.verify_indexes() == []


def test_bypass_rollback_restores_order(memnet_temp):
    from memnet.bypass_caps import bypass_guard
    from memnet.exceptions import MemNetError

    ss = open_session(map_lines=list(MAP))
    MutateGate(ss).apply(
        [f"CREATE (:TSK {{id: 'T{i}', goal: 'g', status: 's'}})" for i in range(6)], mode="mutate"
    )
    before = list(ss.store.write_order)
    with pytest.raises(MemNetError), bypass_guard(ss):
        ss.store.delete("T1")
        ss.store.delete("T4")
        ss.store.upsert(Record(tag="TSK", fields={"id": "T9", "goal": "g", "status": "s"}))
        raise MemNetError("limit_exceeded", "forced|1/0")
    assert ss.store.write_order == before == _table_order(ss.store)
    assert ss.store.verify_indexes() == []


def test_verify_indexes_reports_a_split(memnet_temp):
    """The check bites: a write_order out of step with the table is reported."""
    ss = open_session(map_lines=list(MAP))
    MutateGate(ss).apply(
        [
            "CREATE (:PRT {id: 'A', name: 'a', role: 'r'})",
            "CREATE (:PRT {id: 'B', name: 'b', role: 'r'})",
        ],
        mode="mutate",
    )
    assert I1 not in ss.store.verify_indexes()
    ss.store.write_order.reverse()
    assert I1 in ss.store.verify_indexes()


@pytest.mark.xfail(
    strict=True,
    reason="I1 gap on a test-only path: MemStore.load_records appends a repeated hid to "
    "write_order twice while the table keeps one row (no runtime caller; "
    "from_jsonl_rows is its only other user). Recorded, not fixed (PR 1 S1-D2).",
)
def test_load_records_repeated_hid_keeps_i1(memnet_temp):
    ss = open_session(map_lines=list(MAP))
    rows = [
        Record(tag="PRT", fields={"id": "A", "name": "a", "role": "r"}, hid="h1"),
        Record(tag="PRT", fields={"id": "A", "name": "dup", "role": "r"}, hid="h1"),
    ]
    ss.store.load_records(rows)
    assert ss.store.verify_indexes() == []


_ROLLBACK_GAP = (
    "pre-existing (0.20.8 and master): undoing a rename in a refused update batch calls "
    "rename_id(hid, original id), which refuses an id CREATE accepted (p-1: rename_id allows "
    "only [A-Za-z_][A-Za-z0-9_]*). The rollback stops there: earlier writes stay, the refusal "
    "reads invalid_id, and finish_restore never runs. Recorded, not fixed in PR 1."
)
_BIG = "y" * 30000
_OVER_LINE_CAP = (
    f"MATCH (n {{id: 'A'}}) SET n.name = '{_BIG}', n.role = '{_BIG}', n.a = '{_BIG}', "
    f"n.b = '{_BIG}', n.c = '{_BIG}'"
)


def _rollback_gap_session():
    ss = open_session(map_lines=list(MAP))
    MutateGate(ss).apply(
        [f"CREATE (:PRT {{id: '{n}', name: 'n', role: 'r'}})" for n in ("A", "p-1", "M1", "M2")],
        mode="mutate",
    )
    return ss


@pytest.mark.xfail(strict=True, reason=_ROLLBACK_GAP)
def test_refused_rename_of_dashed_id_rolls_back(memnet_temp):
    ss = _rollback_gap_session()
    before = snapshot_text(ss)
    with pytest.raises(Exception, match="line_bytes"):
        MutateGate(ss).apply(
            ["MATCH (n {id: 'p-1'}) SET n.id = 'RR1'", _OVER_LINE_CAP], mode="update"
        )
    assert snapshot_text(ss) == before


@pytest.mark.xfail(strict=True, reason=_ROLLBACK_GAP)
def test_refused_rename_and_merge_keep_i1(memnet_temp):
    """The same gap with a merge in the batch: the merged row is back in the table
    (RecordTable.restore) but not in write_order, so I1 breaks."""
    ss = _rollback_gap_session()
    with pytest.raises(Exception):  # noqa: B017 - the code is part of the gap
        MutateGate(ss).apply(
            [
                "MATCH (n {id: 'p-1'}) SET n.id = 'RR1'",
                "MATCH (n {id: 'M1'}) SET n.id = 'M2', n.merge = true",
                _OVER_LINE_CAP,
            ],
            mode="update",
        )
    assert I1 not in ss.store.verify_indexes()


@pytest.mark.xfail(
    strict=True,
    reason="pre-existing (0.20.8 and master): in a refused update batch, `SET n.id = X, "
    "n.merge = true` with no row X is applied as a plain rename, but the rollback takes the "
    "merge branch and never renames the row back. With an earlier rename to undo, the "
    "rollback then stops on id_occupied and keeps the whole batch. Recorded, not fixed in PR 1.",
)
@pytest.mark.parametrize("pair", [False, True])
def test_refused_merge_onto_free_id_rolls_back(memnet_temp, pair):
    ss = _rollback_gap_session()
    before = snapshot_text(ss)
    lines = ["MATCH (n {id: 'M1'}) SET n.id = 'Fresh', n.merge = true", _OVER_LINE_CAP]
    if pair:
        lines = [
            "MATCH (n {id: 'M2'}) SET n.id = 'RR1'",
            "MATCH (n {id: 'M1'}) SET n.id = 'M2', n.merge = true",
            _OVER_LINE_CAP,
        ]
    with pytest.raises(Exception):  # noqa: B017 - the code is part of the gap
        MutateGate(ss).apply(lines, mode="update")
    assert snapshot_text(ss) == before
