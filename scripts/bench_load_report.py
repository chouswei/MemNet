#!/usr/bin/env python3
"""Measure ``session load-report`` at a full serve (MN-REQ-06.23, #387).

Opens ``--sessions`` sessions (default 1024, the default ``max_sessions``) with
``--rows`` rows each, then times ``load_report()``:

- warm: every byte ledger already synced by its last write;
- dirty: every byte ledger marked for a full rebuild first (what a refused
  bypass write leaves behind), so a report that syncs pays O(rows) per session;
- held: one session's entry lock held by another thread for ``--hold`` seconds,
  to show whether the report waits on it.

It also times the writes themselves (one ``mutate`` batch per session), since the
writers now publish the counters the report reads.

Usage (from repo root, venv active):

    python scripts/bench_load_report.py
    python scripts/bench_load_report.py --sessions 256 --rows 50 --repeat 5
"""

from __future__ import annotations

import argparse
import os
import statistics
import sys
import threading
import time

os.environ.setdefault("MEMNET_TEST_INLINE", "1")
os.environ.pop("MEMNET_SESSION", None)

from memnet.admin_usage import load_report  # noqa: E402
from memnet.config import examples_dir  # noqa: E402
from memnet.mutate_gate import MutateGate  # noqa: E402
from memnet.registry import list_entries  # noqa: E402
from memnet.session import open_session, reset_registry  # noqa: E402
from memnet.session_bytes import ledger_for  # noqa: E402

SCHEMA = examples_dir() / "schema.example.txt"


def _ms(seconds: float) -> str:
    return f"{seconds * 1000:.2f} ms"


def _time_reports(repeat: int, before=None) -> tuple[list[float], dict]:
    times: list[float] = []
    got: dict = {}
    for _ in range(repeat):
        if before is not None:
            before()
        t0 = time.perf_counter()
        got = load_report()
        times.append(time.perf_counter() - t0)
    return times, got


def _summary(label: str, times: list[float]) -> str:
    return (
        f"{label}: median {_ms(statistics.median(times))}, "
        f"min {_ms(min(times))}, max {_ms(max(times))} (n={len(times)})"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Time session load-report at many sessions.")
    parser.add_argument("--sessions", type=int, default=1024)
    parser.add_argument("--rows", type=int, default=20)
    parser.add_argument("--repeat", type=int, default=7)
    parser.add_argument("--hold", type=float, default=2.0, help="seconds to hold one lock")
    args = parser.parse_args()
    os.environ["MEMNET_MAX_SESSIONS"] = str(max(args.sessions, 1024))
    reset_registry()

    stores = []
    write_times: list[float] = []
    t_open = time.perf_counter()
    for s in range(args.sessions):
        ss = open_session(map_file=str(SCHEMA))
        lines = [
            f"CREATE (:TSK {{id: 'T{s}_{r}', goal: 'goal {r}', status: 'open'}})"
            for r in range(args.rows)
        ]
        t0 = time.perf_counter()
        with ss.lock(exclusive=True):
            MutateGate(ss).apply(lines, mode="add")
        write_times.append(time.perf_counter() - t0)
        stores.append(ss)
    print(
        f"setup: {args.sessions} sessions x {args.rows} rows in "
        f"{time.perf_counter() - t_open:.1f} s"
    )
    print(_summary(f"write ({args.rows}-row mutate batch, lock held)", write_times))

    warm, got = _time_reports(args.repeat)
    assert got["sessions"] == args.sessions, got
    assert got["rows"] == args.sessions * args.rows, got
    print(f"report: sessions={got['sessions']} rows={got['rows']} bytes={got['bytes']}")
    print(_summary("load_report warm", warm))

    def _dirty() -> None:
        for entry in list_entries():
            ledger_for(entry).invalidate()

    dirty, got_dirty = _time_reports(args.repeat, _dirty)
    assert got_dirty["rows"] == got["rows"], got_dirty
    print(_summary("load_report dirty (every ledger marked for rebuild)", dirty))

    entry = list_entries()[0]
    taken = threading.Event()
    release = threading.Event()

    def _holder() -> None:
        with entry.lock:
            taken.set()
            release.wait(args.hold)

    holder = threading.Thread(target=_holder, daemon=True)
    holder.start()
    taken.wait()
    t0 = time.perf_counter()
    load_report()
    held = time.perf_counter() - t0
    release.set()
    holder.join()
    print(
        f"load_report with one entry lock held for up to {args.hold:.1f} s: returned in {_ms(held)}"
    )
    reset_registry()
    return 0


if __name__ == "__main__":
    sys.exit(main())
