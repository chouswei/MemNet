"""#375 and #377: unused 1.0 verbs are gone from the CLI and the MCP tool list.

ingest codebase / pcba / skills, query path / context / neighbors, delete and
session resume were removed in 1.0 (the 2026-12-16 usage audit found no caller).
ingest sysml and snap model went in #377: SysMLEdge maps SysML itself and writes
with mutate, so MemNet keeps no SysML reader and the whole ingest and snap groups
are gone. The kept neighbours (query walk, query follow, mutate) still answer.
"""

from __future__ import annotations

import asyncio

import pytest
from typer.testing import CliRunner

from memnet.cli import app
from memnet.session import get_session, open_session

runner = CliRunner()

_MAP = ["SCHEMA TSK ; fields=id goal status"]


def _sid() -> str:
    return open_session(map_lines=_MAP, ttl_minutes=60).session_id


def _assert_no_such_command(argv: list[str], name: str) -> None:
    r = runner.invoke(app, argv)
    assert r.exit_code == 2, r.output
    assert f"No such command '{name}'" in r.output


def _mcp_tool_names() -> set[str]:
    pytest.importorskip("mcp")
    from memnet_mcp import server

    return {t.name for t in asyncio.run(server.mcp.list_tools())}


@pytest.mark.parametrize("domain", ["sysml", "codebase", "pcba", "skills"])
def test_ingest_verbs_are_gone(memnet_temp, tmp_path, domain):
    sid = _sid()
    _assert_no_such_command(["ingest", domain, "--path", str(tmp_path), "--session", sid], "ingest")


def test_snap_model_verb_is_gone(memnet_temp, tmp_path):
    _assert_no_such_command(["snap", "model", "--root", str(tmp_path)], "snap")


def test_ingest_and_snap_mcp_tools_are_gone(memnet_temp):
    names = _mcp_tool_names()
    gone = {"ingest_sysml", "ingest_codebase", "ingest_pcba", "ingest_skills", "snap_model"}
    assert not names & gone


def test_sysml_reader_modules_are_gone():
    import importlib.util

    for mod in ("memnet.pin_map_ingest", "memnet.catalog_snap"):
        assert importlib.util.find_spec(mod) is None, mod


@pytest.mark.parametrize(
    "argv",
    [
        ["query", "path", "A", "B"],
        ["query", "context"],
        ["query", "neighbors", "A"],
    ],
    ids=["path", "context", "neighbors"],
)
def test_query_debug_verbs_are_gone(memnet_temp, argv):
    sid = _sid()
    _assert_no_such_command([*argv, "--session", sid], argv[1])


def test_query_walk_and_follow_stay():
    r = runner.invoke(app, ["query", "--help"])
    assert r.exit_code == 0
    for kept in ("walk", "follow", "pin-map"):
        assert kept in r.stdout
    names = _mcp_tool_names()
    assert "query_walk" in names
    assert not names & {"query_path", "query_context", "query_neighbors"}


def test_delete_verb_is_gone(memnet_temp):
    sid = _sid()
    _assert_no_such_command(["delete", "--id", "T1", "--session", sid], "delete")
    assert "delete" not in _mcp_tool_names()


def test_mutate_detach_delete_covers_delete(memnet_temp):
    sid = _sid()
    r = runner.invoke(
        app,
        ["mutate", "--stdin", "--session", sid],
        input="CREATE (:TSK {id: 'T1', goal: 'g', status: 'open'})\n",
    )
    assert r.exit_code == 0, r.output
    r = runner.invoke(
        app,
        ["mutate", "--stdin", "--session", sid],
        input="MATCH (n {id: 'T1'}) DETACH DELETE n\n",
    )
    assert r.exit_code == 0, r.output
    assert get_session(sid).store.get("T1") is None


def test_session_resume_verb_is_gone(memnet_temp):
    sid = _sid()
    _assert_no_such_command(["session", "resume", sid], "resume")
    assert "session_resume" not in _mcp_tool_names()
    r = runner.invoke(app, ["session", "current", "--session", sid])
    assert r.exit_code == 0
    assert r.stdout.startswith(f"@SESSION: {sid}|")
