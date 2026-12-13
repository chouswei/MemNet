"""One memnet-mcp process serves plain MCP and the product gateway (--with-gateway)."""

from __future__ import annotations

import hashlib
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from memnet import __version__
from memnet.serve import probe
from memnet_mcp.server import _parse_args, main

ROOT = Path(__file__).resolve().parents[1]
SECRET = "desk-secret"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _env() -> dict[str, str]:
    env = os.environ.copy()
    for key in (
        "MEMNET_TEST_INLINE",
        "MEMNET_SESSION",
        "MEMNET_MCP_HTTP_TOKEN",
        "MEMNET_MCP_ALLOW_REMOTE",
        "MEMNET_MCP_TRANSPORT",
        "MEMNET_GATEWAY_CONFIG",
    ):
        env.pop(key, None)
    return env


def _wait_port(port: int, proc: subprocess.Popen[bytes]) -> None:
    deadline = time.time() + 20
    while time.time() < deadline:
        assert proc.poll() is None, "process exited early"
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return
        except OSError:
            time.sleep(0.05)
    raise AssertionError(f"port {port} never opened")


def _stop(proc: subprocess.Popen[bytes]) -> None:
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)


def _gw_post(port: int, token: str | None, payload: dict) -> tuple[int, dict]:
    headers = {"Content-Type": "application/json"}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}/gateway",
        data=json.dumps(payload).encode(),
        method="POST",
        headers=headers,
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def test_with_gateway_needs_streamable_http() -> None:
    with pytest.raises(SystemExit) as exc:
        _parse_args(["--with-gateway"])
    assert exc.value.code == 2
    assert _parse_args(["--transport", "streamable-http", "--with-gateway"]).with_gateway


def test_with_gateway_without_config_exits_2(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MEMNET_GATEWAY_CONFIG", raising=False)
    with pytest.raises(SystemExit) as exc:
        main(["--transport", "streamable-http", "--with-gateway", "--port", str(_free_port())])
    assert exc.value.code == 2


def test_one_process_answers_mcp_and_gateway(tmp_path: Path) -> None:
    serve_port, mcp_port, gw_port = _free_port(), _free_port(), _free_port()
    cfg = tmp_path / "gateway.json"
    cfg.write_text(
        json.dumps(
            {
                "bind": "127.0.0.1",
                "port": gw_port,
                "path": "/gateway",
                "state_path": str(tmp_path / "owners.json"),
                "version_cache_s": 0,
                "backend_timeout_s": 10,
                "backends": {"a": {"host": "127.0.0.1", "port": serve_port}},
                "products": {
                    "desk": {
                        "backends": ["a"],
                        "houses": {},
                        "pinned_version": __version__,
                        "credentials": [
                            {
                                "id": "d1",
                                "sha256": hashlib.sha256(SECRET.encode()).hexdigest(),
                                "revoked": False,
                            }
                        ],
                    }
                },
            }
        ),
        encoding="utf-8",
    )

    env = _env()
    env["MEMNET_SERVE_HOST"] = "127.0.0.1"
    env["MEMNET_SERVE_PORT"] = str(serve_port)
    serve = subprocess.Popen(
        [sys.executable, "-m", "memnet", "serve", "--host", "127.0.0.1", "--port", str(serve_port)],
        env=env,
        cwd=str(ROOT),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    front = None
    try:
        deadline = time.time() + 20
        while not probe(host="127.0.0.1", port=serve_port):
            assert time.time() < deadline and serve.poll() is None, "serve did not start"
            time.sleep(0.05)

        env["MEMNET_GATEWAY_CONFIG"] = str(cfg)
        front = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "memnet_mcp",
                "--transport",
                "streamable-http",
                "--with-gateway",
                "--port",
                str(mcp_port),
            ],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        _wait_port(mcp_port, front)
        _wait_port(gw_port, front)

        # Gateway role: auth gate, then a real forward to the serve.
        status, body = _gw_post(gw_port, None, {"args": ["version"]})
        assert status == 401 and "gateway_auth" in body["stderr"]
        status, body = _gw_post(gw_port, SECRET, {"args": ["version"], "namespace": "desk"})
        assert status == 200 and body["exit_code"] == 0
        assert f"@VER: memnet|{__version__}" in body["stdout"]

        # Plain MCP role on the same pid: JSON-RPC initialize answers.
        req = urllib.request.Request(
            f"http://127.0.0.1:{mcp_port}/mcp",
            data=json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {
                        "protocolVersion": "2025-03-26",
                        "capabilities": {},
                        "clientInfo": {"name": "t", "version": "0"},
                    },
                }
            ).encode(),
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
            },
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            assert resp.status == 200
            assert b"serverInfo" in resp.read()
    finally:
        if front is not None:
            _stop(front)
        _stop(serve)


def test_gateway_port_clash_exits_2_without_serving_mcp(tmp_path: Path) -> None:
    taken = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    taken.bind(("127.0.0.1", 0))
    taken.listen(1)
    cfg = tmp_path / "gateway.json"
    cfg.write_text(
        json.dumps(
            {
                "bind": "127.0.0.1",
                "port": taken.getsockname()[1],
                "state_path": str(tmp_path / "owners.json"),
                "backends": {"a": {"host": "127.0.0.1", "port": 1}},
                "products": {
                    "desk": {
                        "backends": ["a"],
                        "pinned_version": __version__,
                        "credentials": [{"id": "d1", "sha256": "0" * 64}],
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    env = _env()
    env["MEMNET_GATEWAY_CONFIG"] = str(cfg)
    try:
        done = subprocess.run(
            [
                sys.executable,
                "-m",
                "memnet_mcp",
                "--transport",
                "streamable-http",
                "--with-gateway",
                "--port",
                str(_free_port()),
            ],
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
    finally:
        taken.close()
    assert done.returncode == 2
    assert "gateway_bad_request" in done.stderr
