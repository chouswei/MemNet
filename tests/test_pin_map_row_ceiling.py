"""pin_map accepts a caller max_rows only in 1..500 (MN-REQ-04.16, MN-VER-04-S11).

The upper bound is the gql_read LIMIT bound (MN-REQ-14.14), the lower one MN-REQ-04.3.
Outside the range the call is refused ``limit_out_of_range``, never clamped, on the CLI,
a TCP serve request, the MCP tool and through the product gateway. Omitted means 50.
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
from collections.abc import Callable
from pathlib import Path

import pytest

from memnet import __version__
from memnet.in_process_engine import run_argv
from memnet.mutate_gate import MutateGate
from memnet.serve import probe, send_command
from memnet.session import open_session
from memnet_mcp import server
from memnet_mcp.product_gateway import ProductGateway

ROOT = Path(__file__).resolve().parents[1]
NODES = 520
TOKEN = "row-ceiling-secret"
REFUSED = [0, -1, 501, 10**9]
SCHEMA_LINES = ["SCHEMA T ; fields=id name"]

# One call of pin_map: keyword arguments of the MCP tool -> (exit_code, stdout, stderr).
Call = Callable[..., tuple[int, str, str]]

_FLAGS = {"max_rows": "--max-rows", "depth": "--depth", "kind": "--kind", "cursor": "--cursor"}


def _argv(sid: str, args: dict) -> list[str]:
    argv = ["query", "pin-map", "--session", sid]
    for key, value in args.items():
        if key in _FLAGS:
            argv += [_FLAGS[key], str(value)]
        elif key in ("cue", "to"):
            argv += [f"--{key}", str(value)]
        elif key == "paged":
            argv.append("--paged")
        elif key == "cross_hops":
            argv += ["--cross-hops", str(value)]
        else:
            raise AssertionError(key)
    return argv


def _statements() -> list[str]:
    creates = ["CREATE (:T {id: 'HUB', name: 'hub'})"]
    creates += [f"CREATE (:T {{id: 'N{i}', name: 'n{i}'}})" for i in range(NODES)]
    return creates


_LINK = "MATCH (a {id: 'HUB'}), (b {id: 'N0'}) CREATE (a)-[:LINKS]->(b)"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _tool(sid: str, args: dict) -> tuple[int, str, str]:
    out = json.loads(asyncio.run(server.pin_map(session=sid, **args)))
    return out["exit_code"], out["stdout"], out["stderr"]


def _served_session(
    send: Callable[[list[str], str | None], tuple[int, str, str]], map_dir: Path
) -> str:
    """Open a session with more than 500 rows through ``send(argv, stdin)``."""
    schema = map_dir / "schema.txt"
    schema.write_text("\n".join(SCHEMA_LINES) + "\n", encoding="utf-8")
    code, out, err = send(["session", "open", "--map-file", str(schema)], None)
    assert code == 0, err
    sid = next(
        ln.split(":", 1)[1].split("|")[0].strip()
        for ln in out.splitlines()
        if ln.startswith("@SESSION:")
    )
    for batch, extra in ((_statements(), []), ([_LINK], ["--allow-new-relation"])):
        code, out, err = send(["mutate", "--stdin", "--session", sid, *extra], "\n".join(batch))
        assert code == 0, err
    return sid


def _local_session() -> str:
    """An in-process session with more than 500 rows; returns its id."""
    ss = open_session(map_lines=list(SCHEMA_LINES))
    gate = MutateGate(ss)
    gate.apply(_statements(), mode="mutate", allow_new_relation=True)
    gate.apply([_LINK], mode="mutate", allow_new_relation=True)
    return ss.session_id


def _local_state(sid: str) -> str:
    return run_argv(["read", "list", "--tag", "T", "--session", sid])["stdout"]


@pytest.fixture
def cli_surface(memnet_temp):
    sid = _local_session()

    def call(**args):
        r = run_argv(_argv(sid, args))
        return r["exit_code"], r["stdout"], r["stderr"]

    return call, lambda: _local_state(sid)


@pytest.fixture
def mcp_surface(memnet_temp, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("MEMNET_MCP_TRANSPORT", raising=False)
    sid = _local_session()
    return lambda **args: _tool(sid, args), lambda: _local_state(sid)


@pytest.fixture
def serve_port(tmp_path: Path):
    port = _free_port()
    env = os.environ.copy()
    for key in ("MEMNET_TEST_INLINE", "MEMNET_SESSION", "MEMNET_GATEWAY_CONFIG"):
        env.pop(key, None)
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
            assert proc.poll() is None and time.time() < deadline, log_path.read_text("utf-8")
            time.sleep(0.05)
        yield port
    finally:
        proc.terminate()
        proc.wait(timeout=5)


@pytest.fixture
def serve_surface(serve_port, tmp_path: Path):
    def send(argv, stdin=None):
        raw = send_command(argv, stdin=stdin, host="127.0.0.1", port=serve_port, timeout=30)
        return raw["exit_code"], raw.get("stdout") or "", raw.get("stderr") or ""

    sid = _served_session(send, tmp_path)

    def call(**args):
        return send(_argv(sid, args))

    def state():
        return send(["read", "list", "--tag", "T", "--session", sid])[1]

    return call, state


@pytest.fixture
def gateway_surface(serve_port, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    cfg = tmp_path / "gw.json"
    digest = hashlib.sha256(TOKEN.encode()).hexdigest()
    cfg.write_text(
        json.dumps(
            {
                "bind": "127.0.0.1",
                "port": 0,
                "path": "/gateway",
                "state_path": str(tmp_path / "owners.json"),
                "version_cache_s": 0,
                "backend_timeout_s": 30,
                "backends": {"a": {"host": "127.0.0.1", "port": serve_port}},
                "products": {
                    "plain-mcp": {
                        "backends": ["a"],
                        "houses": {},
                        "pinned_version": __version__,
                        "credentials": [{"id": "c", "sha256": digest, "revoked": False}],
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    gw = ProductGateway.load(str(cfg))
    gw.start()
    try:
        monkeypatch.setenv("MEMNET_MCP_TRANSPORT", "gateway")
        monkeypatch.setenv("MEMNET_GATEWAY_URL", f"http://127.0.0.1:{gw.bound_port}/gateway")
        monkeypatch.setenv("MEMNET_GATEWAY_TOKEN", TOKEN)
        monkeypatch.delenv("MEMNET_SESSION", raising=False)

        from memnet_mcp.client import run_memnet

        def send(argv, stdin=None):
            resp = run_memnet(argv, stdin=stdin)
            return resp.exit_code, resp.stdout, resp.stderr

        sid = _served_session(send, tmp_path)

        def call(**args):
            return _tool(sid, args)

        def state():
            return send(["read", "list", "--tag", "T", "--session", sid])[1]

        yield call, state
    finally:
        gw.stop()


SURFACES = ["cli_surface", "serve_surface", "mcp_surface", "gateway_surface"]

# Every pin_map mode that takes max_rows.
MODES = {
    "cue-list": {"kind": "T"},
    "neighbourhood": {"cue": "HUB"},
    "outline": {},
    "paged": {"cue": "HUB", "paged": True},
    "path": {"cue": "HUB", "to": "N0"},
    "cross-session": {"cue": "HUB", "cross_hops": 0},
}


def _payload(out: str) -> list[str]:
    return [ln for ln in out.splitlines() if ln and not ln.startswith(("@", "#"))]


def _assert_refused(result: tuple[int, str, str], max_rows: int) -> None:
    code, out, err = result
    assert code != 0, (max_rows, out[:200])
    assert "@ERR: limit_out_of_range|" in err, err
    assert not _payload(out), out[:200]
    if max_rows > 500:
        assert f"max_rows {max_rows} must be 1..500" in err, err


@pytest.mark.parametrize("surface", SURFACES)
def test_max_rows_outside_1_to_500_is_refused(surface, request) -> None:
    """MN-REQ-04.16 / MN-VER-04-S11: 0, 501 and huge are refused; nothing changes."""
    call, state = request.getfixturevalue(surface)
    before = state()
    assert before
    for mode, args in MODES.items():
        for max_rows in REFUSED:
            try:
                _assert_refused(call(max_rows=max_rows, **args), max_rows)
            except AssertionError as exc:
                raise AssertionError(f"mode {mode}, max_rows {max_rows}: {exc}") from exc
    assert state() == before


@pytest.mark.parametrize("surface", SURFACES)
def test_max_rows_1_and_500_are_accepted_and_default_is_50(surface, request) -> None:
    """MN-REQ-04.16 / MN-VER-04-S11: the bounds themselves pass; omitted means 50."""
    call, _state = request.getfixturevalue(surface)
    cases = (({"max_rows": 1}, 1), ({"max_rows": 50}, 50), ({"max_rows": 500}, 500), ({}, 50))
    for args, expected in cases:
        code, out, err = call(kind="T", **args)
        assert code == 0, err
        assert len(_payload(out)) == expected, (args, len(_payload(out)))
    for mode, mode_args in MODES.items():
        for max_rows in (1, 500):
            code, _out, err = call(max_rows=max_rows, **mode_args)
            assert code == 0, (mode, max_rows, err)


def test_cursor_page_size_is_bounded_too(cli_surface) -> None:
    """MN-REQ-04.16: a continuation page may change max_rows, but only within 1..500."""
    call, _state = cli_surface
    code, out, err = call(cue="HUB", kind="T", paged=True, max_rows=500)
    assert code == 0, err
    token = out.split("@STAT: pin_map_cursor|", 1)[1].split("|", 1)[0]
    assert token != "-"
    _assert_refused(call(cue="HUB", kind="T", cursor=token, max_rows=501), 501)
    code, _out, err = call(cue="HUB", kind="T", cursor=token, max_rows=500)
    assert code == 0, err


def test_cross_seed_hop_read_is_bounded_too(memnet_temp) -> None:
    """MN-REQ-04.16: the one-hop read the gateway sends takes the same bound."""
    sid = _local_session()
    for max_rows in REFUSED:
        r = run_argv(
            ["query", "pin-map", "--session", sid, "--cross-seed", "qname=x"]
            + ["--max-rows", str(max_rows)]
        )
        _assert_refused((r["exit_code"], r["stdout"], r["stderr"]), max_rows)


def test_ceiling_is_the_gql_read_limit() -> None:
    """MN-REQ-04.16: the same bound as the gql_read LIMIT (MN-REQ-14.14)."""
    from memnet.config import MAX_QUERY_MAX_ROWS
    from memnet.gql_read import READ_MAX_LIMIT

    assert MAX_QUERY_MAX_ROWS == READ_MAX_LIMIT == 500
