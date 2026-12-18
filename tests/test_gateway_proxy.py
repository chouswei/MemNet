"""Plain-MCP gateway client honours HTTP_PROXY, HTTPS_PROXY and NO_PROXY (#398).

Before #394 the client posted with urllib, which applies the proxy variables; #394
moved to http.client, which does not. MN-REQ-06.22 (2) now says the client follows
urllib's rule, so a caller that reaches the front desk only through a proxy still can.
"""

from __future__ import annotations

import base64
import json
import shutil
import socket
import socketserver
import ssl
import subprocess
import threading
from collections.abc import Iterator
from pathlib import Path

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
    """A test proxy or gateway that records each request and answers ENVELOPE.

    ``tunnel_to`` makes it a tunnelling proxy: CONNECT is answered 200 and the bytes
    are piped to that local port. ``keep_alive`` keeps the connection open between
    requests. ``tls`` makes it an HTTPS gateway.
    """

    allow_reuse_address = True
    daemon_threads = True

    def __init__(
        self,
        *,
        tunnel_to: int | None = None,
        keep_alive: bool = False,
        tls: ssl.SSLContext | None = None,
    ) -> None:
        super().__init__(("127.0.0.1", 0), _Handler)
        self.seen: list[tuple[str, dict[str, str], bytes]] = []
        self.tunnel_to = tunnel_to
        self.keep_alive = keep_alive
        self.tls = tls

    def get_request(self):  # type: ignore[override]
        sock, addr = super().get_request()
        if self.tls is not None:
            sock = self.tls.wrap_socket(sock, server_side=True)
        return sock, addr

    @property
    def port(self) -> int:
        return self.server_address[1]


def _pipe(src: socket.socket, dst: socket.socket) -> None:
    try:
        while chunk := src.recv(65536):
            dst.sendall(chunk)
    except OSError:
        pass
    finally:
        try:
            dst.shutdown(socket.SHUT_WR)
        except OSError:
            pass


class _Handler(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        server: _Recorder = self.server  # type: ignore[assignment]
        while True:
            line = self.rfile.readline().decode("latin-1").rstrip("\r\n")
            if not line:
                return
            headers: dict[str, str] = {}
            while True:
                h = self.rfile.readline().decode("latin-1").rstrip("\r\n")
                if not h:
                    break
                k, _, v = h.partition(":")
                headers[k.strip().lower()] = v.strip()
            body = self.rfile.read(int(headers.get("content-length", "0") or 0))
            server.seen.append((line, headers, body))
            if line.startswith("CONNECT "):
                if server.tunnel_to is None:
                    self.wfile.write(b"HTTP/1.1 403 Forbidden\r\n\r\n")
                    return
                upstream = socket.create_connection(("127.0.0.1", server.tunnel_to))
                self.wfile.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
                self.wfile.flush()
                back = threading.Thread(target=_pipe, args=(upstream, self.connection))
                back.start()
                _pipe(self.connection, upstream)
                back.join(5)
                upstream.close()
                return
            data = json.dumps(ENVELOPE).encode()
            close = b"" if server.keep_alive else b"Connection: close\r\n"
            self.wfile.write(
                b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
                + f"Content-Length: {len(data)}\r\n".encode()
                + close
                + b"\r\n"
                + data
            )
            self.wfile.flush()
            if not server.keep_alive:
                return


def _serve(srv: _Recorder) -> _Recorder:
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def _stop(*servers: _Recorder) -> None:
    for srv in servers:
        srv.shutdown()
        srv.server_close()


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
    srv = _serve(_Recorder())
    yield srv
    _stop(srv)


@pytest.fixture
def gateway() -> Iterator[_Recorder]:
    """A plain-HTTP gateway the test can reach directly, so a direct call would succeed."""
    srv = _serve(_Recorder())
    yield srv
    _stop(srv)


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


def test_no_proxy_host_is_reached_directly(env, recorder, gateway):
    env.setenv("MEMNET_GATEWAY_URL", f"http://127.0.0.1:{gateway.port}/gateway")
    env.setenv("HTTP_PROXY", f"http://127.0.0.1:{recorder.port}")
    # Control: without NO_PROXY the reachable gateway is still asked through the proxy.
    assert client._gateway_call(["version"], None) == ENVELOPE
    assert len(recorder.seen) == 1 and gateway.seen == []
    env.setenv("NO_PROXY", "localhost,127.0.0.1")
    assert client._gateway_call(["version"], None) == ENVELOPE
    assert len(recorder.seen) == 1
    line, headers, _ = gateway.seen[0]
    assert line == "POST /gateway HTTP/1.1"
    assert "proxy-authorization" not in headers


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
    second = _serve(_Recorder())
    try:
        env.setenv("MEMNET_GATEWAY_URL", "http://gw.example.invalid/gateway")
        env.setenv("HTTP_PROXY", f"http://127.0.0.1:{recorder.port}")
        assert client._gateway_call(["version"], None) == ENVELOPE
        env.setenv("HTTP_PROXY", f"http://127.0.0.1:{second.port}")
        assert client._gateway_call(["version"], None) == ENVELOPE
        assert len(recorder.seen) == 1 and len(second.seen) == 1
    finally:
        _stop(second)


def test_changed_proxy_closes_the_old_connection(env):
    """#407: the connection kept under the old proxy is closed, not left in the cache."""
    first = _serve(_Recorder(keep_alive=True))
    second = _serve(_Recorder(keep_alive=True))
    try:
        env.setenv("MEMNET_GATEWAY_URL", "http://gw.example.invalid/gateway")
        env.setenv("HTTP_PROXY", f"http://127.0.0.1:{first.port}")
        assert client._gateway_call(["version"], None) == ENVELOPE
        (old,) = client._gateway_conns.conns.values()
        assert old.sock is not None
        env.setenv("HTTP_PROXY", f"http://127.0.0.1:{second.port}")
        assert client._gateway_call(["version"], None) == ENVELOPE
        assert old.sock is None
        assert len(client._gateway_conns.conns) == 1
        assert len(first.seen) == 1 and len(second.seen) == 1
    finally:
        _stop(first, second)


def test_proxy_that_refuses_connections_fails_closed(env, gateway):
    # The gateway answers directly, so only a fail-closed client gets an error here.
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        dead = s.getsockname()[1]
    env.setenv("MEMNET_GATEWAY_URL", f"http://127.0.0.1:{gateway.port}/gateway")
    env.setenv("HTTP_PROXY", f"http://127.0.0.1:{dead}")
    reply = client._gateway_call(["version"], None)
    assert reply["exit_code"] == 2 and "gateway_unreachable" in reply["stderr"]
    assert gateway.seen == []


@pytest.mark.parametrize("proxy", ["socks5://us:secret@127.0.0.1:1080", "socks5h://127.0.0.1"])
def test_unsupported_proxy_scheme_fails_closed(env, gateway, proxy):
    """#407: a socks proxy is never skipped for a direct connection."""
    env.setenv("MEMNET_GATEWAY_URL", f"http://127.0.0.1:{gateway.port}/gateway")
    env.setenv("HTTP_PROXY", proxy)
    reply = client._gateway_call(["version"], None)
    assert reply["exit_code"] == 2
    assert "gateway_unreachable" in reply["stderr"]
    assert "HTTP_PROXY scheme socks5" in reply["stderr"]
    assert "secret" not in reply["stderr"]
    assert gateway.seen == []
    env.setenv("HTTPS_PROXY", proxy)
    with pytest.raises(client._UnusableProxy, match="HTTPS_PROXY scheme socks5"):
        client._gateway_proxy("https", "gw.example.invalid", 443)


@pytest.mark.parametrize("proxy", ["http://127.0.0.1:notaport", "http://:3128"])
def test_unparsable_proxy_url_fails_closed(env, gateway, proxy):
    """#407: a proxy URL with a bad port or no host fails closed, never direct."""
    env.setenv("MEMNET_GATEWAY_URL", f"http://127.0.0.1:{gateway.port}/gateway")
    env.setenv("HTTP_PROXY", proxy)
    reply = client._gateway_call(["version"], None)
    assert reply["exit_code"] == 2 and "gateway_unreachable|HTTP_PROXY" in reply["stderr"]
    assert gateway.seen == []


@pytest.mark.parametrize("name", ["ALL_PROXY", "all_proxy"])
def test_all_proxy_is_not_read(env, recorder, gateway, name):
    """#407: as in urllib, only the gateway scheme's own variable applies."""
    env.setenv("MEMNET_GATEWAY_URL", f"http://127.0.0.1:{gateway.port}/gateway")
    env.setenv(name, f"http://127.0.0.1:{recorder.port}")
    assert client._gateway_call(["version"], None) == ENVELOPE
    assert recorder.seen == [] and len(gateway.seen) == 1
    env.setenv(name, "socks5://127.0.0.1:1080")
    assert client._gateway_call(["version"], None) == ENVELOPE
    assert len(gateway.seen) == 2


@pytest.fixture
def tls_cert(tmp_path: Path) -> Path:
    """A throwaway self-signed certificate for gw.example.invalid (key beside it)."""
    openssl = shutil.which("openssl")
    if openssl is None:
        pytest.skip("openssl is needed to make a test certificate")
    cert, key = tmp_path / "gw.pem", tmp_path / "gw.key"
    subprocess.run(
        [
            openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes",
            "-keyout", str(key), "-out", str(cert), "-days", "2",
            "-subj", "/CN=gw.example.invalid",
            "-addext", "subjectAltName=DNS:gw.example.invalid",
        ],
        check=True,
        capture_output=True,
    )  # fmt: skip
    return cert


def test_https_gateway_call_completes_through_a_tunnel(env, tls_cert):
    """#407: CONNECT succeeds, then TLS to the gateway runs inside the tunnel."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(tls_cert, tls_cert.with_suffix(".key"))
    gw = _serve(_Recorder(tls=ctx))
    proxy = _serve(_Recorder(tunnel_to=gw.port))
    try:
        env.setenv("SSL_CERT_FILE", str(tls_cert))
        env.setenv("MEMNET_GATEWAY_URL", "https://gw.example.invalid:8443/gateway")
        env.setenv("HTTPS_PROXY", f"http://agent:pw@127.0.0.1:{proxy.port}")
        assert client._gateway_call(["version"], None) == ENVELOPE
        (line, headers, _), *_ = proxy.seen
        assert line.startswith("CONNECT gw.example.invalid:8443 HTTP/1.")
        assert headers["proxy-authorization"] == _basic("agent:pw")
        assert all("Bearer" not in h for h in headers.values())
        line, headers, body = gw.seen[0]
        assert line == "POST /gateway HTTP/1.1"
        assert headers["authorization"] == f"Bearer {TOKEN}"
        assert "proxy-authorization" not in headers
        assert json.loads(body) == {"args": ["version"], "stdin": None}
    finally:
        _stop(proxy, gw)
