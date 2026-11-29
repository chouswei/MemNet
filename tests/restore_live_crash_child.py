"""Child process for the restart-restore crash tests (MN-VER-06-S22).

argv: state_dir arm out_json

arm ``after_failed_rename``: ``os._exit(17)`` right after restore renamed the
first ``<sid>.failed.<stamp>`` dir. ``mid_load``: ``os._exit(17)`` inside the
second snapshot load. ``none``: a normal restore; writes out_json with the
registered sids, the sha256 of ``session save`` of each and the live listing.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

from memnet import persist, upgrade
from memnet.config import Caps
from memnet.output import capture_request_stdio
from memnet.registry import list_entries
from memnet.session import SessionStore
from memnet.snapshot import write_snapshot


def main() -> None:
    state, arm, out = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
    if arm == "after_failed_rename":
        real = persist.set_aside

        def crash_after(path, kind, io=None):
            target = real(path, kind, io)
            if kind == "failed":
                os._exit(17)
            return target

        persist.set_aside = crash_after
    elif arm == "mid_load":
        real_load = upgrade.load_snapshot_text
        calls = {"n": 0}

        def crash_load(*args, **kwargs):
            calls["n"] += 1
            if calls["n"] == 2:
                os._exit(17)
            return real_load(*args, **kwargs)

        upgrade.load_snapshot_text = crash_load
    with capture_request_stdio(None):
        upgrade.startup_restore_or_exit(state)
    shas = {}
    for entry in list_entries():
        sid = entry.meta.session_id
        path = out.with_suffix(".probe")
        with capture_request_stdio(None):
            write_snapshot(SessionStore(sid, Caps()), path)
        shas[sid] = hashlib.sha256(path.read_bytes()).hexdigest()
    live = state / "live"
    out.write_text(
        json.dumps(
            {
                "registered": sorted(shas),
                "shas": shas,
                "live": sorted(os.listdir(live)) if live.is_dir() else [],
            }
        )
    )


if __name__ == "__main__":
    main()
