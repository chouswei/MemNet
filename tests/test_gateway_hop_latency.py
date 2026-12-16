"""Front desk hop latency: TCP_NODELAY on the gateway, kept-alive client (MN-REQ-06.22).

The gateway writes the HTTP headers and the body as two writes. With Nagle on, a client
that keeps its connection alive waited for its own delayed ACK (about 40 ms) on every
call after the first. The plain-MCP gateway client opened a new connection per call; it
now keeps one per thread and never sends a write twice when that connection has gone.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import socket
import statistics
import threading
import time
from pathlib import Path

import pytest

from memnet_mcp import client
from memnet_mcp.product_gateway import ProductGateway

TOKEN = "hop-secret"


def _gateway(tmp_path: Path, port: int = 0) -> ProductGateway:
    cfg = {
        "bind": "127.0.0.1",
        "port": port,
        "path": "/gateway",
        "state_path": str(tmp_path / "owners.json"),
        "version_cache_s": 15,
        "backend_timeout_s": 5,
        "backends": {"a": {"host": "127.0.0.1", "port": 9}},
        "products": {
            "p": {
                "backends": ["a"],
                "houses": {},
                "pinned_version": "0.0.0",
                "credentials": [
                    {
                        "id": "c",
                        "sha256": hashlib.sha256(TOKEN.encode()).hexdigest(),
                        "revoked": False,
                    }
                ],
            }
        },
    }
    path = tmp_path / "gw.json"
    path.write_text(json.dumps(cfg), encoding="utf-8")
    gw = ProductGateway.load(str(path))
    gw.start()
    return gw


def test_gateway_handler_turns_nagle_off(tmp_path: Path) -> None:
    gw = _gateway(tmp_path)
    try:
        handler = gw._httpd.RequestHandlerClass  # type: ignore[union-attr]
        assert handler.disable_nagle_algorithm is True
    finally:
        gw.stop()


def test_kept_alive_calls_do_not_wait_for_delayed_ack(tmp_path: Path) -> None:
    gw = _gateway(tmp_path)
    try:
        conn = http.client.HTTPConnection("127.0.0.1", gw.bound_port, timeout=5)
        body = json.dumps({"args": ["session"]})
        took: list[float] = []
        for _ in range(15):
            start = time.perf_counter()
            # No bearer: answered by the gateway itself, no backend involved.
            conn.request(
                "POST", "/gateway", body=body, headers={"Content-Type": "application/json"}
            )
            resp = conn.getresponse()
            assert resp.status == 401
            resp.read()
            took.append(time.perf_counter() - start)
        conn.close()
        # With Nagle on this was the delayed-ACK floor, about 40 ms per call.
        assert statistics.median(took[1:]) < 0.030, took
    finally:
        gw.stop()


# An unknown session: refused by the gateway itself (no backend call), but counted.
UNKNOWN = ["session", "close", "--session", "mn_unknown"]


def test_stop_closes_kept_alive_connections(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A gateway stopped and started again on the same port answers the next call.

    Without closing kept-alive connections on stop, the old handler thread kept
    answering the client's reused connection with the stopped gateway's state.
    """
    first = _gateway(tmp_path)
    port = first.bound_port
    monkeypatch.setenv("MEMNET_GATEWAY_URL", f"http://127.0.0.1:{port}/gateway")
    monkeypatch.setenv("MEMNET_GATEWAY_TOKEN", TOKEN)
    client._gateway_conns.conns = {}
    second = None
    try:
        client._gateway_call(UNKNOWN, None)
        assert first.counts_public()["products"]["p"]["requests"] == 1
        first.stop()
        second = _gateway(tmp_path, port)
        client._gateway_call(UNKNOWN, None)
        assert second.counts_public()["products"]["p"]["requests"] == 1
    finally:
        for conn in (getattr(client._gateway_conns, "conns", None) or {}).values():
            conn.close()
        client._gateway_conns.conns = {}
        if second is not None:
            second.stop()


class _Desk:
    """Raw HTTP/1.1 stand-in for the gateway that records which connection carried a call.

    ``hang_up_after_reply``: close the connection after answering, without saying so
    (a gateway restart between calls). ``hang_up_before_reply``: read the request and
    close without answering (the request may have run).
    """

    def __init__(self) -> None:
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(8)
        self.port = self.sock.getsockname()[1]
        self.calls: list[tuple[int, list[str]]] = []
        self.hang_up_after_reply = False
        self.hang_up_before_reply = False
        self._conn_no = 0
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self) -> None:
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            self._conn_no += 1
            threading.Thread(target=self._serve, args=(conn, self._conn_no), daemon=True).start()

    def _serve(self, conn: socket.socket, conn_no: int) -> None:
        reader = conn.makefile("rb")
        with conn:
            while True:
                line = reader.readline()
                if not line:
                    return
                length = 0
                while True:
                    header = reader.readline()
                    if header in (b"\r\n", b"\n", b""):
                        break
                    name, _, value = header.decode().partition(":")
                    if name.strip().lower() == "content-length":
                        length = int(value.strip())
                payload = json.loads(reader.read(length))
                self.calls.append((conn_no, payload["args"]))
                if self.hang_up_before_reply:
                    return
                out = json.dumps({"exit_code": 0, "stdout": "ok\n", "stderr": ""}).encode()
                conn.sendall(
                    b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
                    + f"Content-Length: {len(out)}\r\n\r\n".encode()
                    + out
                )
                if self.hang_up_after_reply:
                    return

    def close(self) -> None:
        self.sock.close()


@pytest.fixture
def desk(monkeypatch: pytest.MonkeyPatch):
    d = _Desk()
    monkeypatch.setenv("MEMNET_GATEWAY_URL", f"http://127.0.0.1:{d.port}/gateway")
    monkeypatch.setenv("MEMNET_GATEWAY_TOKEN", TOKEN)
    client._gateway_conns.conns = {}
    yield d
    for conn in (getattr(client._gateway_conns, "conns", None) or {}).values():
        conn.close()
    client._gateway_conns.conns = {}
    d.close()


WRITE = ["mutate", "--stdin", "--session", "mn_x"]
READ = ["session", "list"]


def test_client_reuses_one_connection(desk: _Desk) -> None:
    for _ in range(3):
        assert client._gateway_call(READ, None)["exit_code"] == 0
    assert [no for no, _ in desk.calls] == [1, 1, 1]


def test_client_reconnects_after_gateway_hung_up(desk: _Desk) -> None:
    desk.hang_up_after_reply = True
    assert client._gateway_call(WRITE, "x\n")["exit_code"] == 0
    time.sleep(0.05)
    # The kept connection is gone; the write goes once, on a new connection.
    assert client._gateway_call(WRITE, "x\n")["exit_code"] == 0
    assert desk.calls == [(1, WRITE), (2, WRITE)]


def test_client_never_sends_a_write_twice(desk: _Desk) -> None:
    assert client._gateway_call(READ, None)["exit_code"] == 0
    desk.hang_up_before_reply = True
    reply = client._gateway_call(WRITE, "x\n")
    assert reply["exit_code"] == 2
    assert "gateway_unreachable" in reply["stderr"]
    assert [args for _, args in desk.calls].count(WRITE) == 1


def test_client_retries_a_read_once_on_a_new_connection(desk: _Desk) -> None:
    assert client._gateway_call(READ, None)["exit_code"] == 0
    desk.hang_up_before_reply = True
    reply = client._gateway_call(READ, None)
    # Retried once on a new connection; that one also hangs up, so the call fails.
    assert reply["exit_code"] == 2
    assert [no for no, _ in desk.calls] == [1, 1, 2]


def test_client_without_url_is_unconfigured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MEMNET_GATEWAY_URL", raising=False)
    reply = client._gateway_call(READ, None)
    assert reply["exit_code"] == 2 and "gateway_unconfigured" in reply["stderr"]
