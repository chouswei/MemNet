"""Graceful stop of a real ``memnet serve`` with live persist (MN-VER-06-S20).

full: SIGTERM lets an in-flight mutate finish, refuses new requests with
``serve_draining``, flushes the last state (base == ``session save`` just
before the stop) and exits 0; a second signal exits at once. off: no handler,
SIGTERM kills the process as before.
"""

from __future__ import annotations

import hashlib
import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

from memnet.serve import send_command

MAP = "SCHEMA PRT ; fields=id name role"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _start(tmp_path: Path, mode: str, **extra: str) -> tuple[subprocess.Popen, int, dict]:
    port = _free_port()
    env = {k: v for k, v in os.environ.items() if not k.startswith("MEMNET_")}
    env.update(
        HOME=str(tmp_path),
        XDG_RUNTIME_DIR=str(tmp_path),
        MEMNET_STATE_DIR=str(tmp_path / "state"),
        MEMNET_SERVE_PORT=str(port),
        MEMNET_PERSIST=mode,
        MEMNET_PERSIST_INTERVAL_MS="60000",  # only the start pass and the final flush
        MEMNET_UPGRADE_DRAIN_WAIT_S="20",
        MEMNET_MAX_BATCH_LINES="40000",
        MEMNET_MAX_ROWS="100000",
    )
    env.update(extra)
    proc = subprocess.Popen(
        [sys.executable, "-m", "memnet", "serve"],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
            break
        except OSError:
            time.sleep(0.05)
    else:
        proc.kill()
        raise AssertionError(proc.communicate()[1])
    return proc, port, env


def _cmd(port: int, args: list[str], stdin: str | None = None, timeout: float = 60) -> dict:
    """One request, no client retry (MN-REQ-06.19 would pause through the drain)."""
    return send_command(args, stdin=stdin, host="127.0.0.1", port=port, timeout=timeout, retry_s=0)


def _open(port: int) -> str:
    out = _cmd(port, ["session", "open", "--map", MAP])
    assert out["exit_code"] == 0, out
    for line in out["stdout"].splitlines():
        if line.startswith("@SESSION:"):
            return line.split(":", 1)[1].strip().split("|")[0]
    raise AssertionError(out)


def _nodes(prefix: str, n: int) -> str:
    return "\n".join(
        f"CREATE (:PRT {{id: '{prefix}{i}', name: 'n{i}', role: 'r'}})" for i in range(n)
    )


def test_sigterm_drains_flushes_and_exits_zero(tmp_path):
    proc, port, env = _start(tmp_path, "full")
    try:
        sid = _open(port)
        assert (
            _cmd(port, ["mutate", "--session", sid, "--stdin"], _nodes("P", 50))["exit_code"] == 0
        )
        result: dict = {}

        def big() -> None:
            result["reply"] = _cmd(
                port, ["mutate", "--session", sid, "--stdin"], _nodes("B", 15000), timeout=120
            )
            result["done"] = time.monotonic()

        t = threading.Thread(target=big)
        t.start()
        time.sleep(0.3)  # the batch is in flight
        proc.send_signal(signal.SIGTERM)
        sent = time.monotonic()
        refused = None
        while time.monotonic() - sent < 10:
            reply = _cmd(port, ["session", "list"], timeout=5)
            if "serve_draining" in reply.get("stderr", ""):
                refused = (reply, time.monotonic(), t.is_alive())
                break
            time.sleep(0.02)
        t.join(120)
        assert refused is not None, "new requests are refused while draining"
        assert "retry_after_s=" in refused[0]["stderr"]
        assert refused[2] is True, "the refusal came while the batch was still in flight"
        assert result["reply"]["exit_code"] == 0, result["reply"]
        rc = proc.wait(60)
        assert rc == 0, proc.stderr.read()
    finally:
        if proc.poll() is None:
            proc.kill()
    live = tmp_path / "state" / "live" / sid
    man = json.loads((live / "MANIFEST.json").read_text())
    base = (live / man["base"]["file"]).read_bytes()
    assert man["base"]["rows"] == 15050, "the in-flight batch is in the final flush"
    assert hashlib.sha256(base).hexdigest() == man["base"]["sha256"]
    state = json.loads((tmp_path / "state" / "live" / "STATE.json").read_text())
    assert state["complete"] is True


def test_final_flush_equals_session_save_before_stop(tmp_path):
    proc, port, env = _start(tmp_path, "full")
    try:
        sid = _open(port)
        assert (
            _cmd(port, ["mutate", "--session", sid, "--stdin"], _nodes("P", 30))["exit_code"] == 0
        )
        saved = tmp_path / "saved.snap"
        out = _cmd(port, ["session", "save", "--session", sid, "--file", str(saved)])
        assert out["exit_code"] == 0, out
        status = _cmd(port, ["session", "expire-status"])["stdout"]
        assert "@STAT: persist|mode|full|" in status and sid not in status
        proc.send_signal(signal.SIGTERM)
        assert proc.wait(60) == 0
    finally:
        if proc.poll() is None:
            proc.kill()
    live = tmp_path / "state" / "live" / sid
    man = json.loads((live / "MANIFEST.json").read_text())
    assert (live / man["base"]["file"]).read_bytes() == saved.read_bytes()


def test_second_signal_exits_at_once(tmp_path):
    proc, port, env = _start(tmp_path, "full", MEMNET_UPGRADE_DRAIN_WAIT_S="30")
    try:
        sid = _open(port)

        def doomed() -> None:
            try:
                _cmd(port, ["mutate", "--session", sid, "--stdin"], _nodes("B", 30000), timeout=120)
            except OSError:
                pass  # the process exits under it: that is the point

        t = threading.Thread(target=doomed)
        t.start()
        time.sleep(0.3)
        proc.send_signal(signal.SIGTERM)
        time.sleep(0.1)
        t0 = time.monotonic()
        proc.send_signal(signal.SIGTERM)
        rc = proc.wait(10)
        assert time.monotonic() - t0 < 5
        assert rc == 128 + signal.SIGTERM
        t.join(30)
    finally:
        if proc.poll() is None:
            proc.kill()


def test_off_keeps_default_sigterm(tmp_path):
    proc, port, env = _start(tmp_path, "off")
    try:
        sid = _open(port)
        status = _cmd(port, ["session", "expire-status"])["stdout"]
        assert "persist" not in status
        proc.send_signal(signal.SIGTERM)
        rc = proc.wait(10)
    finally:
        if proc.poll() is None:
            proc.kill()
    assert rc == -signal.SIGTERM, "off: killed by the signal, as before"
    assert not (tmp_path / "state" / "live").exists()
    assert sid
