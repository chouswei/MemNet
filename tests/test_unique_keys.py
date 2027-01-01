"""Unique keys (MN-REQ-21.13; MN-VER-21-S13).

Driven through the product gateway (see ``record_fixtures``). Records are not
covered here.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from record_fixtures import MAP, Desk, delete, node, rename
from test_stable_ids import (
    OTHER_MAP,
    as_kind,
    declare,
    declared,
    new_sid,
    open_with,
    refused_call,
    refused_write,
    save,
    snapshot_lines,
)

UNIQUE = ("--unique", "PRT.name")
VIOLATION = "unique_violation|PRT.name"


@pytest.fixture
def desk(memnet_temp, tmp_path, monkeypatch):
    return Desk(tmp_path, monkeypatch)


def _touch(key: str) -> str:
    return f"MATCH (n {{id: '{key}'}}) SET n.role = 'touched'"


def _legacy_duplicates(desk: Desk) -> Path:
    """A file holding two PRT nodes named ``x`` under a ``PRT.name`` declaration."""
    plain = open_with(desk)
    desk.write(plain, node("A", "x"), node("B", "x"))
    lines = save(desk, plain, "dups.snap").read_text(encoding="utf-8").split("\n")
    keyed = open_with(desk, *UNIQUE)
    header = next(x for x in snapshot_lines(desk, keyed) if x.startswith("#@DECL: "))
    at = next(i for i, x in enumerate(lines) if x.startswith("@SNAP:")) + 1
    lines.insert(at, header)
    path = desk.tmp_path / "legacy.snap"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def test_s13_duplicate_create_and_set_refused_unchanged(desk):
    sid = open_with(desk, *UNIQUE)
    desk.write(sid, node("A", "x"))
    refused_write(desk, sid, VIOLATION, node("B", "x"))
    refused_write(desk, sid, VIOLATION, node("B", "x"), verb="add")
    refused_write(desk, sid, VIOLATION, node("B", "y"), node("C", "y"))
    desk.write(sid, node("B", "y"))
    refused_write(desk, sid, VIOLATION, rename("B", "x"))
    refused_write(desk, sid, VIOLATION, node("C", "z"), rename("B", "x"))
    # another kind is not constrained, and neither is an undeclared session
    desk.write(sid, as_kind("OTH", "O1", "x"), as_kind("OTH", "O2", "x"))
    plain = desk.open()
    desk.write(plain, node("A", "x"), node("B", "x"))


def test_s13_swap_value_in_one_batch_allowed(desk):
    sid = open_with(desk, *UNIQUE)
    desk.write(sid, node("A", "x"), node("B", "y"))
    desk.write(sid, rename("A", "y"), rename("B", "x"))
    refused_write(desk, sid, VIOLATION, node("C", "x"))
    desk.write(sid, delete("B"), node("C", "x"))
    desk.write(sid, rename("A", "z"), node("D", "y"))
    refused_write(desk, sid, VIOLATION, node("E", "y"))


def test_s13_empty_or_missing_value_not_conflicting(desk):
    sid = open_with(desk, *UNIQUE)
    desk.write(sid, "CREATE (:PRT {id: 'A', role: 'r'})", "CREATE (:PRT {id: 'B', role: 'r'})")
    desk.write(sid, node("C", ""), node("D", ""))
    desk.write(sid, _touch("A"), _touch("C"))
    desk.write(sid, node("E", "x"))
    refused_write(desk, sid, VIOLATION, node("F", "x"))


def test_s13_kind_change_checked(desk):
    sid = open_with(desk, *UNIQUE)
    desk.write(sid, node("A", "x"), as_kind("OTH", "B", "x"))
    refused_write(desk, sid, VIOLATION, delete("B"), node("B", "x"))
    desk.write(sid, delete("B"), node("B", "y"))


def test_s13_revive_and_load_checked(desk):
    sid = open_with(desk, "--stable-ids", *UNIQUE)
    desk.write(sid, node("A", "x"))
    desk.write(sid, delete("A"))
    desk.write(sid, node("B", "x"))
    refused_write(desk, sid, VIOLATION, node("A", "x"), flags=("--revive", "A"))
    result = desk.commit(sid, [node("A", "y")], "--revive", "A")
    assert result.exit_code == 0, result.stderr

    saved = save(desk, sid, "keyed.snap")
    result = desk.ok(["session", "load", "--file", str(saved)])
    assert "unique_violated" not in result.stdout + result.stderr
    refused_write(desk, new_sid(result.stdout), VIOLATION, node("C", "x"))


def test_s13_declare_unique_on_existing_duplicates_refused(desk):
    sid = desk.open()
    desk.write(sid, node("A", "x"), node("B", "x"))
    argv = ["session", "declare", "--session", sid, *UNIQUE]
    refused_call(desk, sid, VIOLATION, argv)
    desk.write(sid, node("C", "x"))
    desk.write(sid, rename("B", "y"), rename("C", "z"))
    declare(desk, sid, *UNIQUE)
    assert desk.entries(sid)[-1]["kind"] == "declare"
    assert declared(desk, sid)["unique"] == {"PRT": ["name"]}
    refused_write(desk, sid, VIOLATION, node("D", "x"))


def test_s13_legacy_load_with_duplicates_warns_and_blocks_touching_writes(desk):
    legacy = _legacy_duplicates(desk)
    result = desk.ok(["session", "load", "--file", str(legacy)])
    assert f"@WRN: unique_violated|{UNIQUE[1]}" in result.stdout + result.stderr
    sid = new_sid(result.stdout)
    refused_write(desk, sid, VIOLATION, _touch("A"))
    refused_write(desk, sid, VIOLATION, _touch("B"))
    refused_write(desk, sid, VIOLATION, node("C", "x"))
    desk.write(sid, node("D", "z"))
    desk.write(sid, rename("B", "y"))
    desk.write(sid, _touch("A"), _touch("B"))
    refused_write(desk, sid, VIOLATION, rename("B", "x"))


def test_s13_persists_across_restart_and_copy(desk):
    sid = open_with(desk, *UNIQUE, "--unique", "OTH.name")
    desk.write(sid, node("A", "x"), as_kind("OTH", "O1", "x"))
    want = {"PRT": ["name"], "OTH": ["name"]}
    assert declared(desk, sid)["unique"] == want
    desk.restart(sid)
    saved = save(desk, sid, "unique.snap")
    copied = new_sid(desk.ok(["session", "copy", "--from", sid]).stdout)
    loaded = new_sid(desk.ok(["session", "load", "--file", str(saved)]).stdout)
    for each in (sid, copied, loaded):
        assert declared(desk, each)["unique"] == want
        refused_write(desk, each, VIOLATION, node("B", "x"))
        refused_write(desk, each, "unique_violation|OTH.name", as_kind("OTH", "O2", "x"))


def test_s13_mcp_unique_keys(desk):
    pytest.importorskip("mcp")
    from memnet_mcp import server

    def call(coro) -> dict:
        return json.loads(asyncio.run(coro))

    raw = call(server.session_open(map_lines=[MAP, OTHER_MAP], unique=[UNIQUE[1]]))
    assert raw["exit_code"] == 0, raw
    sid = raw["session_id"]
    raw = call(server.mutate([node("A", "x")], session=sid))
    assert raw["exit_code"] == 0, raw
    raw = call(server.mutate([node("B", "x")], session=sid))
    assert raw["exit_code"] != 0
    assert VIOLATION in raw["stderr"]

    other = call(server.session_open(map_lines=[MAP]))["session_id"]
    raw = call(server.mutate([node("A", "x"), node("B", "x")], session=other))
    assert raw["exit_code"] == 0, raw
    raw = call(server.session_declare(session=other, unique=[UNIQUE[1]]))
    assert raw["exit_code"] != 0
    assert VIOLATION in raw["stderr"]
