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


# ---- relationship DELETE / SET see edges CREATEd earlier in the same batch ----

_NODES = [
    "CREATE (:PRT {id: 'P1', name: 'a'})",
    "CREATE (:PRT {id: 'P2', name: 'b'})",
]
_MK = "MATCH (a:PRT {id: 'P1'}), (b:PRT {id: 'P2'}) CREATE (a)-[:links {id: 'E_x', kind: 'a'}]->(b)"
_RM = "MATCH ()-[r {id: 'E_x'}]->() DELETE r"


def _edges(ss):
    return sorted(
        (r.fields.get("id", ""), r.fields.get("attrs", "")) for r in ss.store.list_records("EDG")
    )


def _seeded():
    ss = open_session(map_lines=list(_MAP))
    _apply(ss, _NODES)
    return ss


def test_edge_create_then_delete_by_id(memnet_temp):
    ss = _seeded()
    res = _apply(ss, [_MK, _RM])
    assert len(res.ack_lines) == 2
    assert _edges(ss) == []


def test_edge_create_then_delete_with_where(memnet_temp):
    ss = _seeded()
    _apply(ss, [_MK, "MATCH ()-[r {id: 'E_x'}]->() WHERE r.kind = 'a' DELETE r"])
    assert _edges(ss) == []
    with pytest.raises(MemNetError) as ei:
        _apply(ss, [_MK, "MATCH ()-[r {id: 'E_x'}]->() WHERE r.kind = 'zzz' DELETE r"])
    assert ei.value.code == "not_found"
    assert _edges(ss) == []


def test_edge_delete_before_create_is_not_found(memnet_temp):
    ss = _seeded()
    with pytest.raises(MemNetError) as ei:
        _apply(ss, [_RM, _MK])
    assert ei.value.code == "not_found"
    assert _edges(ss) == []


def test_edge_create_delete_create_again_ends_stored(memnet_temp):
    ss = _seeded()
    _apply(ss, [_MK, _RM, _MK.replace("kind: 'a'", "kind: 'again'")])
    assert _edges(ss) == [("E_x", "kind=again")]


def test_edge_idless_create_then_delete_by_relation(memnet_temp):
    ss = _seeded()
    _apply(
        ss,
        [
            "MATCH (a:PRT {id: 'P1'}), (b:PRT {id: 'P2'}) CREATE (a)-[:links]->(b)",
            "MATCH (a:PRT {id: 'P1'})-[r:links]->(b:PRT {id: 'P2'}) DELETE r",
        ],
    )
    assert _edges(ss) == []


def test_edge_create_then_set_and_set_then_delete(memnet_temp):
    ss = _seeded()
    _apply(ss, [_MK, "MATCH ()-[r {id: 'E_x'}]->() SET r.kind = 'b', r.extra = 'q'"])
    assert _edges(ss) == [("E_x", "kind=b;extra=q")]
    ss2 = _seeded()
    _apply(ss2, [_MK, "MATCH ()-[r {id: 'E_x'}]->() SET r.kind = 'b'", _RM])
    assert _edges(ss2) == []


def test_refused_batch_with_same_batch_edge_writes_nothing(memnet_temp):
    ss = _seeded()
    before = _body(ss)
    with pytest.raises(MemNetError) as ei:
        _apply(ss, [_MK, _RM, "MATCH (n:PRT {id: 'P404'}) DELETE n"])
    assert ei.value.code == "not_found"
    assert _body(ss) == before
    assert _edges(ss) == []


def test_replay_edges_created_and_deleted_across_revisions(memnet_temp):
    def mk(eid, kind):
        return (
            "MATCH (a:PRT {id: 'P1'}), (b:PRT {id: 'P2'}) "
            f"CREATE (a)-[:links {{id: '{eid}', kind: '{kind}'}}]->(b)"
        )

    def rm(eid):
        return f"MATCH ()-[r {{id: '{eid}'}}]->() DELETE r"

    revs = [
        _NODES + [mk("E_0", "k0")],
        [mk("E_1", "k1"), mk("E_2", "k2")],
        [rm("E_1"), mk("E_3", "k3"), "MATCH ()-[r {id: 'E_2'}]->() SET r.kind = 'k2b'"],
        [rm("E_3"), rm("E_0"), mk("E_1", "k1again")],
    ]
    stepwise = open_session(map_lines=list(_MAP))
    for rev in revs:
        _apply(stepwise, rev)

    base = open_session(map_lines=list(_MAP))
    _apply(base, revs[0])
    reloaded = load_snapshot_text(snapshot_text(base))
    _apply(reloaded, [ln for rev in revs[1:] for ln in rev])  # ONE batch

    def state(ss):
        # Edge ends are internal hids; compare them by the node ids they name.
        nick = {r.hid: r.fields.get("id", "") for r in ss.store.list_records() if r.tag != "EDG"}
        out = []
        for r in ss.store.list_records():
            f = dict(r.fields)
            if r.tag == "EDG":
                f["src"], f["dist"] = nick[f["src"]], nick[f["dist"]]
            out.append((r.tag, tuple(sorted(f.items()))))
        return sorted(out)

    assert state(reloaded) == state(stepwise)
    assert _edges(reloaded) == [("E_1", "kind=k1again"), ("E_2", "kind=k2b")]
