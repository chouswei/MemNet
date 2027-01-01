"""MN-REQ-14.5: opt-in per-session raised record cap (MEMNET_MAX_ROWS_RAISED).

Driven through the CLI argv (``session set-limits --raise-rows``), the mutate gate, the
snapshot save/load path and the persist worker. Scale is small through env overrides; the
linearity test runs the real 10,000 and 50,000 sizes.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from memnet.config import Caps, effective_max_rows
from memnet.exceptions import MemNetError
from memnet.in_process_engine import run_argv
from memnet.mutate_gate import MutateGate
from memnet.output import capture_request_stdio
from memnet.persist import MANIFEST_NAME, PersistConfig, PersistWorker
from memnet.registry import get_entry
from memnet.session import open_session, reset_registry, set_session_limits
from memnet.snapshot import load_snapshot, load_snapshot_text, write_snapshot
from session_ops_lib import MAP


def _env(monkeypatch, rows="50", raised="500"):
    monkeypatch.setenv("MEMNET_MAX_ROWS", rows)
    if raised is None:
        monkeypatch.delenv("MEMNET_MAX_ROWS_RAISED", raising=False)
    else:
        monkeypatch.setenv("MEMNET_MAX_ROWS_RAISED", raised)
    monkeypatch.setenv("MEMNET_DEBUG_SESSION_BYTES", "0")


def _nodes(prefix: str, n: int) -> list[str]:
    return [f"CREATE (:PRT {{id: '{prefix}{i}', name: 'n{i}', role: 'r'}})" for i in range(n)]


def _mutate(ss, lines):
    with capture_request_stdio(None), ss.lock(exclusive=True):
        MutateGate(ss).apply(lines, mode="mutate")


def _fill(ss, prefix: str, n: int, batch: int = 40) -> None:
    for start in range(0, n, batch):
        _mutate(ss, _nodes(f"{prefix}{start}_", min(batch, n - start)))


def _rows(ss) -> int:
    return ss.store.row_count_non_law()


def _raise(ss, **kw):
    ss_lock = ss.lock(exclusive=True)
    with ss_lock:
        set_session_limits(ss, raise_rows=True, **kw)


def test_opted_in_session_passes_normal_cap_while_normal_session_is_refused(
    memnet_temp, monkeypatch
):
    _env(monkeypatch)
    normal = open_session(map_lines=list(MAP))
    raised = open_session(map_lines=list(MAP))
    _raise(raised)
    _fill(normal, "N", 50)
    with pytest.raises(MemNetError) as exc:
        _mutate(normal, _nodes("X", 1))
    assert "rows|51/50" in str(exc.value)
    _fill(raised, "R", 200)
    assert _rows(raised) == 200 and _rows(normal) == 50


def test_override_below_ceiling_tightens_a_raised_session(memnet_temp, monkeypatch):
    _env(monkeypatch)
    ss = open_session(map_lines=list(MAP))
    _raise(ss, max_rows=80)
    _fill(ss, "R", 80)
    with pytest.raises(MemNetError):
        _mutate(ss, _nodes("X", 1))
    with pytest.raises(MemNetError) as exc:
        _raise(ss, max_rows=501)
    assert exc.value.code == "limit_out_of_range"


def test_batch_crossing_raised_cap_is_refused_whole(memnet_temp, monkeypatch):
    _env(monkeypatch)
    ss = open_session(map_lines=list(MAP))
    _raise(ss)
    _fill(ss, "R", 480)
    with pytest.raises(MemNetError):
        _mutate(ss, _nodes("B", 21))  # 480 + 21 > 500
    assert _rows(ss) == 480
    _mutate(ss, _nodes("B", 20))  # exactly to the cap is fine
    assert _rows(ss) == 500


def test_opt_in_without_a_ceiling_is_refused_and_changes_nothing(memnet_temp, monkeypatch):
    _env(monkeypatch, raised="0")
    ss = open_session(map_lines=list(MAP))
    with pytest.raises(MemNetError) as exc:
        _raise(ss)
    assert exc.value.code == "limit_out_of_range" and "MEMNET_MAX_ROWS_RAISED" in str(exc.value)
    assert ss.meta.rows_raised is False and ss.store.effective_max_rows() == 50


def test_opt_in_through_the_cli_and_limits_report(memnet_temp, monkeypatch, schema_file):
    _env(monkeypatch)
    out = run_argv(["session", "open", "--map-file", str(schema_file)])["stdout"]
    sid = out.split("@SESSION:", 1)[1].split("|", 1)[0].strip()
    ok = run_argv(["session", "set-limits", "--session", sid, "--raise-rows"])
    assert ok["exit_code"] == 0, ok["stderr"]
    assert "@STAT: max_rows|500|process,raised" in ok["stdout"]
    off = run_argv(["session", "set-limits", "--session", sid, "--no-raise-rows"])
    assert "@STAT: max_rows|50|process" in off["stdout"]


def test_opt_out_below_usage_refuses_and_drops_nothing(memnet_temp, monkeypatch):
    _env(monkeypatch)
    ss = open_session(map_lines=list(MAP))
    _raise(ss)
    _fill(ss, "R", 120)
    with pytest.raises(MemNetError) as exc, ss.lock(exclusive=True):
        set_session_limits(ss, raise_rows=False)
    assert exc.value.code == "limit_below_usage"
    assert _rows(ss) == 120 and ss.meta.rows_raised is True


def test_opt_in_persists_through_save_and_load_with_same_cap(memnet_temp, monkeypatch, tmp_path):
    _env(monkeypatch)
    ss = open_session(map_lines=list(MAP))
    _raise(ss, max_rows=300)
    _fill(ss, "R", 200)
    path = tmp_path / "s.snap"
    write_snapshot(ss, path)
    assert '"rows_raised":true' in path.read_text()
    reset_registry()
    back = load_snapshot(path)
    assert _rows(back) == 200 and back.store.effective_max_rows() == 300
    assert back.meta.rows_raised is True


def test_raised_snapshot_on_a_process_without_ceiling_refuses_the_load(
    memnet_temp, monkeypatch, tmp_path
):
    _env(monkeypatch)
    ss = open_session(map_lines=list(MAP))
    _raise(ss)
    _fill(ss, "R", 120)
    path = tmp_path / "s.snap"
    write_snapshot(ss, path)
    reset_registry()
    _env(monkeypatch, raised="0")
    with pytest.raises(MemNetError) as exc:
        load_snapshot(path)
    assert "rows|" in str(exc.value)


def _worker(tmp_path, full_max_rows: int) -> PersistWorker:
    cfg = PersistConfig("full", tmp_path / "live", 1000, 60, full_max_rows, 0)
    w = PersistWorker(cfg, clock=lambda: 1000.0)
    w.prepare()
    return w


def _manifest(w: PersistWorker, ss) -> dict:
    return json.loads((w.config.live_dir / ss.session_id / MANIFEST_NAME).read_text())


def test_raised_session_over_full_snapshot_limit_is_persisted_and_restores(
    memnet_temp, monkeypatch, tmp_path
):
    _env(monkeypatch)
    normal = open_session(map_lines=list(MAP))
    raised = open_session(map_lines=list(MAP))
    _raise(raised, max_rows=300)
    _fill(normal, "N", 40)
    _fill(raised, "R", 150)
    w = _worker(tmp_path, full_max_rows=30)  # both sessions are over the guard limit
    w.run_pass()
    assert _manifest(w, normal).get("skipped") == "oversize"
    man = _manifest(w, raised)
    assert "skipped" not in man and man["base"]["rows"] >= 150
    base = (w.config.live_dir / raised.session_id / man["base"]["file"]).read_text()
    reset_registry()
    back = load_snapshot_text(base, keep_id=True)
    assert _rows(back) == 150 and back.store.effective_max_rows() == 300


def test_raised_session_is_kept_after_further_writes_past_the_limit(
    memnet_temp, monkeypatch, tmp_path
):
    _env(monkeypatch)
    ss = open_session(map_lines=list(MAP))
    _raise(ss)
    w = _worker(tmp_path, full_max_rows=30)
    for i in range(4):
        _fill(ss, f"R{i}", 30)
        w.run_pass()
    assert "skipped" not in _manifest(w, ss) and get_entry(ss.session_id) is not None


_SMALL, _LARGE, _MAX_RATIO = 10_000, 50_000, 10.0


def _opted_in_snapshot(rows: int, path: Path) -> Path:
    from memnet.models import Record

    ss = open_session(map_lines=["SCHEMA PRT ; fields=id name role"])
    _raise(ss)
    nodes = rows // 2
    hids: list[str] = []
    for i in range(nodes):
        rec = Record(tag="PRT", fields={"id": f"P{i}", "name": f"n{i}", "role": "r"})
        ss.store.upsert(rec)
        hids.append(rec.hid)
    ss.relations.add("links")
    for i in range(rows - nodes):
        ss.store.upsert(
            Record(
                tag="EDG",
                fields={
                    "id": f"E{i + 1}",
                    "src": hids[i % nodes],
                    "relation": "links",
                    "dist": hids[(i * 7 + 1) % nodes],
                    "at": "",
                    "attrs": "",
                    "recycle": "persistent",
                },
            )
        )
    write_snapshot(ss, path)
    return path


def _best_load(path: Path, runs: int = 3) -> float:
    best = float("inf")
    for _ in range(runs):
        reset_registry()
        t0 = time.perf_counter()
        loaded = load_snapshot(path)
        best = min(best, time.perf_counter() - t0)
    assert loaded.meta.rows_raised is True
    return best


def test_raised_snapshot_load_is_linear(memnet_temp, monkeypatch, tmp_path):
    _env(monkeypatch, rows="5000", raised="50000")
    small = _opted_in_snapshot(_SMALL, tmp_path / "small.snap")
    large = _opted_in_snapshot(_LARGE, tmp_path / "large.snap")
    _best_load(small, runs=1)
    t_small, t_large = _best_load(small), _best_load(large)
    ratio = t_large / t_small
    print(f"load {_LARGE} rows {t_large:.3f}s, {_SMALL} rows {t_small:.3f}s, ratio {ratio:.2f}")
    assert ratio <= _MAX_RATIO, f"{ratio:.1f} > {_MAX_RATIO}"
    reset_registry()
    big = load_snapshot(large)
    assert _rows(big) == _LARGE


def test_default_ceiling_is_10000_for_opted_in_sessions_only(memnet_temp, monkeypatch):
    """MN-REQ-20.6: unset ceiling = 10000; the normal cap stays 5000; bytes cap unchanged."""
    monkeypatch.delenv("MEMNET_MAX_ROWS", raising=False)
    monkeypatch.delenv("MEMNET_MAX_ROWS_RAISED", raising=False)
    monkeypatch.delenv("MEMNET_MAX_SESSION_BYTES", raising=False)
    monkeypatch.setenv("MEMNET_DEBUG_SESSION_BYTES", "0")
    caps = Caps()
    assert (caps.max_rows, caps.max_rows_raised, caps.max_session_bytes) == (
        5000,
        10000,
        163_840_000,
    )
    assert effective_max_rows(caps, None, False) == 5000
    assert effective_max_rows(caps, None, True) == 10000
