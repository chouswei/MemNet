"""Plain-MCP gateway client honours HTTP_PROXY, HTTPS_PROXY and NO_PROXY (#398).

Before #394 the client posted with urllib, which applies the proxy variables; #394
moved to http.client, which does not. MN-REQ-06.22 (2) now says the client follows
urllib's rule, so a caller that reaches the front desk only through a proxy still can.
"""

from __future__ import annotations

import base64
import json
import socket
import socketserver
import threading
from collections.abc import Iterator

import pytest

from memnet_mcp import client

TOKEN = "proxy-secret"
ENVELOPE = {"exit_code": 0, "stdout": "@OK: via\n", "stderr": ""}
_PROXY_VARS = (
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "NO_PROXY",
    "ALL_PROXY",
    "http_proxy",
    "https_proxy",
    "no_proxy",
    "all_proxy",
    "REQUEST_METHOD",
)


class _Recorder(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, reply_connect: bytes | None = None) -> None:
        super().__init__(("127.0.0.1", 0), _Handler)
        self.seen: list[tuple[str, dict[str, str], bytes]] = []
        self.reply_connect = reply_connect

    @property
    def port(self) -> int:
        return self.server_address[1]


class _Handler(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        line = self.rfile.readline().decode("latin-1").rstrip("\r\n")
        headers: dict[str, str] = {}
        while True:
            h = self.rfile.readline().decode("latin-1").rstrip("\r\n")
            if not h:
                break
            k, _, v = h.partition(":")
            headers[k.strip().lower()] = v.strip()
        body = self.rfile.read(int(headers.get("content-length", "0") or 0))
        server: _Recorder = self.server  # type: ignore[assignment]
        server.seen.append((line, headers, body))
        if line.startswith("CONNECT "):
            self.wfile.write(server.reply_connect or b"HTTP/1.1 403 Forbidden\r\n\r\n")
            return
        data = json.dumps(ENVELOPE).encode()
        self.wfile.write(
            b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
            + f"Content-Length: {len(data)}\r\nConnection: close\r\n\r\n".encode()
            + data
        )


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch) -> Iterator[pytest.MonkeyPatch]:
    for name in _PROXY_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("MEMNET_GATEWAY_TOKEN", TOKEN)
    client._gateway_conns.conns = {}
    yield monkeypatch
    for conn in (getattr(client._gateway_conns, "conns", None) or {}).values():
        conn.close()
    client._gateway_conns.conns = {}


@pytest.fixture
def recorder() -> Iterator[_Recorder]:
    srv = _Recorder()
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield srv
    srv.shutdown()
    srv.server_close()


def _basic(user_pass: str) -> str:
    return "Basic " + base64.b64encode(user_pass.encode()).decode()


def test_http_gateway_goes_through_http_proxy_with_absolute_url(env, recorder):
    # The gateway host does not resolve: only the proxy can have answered.
    env.setenv("MEMNET_GATEWAY_URL", "http://gw.example.invalid:18770/gateway")
    env.setenv("HTTP_PROXY", f"http://us%40r:p%3Ass@127.0.0.1:{recorder.port}")
    reply = client._gateway_call(["version"], None)
    assert reply == ENVELOPE
    line, headers, body = recorder.seen[0]
    assert line == "POST http://gw.example.invalid:18770/gateway HTTP/1.1"
    assert headers["host"] == "gw.example.invalid:18770"
    assert headers["authorization"] == f"Bearer {TOKEN}"
    assert headers["proxy-authorization"] == _basic("us@r:p:ss")
    assert json.loads(body) == {"args": ["version"], "stdin": None}


def test_lowercase_http_proxy_is_honoured(env, recorder):
    env.setenv("MEMNET_GATEWAY_URL", "http://gw.example.invalid/gateway")
    env.setenv("http_proxy", f"127.0.0.1:{recorder.port}")
    assert client._gateway_call(["version"], None) == ENVELOPE
    line, headers, _ = recorder.seen[0]
    assert line == "POST http://gw.example.invalid/gateway HTTP/1.1"
    assert "proxy-authorization" not in headers


def test_no_proxy_host_is_reached_directly(env, recorder):
    gateway = _Recorder()
    t = threading.Thread(target=gateway.serve_forever, daemon=True)
    t.start()
    try:
        env.setenv("MEMNET_GATEWAY_URL", f"http://127.0.0.1:{gateway.port}/gateway")
        env.setenv("HTTP_PROXY", f"http://127.0.0.1:{recorder.port}")
        env.setenv("NO_PROXY", "localhost,127.0.0.1")
        assert client._gateway_call(["version"], None) == ENVELOPE
        assert recorder.seen == []
        line, headers, _ = gateway.seen[0]
        assert line == "POST /gateway HTTP/1.1"
        assert "proxy-authorization" not in headers
    finally:
        gateway.shutdown()
        gateway.server_close()


def test_https_gateway_is_tunnelled_through_https_proxy(env, recorder):
    env.setenv("MEMNET_GATEWAY_URL", "https://gw.example.invalid:8443/gateway")
    env.setenv("HTTPS_PROXY", f"http://agent:pw@127.0.0.1:{recorder.port}")
    reply = client._gateway_call(["version"], None)
    # The test proxy refuses the tunnel: the call fails closed, never direct.
    assert reply["exit_code"] == 2 and "gateway_unreachable" in reply["stderr"]
    line, headers, body = recorder.seen[0]
    assert line.startswith("CONNECT gw.example.invalid:8443 HTTP/1.")
    assert headers["proxy-authorization"] == _basic("agent:pw")
    assert body == b""
    assert all("Bearer" not in h for h in headers.values())


def test_http_proxy_does_not_apply_to_an_https_gateway(env, recorder):
    env.setenv("MEMNET_GATEWAY_URL", "https://gw.example.invalid:8443/gateway")
    env.setenv("HTTP_PROXY", f"http://127.0.0.1:{recorder.port}")
    assert client._gateway_proxy("https", "gw.example.invalid", 8443) is None
    assert client._gateway_proxy("http", "gw.example.invalid", 8443) is not None


def test_no_proxy_set_connects_directly(env):
    assert client._gateway_proxy("http", "gw.example.invalid", None) is None
    assert client._gateway_proxy("https", "gw.example.invalid", 443) is None


def test_changed_proxy_opens_a_new_connection(env, recorder):
    second = _Recorder()
    t = threading.Thread(target=second.serve_forever, daemon=True)
    t.start()
    try:
        env.setenv("MEMNET_GATEWAY_URL", "http://gw.example.invalid/gateway")
        env.setenv("HTTP_PROXY", f"http://127.0.0.1:{recorder.port}")
        assert client._gateway_call(["version"], None) == ENVELOPE
        env.setenv("HTTP_PROXY", f"http://127.0.0.1:{second.port}")
        assert client._gateway_call(["version"], None) == ENVELOPE
        assert len(recorder.seen) == 1 and len(second.seen) == 1
    finally:
        second.shutdown()
        second.server_close()


def test_proxy_that_refuses_connections_fails_closed(env):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        dead = s.getsockname()[1]
    env.setenv("MEMNET_GATEWAY_URL", "http://gw.example.invalid/gateway")
    env.setenv("HTTP_PROXY", f"http://127.0.0.1:{dead}")
    reply = client._gateway_call(["version"], None)
    assert reply["exit_code"] == 2 and "gateway_unreachable" in reply["stderr"]
