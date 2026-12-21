"""pin_map walk filters (#436, #437, MN-REQ-04.13) and inbound fan-out (#441, MN-REQ-05.2).

``relations`` (CLI ``--relation``) walks only edges of those types; ``dir`` (CLI
``--dir``) walks only outgoing, incoming or both. Both apply during the walk,
before the fan-out and max_rows caps. ``max_fanout`` clamps incoming edges as
well as outgoing ones.
"""

from __future__ import annotations

import asyncio
import json
import re

import pytest

from memnet.in_process_engine import run_argv
from memnet.mutate_gate import MutateGate
from memnet.session import open_session

_MAP = ["SCHEMA PART ; fields=id name", "SCHEMA MFR ; fields=id name"]


def _apply(ss, *stmts):
    return MutateGate(ss).apply(list(stmts), mode="mutate", allow_new_relation=True)


def _link(ss, a: str, rel: str, b: str) -> None:
    _apply(ss, f"MATCH (a {{id: '{a}'}}), (b {{id: '{b}'}}) CREATE (a)-[:{rel}]->(b)")


@pytest.fixture
def parts(memnet_temp):
    """A -replaces-> B, C -replaces-> A, A -madeBy-> M."""
    ss = open_session(map_lines=list(_MAP))
    _apply(
        ss,
        "CREATE (:PART {id: 'A', name: 'a'})",
        "CREATE (:PART {id: 'B', name: 'b'})",
        "CREATE (:PART {id: 'C', name: 'c'})",
        "CREATE (:MFR {id: 'M', name: 'acme'})",
    )
    _link(ss, "A", "REPLACES", "B")
    _link(ss, "C", "REPLACES", "A")
    _link(ss, "A", "MADE_BY", "M")
    return ss


def _pin(ss, *args: str) -> dict:
    return run_argv(["query", "pin-map", *args, "--session", ss.session_id])


def _rows(out: str) -> list[str]:
    return [ln for ln in out.splitlines() if ln.startswith("(:")]


def _code(r: dict) -> str:
    assert r["exit_code"] != 0, r
    m = re.search(r"@ERR: (\w+)\|", r["stderr"])
    assert m, r
    return m.group(1)


def test_relation_filter_keeps_only_that_type(parts):
    r = _pin(parts, "--cue", "A", "--depth", "1", "--relation", "REPLACES")
    assert r["exit_code"] == 0, r
    rows = _rows(r["stdout"])
    assert "(:MFR {name: 'acme'})" not in rows
    assert not any("madeBy" in row for row in rows)
    assert "(:PART {name: 'a'})-[:replaces]->(:PART {name: 'b'})" in rows
    assert "(:PART {name: 'c'})-[:replaces]->(:PART {name: 'a'})" in rows


def test_direction_out_and_in(parts):
    out = _rows(
        _pin(parts, "--cue", "A", "--depth", "1", "--relation", "replaces", "--dir", "out")[
            "stdout"
        ]
    )
    assert out == [
        "(:PART {name: 'a'})",
        "(:PART {name: 'b'})",
        "(:PART {name: 'a'})-[:replaces]->(:PART {name: 'b'})",
    ]
    inn = _rows(_pin(parts, "--cue", "A", "--depth", "1", "--dir", "in")["stdout"])
    assert inn == [
        "(:PART {name: 'a'})",
        "(:PART {name: 'c'})",
        "(:PART {name: 'c'})-[:replaces]->(:PART {name: 'a'})",
    ]


def test_without_filters_reply_is_unchanged(parts):
    plain = _pin(parts, "--cue", "A", "--depth", "1")
    both = _pin(parts, "--cue", "A", "--depth", "1", "--dir", "both")
    assert plain["stdout"] == both["stdout"]
    assert _rows(plain["stdout"]) == [
        "(:MFR {name: 'acme'})",
        "(:PART {name: 'a'})",
        "(:PART {name: 'b'})",
        "(:PART {name: 'c'})",
        "(:PART {name: 'a'})-[:madeBy]->(:MFR {name: 'acme'})",
        "(:PART {name: 'a'})-[:replaces]->(:PART {name: 'b'})",
        "(:PART {name: 'c'})-[:replaces]->(:PART {name: 'a'})",
    ]


def test_filter_applies_before_max_rows(memnet_temp):
    ss = open_session(map_lines=list(_MAP))
    _apply(ss, "CREATE (:PART {id: 'H', name: 'hub'})", "CREATE (:PART {id: 'R', name: 'r'})")
    _apply(ss, *[f"CREATE (:MFR {{id: 'M{i}', name: 'm{i:02d}'}})" for i in range(20)])
    for i in range(20):
        _link(ss, "H", "MADE_BY", f"M{i}")
    _link(ss, "H", "REPLACES", "R")
    plain = _pin(ss, "--cue", "H", "--depth", "1", "--max-rows", "5")
    assert "## Truncation truncated=true" in plain["stdout"]
    kept = _pin(ss, "--cue", "H", "--depth", "1", "--max-rows", "5", "--relation", "replaces")
    assert "## Truncation" not in kept["stdout"]
    assert "(:PART {name: 'hub'})-[:replaces]->(:PART {name: 'r'})" in _rows(kept["stdout"])


def test_refusals(parts):
    assert _code(_pin(parts, "--cue", "A", "--relation", "nope")) == "unknown_relation"
    assert _code(_pin(parts, "--cue", "A", "--relation", "bad name")) == "invalid_relation"
    assert _code(_pin(parts, "--cue", "A", "--dir", "up")) == "invalid_direction"


def test_known_relation_with_no_edges_gives_the_seed(parts):
    r = _pin(parts, "--cue", "A", "--depth", "1", "--relation", "binds")
    assert r["exit_code"] == 0, r
    assert _rows(r["stdout"]) == ["(:PART {name: 'a'})"]


def test_filters_leave_the_cue_list_cursor_alone(parts):
    first = _pin(parts, "--kind", "PART", "--max-rows", "2", "--paged", "--relation", "replaces")
    tok = re.search(r"pin_map_cursor\|([^|]+)\|", first["stdout"]).group(1)
    assert tok != "-"
    second = _pin(parts, "--kind", "PART", "--max-rows", "2", "--cursor", tok, "--dir", "out")
    assert second["exit_code"] == 0, second


def test_mcp_pin_map_takes_relations_and_dir(parts):
    from memnet_mcp.server import pin_map

    got = json.loads(
        asyncio.run(
            pin_map(session=parts.session_id, cue="A", depth=1, relations=["replaces"], dir="out")
        )
    )
    assert _rows(got["stdout"]) == [
        "(:PART {name: 'a'})",
        "(:PART {name: 'b'})",
        "(:PART {name: 'a'})-[:replaces]->(:PART {name: 'b'})",
    ]
    bad = json.loads(asyncio.run(pin_map(session=parts.session_id, cue="A", dir="sideways")))
    assert any("invalid_direction" in e for e in bad["errors"])


# ----- #441: inbound fan-out ---------------------------------------------------------


@pytest.fixture
def hub(memnet_temp, monkeypatch):
    """Twelve parts made by one manufacturer; max_fanout 5."""
    monkeypatch.setenv("MEMNET_MAX_FANOUT", "5")
    ss = open_session(map_lines=list(_MAP))
    _apply(ss, "CREATE (:MFR {id: 'M', name: 'acme'})")
    _apply(ss, *[f"CREATE (:PART {{id: 'P{i}', name: 'p{i:02d}'}})" for i in range(12)])
    for i in range(12):
        _link(ss, f"P{i}", "MADE_BY", "M")
    return ss


def test_inbound_hub_is_clamped_and_marked(hub):
    r = _pin(hub, "--cue", "M", "--depth", "1")
    assert r["exit_code"] == 0, r
    edges = [row for row in _rows(r["stdout"]) if "-[:madeBy]->" in row]
    assert len(edges) == 5
    assert "reason=fanout" in r["stdout"]
    assert "@WRN: fanout_clamped|" in r["stderr"]


def test_walk_through_an_inbound_hub_is_bounded(hub):
    r = _pin(hub, "--cue", "P0", "--depth", "2", "--max-rows", "100")
    parts_seen = [row for row in _rows(r["stdout"]) if row.startswith("(:PART") and "-[" not in row]
    # P0 itself plus at most max_fanout parts reached back through the hub.
    assert len(parts_seen) <= 6
    assert "reason=fanout" in r["stdout"]


def test_outgoing_clamp_is_unchanged(memnet_temp, monkeypatch):
    monkeypatch.setenv("MEMNET_MAX_FANOUT", "5")
    ss = open_session(map_lines=list(_MAP))
    _apply(ss, "CREATE (:PART {id: 'X', name: 'x'})")
    _apply(ss, *[f"CREATE (:MFR {{id: 'M{i}', name: 'm{i:02d}'}})" for i in range(8)])
    for i in range(8):
        _link(ss, "X", "MADE_BY", f"M{i}")
    r = _pin(ss, "--cue", "X", "--depth", "1", "--max-rows", "100")
    assert len([row for row in _rows(r["stdout"]) if "-[:madeBy]->" in row]) == 5
    assert "reason=fanout" in r["stdout"]
