"""serve_status never fills a missing expire stat line from this process (#392).

On the gateway transport, and on tcp with a running serve, the MCP process is not the
serve. A flag whose ``@STAT`` line the reply lacks is reported as null (unknown), the way
gateway ``serve_status`` already reports ``verbs``, ``host`` and ``port`` (MN-REQ-06.22).
"""

from __future__ import annotations

import asyncio
import json

import pytest

from memnet_mcp import server

_FULL = (
    "@STAT: save_on_expire|1|\n"
    "@STAT: expire_snapshot_dir_set|1|\n"
    "@STAT: expire_snapshot_failed|3|\n"
)


def _no_local_flags(monkeypatch: pytest.MonkeyPatch) -> None:
    """Reading this process's own expire settings is a bug on these paths."""

    def boom(*_a, **_k):
        raise AssertionError("local expire settings read for a serve's reply")

    monkeypatch.setattr("memnet.session.expire_hold_count", boom)
    monkeypatch.setattr(server, "expire_save_status", boom)


def test_helper_reports_absent_lines_as_unknown(monkeypatch):
    _no_local_flags(monkeypatch)
    assert server._expire_flags_from_stat("") == {
        "save_on_expire": None,
        "expire_snapshot_dir_set": None,
        "expire_snapshot_failed": None,
    }
    assert server._expire_flags_from_stat(_FULL) == {
        "save_on_expire": True,
        "expire_snapshot_dir_set": True,
        "expire_snapshot_failed": 3,
    }
    partial = server._expire_flags_from_stat("@STAT: save_on_expire|0|\n")
    assert partial["save_on_expire"] is False
    assert partial["expire_snapshot_dir_set"] is None
    assert partial["expire_snapshot_failed"] is None


def test_helper_unparsable_count_is_unknown():
    flags = server._expire_flags_from_stat("@STAT: expire_snapshot_failed|lots|\n")
    assert flags["expire_snapshot_failed"] is None


def _gateway_reply(monkeypatch, stdout: str) -> dict:
    monkeypatch.setenv("MEMNET_MCP_TRANSPORT", "gateway")
    monkeypatch.setattr(
        server,
        "_gateway_call",
        lambda argv, stdin, extra=None: {"exit_code": 0, "stdout": stdout, "stderr": ""},
    )
    return json.loads(asyncio.run(server.serve_status()))


def test_gateway_reply_without_stat_lines_reports_null(monkeypatch):
    _no_local_flags(monkeypatch)
    out = _gateway_reply(monkeypatch, "")
    assert out["running"] is True and out["transport"] == "gateway"
    assert out["save_on_expire"] is None
    assert out["expire_snapshot_dir_set"] is None
    assert out["expire_snapshot_failed"] is None


def test_gateway_reply_with_stat_lines_reports_the_serve(monkeypatch):
    _no_local_flags(monkeypatch)
    out = _gateway_reply(monkeypatch, _FULL)
    assert out["save_on_expire"] is True
    assert out["expire_snapshot_dir_set"] is True
    assert out["expire_snapshot_failed"] == 3


def test_tcp_running_serve_without_stat_lines_reports_null(monkeypatch):
    monkeypatch.setenv("MEMNET_MCP_TRANSPORT", "tcp")
    monkeypatch.setattr(server, "probe", lambda: True)
    monkeypatch.setattr(
        server, "send_command", lambda argv: {"exit_code": 0, "stdout": "", "stderr": ""}
    )
    out = json.loads(asyncio.run(server.serve_status()))
    assert out["running"] is True
    assert out["save_on_expire"] is None
    assert out["expire_snapshot_dir_set"] is None
    assert out["expire_snapshot_failed"] is None


def test_tcp_without_a_serve_still_reports_this_process(monkeypatch):
    monkeypatch.setenv("MEMNET_MCP_TRANSPORT", "tcp")
    monkeypatch.setattr(server, "probe", lambda: False)
    out = json.loads(asyncio.run(server.serve_status()))
    assert out["running"] is False
    assert isinstance(out["save_on_expire"], bool)
    assert isinstance(out["expire_snapshot_dir_set"], bool)
    assert isinstance(out["expire_snapshot_failed"], int)
