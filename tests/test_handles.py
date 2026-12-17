"""Node handles (memnet.handles): kept for PROXY follow after typed walks left (#376).

A handle is ``h_`` plus base32 of an HMAC keyed by the session id, so it is
opaque, stable while the nickname lives and never resolves in another session.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from memnet import handles
from memnet.exceptions import MemNetError
from memnet.in_process_engine import run_argv
from memnet.mutate_gate import MutateGate
from memnet.session import close_session, get_session, open_session

_MAP = ["SCHEMA T ; fields=id name"]


def _apply(ss, *stmts):
    return MutateGate(ss).apply(list(stmts), mode="mutate", allow_new_relation=True)


def _open():
    ss = open_session(map_lines=list(_MAP))
    _apply(ss, "CREATE (:T {id: 'QxAlpha', name: 'first'})", "CREATE (:T {id: 'QxBravo'})")
    return ss


def _node(ss, nick: str):
    return ss.store.match_nickname(nick)[0]


def test_handle_is_opaque_and_resolves_in_its_session(memnet_temp):
    ss = _open()
    rec = _node(ss, "QxAlpha")
    h = handles.handle_for(ss.session_id, rec, "node")
    assert handles.is_handle(h) and len(h) == 2 + handles.HANDLE_LEN
    assert "QxAlpha" not in h and rec.hid not in h
    assert handles.resolve_handle(ss.store, ss.session_id, h).hid == rec.hid


def test_handle_from_other_session_is_stale(memnet_temp):
    ss, other = _open(), _open()  # same nicknames: a handle is keyed by session too
    h = handles.handle_for(ss.session_id, _node(ss, "QxAlpha"), "node")
    with pytest.raises(MemNetError) as exc:
        handles.resolve_handle(other.store, other.session_id, h)
    assert exc.value.code == "stale_handle"


def test_deleted_node_handle_is_stale(memnet_temp):
    ss = _open()
    h = handles.handle_for(ss.session_id, _node(ss, "QxBravo"), "node")
    _apply(ss, "MATCH (n {id: 'QxBravo'}) DETACH DELETE n")
    with pytest.raises(MemNetError) as exc:
        handles.resolve_handle(ss.store, ss.session_id, h)
    assert exc.value.code == "stale_handle"


def test_handle_stable_across_save_and_load(memnet_temp, tmp_path: Path):
    ss = _open()
    sid = ss.session_id
    h = handles.handle_for(sid, _node(ss, "QxAlpha"), "node")
    path = tmp_path / "h.snap"
    saved = run_argv(["session", "save", "--file", str(path), "--session", sid])
    assert saved["exit_code"] == 0, saved["stderr"]
    close_session(sid)
    loaded = run_argv(["session", "load", "--file", str(path), "--keep-id"])
    assert loaded["exit_code"] == 0, loaded["stderr"]
    again = get_session(sid)
    assert handles.resolve_handle(again.store, sid, h).fields["name"] == "first"
