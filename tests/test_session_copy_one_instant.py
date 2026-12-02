"""A session copy equals its source at one instant while writers run (MN-REQ-01.11).

Claim under test: the copy's rows are the source's rows at a single write
boundary, and the copy's byte ledger and stale index are those of the copy's own
rows (equal to a fresh seed and a fresh build of the copy), even when writes land
on the source while the copy runs. The source lock is not held while the ledger
and stale index are cloned: a write can complete in that window, and the copy then
captures the source again with the clones taken under the lock.

Each write is one mutate of two lines: a node ``W<t>_<k>`` and an edge
``X<t>_<k>`` from it to the writer's previous node. A copy taken between the two
lines would hold one without the other.
"""

from __future__ import annotations

import sys
import threading
import time

import pytest

from memnet.housekeep import stale_counts
from memnet.in_process_engine import run_argv
from memnet.registry import remove_entry
from memnet.session_bytes import SessionBytes, ledger_for
from memnet.stale_index import StaleIndex
from test_session_copy_write_state import _assert_copy_state_is_fresh, _copy, _source

_WRITERS = 2
_COPIES = 32
_N = 3_000
_MAX_WRITES = 250  # per writer: the source stays under the 5,000-row cap


def _write(sid: str, t: int, k: int) -> None:
    prev = f"W{t}_{k - 1}" if k else "D1"
    stmt = (
        f"CREATE (:DOC {{id:'W{t}_{k}', title:'w', body:'{k}'}})\n"
        f"MATCH (a {{id:'W{t}_{k}'}}), (b {{id:'{prev}'}}) "
        f"CREATE (a)-[:contains {{id:'X{t}_{k}'}}]->(b)\n"
    )
    r = run_argv(["mutate", "--stdin", "--session", sid], stdin=stmt)
    assert r["exit_code"] == 0, r["stderr"]


def _written(ss) -> dict[int, tuple[set[int], set[int]]]:
    """Per writer, the k of its nodes and of its edges present in ``ss``."""
    out: dict[int, tuple[set[int], set[int]]] = {t: (set(), set()) for t in range(_WRITERS)}
    for rec in ss.store._by_hid.values():
        nick = rec.fields.get("id") or ""
        if nick[:1] in ("W", "X") and "_" in nick:
            t, k = nick[1:].split("_")
            out[int(t)][0 if nick[0] == "W" else 1].add(int(k))
    return out


def _assert_at_one_write_boundary(cp) -> None:
    for t, (nodes, edges) in _written(cp).items():
        assert nodes == edges, f"writer {t}: a write seen in part"
        assert nodes == set(range(len(nodes))), f"writer {t}: writes seen out of order"


def test_copies_while_writers_run_hold_the_source_at_one_write_boundary(memnet_temp):
    src = _source(n=_N)
    # Switch threads often, so writes land inside each copy's off-lock clone.
    interval = sys.getswitchinterval()
    sys.setswitchinterval(1e-4)
    stop = threading.Event()
    errors: list[BaseException] = []
    done = [0] * _WRITERS

    def writer(t: int) -> None:
        try:
            while not stop.is_set() and done[t] < _MAX_WRITES:
                _write(src.session_id, t, done[t])
                done[t] += 1
                stale_counts(src)  # a read settles the source stale index between writes
                time.sleep(0.005)  # pace: spread the writes over all the copies
        except BaseException as exc:  # noqa: BLE001 — re-raised in the test thread
            errors.append(exc)

    threads = [threading.Thread(target=writer, args=(t,)) for t in range(_WRITERS)]
    for th in threads:
        th.start()
    try:
        for _ in range(_COPIES):
            cp = _copy(src)
            try:
                _assert_at_one_write_boundary(cp)
                _assert_copy_state_is_fresh(cp)
            finally:
                remove_entry(cp.session_id)
    finally:
        stop.set()
        for th in threads:
            th.join(timeout=60)
        sys.setswitchinterval(interval)
    assert not errors, errors
    assert sum(done) > 0, "the writers wrote while the copies ran"


def _mutate_in_window(src) -> None:
    _write(src.session_id, 0, 1)


def _mutate_and_read_in_window(src) -> None:
    _write(src.session_id, 0, 1)
    stale_counts(src)  # a read settles the source stale index past the capture


def _row_edit_and_read_in_window(src) -> None:
    """Rows change and a read settles the stale index; the ledger syncs only on the
    next write."""
    with src.lock(exclusive=True):
        src.store.delete(
            next(h for h, r in src.store._by_hid.items() if r.fields.get("id") == "W0_0")
        )
    stale_counts(src)


def _clone_with(monkeypatch, src, window) -> list[bool]:
    """On the copy's first clone of the source ledger, run ``window`` in another
    thread and wait for it. Returns whether it finished before the clone went on."""
    landed: list[bool] = []
    clone = SessionBytes.clone

    def change_then_clone(self):
        if self is ledger_for(src) and not landed:
            th = threading.Thread(target=window, args=(src,))
            th.start()
            # The source lock must be free here, so the change completes.
            th.join(timeout=5)
            landed.append(not th.is_alive())
        return clone(self)

    monkeypatch.setattr(SessionBytes, "clone", change_then_clone)
    return landed


def _spy_builds(monkeypatch) -> list[str]:
    """Record a ledger seed or a stale index full build (the O(rows) work)."""
    built: list[str] = []
    monkeypatch.setattr(SessionBytes, "seed", lambda self, ss: built.append("ledger"))
    monkeypatch.setattr(StaleIndex, "_build", lambda self, table: built.append("stale"))
    return built


@pytest.mark.parametrize(
    "window", [_mutate_in_window, _mutate_and_read_in_window, _row_edit_and_read_in_window]
)
def test_a_change_landing_while_the_copy_clones_sends_it_back_under_the_lock(
    memnet_temp, monkeypatch, window
):
    """A change completes on the source while the copy clones its ledger. The copy
    drops those clones and captures again, cloning under the lock: it holds the
    source after the change, with the source's write state and no rebuild."""
    src = _source(n=_N)
    _write(src.session_id, 0, 0)
    stale_counts(src)
    before = _written(src)
    landed = _clone_with(monkeypatch, src, window)
    built = _spy_builds(monkeypatch)
    cp = _copy(src)
    monkeypatch.undo()
    assert landed == [True], "the change waited for the copy to release the source lock"
    assert _written(src) != before, "the change reached the source"
    assert _written(cp) == _written(src), "the copy is the source after the change"
    assert built == [], "the second capture cloned the source write state"
    _assert_copy_state_is_fresh(cp)


def test_a_source_closed_while_the_copy_clones_leaves_the_first_capture(
    memnet_temp, monkeypatch
):
    """A write moves the source during the clone and the source is then closed, so
    the second capture is refused: the copy keeps the first capture and builds
    its own write state from its rows."""
    src = _source(n=_N)
    _write(src.session_id, 0, 0)
    stale_counts(src)
    before = _written(src)

    def write_then_close(ss) -> None:
        _write(ss.session_id, 0, 1)
        remove_entry(ss.session_id)

    landed = _clone_with(monkeypatch, src, write_then_close)
    cp = _copy(src)
    monkeypatch.undo()
    assert landed == [True]
    assert _written(cp) == before, "the copy is the source as first captured"
    _assert_copy_state_is_fresh(cp)


def test_a_copy_of_an_idle_source_keeps_the_clones(memnet_temp, monkeypatch):
    """No change since the capture: the copy neither seeds a ledger nor builds a
    stale index of its own (the O(rows) work the clones replace)."""
    src = _source(n=_N)
    built = _spy_builds(monkeypatch)
    cp = _copy(src)
    monkeypatch.undo()
    assert built == []
    _assert_copy_state_is_fresh(cp)
