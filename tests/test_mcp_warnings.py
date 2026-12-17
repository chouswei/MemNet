"""MCP replies list @WRN lines in warnings beside errors (MN-REQ-06.26, #19)."""

from __future__ import annotations

import json

from memnet_mcp.client import MemNetResponse, run_memnet
from memnet_mcp.parse import extract_warnings


def _session_from_stdout(stdout: str) -> str:
    for line in stdout.splitlines():
        if line.startswith("@SESSION:"):
            return line.split("|", 1)[0].replace("@SESSION:", "").strip()
    raise AssertionError(f"no @SESSION in {stdout!r}")


def test_extract_warnings_keeps_order_and_skips_other_lines():
    stderr = "\n".join(
        [
            "@WRN: near_cap|rows 8/10 consider deleting rows with mutate",
            "@ERR: something_else|detail",
            "plain text",
            "  @WRN: ttl_expiring|3  ",
            "@WRN: stale_graph|0|1|0|housekeep stats",
        ]
    )
    assert extract_warnings(stderr) == [
        "@WRN: near_cap|rows 8/10 consider deleting rows with mutate",
        "@WRN: ttl_expiring|3",
        "@WRN: stale_graph|0|1|0|housekeep stats",
    ]
    assert extract_warnings("") == []
    assert extract_warnings("@ERR: x|y") == []


def test_reply_json_has_warnings_list():
    quiet = MemNetResponse.from_raw({"stdout": "ok\n", "stderr": "", "exit_code": 0})
    assert json.loads(quiet.to_json())["warnings"] == []

    loud = MemNetResponse.from_raw(
        {"stdout": "ok\n", "stderr": "@WRN: ttl_expiring|3\n", "exit_code": 0}
    )
    data = json.loads(loud.to_json())
    assert data["warnings"] == ["@WRN: ttl_expiring|3"]
    assert data["errors"] == []
    # stderr is unchanged: the raw lines are still there.
    assert "@WRN: ttl_expiring|3" in data["stderr"]


def test_merge_keeps_both_warnings():
    first = MemNetResponse.from_raw(
        {"stdout": "a\n", "stderr": "@WRN: near_cap|rows 8/10 x\n", "exit_code": 0}
    )
    second = MemNetResponse.from_raw(
        {"stdout": "b\n", "stderr": "@WRN: ttl_expiring|3\n", "exit_code": 0}
    )
    merged = MemNetResponse.merge(first, second)
    assert merged.warnings == ["@WRN: near_cap|rows 8/10 x", "@WRN: ttl_expiring|3"]


def _fill_to_near_cap(monkeypatch, schema_file) -> MemNetResponse:
    monkeypatch.setenv("MEMNET_MAX_ROWS", "5")
    open_resp = run_memnet(["session", "open", "--map-file", str(schema_file)])
    assert open_resp.exit_code == 0, open_resp.stderr
    sid = _session_from_stdout(open_resp.stdout)
    lines = "\n".join(f"@PLR: PLR{n}|Row {n}|1|0|0|0|bag" for n in range(1, 5))
    add_resp = run_memnet(["add", "--stdin"], stdin=lines, session=sid)
    assert add_resp.exit_code == 0, add_resp.stderr
    return run_memnet(["query", "pin-map", "--anchor", "PLR1", "--depth", "1"], session=sid)


def test_near_cap_lands_in_mcp_warnings(memnet_temp, schema_file, monkeypatch):
    resp = _fill_to_near_cap(monkeypatch, schema_file)
    assert resp.exit_code == 0, resp.stderr
    near = [w for w in resp.warnings if w.startswith("@WRN: near_cap|rows ")]
    assert near, (resp.warnings, resp.stderr)
    assert json.loads(resp.to_json())["warnings"] == resp.warnings


def test_near_cap_hint_names_mutate(memnet_temp, schema_file, monkeypatch):
    resp = _fill_to_near_cap(monkeypatch, schema_file)
    near = [w for w in resp.warnings if w.startswith("@WRN: near_cap|rows ")]
    assert near, (resp.warnings, resp.stderr)
    for line in near:
        assert "mutate" in line
        assert "housekeep" not in line
        assert "prune" not in line
