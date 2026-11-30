"""Child process for the persist crash-injection tests (MN-VER-06-S19).

argv: live_dir out_dir step occurrence

Opens one session, persists it (generation A is durable), writes more rows,
then runs a second pass whose PersistIO calls ``os._exit(17)`` at the
``occurrence``-th time it reaches ``step``. Before the crash pass it writes
``out/A.snap`` (the durable base) and ``out/B.snap`` (``write_snapshot`` of the
state the crash pass captures). An extra orphan tmp file is left in the sid
dir so the cleanup step runs more than once.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from memnet.mutate_gate import MutateGate
from memnet.persist import PersistConfig, PersistIO, PersistWorker
from memnet.session import open_session
from memnet.snapshot import write_snapshot

MAP = ["SCHEMA PRT ; fields=id name role"]


class CrashIO(PersistIO):
    def __init__(self) -> None:
        self.armed: tuple[str, int] | None = None
        self.seen: dict[str, int] = {}

    def step(self, name: str) -> None:
        if self.armed is None:
            return
        self.seen[name] = self.seen.get(name, 0) + 1
        if (name, self.seen[name]) == self.armed:
            os._exit(17)


def main() -> None:
    live, out, step, occurrence = (
        Path(sys.argv[1]),
        Path(sys.argv[2]),
        sys.argv[3],
        int(sys.argv[4]),
    )
    io = CrashIO()
    worker = PersistWorker(PersistConfig("full", live, 1000, 60, 20000, 0), io=io)
    ss = open_session(map_lines=MAP)
    gate = MutateGate(ss)
    gate.apply(
        [f"CREATE (:PRT {{id: 'P{i}', name: 'a{i}', role: 'r'}})" for i in range(5)], mode="mutate"
    )
    worker.prepare()
    worker.run_pass()
    sid_dir = live / ss.session_id
    (out / "sid").write_text(ss.session_id, encoding="utf-8")
    (out / "A.snap").write_bytes((sid_dir / "base.0.snap").read_bytes())
    gate.apply(
        [f"CREATE (:PRT {{id: 'Q{i}', name: 'b{i}', role: 'r'}})" for i in range(5)], mode="mutate"
    )
    write_snapshot(ss, out / "B.snap")
    (sid_dir / "base.0.snap.tmp").write_bytes(b"orphan")
    io.armed = (step, occurrence)
    worker.run_pass()
    sys.exit(0)  # the step was not reached


if __name__ == "__main__":
    main()
