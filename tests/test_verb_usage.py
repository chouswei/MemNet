"""MN-REQ-06.21 per-verb usage counters: in-process, in-process MCP, TCP serve, surfaces."""

from __future__ import annotations

import asyncio
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

from memnet import verb_usage
from memnet.serve import probe, send_command
from memnet_mcp.client import run_memnet

ROOT = Path(__file__).resolve().parents[1]
MAP = "SCHEMA CST ; fields=id name role"
SECRET_TEXT = "payload-text-that-must-not-leak"
FAKE_SID = "mn_FAKEnotARealSession0000"
BUCKETS = [
    "le_1",
    "le_5",
    "le_10",
    "le_25",
    "le_50",
    "le_100",
    "le_250",
    "le_500",
    "le_1000",
    "le_2500",
    "le_5000",
    "gt_5000",
]


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.fixture
def tally(memnet_temp, monkeypatch):
    # No serve on this port, so serve_status reads the in-process tally.
    monkeypatch.setenv("MEMNET_SERVE_HOST", "127.0.0.1")
    monkeypatch.setenv("MEMNET_SERVE_PORT", str(_free_port()))
    monkeypatch.delenv("MEMNET_MCP_TRANSPORT", raising=False)
    verb_usage.reset()
    yield
    verb_usage.reset()


def _open() -> str:
    resp = run_memnet(["session", "open", "--map", MAP])
    assert resp.exit_code == 0, resp.stderr
    assert resp.session_id
    return resp.session_id


def _mutate(sid: str, nick: str = "CST_A") -> None:
    line = f"CREATE (:CST {{id: '{nick}', name: '{SECRET_TEXT}', role: 'person'}})"
    resp = run_memnet(["mutate", line], session=sid)
    assert resp.exit_code == 0, resp.stderr


def _serve_status() -> dict:
    from memnet_mcp.server import serve_status

    return json.loads(asyncio.run(serve_status()))


def _assert_clean(blob: str, *secrets: str) -> None:
    assert "mn_" not in blob
    assert SECRET_TEXT not in blob
    for s in secrets:
        assert s not in blob


def test_in_process_verbs_counted(tally, tmp_path):
    sid = _open()
    _mutate(sid)
    assert (
        run_memnet(
            ["query", "pin-map", "--kind", "CST", "--depth", "0", "--max-rows", "5"], session=sid
        ).exit_code
        == 0
    )
    assert run_memnet(["query", "pin-map", "--cue", "CST_A"], session=sid).exit_code == 0
    snap = str(tmp_path / "s.snap")
    assert run_memnet(["session", "save", "--file", snap], session=sid).exit_code == 0
    assert run_memnet(["session", "close", sid]).exit_code == 0
    loaded = run_memnet(["session", "load", "--file", snap])
    assert loaded.exit_code == 0, loaded.stderr
    v = verb_usage.snapshot()
    assert v["since"] == "process_start"
    ops = v["ops"]
    for op in ("session open", "mutate", "session save"):
        assert ops[op]["n"] == 1, op
        assert ops[op]["errors"] == 0, op
    assert ops["query pin-map"]["n"] == 2 and ops["query pin-map"]["errors"] == 0
    assert ops["session load"]["n"] == 1
    for op in ("mutate", "query pin-map", "session save", "session load"):
        assert isinstance(ops[op]["rows_touched"], int) and ops[op]["rows_touched"] >= 1, op
    assert v["n"] == sum(r["n"] for r in ops.values())
    assert v["errors"] == 0
    assert v["rows_touched"] == sum(r["rows_touched"] or 0 for r in ops.values())
    _assert_clean(json.dumps(v), sid, snap)


def test_error_outcome_counts_errors(tally):
    resp = run_memnet(["query", "pin-map", "--cue", "CST_A"], session=FAKE_SID)
    assert resp.exit_code != 0
    rec = verb_usage.snapshot()["ops"]["query pin-map"]
    assert rec["n"] == 1 and rec["errors"] == 1
    assert rec["rows_touched"] is None  # failed before any row was read: unmeasured, not 0
    assert verb_usage.snapshot()["errors"] == 1


def test_unknown_op_counts_as_other(tally):
    resp = run_memnet([SECRET_TEXT])
    assert resp.exit_code != 0
    v = verb_usage.snapshot()
    assert v["ops"]["other"]["n"] == 1 and v["ops"]["other"]["errors"] == 1
    _assert_clean(json.dumps(v))


def test_histogram_buckets(tally):
    for ms in (0.2, 1.0, 1.01, 5000.0, 5000.5, 12000.0):
        verb_usage.record("mutate", "ok", ms, None)
    rec = verb_usage.snapshot()["ops"]["mutate"]
    assert list(rec["server_ms_buckets"]) == BUCKETS
    b = rec["server_ms_buckets"]
    assert b["le_1"] == 2 and b["le_5"] == 1 and b["le_5000"] == 1 and b["gt_5000"] == 2
    assert sum(b.values()) == rec["n"] == 6
    assert set(rec) == {"n", "errors", "rows_touched", "server_ms_buckets"}


def test_reset_empties_counts(tally):
    _open()
    assert verb_usage.snapshot()["n"] == 1
    verb_usage.reset()
    assert verb_usage.snapshot() == {
        "since": "process_start",
        "n": 0,
        "errors": 0,
        "rows_touched": None,
        "ops": {},
    }


def test_in_process_mcp_counts_same_tally(tally):
    from memnet_mcp import server as mcp_server

    opened = json.loads(asyncio.run(mcp_server.session_open(map_lines=[MAP])))
    sid = opened["session_id"]
    _mutate(sid)
    asyncio.run(mcp_server.pin_map(cue="CST_A", session=sid))
    status = _serve_status()
    assert status["running"] is False
    ops = status["verbs"]["ops"]
    assert ops["session open"]["n"] == 1
    assert ops["query pin-map"]["n"] == 1
    assert ops["query pin-map"]["rows_touched"] >= 1
    assert status["verbs"] == verb_usage.snapshot()


def test_serve_status_verbs_in_process_no_leak(tally):
    sid = _open()
    _mutate(sid)
    run_memnet(["query", "pin-map", "--cue", "CST_A"], session=sid)
    status = _serve_status()
    assert status["verbs"]["n"] >= 3
    _assert_clean(json.dumps(status["verbs"]), sid)
    assert "session_rows" not in status["verbs"]


# ----- TCP serve in its own process: the serve counts, the MCP client does not -----


@pytest.fixture
def serve_proc(tally, monkeypatch, tmp_path):
    port = _free_port()
    sandbox = tmp_path / "sandbox"
    sandbox.mkdir()
    env = os.environ.copy()
    for key in (
        "MEMNET_TEST_INLINE",
        "MEMNET_SERVE_INTERNAL",
        "MEMNET_SESSION",
        "MEMNET_REQUEST_LOG",
        "MEMNET_EXPIRE_SNAPSHOT_DIR",
        "MEMNET_IMPORT_GUARD_API_KEY",
        "MEMNET_MCP_TRANSPORT",
    ):
        env.pop(key, None)
    env.update(
        {
            "HOME": str(sandbox),
            "XDG_RUNTIME_DIR": str(sandbox),
            "MEMNET_STATE_DIR": str(sandbox / "state"),
            "MEMNET_SNAPSHOT_DIR": str(sandbox / "snap"),
            "MEMNET_SERVE_HOST": "127.0.0.1",
            "MEMNET_SERVE_PORT": str(port),
            "MEMNET_ADMIN_TOKEN": "test-admin-token",
        }
    )
    log_path = tmp_path / "serve.log"
    with log_path.open("w", encoding="utf-8") as log:
        proc = subprocess.Popen(
            [sys.executable, "-m", "memnet", "serve", "--host", "127.0.0.1", "--port", str(port)],
            env=env,
            cwd=str(ROOT),
            stdout=log,
            stderr=subprocess.STDOUT,
        )
    try:
        deadline = time.time() + 20
        while not probe(host="127.0.0.1", port=port):
            if proc.poll() is not None or time.time() > deadline:
                raise AssertionError(log_path.read_text(encoding="utf-8"))
            time.sleep(0.05)
        monkeypatch.setenv("MEMNET_SERVE_PORT", str(port))
        monkeypatch.setenv("MEMNET_MCP_TRANSPORT", "tcp")
        monkeypatch.delenv("MEMNET_TEST_INLINE", raising=False)
        yield port
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)


def _serve_verbs(port: int) -> dict:
    env = send_command(["session", "verb-usage"], host="127.0.0.1", port=port)
    assert env["exit_code"] == 0, env["stderr"]
    return json.loads(env["stdout"])


def test_tcp_serve_counts_once_on_serve(serve_proc):
    port = serve_proc
    sid = _open()  # MCP client, tcp transport
    _mutate(sid)
    v = _serve_verbs(port)  # another connection
    assert v["ops"]["session open"]["n"] == 1
    assert v["ops"]["mutate"]["n"] == 1  # once: not twice on the serve
    assert v["ops"]["mutate"]["rows_touched"] >= 1
    assert "session verb-usage" not in v["ops"]  # the peek counts after its own reply
    assert verb_usage.snapshot()["ops"] == {}  # the MCP client process counted nothing
    _assert_clean(json.dumps(v), sid)
    env = send_command(
        [], admin_usage=True, admin_token="test-admin-token", host="127.0.0.1", port=port
    )
    assert env["exit_code"] == 0, env["stderr"]
    report = json.loads(env["stdout"])
    assert report["verbs"]["ops"]["mutate"]["n"] == 1
    assert report["verbs"]["ops"]["session verb-usage"]["n"] == 1


def test_serve_status_reads_serve_totals_when_up(serve_proc):
    sid = _open()
    _mutate(sid)
    _mutate(sid, "CST_B")
    status = _serve_status()
    assert status["running"] is True
    assert status["verbs"]["ops"]["mutate"]["n"] == 2
    assert "mutate" not in verb_usage.snapshot()["ops"]
    _assert_clean(json.dumps(status["verbs"]), sid)


# ----- admin report -----


def test_admin_report_has_verbs_and_still_refuses(tally, monkeypatch):
    from memnet.admin_usage import usage_report_envelope

    sid = _open()
    _mutate(sid)
    monkeypatch.delenv("MEMNET_ADMIN_TOKEN", raising=False)
    env = usage_report_envelope("any")
    assert env["exit_code"] == 2 and env["stdout"] == ""
    assert "admin_unconfigured" in env["stderr"]
    monkeypatch.setenv("MEMNET_ADMIN_TOKEN", "test-admin-token")
    env = usage_report_envelope("wrong")
    assert env["exit_code"] == 2 and env["stdout"] == ""
    assert "admin_denied" in env["stderr"]
    resp = run_memnet(["admin", "usage-report", "--token", "test-admin-token"])
    assert resp.exit_code == 0, resp.stderr
    report = json.loads(resp.stdout)
    verbs = report["verbs"]
    assert verbs["ops"]["mutate"]["n"] == 1
    assert verbs["ops"]["session open"]["n"] == 1
    assert list(verbs["ops"]["mutate"]["server_ms_buckets"]) == BUCKETS
    _assert_clean(json.dumps(verbs), sid)


def test_run_argv_inside_a_serve_trace_counts_once(tally):
    """Spec rule 2: under an open request trace, only request_log.finish counts."""
    from memnet import request_log
    from memnet.in_process_engine import run_argv

    trace = request_log.begin(1)
    trace.op = "version"
    run_argv(["version"])
    request_log.finish(trace)
    assert verb_usage.snapshot()["ops"]["version"]["n"] == 1
    assert verb_usage.snapshot()["n"] == 1
