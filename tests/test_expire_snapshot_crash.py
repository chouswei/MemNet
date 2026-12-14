"""Kill during the expire snapshot write (issue #340).

The issue's settings: ``MEMNET_PERSIST=full``, ``MEMNET_SAVE_ON_EXPIRE=1``,
``MEMNET_RELOAD_EXPIRED=1``, writes through ``mutate --durable``. A child
process (``expire_snap_crash_child.py``) exits with ``os._exit`` at each step
of the atomic write of ``{sid}.snap`` (the ``atomic_file._crash_point`` seam):
an empty temp file, a half-written one, all bytes not fsynced, fsynced not
renamed, renamed with the directory not fsynced. Once with no older snapshot
(``first``) and once over an older one (``second``).

After each kill: ``{sid}.snap`` is the older file (or none) or the complete new
one, never a torn one; a restart restores the session from its last durable
base with every row; the next expiry of that session writes a full snapshot and
removes the temp file the kill left; a use of the id reloads every row.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from memnet import atomic_file, persist
from memnet.output import capture_request_stdio
from memnet.registry import contains, get_entry, remove_entry
from memnet.session import get_session, purge_expired, set_now_override
from memnet.snapshot import load_snapshot_text
from memnet.upgrade import startup_restore_or_exit

TESTS = Path(__file__).resolve().parent
STEPS = ["tmp_created", "tmp_half", "tmp_written", "tmp_synced", "renamed"]
ENV = {
    "MEMNET_PERSIST": "full",
    "MEMNET_PERSIST_INTERVAL_MS": "60000",
    "MEMNET_SAVE_ON_EXPIRE": "1",
    "MEMNET_RELOAD_EXPIRED": "1",
}


def _rows_in(path: Path) -> int:
    """Rows in a snapshot file, loaded under a new id and dropped again."""
    with capture_request_stdio(None):
        ss = load_snapshot_text(path.read_text(encoding="utf-8"))
    try:
        return ss.store.row_count_non_law()
    finally:
        remove_entry(ss.session_id)


def _tmps(snaps: Path) -> list[str]:
    return sorted(n for n in os.listdir(snaps) if n.endswith(".tmp"))


@pytest.mark.parametrize("mode", ["first", "second"])
@pytest.mark.parametrize("step", STEPS)
def test_kill_during_expire_snapshot_write_restarts_from_the_durable_base(
    memnet_temp, tmp_path, monkeypatch, step, mode
):
    state = tmp_path / "state"
    state.mkdir()
    env = {k: v for k, v in os.environ.items() if not k.startswith("MEMNET_")}
    env.update(ENV, HOME=str(tmp_path), MEMNET_STATE_DIR=str(state), MEMNET_TEST_INLINE="1")
    out = tmp_path / "child.json"
    child = TESTS / "expire_snap_crash_child.py"
    proc = subprocess.run(
        [sys.executable, str(child), str(state), step, mode, str(out)],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 17, f"the child did not die at {step}: {proc.stderr}"
    info = json.loads(out.read_text(encoding="utf-8"))
    sid, rows, older = info["sid"], info["rows"], info["older"]
    snaps = state / "expire-snapshots"
    snap = snaps / f"{sid}.snap"

    # What the kill left: the older snapshot (or none) and one temp file, or the new file.
    if step == "renamed":
        assert _tmps(snaps) == []
        assert _rows_in(snap) == rows, "the renamed file is complete"
    else:
        left = _tmps(snaps)
        assert len(left) == 1 and left[0].startswith(f"{sid}.snap."), left
        if older:
            assert _rows_in(snap) == older, "the older snapshot is untouched"
        else:
            assert not snap.exists(), "no torn snapshot under the real name"

    # Restart on the same files: the session comes back from its last durable base.
    for key, value in ENV.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("MEMNET_STATE_DIR", str(state))
    try:
        with capture_request_stdio(None):
            startup_restore_or_exit(state)
        entry = get_entry(sid)
        assert entry is not None, "restored from live"
        assert entry.store.row_count_non_law() == rows

        # The next expiry writes a full snapshot and clears the kill's temp file.
        set_now_override(datetime.now(UTC) + timedelta(hours=2))
        try:
            with capture_request_stdio(None):
                purge_expired()
        finally:
            set_now_override(None)
        assert not contains(sid), "expire-saved and dropped"
        assert _tmps(snaps) == []
        assert _rows_in(snap) == rows

        # A use of the id reloads every row (MEMNET_RELOAD_EXPIRED=1).
        with capture_request_stdio(None):
            again = get_session(sid)
        assert again.store.row_count_non_law() == rows
    finally:
        persist.reset_for_test()
        persist._restored_from_live.clear()


def test_remove_orphan_tmps_only_removes_that_files_temp_files(tmp_path):
    keep = [
        "mn_a.snap",
        "mn_b.snap",
        "mn_b.snap.x1y2z3ab.tmp",  # another session's temp file
        "mn_a.snap.x.snap.abcd1234.tmp",  # a different name that starts the same
        "mn_a.snapX12345678.tmp",
    ]
    gone = ["mn_a.snap.abcd1234.tmp", "mn_a.snap.zz_9yy8x.tmp"]
    for name in keep + gone:
        (tmp_path / name).write_bytes(b"x")
    assert atomic_file.remove_orphan_tmps(tmp_path / "mn_a.snap") == 2
    assert sorted(os.listdir(tmp_path)) == sorted(keep)
    assert atomic_file.remove_orphan_tmps(tmp_path / "missing" / "mn_a.snap") == 0


def test_crash_point_is_a_no_op_by_default(tmp_path):
    path = tmp_path / "f.snap"
    atomic_file.atomic_write_bytes(path, b"hello world")
    assert path.read_bytes() == b"hello world"
    assert os.listdir(tmp_path) == ["f.snap"]
