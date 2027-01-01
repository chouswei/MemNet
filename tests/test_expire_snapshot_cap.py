"""Bound on the expire-snapshot folder (issue #322).

After each expire-save and evict-save the oldest ``{sid}.snap`` files (by mtime)
are deleted until the folder is within ``MEMNET_EXPIRE_SNAPSHOT_MAX_FILES`` and
``MEMNET_EXPIRE_SNAPSHOT_MAX_BYTES``. The fallback folder has a default bound; a
folder the operator named has none unless set. The file just written and any
snapshot being loaded are never deleted. The warning names no session or path.
"""

from __future__ import annotations

import inspect
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

import memnet.session as session_mod
import memnet.snapshot as snapshot_mod
from memnet.config import (
    DEFAULT_EXPIRE_SNAPSHOT_MAX_BYTES,
    DEFAULT_EXPIRE_SNAPSHOT_MAX_FILES,
    Caps,
    expire_snapshot_dir,
)
from memnet.exceptions import MemNetError
from memnet.in_process_engine import run_argv
from memnet.mutate_gate import MutateGate
from memnet.output import capture_request_stdio, reset_warn_budget
from memnet.registry import contains, get_entry
from memnet.session import (
    get_session,
    open_session,
    pin_expire_snap,
    prune_expire_snaps,
    purge_expired,
    set_now_override,
)

MAP = ["SCHEMA PRT ; fields=id name role"]
ENVS = (
    "MEMNET_EXPIRE_SNAPSHOT_DIR",
    "MEMNET_SNAPSHOT_DIR",
    "MEMNET_EXPIRE_SNAPSHOT_MAX_FILES",
    "MEMNET_EXPIRE_SNAPSHOT_MAX_BYTES",
    "MEMNET_RELOAD_EXPIRED",
    "MEMNET_MAX_SESSIONS",
)


@pytest.fixture
def clean_env(memnet_temp, monkeypatch):
    for name in ENVS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("MEMNET_SAVE_ON_EXPIRE", "1")
    return monkeypatch


@pytest.fixture
def snap_dir(clean_env, tmp_path):
    d = tmp_path / "snaps"
    d.mkdir()
    clean_env.setenv("MEMNET_EXPIRE_SNAPSHOT_DIR", str(d))
    return d


def _old_snaps(d: Path, n: int, size: int = 100) -> list[str]:
    """n fake ``{sid}.snap`` files, oldest first, all older than anything written now."""
    names = []
    base = datetime.now(UTC).timestamp() - 10_000
    for i in range(n):
        name = f"mn_old{i:03d}.snap"
        (d / name).write_bytes(b"x" * size)
        os.utime(d / name, (base + i, base + i))
        names.append(name)
    return names


def _open_with_rows(rows: int = 2) -> str:
    ss = open_session(map_lines=list(MAP), ttl_minutes=1)
    lines = [f"CREATE (:PRT {{id: 'P{i}', name: 'n', role: 'r'}})" for i in range(rows)]
    with capture_request_stdio(None), ss.lock(exclusive=True):
        MutateGate(ss).apply(lines, mode="mutate")
    return ss.session_id


def _expire(sid: str) -> None:
    set_now_override(datetime.now(UTC) + timedelta(minutes=5))
    try:
        purge_expired()
    finally:
        set_now_override(None)
    assert not contains(sid)


# --- settings ------------------------------------------------------------------------


def test_fallback_folder_has_a_default_bound(clean_env, tmp_path):
    clean_env.setenv("MEMNET_STATE_DIR", str(tmp_path / "state"))
    caps = Caps()
    assert caps.expire_snapshot_dir == tmp_path / "state" / "expire-snapshots"
    assert (caps.expire_snapshot_max_files, caps.expire_snapshot_max_bytes) == (
        DEFAULT_EXPIRE_SNAPSHOT_MAX_FILES,
        DEFAULT_EXPIRE_SNAPSHOT_MAX_BYTES,
    )
    assert (DEFAULT_EXPIRE_SNAPSHOT_MAX_FILES, DEFAULT_EXPIRE_SNAPSHOT_MAX_BYTES) == (
        100000,
        10 * 2**30,
    )


@pytest.mark.parametrize("env", ["MEMNET_EXPIRE_SNAPSHOT_DIR", "MEMNET_SNAPSHOT_DIR"])
def test_named_folder_has_no_bound_unless_set(clean_env, tmp_path, env):
    clean_env.setenv(env, str(tmp_path / "mine"))
    caps = Caps()
    assert (caps.expire_snapshot_max_files, caps.expire_snapshot_max_bytes) == (0, 0)
    clean_env.setenv("MEMNET_EXPIRE_SNAPSHOT_MAX_FILES", "50")
    clean_env.setenv("MEMNET_EXPIRE_SNAPSHOT_MAX_BYTES", "4096")
    caps = Caps()
    assert (caps.expire_snapshot_max_files, caps.expire_snapshot_max_bytes) == (50, 4096)


def test_zero_turns_the_fallback_bound_off(clean_env, tmp_path):
    clean_env.setenv("MEMNET_STATE_DIR", str(tmp_path / "state"))
    clean_env.setenv("MEMNET_EXPIRE_SNAPSHOT_MAX_FILES", "0")
    clean_env.setenv("MEMNET_EXPIRE_SNAPSHOT_MAX_BYTES", "0")
    caps = Caps()
    assert (caps.expire_snapshot_max_files, caps.expire_snapshot_max_bytes) == (0, 0)


@pytest.mark.parametrize("value", ["-1", "ten", "1.5"])
def test_bad_value_refuses(clean_env, value):
    clean_env.setenv("MEMNET_EXPIRE_SNAPSHOT_MAX_FILES", value)
    with pytest.raises(MemNetError) as exc:
        Caps()
    assert exc.value.code == "config_conflict"
    assert "MEMNET_EXPIRE_SNAPSHOT_MAX_FILES" in exc.value.message


# --- pruning after expire-save ---------------------------------------------------------


def test_named_folder_without_a_bound_keeps_everything(snap_dir, capsys):
    old = _old_snaps(snap_dir, 5)
    sid = _open_with_rows()
    _expire(sid)
    assert sorted(os.listdir(snap_dir)) == sorted([*old, f"{sid}.snap"])
    assert "expire_snap_pruned" not in capsys.readouterr().err


def test_file_bound_deletes_the_oldest_and_names_nothing(snap_dir, clean_env, capsys):
    clean_env.setenv("MEMNET_EXPIRE_SNAPSHOT_MAX_FILES", "3")
    old = _old_snaps(snap_dir, 5, size=100)
    (snap_dir / "notes.txt").write_text("not a snapshot")
    (snap_dir / "bad name!.snap").write_text("not an engine name")
    sid = _open_with_rows()
    capsys.readouterr()
    _expire(sid)
    left = sorted(os.listdir(snap_dir))
    assert left == sorted([old[3], old[4], f"{sid}.snap", "notes.txt", "bad name!.snap"])
    err = capsys.readouterr().err
    assert "@WRN: expire_snap_pruned|3 files 300 bytes" in err
    assert sid not in err and str(snap_dir) not in err and "mn_old" not in err


def test_byte_bound_deletes_the_oldest(snap_dir, clean_env):
    clean_env.setenv("MEMNET_EXPIRE_SNAPSHOT_MAX_BYTES", "6000")
    old = _old_snaps(snap_dir, 4, size=5000)
    sid = _open_with_rows()
    _expire(sid)
    assert (snap_dir / f"{sid}.snap").stat().st_size < 1000
    # 20000 + new > 6000: the three oldest go; the newest old file and the new one fit.
    assert sorted(os.listdir(snap_dir)) == sorted([old[3], f"{sid}.snap"])


def test_the_file_just_written_is_never_deleted(snap_dir, clean_env):
    clean_env.setenv("MEMNET_EXPIRE_SNAPSHOT_MAX_BYTES", "1")
    _old_snaps(snap_dir, 2)
    sid = _open_with_rows()
    _expire(sid)
    assert os.listdir(snap_dir) == [f"{sid}.snap"]
    out = run_argv(["session", "load", "--session", sid])
    assert out["exit_code"] == 0, out


def test_fallback_folder_prunes_with_its_default(clean_env, tmp_path, monkeypatch):
    clean_env.setenv("MEMNET_STATE_DIR", str(tmp_path / "state"))
    folder = tmp_path / "state" / "expire-snapshots"
    folder.mkdir(parents=True)
    monkeypatch.setattr("memnet.config.DEFAULT_EXPIRE_SNAPSHOT_MAX_FILES", 2)
    old = _old_snaps(folder, 3)
    sid = _open_with_rows()
    _expire(sid)
    assert sorted(os.listdir(folder)) == sorted([old[2], f"{sid}.snap"])


# --- loads in progress ------------------------------------------------------------------


def test_a_pinned_snapshot_is_never_deleted(snap_dir, clean_env):
    clean_env.setenv("MEMNET_EXPIRE_SNAPSHOT_MAX_FILES", "1")
    old = _old_snaps(snap_dir, 3)
    with pin_expire_snap(snap_dir / old[0]):
        removed = prune_expire_snaps(snap_dir, snap_dir / old[2], Caps())
    assert removed == 1
    assert sorted(os.listdir(snap_dir)) == sorted([old[0], old[2]])
    # Once the load is done the pin is gone and the next prune may take it.
    assert prune_expire_snaps(snap_dir, snap_dir / old[2], Caps()) == 1
    assert os.listdir(snap_dir) == [old[2]]


def test_an_interrupted_pin_does_not_lower_another_loads_pin(snap_dir, clean_env, monkeypatch):
    clean_env.setenv("MEMNET_EXPIRE_SNAPSHOT_MAX_FILES", "1")
    old = _old_snaps(snap_dir, 3)
    real_lock = session_mod._pin_lock
    monkeypatch.setattr(session_mod, "fcntl", None)  # only the in-process count pins

    class InterruptedLock:
        """Interrupts the first entry (the increment); later entries work."""

        def __init__(self):
            self.entered = 0

        def __enter__(self):
            self.entered += 1
            if self.entered == 1:
                raise KeyboardInterrupt
            return real_lock.__enter__()

        def __exit__(self, *exc):
            return real_lock.__exit__(*exc)

    with pin_expire_snap(snap_dir / old[0]):
        monkeypatch.setattr(session_mod, "_pin_lock", InterruptedLock())
        with pytest.raises(KeyboardInterrupt), pin_expire_snap(snap_dir / old[0]):
            pytest.fail("the body must not run when the pin was interrupted")
        monkeypatch.setattr(session_mod, "_pin_lock", real_lock)
        # The first load still holds its pin, so the prune skips its file.
        assert session_mod._pinned.get(old[0]) == 1
        removed = prune_expire_snaps(snap_dir, snap_dir / old[2], Caps())
        assert removed == 1
        assert sorted(os.listdir(snap_dir)) == sorted([old[0], old[2]])


def test_reload_on_use_keeps_its_snapshot_through_a_prune(snap_dir, clean_env, monkeypatch):
    clean_env.setenv("MEMNET_RELOAD_EXPIRED", "1")
    clean_env.setenv("MEMNET_EXPIRE_SNAPSHOT_MAX_FILES", "1")
    sid = _open_with_rows(3)
    _expire(sid)
    target = snap_dir / f"{sid}.snap"
    newer = _old_snaps(snap_dir, 1)[0]
    os.utime(target, (1, 1))  # the reloaded file is now the oldest
    os.utime(snap_dir / newer, None)
    real = snapshot_mod.load_snapshot
    seen = {}

    def load_with_a_prune(path, *args, **kwargs):
        # Another session's expire-save prunes while this reload reads its file.
        seen["removed"] = prune_expire_snaps(snap_dir, snap_dir / newer, Caps())
        seen["still_there"] = Path(path).is_file()
        return real(path, *args, **kwargs)

    monkeypatch.setattr(snapshot_mod, "load_snapshot", load_with_a_prune)
    entry = get_session(sid)
    assert seen == {"removed": 0, "still_there": True}
    assert entry.session_id == sid and get_entry(sid).store.row_count_non_law() == 3


def test_load_by_session_id_keeps_its_snapshot_through_a_prune(snap_dir, clean_env, monkeypatch):
    clean_env.setenv("MEMNET_EXPIRE_SNAPSHOT_MAX_FILES", "1")
    sid = _open_with_rows(2)
    _expire(sid)
    newer = _old_snaps(snap_dir, 1)[0]
    os.utime(snap_dir / f"{sid}.snap", (1, 1))
    os.utime(snap_dir / newer, None)
    import memnet.cli as cli_mod

    real = cli_mod.load_snapshot
    seen = {}

    def load_with_a_prune(path, *args, **kwargs):
        seen["removed"] = prune_expire_snaps(snap_dir, snap_dir / newer, Caps())
        return real(path, *args, **kwargs)

    monkeypatch.setattr(cli_mod, "load_snapshot", load_with_a_prune)
    out = run_argv(["session", "load", "--session", sid])
    assert out["exit_code"] == 0, out
    assert seen == {"removed": 0}
    assert get_entry(sid).store.row_count_non_law() == 2


# --- pruning after evict-save -------------------------------------------------------------


def test_cap_eviction_prunes_too(snap_dir, clean_env):
    clean_env.setenv("MEMNET_MAX_SESSIONS", "2")
    clean_env.setenv("MEMNET_EXPIRE_SNAPSHOT_MAX_FILES", "2")
    old = _old_snaps(snap_dir, 3)
    first = open_session(map_lines=list(MAP)).session_id
    second = open_session(map_lines=list(MAP)).session_id
    open_session(map_lines=list(MAP))  # full cap: one of the first two is evicted
    gone = [sid for sid in (first, second) if not contains(sid)]
    assert len(gone) == 1
    assert sorted(os.listdir(snap_dir)) == sorted([old[2], f"{gone[0]}.snap"])


# --- folder edge cases (#326) ---------------------------------------------------------------


def test_a_symlinked_snap_is_neither_counted_nor_deleted(snap_dir, tmp_path):
    target = tmp_path / "elsewhere.snap"
    target.write_bytes(b"x" * 100)
    (snap_dir / "mn_link.snap").symlink_to(target)
    caps = Caps()
    caps.expire_snapshot_max_files = 2
    old = _old_snaps(snap_dir, 2)
    # Two snapshots and a link: within a bound of two, so the link is not counted.
    assert prune_expire_snaps(snap_dir, snap_dir / old[1], caps) == 0
    caps.expire_snapshot_max_files = 1
    assert prune_expire_snaps(snap_dir, snap_dir / old[1], caps) == 1
    assert sorted(os.listdir(snap_dir)) == sorted([old[1], "mn_link.snap"])
    assert (snap_dir / "mn_link.snap").is_symlink() and target.is_file()


def test_a_folder_named_like_a_snap_is_left_alone(snap_dir):
    sub = snap_dir / "mn_dir.snap"
    sub.mkdir()
    (sub / "inside.snap").write_bytes(b"x" * 100)
    caps = Caps()
    caps.expire_snapshot_max_files = 1
    old = _old_snaps(snap_dir, 3)
    assert prune_expire_snaps(snap_dir, snap_dir / old[2], caps) == 2
    assert sorted(os.listdir(snap_dir)) == sorted([old[2], "mn_dir.snap"])
    assert (sub / "inside.snap").is_file()


def test_other_file_names_are_neither_counted_nor_deleted(snap_dir):
    others = [
        "notes.txt",
        "bad name!.snap",  # a name the engine never writes
        ".snap",  # empty session id
        "mn_x.snap.k3j4h5.tmp",  # another session's temp file (#340)
        "mn_x.snapshot",
        "mn_x.SNAP",
    ]
    for name in others:
        (snap_dir / name).write_bytes(b"x" * 10_000)
    caps = Caps()
    caps.expire_snapshot_max_files = 2
    caps.expire_snapshot_max_bytes = 250
    old = _old_snaps(snap_dir, 2)
    # 200 bytes in two snapshots: within both bounds, whatever the other files hold.
    assert prune_expire_snaps(snap_dir, snap_dir / old[1], caps) == 0
    caps.expire_snapshot_max_files = 1
    assert prune_expire_snaps(snap_dir, snap_dir / old[1], caps) == 1
    assert sorted(os.listdir(snap_dir)) == sorted([old[1], *others])


def test_a_failed_expire_save_skips_the_prune(snap_dir, clean_env, monkeypatch, capsys):
    clean_env.setenv("MEMNET_EXPIRE_SNAPSHOT_MAX_FILES", "1")
    old = _old_snaps(snap_dir, 3)
    sid = _open_with_rows()

    def fail(*_args, **_kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(snapshot_mod, "write_snapshot", fail)
    capsys.readouterr()
    set_now_override(datetime.now(UTC) + timedelta(minutes=5))
    try:
        purge_expired()
    finally:
        set_now_override(None)
    assert contains(sid)  # kept live: the save failed
    assert get_entry(sid).expire_save_failed == "OSError"
    assert sorted(os.listdir(snap_dir)) == sorted(old)
    assert "expire_snap_pruned" not in capsys.readouterr().err


def test_a_failed_evict_save_skips_the_prune(snap_dir, clean_env, monkeypatch, capsys):
    clean_env.setenv("MEMNET_MAX_SESSIONS", "1")
    clean_env.setenv("MEMNET_EXPIRE_SNAPSHOT_MAX_FILES", "1")
    old = _old_snaps(snap_dir, 3)
    first = open_session(map_lines=list(MAP)).session_id

    def fail(*_args, **_kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(snapshot_mod, "write_snapshot", fail)
    capsys.readouterr()
    with pytest.raises(MemNetError):
        open_session(map_lines=list(MAP))
    assert contains(first)
    assert sorted(os.listdir(snap_dir)) == sorted(old)
    assert "expire_snap_pruned" not in capsys.readouterr().err


# --- a load in another process (#326) ------------------------------------------------------

_PIN_CHILD = """
import sys
from pathlib import Path
from memnet.session import pin_expire_snap
with pin_expire_snap(Path(sys.argv[1])):
    print("pinned", flush=True)
    sys.stdin.readline()
"""


@pytest.mark.skipif(os.name != "posix", reason="the cross-process pin is a POSIX flock")
def test_a_load_in_another_process_pins_its_snapshot(snap_dir):
    caps = Caps()
    caps.expire_snapshot_max_files = 1
    old = _old_snaps(snap_dir, 3)
    child = subprocess.Popen(
        [sys.executable, "-c", _PIN_CHILD, str(snap_dir / old[0])],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert child.stdout.readline().strip() == "pinned"
        # This process has no pin of its own on old[0]; only the child's lock keeps it.
        assert prune_expire_snaps(snap_dir, snap_dir / old[2], caps) == 1
        assert sorted(os.listdir(snap_dir)) == sorted([old[0], old[2]])
    finally:
        child.communicate("\n", timeout=30)
    assert child.returncode == 0
    # The child's load is over: the next prune may take the file.
    assert prune_expire_snaps(snap_dir, snap_dir / old[2], caps) == 1
    assert os.listdir(snap_dir) == [old[2]]


@pytest.mark.skipif(os.name != "posix", reason="the cross-process pin is a POSIX flock")
def test_a_prune_skips_a_file_replaced_after_it_was_listed(snap_dir, monkeypatch):
    caps = Caps()
    caps.expire_snapshot_max_files = 1
    old = _old_snaps(snap_dir, 2)
    real = session_mod._snap_files

    def listed_then_replaced(dest_dir):
        files = real(dest_dir)
        # A newer save of the same id lands between the listing and the delete.
        fresh = snap_dir / "fresh.tmp"
        fresh.write_bytes(b"new")
        os.replace(fresh, snap_dir / old[0])
        return files

    monkeypatch.setattr(session_mod, "_snap_files", listed_then_replaced)
    assert prune_expire_snaps(snap_dir, snap_dir / old[1], caps) == 0
    assert (snap_dir / old[0]).read_bytes() == b"new"


def _replace_on_flock(monkeypatch, path: Path, times: int) -> None:
    """Make a newer save replace *path* just before each of the first *times* lock calls."""
    real = session_mod.fcntl.flock
    left = [times]

    def flock(fd, op):
        if left[0] > 0:
            left[0] -= 1
            fresh = path.with_name("fresh.tmp")
            fresh.write_bytes(b"new")
            os.replace(fresh, path)
        return real(fd, op)

    monkeypatch.setattr(session_mod.fcntl, "flock", flock)


@pytest.mark.skipif(os.name != "posix", reason="the cross-process pin is a POSIX flock")
def test_a_load_locks_the_new_file_when_its_snapshot_is_replaced_mid_open(snap_dir, monkeypatch):
    path = snap_dir / _old_snaps(snap_dir, 1)[0]
    _replace_on_flock(monkeypatch, path, 1)
    fd = session_mod._lock_shared(path)
    assert fd is not None
    try:
        held, now = os.fstat(fd), os.stat(path)
        assert (held.st_dev, held.st_ino) == (now.st_dev, now.st_ino)
    finally:
        os.close(fd)


@pytest.mark.skipif(os.name != "posix", reason="the cross-process pin is a POSIX flock")
def test_a_load_that_cannot_settle_on_one_file_warns_and_holds_no_lock(
    snap_dir, monkeypatch, capsys
):
    path = snap_dir / _old_snaps(snap_dir, 1)[0]
    _replace_on_flock(monkeypatch, path, 99)
    reset_warn_budget()
    with capture_request_stdio(None) as (_, err):
        assert session_mod._lock_shared(path) is None
    assert "@WRN: expire_snap_lock_gave_up" in err.getvalue()


# --- one fallback rule (#326) ---------------------------------------------------------------


def test_the_fallback_folder_is_decided_in_one_place(clean_env, tmp_path):
    clean_env.setenv("MEMNET_STATE_DIR", str(tmp_path / "state"))
    fallback = tmp_path / "state" / "expire-snapshots"
    assert expire_snapshot_dir() == fallback  # save-on-expire is on (fixture)
    clean_env.setenv("MEMNET_SAVE_ON_EXPIRE", "0")
    assert expire_snapshot_dir() is None
    assert expire_snapshot_dir(save_on=True) == fallback
    clean_env.setenv("MEMNET_SNAPSHOT_DIR", str(tmp_path / "mine"))
    assert expire_snapshot_dir(save_on=True) == tmp_path / "mine"
    assert expire_snapshot_dir(save_on=False) == tmp_path / "mine"
    source = inspect.getsource(session_mod)
    assert "DEFAULT_EXPIRE_SNAPSHOT_SUBDIR" not in source and "state_dir(" not in source
