"""Durable writes and expired-session reload (issue #314).

1. ``mutate --durable`` (MCP ``durable=true``) replies only once a live base
   that holds the write is committed; durable writes waiting together share one
   save. With persist off it is refused before anything is written.
2. ``MEMNET_RELOAD_EXPIRED=1``: a use of an expired id loads its expire
   snapshot under the same id; ``session close`` removes that snapshot.
3. ``MEMNET_SAVE_ON_EXPIRE`` with no snapshot dir saves under
   ``<MEMNET_STATE_DIR>/expire-snapshots`` instead of dropping the session, and
   a full session cap evicts into that dir (#318); save-on-expire never lacks a
   dir, so ``save_on_expire_no_dir`` is gone (#319).
"""

from __future__ import annotations

import errno
import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from memnet import persist
from memnet.config import Caps
from memnet.exceptions import MemNetError
from memnet.in_process_engine import run_argv
from memnet.mutate_gate import MutateGate
from memnet.output import capture_request_stdio
from memnet.persist import MANIFEST_NAME, PersistConfig, PersistIO, PersistWorker
from memnet.registry import contains, get_entry
from memnet.serve import send_command
from memnet.session import (
    get_session,
    open_session,
    purge_expired,
    set_now_override,
    snapshot_expired_session,
)
from memnet.snapshot import write_snapshot

MAP = ["SCHEMA PRT ; fields=id name role"]


def _nodes(prefix: str, n: int) -> list[str]:
    return [f"CREATE (:PRT {{id: '{prefix}{i}', name: 'n{i}', role: 'r'}})" for i in range(n)]


def _worker(tmp_path: Path, *, io: PersistIO | None = None, max_rows: int = 20000):
    # Default save gap (99): only a durable sync may save between run_pass calls.
    cfg = PersistConfig("full", tmp_path / "live", 60000, 60, max_rows)
    w = PersistWorker(cfg, io=io)
    w.prepare()
    return w


def _manifest(w: PersistWorker, sid: str) -> dict:
    return json.loads((w.config.live_dir / sid / MANIFEST_NAME).read_text())


def _base(w: PersistWorker, sid: str) -> bytes:
    return (w.config.live_dir / sid / _manifest(w, sid)["base"]["file"]).read_bytes()


def _expected(ss, tmp_path: Path) -> bytes:
    path = tmp_path / "expected.snap"
    with capture_request_stdio(None):
        write_snapshot(ss, path)
    return path.read_bytes()


def _write(ss, lines: list[str]) -> None:
    with capture_request_stdio(None), ss.lock(exclusive=True):
        MutateGate(ss).apply(lines, mode="mutate")


# --- 1. durable ack: the worker ----------------------------------------------------


def test_sync_session_commits_the_write_before_returning(memnet_temp, tmp_path):
    w = _worker(tmp_path)
    ss = open_session(map_lines=MAP)
    _write(ss, _nodes("P", 3))
    w.sync_session(ss.session_id, w.current_seq())
    man = _manifest(w, ss.session_id)
    assert man["base"]["rows"] == 3
    assert _base(w, ss.session_id) == _expected(ss, tmp_path)
    # Inside the save gap a background pass would wait; a durable sync does not.
    _write(ss, _nodes("Q", 2))
    w.run_pass()
    assert _manifest(w, ss.session_id)["base"]["rows"] == 3
    w.sync_session(ss.session_id, w.current_seq())
    assert _manifest(w, ss.session_id)["base"]["rows"] == 5
    assert _base(w, ss.session_id) == _expected(ss, tmp_path)


def test_sync_session_group_commit_shares_one_save(memnet_temp, tmp_path):
    w = _worker(tmp_path)
    ss = open_session(map_lines=MAP)
    _write(ss, _nodes("P", 1))
    first = w.current_seq()
    _write(ss, _nodes("Q", 1))
    second = w.current_seq()
    w.sync_session(ss.session_id, second)
    saves = w.stats.flush_count
    # The first write was made before the save that confirmed the second: no new save.
    w.sync_session(ss.session_id, first)
    assert w.stats.flush_count == saves
    assert _manifest(w, ss.session_id)["base"]["rows"] == 2


def test_sync_session_concurrent_writers_all_confirmed(memnet_temp, tmp_path):
    w = _worker(tmp_path)
    ss = open_session(map_lines=MAP)
    errors: list[BaseException] = []

    def writer(k: int) -> None:
        try:
            for i in range(10):
                _write(ss, [f"CREATE (:PRT {{id: 'W{k}_{i}', name: 'n', role: 'r'}})"])
                w.sync_session(ss.session_id, w.current_seq())
                rows = _manifest(w, ss.session_id)["base"]["rows"]
                assert rows >= i + 1
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=writer, args=(k,)) for k in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(60)
    assert not errors, errors
    assert _manifest(w, ss.session_id)["base"]["rows"] == 40
    assert _base(w, ss.session_id) == _expected(ss, tmp_path)
    assert w.stats.flush_count <= 40, "waiting durable writes share saves"


def test_sync_session_oversize_is_not_confirmed(memnet_temp, tmp_path):
    w = _worker(tmp_path, max_rows=2)
    ss = open_session(map_lines=MAP)
    _write(ss, _nodes("P", 3))
    with capture_request_stdio(None), pytest.raises(MemNetError) as exc:
        w.sync_session(ss.session_id, w.current_seq())
    assert (exc.value.code, exc.value.message) == ("durable_failed", "oversize")


def test_sync_session_disk_failure_is_not_confirmed(memnet_temp, tmp_path):
    class FullDisk(PersistIO):
        def step(self, name: str) -> None:
            if name == "base_write":
                raise OSError(errno.ENOSPC, "full")

    w = _worker(tmp_path, io=FullDisk())
    ss = open_session(map_lines=MAP)
    _write(ss, _nodes("P", 1))
    with capture_request_stdio(None), pytest.raises(MemNetError) as exc:
        w.sync_session(ss.session_id, w.current_seq())
    assert (exc.value.code, exc.value.message) == ("durable_failed", "ENOSPC")
    assert not (w.config.live_dir / ss.session_id / MANIFEST_NAME).exists()


def test_sync_session_gone(memnet_temp, tmp_path):
    w = _worker(tmp_path)
    with pytest.raises(MemNetError) as exc:
        w.sync_session("mn_00000000", w.current_seq())
    assert (exc.value.code, exc.value.message) == ("durable_failed", "session_gone")


# --- 1. durable ack: the mutate command ------------------------------------------


def _mutate(sid: str, lines: list[str], *extra: str) -> dict:
    return run_argv(["mutate", "--session", sid, "--stdin", *extra], stdin="\n".join(lines))


def test_durable_refused_with_persist_off_writes_nothing(memnet_temp):
    persist.reset_for_test()
    ss = open_session(map_lines=MAP)
    out = _mutate(ss.session_id, _nodes("P", 2), "--durable")
    assert out["exit_code"] == 2, out
    assert "@ERR: durable_unavailable|persist_off" in out["stderr"]
    assert ss.store.row_count_non_law() == 0
    # Without --durable the same batch is applied as before.
    assert _mutate(ss.session_id, _nodes("P", 2))["exit_code"] == 0
    assert ss.store.row_count_non_law() == 2


def test_durable_mutate_replies_after_the_base_holds_it(memnet_temp, tmp_path, monkeypatch):
    w = _worker(tmp_path)
    monkeypatch.setattr(persist, "_worker", w)
    ss = open_session(map_lines=MAP)
    for i in range(3):
        out = _mutate(ss.session_id, _nodes(f"P{i}_", 2), "--durable")
        assert out["exit_code"] == 0, out
        assert "ok=2 fail=0" in out["stderr"]
        assert _manifest(w, ss.session_id)["base"]["rows"] == 2 * (i + 1)
    assert _base(w, ss.session_id) == _expected(ss, tmp_path)
    # --dry-run writes nothing, so there is nothing to confirm.
    assert _mutate(ss.session_id, _nodes("D", 1), "--durable", "--dry-run")["exit_code"] == 0


def test_durable_mutate_failure_says_applied_but_not_confirmed(memnet_temp, tmp_path, monkeypatch):
    w = _worker(tmp_path, max_rows=1)
    monkeypatch.setattr(persist, "_worker", w)
    ss = open_session(map_lines=MAP)
    out = _mutate(ss.session_id, _nodes("P", 2), "--durable")
    assert out["exit_code"] != 0, out
    assert "@ERR: durable_failed|oversize" in out["stderr"]
    assert "ok=0 fail=1" in out["stderr"]
    assert ss.store.row_count_non_law() == 2, "applied in RAM, not confirmed on disk"


def test_mcp_mutate_passes_durable():
    import inspect

    from memnet_mcp import server

    assert "durable" in inspect.signature(server.mutate).parameters


# --- 1. durable ack: kill -9 on a real serve (the issue's gate run) ---------------


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _start(tmp_path: Path, **extra: str) -> subprocess.Popen:
    port = int(extra.pop("port"))
    env = {k: v for k, v in os.environ.items() if not k.startswith("MEMNET_")}
    env.update(
        HOME=str(tmp_path),
        XDG_RUNTIME_DIR=str(tmp_path),
        MEMNET_STATE_DIR=str(tmp_path / "state"),
        MEMNET_SERVE_PORT=str(port),
        MEMNET_PERSIST="full",
        # One background pass at start, then none for a minute: only durable saves.
        MEMNET_PERSIST_INTERVAL_MS="60000",
    )
    env.update(extra)
    proc = subprocess.Popen(
        [sys.executable, "-m", "memnet", "serve"],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
            return proc
        except OSError:
            time.sleep(0.05)
    proc.kill()
    raise AssertionError(proc.communicate()[1])


def _cmd(port: int, args: list[str], stdin: str | None = None) -> dict:
    return send_command(args, stdin=stdin, host="127.0.0.1", port=port, timeout=60, retry_s=0)


@pytest.mark.parametrize("n", [3, 50])
def test_kill_9_after_durable_acks_loses_nothing(tmp_path, n):
    port = _free_port()
    proc = _start(tmp_path, port=str(port))
    try:
        opened = _cmd(port, ["session", "open", "--map", MAP[0]])
        assert opened["exit_code"] == 0, opened
        sid = opened["stdout"].split("@SESSION:", 1)[1].strip().split("|")[0]
        for i in range(n):
            line = f"CREATE (:PRT {{id: 'P{i}', name: 'n{i}', role: 'r'}})"
            out = _cmd(port, ["mutate", "--session", sid, "--stdin", "--durable"], line)
            assert out["exit_code"] == 0 and "ok=1 fail=0" in out["stderr"], out
        proc.send_signal(signal.SIGKILL)  # straight after the last ack
        proc.wait(30)
    finally:
        if proc.poll() is None:
            proc.kill()
    port = _free_port()
    proc = _start(tmp_path, port=str(port))
    try:
        saved = _cmd(
            port, ["session", "save", "--session", sid, "--file", str(tmp_path / "after.snap")]
        )
        assert saved["exit_code"] == 0, saved
        assert f"@STAT: saved|{n}|" in saved["stdout"], saved
    finally:
        proc.kill()
        proc.wait(30)


# --- 2. reload an expired session on use -----------------------------------------


@pytest.fixture
def expire_env(memnet_temp, tmp_path, monkeypatch):
    expire_dir = tmp_path / "expire"
    monkeypatch.setenv("MEMNET_SAVE_ON_EXPIRE", "1")
    monkeypatch.setenv("MEMNET_EXPIRE_SNAPSHOT_DIR", str(expire_dir))
    return expire_dir


def _expire(sid: str) -> None:
    set_now_override(datetime.now(UTC) + timedelta(minutes=5))
    purge_expired()
    set_now_override(None)
    assert not contains(sid)


def test_reload_off_by_default_keeps_snap_available(expire_env, monkeypatch):
    monkeypatch.delenv("MEMNET_RELOAD_EXPIRED", raising=False)
    ss = open_session(map_lines=MAP, ttl_minutes=1)
    sid = ss.session_id
    _write(ss, _nodes("P", 2))
    _expire(sid)
    with pytest.raises(MemNetError) as exc:
        get_session(sid)
    assert (exc.value.code, exc.value.message) == ("session_expired", "snap_available")


def test_mutate_on_expired_id_reloads_it_under_the_same_id(expire_env, monkeypatch):
    monkeypatch.setenv("MEMNET_RELOAD_EXPIRED", "1")
    ss = open_session(map_lines=MAP, ttl_minutes=1)
    sid = ss.session_id
    _write(ss, _nodes("P", 10))
    _expire(sid)
    out = _mutate(sid, _nodes("Q", 1))
    assert out["exit_code"] == 0, out
    assert "@WRN: session_reloaded|expire_snap" in out["stderr"]
    assert sid not in out["stderr"]
    assert get_entry(sid).store.row_count_non_law() == 11
    # A read reloads too.
    _expire(sid)
    read = run_argv(["query", "pin-map", "--session", sid])
    assert read["exit_code"] == 0, read
    assert get_entry(sid).store.row_count_non_law() == 11


def test_reload_while_still_registered_overdue(expire_env, monkeypatch):
    monkeypatch.setenv("MEMNET_RELOAD_EXPIRED", "1")
    ss = open_session(map_lines=MAP, ttl_minutes=1)
    sid = ss.session_id
    _write(ss, _nodes("P", 4))
    set_now_override(datetime.now(UTC) + timedelta(minutes=5))
    try:
        again = get_session(sid, Caps())  # the expire-save and drop happen here
        assert again.session_id == sid
        assert again.store.row_count_non_law() == 4
    finally:
        set_now_override(None)


def test_close_removes_the_snapshot_so_closed_stays_closed(expire_env, monkeypatch):
    monkeypatch.setenv("MEMNET_RELOAD_EXPIRED", "1")
    ss = open_session(map_lines=MAP, ttl_minutes=1)
    sid = ss.session_id
    _expire(sid)
    assert (expire_env / f"{sid}.snap").is_file()
    get_session(sid)
    assert run_argv(["session", "close", sid])["exit_code"] == 0
    assert not (expire_env / f"{sid}.snap").exists()
    with pytest.raises(MemNetError) as exc:
        get_session(sid)
    assert exc.value.code == "session_not_found"


def test_no_snapshot_refuses_as_before(memnet_temp, monkeypatch):
    monkeypatch.setenv("MEMNET_RELOAD_EXPIRED", "1")
    monkeypatch.delenv("MEMNET_SAVE_ON_EXPIRE", raising=False)
    ss = open_session(map_lines=MAP, ttl_minutes=1)
    sid = ss.session_id
    set_now_override(datetime.now(UTC) + timedelta(minutes=5))
    try:
        with pytest.raises(MemNetError) as exc:
            get_session(sid)
        assert (exc.value.code, exc.value.message) == ("session_expired", "snap_missing")
    finally:
        set_now_override(None)


# --- 3. save-on-expire with no dir set -------------------------------------------


def test_save_on_expire_without_dir_uses_the_state_dir(memnet_temp, tmp_path, monkeypatch):
    monkeypatch.setenv("MEMNET_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("MEMNET_SAVE_ON_EXPIRE", "1")
    monkeypatch.delenv("MEMNET_EXPIRE_SNAPSHOT_DIR", raising=False)
    monkeypatch.delenv("MEMNET_SNAPSHOT_DIR", raising=False)
    ss = open_session(map_lines=MAP, ttl_minutes=1)
    sid = ss.session_id
    _write(ss, _nodes("P", 3))
    _expire(sid)
    assert (tmp_path / "state" / "expire-snapshots" / f"{sid}.snap").is_file()
    out = run_argv(["session", "load", "--session", sid])
    assert out["exit_code"] == 0, out
    assert get_entry(sid).store.row_count_non_law() == 3


def test_snapshot_dir_stays_unset_with_save_on_expire_off(monkeypatch):
    monkeypatch.delenv("MEMNET_SAVE_ON_EXPIRE", raising=False)
    monkeypatch.delenv("MEMNET_EXPIRE_SNAPSHOT_DIR", raising=False)
    monkeypatch.delenv("MEMNET_SNAPSHOT_DIR", raising=False)
    assert Caps().expire_snapshot_dir is None


def test_session_cap_evicts_to_the_default_dir(memnet_temp, tmp_path, monkeypatch):
    """#318: with save-on-expire on and no dir set, a full cap evicts into the default dir."""
    state = tmp_path / "state"
    monkeypatch.setenv("MEMNET_STATE_DIR", str(state))
    monkeypatch.setenv("MEMNET_SAVE_ON_EXPIRE", "1")
    monkeypatch.setenv("MEMNET_MAX_SESSIONS", "2")
    monkeypatch.delenv("MEMNET_EXPIRE_SNAPSHOT_DIR", raising=False)
    monkeypatch.delenv("MEMNET_SNAPSHOT_DIR", raising=False)
    first = open_session(map_lines=MAP).session_id
    second = open_session(map_lines=MAP).session_id
    third = open_session(map_lines=MAP).session_id  # no limit_exceeded
    assert contains(third)
    gone = [sid for sid in (first, second) if not contains(sid)]
    assert len(gone) == 1, "exactly one session evicted at the cap"
    assert (state / "expire-snapshots" / f"{gone[0]}.snap").is_file()


def test_expire_save_never_lacks_a_dir(memnet_temp, tmp_path, monkeypatch, capsys):
    """#319: caps armed for save-on-expire with no dir recorded still save to the default dir."""
    monkeypatch.setenv("MEMNET_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.delenv("MEMNET_SAVE_ON_EXPIRE", raising=False)
    monkeypatch.delenv("MEMNET_EXPIRE_SNAPSHOT_DIR", raising=False)
    monkeypatch.delenv("MEMNET_SNAPSHOT_DIR", raising=False)
    caps = Caps()
    assert caps.expire_snapshot_dir is None
    caps.save_on_expire = True
    ss = open_session(map_lines=MAP, caps=caps)
    path = snapshot_expired_session(ss.session_id, caps)
    assert path == str(tmp_path / "state" / "expire-snapshots" / f"{ss.session_id}.snap")
    assert Path(path).is_file()
    assert "save_on_expire_no_dir" not in capsys.readouterr().err
