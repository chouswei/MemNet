"""Tests for memnet_mcp client and MCP tools."""

from __future__ import annotations

import asyncio
import json

import pytest

from memnet.config import Caps
from memnet.session import count_sessions, open_session
from memnet_mcp.client import MemNetResponse, run_memnet
from memnet_mcp.seed import supplement_seed_lines


def _session_from_stdout(stdout: str) -> str:
    for line in stdout.splitlines():
        if line.startswith("@SESSION:"):
            return line.split("|", 1)[0].replace("@SESSION:", "").strip()
    raise AssertionError(f"no @SESSION in {stdout!r}")


def test_run_memnet_session_open(memnet_temp, schema_file):
    resp = run_memnet(["session", "open", "--map-file", str(schema_file)])
    assert resp.exit_code == 0, resp.stderr
    assert resp.session_id
    assert resp.session_id.startswith("mn_")


def test_run_memnet_add_and_warm(memnet_temp, schema_file):
    open_resp = run_memnet(["session", "open", "--map-file", str(schema_file)])
    sid = _session_from_stdout(open_resp.stdout)
    add_resp = run_memnet(
        ["add", "--stdin"],
        stdin="@PLR: PLR77|Test|1|0|0|0|bag",
        session=sid,
    )
    assert add_resp.exit_code == 0, add_resp.stderr
    warm_resp = run_memnet(
        ["query", "warm", "--anchor", "PLR77", "--depth", "1"],
        session=sid,
    )
    assert warm_resp.exit_code == 0
    assert "(:PLR" in warm_resp.stdout
    assert "identity:" in warm_resp.stdout


def test_serve_required_without_inline(monkeypatch):
    monkeypatch.delenv("MEMNET_TEST_INLINE", raising=False)
    monkeypatch.delenv("MEMNET_SERVE_INTERNAL", raising=False)
    monkeypatch.setenv("MEMNET_MCP_TRANSPORT", "tcp")
    monkeypatch.setenv("MEMNET_SERVE_PORT", "59999")
    monkeypatch.setenv("MEMNET_SERVE_RETRY_S", "0")
    resp = run_memnet(["session", "current"])
    assert resp.exit_code == 2
    assert resp.errors
    assert "serve_required" in resp.errors[0]


def test_memnet_response_to_json():
    resp = MemNetResponse(
        exit_code=0,
        stdout="@PLR: X|a|1|0|0|0|x",
        stderr="",
        session_id="mn_abcd",
        errors=[],
    )
    payload = json.loads(resp.to_json())
    assert payload["exit_code"] == 0
    assert payload["session_id"] == "mn_abcd"


def test_memnet_response_merge():
    open_resp = MemNetResponse(
        exit_code=0,
        stdout="@SESSION: mn_abcd|…\n",
        stderr="MEMNET_SESSION=mn_abcd\n",
        session_id="mn_abcd",
        errors=[],
    )
    seed_resp = MemNetResponse(
        exit_code=0,
        stdout="@CFG: CFG01|test|CFG01|1|ok\n",
        stderr="",
        session_id="mn_abcd",
        errors=[],
    )
    merged = MemNetResponse.merge(open_resp, seed_resp)
    assert merged.exit_code == 0
    assert merged.session_id == "mn_abcd"
    assert "CFG01" in merged.stdout
    assert "@SESSION:" in merged.stdout

    failed_seed = MemNetResponse(
        exit_code=1,
        stdout="",
        stderr="@ERR: id_exists|CFG01\n",
        session_id="mn_abcd",
        errors=["@ERR: id_exists|CFG01"],
    )
    bad = MemNetResponse.merge(open_resp, failed_seed)
    assert bad.exit_code == 1
    assert bad.errors

    open_fail = MemNetResponse(
        exit_code=1,
        stdout="",
        stderr="@ERR: no_map",
        session_id=None,
        errors=["x"],
    )
    assert MemNetResponse.merge(open_fail, seed_resp) is open_fail


mcp = pytest.importorskip("mcp")


def test_serve_status_tool(monkeypatch):
    monkeypatch.setenv("MEMNET_TEST_INLINE", "1")
    monkeypatch.delenv("MEMNET_SAVE_ON_EXPIRE", raising=False)
    monkeypatch.delenv("MEMNET_EXPIRE_SNAPSHOT_DIR", raising=False)
    from memnet_mcp.server import serve_status

    raw = asyncio.run(serve_status())
    payload = json.loads(raw)
    assert "running" in payload
    assert "host" in payload
    assert "port" in payload
    assert payload["save_on_expire"] is False
    assert payload["expire_snapshot_dir_set"] is False
    assert payload["expire_snapshot_failed"] == 0


def test_query_warm_tool_envelope(memnet_temp, schema_file, monkeypatch):
    monkeypatch.setenv("MEMNET_TEST_INLINE", "1")
    from memnet_mcp.server import pin_map, query_warm, session_open

    open_raw = asyncio.run(
        session_open(map_lines=schema_file.read_text(encoding="utf-8").strip().splitlines())
    )
    open_payload = json.loads(open_raw)
    assert open_payload["exit_code"] == 0
    sid = open_payload["session_id"]
    assert sid

    monkeypatch.setenv("MEMNET_SESSION", sid)
    add_resp = run_memnet(
        ["add", "--stdin"],
        stdin="@PLR: PLR55|Warm|1|0|0|0|ok",
        session=sid,
    )
    assert add_resp.exit_code == 0

    warm_raw = asyncio.run(pin_map(anchor="PLR55", depth=1, session=sid))
    warm_payload = json.loads(warm_raw)
    assert warm_payload["exit_code"] == 0
    assert "(:PLR" in warm_payload["stdout"]
    assert "identity:" in warm_payload["stdout"]
    assert warm_payload["errors"] == []

    alias_raw = asyncio.run(query_warm(anchor="PLR55", depth=1, session=sid))
    alias_payload = json.loads(alias_raw)
    assert alias_payload["stdout"] == warm_payload["stdout"]

    shell_raw = asyncio.run(pin_map(anchor="PLR55", depth=2, view="shell", session=sid))
    shell_payload = json.loads(shell_raw)
    assert shell_payload["exit_code"] == 0
    assert "(:PLR" in shell_payload["stdout"]

    bad_raw = asyncio.run(pin_map(anchor="PLR55", view="persons", session=sid))
    bad_payload = json.loads(bad_raw)
    assert bad_payload["exit_code"] != 0
    err_blob = " ".join(bad_payload.get("errors") or []) + bad_payload.get("stderr", "")
    assert "bad_view" in err_blob


def test_mcp_tool_names(monkeypatch):
    monkeypatch.setenv("MEMNET_TEST_INLINE", "1")
    from memnet_mcp.server import mcp

    names = asyncio.run(mcp.list_tools())
    tool_names = {t.name for t in names}
    assert "pin_map" in tool_names
    assert "mutate" in tool_names
    assert "export_pin_map" in tool_names
    assert "query_warm" in tool_names
    assert "snap_model" in tool_names
    assert "session_list" in tool_names
    assert "session_close" in tool_names
    assert "session_current" in tool_names
    assert "read_get" not in tool_names
    assert "rag_query" not in tool_names
    assert "admin_usage_report" not in tool_names
    assert "usage_report" not in tool_names
    pin_tool = next(t for t in names if t.name == "pin_map")
    props = (pin_tool.inputSchema or {}).get("properties") or {}
    assert "cue" in props
    assert "view" in props
    assert "depth" in props
    assert "max_rows" in props
    pin_doc = " ".join((pin_tool.description or "").split())
    assert "only when this turn actually needs something from memory" in pin_doc
    assert "always with a real cue" in pin_doc
    assert "once at job start" in pin_doc
    assert "Drop prior pin_map rows" in pin_doc
    assert "each turn call this" not in pin_doc
    assert "empty-q outline of S" not in pin_doc
    add_tool = next(t for t in names if t.name == "add")
    add_doc = add_tool.description or ""
    assert "leftover" in add_doc.lower()
    assert "optional NEW" not in add_doc
    assert "optional new" not in add_doc.lower()
    mutate_tool = next(t for t in names if t.name == "mutate")
    mutate_doc = mutate_tool.description or ""
    assert "GQL" in mutate_doc or "CREATE" in mutate_doc
    walk_tool = next(t for t in names if t.name == "query_walk")
    walk_doc = walk_tool.description or ""
    assert "leftover" in walk_doc.lower()


def test_supplement_seed_lines():
    out = supplement_seed_lines(None)
    assert len(out) == 5
    assert all(line.startswith("CREATE (:LAW") for line in out)
    assert "name: 'EDG'" in out[0] or 'name: "EDG"' in out[0]
    custom = [
        "@LAW: LAW01|custom|on_add|x|y",
        "@CFG: CFG01|a|CFG01|1|b|c",
    ]
    out2 = supplement_seed_lines(custom)
    assert out2[0].startswith("@LAW: LAW02")
    assert any("LAW01|custom" in line for line in out2)
    assert any("CFG01" in line for line in out2)
    gql_custom = [
        "CREATE (:LAW {id: 'LAW01', name: 'custom', cycle: 'on_add', "
        "mechanism: 'x', constraint: 'y'})",
    ]
    out3 = supplement_seed_lines(gql_custom)
    assert out3[0].startswith("CREATE (:LAW")
    assert "LAW02" in out3[0]
    assert any("LAW01" in line and "custom" in line for line in out3)


def test_session_open_default_law(memnet_temp, schema_file, monkeypatch):
    monkeypatch.setenv("MEMNET_TEST_INLINE", "1")
    from memnet_mcp.server import pin_map, session_open

    open_raw = asyncio.run(
        session_open(map_lines=schema_file.read_text(encoding="utf-8").strip().splitlines())
    )
    payload = json.loads(open_raw)
    assert payload["exit_code"] == 0, payload
    sid = payload["session_id"]
    assert "LAW01" in payload["stdout"]
    assert "LAW05" in payload["stdout"]

    warm_raw = asyncio.run(pin_map(anchor="PLR01", depth=1, session=sid))
    warm_payload = json.loads(warm_raw)
    # leftover nickname miss is leftover empty (not outline). No LAW dump.
    assert warm_payload["exit_code"] == 0, warm_payload
    assert "LAW01" not in warm_payload["stdout"]


def test_session_open_seed_lines_unknown_relation_aborts(memnet_temp, schema_file, monkeypatch):
    """Seed batch with a novel @EDG relation must surface the error and roll back."""
    monkeypatch.setenv("MEMNET_TEST_INLINE", "1")
    from memnet_mcp.server import housekeep_stats, session_open

    seed = [
        "@CFG: CFG01|x|CFG01|1|x|x",
        "@PLR: PLR01|Hero|1|0|0|0|x",
        "@PLR: PLR02|Friend|1|0|0|0|x",
        "@EDG: E1|PLR01|foobarz_rel|PLR02|tie|persistent",
    ]
    open_raw = asyncio.run(
        session_open(
            map_lines=schema_file.read_text(encoding="utf-8").strip().splitlines(),
            seed_lines=seed,
        )
    )
    payload = json.loads(open_raw)
    assert payload["exit_code"] != 0, "seed batch with unknown relation must fail closed"
    assert any("unknown_relation" in e for e in payload["errors"]), payload["errors"]
    sid = payload["session_id"]
    # #17: one dedicated error, first, names the empty session and the fix.
    first = payload["errors"][0]
    assert first == (
        f"@ERR: seed_rolled_back|session={sid} rows=0 cause=unknown_relation "
        "relation=foobarz_rel fix=allow_new_relation=true"
    ), payload["errors"]
    assert first in payload["stderr"].splitlines()
    stats_raw = asyncio.run(housekeep_stats(session=sid))
    stats_payload = json.loads(stats_raw)
    assert "rows|0" in stats_payload["stdout"], stats_payload["stdout"]


def test_session_open_gql_seed_unknown_relation_names_the_fix(
    memnet_temp, schema_file, monkeypatch
):
    """#17: a GQL seed with a novel relation gets the same dedicated error."""
    monkeypatch.setenv("MEMNET_TEST_INLINE", "1")
    from memnet_mcp.server import housekeep_stats, session_open

    seed = [
        "CREATE (:PLR {id: 'PLR01', identity: 'Hero'})",
        "CREATE (:PLR {id: 'PLR02', identity: 'Friend'})",
        "MATCH (a {id: 'PLR01'}), (b {id: 'PLR02'}) CREATE (a)-[:foobarzRel]->(b)",
    ]
    payload = json.loads(
        asyncio.run(
            session_open(
                map_lines=schema_file.read_text(encoding="utf-8").strip().splitlines(),
                seed_lines=seed,
            )
        )
    )
    assert payload["exit_code"] != 0, payload
    sid = payload["session_id"]
    first = payload["errors"][0]
    head = f"@ERR: seed_rolled_back|session={sid} rows=0 cause=unknown_relation"
    assert first.startswith(head), payload["errors"]
    assert " relation=foobarzRel fix=" in first or " relation=foobarzrel fix=" in first, first
    assert first.endswith(" fix=allow_new_relation=true"), first
    stats = json.loads(asyncio.run(housekeep_stats(session=sid)))["stdout"]
    assert "rows|0" in stats, stats


def test_session_open_seed_other_refusal_is_flagged_without_relation_hint(
    memnet_temp, schema_file, monkeypatch
):
    """#17: any refused seed leaves the session empty; only the relation cause gets the fix hint."""
    monkeypatch.setenv("MEMNET_TEST_INLINE", "1")
    from memnet_mcp.server import housekeep_stats, session_open

    seed = [
        "@PLR: PLR01|Hero|1|0|0|0|x",
        "@ZZZ: ZZZ01|not|a|declared|tag",
    ]
    payload = json.loads(
        asyncio.run(
            session_open(
                map_lines=schema_file.read_text(encoding="utf-8").strip().splitlines(),
                seed_lines=seed,
                allow_new_relation=True,
            )
        )
    )
    assert payload["exit_code"] != 0, payload
    sid = payload["session_id"]
    first = payload["errors"][0]
    cause = payload["errors"][1].removeprefix("@ERR:").strip().split("|", 1)[0]
    assert first == f"@ERR: seed_rolled_back|session={sid} rows=0 cause={cause}", payload["errors"]
    assert "fix=" not in first
    stats = json.loads(asyncio.run(housekeep_stats(session=sid)))["stdout"]
    assert "rows|0" in stats, stats


def test_session_open_seed_lines_allow_new_relation(memnet_temp, schema_file, monkeypatch):
    """Same seed batch succeeds when allow_new_relation=True is passed through."""
    monkeypatch.setenv("MEMNET_TEST_INLINE", "1")
    from memnet_mcp.server import housekeep_stats, session_open

    seed = [
        "@CFG: CFG01|x|CFG01|1|x|x",
        "@PLR: PLR01|Hero|1|0|0|0|x",
        "@PLR: PLR02|Friend|1|0|0|0|x",
        "@EDG: E1|PLR01|foobarz_rel|PLR02|tie|persistent",
    ]
    open_raw = asyncio.run(
        session_open(
            map_lines=schema_file.read_text(encoding="utf-8").strip().splitlines(),
            seed_lines=seed,
            allow_new_relation=True,
        )
    )
    payload = json.loads(open_raw)
    assert payload["exit_code"] == 0, payload
    assert not any("seed_rolled_back" in e for e in payload["errors"]), payload["errors"]
    sid = payload["session_id"]
    stats_raw = asyncio.run(housekeep_stats(session=sid))
    stats_payload = json.loads(stats_raw)
    assert "rows|4" in stats_payload["stdout"], stats_payload["stdout"]


def test_session_open_seed_lines(memnet_temp, schema_file, monkeypatch):
    monkeypatch.setenv("MEMNET_TEST_INLINE", "1")
    from memnet_mcp.server import pin_map, session_open

    seed = [
        "@CFG: CFG01|daily_news|CFG01|3|digest|notes",
        "@LAW: LAW01|atomise|on_add|tokens_only|no_sentences_in_fields",
        "@LAW: LAW02|graph|on_add|use_edg|relations_via_EDG_not_field_lists",
    ]
    open_raw = asyncio.run(
        session_open(
            map_lines=schema_file.read_text(encoding="utf-8").strip().splitlines(),
            seed_lines=seed,
        )
    )
    payload = json.loads(open_raw)
    assert payload["exit_code"] == 0, payload
    sid = payload["session_id"]
    assert sid
    assert "CFG01" in payload["stdout"]
    assert "LAW01" in payload["stdout"]

    warm_raw = asyncio.run(pin_map(anchor="CFG01", depth=1, session=sid))
    warm_payload = json.loads(warm_raw)
    assert warm_payload["exit_code"] == 0
    assert "daily_news" in warm_payload["stdout"] or "(:CFG" in warm_payload["stdout"]
    assert "atomise" in warm_payload["stdout"] or "(:LAW" in warm_payload["stdout"]


def test_mcp_session_list_header_and_close_decrements(memnet_temp, schema_file, monkeypatch):
    monkeypatch.setenv("MEMNET_TEST_INLINE", "1")
    monkeypatch.setenv("MEMNET_MAX_SESSIONS", "1")
    from memnet_mcp.server import session_close, session_list, session_open

    assert Caps().max_sessions == 1
    first = open_session(map_file=str(schema_file), caps=Caps())
    listed = json.loads(asyncio.run(session_list()))
    assert listed["exit_code"] == 0
    assert listed["stdout"].splitlines()[0] == "@STAT: sessions|1/1"
    assert first.session_id in listed["stdout"]

    closed = json.loads(asyncio.run(session_close(session=first.session_id)))
    assert closed["exit_code"] == 0
    assert "closed" in closed["stdout"]
    assert count_sessions() == 0

    open_raw = asyncio.run(
        session_open(map_lines=schema_file.read_text(encoding="utf-8").strip().splitlines())
    )
    payload = json.loads(open_raw)
    assert payload["exit_code"] == 0, payload
    assert payload["session_id"]
    assert payload["session_id"] != first.session_id
    assert count_sessions() == 1


def test_mcp_session_load_by_sid(memnet_temp, schema_file, workflow_file, tmp_path, monkeypatch):
    monkeypatch.setenv("MEMNET_TEST_INLINE", "1")
    monkeypatch.setenv("MEMNET_SAVE_ON_EXPIRE", "1")
    expire_dir = tmp_path / "expire"
    monkeypatch.setenv("MEMNET_EXPIRE_SNAPSHOT_DIR", str(expire_dir))
    from datetime import UTC, datetime, timedelta

    from memnet.session import purge_expired, set_now_override
    from memnet_mcp.server import session_load

    ss = open_session(map_file=str(schema_file), ttl_minutes=1)
    sid = ss.session_id
    add = run_memnet(["add", "--file", str(workflow_file), "--session", sid])
    assert add.exit_code == 0, add.stderr
    set_now_override(datetime.now(UTC) + timedelta(minutes=5))
    purge_expired()
    raw = json.loads(asyncio.run(session_load(session=sid)))
    assert raw["exit_code"] == 0, raw
    assert raw["session_id"] == sid
    assert "mn_" not in (raw.get("errors") or [])
    set_now_override(None)
