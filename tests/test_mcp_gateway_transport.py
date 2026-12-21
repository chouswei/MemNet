"""Plain MCP through the front desk: MEMNET_MCP_TRANSPORT=gateway (MN-REQ-06.22, MN-VER-06-S26).

A real ProductGateway in-process in front of a real ``memnet serve``; plain-MCP tools
are driven through the new client transport.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

from memnet import __version__
from memnet.serve import probe
from memnet_mcp import server
from memnet_mcp.client import run_memnet
from memnet_mcp.product_gateway import ProductGateway

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "parts" / "common" / "memnet" / "memnet" / "examples" / "schema.example.txt"
PLAIN = "plain-secret"
OTHER = "other-secret"


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.fixture
def desk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    port = _free_port()
    env = os.environ.copy()
    for key in ("MEMNET_TEST_INLINE", "MEMNET_SESSION", "MEMNET_GATEWAY_CONFIG"):
        env.pop(key, None)
    log = (tmp_path / "serve.log").open("w", encoding="utf-8")
    gw = None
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
            assert proc.poll() is None and time.time() < deadline, "serve did not start"
            time.sleep(0.05)

        def product(secret: str) -> dict:
            return {
                "backends": ["a"],
                "houses": {},
                "pinned_version": __version__,
                "credentials": [{"id": "c", "sha256": _sha(secret), "revoked": False}],
            }

        cfg = tmp_path / "gw.json"
        cfg.write_text(
            json.dumps(
                {
                    "bind": "127.0.0.1",
                    "port": 0,
                    "path": "/gateway",
                    "state_path": str(tmp_path / "owners.json"),
                    "version_cache_s": 0,
                    "backend_timeout_s": 10,
                    "backends": {"a": {"host": "127.0.0.1", "port": port}},
                    "products": {"plain-mcp": product(PLAIN), "other": product(OTHER)},
                }
            ),
            encoding="utf-8",
        )
        gw = ProductGateway.load(str(cfg))
        gw.start()
        monkeypatch.setenv("MEMNET_MCP_TRANSPORT", "gateway")
        monkeypatch.setenv("MEMNET_GATEWAY_URL", f"http://127.0.0.1:{gw.bound_port}/gateway")
        monkeypatch.setenv("MEMNET_GATEWAY_TOKEN", PLAIN)
        monkeypatch.delenv("MEMNET_SESSION", raising=False)
        desk_state = (gw, monkeypatch)
        yield desk_state
    finally:
        if gw is not None:
            gw.stop()
        proc.terminate()
        proc.wait(timeout=5)
        log.close()


def _open() -> str:
    resp = run_memnet(["session", "open", "--map-file", str(SCHEMA)])
    assert resp.exit_code == 0, resp.stderr
    assert resp.session_id
    return resp.session_id


def test_list_read_write_through_gateway(desk) -> None:
    gw, _ = desk
    sid = _open()
    listed = json.loads(asyncio.run(server.session_list()))
    assert listed["exit_code"] == 0 and sid in listed["stdout"]
    assert PLAIN not in json.dumps(listed)

    gql = "CREATE (:TSK {id: 'TSK_mcp', goal: 'via desk', status: 'open'})"
    written = json.loads(asyncio.run(server.mutate([gql], session=sid)))
    assert written["exit_code"] == 0, written

    read = json.loads(asyncio.run(server.read_list(tag="TSK", session=sid)))
    assert read["exit_code"] == 0 and "TSK_mcp" in read["stdout"]
    assert gw.counts_public()["products"]["plain-mcp"]["requests"] >= 4


def test_session_less_verb_is_refused_clearly(desk) -> None:
    out = json.loads(asyncio.run(server.housekeep_stats()))
    assert out["exit_code"] != 0
    assert "gateway_bad_request|session required" in out["stderr"]


def test_foreign_session_is_rejected(desk) -> None:
    sid = _open()
    desk[1].setenv("MEMNET_GATEWAY_TOKEN", OTHER)
    out = json.loads(asyncio.run(server.read_list(session=sid)))
    assert out["exit_code"] != 0
    assert "gateway_forbidden_session" in out["stderr"]


def test_missing_config_and_unreachable_gateway_fail_clearly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MEMNET_MCP_TRANSPORT", "gateway")
    monkeypatch.delenv("MEMNET_GATEWAY_URL", raising=False)
    monkeypatch.delenv("MEMNET_GATEWAY_TOKEN", raising=False)
    assert "gateway_unconfigured" in run_memnet(["version"]).stderr
    monkeypatch.setenv("MEMNET_GATEWAY_URL", f"http://127.0.0.1:{_free_port()}/gateway")
    monkeypatch.setenv("MEMNET_GATEWAY_TOKEN", "x")
    resp = run_memnet(["version"])
    assert resp.exit_code != 0 and "gateway_unreachable" in resp.stderr
    assert PLAIN not in resp.to_json()


def _forbid_direct_serve(monkeypatch: pytest.MonkeyPatch) -> None:
    """serve_status on the gateway transport must not touch a serve itself (#383)."""

    def boom(*_a, **_k):
        raise AssertionError("serve_status contacted a serve directly")

    monkeypatch.setattr(server, "probe", boom)
    monkeypatch.setattr(server, "send_command", boom)
    monkeypatch.setattr(server, "serve_host", boom)
    monkeypatch.setattr(server, "serve_port", boom)


def test_serve_status_goes_through_gateway(desk) -> None:
    gw, monkeypatch = desk
    _forbid_direct_serve(monkeypatch)
    # A dead direct target: the old code would report running false from here.
    monkeypatch.setenv("MEMNET_SERVE_HOST", "127.0.0.1")
    monkeypatch.setenv("MEMNET_SERVE_PORT", str(_free_port()))
    before = gw.counts_public()["products"]["plain-mcp"]["requests"]
    out = json.loads(asyncio.run(server.serve_status()))
    assert out["transport"] == "gateway"
    assert out["running"] is True
    assert out["verbs"] is None and out["host"] is None and out["port"] is None
    assert "save_on_expire" in out
    # #391: the desk asked its one backend and named it.
    assert [b["backend"] for b in out["backends"]] == ["a"]
    assert out["backends"][0]["running"] is True
    assert gw.counts_public()["products"]["plain-mcp"]["requests"] == before + 1
    assert PLAIN not in json.dumps(out)


def test_serve_status_gateway_down_reports_not_running(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _forbid_direct_serve(monkeypatch)
    monkeypatch.setenv("MEMNET_MCP_TRANSPORT", "gateway")
    monkeypatch.setenv("MEMNET_GATEWAY_URL", f"http://127.0.0.1:{_free_port()}/gateway")
    monkeypatch.setenv("MEMNET_GATEWAY_TOKEN", "x")
    out = json.loads(asyncio.run(server.serve_status()))
    assert out["running"] is False
    assert "gateway_unreachable" in out["error"]
    monkeypatch.delenv("MEMNET_GATEWAY_URL")
    out = json.loads(asyncio.run(server.serve_status()))
    assert out["running"] is False and "gateway_unconfigured" in out["error"]


def test_serve_status_gateway_never_contacts_serve_directly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _forbid_direct_serve(monkeypatch)
    monkeypatch.setenv("MEMNET_MCP_TRANSPORT", "gateway")
    monkeypatch.delenv("MEMNET_GATEWAY_URL", raising=False)
    monkeypatch.delenv("MEMNET_GATEWAY_TOKEN", raising=False)
    out = json.loads(asyncio.run(server.serve_status()))
    assert out["transport"] == "gateway" and out["running"] is False


def test_serve_status_non_gateway_unchanged(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MEMNET_MCP_TRANSPORT", "inprocess")
    out = json.loads(asyncio.run(server.serve_status()))
    assert "transport" not in out and out["host"] is not None


def test_pin_map_filters_through_gateway(desk) -> None:
    """#436, #437: relations and dir pass through the front desk unchanged."""
    sid = _open()
    stmts = [
        "CREATE (:TSK {id: 'T_a', goal: 'a', status: 'open'})",
        "CREATE (:TSK {id: 'T_b', goal: 'b', status: 'open'})",
        "CREATE (:TSK {id: 'T_c', goal: 'c', status: 'open'})",
        "MATCH (a {id: 'T_a'}), (b {id: 'T_b'}) CREATE (a)-[:links]->(b)",
        "MATCH (a {id: 'T_c'}), (b {id: 'T_a'}) CREATE (a)-[:links]->(b)",
    ]
    for gql in stmts:
        written = json.loads(asyncio.run(server.mutate([gql], session=sid)))
        assert written["exit_code"] == 0, written
    out = json.loads(
        asyncio.run(server.pin_map(cue="T_a", depth=1, relations=["links"], dir="out", session=sid))
    )
    assert out["exit_code"] == 0, out
    assert "goal: 'b'" in out["stdout"] and "goal: 'c'" not in out["stdout"]
    bad = json.loads(asyncio.run(server.pin_map(cue="T_a", dir="up", session=sid)))
    assert any("invalid_direction" in e for e in bad["errors"])
