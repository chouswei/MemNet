"""Node SET / DELETE see nodes an earlier line of the same mutate batch CREATEd.

The wire profile calls a mutate payload an ordered list of clauses, so a later
``MATCH ... SET`` / ``MATCH ... DELETE`` must resolve against rows an earlier
CREATE in the same batch made (issue #433). Content here is synthetic.
"""

from __future__ import annotations

import pytest

from memnet.exceptions import MemNetError
from memnet.mutate_gate import MutateGate
from memnet.session import open_session
from memnet.snapshot import load_snapshot_text, snapshot_text

_MAP = [
    "SCHEMA PRT ; fields=id name role",
    "SCHEMA _Chunk ; fields=id partId text",
]


def _apply(ss, lines):
    return MutateGate(ss).apply(list(lines), mode="mutate", allow_new_relation=True)


def _nodes(ss, tag, **props):
    return ss.store.match_nodes(tag=tag, props=props)


def _body(ss) -> str:
    return "\n".join(ln for ln in snapshot_text(ss).splitlines() if not ln.startswith("@SNAP:"))


def test_create_then_delete_same_node(memnet_temp):
    ss = open_session(map_lines=list(_MAP))
    res = _apply(
        ss,
        ["CREATE (:PRT {id: 'P1', name: 'a'})", "MATCH (n:PRT {id: 'P1'}) DELETE n"],
    )
    assert len(res.ack_lines) == 2
    assert _nodes(ss, "PRT", id="P1") == []


def test_create_then_set_same_node(memnet_temp):
    ss = open_session(map_lines=list(_MAP))
    _apply(
        ss,
        [
            "CREATE (:PRT {id: 'P1', name: 'a'})",
            "MATCH (n:PRT {id: 'P1'}) SET n.role = 'r1', n.name = 'b'",
        ],
    )
    (row,) = _nodes(ss, "PRT", id="P1")
    assert row.fields["role"] == "r1"
    assert row.fields["name"] == "b"


def test_create_chunk_then_delete_by_property(memnet_temp):
    ss = open_session(map_lines=list(_MAP))
    _apply(
        ss,
        [
            "CREATE (:_Chunk {id: 'c1', partId: 'p1__text__0', text: 'x'})",
            "MATCH (n {partId: 'p1__text__0'}) DELETE n",
        ],
    )
    assert _nodes(ss, "_Chunk") == []


def test_create_delete_then_create_again(memnet_temp):
    ss = open_session(map_lines=list(_MAP))
    _apply(
        ss,
        [
            "CREATE (:PRT {id: 'P1', name: 'a'})",
            "MATCH (n:PRT {id: 'P1'}) DELETE n",
            "CREATE (:PRT {id: 'P1', name: 'again'})",
        ],
    )
    (row,) = _nodes(ss, "PRT", id="P1")
    assert row.fields["name"] == "again"


def test_stored_delete_still_works_and_absent_is_not_found(memnet_temp):
    ss = open_session(map_lines=list(_MAP))
    _apply(ss, ["CREATE (:PRT {id: 'P1', name: 'a'})"])
    _apply(ss, ["MATCH (n:PRT {id: 'P1'}) DELETE n"])
    assert _nodes(ss, "PRT") == []
    with pytest.raises(MemNetError) as ei:
        _apply(ss, ["MATCH (n:PRT {id: 'P9'}) DELETE n"])
    assert ei.value.code == "not_found"


def test_two_pending_matches_are_cue_conflict(memnet_temp):
    ss = open_session(map_lines=list(_MAP))
    with pytest.raises(MemNetError) as ei:
        _apply(
            ss,
            [
                "CREATE (:PRT {id: 'P1', role: 'r'})",
                "CREATE (:PRT {id: 'P2', role: 'r'})",
                "MATCH (n:PRT {role: 'r'}) DELETE n",
            ],
        )
    assert ei.value.code == "cue_conflict"
    assert _nodes(ss, "PRT") == []


def test_refused_batch_writes_nothing(memnet_temp):
    ss = open_session(map_lines=list(_MAP))
    _apply(ss, ["CREATE (:PRT {id: 'P0', name: 'keep'})"])
    before = _body(ss)
    with pytest.raises(MemNetError) as ei:
        _apply(
            ss,
            [
                "CREATE (:PRT {id: 'P1', name: 'a'})",
                "MATCH (n:PRT {id: 'P1'}) SET n.role = 'r'",
                "MATCH (n:PRT {id: 'P404'}) DELETE n",
            ],
        )
    assert ei.value.code == "not_found"
    assert _nodes(ss, "PRT", id="P1") == []
    assert _body(ss) == before


def test_replay_batch_equals_stepwise_result(memnet_temp):
    revs = [
        [
            "CREATE (:PRT {id: 'P1', name: 'one'})",
            "CREATE (:_Chunk {id: 'c0', partId: 'p1__text__0', text: 't0'})",
        ],
        [
            "CREATE (:_Chunk {id: 'c1', partId: 'p2__text__0', text: 't1'})",
            "MATCH (n:PRT {id: 'P1'}) SET n.role = 'r2'",
        ],
        [
            "MATCH (n {partId: 'p2__text__0'}) DELETE n",
            "CREATE (:PRT {id: 'P2', name: 'two'})",
            "MATCH (n:PRT {id: 'P2'}) SET n.role = 'r3'",
        ],
    ]
    stepwise = open_session(map_lines=list(_MAP))
    for rev in revs:
        _apply(stepwise, rev)

    base = open_session(map_lines=list(_MAP))
    _apply(base, revs[0])
    reloaded = load_snapshot_text(snapshot_text(base))
    _apply(reloaded, [ln for rev in revs[1:] for ln in rev])  # ONE batch

    def state(ss):
        return sorted(
            (r.tag, tuple(sorted(r.fields.items())))
            for r in ss.store.list_records()
            if r.tag != "EDG"
        )

    assert state(reloaded) == state(stepwise)
    assert _nodes(reloaded, "_Chunk", partId="p2__text__0") == []
