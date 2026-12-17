"""MN-REQ-04.12 — edge endpoints are hid or nickname, not nickname alone.

The orphan / stale prune verbs were removed in 1.0 (#375); the orphan count stays in
``housekeep stats`` and ``prune_rows`` still refuses a node an edge names.
"""

from __future__ import annotations

from pathlib import Path

from memnet.exceptions import MemNetError
from memnet.housekeep import _categorise, prune_rows, stats
from memnet.mutate_gate import MutateGate
from memnet.session import open_session
from memnet.snapshot import load_snapshot, write_snapshot

_MAP = ["SCHEMA PRT ; fields=id name role"]


def _gql_chain(ss, n: int = 4) -> None:
    creates = [f"CREATE (:PRT {{id: 'P{i}', name: 'part{i}', role: 'r'}})" for i in range(n)]
    edges = []
    for i in range(n - 1):
        edges.append(
            "MATCH (a {id: 'P"
            + str(i)
            + "'}), (b {id: 'P"
            + str(i + 1)
            + "'}) CREATE (a)-[:links {id: 'E"
            + str(i)
            + "'}]->(b)"
        )
    MutateGate(ss).apply(creates + edges, mode="mutate", allow_new_relation=True)


def _orphan_ids(ss) -> list[str]:
    return [rec.fields["id"] for rec in _categorise(ss).orphans]


def _ids(ss) -> set[str]:
    return {rec.fields.get("id", "") for rec in ss.store._by_hid.values() if rec.tag == "PRT"}


def test_gql_graph_has_no_orphans_and_survives_reload(memnet_temp, tmp_path: Path):
    ss = open_session(map_lines=_MAP)
    _gql_chain(ss, 4)
    got = stats(ss)
    assert got["edges"] == 3
    assert got["dangling"] == 0
    assert got["orphans"] == 0
    assert _orphan_ids(ss) == []
    edge = next(rec for rec in ss.store._by_hid.values() if rec.tag == "EDG")
    assert edge.fields["src"].startswith("_el")
    assert edge.fields["dist"].startswith("_el")
    path = tmp_path / "gql.snap"
    write_snapshot(ss, path)
    loaded = load_snapshot(path)
    again = stats(loaded)
    assert again["edges"] == 3
    assert again["dangling"] == 0
    assert again["orphans"] == 0


def test_pipe_graph_keeps_nickname_endpoints_and_true_orphans(memnet_temp):
    ss = open_session(map_lines=_MAP)
    MutateGate(ss).apply(
        [
            "@PRT: P1|a|r",
            "@PRT: P2|b|r",
            "@PRT: P3|alone|r",
            "@EDG: E1|P1|links|P2|||",
        ],
        mode="add",
        allow_new_relation=True,
    )
    got = stats(ss)
    assert got["edges"] == 1
    assert got["dangling"] == 0
    assert got["orphans"] == 1
    assert _orphan_ids(ss) == ["P3"]
    edge = next(rec for rec in ss.store._by_hid.values() if rec.tag == "EDG")
    edge.fields["src"] = "P1"
    edge.fields["dist"] = "P2"
    again = stats(ss)
    assert again["dangling"] == 0
    assert again["orphans"] == 1
    assert _orphan_ids(ss) == ["P3"]


def test_half_missing_end_is_dangling_and_the_live_end_is_not_an_orphan(memnet_temp):
    ss = open_session(map_lines=_MAP)
    MutateGate(ss).apply(
        ["CREATE (:PRT {id: 'P1', name: 'a', role: 'r'})"],
        mode="add",
    )
    p1 = ss.store.get("P1")
    assert p1 is not None
    MutateGate(ss).apply(
        [f"@EDG: E_d|{p1.hid}|links|_el_missing|||"],
        mode="add",
        allow_new_relation=True,
    )
    got = stats(ss)
    assert got["dangling"] == 1
    assert got["orphans"] == 0


def test_prune_rows_refuses_nodes_an_edge_still_names(memnet_temp):
    ss = open_session(map_lines=_MAP)
    _gql_chain(ss, 4)
    nodes = [rec for rec in ss.store._by_hid.values() if rec.tag == "PRT"]
    try:
        prune_rows(ss, nodes)
        raise AssertionError("expected prune_referenced")
    except MemNetError as exc:
        assert exc.code == "prune_referenced"
    assert _ids(ss) == {"P0", "P1", "P2", "P3"}


def test_prune_rows_deletes_an_unreferenced_node(memnet_temp):
    ss = open_session(map_lines=_MAP)
    MutateGate(ss).apply(
        [
            "CREATE (:PRT {id: 'P1', name: 'a', role: 'r'})",
            "CREATE (:PRT {id: 'P2', name: 'b', role: 'r'})",
            "CREATE (:PRT {id: 'LONE', name: 'z', role: 'r'})",
        ],
        mode="add",
    )
    MutateGate(ss).apply(
        ["MATCH (a {id: 'P1'}), (b {id: 'P2'}) CREATE (a)-[:links {id: 'E1'}]->(b)"],
        mode="mutate",
        allow_new_relation=True,
    )
    assert _orphan_ids(ss) == ["LONE"]
    deleted = prune_rows(ss, list(_categorise(ss).orphans))
    assert [rec.fields["id"] for rec in deleted] == ["LONE"]
    assert ss.store.get("P1") is not None
    assert ss.store.get("LONE") is None
