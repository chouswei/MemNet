"""Child process for the expire-snapshot kill tests (issue #340).

argv: state_dir step mode out_json

The issue's settings, in one process: ``MEMNET_PERSIST=full``,
``MEMNET_SAVE_ON_EXPIRE=1``, ``MEMNET_RELOAD_EXPIRED=1`` and writes through
``mutate --durable`` (the parent sets the env). Opens a session and writes 10
rows durably. Mode ``second`` first expires it once (a ``{sid}.snap`` of 10 rows
on disk), reloads it with 5 more durable rows, so a kill then lands on top of an
older snapshot. Writes out_json (sid, durable rows, rows in the older snapshot),
then arms :func:`memnet.atomic_file._crash_point` to ``os._exit(17)`` at ``step``
of the write of ``{sid}.snap`` and expires the session. Exit 0 means the step
was never reached.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from memnet import atomic_file, persist
from memnet.in_process_engine import run_argv
from memnet.output import capture_request_stdio
from memnet.persist import PersistWorker, load_config
from memnet.registry import contains
from memnet.session import open_session, purge_expired, set_now_override

MAP = ["SCHEMA PRT ; fields=id name role"]


def _durable(sid: str, prefix: str, n: int) -> None:
    lines = [f"CREATE (:PRT {{id: '{prefix}{i}', name: 'n{i}', role: 'r'}})" for i in range(n)]
    out = run_argv(["mutate", "--session", sid, "--stdin", "--durable"], stdin="\n".join(lines))
    if out["exit_code"] != 0 or f"ok={n} fail=0" not in out["stderr"]:
        raise SystemExit(f"durable mutate failed: {out}")


def _expire(sid: str) -> None:
    set_now_override(datetime.now(UTC) + timedelta(hours=2))
    try:
        with capture_request_stdio(None):
            purge_expired()
    finally:
        set_now_override(None)


def main() -> None:
    state, step, mode, out = Path(sys.argv[1]), sys.argv[2], sys.argv[3], Path(sys.argv[4])
    worker = PersistWorker(load_config())
    worker.prepare()
    persist._worker = worker
    ss = open_session(map_lines=list(MAP), ttl_minutes=60)
    sid = ss.session_id
    _durable(sid, "P", 10)
    rows, older = 10, 0
    if mode == "second":
        _expire(sid)
        if contains(sid) or not (state / "expire-snapshots" / f"{sid}.snap").is_file():
            raise SystemExit("the first expiry did not save and drop the session")
        _durable(sid, "Q", 5)  # reloads the expired id, then writes
        rows, older = 15, 10
    out.write_text(json.dumps({"sid": sid, "rows": rows, "older": older}), encoding="utf-8")

    def crash(name: str, path: Path) -> None:
        if name == step and path.name == f"{sid}.snap":
            os._exit(17)

    atomic_file._crash_point = crash
    _expire(sid)
    sys.exit(0)  # the step was not reached


if __name__ == "__main__":
    main()
