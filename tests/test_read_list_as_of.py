"""``read list`` at a named revision (MN-REQ-21.16; MN-VER-21-S16), CLI and MCP.

Expected rows are what live ``read list`` returned when the session was at that
revision. A revision from an earlier session of a record needs records and is not
covered here.
"""

from __future__ import annotations

import asyncio
import json

import pytest

from memnet.in_process_engine import run_argv
from record_fixtures import PLAIN_TOKEN, Desk, delete, node, rename

FLAG = "--as-of-rev"
MCP_PARAM = "as_of_rev"
FILTERS = [
    (),
    ("--tag", "PRT"),
    ("--where", "name=a"),
    ("--where", "name=a*", "--where", "role=r"),
    ("--active-only",),
]


@pytest.fixture
def desk(memnet_temp, tmp_path, monkeypatch):
    return Desk(tmp_path, monkeypatch)


def _rows(desk: Desk, sid: str, *args: str) -> str:
    return desk.ok(["read", "list", "--session", sid, *args]).stdout


def _history(desk: Desk, filters: tuple[str, ...] = ()) -> tuple[str, list[str]]:
    """A session at revision 3, and the live listing seen at revisions 0..3."""
    sid = desk.open()
    seen = [_rows(desk, sid, *filters)]
    for lines in (
        [node("A", "a"), node("B", "b")],
        [rename("A", "a2"), node("C", "a")],
        [delete("B")],
    ):
        desk.write(sid, *lines)
        seen.append(_rows(desk, sid, *filters))
    return sid, seen


def test_s16_cli_and_mcp_return_state_at_rev(desk):
    pytest.importorskip("mcp")
    from memnet_mcp import server

    sid, seen = _history(desk)
    assert seen[1] != seen[3]
    assert _rows(desk, sid, FLAG, "1") == seen[1]
    out = run_argv(["read", "list", "--session", sid, FLAG, "2"])
    assert (out["exit_code"], out["stdout"]) == (0, seen[2]), out
    raw = json.loads(asyncio.run(server.read_list(**{MCP_PARAM: 1}, session=sid)))
    assert raw["exit_code"] == 0, raw
    assert raw["stdout"] == seen[1]


@pytest.mark.parametrize("filters", FILTERS, ids=["none", "tag", "where", "two-where", "active"])
def test_s16_filters_apply_to_old_state(desk, filters):
    sid, seen = _history(desk, filters)
    for rev in (1, 2, 3):
        assert _rows(desk, sid, FLAG, str(rev), *filters) == seen[rev]


def test_s16_mcp_filters_apply_to_old_state(desk):
    pytest.importorskip("mcp")
    from memnet_mcp import server

    sid, seen = _history(desk, ("--where", "name=a"))
    call = server.read_list(tag="PRT", where=["name=a"], session=sid, **{MCP_PARAM: 1})
    raw = json.loads(asyncio.run(call))
    assert raw["exit_code"] == 0, raw
    assert seen[1] != seen[3]
    assert raw["stdout"] == seen[1]


def test_s16_rev_zero_and_head(desk):
    sid, seen = _history(desk)
    assert _rows(desk, sid, FLAG, "0") == seen[0]
    assert _rows(desk, sid, FLAG, "3") == seen[3]


@pytest.mark.parametrize("rev", ["4", "-1"])
def test_s16_unknown_rev_refused(desk, rev):
    sid, _seen = _history(desk)
    log, state = desk.log_bytes(sid), desk.state_lines(sid)
    result = desk.refused(["read", "list", "--session", sid, f"{FLAG}={rev}"], "rev_unavailable")
    assert result.stdout == ""
    assert (desk.log_bytes(sid), desk.state_lines(sid)) == (log, state)


def test_s16_persist_off_refused(desk):
    desk.stop_persist()
    sid = desk.open()
    desk.write(sid, node("A"))
    argv = ["read", "list", "--session", sid, FLAG, "0"]
    result = desk.refused(argv, "rev_unavailable|persist_off")
    assert result.stdout == ""


def test_s16_acl_revoked_caller_refused(desk):
    sid, seen = _history(desk)
    desk.ok(["session", "acl-enable", "--session", sid])
    grant = ["session", "acl-grant", "--session", sid, "--caller", "bob"]
    desk.ok(grant)
    argv = ["read", "list", "--session", sid, FLAG, "1", "--caller", "bob"]
    assert desk.ok(argv).stdout == seen[1]
    desk.ok([*grant, "--no-pin-map"])
    result = desk.refused(argv, "acl_")
    assert result.stdout == ""
    desk.refused(argv, "forbidden", token=PLAIN_TOKEN)


def test_s16_live_session_untouched(desk):
    sid, seen = _history(desk)
    log, state = desk.log_bytes(sid), desk.state_lines(sid)
    assert _rows(desk, sid, FLAG, "1") == seen[1]
    assert (desk.log_bytes(sid), desk.state_lines(sid)) == (log, state)
    assert _rows(desk, sid) == seen[3]


def test_s16_after_restart_and_restore(desk):
    sid, seen = _history(desk)
    for come_back in (desk.restart, desk.restore):
        come_back(sid)
        assert _rows(desk, sid, FLAG, "1") == seen[1]
        assert _rows(desk, sid, FLAG, "2") == seen[2]
