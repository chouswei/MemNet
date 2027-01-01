"""Live persist worker, stage 1 (MN-REQ-06.20; MN-VER-06-S19, S20, S21).

The worker is driven one pass at a time (``run_pass``) so every check is
deterministic; the thread, watchdog and signal drain are checked on their own.
Expected bytes always come from ``write_snapshot`` of the same session.
"""

from __future__ import annotations

import errno
import hashlib
import json
import os
import random
import signal
import stat
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from memnet import persist
from memnet.exceptions import MemNetError
from memnet.mutate_gate import MutateGate
from memnet.output import capture_request_stdio
from memnet.persist import (
    MANIFEST_NAME,
    STATE_NAME,
    PersistConfig,
    PersistIO,
    PersistWorker,
    inspect_dir,
    load_config,
    recover_dir,
)
from memnet.registry import get_entry, register, remove_entry
from memnet.session import (
    close_session,
    open_session,
    purge_expired,
    set_now_override,
    set_session_limits,
    utc_now,
)
from memnet.snapshot import load_snapshot_text, write_snapshot
from session_ops_lib import MAP, Script

TESTS = Path(__file__).resolve().parent


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


def _worker(tmp_path, *, io=None, clock=None, max_rows=20000, meta_s=60, gap=0) -> PersistWorker:
    # gap=0: one pass per mutate saves (these tests do not move the clock between them).
    cfg = PersistConfig("full", tmp_path / "live", 1000, meta_s, max_rows, gap)
    w = PersistWorker(cfg, io=io, clock=clock or Clock())
    w.prepare()
    return w


def _expected(ss, tmp_path) -> bytes:
    path = tmp_path / "expected.snap"
    with capture_request_stdio(None):
        write_snapshot(ss, path)
    return path.read_bytes()


def _base(w: PersistWorker, sid: str) -> bytes:
    d = w.config.live_dir / sid
    man = json.loads((d / MANIFEST_NAME).read_text())
    return (d / man["base"]["file"]).read_bytes()


def _mutate(ss, lines):
    with capture_request_stdio(None), ss.lock(exclusive=True):
        MutateGate(ss).apply(lines, mode="mutate")


def _nodes(prefix: str, n: int) -> list[str]:
    return [f"CREATE (:PRT {{id: '{prefix}{i}', name: 'n{i}', role: 'r'}})" for i in range(n)]


def _stat(w: PersistWorker) -> dict[str, dict[str, str]]:
    out = {}
    for line in w.status_lines():
        parts = line.removeprefix("@STAT: ").split("|")
        out[parts[0]] = dict(zip(parts[1::2], parts[2::2], strict=True))
    return out


# --- config and off ------------------------------------------------------------------


def test_config_defaults_full_and_refuses_unknown_modes(monkeypatch, tmp_path):
    """MN-REQ-06.20: live persist is on unless MEMNET_PERSIST=off says otherwise."""
    for var in ("MEMNET_PERSIST", "MEMNET_PERSIST_DIR", "MEMNET_PERSIST_INTERVAL_MS"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("MEMNET_STATE_DIR", str(tmp_path))
    cfg = load_config()
    assert (cfg.mode, cfg.interval_ms, cfg.meta_s, cfg.full_max_rows) == ("full", 1000, 60, 20000)
    assert cfg.live_dir == tmp_path / "live"
    monkeypatch.setenv("MEMNET_PERSIST", "full")
    assert load_config().enabled
    for bad in ("delta", "on", "1", "fulll"):
        monkeypatch.setenv("MEMNET_PERSIST", bad)
        with pytest.raises(MemNetError) as exc:
            load_config()
        assert exc.value.code == "config_conflict"
    monkeypatch.setenv("MEMNET_PERSIST", "full")
    for bad in ("0", "-3", "x"):
        monkeypatch.setenv("MEMNET_PERSIST_INTERVAL_MS", bad)
        with pytest.raises(MemNetError):
            load_config()


def test_invalid_mode_fails_serve_start(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("MEMNET_PERSIST", "delta")
    with pytest.raises(SystemExit) as exc:
        persist.start_from_env()
    assert exc.value.code == 2


def test_off_is_zero_change(memnet_temp, monkeypatch, tmp_path):
    monkeypatch.setenv("MEMNET_PERSIST", "off")
    monkeypatch.setenv("MEMNET_STATE_DIR", str(tmp_path))
    from memnet.in_process_engine import invoke_cli

    def status() -> str:
        with capture_request_stdio(None) as (out, _err):
            invoke_cli(["session", "expire-status"])
        return out.getvalue()

    before_out = status()
    before_term = signal.getsignal(signal.SIGTERM)
    before_int = signal.getsignal(signal.SIGINT)
    assert persist.start_from_env() is None
    assert persist.install_stop_handler(object(), None) is False
    assert not [t for t in threading.enumerate() if t.name.startswith("memnet-persist")]
    assert not (tmp_path / "live").exists() and list(tmp_path.iterdir()) == []
    assert signal.getsignal(signal.SIGTERM) is before_term
    assert signal.getsignal(signal.SIGINT) is before_int
    assert persist.status_lines() == []
    assert status() == before_out and "persist" not in before_out


# --- byte-exact and layout ------------------------------------------------------------


@pytest.mark.parametrize("seed", range(6))
def test_base_is_byte_identical_to_session_save(memnet_temp, tmp_path, seed):
    ss = open_session(map_lines=list(MAP))
    script = Script(ss, random.Random(seed))
    w = _worker(tmp_path)
    for i in range(60):
        with capture_request_stdio(None):
            script.step()
        if i % 5 == 4:
            w.run_pass(force=True)
            try:
                want = _expected(ss, tmp_path)
            except MemNetError:
                continue  # unsaveable state: covered by the failure tests
            assert _base(w, ss.session_id) == want, script.trace[-6:]


def test_layout_modes_manifest_and_state(memnet_temp, tmp_path):
    ss = open_session(map_lines=list(MAP))
    _mutate(ss, _nodes("P", 4) + ["MATCH (a {id: 'P0'}), (b {id: 'P1'}) CREATE (a)-[:links]->(b)"])
    w = _worker(tmp_path)
    state = json.loads((w.config.live_dir / STATE_NAME).read_text())
    assert state["complete"] is False and state["state_format"] == 1
    w.run_pass()
    d = w.config.live_dir / ss.session_id
    man = json.loads((d / MANIFEST_NAME).read_text())
    data = (d / "base.0.snap").read_bytes()
    assert man["manifest_format"] == 1 and man["session_id"] == ss.session_id and man["gen"] == 0
    assert man["base"] == {
        "file": "base.0.snap",
        "sha256": hashlib.sha256(data).hexdigest(),
        "rows": ss.store.row_count_non_law(),
        "edges": 1,
        "bytes": len(data),
    }
    assert man["updated"].endswith("Z")
    assert sorted(os.listdir(d)) == [MANIFEST_NAME, "base.0.snap"]
    for p in (d / MANIFEST_NAME, d / "base.0.snap", w.config.live_dir / STATE_NAME):
        assert stat.S_IMODE(p.stat().st_mode) == 0o600, p
    for p in (d, w.config.live_dir):
        assert stat.S_IMODE(p.stat().st_mode) == 0o700, p
    assert json.loads((w.config.live_dir / STATE_NAME).read_text())["complete"] is True
    # A later save is generation 1 and the old base is gone.
    _mutate(ss, _nodes("Q", 1))
    w.run_pass()
    assert sorted(os.listdir(d)) == [MANIFEST_NAME, "base.1.snap"]
    assert _base(w, ss.session_id) == _expected(ss, tmp_path)


def test_base_loads_as_a_normal_snapshot(memnet_temp, tmp_path):
    ss = open_session(map_lines=list(MAP))
    _mutate(ss, _nodes("P", 3))
    w = _worker(tmp_path)
    w.run_pass()
    text = _base(w, ss.session_id).decode("utf-8")
    sid = ss.session_id
    remove_entry(sid)
    with capture_request_stdio(None):
        again = load_snapshot_text(text, keep_id=True, preserve_clocks=True)
    assert again.session_id == sid
    assert _expected(again, tmp_path) == text.encode("utf-8")


# --- dirtiness -------------------------------------------------------------------------


def test_only_dirty_sessions_are_saved(memnet_temp, tmp_path):
    clock = Clock()
    ss = open_session(map_lines=list(MAP))
    w = _worker(tmp_path, clock=clock, meta_s=60)
    w.run_pass()
    assert w.stats.flush_count == 1
    w.run_pass()
    assert w.stats.flush_count == 1, "clean session: no save"
    _mutate(ss, _nodes("P", 1))
    w.run_pass()
    assert w.stats.flush_count == 2, "rows changed"
    set_session_limits(ss, max_rows=500)
    w.run_pass()
    assert w.stats.flush_count == 3, "LIM header changed"
    ss.enable_acl()
    ss.grant_caller("w1")
    w.run_pass()
    assert w.stats.flush_count == 4, "ACL header changed"
    assert _base(w, ss.session_id) == _expected(ss, tmp_path)
    # Meta-only (a read touches modified_at): at most every META_S.
    ss.touch()
    w.run_pass()
    assert w.stats.flush_count == 4, "meta-only change waits for META_S"
    clock.t += 61
    w.run_pass()
    assert w.stats.flush_count == 5
    ss.touch()
    w.run_pass(force=True)
    assert w.stats.flush_count == 6, "flush_all forces meta"
    assert _base(w, ss.session_id) == _expected(ss, tmp_path)


# --- save gap: k x last save after a successful save ------------------------------------


class SlowIO(PersistIO):
    """A base write that takes at least 50 ms, so the gap is seconds at k=99."""

    def write_file(self, path: Path, data: bytes, kind: str) -> None:
        if kind == "base":
            time.sleep(0.05)
        super().write_file(path, data, kind)


def _gap_worker(tmp_path, monkeypatch, factor: str | None, clock) -> PersistWorker:
    """A worker built from the env, as serve start builds it."""
    monkeypatch.setenv("MEMNET_PERSIST", "full")
    monkeypatch.setenv("MEMNET_PERSIST_DIR", str(tmp_path / "live"))
    if factor is None:
        monkeypatch.delenv("MEMNET_PERSIST_SAVE_GAP_FACTOR", raising=False)
    else:
        monkeypatch.setenv("MEMNET_PERSIST_SAVE_GAP_FACTOR", factor)
    w = PersistWorker(load_config(), io=SlowIO(), clock=clock)
    w.prepare()
    return w


def test_dirty_session_waits_k_times_its_last_save(memnet_temp, tmp_path, monkeypatch):
    clock = Clock()
    ss = open_session(map_lines=list(MAP))
    w = _gap_worker(tmp_path, monkeypatch, None, clock)  # default k = 99
    t0 = clock.t
    w.run_pass()
    assert w.stats.flush_count == 1, "first save is not delayed"
    last_ms = int(_stat(w)["persist_flush"]["last_ms"])
    assert last_ms >= 50
    # gap = 99 x save_s, save_s in [last_ms, last_ms + 1) ms
    lo, hi = 99 * last_ms / 1000.0, 99 * (last_ms + 1) / 1000.0
    _mutate(ss, _nodes("P", 2))
    w.run_pass()
    assert w.stats.flush_count == 1, "dirty inside the gap: not saved"
    clock.t = t0 + lo - 0.01
    w.run_pass()
    assert w.stats.flush_count == 1, "still inside the gap"
    stat = _stat(w)["persist"]
    assert stat["dirty"] == "1" and int(stat["lag_ms_max"]) > 0, "waiting session counts as dirty"
    clock.t = t0 + hi + 0.01
    w.run_pass()
    assert w.stats.flush_count == 2, "saved once past the gap"
    assert _base(w, ss.session_id) == _expected(ss, tmp_path)
    assert _stat(w)["persist"]["dirty"] == "0"


def test_drain_and_force_ignore_the_gap(memnet_temp, tmp_path, monkeypatch):
    clock = Clock()
    ss = open_session(map_lines=list(MAP))
    w = _gap_worker(tmp_path, monkeypatch, "99", clock)
    w.run_pass()
    _mutate(ss, _nodes("P", 2))
    w.run_pass()
    assert w.stats.flush_count == 1, "inside the gap"
    w.run_pass(force=True)
    assert w.stats.flush_count == 2, "force saves inside the gap"
    assert _base(w, ss.session_id) == _expected(ss, tmp_path)
    _mutate(ss, _nodes("Q", 2))
    w.run_pass()
    assert w.stats.flush_count == 2, "the forced save opened a new gap"
    w.flush_all()
    assert w.stats.flush_count == 3, "flush_all (SIGTERM drain) saves inside the gap"
    assert _base(w, ss.session_id) == _expected(ss, tmp_path)


def test_gap_factor_zero_is_interval_only(memnet_temp, tmp_path, monkeypatch):
    clock = Clock()
    ss = open_session(map_lines=list(MAP))
    w = _gap_worker(tmp_path, monkeypatch, "0", clock)
    w.run_pass()
    _mutate(ss, _nodes("P", 2))
    w.run_pass()
    assert w.stats.flush_count == 2, "k=0: next pass saves"
    assert _base(w, ss.session_id) == _expected(ss, tmp_path)


def test_bad_gap_factor_fails_start(memnet_temp, tmp_path, monkeypatch):
    monkeypatch.setenv("MEMNET_PERSIST", "full")
    monkeypatch.setenv("MEMNET_PERSIST_DIR", str(tmp_path / "live"))
    for bad in ("-1", "x", "1.5", "99s"):
        monkeypatch.setenv("MEMNET_PERSIST_SAVE_GAP_FACTOR", bad)
        with pytest.raises(MemNetError) as exc:
            load_config()
        assert exc.value.code == "config_conflict", bad
        with pytest.raises(SystemExit) as stop:
            persist.start_from_env()
        assert stop.value.code == 2, bad
    assert persist.active_worker() is None


# --- the session lock is not held off the capture --------------------------------------


def _held_elsewhere(lock) -> bool:
    """True when another thread cannot take ``lock`` right now."""
    got: list[bool] = []

    def probe() -> None:
        ok = lock.acquire(blocking=False)
        if ok:
            lock.release()
        got.append(ok)

    t = threading.Thread(target=probe)
    t.start()
    t.join()
    return not got[0]


def test_lock_is_free_during_emit_and_io(memnet_temp, tmp_path, monkeypatch):
    ss = open_session(map_lines=list(MAP))
    _mutate(ss, _nodes("P", 3))
    entry = get_entry(ss.session_id)
    seen: list[tuple[str, bool]] = []  # every observation, in order
    import memnet.snapshot as snapshot

    real_emit = snapshot.snapshot_text_from_view
    real_capture = snapshot.capture_view

    def emit(view, *, warn=True):
        seen.append(("emit", _held_elsewhere(entry.lock)))
        return real_emit(view, warn=warn)

    def capture(s):
        seen.append(("capture", _held_elsewhere(entry.lock)))
        return real_capture(s)

    class ProbeIO(PersistIO):
        def step(self, name: str) -> None:
            seen.append((name, _held_elsewhere(entry.lock)))

    monkeypatch.setattr(snapshot, "snapshot_text_from_view", emit)
    monkeypatch.setattr(snapshot, "capture_view", capture)
    w = _worker(tmp_path, io=ProbeIO())
    seen.clear()
    w.run_pass()
    names = [n for n, _ in seen]
    assert names.count("capture") == 1 and names.count("emit") == 1, names
    assert {"base_write", "base_fsync", "base_rename", "manifest_rename"} <= set(names)
    assert dict(seen)["capture"] is True, "capture runs under the session lock"
    held = [n for n, h in seen if h and n != "capture"]
    assert held == [], f"session lock held during {held}"


def test_write_during_save_is_not_blocked(memnet_temp, tmp_path, monkeypatch):
    """A mutate issued while the worker emits completes before the emit ends."""
    ss = open_session(map_lines=list(MAP))
    _mutate(ss, _nodes("P", 3))
    import memnet.snapshot as snapshot

    real_emit = snapshot.snapshot_text_from_view
    done: list[float] = []

    def slow_emit(view, *, warn=True):
        t = threading.Thread(target=lambda: (_mutate(ss, _nodes("W", 1)), done.append(1)))
        t.start()
        t.join(5)
        assert done, "the mutate waited on the worker"
        return real_emit(view, warn=warn)

    monkeypatch.setattr(snapshot, "snapshot_text_from_view", slow_emit)
    w = _worker(tmp_path)
    w.run_pass()
    assert b"W0" not in _base(w, ss.session_id), "base is the captured state"
    monkeypatch.setattr(snapshot, "snapshot_text_from_view", real_emit)
    w.run_pass()
    assert _base(w, ss.session_id) == _expected(ss, tmp_path)


def test_busy_lock_backs_off_then_blocks_once(memnet_temp, tmp_path, monkeypatch):
    monkeypatch.setattr(persist, "CAPTURE_BLOCK_TIMEOUT_S", 0.2)
    ss = open_session(map_lines=list(MAP))
    entry = get_entry(ss.session_id)
    w = _worker(tmp_path)
    hold, release = threading.Event(), threading.Event()

    def holder():
        with entry.lock:
            hold.set()
            release.wait(10)

    t = threading.Thread(target=holder)
    t.start()
    hold.wait()
    for i in range(4):
        t0 = time.perf_counter()
        w.run_pass()
        assert time.perf_counter() - t0 < 0.15, "try-lock never waits"
        assert w._states[ss.session_id].misses == i + 1
    t0 = time.perf_counter()
    w.run_pass()
    assert time.perf_counter() - t0 >= 0.19, "fifth miss: one blocking acquire with a timeout"
    assert w.stats.flush_count == 0
    release.set()
    t.join()
    w.run_pass()
    assert w.stats.flush_count == 1 and w._states[ss.session_id].misses == 0


# --- failures keep RAM and the previous files (S21) -----------------------------------

WRITE_STEPS = (
    "base_write",
    "base_fsync",
    "base_rename",
    "base_dirsync",
    "manifest_write",
    "manifest_fsync",
    "manifest_rename",
    "manifest_dirsync",
)


class FaultIO(PersistIO):
    def __init__(self) -> None:
        self.fault: tuple[str, int] | None = None

    def step(self, name: str) -> None:
        if self.fault and self.fault[0] == name:
            raise OSError(self.fault[1], os.strerror(self.fault[1]))


@pytest.mark.parametrize("err", [errno.ENOSPC, errno.EIO])
@pytest.mark.parametrize("step", WRITE_STEPS)
def test_io_error_keeps_previous_files_and_ram(memnet_temp, tmp_path, step, err):
    clock = Clock()
    io = FaultIO()
    ss = open_session(map_lines=list(MAP))
    _mutate(ss, _nodes("P", 2))
    w = _worker(tmp_path, io=io, clock=clock)
    w.run_pass()
    d = w.config.live_dir / ss.session_id
    before = {n: (d / n).read_bytes() for n in os.listdir(d)}
    _mutate(ss, _nodes("Q", 2))
    io.fault = (step, err)
    w.run_pass()
    st = w._states[ss.session_id]
    code = errno.errorcode[err]
    if step == "manifest_dirsync":
        # Rename done: the new generation is named; only the dir fsync failed.
        assert inspect_dir(d, ss.session_id).trusted
    else:
        assert {n: (d / n).read_bytes() for n in os.listdir(d)} == before, "previous files intact"
    assert not [n for n in os.listdir(d) if n.endswith(".tmp")], "tmp removed"
    assert st.failed == code and w.stats.fail == 1 and w.stats.last_fail == code
    health = _stat(w)["persist_health"]
    assert health["failed_sessions"] == "1"
    # RAM is authoritative and still writable.
    rows = ss.store.row_count_non_law()
    _mutate(ss, _nodes("R", 1))
    assert ss.store.row_count_non_law() == rows + 1, "writes still accepted"
    # Backoff: 1 s, then 2 s, ... while the fault lasts.
    w.run_pass()
    assert w.stats.fail == 1, "no retry inside the backoff"
    clock.t += 1.01
    w.run_pass()
    assert w.stats.fail == 2 and st.backoff_s == 2.0
    # The fault clears: the next try saves the current RAM state.
    io.fault = None
    clock.t += 2.01
    w.run_pass()
    assert st.failed is None and _base(w, ss.session_id) == _expected(ss, tmp_path)
    assert sorted(os.listdir(d)) == sorted([MANIFEST_NAME, f"base.{st.gen}.snap"])


def test_backoff_caps_at_sixty_seconds(memnet_temp, tmp_path):
    clock = Clock()
    io = FaultIO()
    io.fault = ("base_write", errno.ENOSPC)
    open_session(map_lines=list(MAP))
    w = _worker(tmp_path, io=io, clock=clock)
    seen = []
    for _ in range(9):
        w.run_pass()
        st = next(iter(w._states.values()))
        seen.append(st.backoff_s)
        clock.t += st.backoff_s + 0.01
    assert seen == [1.0, 2.0, 4.0, 8.0, 16.0, 32.0, 60.0, 60.0, 60.0]


def test_unsaveable_session_is_failed_not_fatal(memnet_temp, tmp_path, monkeypatch):
    ss = open_session(map_lines=list(MAP))
    other = open_session(map_lines=list(MAP))
    import memnet.snapshot as snapshot

    real = snapshot.snapshot_text_from_view

    def refuse(view, *, warn=True):
        if view.meta.session_id == ss.session_id:
            raise MemNetError("snapshot_unsaveable", "reload mismatch")
        return real(view, warn=warn)

    monkeypatch.setattr(snapshot, "snapshot_text_from_view", refuse)
    w = _worker(tmp_path)
    w.run_pass()
    assert w._states[ss.session_id].failed == "snapshot_unsaveable"
    assert w.stats.last_fail == "snapshot_unsaveable"
    assert not (w.config.live_dir / ss.session_id / MANIFEST_NAME).exists()
    assert _base(w, other.session_id) == _expected(other, tmp_path), "other sessions persist"
    assert json.loads((w.config.live_dir / STATE_NAME).read_text())["complete"] is False


def test_complete_clears_while_a_persisted_session_fails(memnet_temp, tmp_path, monkeypatch):
    """A session that saved once and then fails makes STATE complete=false until it saves again."""
    ss = open_session(map_lines=list(MAP))
    import memnet.snapshot as snapshot

    w = _worker(tmp_path)
    w.run_pass()
    state_path = w.config.live_dir / STATE_NAME
    assert json.loads(state_path.read_text())["complete"] is True
    real = snapshot.snapshot_text_from_view
    broken = {"on": True}

    def refuse(view, *, warn=True):
        if broken["on"]:
            raise MemNetError("snapshot_unsaveable", "reload mismatch")
        return real(view, warn=warn)

    monkeypatch.setattr(snapshot, "snapshot_text_from_view", refuse)
    w._states[ss.session_id].last_cc = -1  # force dirty
    w.run_pass(force=True)
    assert w._states[ss.session_id].failed == "snapshot_unsaveable"
    assert json.loads(state_path.read_text())["complete"] is False
    broken["on"] = False
    w._states[ss.session_id].next_try_mono = 0.0
    w.run_pass(force=True)
    assert w._states[ss.session_id].failed is None
    assert json.loads(state_path.read_text())["complete"] is True


def test_real_small_file_limit_efbig(tmp_path):
    """Real IO, no injection: RLIMIT_FSIZE makes the base write fail with EFBIG."""
    code = r"""
import os, resource, signal, sys, json
from pathlib import Path
signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
from memnet.mutate_gate import MutateGate
from memnet.persist import PersistConfig, PersistWorker
from memnet.session import open_session
from memnet.output import capture_request_stdio
live = Path(sys.argv[1])
w = PersistWorker(PersistConfig("full", live, 1000, 60, 20000, 0))
w.prepare()
ss = open_session(map_lines=["SCHEMA PRT ; fields=id name role"])
w.run_pass()
first = sorted(os.listdir(live / ss.session_id))
with capture_request_stdio(None):
    lines = [f"CREATE (:PRT {{id: 'P{i}', name: '{'x'*200}', role: 'r'}})" for i in range(40)]
    MutateGate(ss).apply(lines, mode="mutate")
resource.setrlimit(resource.RLIMIT_FSIZE, (4096, 4096))
w.run_pass()
st = w._states[ss.session_id]
print(json.dumps({"first": first, "after": sorted(os.listdir(live / ss.session_id)),
                  "failed": st.failed, "rows": ss.store.row_count_non_law()}))
"""
    env = {k: v for k, v in os.environ.items() if not k.startswith("MEMNET_")}
    env["HOME"] = str(tmp_path)
    out = subprocess.run(
        [sys.executable, "-c", code, str(tmp_path / "live")],
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    got = json.loads(out.stdout.strip().splitlines()[-1])
    assert got["failed"] == "EFBIG"
    assert got["after"] == got["first"], "previous files intact, tmp removed"
    assert got["rows"] == 40, "RAM kept the writes"


# --- crash at every step recovers (S19) -----------------------------------------------

CRASH_POINTS = [(s, 1) for s in WRITE_STEPS] + [("cleanup", 1), ("cleanup", 2)]


@pytest.mark.parametrize("step,occurrence", CRASH_POINTS)
def test_crash_at_every_step_recovers(memnet_temp, tmp_path, step, occurrence):
    live, out = tmp_path / "live", tmp_path / "out"
    out.mkdir()
    env = {k: v for k, v in os.environ.items() if not k.startswith("MEMNET_")}
    env["HOME"] = str(tmp_path)
    env["PYTHONPATH"] = str(TESTS)
    proc = subprocess.run(
        [
            sys.executable,
            str(TESTS / "persist_crash_child.py"),
            str(live),
            str(out),
            step,
            str(occurrence),
        ],
        env=env,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 17, (step, proc.stderr[-2000:])
    sid = (out / "sid").read_text()
    d = live / sid
    a, b = (out / "A.snap").read_bytes(), (out / "B.snap").read_bytes()
    reading = recover_dir(PersistIO(), d, sid)
    assert reading.trusted, step
    got = _base_of(d)
    assert got in (a, b), step
    # Durable order: once the MANIFEST rename happened the new state is the one named.
    if step in ("manifest_dirsync", "cleanup"):
        assert got == b
    names = sorted(os.listdir(d))
    assert names == sorted([MANIFEST_NAME, f"base.{reading.gen}.snap"]), names
    again = recover_dir(PersistIO(), d, sid)
    assert (again.trusted, again.gen, again.sha256) == (True, reading.gen, reading.sha256)
    assert sorted(os.listdir(d)) == names, "second recovery is a no-op"
    assert again.max_gen_seen == reading.gen
    with capture_request_stdio(None):
        ss = load_snapshot_text(got.decode("utf-8"), keep_id=True, preserve_clocks=True)
    assert _expected(ss, tmp_path) == got
    # The next start persists the session over the recovered dir, at a fresh generation.
    w = _worker(tmp_path)
    w.run_pass()
    assert _base(w, sid) == got
    assert inspect_dir(d, sid).gen > reading.gen


def _base_of(d: Path) -> bytes:
    man = json.loads((d / MANIFEST_NAME).read_text())
    return (d / man["base"]["file"]).read_bytes()


# --- torn and corrupt files ------------------------------------------------------------


def _persisted(tmp_path):
    ss = open_session(map_lines=list(MAP))
    _mutate(ss, _nodes("P", 6))
    w = _worker(tmp_path)
    w.run_pass()
    return ss, w, w.config.live_dir / ss.session_id


@pytest.mark.parametrize("cut", [0, 1, 17, -40, -1])
def test_torn_base_is_never_trusted_and_is_overwritten(memnet_temp, tmp_path, cut):
    ss, w, d = _persisted(tmp_path)
    data = (d / "base.0.snap").read_bytes()
    (d / "base.0.snap").write_bytes(data[: cut if cut >= 0 else len(data) + cut])
    assert not inspect_dir(d, ss.session_id).trusted
    assert recover_dir(PersistIO(), d, ss.session_id).trusted is False
    assert sorted(os.listdir(d)) == [MANIFEST_NAME, "base.0.snap"], "untrusted: left for the save"
    w2 = _worker(tmp_path / "x")  # a fresh process over the same live dir
    w2.config = w.config
    w2._states.clear()
    w2.run_pass()
    assert sorted(os.listdir(d)) == [MANIFEST_NAME, "base.1.snap"]
    assert _base(w2, ss.session_id) == _expected(ss, tmp_path)


@pytest.mark.parametrize(
    "garbage",
    [
        b"",
        b"{",
        b"[]",
        b'{"manifest_format": 9}',
        b'{"manifest_format":1,"session_id":"other","gen":0}',
    ],
)
def test_garbage_manifest_is_not_trusted(memnet_temp, tmp_path, garbage):
    ss, w, d = _persisted(tmp_path)
    (d / MANIFEST_NAME).write_bytes(garbage)
    assert not inspect_dir(d, ss.session_id).trusted
    w.run_pass(force=True)  # clean in RAM: the worker does not re-save on its own
    _mutate(ss, _nodes("Z", 1))
    w.run_pass()
    assert inspect_dir(d, ss.session_id).trusted and _base(w, ss.session_id) == _expected(
        ss, tmp_path
    )


def test_sha_mismatch_is_not_trusted(memnet_temp, tmp_path):
    ss, w, d = _persisted(tmp_path)
    man = json.loads((d / MANIFEST_NAME).read_text())
    man["base"]["sha256"] = "0" * 64
    (d / MANIFEST_NAME).write_text(json.dumps(man))
    assert not inspect_dir(d, ss.session_id).trusted


# --- start-up handling of the live dir -------------------------------------------------


def test_startup_sets_aside_unregistered_dirs_and_is_idempotent(memnet_temp, tmp_path):
    ss, w, d = _persisted(tmp_path)
    sid = ss.session_id
    (d / "base.0.snap.tmp").write_bytes(b"junk")
    (d / "base.7.snap").write_bytes(b"junk")
    junk = w.config.live_dir / "mn_fakeempty"
    junk.mkdir()
    (junk / "base.0.snap.tmp").write_bytes(b"x")
    gone = w.config.live_dir / "mn_fakegone"
    gone.mkdir()
    (gone / MANIFEST_NAME).write_text("{}")
    w2 = _worker(tmp_path)
    assert sorted(os.listdir(d)) == [MANIFEST_NAME, "base.0.snap"], "orphans removed at start"
    assert not junk.exists(), "no MANIFEST: nothing to keep"
    aside = [n for n in os.listdir(w.config.live_dir) if n.startswith("mn_fakegone.stale.")]
    assert len(aside) == 1 and not gone.exists(), "a MANIFEST dir is renamed, never deleted"
    listing = sorted(os.listdir(w.config.live_dir))
    _worker(tmp_path)
    assert sorted(os.listdir(w.config.live_dir)) == listing, "second start is a no-op"
    w2.run_pass()
    assert inspect_dir(d, sid).gen == 8, "next generation is past every file seen"


# --- removal (S21) ----------------------------------------------------------------------


def test_close_expire_and_evict_remove_the_live_dir(memnet_temp, tmp_path, monkeypatch):
    a = open_session(map_lines=list(MAP))
    b = open_session(map_lines=list(MAP), ttl_minutes=1)
    w = _worker(tmp_path)
    w.run_pass()
    live = w.config.live_dir
    assert (live / a.session_id).is_dir() and (live / b.session_id).is_dir()
    close_session(a.session_id)
    w.run_pass()
    assert not (live / a.session_id).exists()
    from datetime import timedelta

    set_now_override(utc_now() + timedelta(minutes=5))
    purge_expired()
    w.run_pass()
    assert not (live / b.session_id).exists()
    assert w.stats.removed == 2


def test_evict_removes_the_live_dir(memnet_temp, tmp_path, monkeypatch):
    monkeypatch.setenv("MEMNET_MAX_SESSIONS", "1")
    monkeypatch.setenv("MEMNET_EXPIRE_SNAPSHOT_DIR", str(tmp_path / "exp"))
    a = open_session(map_lines=list(MAP))
    w = _worker(tmp_path)
    w.run_pass()
    b = open_session(map_lines=list(MAP))  # evicts a
    assert get_entry(a.session_id) is None
    w.run_pass()
    assert not (w.config.live_dir / a.session_id).exists()
    assert (w.config.live_dir / b.session_id).is_dir()


def test_reload_same_sid_is_persisted_again(memnet_temp, tmp_path):
    ss = open_session(map_lines=list(MAP))
    _mutate(ss, _nodes("P", 2))
    sid = ss.session_id
    w = _worker(tmp_path)
    w.run_pass()
    text = _base(w, sid).decode("utf-8")
    close_session(sid)
    w.run_pass()
    assert not (w.config.live_dir / sid).exists()
    with capture_request_stdio(None):
        again = load_snapshot_text(text, keep_id=True)
    w.run_pass()
    assert _base(w, sid) == _expected(again, tmp_path)
    # Replaced between passes (close + keep_id load, no pass in between).
    close_session(sid)
    with capture_request_stdio(None):
        third = load_snapshot_text(text, keep_id=True)
    _mutate(third, _nodes("T", 1))
    w.run_pass()
    assert _base(w, sid) == _expected(third, tmp_path)


def test_close_during_save_removes_the_dir(memnet_temp, tmp_path, monkeypatch):
    ss = open_session(map_lines=list(MAP))
    sid = ss.session_id
    import memnet.snapshot as snapshot

    real = snapshot.snapshot_text_from_view

    def emit_and_close(view, *, warn=True):
        t = threading.Thread(target=close_session, args=(sid,))
        t.start()
        t.join(5)
        assert get_entry(sid) is None, "close was not blocked by the save"
        return real(view, warn=warn)

    monkeypatch.setattr(snapshot, "snapshot_text_from_view", emit_and_close)
    w = _worker(tmp_path)
    w.run_pass()
    assert not (w.config.live_dir / sid).exists(), "no dir resurrected for a closed session"
    assert sid not in w._states


# --- oversize, unsafe, status, watchdog -------------------------------------------------


def test_oversize_writes_skipped_manifest_once(memnet_temp, tmp_path, capfd):
    ss = open_session(map_lines=list(MAP))
    _mutate(ss, _nodes("P", 2))
    w = _worker(tmp_path, max_rows=3)
    w.run_pass()
    _mutate(ss, _nodes("Q", 3))
    w.run_pass()
    w.run_pass()
    d = w.config.live_dir / ss.session_id
    man = json.loads((d / MANIFEST_NAME).read_text())
    assert man["skipped"] == "oversize" and "base" not in man and man["rows"] == 5
    assert os.listdir(d) == [MANIFEST_NAME], "old base removed"
    err = capfd.readouterr().err
    assert err.count("@WRN: persist_oversize|") == 1 and ss.session_id not in err
    assert _stat(w)["persist"]["oversize"] == "1"
    assert json.loads((w.config.live_dir / STATE_NAME).read_text())["complete"] is True


def test_unsafe_sid_is_counted_not_written(memnet_temp, tmp_path):
    ss = open_session(map_lines=list(MAP))
    entry = get_entry(ss.session_id)
    remove_entry(ss.session_id)
    entry.meta.session_id = "../fake"
    register("../fake", entry)
    w = _worker(tmp_path)
    w.run_pass()
    assert os.listdir(w.config.live_dir) == [STATE_NAME]
    assert _stat(w)["persist"]["unsafe"] == "1"


def test_status_lines_shape_and_no_sids(memnet_temp, tmp_path):
    clock = Clock()
    ss = open_session(map_lines=list(MAP))
    w = _worker(tmp_path, clock=clock)
    w.run_pass()
    lines = w.status_lines()
    assert lines[0].startswith(
        "@STAT: persist|mode|full|sessions|1|dirty|0|lag_ms_max|0|oversize|0"
    )
    assert lines[1].startswith("@STAT: persist_flush|count|1|last_ms|")
    assert "|fail|0|last_fail|-" in lines[1]
    assert lines[2].startswith(
        "@STAT: persist_health|failed_sessions|0|lag_alert|0|thread_restarts|0|complete|1"
    )
    assert all(ss.session_id not in line for line in lines)
    # Lag: dirty and failing for over 60 s raises the alert count.
    w.io = FaultIO()
    w.io.fault = ("base_write", errno.EIO)
    _mutate(ss, _nodes("P", 1))
    w.run_pass()
    clock.t += 61
    s = _stat(w)
    assert s["persist"]["dirty"] == "1" and int(s["persist"]["lag_ms_max"]) >= 61000
    assert s["persist_health"]["lag_alert"] == "1"


def test_mcp_serve_status_parses_persist_lines():
    from memnet_mcp.server import _persist_from_stat

    out = (
        "@STAT: save_on_expire|0|-\n"
        "@STAT: persist|mode|full|sessions|2|dirty|0|lag_ms_max|0|oversize|0|unsafe|0\n"
    )
    assert _persist_from_stat(out) == {
        "persist": {
            "mode": "full",
            "sessions": "2",
            "dirty": "0",
            "lag_ms_max": "0",
            "oversize": "0",
            "unsafe": "0",
        }
    }
    assert _persist_from_stat("@STAT: save_on_expire|0|-\n") == {}


@pytest.mark.filterwarnings("ignore::pytest.PytestUnhandledThreadExceptionWarning")
def test_thread_and_watchdog_restart(memnet_temp, tmp_path, monkeypatch):
    # gap=0: this checks the restart, not save spacing. With the default gap a slow
    # first save (60 ms on a busy runner) holds the next one past the 5 s wait.
    cfg = PersistConfig("full", tmp_path / "live", 50, 60, 20000, 0)
    w = PersistWorker(cfg)
    calls = {"n": 0}
    real = w.run_pass

    def flaky(*, force=False):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("boom")
        real(force=force)

    monkeypatch.setattr(w, "run_pass", flaky)
    ss = open_session(map_lines=list(MAP))
    w.start()
    try:
        names = {t.name for t in threading.enumerate()}
        assert {"memnet-persist", "memnet-persist-watchdog"} <= names
        deadline = time.monotonic() + 5
        while w.stats.thread_restarts == 0 and time.monotonic() < deadline:
            time.sleep(0.02)
        assert w.stats.thread_restarts == 1
        _mutate(ss, _nodes("P", 1))
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            try:
                if _base(w, ss.session_id) == _expected(ss, tmp_path):
                    break
            except (OSError, KeyError, ValueError):
                pass
            time.sleep(0.02)
        assert _base(w, ss.session_id) == _expected(ss, tmp_path), (
            "restarted thread keeps persisting"
        )
    finally:
        w.stop()
    assert not w._thread.is_alive()


def test_flush_all_writes_the_last_state(memnet_temp, tmp_path):
    cfg = PersistConfig("full", tmp_path / "live", 60000, 60, 20000)
    w = PersistWorker(cfg)
    ss = open_session(map_lines=list(MAP))
    w.start()
    time.sleep(0.05)
    _mutate(ss, _nodes("P", 3))
    ss.touch()
    w.flush_all()
    assert _base(w, ss.session_id) == _expected(ss, tmp_path)
    assert not w._thread.is_alive()
