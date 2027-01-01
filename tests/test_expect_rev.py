"""Expected-revision writes (MN-REQ-21.10; MN-VER-21-S10), through the product gateway.

The same case on a record, across sessions, needs records and is not covered here.
"""

from __future__ import annotations

import asyncio
import json
import shutil
import threading

import pytest

from memnet.registry import get_entry
from record_fixtures import Desk, dangling_edge, node, rename


@pytest.fixture
def desk(memnet_temp, tmp_path, monkeypatch):
    return Desk(tmp_path, monkeypatch)


def _at_rev_one(desk: Desk) -> str:
    sid = desk.open()
    desk.write(sid, node("A"))
    return sid


def _frozen(desk: Desk, sid: str) -> tuple[bytes, list[str]]:
    return desk.log_bytes(sid), desk.state_lines(sid)


def _conflict(desk: Desk, sid: str, expected: int, current: int, *flags: str) -> None:
    result = desk.commit(sid, [node("X")], "--expect-rev", str(expected), *flags)
    assert result.exit_code == 1, (result.stdout, result.stderr)
    assert f"@ERR: rev_conflict|expected={expected} current={current}" in result.stderr


@pytest.mark.parametrize("verb", ["mutate", "add"])
def test_s10_commit_at_expected_rev(desk, verb):
    sid = _at_rev_one(desk)
    result = desk.commit(sid, [node("B")], "--expect-rev", "1", verb=verb)
    assert result.exit_code == 0, result.stderr
    assert "@STAT: rev|2" in result.stderr
    assert [e["rev"] for e in desk.entries(sid)] == [1, 2]


@pytest.mark.parametrize("expected", [0, 2, 99])
def test_s10_stale_and_future_rev_refused_unchanged(desk, expected):
    sid = _at_rev_one(desk)
    before = _frozen(desk, sid)
    _conflict(desk, sid, expected, 1)
    assert _frozen(desk, sid) == before


def test_s10_two_concurrent_writers_one_wins(desk):
    sid = _at_rev_one(desk)
    gate = threading.Barrier(2)
    results: dict[str, object] = {}

    def writer(key: str) -> None:
        gate.wait(timeout=10)
        results[key] = desk.commit(sid, [node(key)], "--expect-rev", "1")

    threads = [threading.Thread(target=writer, args=(key,)) for key in ("W1", "W2")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    assert sorted(r.exit_code for r in results.values()) == [0, 1], results
    loser = next(r for r in results.values() if r.exit_code)
    assert "@ERR: rev_conflict|expected=1 current=2" in loser.stderr
    assert [e["rev"] for e in desk.entries(sid)] == [1, 2]
    winner = next(key for key, r in results.items() if r.exit_code == 0)
    assert desk.entries(sid)[-1]["changed"]["created"] == [f"n:{winner}"]


def test_s10_write_without_expect_commits(desk):
    sid = _at_rev_one(desk)
    _conflict(desk, sid, 0, 1)
    desk.write(sid, node("B"))
    assert [e["rev"] for e in desk.entries(sid)] == [1, 2]


def test_s10_dry_run_reports_conflict(desk):
    sid = _at_rev_one(desk)
    before = _frozen(desk, sid)
    _conflict(desk, sid, 0, 1, "--dry-run")
    result = desk.commit(sid, [node("B")], "--expect-rev", "1", "--dry-run")
    assert result.exit_code == 0, result.stderr
    assert _frozen(desk, sid) == before


def test_s10_persist_off_and_no_log_refused(desk):
    desk.stop_persist()
    sid = desk.open()
    state = desk.state_lines(sid)
    result = desk.commit(sid, [node("A")], "--expect-rev", "0")
    assert result.exit_code != 0
    assert "rev_unavailable" in result.stderr
    assert desk.state_lines(sid) == state
    desk.start_persist()
    # Serve start seeds a log for each session it finds (MN-REQ-20.4): drop it to get
    # persist on with no log.
    shutil.rmtree(desk.log_dir(sid))
    get_entry(sid).op_log = None
    result = desk.commit(sid, [node("A")], "--expect-rev", "0")
    assert result.exit_code != 0
    assert "rev_unavailable" in result.stderr
    assert desk.state_lines(sid) == state
    assert not desk.log_dir(sid).exists(), "a refused call must not seed a log"


def test_s10_unsettled_append_refused(desk):
    sid = _at_rev_one(desk)
    desk.io.fail = {"oplog_write"}
    assert "durable_failed" in desk.commit(sid, [node("B")]).stderr
    desk.io.fail = set()
    before = _frozen(desk, sid)
    result = desk.commit(sid, [node("C")], "--expect-rev", "1")
    assert result.exit_code != 0
    assert "durable_failed|unsettled" in result.stderr
    assert _frozen(desk, sid) == before
    desk.write(sid, node("D"))
    result = desk.commit(sid, [node("E")], "--expect-rev", "2")
    assert result.exit_code == 0, result.stderr


def test_s10_prune_stale_rev_refused(desk):
    sid = _at_rev_one(desk)
    result = desk.commit(sid, [dangling_edge("A", "E_d")], verb="add")
    assert result.exit_code == 0, result.stderr
    argv = ["housekeep", "prune", "dangling", "--apply", "--session", sid, "--expect-rev"]
    before = _frozen(desk, sid)
    refused = desk.refused([*argv, "1"], "@ERR: rev_conflict|expected=1 current=2")
    assert refused.exit_code == 1
    assert _frozen(desk, sid) == before
    done = desk.ok([*argv, "2"])
    assert "deleted 1 rows" in done.stderr
    assert [e["rev"] for e in desk.entries(sid)] == [1, 2, 3]


def test_s10_holds_after_restart_and_restore(desk):
    sid = _at_rev_one(desk)
    for number, come_back in enumerate((desk.restart, desk.restore), start=1):
        come_back(sid)
        before = _frozen(desk, sid)
        _conflict(desk, sid, number - 1, number)
        assert _frozen(desk, sid) == before
        result = desk.commit(sid, [rename("A", f"v{number}")], "--expect-rev", str(number))
        assert result.exit_code == 0, result.stderr


def test_s10_mcp_expect_rev(desk):
    pytest.importorskip("mcp")
    from memnet_mcp import server

    sid = _at_rev_one(desk)
    before = _frozen(desk, sid)
    raw = json.loads(asyncio.run(server.mutate([node("B")], expect_rev=0, session=sid)))
    assert raw["exit_code"] == 1, raw
    assert "rev_conflict|expected=0 current=1" in raw["stderr"]
    assert _frozen(desk, sid) == before
    raw = json.loads(asyncio.run(server.add([node("B")], expect_rev=1, session=sid)))
    assert raw["exit_code"] == 0, raw
