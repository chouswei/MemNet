"""MN-REQ-06.23 session load-report (MN-VER-06-S27)."""

from __future__ import annotations

import asyncio
import json

import pytest
from typer.testing import CliRunner

from doc_gate_lib import running_serve
from memnet.cli import app
from memnet.mutate_gate import MutateGate
from memnet.registry import get_entry
from memnet.session import open_session

runner = CliRunner()


def _report() -> dict:
    res = runner.invoke(app, ["session", "load-report"])
    assert res.exit_code == 0, res.output
    return json.loads(res.stdout)


def _open_with_row(schema_file, rid: str = "T1", goal: str = "a"):
    ss = open_session(map_file=str(schema_file))
    gql = f"CREATE (:TSK {{id: '{rid}', goal: '{goal}', status: 'open'}})"
    MutateGate(ss).apply([gql], mode="add")
    return ss


def test_report_counts_sessions_rows_bytes(memnet_temp, schema_file) -> None:
    empty = _report()
    assert empty["sessions"] == 0 and empty["rows"] == 0 and empty["bytes"] == 0
    _open_with_row(schema_file)
    got = _report()
    assert got["sessions"] == 1
    assert got["rows"] >= 1
    assert got["bytes"] > 0


def test_report_headroom_derived_from_caps(memnet_temp, schema_file, monkeypatch) -> None:
    monkeypatch.setenv("MEMNET_MAX_SESSIONS", "5")
    for _ in range(2):
        open_session(map_file=str(schema_file))
    got = _report()
    assert got["caps"]["max_sessions"] == 5
    assert got["headroom"]["sessions"] == 3
    assert got["caps"]["max_rows"] > 0 and got["caps"]["max_session_bytes"] > 0


def test_report_has_no_session_ids_or_content(memnet_temp, schema_file) -> None:
    sid = _open_with_row(schema_file, goal="secretgoal").session_id
    raw = runner.invoke(app, ["session", "load-report"]).stdout
    assert sid not in raw and "mn_" not in raw
    assert "secretgoal" not in raw and "T1" not in raw
    assert len(raw) < 1024
    assert raw.count("\n") == 1


def test_report_is_a_peek_and_needs_no_session(
    memnet_temp, schema_file, monkeypatch: pytest.MonkeyPatch
) -> None:
    from memnet import admin_usage, registry

    # With no session at all, the report succeeds and does not create one.
    empty = _report()
    assert empty["ok"] is True and empty["sessions"] == 0
    assert registry.list_entries() == []

    sid = open_session(map_file=str(schema_file)).session_id
    expired_sid = open_session(map_file=str(schema_file)).session_id
    entry = get_entry(sid)
    expired = get_entry(expired_sid)
    assert entry is not None and expired is not None
    expired.meta.expires_at = "2000-01-01T00:00:00Z"
    before = entry.meta.expires_at

    def state():
        return [
            (e.meta.model_dump(), e.touch_seq, e.load_counters) for e in registry.list_entries()
        ]

    initial = state()
    # Process memory is sampled on each read and may differ between two peeks.
    samples = iter([4096, 8192])
    monkeypatch.setattr(admin_usage, "_rss_bytes", lambda: next(samples))
    first = _report()
    second = _report()
    assert first.pop("rss_bytes") == 4096
    assert second.pop("rss_bytes") == 8192
    assert first == second
    assert first["sessions"] == 2
    assert get_entry(sid) is entry and get_entry(expired_sid) is expired
    assert entry.meta.expires_at == before
    assert state() == initial


def test_report_over_serve_tcp(tmp_path) -> None:
    with running_serve(tmp_path) as svc:
        res = svc.send(["session", "load-report"])
        assert res.exit_code == 0, res.stderr
        got = json.loads(res.stdout)
        assert got["ok"] is True and got["sessions"] == 0
        assert "headroom" in got


def test_mcp_tool_returns_report(memnet_temp, monkeypatch) -> None:
    pytest.importorskip("mcp")
    monkeypatch.setenv("MEMNET_TEST_INLINE", "1")
    from memnet_mcp.server import serve_load_report

    env = json.loads(asyncio.run(serve_load_report()))
    assert env["exit_code"] == 0, env
    assert json.loads(env["stdout"])["headroom"]["sessions"] >= 0


# --- #387: the report reads published counts; no session lock, no sync, no recount ---


def _truth() -> tuple[int, int]:
    """Rows and bytes counted the old way, under each entry lock (reference only)."""
    from memnet.registry import list_entries
    from memnet.session import SessionStore, session_bytes_used

    rows = used = 0
    for entry in list_entries():
        with entry.lock:
            rows += entry.store.row_count_non_law()
            used += session_bytes_used(SessionStore.for_entry(entry))
    return rows, used


def _assert_matches_truth() -> dict:
    from memnet.admin_usage import load_report

    got = load_report()
    assert (got["rows"], got["bytes"]) == _truth()
    assert got["unavailable"] in ([], ["rss_bytes"])
    return got


def test_report_does_not_wait_on_a_held_session_lock(memnet_temp, schema_file) -> None:
    import threading

    from memnet.admin_usage import load_report

    sid = _open_with_row(schema_file).session_id
    want = _truth()
    entry = get_entry(sid)
    held, release = threading.Event(), threading.Event()
    got: list[dict] = []

    def _hold() -> None:
        with entry.lock:
            held.set()
            release.wait(10)

    holder = threading.Thread(target=_hold, daemon=True)
    holder.start()
    assert held.wait(5)
    try:
        reporter = threading.Thread(target=lambda: got.append(load_report()), daemon=True)
        reporter.start()
        reporter.join(timeout=1.0)
        assert not reporter.is_alive(), "load_report waited on a held session lock"
    finally:
        release.set()
        holder.join(5)
    assert (got[0]["sessions"], got[0]["rows"], got[0]["bytes"]) == (1, *want)


def test_report_counts_follow_creates_deletes_refusals_close(memnet_temp, schema_file) -> None:
    from memnet.exceptions import MemNetError
    from memnet.session import set_session_limits

    a = _open_with_row(schema_file, rid="A1")
    b = open_session(map_file=str(schema_file))
    assert _assert_matches_truth()["sessions"] == 2
    with b.lock(exclusive=True):
        MutateGate(b).apply(
            [f"CREATE (:TSK {{id: 'B{i}', goal: 'g', status: 'open'}})" for i in range(3)],
            mode="add",
        )
    assert _assert_matches_truth()["rows"] == 4
    res = runner.invoke(
        app,
        ["mutate", "--stdin", "--session", b.session_id],
        input="MATCH (n {id: 'B0'}) DETACH DELETE n\n",
    )
    assert res.exit_code == 0, res.output
    assert _assert_matches_truth()["rows"] == 3
    before = _truth()
    with b.lock(exclusive=True):  # a refused write rolls back: the counts do not move
        set_session_limits(b, max_rows=2)
        with pytest.raises(MemNetError):
            MutateGate(b).apply(["CREATE (:TSK {id: 'B9', goal: 'g', status: 'open'})"], mode="add")
    assert _assert_matches_truth()["rows"] == 3 and _truth() == before
    res = runner.invoke(app, ["session", "close", a.session_id])
    assert res.exit_code == 0, res.output
    got = _assert_matches_truth()
    assert got["sessions"] == 1 and got["rows"] == 2


def test_report_runs_no_lock_sync_or_recount(memnet_temp, schema_file, monkeypatch) -> None:
    from memnet import session, session_bytes
    from memnet.admin_usage import load_report
    from memnet.mem_store import MemStore

    _open_with_row(schema_file)
    _open_with_row(schema_file, rid="T2")
    want = _truth()

    def _refuse(*_a, **_k):
        raise AssertionError("load_report must not lock, sync or recount")

    monkeypatch.setattr(session.SessionStore, "lock", _refuse)
    monkeypatch.setattr(session_bytes.SessionBytes, "_sync", _refuse)
    monkeypatch.setattr(session_bytes, "full_recount_total", _refuse)
    monkeypatch.setattr(session, "session_bytes_used", _refuse)
    monkeypatch.setattr(MemStore, "row_count_non_law", _refuse)
    got = load_report()
    assert (got["sessions"], got["rows"], got["bytes"]) == (2, *want)
