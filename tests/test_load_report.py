"""MN-REQ-06.23 session load-report (MN-VER-06-S27)."""

from __future__ import annotations

import asyncio
import json

import pytest
from typer.testing import CliRunner

from doc_gate_lib import running_serve
from memnet.cli import app
from memnet.mutate_gate import MutateGate
from memnet.registry import get_entry
from memnet.session import open_session

runner = CliRunner()


def _report() -> dict:
    res = runner.invoke(app, ["session", "load-report"])
    assert res.exit_code == 0, res.output
    return json.loads(res.stdout)


def _open_with_row(schema_file, rid: str = "T1", goal: str = "a"):
    ss = open_session(map_file=str(schema_file))
    gql = f"CREATE (:TSK {{id: '{rid}', goal: '{goal}', status: 'open'}})"
    MutateGate(ss).apply([gql], mode="add")
    return ss


def test_report_counts_sessions_rows_bytes(memnet_temp, schema_file) -> None:
    empty = _report()
    assert empty["sessions"] == 0 and empty["rows"] == 0 and empty["bytes"] == 0
    _open_with_row(schema_file)
    got = _report()
    assert got["sessions"] == 1
    assert got["rows"] >= 1
    assert got["bytes"] > 0


def test_report_headroom_derived_from_caps(memnet_temp, schema_file, monkeypatch) -> None:
    monkeypatch.setenv("MEMNET_MAX_SESSIONS", "5")
    for _ in range(2):
        open_session(map_file=str(schema_file))
    got = _report()
    assert got["caps"]["max_sessions"] == 5
    assert got["headroom"]["sessions"] == 3
    assert got["caps"]["max_rows"] > 0 and got["caps"]["max_session_bytes"] > 0


def test_report_has_no_session_ids_or_content(memnet_temp, schema_file) -> None:
    sid = _open_with_row(schema_file, goal="secretgoal").session_id
    raw = runner.invoke(app, ["session", "load-report"]).stdout
    assert sid not in raw and "mn_" not in raw
    assert "secretgoal" not in raw and "T1" not in raw
    assert len(raw) < 1024
    assert raw.count("\n") == 1


def test_report_is_a_peek_and_needs_no_session(memnet_temp, schema_file) -> None:
    sid = open_session(map_file=str(schema_file)).session_id
    before = get_entry(sid).meta.expires_at
    first = _report()
    second = _report()
    assert first == second
    assert get_entry(sid).meta.expires_at == before


def test_report_over_serve_tcp(tmp_path) -> None:
    with running_serve(tmp_path) as svc:
        res = svc.send(["session", "load-report"])
        assert res.exit_code == 0, res.stderr
        got = json.loads(res.stdout)
        assert got["ok"] is True and got["sessions"] == 0
        assert "headroom" in got


def test_mcp_tool_returns_report(memnet_temp, monkeypatch) -> None:
    pytest.importorskip("mcp")
    monkeypatch.setenv("MEMNET_TEST_INLINE", "1")
    from memnet_mcp.server import serve_load_report

    env = json.loads(asyncio.run(serve_load_report()))
    assert env["exit_code"] == 0, env
    assert json.loads(env["stdout"])["headroom"]["sessions"] >= 0
