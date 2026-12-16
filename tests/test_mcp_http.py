"""Tests for memnet-mcp streamable-http (bind gate, bearer, loopback smoke)."""

from __future__ import annotations

import hashlib
import json
import socket
import threading
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from memnet_mcp.http_transport import (
    DEFAULT_MCP_HTTP_PORT,
    BearerASGI,
    McpHttpBindError,
    build_streamable_http_app,
    build_transport_security,
    mcp_http_allow_remote,
    mcp_http_host,
    mcp_http_path,
    mcp_http_port,
    mcp_http_token,
    mcp_http_trusted_hosts,
    validate_mcp_http_bind_host,
)


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def test_mcp_http_env_defaults(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("MEMNET_MCP_HTTP_HOST", raising=False)
    monkeypatch.delenv("MEMNET_MCP_HTTP_PORT", raising=False)
    monkeypatch.delenv("MEMNET_MCP_HTTP_PATH", raising=False)
    monkeypatch.delenv("MEMNET_MCP_HTTP_TOKEN", raising=False)
    monkeypatch.delenv("MEMNET_MCP_ALLOW_REMOTE", raising=False)
    monkeypatch.delenv("MEMNET_MCP_HTTP_TRUSTED_HOSTS", raising=False)
    assert mcp_http_host() == "127.0.0.1"
    assert mcp_http_port() == DEFAULT_MCP_HTTP_PORT == 18766
    assert mcp_http_path() == "/mcp"
    assert mcp_http_token() is None
    assert not mcp_http_allow_remote()
    assert mcp_http_trusted_hosts() is None


def test_trusted_hosts_parse(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("MEMNET_MCP_HTTP_TRUSTED_HOSTS", "10.0.0.10, localhost")
    assert mcp_http_trusted_hosts() == ["10.0.0.10", "localhost"]


def test_transport_security_loopback():
    pytest.importorskip("mcp")
    sec = build_transport_security("127.0.0.1")
    assert sec is not None
    assert sec.enable_dns_rebinding_protection
    assert "127.0.0.1:*" in sec.allowed_hosts
    assert "localhost:*" in sec.allowed_hosts


def test_transport_security_lan_ip_adds_bind_host(monkeypatch: pytest.MonkeyPatch):
    pytest.importorskip("mcp")
    monkeypatch.delenv("MEMNET_MCP_HTTP_TRUSTED_HOSTS", raising=False)
    sec = build_transport_security("10.0.0.10")
    assert sec is not None
    assert sec.enable_dns_rebinding_protection
    assert "10.0.0.10:*" in sec.allowed_hosts
    assert "http://10.0.0.10:*" in sec.allowed_origins


def test_transport_security_unspecified_without_allowlist_disables(
    monkeypatch: pytest.MonkeyPatch,
):
    pytest.importorskip("mcp")
    monkeypatch.delenv("MEMNET_MCP_HTTP_TRUSTED_HOSTS", raising=False)
    sec = build_transport_security("0.0.0.0")
    assert sec is not None
    assert not sec.enable_dns_rebinding_protection


def test_transport_security_unspecified_with_allowlist(monkeypatch: pytest.MonkeyPatch):
    pytest.importorskip("mcp")
    monkeypatch.setenv("MEMNET_MCP_HTTP_TRUSTED_HOSTS", "10.0.0.10")
    sec = build_transport_security("0.0.0.0")
    assert sec is not None
    assert sec.enable_dns_rebinding_protection
    assert "10.0.0.10:*" in sec.allowed_hosts
    assert "127.0.0.1:*" in sec.allowed_hosts


def test_transport_security_star_disables(monkeypatch: pytest.MonkeyPatch):
    pytest.importorskip("mcp")
    monkeypatch.setenv("MEMNET_MCP_HTTP_TRUSTED_HOSTS", "*")
    sec = build_transport_security("10.0.0.10")
    assert sec is not None
    assert not sec.enable_dns_rebinding_protection


def test_mcp_http_path_normalises(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("MEMNET_MCP_HTTP_PATH", "mcp")
    assert mcp_http_path() == "/mcp"


def test_remote_bind_refused_without_allow(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("MEMNET_MCP_ALLOW_REMOTE", raising=False)
    with pytest.raises(McpHttpBindError, match="MEMNET_MCP_ALLOW_REMOTE"):
        validate_mcp_http_bind_host("0.0.0.0")
    with pytest.raises(McpHttpBindError):
        validate_mcp_http_bind_host("10.0.0.10")


def test_remote_bind_allowed_with_opt_in(monkeypatch: pytest.MonkeyPatch, capsys):
    monkeypatch.setenv("MEMNET_MCP_ALLOW_REMOTE", "1")
    monkeypatch.delenv("MEMNET_MCP_HTTP_TOKEN", raising=False)
    validate_mcp_http_bind_host("10.0.0.10", token=None)
    err = capsys.readouterr().err
    assert "MEMNET_MCP_ALLOW_REMOTE" in err
    assert "no bearer gate" in err


def test_loopback_bind_ok_without_allow(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("MEMNET_MCP_ALLOW_REMOTE", raising=False)
    validate_mcp_http_bind_host("127.0.0.1")
    validate_mcp_http_bind_host("localhost")


async def _ok_app(scope, receive, send):
    if scope["type"] != "http":
        return
    body = b'{"ok":true}'
    await send(
        {
            "type": "http.response.start",
            "status": 200,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", b"10"),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})


PLAIN = "plain-mcp-secret"
ENDLEAF = "endleaf-secret"
LEGACY = "legacy-env-secret"


def _sha(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _gateway_config(path, *, with_plain: bool = True) -> str:
    products = {
        "endleaf": {
            "backends": ["a"],
            "houses": {},
            "pinned_version": "1.0.0",
            "credentials": [{"id": "e1", "sha256": _sha(ENDLEAF)}],
        }
    }
    if with_plain:
        products["plain-mcp"] = {
            "backends": ["a"],
            "houses": {},
            "pinned_version": "1.0.0",
            "credentials": [{"id": "p1", "sha256": _sha(PLAIN)}],
        }
    data = {
        "state_path": str(path.parent / "state.json"),
        "backends": {"a": {"host": "127.0.0.1", "port": 1}},
        "products": products,
    }
    path.write_text(json.dumps(data), encoding="utf-8")
    return str(path)


def _client(monkeypatch, tmp_path, *, config=True, with_plain=True, legacy=None):
    pytest.importorskip("starlette")
    from mcp.server.fastmcp import FastMCP
    from starlette.testclient import TestClient

    monkeypatch.delenv("MEMNET_MCP_ALLOW_REMOTE", raising=False)
    monkeypatch.delenv("MEMNET_MCP_HTTP_TOKEN", raising=False)
    monkeypatch.delenv("MEMNET_GATEWAY_CONFIG", raising=False)
    if config:
        monkeypatch.setenv(
            "MEMNET_GATEWAY_CONFIG", _gateway_config(tmp_path / "gw.json", with_plain=with_plain)
        )
    if legacy:
        monkeypatch.setenv("MEMNET_MCP_HTTP_TOKEN", legacy)
    app = build_streamable_http_app(FastMCP("auth-test"))
    assert isinstance(app, BearerASGI)
    app.app = _ok_app
    return TestClient(app)


def test_http_auth_no_bearer_401(monkeypatch, tmp_path):
    r = _client(monkeypatch, tmp_path).get("/")
    assert r.status_code == 401
    assert r.json()["error"] == "unauthorized"


def test_http_auth_wrong_token_401(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    assert client.get("/", headers={"Authorization": "Bearer nope"}).status_code == 401
    assert client.get("/", headers={"Authorization": f"Basic {PLAIN}"}).status_code == 401


def test_http_auth_plain_mcp_token_accepted(monkeypatch, tmp_path):
    r = _client(monkeypatch, tmp_path).get("/", headers={"Authorization": f"Bearer {PLAIN}"})
    assert r.status_code == 200
    assert r.json() == {"ok": True}


def test_http_auth_other_product_token_refused(monkeypatch, tmp_path):
    r = _client(monkeypatch, tmp_path).get("/", headers={"Authorization": f"Bearer {ENDLEAF}"})
    assert r.status_code == 401


def test_http_auth_legacy_env_token_warns(monkeypatch, tmp_path, capsys):
    client = _client(monkeypatch, tmp_path, legacy=LEGACY)
    err = capsys.readouterr().err
    assert "DEPRECATED: MEMNET_MCP_HTTP_TOKEN" in err and "products.plain-mcp" in err
    assert client.get("/", headers={"Authorization": f"Bearer {LEGACY}"}).status_code == 200
    assert client.get("/", headers={"Authorization": f"Bearer {PLAIN}"}).status_code == 200
    assert client.get("/", headers={"Authorization": "Bearer nope"}).status_code == 401
    assert client.get("/").status_code == 401


def test_http_auth_legacy_env_token_alone_still_gated(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path, config=False, legacy=LEGACY)
    assert client.get("/").status_code == 401
    assert client.get("/", headers={"Authorization": f"Bearer {LEGACY}"}).status_code == 200


def test_http_auth_gateway_config_without_plain_mcp_refuses_start(monkeypatch, tmp_path):
    with pytest.raises(McpHttpBindError, match="plain-mcp"):
        _client(monkeypatch, tmp_path, with_plain=False)


def test_http_auth_gateway_config_without_plain_mcp_keeps_legacy_gate(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path, with_plain=False, legacy=LEGACY)
    assert client.get("/", headers={"Authorization": f"Bearer {ENDLEAF}"}).status_code == 401
    assert client.get("/", headers={"Authorization": f"Bearer {LEGACY}"}).status_code == 200


mcp_pkg = pytest.importorskip("mcp")


def test_loopback_streamable_http_smoke(monkeypatch: pytest.MonkeyPatch):
    """Start streamable-http on loopback; TCP accept + bearer gate."""
    import uvicorn
    from mcp.server.fastmcp import FastMCP

    monkeypatch.delenv("MEMNET_MCP_ALLOW_REMOTE", raising=False)
    monkeypatch.setenv("MEMNET_MCP_HTTP_TOKEN", "smoke-token")

    port = _free_port()
    path = "/mcp"
    host = "127.0.0.1"
    server_mcp = FastMCP("memnet-http-smoke", host=host, port=port, streamable_http_path=path)

    @server_mcp.tool()
    def ping() -> str:
        return "pong"

    app = build_streamable_http_app(
        server_mcp,
        host=host,
        port=port,
        path=path,
        token="smoke-token",
    )
    config = uvicorn.Config(app, host=host, port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    deadline = time.time() + 8.0
    while time.time() < deadline:
        if server.started:
            break
        time.sleep(0.05)
    else:
        server.should_exit = True
        pytest.fail("uvicorn did not start")

    url = f"http://{host}:{port}{path}"
    try:
        with pytest.raises(HTTPError) as no_auth:
            urlopen(Request(url, method="GET"), timeout=3.0)
        assert no_auth.value.code == 401

        req = Request(url, method="GET", headers={"Authorization": "Bearer smoke-token"})
        try:
            with urlopen(req, timeout=3.0) as resp:
                # MCP may reject bare GET; any non-401 proves the gate passed.
                assert resp.status != 401
        except HTTPError as exc:
            assert exc.code != 401, "bearer should pass the shared-token gate"
    finally:
        server.should_exit = True
        thread.join(timeout=5.0)


def test_cli_remote_bind_exits(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("MEMNET_MCP_ALLOW_REMOTE", raising=False)
    from memnet_mcp.server import main

    with pytest.raises(SystemExit) as exc:
        main(
            [
                "--transport",
                "streamable-http",
                "--host",
                "10.0.0.10",
                "--port",
                "18766",
            ]
        )
    assert exc.value.code == 2


def test_memnet_mcp_is_stateless_json():
    """MN-REQ-06.19 (a): the shipped FastMCP needs no MCP session and answers plain JSON."""
    from memnet_mcp.server import mcp as memnet_mcp

    assert memnet_mcp.settings.stateless_http is True
    assert memnet_mcp.settings.json_response is True


def _start_mcp_http(port: int):
    import os
    import subprocess
    import sys

    env = dict(os.environ)
    for key in ("MEMNET_MCP_HTTP_TOKEN", "MEMNET_MCP_ALLOW_REMOTE", "MEMNET_MCP_TRANSPORT"):
        env.pop(key, None)
    env["MEMNET_TEST_INLINE"] = "1"
    proc = subprocess.Popen(
        [sys.executable, "-m", "memnet_mcp", "--transport", "streamable-http", "--port", str(port)],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    deadline = time.time() + 20.0
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return proc
        except OSError:
            time.sleep(0.05)
    proc.kill()
    pytest.fail("memnet-mcp streamable-http did not start")


def _mcp_post(port: int, body: dict) -> tuple[int, dict, dict]:
    import json

    req = Request(
        f"http://127.0.0.1:{port}/mcp",
        data=json.dumps(body).encode(),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        },
    )
    with urlopen(req, timeout=10.0) as resp:
        return resp.status, dict(resp.headers), json.loads(resp.read().decode())


def test_tools_call_works_after_restart_without_session_header():
    """MN-REQ-06.19 (a): a restart of memnet-mcp-http drops no MCP session.

    First process: initialize, then tools/call. Second process on the same port: a
    tools/call with no Mcp-Session-Id header and no new initialize still works.
    """
    port = _free_port()
    init = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "restart-test", "version": "0"},
        },
    }
    call = {
        "jsonrpc": "2.0",
        "id": 2,
        "method": "tools/call",
        "params": {"name": "session_list", "arguments": {}},
    }
    proc = _start_mcp_http(port)
    try:
        status, headers, body = _mcp_post(port, init)
        assert status == 200 and body["result"]["serverInfo"]["name"] == "memnet"
        assert not any(k.lower() == "mcp-session-id" for k in headers)
        status, _, body = _mcp_post(port, call)
        assert status == 200 and body["result"]["isError"] is False
    finally:
        proc.terminate()
        proc.wait(timeout=10)

    proc = _start_mcp_http(port)
    try:
        status, headers, body = _mcp_post(port, {**call, "id": 3})
        assert status == 200, body
        assert body["id"] == 3
        assert body["result"]["isError"] is False
        assert "sessions|" in body["result"]["content"][0]["text"]
    finally:
        proc.terminate()
        proc.wait(timeout=10)


@pytest.mark.parametrize(
    ("token", "caller"), [(None, "open"), ("t373-bearer", "plain-mcp")], ids=["open", "bearer"]
)
def test_call_tool_logs_door_tool_and_caller_class_without_arguments(tmp_path, token, caller):
    """#373: mcp-http writes one MEMNET_CALL line per CallTool: tool name and caller class only."""
    import os
    import subprocess
    import sys

    port = _free_port()
    env = dict(os.environ)
    for key in ("MEMNET_MCP_HTTP_TOKEN", "MEMNET_MCP_ALLOW_REMOTE", "MEMNET_MCP_TRANSPORT"):
        env.pop(key, None)
    env["MEMNET_TEST_INLINE"] = "1"
    if token:
        env["MEMNET_MCP_HTTP_TOKEN"] = token
    err_path = tmp_path / "mcp.err"
    with err_path.open("w") as err:
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "memnet_mcp",
                "--transport",
                "streamable-http",
                "--port",
                str(port),
            ],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=err,
        )
    marker = "SECRET_ARG_VALUE_373"
    try:
        deadline = time.time() + 20.0
        while time.time() < deadline:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                    break
            except OSError:
                time.sleep(0.05)
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        body = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "session_list", "arguments": {"note": marker}},
        }
        req = Request(
            f"http://127.0.0.1:{port}/mcp", data=json.dumps(body).encode(), headers=headers
        )
        with urlopen(req, timeout=10.0) as resp:
            assert resp.status == 200
    finally:
        proc.terminate()
        proc.wait(timeout=10)
    text = err_path.read_text()
    lines = [ln for ln in text.splitlines() if ln.startswith("MEMNET_CALL")]
    assert lines == [f"MEMNET_CALL door=mcp-http tool=session_list caller={caller}"], text
    assert marker not in text and (token is None or token not in text)
