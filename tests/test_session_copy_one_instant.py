"""A session copy equals its source at one instant while writers run (MN-REQ-01.11).

Claim under test: the copy's rows are the source's rows at a single write
boundary, and the copy's byte ledger and stale index are those of the copy's own
rows (equal to a fresh seed and a fresh build of the copy), even when writes land
on the source while the copy runs. The source lock is not held while the ledger
and stale index are cloned: a write can complete in that window, and the copy then
does not take its effect.

Each write is one mutate of two lines: a node ``W<t>_<k>`` and an edge
``X<t>_<k>`` from it to the writer's previous node. A copy taken between the two
lines would hold one without the other.
"""

from __future__ import annotations

import threading

from memnet.housekeep import stale_counts
from memnet.in_process_engine import run_argv
from memnet.registry import remove_entry
from memnet.session_bytes import SessionBytes, ledger_for
from test_session_copy_write_state import _assert_copy_state_is_fresh, _copy, _source

_WRITERS = 2
_COPIES = 12
_N = 3_000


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
    stop = threading.Event()
    errors: list[BaseException] = []
    done = [0] * _WRITERS

    def writer(t: int) -> None:
        try:
            while not stop.is_set():
                _write(src.session_id, t, done[t])
                done[t] += 1
                stale_counts(src)  # a read settles the source stale index between writes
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
    assert not errors, errors
    assert sum(done) > 0, "the writers wrote while the copies ran"


def test_a_write_landing_while_the_copy_clones_is_not_in_the_copy(memnet_temp, monkeypatch):
    """A write completes on the source while the copy clones its ledger; the copy
    still holds the source as captured, with write state of its own rows."""
    src = _source(n=_N)
    _write(src.session_id, 0, 0)
    stale_counts(src)
    landed = threading.Event()
    in_clone: list[bool] = []
    clone = SessionBytes.clone

    def write_then_clone(self):
        if self is ledger_for(src) and not landed.is_set():

            def write() -> None:
                _write(src.session_id, 0, 1)
                stale_counts(src)  # settle the source stale index past the capture
                landed.set()

            th = threading.Thread(target=write)
            th.start()
            # The source lock must be free here, so the write completes.
            th.join(timeout=5)
            in_clone.append(landed.is_set())
        return clone(self)

    monkeypatch.setattr(SessionBytes, "clone", write_then_clone)
    cp = _copy(src)
    monkeypatch.setattr(SessionBytes, "clone", clone)
    assert in_clone == [True], "the write waited for the copy to release the source lock"
    assert landed.wait(timeout=30)
    assert _written(src)[0] == ({0, 1}, {0, 1})
    assert _written(cp)[0] == ({0}, {0}), "the copy is the source as captured"
    _assert_copy_state_is_fresh(cp)
