"""pin_map path mode (#439, MN-REQ-04.14): one shortest path between two nodes."""

from __future__ import annotations

import asyncio
import json
import re

import pytest

from memnet import mem_store
from memnet.in_process_engine import run_argv
from memnet.mutate_gate import MutateGate
from memnet.session import open_session

_MAP = ["SCHEMA PART ; fields=id part_id name"]


def _apply(ss, *stmts):
    return MutateGate(ss).apply(list(stmts), mode="mutate", allow_new_relation=True)


def _link(ss, a: str, rel: str, b: str) -> None:
    _apply(ss, f"MATCH (a {{id: '{a}'}}), (b {{id: '{b}'}}) CREATE (a)-[:{rel}]->(b)")


@pytest.fixture
def chain(memnet_temp):
    """A -replaces-> B -replaces-> C -replaces-> D, and A -madeBy-> D."""
    ss = open_session(map_lines=list(_MAP))
    _apply(
        ss,
        *[f"CREATE (:PART {{id: '{n}', part_id: 'PN-{n}', name: '{n.lower()}'}})" for n in "ABCDZ"],
    )
    _link(ss, "A", "REPLACES", "B")
    _link(ss, "B", "REPLACES", "C")
    _link(ss, "C", "REPLACES", "D")
    _link(ss, "A", "MADE_BY", "D")
    return ss


def _path(ss, *args: str) -> dict:
    return run_argv(["query", "pin-map", *args, "--session", ss.session_id])


def _code(r: dict) -> str:
    assert r["exit_code"] != 0, r
    m = re.search(r"@ERR: (\w+)\|", r["stderr"])
    assert m, r
    return m.group(1)


def test_shortest_path_any_edge(chain):
    r = _path(chain, "--cue", "A", "--to", "D")
    assert r["exit_code"] == 0, r
    assert r["stdout"].splitlines()[0] == "## Path hops=1"
    assert "-[:madeBy]->" in r["stdout"]


def test_path_with_relation_filter_and_depth(chain):
    short = _path(chain, "--cue", "A", "--to", "D", "--relation", "replaces")
    assert short["stdout"].strip() == "## Path none within=2"
    r = _path(chain, "--cue", "A", "--to", "D", "--relation", "replaces", "--depth", "4")
    lines = r["stdout"].splitlines()
    assert lines[0] == "## Path hops=3"
    nodes = [ln for ln in lines[1:] if "-[" not in ln]
    assert [re.search(r"name: '(\w)'", n).group(1) for n in nodes] == ["a", "b", "c", "d"]


def test_direction_is_honoured(chain):
    r = _path(
        chain, "--cue", "D", "--to", "A", "--relation", "replaces", "--depth", "4", "--dir", "out"
    )
    assert r["stdout"].strip() == "## Path none within=4"
    r = _path(
        chain, "--cue", "D", "--to", "A", "--relation", "replaces", "--depth", "4", "--dir", "in"
    )
    assert r["stdout"].splitlines()[0] == "## Path hops=3"


def test_end_by_locator_and_depth_clip(chain):
    r = _path(
        chain, "--cue", "A", "--to-kind", "PART", "--to-locator", "part_id=PN-Z", "--depth", "9"
    )
    assert "reason=depth" in r["stdout"]
    assert "## Path none within=4" in r["stdout"]


def test_refusals(chain):
    assert _code(_path(chain, "--cue", "A", "--to", "Q")) == "not_found"
    assert _code(_path(chain, "--kind", "PART", "--to", "A")) == "cue_conflict"
    assert _code(_path(chain, "--cue", "A", "--to", "B", "--depth", "0")) == "limit_out_of_range"
    assert _code(_path(chain, "--cue", "A", "--to", "B", "--dir", "up")) == "invalid_direction"
    assert _code(_path(chain, "--cue", "A", "--to", "B", "--cursor", "c_x")) == "bad_cursor"


def test_budget_is_signalled(chain, monkeypatch):
    monkeypatch.setattr(mem_store, "PATH_MAX_EXAMINED", 1)
    r = _path(chain, "--cue", "A", "--to", "D", "--relation", "replaces", "--depth", "4")
    assert "searched=partial" in r["stdout"] and "reason=path_budget" in r["stdout"]


def test_mcp_path(chain):
    from memnet_mcp.server import pin_map

    got = json.loads(asyncio.run(pin_map(session=chain.session_id, cue="A", to="D")))
    assert got["stdout"].splitlines()[0] == "## Path hops=1"
