"""Mutate refuses a write that widens a tag past the line cap on ANY row of it.

An undeclared key on one row adds a column to every row of that tag in the
snapshot, and an empty column still costs one ``|`` byte. Before this check,
mutate measured only the rows it touched, so a row already at the cap went one
byte over when a sibling widened the tag: mutate accepted the write and save
later refused ``snapshot_unsaveable ... line_bytes|201/200``. The write itself
must be refused ``limit_exceeded line_bytes|<n>/<max>``, naming the row that
would overflow, and leave the session saveable.
"""

from __future__ import annotations

import pytest

from memnet.config import Caps
from memnet.exceptions import MemNetError
from memnet.in_process_engine import run_argv
from memnet.mutate_gate import MutateGate
from memnet.session import SessionStore, open_session
from memnet.snapshot import load_snapshot, snapshot_text, write_snapshot

CAP = 200
MAP = ["SCHEMA PRT ; fields=id name role"]
# "@PRT: P1|a|" is 11 bytes, so a 189-byte role makes P1's line exactly 200.
FULL_ROLE = "x" * 189


def _line(ss, nick: str) -> str:
    return next(ln for ln in snapshot_text(ss).split("\n") if ln.startswith("@PRT: " + nick + "|"))


def _session(role: str = FULL_ROLE):
    ss = open_session(map_lines=MAP)
    ss.caps.max_line_bytes = CAP
    MutateGate(ss).apply([f"CREATE (:PRT {{id: 'P1', name: 'a', role: '{role}'}})"], mode="mutate")
    return ss


def _rows(ss) -> dict[str, dict[str, str]]:
    return {r.fields.get("id", ""): dict(r.fields) for r in ss.store._by_hid.values()}


def _refused(ss, lines: list[str]) -> MemNetError:
    before = _rows(ss)
    with pytest.raises(MemNetError) as ei:
        MutateGate(ss).apply(lines, mode="mutate")
    assert ei.value.code == "limit_exceeded"
    assert _rows(ss) == before  # rolled back
    snapshot_text(ss)  # still saveable
    return ei.value


def test_recorded_repro_widen_refused_at_mutate_and_session_saves(memnet_temp, monkeypatch):
    """The measured repro (u1root/widen_probe.py) through the public mutate verb."""
    monkeypatch.setenv("MEMNET_MAX_LINE_BYTES", str(CAP))
    monkeypatch.setenv("MEMNET_MAX_VALUE_BYTES", str(CAP))
    o = run_argv(["session", "open", "--map", "SCHEMA PRT ; fields=id name role", "--ttl", "60"])
    sid = o["stdout"].split("@SESSION:", 1)[1].split("|", 1)[0].strip()
    r1 = run_argv(
        ["mutate", "--stdin", "--session", sid],
        stdin=f"CREATE (:PRT {{id: 'P1', name: 'a', role: '{FULL_ROLE}'}})\n",
    )
    assert r1["exit_code"] == 0
    ss = SessionStore(sid, Caps())
    p1_line = _line(ss, "P1")
    assert len(p1_line.encode()) == CAP

    r2 = run_argv(
        ["mutate", "--stdin", "--session", sid],
        stdin="CREATE (:PRT {id: 'P2', name: 'b', role: 'c', zz: 'q'})\n",
    )
    assert r2["exit_code"] != 0
    assert f"limit_exceeded|line_bytes {CAP + 1}/{CAP} PRT nick=P1" in r2["stderr"]
    ss = SessionStore(sid, Caps())
    assert ss.store.get("P2") is None
    assert _line(ss, "P1") == p1_line
    snapshot_text(ss)  # saveable: no snapshot_unsaveable


def test_widen_pushing_untouched_row_over_cap_refused(memnet_temp):
    ss = _session()
    err = _refused(ss, ["CREATE (:PRT {id: 'P2', name: 'b', role: 'c', zz: 'q'})"])
    assert err.message == f"line_bytes|{CAP + 1}/{CAP} PRT nick=P1"


def test_set_on_short_row_widening_long_sibling_refused(memnet_temp):
    ss = _session()
    MutateGate(ss).apply(["CREATE (:PRT {id: 'P2', name: 'b', role: 'c'})"], mode="mutate")
    err = _refused(ss, ["MATCH (n:PRT {id: 'P2'}) SET n.zz = 'q'"])
    assert err.message == f"line_bytes|{CAP + 1}/{CAP} PRT nick=P1"


def test_second_holder_of_an_undeclared_key_widens_again(memnet_temp):
    # The emit list carries an undeclared key once per row holding it, so a second
    # holder adds one more column to every row (P1 grows from 199 to 200 to 201).
    ss = _session("x" * 188)
    MutateGate(ss).apply(["CREATE (:PRT {id: 'P2', name: 'b', role: 'c', zz: 'q'})"], mode="mutate")
    assert len(_line(ss, "P1").encode()) == CAP
    err = _refused(ss, ["CREATE (:PRT {id: 'P3', name: 'd', role: 'e', zz: 'r'})"])
    assert err.message == f"line_bytes|{CAP + 1}/{CAP} PRT nick=P1"


def test_widen_after_save_and_load_refused(memnet_temp, monkeypatch, tmp_path):
    # A loaded session starts from the widths load already checked.
    monkeypatch.setenv("MEMNET_MAX_LINE_BYTES", str(CAP))
    path = tmp_path / "s.mnsnap"
    write_snapshot(_session(), path)
    loaded = load_snapshot(path, caps=Caps())
    assert loaded.caps.max_line_bytes == CAP
    err = _refused(loaded, ["CREATE (:PRT {id: 'P2', name: 'b', role: 'c', zz: 'q'})"])
    assert err.message == f"line_bytes|{CAP + 1}/{CAP} PRT nick=P1"


def test_widen_that_stays_under_cap_is_accepted(memnet_temp):
    ss = _session("x" * 188)  # 199 bytes
    MutateGate(ss).apply(["CREATE (:PRT {id: 'P2', name: 'b', role: 'c', zz: 'q'})"], mode="mutate")
    assert len(_line(ss, "P1").encode()) == CAP
    assert ss.store.get("P2") is not None
    snapshot_text(ss)


def test_narrowing_is_not_refused(memnet_temp):
    ss = _session("x" * 188)
    MutateGate(ss).apply(["CREATE (:PRT {id: 'P2', name: 'b', role: 'c', zz: 'q'})"], mode="mutate")
    assert len(_line(ss, "P1").encode()) == CAP
    MutateGate(ss).apply(["MATCH (n {id: 'P2'}) DETACH DELETE n"], mode="mutate")
    assert ss.store.get("P2") is None
    assert len(_line(ss, "P1").encode()) == CAP - 1
    snapshot_text(ss)


def test_refused_widen_then_same_widen_again_is_still_refused(memnet_temp):
    # The refused batch rolls back; the retry must be measured against the
    # rolled-back widths, not the widths the refused check saw.
    ss = _session()
    first = _refused(ss, ["CREATE (:PRT {id: 'P2', name: 'b', role: 'c', zz: 'q'})"])
    again = _refused(ss, ["CREATE (:PRT {id: 'P2', name: 'b', role: 'c', zz: 'q'})"])
    assert again.message == first.message


def test_widening_write_with_an_over_cap_incident_edge_refused(memnet_temp):
    # EDG is a fixed tag (an undeclared key on it is refused), so an edge line is
    # never widened. A widening batch must still measure the edges it writes.
    ss = _session("x" * 10)
    MutateGate(ss).apply(["CREATE (:PRT {id: 'P2', name: 'b', role: 'c'})"], mode="mutate")
    err = _refused(
        ss,
        [
            "MATCH (n:PRT {id: 'P2'}) SET n.zz = 'q'",
            "MATCH (a:PRT {id: 'P1'}),(b:PRT {id: 'P2'}) "
            f"CREATE (a)-[:owns {{id: 'E1', attrs: '{'y' * 190}'}}]->(b)",
        ],
    )
    assert err.message.startswith("line_bytes|")
    assert int(err.message.split("|")[1].split("/")[0]) > CAP


def test_bypass_import_widening_a_long_row_refused(memnet_temp):
    """import_absorb goes through the same check (bypass_caps.BypassGuard)."""
    from memnet.import_absorb import (
        absorb_working_memory_slice,
        export_working_memory_slice,
        reset_import_guard_for_tests,
    )

    reset_import_guard_for_tests()
    try:
        member = open_session(map_lines=MAP)
        MutateGate(member).apply(
            ["CREATE (:PRT {id: 'P9', name: 'b', role: 'c', zz: 'q'})"], mode="mutate"
        )
        lead = _session()
        before = _rows(lead)
        with pytest.raises(MemNetError) as ei:
            absorb_working_memory_slice(
                lead,
                export_working_memory_slice(member, anchors=["P9"], depth=1),
                enable_guard=False,
            )
        assert ei.value.code == "limit_exceeded"
        assert ei.value.message == f"line_bytes|{CAP + 1}/{CAP} PRT nick=P1"
        assert _rows(lead) == before
        snapshot_text(lead)
    finally:
        reset_import_guard_for_tests()
