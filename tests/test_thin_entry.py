"""The ``memnet`` console script forwards to a running serve without loading the full CLI.

A fresh ``memnet <verb>`` process forwarded to a serve used to spend most of its time
importing ``memnet.cli`` (typer, pydantic, graphglot). The console script is now
``memnet.serve_client:main``; these tests run it in a real subprocess and check both the
bytes it prints and which modules it loaded.
"""

from __future__ import annotations

import os
import re
import socket
import subprocess
import sys
import threading
import time
import tomllib
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from memnet import __version__
from memnet.session import purge_expired, reset_registry

REPO = Path(__file__).resolve().parents[1]
HEAVY = ("typer", "click", "pydantic", "graphglot", "rich", "memnet.cli", "memnet.output")
_MARK = "@@HEAVY="
_CLOCK = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z")

# Runs an entry the way the console script does, then reports which heavy modules loaded.
_RUNNER = f"""
import atexit, sys
HEAVY = {HEAVY!r}
def report():
    sys.stderr.write({_MARK!r} + ",".join(m for m in HEAVY if m in sys.modules) + "\\n")
atexit.register(report)
mod, _, fn = sys.argv[1].partition(":")
sys.argv = ["memnet", *sys.argv[2:]]
getattr(__import__(mod, fromlist=[fn]), fn)()
"""

NEW_ENTRY = "memnet.serve_client:main"
OLD_ENTRY = "memnet.cli:main"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@contextmanager
def _no_listener() -> Iterator[int]:
    """A loopback port that refuses connections while the block runs (#360).

    A port that was bound and closed again is free for the kernel to hand to a
    later connect as its own local port. A connect from 127.0.0.1:P to
    127.0.0.1:P then connects to itself, the probe finds a "serve" and the call
    is forwarded to nothing. Keeping the port bound (never listening) takes it
    out of the kernel's choice, so a connect to it is always refused.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        yield int(sock.getsockname()[1])


def _env(port: int, **extra: str) -> dict[str, str]:
    env = dict(os.environ)
    for key in ("MEMNET_TEST_INLINE", "MEMNET_SERVE_INTERNAL", "MEMNET_SESSION"):
        env.pop(key, None)
    env["MEMNET_SERVE_HOST"] = "127.0.0.1"
    env["MEMNET_SERVE_PORT"] = str(port)
    env.update(extra)
    return env


def _run(entry: str, argv: list[str], env: dict[str, str], stdin: str | None = None):
    proc = subprocess.run(
        [sys.executable, "-c", _RUNNER, entry, *argv],
        input=stdin.encode() if stdin is not None else None,
        capture_output=True,
        env=env,
        timeout=60,
    )
    err = proc.stderr.decode()
    body, _, heavy = err.rpartition(_MARK)
    loaded = [m for m in heavy.strip().split(",") if m]
    return proc.returncode, proc.stdout.decode(), body, loaded


def _line_end(text: str) -> str:
    return text if not text or text.endswith("\n") else text + "\n"


def _no_clock(text: str) -> str:
    """Access / expiry times differ between two calls; everything else must match."""
    return _CLOCK.sub("<t>", text)


def _sid(stdout: str) -> str:
    for line in stdout.splitlines():
        if line.startswith("@SESSION:"):
            return line.split("|", 1)[0].removeprefix("@SESSION:").strip()
    raise AssertionError(stdout)


@pytest.fixture
def tcp_port(monkeypatch: pytest.MonkeyPatch):
    from memnet.serve import probe, run_serve

    reset_registry()
    purge_expired()
    port = _free_port()
    monkeypatch.delenv("MEMNET_TEST_INLINE", raising=False)
    monkeypatch.delenv("MEMNET_SERVE_INTERNAL", raising=False)
    monkeypatch.delenv("MEMNET_SERVE_ALLOW_REMOTE", raising=False)
    threading.Thread(
        target=run_serve, kwargs={"host": "127.0.0.1", "port": port}, daemon=True
    ).start()
    for _ in range(100):
        if probe(host="127.0.0.1", port=port):
            break
        time.sleep(0.05)
    else:
        pytest.fail("tcp serve did not start")
    yield port
    reset_registry()
    purge_expired()


def test_console_script_is_serve_client_main():
    scripts = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"][
        "scripts"
    ]
    assert scripts["memnet"] == NEW_ENTRY


def test_serve_client_import_is_light():
    code = (
        "import sys, memnet.serve_client, memnet.serve_pool; "
        f"print(','.join(m for m in {HEAVY!r} if m in sys.modules))"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == ""


def test_tcp_forward_matches_serve_reply_and_stays_light(tcp_port, schema_file):
    """Every forwarded verb prints the serve's reply bytes and exit code; no heavy import."""
    from memnet.serve import send_command

    env = _env(tcp_port)
    code, out, err, loaded = _run(
        NEW_ENTRY, ["session", "open", "--map-file", str(schema_file)], env
    )
    assert (code, loaded) == (0, []), err
    sid = _sid(out)
    code, out, err, loaded = _run(
        NEW_ENTRY,
        ["mutate", "--stdin", "--session", sid],
        env,
        stdin="CREATE (:PLR {id: 'PLR1', name: 'Thin', hp: '1'})",
    )
    assert (code, loaded) == (0, []), err

    reads = [
        ["session", "list"],
        ["query", "pin-map", "--session", sid, "--keyword", "Thin", "--depth", "0"],
        ["query", "pin-map", "--session", sid, "--anchor", "PLR1"],
        ["housekeep", "stats", "--session", sid],
        ["query", "pin-map", "--session", "mn_doesnotexist", "--cue", "x"],
        ["query", "pin-map", "--bogus-flag"],
        ["query", "find", "--kind", "PLR"],
        ["no-such-verb"],
        ["--help"],
    ]
    for argv in reads:
        reply = send_command(argv, host="127.0.0.1", port=tcp_port)
        want_out = reply.get("stdout", "")
        want_err = reply.get("stderr", "")
        code, out, err, loaded = _run(NEW_ENTRY, argv, env)
        assert loaded == [], argv
        assert code == int(reply["exit_code"]), argv
        assert _no_clock(out) == _no_clock(_line_end(want_out)), argv
        assert _no_clock(err) == _no_clock(_line_end(want_err)), argv


def test_tcp_forward_session_list_and_error(tcp_port):
    env = _env(tcp_port)
    code, out, err, loaded = _run(NEW_ENTRY, ["session", "list"], env)
    assert (code, loaded) == (0, []), err
    code, out, err, loaded = _run(NEW_ENTRY, ["query", "pin-map", "--session", "mn_nope"], env)
    assert loaded == []
    assert code != 0 and err.startswith("@ERR: "), (code, err)


def test_no_serve_error_bytes_unchanged():
    want = "@ERR: serve_required|run memnet serve in another terminal first"
    want += "\n"
    with _no_listener() as port:
        for entry in (NEW_ENTRY, OLD_ENTRY):
            code, out, err, _ = _run(entry, ["session", "list"], _env(port))
            assert (code, out, err) == (2, "", want), entry


@pytest.mark.parametrize(
    ("argv", "extra"),
    [
        (["version"], {}),
        (["session", "list"], {"MEMNET_TEST_INLINE": "1"}),
        (["session", "list"], {"MEMNET_SERVE_INTERNAL": "1"}),
    ],
)
def test_local_paths_still_run_full_cli(argv, extra):
    """Stateless verbs and inline modes run the full CLI in this process, as before."""
    for entry in (NEW_ENTRY, OLD_ENTRY):
        with _no_listener() as port:
            code, out, err, loaded = _run(entry, argv, _env(port, **extra))
        assert code == 0, (entry, err)
        assert "memnet.cli" in loaded, entry
        if argv == ["version"]:
            assert __version__ in out


def test_held_port_refuses_connections():
    """The no-serve tests rely on this: a held, unlistened port is never a serve (#360)."""
    with _no_listener() as port:
        for _ in range(50):
            with pytest.raises(ConnectionRefusedError):
                socket.create_connection(("127.0.0.1", port), timeout=1).close()
