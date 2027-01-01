"""Net changes between two revisions (MN-REQ-21.11; MN-VER-21-S11), through the gateway.

The same case on a record, across sessions, needs records and is not covered here.
"""

from __future__ import annotations

import asyncio
import json

import pytest

from memnet.gql_read import parse_reply
from record_fixtures import PLAIN_TOKEN, Desk, delete, link, node, parse_changes, rename

QUERY = "MATCH (p:PRT) RETURN p.id, p.name LIMIT 50"


@pytest.fixture
def desk(memnet_temp, tmp_path, monkeypatch):
    return Desk(tmp_path, monkeypatch)


def _three_revs(desk: Desk) -> str:
    """rev 1: A B C. rev 2: rename A, delete C, add D. rev 3: edge A-D."""
    sid = desk.open()
    desk.write(sid, node("A", "a"), node("B", "b"), node("C", "c"))
    desk.write(sid, rename("A", "a2"), delete("C"), node("D", "d"))
    desk.write(sid, link("A", "D", "E1"))
    return sid


def _changes(desk: Desk, sid: str, *args: str) -> tuple[dict[str, str], list[dict]]:
    return parse_changes(desk.ok(["query", "changes", "--session", sid, *args]).stdout)


def _key(item: dict) -> str:
    return item["id"].removeprefix("n:").removeprefix("e:")


def _ops(items: list[dict]) -> dict[str, str]:
    return {_key(item): item["op"] for item in items}


def _counts(stat: dict[str, str]) -> tuple[str, str, str]:
    return stat["added"], stat["changed"], stat["removed"]


def test_s11_add_change_remove_across_revs(desk):
    sid = _three_revs(desk)
    log, state = desk.log_bytes(sid), desk.state_lines(sid)
    stat, items = _changes(desk, sid, "--from-rev", "1")
    assert (stat["from"], stat["to"], stat["more"]) == ("1", "3", "0")
    assert _ops(items) == {"A": "changed", "C": "removed", "D": "added", "E1": "added"}
    assert _counts(stat) == ("2", "1", "1")
    by_key = {_key(item): item for item in items}
    assert by_key["A"]["fields"]["name"] == "a2"
    assert by_key["D"]["fields"]["name"] == "d"
    assert "fields" not in by_key["C"]
    assert all(item["tag"] for item in items)
    stat, items = _changes(desk, sid, "--from-rev", "0", "--to-rev", "1")
    assert (stat["from"], stat["to"]) == ("0", "1")
    assert _ops(items) == {"A": "added", "B": "added", "C": "added"}
    assert (desk.log_bytes(sid), desk.state_lines(sid)) == (log, state)


def test_s11_create_then_delete_is_absent(desk):
    sid = desk.open()
    desk.write(sid, node("A"))
    desk.write(sid, node("GONE"))
    desk.write(sid, delete("GONE"))
    stat, items = _changes(desk, sid, "--from-rev", "1")
    assert items == []
    assert _counts(stat) == ("0", "0", "0")


def test_s11_same_rev_is_empty(desk):
    sid = _three_revs(desk)
    for rev in ("0", "2", "3"):
        stat, items = _changes(desk, sid, "--from-rev", rev, "--to-rev", rev)
        assert items == []
        assert (_counts(stat), stat["more"]) == (("0", "0", "0"), "0")


def test_s11_equals_diff_of_two_as_of_reads(desk):
    sid = _three_revs(desk)

    def read(rev: str) -> dict[str, str]:
        argv = ["query", "gql-read", "--session", sid, "--query", QUERY, "--as-of", rev]
        reply = parse_reply(desk.ok(argv).stdout)
        assert reply is not None
        return dict(list(row.values()) for row in reply["rows"])

    for start, end in (("1", "2"), ("1", "3"), ("0", "2")):
        old, new = read(start), read(end)
        expected = {key: "added" for key in new.keys() - old.keys()}
        expected |= {key: "removed" for key in old.keys() - new.keys()}
        expected |= {key: "changed" for key in old.keys() & new.keys() if old[key] != new[key]}
        _stat, items = _changes(desk, sid, "--from-rev", start, "--to-rev", end)
        assert _ops([item for item in items if _key(item) != "E1"]) == expected


def test_s11_returns_only_net_changes(desk):
    sid = desk.open()
    desk.write(sid, node("A", "a"), node("B", "b"))
    desk.write(sid, rename("A", "tmp"))
    desk.write(sid, rename("B", "b2"))
    desk.write(sid, rename("A", "a"))
    stat, items = _changes(desk, sid, "--from-rev", "1")
    assert _ops(items) == {"B": "changed"}
    assert _counts(stat) == ("0", "1", "0")
    assert "@OP:" not in desk.ok(["query", "changes", "--session", sid, "--from-rev", "1"]).stdout


def test_s11_schema_widening_not_a_change(desk):
    sid = desk.open()
    desk.write(sid, node("A"), node("B"))
    desk.write(sid, "MATCH (n {id: 'A'}) SET n.colour = 'red'")
    _stat, items = _changes(desk, sid, "--from-rev", "1")
    assert _ops(items) == {"A": "changed"}


def test_s11_paging_stable(desk):
    sid = desk.open()
    desk.write(sid, *[node(f"P{i}") for i in (3, 0, 4, 1, 2)])
    _stat, whole = _changes(desk, sid, "--from-rev", "0")
    assert sorted(_key(item) for item in whole) == ["P0", "P1", "P2", "P3", "P4"]
    for _again in range(2):
        paged: list[dict] = []
        for offset, more in ((0, "1"), (2, "1"), (4, "0")):
            argv = ("--from-rev", "0", "--limit", "2", "--offset", str(offset))
            stat, items = _changes(desk, sid, *argv)
            assert stat["more"] == more
            assert len(items) <= 2
            paged += items
        assert paged == whole


@pytest.mark.parametrize(
    ("args", "code"),
    [
        (("--from-rev", "3", "--to-rev", "1"), "invalid_field"),
        (("--from-rev", "9"), "rev_unavailable"),
        (("--from-rev", "1", "--to-rev", "9"), "rev_unavailable"),
        (("--from-rev=-1",), "rev_unavailable"),
    ],
    ids=["reversed", "unknown-from", "unknown-to", "negative"],
)
def test_s11_reversed_or_unknown_rev_refused(desk, args, code):
    sid = _three_revs(desk)
    log, state = desk.log_bytes(sid), desk.state_lines(sid)
    result = desk.refused(["query", "changes", "--session", sid, *args], code)
    assert "@CHANGE:" not in result.stdout
    assert (desk.log_bytes(sid), desk.state_lines(sid)) == (log, state)


def test_s11_persist_off_refused(desk):
    desk.stop_persist()
    sid = desk.open()
    desk.refused(["query", "changes", "--session", sid, "--from-rev", "0"], "persist_off")


def test_s11_acl_denied(desk):
    sid = _three_revs(desk)
    desk.ok(["session", "acl-enable", "--session", sid])
    desk.ok(["session", "acl-grant", "--session", sid, "--caller", "bob"])
    argv = ["query", "changes", "--session", sid, "--from-rev", "1", "--caller"]
    denied = desk.refused([*argv, "alice"], "acl_")
    assert "@CHANGE:" not in denied.stdout
    assert parse_changes(desk.ok([*argv, "bob"]).stdout)[1]
    desk.refused([*argv, "bob"], "forbidden", token=PLAIN_TOKEN)


def test_s11_after_restart_and_restore(desk):
    sid = _three_revs(desk)
    before = _changes(desk, sid, "--from-rev", "1")
    for come_back in (desk.restart, desk.restore):
        come_back(sid)
        assert _changes(desk, sid, "--from-rev", "1") == before


def test_s11_mcp_changes(desk):
    pytest.importorskip("mcp")
    from memnet_mcp import server

    sid = _three_revs(desk)
    raw = json.loads(asyncio.run(server.changes(from_rev=1, session=sid)))
    assert raw["exit_code"] == 0, raw
    assert parse_changes(raw["stdout"]) == _changes(desk, sid, "--from-rev", "1")
    raw = json.loads(
        asyncio.run(server.changes(from_rev=0, to_rev=1, limit=1, offset=1, session=sid))
    )
    assert raw["exit_code"] == 0, raw
    stat, items = parse_changes(raw["stdout"])
    assert (stat["to"], stat["more"], len(items)) == ("1", "1", 1)
