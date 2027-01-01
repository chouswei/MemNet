"""Durable ack by default, revisions and the op log (MN-REQ-20.1, MN-REQ-20.4).

Commands run in process through ``run_argv`` with a persist worker that has no
thread, so only the write itself can save. Expected bytes come from
``write_snapshot`` of the same session.
"""

from __future__ import annotations

import errno
import json
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

from memnet import oplog, persist
from memnet.config import Caps
from memnet.exceptions import MemNetError
from memnet.in_process_engine import run_argv
from memnet.output import capture_request_stdio
from memnet.persist import MANIFEST_NAME, PersistConfig, PersistIO, PersistWorker, load_config
from memnet.registry import get_entry, list_entries, remove_entry
from memnet.serve import send_command
from memnet.session import open_session
from memnet.snapshot import load_snapshot_text, write_snapshot

MAP = ["SCHEMA PRT ; fields=id name role"]


class FailingIO(PersistIO):
    """Raises ENOSPC at every step whose name is in ``fail``."""

    def __init__(self) -> None:
        self.fail: set[str] = set()

    def step(self, name: str) -> None:
        if name in self.fail:
            raise OSError(errno.ENOSPC, "full")


def _start_worker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, io: PersistIO | None = None
) -> PersistWorker:
    cfg = PersistConfig("full", tmp_path / "live", 60000, 60, 20000)
    worker = PersistWorker(cfg, io=io)
    worker.prepare()
    monkeypatch.setattr(persist, "_worker", worker)
    return worker


def _node(key: str) -> str:
    return f"CREATE (:PRT {{id: '{key}', name: 'n', role: 'r'}})"


def _open() -> str:
    out = run_argv(["session", "open", "--map", MAP[0]])
    assert out["exit_code"] == 0, out
    return out["stdout"].split("@SESSION:", 1)[1].strip().split("|")[0]


def _mutate(sid: str, lines: list[str], *extra: str) -> dict:
    return run_argv(["mutate", "--session", sid, "--stdin", *extra], stdin="\n".join(lines))


def _log_dir(sid: str) -> Path:
    path = oplog.session_log_dir(sid)
    assert path is not None
    return path


def _entries(sid: str) -> list[dict]:
    return [json.loads(line) for line in (_log_dir(sid) / "ops.jsonl").read_text().splitlines()]


def _body(text: str) -> list[str]:
    return [line for line in text.split("\n") if not line.startswith("@SNAP:")]


def _snapshot(sid: str, tmp_path: Path) -> str:
    entry = get_entry(sid)
    assert entry is not None
    from memnet.session import SessionStore

    path = tmp_path / "expected.snap"
    with capture_request_stdio(None):
        write_snapshot(SessionStore(sid, entry.store.caps), path)
    return path.read_text(encoding="utf-8")


def _base(worker: PersistWorker, sid: str) -> str:
    folder = worker.config.live_dir / sid
    manifest = json.loads((folder / MANIFEST_NAME).read_text())
    return (folder / manifest["base"]["file"]).read_text(encoding="utf-8")


def _forget(sid: str) -> None:
    remove_entry(sid)


def _reload(text: str) -> None:
    """Stand in for restart restore: register the session from a snapshot text."""
    with capture_request_stdio(None):
        load_snapshot_text(text, caps=Caps(), keep_id=True, preserve_clocks=True)


# --- defaults (MN-REQ-20.1, MN-REQ-06.20, MN-REQ-01.3) ---------------------------------


def test_defaults_are_durable_persist_and_save_on_expire(monkeypatch):
    for var in ("MEMNET_PERSIST", "MEMNET_SAVE_ON_EXPIRE"):
        monkeypatch.delenv(var, raising=False)
    assert load_config().mode == "full"
    assert Caps().save_on_expire is True
    monkeypatch.setenv("MEMNET_PERSIST", "off")
    monkeypatch.setenv("MEMNET_SAVE_ON_EXPIRE", "0")
    assert load_config().mode == "off"
    assert Caps().save_on_expire is False


def test_write_without_durable_flag_is_on_disk_at_the_reply(memnet_temp, tmp_path, monkeypatch):
    worker = _start_worker(tmp_path, monkeypatch)
    sid = _open()
    out = _mutate(sid, [_node("A")])
    assert out["exit_code"] == 0, out
    assert "@STAT: rev|1" in out["stderr"]
    assert _body(_base(worker, sid)) == _body(_snapshot(sid, tmp_path))


def test_refused_write_and_dry_run_change_nothing(memnet_temp, tmp_path, monkeypatch):
    worker = _start_worker(tmp_path, monkeypatch)
    sid = _open()
    assert _mutate(sid, [_node("A")])["exit_code"] == 0
    log = (_log_dir(sid) / "ops.jsonl").read_bytes()
    base = _base(worker, sid)
    assert _mutate(sid, ["CREATE (:PRT {"])["exit_code"] != 0
    assert _mutate(sid, [_node("B")], "--dry-run")["exit_code"] == 0
    assert (_log_dir(sid) / "ops.jsonl").read_bytes() == log
    assert _base(worker, sid) == base
    assert "@STAT: rev|2" in _mutate(sid, [_node("C")])["stderr"]


@pytest.mark.parametrize("step", ["oplog_write", "oplog_fsync", "base_write"])
def test_disk_failure_is_not_acknowledged(memnet_temp, tmp_path, monkeypatch, step):
    io = FailingIO()
    _start_worker(tmp_path, monkeypatch, io=io)
    sid = _open()
    io.fail = {step}
    out = _mutate(sid, [_node("A")])
    assert out["exit_code"] != 0, out
    assert "@ERR: durable_failed|ENOSPC" in out["stderr"]
    assert "ok=0 fail=1" in out["stderr"]
    assert "@STAT: rev|" not in out["stderr"]
    io.fail = set()
    again = _mutate(sid, [_node("B")])
    assert again["exit_code"] == 0, again
    assert _body(oplog.text_at(sid)) == _body(_snapshot(sid, tmp_path))
    assert [e["rev"] for e in _entries(sid)] == list(range(1, len(_entries(sid)) + 1))


def test_open_that_cannot_be_logged_leaves_no_session(memnet_temp, tmp_path, monkeypatch):
    io = FailingIO()
    _start_worker(tmp_path, monkeypatch, io=io)
    io.fail = {"oplog_base_write"}
    out = run_argv(["session", "open", "--map", MAP[0]])
    assert out["exit_code"] != 0, out
    assert "@ERR: durable_failed|ENOSPC" in out["stderr"]
    assert list_entries() == []


# --- revisions and replay (MN-REQ-20.4) ------------------------------------------------


def test_each_commit_is_one_revision_and_replays(memnet_temp, tmp_path, monkeypatch):
    _start_worker(tmp_path, monkeypatch)
    sid = _open()
    assert _entries(sid) == []
    texts = [_snapshot(sid, tmp_path)]
    for lines in (
        [_node("A"), _node("B")],
        ["MATCH (n {id: 'A'}) SET n.name = 'renamed'"],
        ["MATCH (n {id: 'B'}) DETACH DELETE n"],
    ):
        out = _mutate(sid, lines)
        assert out["exit_code"] == 0, out
        assert f"@STAT: rev|{len(texts)}" in out["stderr"]
        texts.append(_snapshot(sid, tmp_path))
    entries = _entries(sid)
    assert [e["rev"] for e in entries] == [1, 2, 3]
    assert all(e["ts"] and e["ops"] for e in entries)
    for rev, text in enumerate(texts):
        assert _body(oplog.text_at(sid, rev)) == _body(text)
    base = (_log_dir(sid) / "base.snap").read_text(encoding="utf-8")
    assert base.split("\n")[1].startswith("@SNAP: 2|")
    with pytest.raises(MemNetError) as exc:
        oplog.text_at(sid, 4)
    assert exc.value.code == "rev_unavailable"
    limits = run_argv(["session", "limits", "--session", sid])
    assert "@STAT: rev|3" in limits["stdout"] + limits["stderr"]


def test_session_without_a_log_is_seeded_at_revision_zero(memnet_temp, tmp_path, monkeypatch):
    persist.reset_for_test()
    ss = open_session(map_lines=list(MAP))  # persist off: as a release without the log
    sid = ss.session_id
    assert _mutate(sid, [_node("OLD")])["exit_code"] == 0
    assert not _log_dir(sid).exists()
    before = _snapshot(sid, tmp_path)
    _start_worker(tmp_path, monkeypatch)
    assert _body(oplog.text_at(sid, 0)) == _body(before)
    assert "@STAT: rev|1" in _mutate(sid, [_node("NEW")])["stderr"]


def test_restart_keeps_revision_and_history(memnet_temp, tmp_path, monkeypatch):
    _start_worker(tmp_path, monkeypatch)
    sid = _open()
    _mutate(sid, [_node("A")])
    _mutate(sid, [_node("B")])
    log = (_log_dir(sid) / "ops.jsonl").read_bytes()
    restored = _snapshot(sid, tmp_path)
    _forget(sid)
    persist.reset_for_test()
    _reload(restored)
    _start_worker(tmp_path, monkeypatch)
    assert (_log_dir(sid) / "ops.jsonl").read_bytes() == log
    assert "@STAT: rev|3" in _mutate(sid, [_node("C")])["stderr"]


def test_restart_replays_a_log_ahead_of_the_restored_snapshot(memnet_temp, tmp_path, monkeypatch):
    _start_worker(tmp_path, monkeypatch)
    sid = _open()
    _mutate(sid, [_node("A")])
    old = _snapshot(sid, tmp_path)
    _mutate(sid, [_node("B")])
    newest = _snapshot(sid, tmp_path)
    _forget(sid)
    persist.reset_for_test()
    _reload(old)
    _start_worker(tmp_path, monkeypatch)
    assert _body(_snapshot(sid, tmp_path)) == _body(newest)
    assert [e["rev"] for e in _entries(sid)] == [1, 2]


def test_torn_last_line_is_dropped(memnet_temp, tmp_path, monkeypatch):
    _start_worker(tmp_path, monkeypatch)
    sid = _open()
    _mutate(sid, [_node("A")])
    restored = _snapshot(sid, tmp_path)
    with (_log_dir(sid) / "ops.jsonl").open("ab") as handle:
        handle.write(b'{"rev":2,"ts":')
    _forget(sid)
    persist.reset_for_test()
    _reload(restored)
    _start_worker(tmp_path, monkeypatch)
    assert "@STAT: rev|2" in _mutate(sid, [_node("B")])["stderr"]
    assert [e["rev"] for e in _entries(sid)] == [1, 2]


def test_close_removes_the_log(memnet_temp, tmp_path, monkeypatch):
    _start_worker(tmp_path, monkeypatch)
    sid = _open()
    _mutate(sid, [_node("A")])
    folder = _log_dir(sid)
    assert folder.is_dir()
    assert run_argv(["session", "close", sid])["exit_code"] == 0
    assert not folder.exists()


# --- kill -9 on a real serve -------------------------------------------------------


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _serve(tmp_path: Path, port: int) -> subprocess.Popen:
    env = {k: v for k, v in os.environ.items() if not k.startswith("MEMNET_")}
    # MEMNET_PERSIST stays unset: the default under test.
    env.update(
        HOME=str(tmp_path),
        XDG_RUNTIME_DIR=str(tmp_path),
        MEMNET_STATE_DIR=str(tmp_path / "state"),
        MEMNET_SERVE_PORT=str(port),
        MEMNET_PERSIST_INTERVAL_MS="60000",
    )
    proc = subprocess.Popen(
        [sys.executable, "-m", "memnet", "serve", "--host", "127.0.0.1", "--port", str(port)],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
            return proc
        except OSError:
            time.sleep(0.05)
    proc.kill()
    proc.wait(30)
    raise AssertionError("serve did not start")


def _send(port: int, args: list[str], stdin: str | None = None) -> dict:
    return send_command(args, stdin=stdin, host="127.0.0.1", port=port, timeout=60, retry_s=0)


def test_kill_9_keeps_rows_and_revision_by_default(tmp_path):
    port = _free_port()
    proc = _serve(tmp_path, port)
    try:
        opened = _send(port, ["session", "open", "--map", MAP[0]])
        assert opened["exit_code"] == 0, opened
        sid = opened["stdout"].split("@SESSION:", 1)[1].strip().split("|")[0]
        for i in range(3):
            out = _send(port, ["mutate", "--session", sid, "--stdin"], _node(f"P{i}"))
            assert out["exit_code"] == 0 and f"@STAT: rev|{i + 1}" in out["stderr"], out
        proc.send_signal(signal.SIGKILL)
        proc.wait(30)
    finally:
        if proc.poll() is None:
            proc.kill()
    port = _free_port()
    proc = _serve(tmp_path, port)
    try:
        out = _send(port, ["mutate", "--session", sid, "--stdin"], _node("P3"))
        assert out["exit_code"] == 0 and "@STAT: rev|4" in out["stderr"], out
        saved = _send(
            port, ["session", "save", "--session", sid, "--file", str(tmp_path / "after.snap")]
        )
        assert "@STAT: saved|4|" in saved["stdout"], saved
    finally:
        proc.kill()
        proc.wait(30)
