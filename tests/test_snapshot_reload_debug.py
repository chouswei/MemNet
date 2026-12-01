"""The full snapshot re-parse is a debug check, off by default.

Saveability is an invariant of accepted writes: the codec is lossless at payload
edges (PR 293) and mutate refuses a widening past the line cap (PR 294). So
``session save``, persist base saves, checkpoint and ``session copy`` no longer
parse every emitted line back. They keep the cheap guards: the header lines
(ACL, LIM, SCHEMA) reload, every record line fits the line and value caps, and
the byte budget. ``MEMNET_DEBUG_SNAPSHOT_VERIFY=1`` turns the full re-parse back
on; a failure is ``snapshot_unsaveable``, as before.
"""

from __future__ import annotations

import pytest

import memnet.snapshot as snapshot
from memnet.checkpoint import run_checkpoint
from memnet.exceptions import MemNetError
from memnet.in_process_engine import run_argv
from memnet.output import emit_record_line
from memnet.registry import get_entry
from memnet.session import SessionStore
from memnet.snapshot import (
    capture_view,
    copy_session,
    snapshot_text,
    snapshot_text_from_view,
    write_snapshot,
)

DEBUG_ENV = "MEMNET_DEBUG_SNAPSHOT_VERIFY"
TOKEN = "test-admin-token"
MAP = ("SCHEMA PRT ; fields=id name role",)


def _open() -> str:
    argv = ["session", "open", "--ttl", "60"]
    for line in MAP:
        argv += ["--map", line]
    out = run_argv(argv)
    assert out["exit_code"] == 0, out
    return out["stdout"].split("@SESSION:", 1)[1].split("|", 1)[0].strip()


def _mutate(sid: str, statement: str) -> None:
    out = run_argv(["mutate", "--stdin", "--session", sid], stdin=statement + "\n")
    assert out["exit_code"] == 0, out


def _session_with_rows() -> str:
    sid = _open()
    _mutate(sid, "CREATE (:PRT {id: 'P1', name: 'a', role: 'r '})")
    _mutate(sid, "CREATE (:PRT {id: 'P2', name: 'b', role: 'q'})")
    _mutate(sid, "MATCH (a:PRT {id: 'P1'}), (b:PRT {id: 'P2'}) CREATE (a)-[:links]->(b)")
    return sid


def _live_ids() -> set[str]:
    out = run_argv(["session", "list"])
    return {
        line.split("@SESSION:", 1)[1].split("|", 1)[0].strip()
        for line in out["stdout"].splitlines()
        if line.startswith("@SESSION:")
    }


def _parse_calls(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """Count record lines parsed back by the snapshot module (the re-parse)."""
    calls: list[int] = []
    real = snapshot.parse_line
    monkeypatch.setattr(snapshot, "parse_line", lambda *a, **k: calls.append(1) or real(*a, **k))
    return calls


def _every_save_path(sid: str, tmp_path) -> None:
    ss = SessionStore(sid)
    write_snapshot(ss, tmp_path / "save.snap")
    with ss.lock(exclusive=True):
        view = capture_view(ss)
    snapshot_text_from_view(view, warn=False)  # persist base save
    run_checkpoint(TOKEN, directory=tmp_path / "ckpt")
    copy = copy_session(sid)
    run_argv(["session", "close", copy.session_id])


@pytest.mark.parametrize("debug", [False, True], ids=["default", "debug"])
def test_save_persist_checkpoint_and_copy_reparse_only_under_debug(
    memnet_temp, monkeypatch, tmp_path, debug
):
    monkeypatch.setenv("MEMNET_ADMIN_TOKEN", TOKEN)
    if debug:
        monkeypatch.setenv(DEBUG_ENV, "1")
    else:
        monkeypatch.delenv(DEBUG_ENV, raising=False)
    sid = _session_with_rows()
    calls = _parse_calls(monkeypatch)
    _every_save_path(sid, tmp_path)
    # Debug: 4 paths x 3 record lines (2 nodes, 1 edge).
    assert len(calls) == (12 if debug else 0)


def _lossy_encoder(monkeypatch: pytest.MonkeyPatch) -> None:
    """The pre-PR-293 encoder: payload-edge whitespace is not escaped."""
    monkeypatch.setattr(snapshot, "emit_snapshot_record_line", emit_record_line)


def test_debug_refuses_a_session_that_would_not_reload(memnet_temp, monkeypatch, tmp_path):
    sid = _session_with_rows()
    _lossy_encoder(monkeypatch)
    monkeypatch.setenv(DEBUG_ENV, "1")
    path = tmp_path / "x.snap"
    with pytest.raises(MemNetError) as ei:
        write_snapshot(SessionStore(sid), path)
    assert ei.value.code == "snapshot_unsaveable"
    assert not path.exists()
    before = _live_ids()
    raw = run_argv(["session", "copy", "--from", sid])
    assert raw["exit_code"] != 0
    assert "@ERR: snapshot_unsaveable" in raw["stderr"]
    assert _live_ids() == before


def test_default_path_trusts_the_codec(memnet_temp, monkeypatch):
    """Without the debug env a codec regression is not caught at save; the codec
    property test (tests/test_snapshot_codec_property.py) is what catches it."""
    sid = _session_with_rows()
    _lossy_encoder(monkeypatch)
    monkeypatch.delenv(DEBUG_ENV, raising=False)
    assert "@PRT: P1|a|r \n" in snapshot_text(SessionStore(sid))


# --- the cheap guards that stay on the default path ------------------------------------


@pytest.fixture
def no_debug(monkeypatch):
    monkeypatch.delenv(DEBUG_ENV, raising=False)


def _poke(sid: str, nick: str, key: str, value: str) -> None:
    """Write past mutate's guards (a future write path that skips the invariant)."""
    get_entry(sid).store.get(nick).fields[key] = value


def test_value_over_the_value_cap_is_refused(memnet_temp, no_debug, tmp_path):
    sid = _session_with_rows()
    _poke(sid, "P2", "name", "x" * 40000)
    with pytest.raises(MemNetError) as ei:
        write_snapshot(SessionStore(sid), tmp_path / "x.snap")
    assert ei.value.code == "snapshot_unsaveable"
    assert ei.value.message == "PRT nick=P2 limit_exceeded value_bytes|40000/32768"


def test_line_over_the_line_cap_is_refused(memnet_temp, no_debug, monkeypatch, tmp_path):
    sid = _session_with_rows()
    _poke(sid, "P2", "name", "x" * 60)
    monkeypatch.setenv("MEMNET_MAX_LINE_BYTES", "64")
    ss = SessionStore(sid)
    ss.caps = snapshot.Caps()
    with pytest.raises(MemNetError) as ei:
        write_snapshot(ss, tmp_path / "x.snap")
    assert ei.value.code == "snapshot_unsaveable"
    assert ei.value.message == "PRT nick=P2 limit_exceeded line_bytes|71/64"


def test_schema_key_that_does_not_reload_is_refused(memnet_temp, no_debug, tmp_path):
    sid = _session_with_rows()
    _poke(sid, "P2", "foo bar", "x")
    with pytest.raises(MemNetError) as ei:
        write_snapshot(SessionStore(sid), tmp_path / "x.snap")
    assert ei.value.code == "snapshot_unsaveable"


def test_copy_of_a_session_that_would_not_reload_registers_nothing(
    memnet_temp, no_debug, monkeypatch
):
    monkeypatch.setenv("MEMNET_MAX_SESSIONS", "2")
    sid = _session_with_rows()
    _poke(sid, "P2", "name", "x" * 40000)
    before = _live_ids()
    raw = run_argv(["session", "copy", "--from", sid])
    assert raw["exit_code"] != 0
    assert "@ERR: snapshot_unsaveable" in raw["stderr"]
    assert _live_ids() == before
    # At cap 2 with one session live, a leaked slot claim would refuse this copy.
    _poke(sid, "P2", "name", "b")
    raw = run_argv(["session", "copy", "--from", sid])
    assert raw["exit_code"] == 0, raw["stderr"]
