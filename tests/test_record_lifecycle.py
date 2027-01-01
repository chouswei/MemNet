"""Records that outlive sessions, and the permanent lifecycle.

MN-REQ-21.1, 21.2; MN-VER-21-S01, S02. Driven through the product gateway (see
``record_fixtures``). Operator deletion is in ``test_record_delete``.
"""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from memnet import persist
from memnet.checkpoint import MANIFEST_NAME, run_checkpoint, verify_checkpoint
from memnet.in_process_engine import run_argv
from memnet.registry import get_entry, list_entries
from memnet.session import set_now_override
from memnet_mcp.product_gateway import ProductGateway
from record_fixtures import (
    MAP,
    PLAIN_TOKEN,
    Desk,
    delete,
    node,
    parse_changes,
    parse_history,
    rename,
    sha256,
)
from test_oplog import _forget
from test_stable_ids import declare, declared, new_sid, save, session_count

RID = "desk/board-1"
OTHER_RID = "desk/board-2"
TOKEN = "test-admin-token"


@pytest.fixture
def desk(memnet_temp, tmp_path, monkeypatch):
    return Desk(tmp_path, monkeypatch)


# --- helpers (also used by test_record_delete) -------------------------------------------


def open_argv(rid: str, *flags: str) -> list[str]:
    return ["session", "open", "--map", MAP, "--record", rid, *flags]


def open_record(desk: Desk, rid: str, *flags: str, **kwargs) -> str:
    return new_sid(desk.ok(open_argv(rid, *flags), **kwargs).stdout)


def close(desk: Desk, sid: str) -> str:
    return desk.ok(["session", "close", "--session", sid]).stdout


def records_root(desk: Desk) -> Path:
    return desk.state / "records"


def record_dir(desk: Desk, rid: str) -> Path:
    return records_root(desk) / sha256(rid)


def record_json(desk: Desk, rid: str) -> dict:
    return json.loads((record_dir(desk, rid) / "record.json").read_text(encoding="utf-8"))


def record_entries(desk: Desk, rid: str) -> list[dict]:
    text = (record_dir(desk, rid) / "ops.jsonl").read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines()]


def revs(desk: Desk, rid: str) -> list[int]:
    return [entry["rev"] for entry in record_entries(desk, rid)]


def tree(path: Path) -> dict[str, bytes]:
    """Every file below ``path`` with its bytes."""
    if not path.exists():
        return {}
    return {
        item.relative_to(path).as_posix(): item.read_bytes()
        for item in sorted(path.rglob("*"))
        if item.is_file()
    }


def rows(desk: Desk, sid: str, *args: str) -> str:
    return desk.ok(["read", "list", "--session", sid, *args]).stdout


def live_ids() -> set[str]:
    return {entry.meta.session_id for entry in list_entries()}


def bounce(desk: Desk) -> None:
    """Restart with nothing carried over in memory: a new worker and gateway."""
    for sid in live_ids():
        _forget(sid)
    desk.stop_persist()
    desk.start_persist()
    desk.gateway = ProductGateway.load(str(desk.config))


def later(minutes: int) -> None:
    """Move the session clock ahead and run a sweep."""
    set_now_override(datetime.now(UTC) + timedelta(minutes=minutes))
    out = run_argv(["session", "list"])
    assert out["exit_code"] == 0, out


def assert_unreadable(desk: Desk, sid: str) -> None:
    result = desk.call(["read", "list", "--session", sid])
    assert result.exit_code != 0, result.stdout
    assert "session_" in result.stderr, result.stderr


def assert_record_forbidden(desk: Desk, argv: list[str], **kwargs) -> None:
    """The gateway says ``forbidden_record``; the engine says ``record_forbidden``."""
    result = desk.call(argv, **kwargs)
    assert result.exit_code != 0, (argv, result.stdout)
    assert "forbidden_record" in result.stderr or "record_forbidden" in result.stderr, (
        argv,
        result.stderr,
    )


# --- S01: a record outlives its sessions -------------------------------------------------


def test_s01_record_survives_close_and_reopen(desk):
    first = open_record(desk, RID)
    desk.write(first, node("A"))
    desk.write(first, node("B"))
    want = desk.state_lines(first)
    log = (record_dir(desk, RID) / "ops.jsonl").read_bytes()
    assert record_json(desk, RID)["session"] == first
    assert not (desk.state / "oplog" / first).exists()

    assert "@STAT: record|kept" in close(desk, first)
    assert_unreadable(desk, first)
    assert record_json(desk, RID)["session"] is None
    assert (record_dir(desk, RID) / "base.snap").is_file()
    assert (record_dir(desk, RID) / "head.snap").is_file()
    assert (record_dir(desk, RID) / "ops.jsonl").read_bytes() == log
    assert not (desk.state / "live" / first).exists()

    bounce(desk)
    assert_unreadable(desk, first)  # a restart does not reopen a closed session
    opened = desk.ok(open_argv(RID))
    second = new_sid(opened.stdout)
    assert "record_map_ignored" in opened.stdout + opened.stderr
    assert RID != second != first
    assert desk.state_lines(second) == want
    assert revs(desk, RID) == [1, 2]
    desk.write(second, node("C"))
    assert revs(desk, RID) == [1, 2, 3]
    assert record_json(desk, RID)["session"] == second


def test_s01_mcp_session_open_record(desk):
    pytest.importorskip("mcp")
    from memnet_mcp import server

    def call(coro) -> dict:
        return json.loads(asyncio.run(coro))

    raw = call(server.session_open(map_lines=[MAP], record=RID))
    assert raw["exit_code"] == 0, raw
    first = raw["session_id"]
    assert record_json(desk, RID)["session"] == first
    busy = call(server.session_open(map_lines=[MAP], record=RID))
    assert "record_busy" in busy["stderr"]
    raw = call(server.session_open(map_lines=[MAP], record=RID, takeover=True))
    assert raw["exit_code"] == 0, raw
    assert record_json(desk, RID)["session"] == raw["session_id"] != first
    raw = call(server.session_open(map_lines=[MAP], record=OTHER_RID, permanent=True))
    assert raw["exit_code"] == 0, raw
    assert record_json(desk, OTHER_RID)["permanent"] is True


def test_s01_busy_refused_and_takeover_detaches_old(desk):
    old = open_record(desk, RID)
    desk.write(old, node("A"))
    want = desk.state_lines(old)
    before, count = tree(records_root(desk)), session_count()

    result = desk.refused(open_argv(RID), "record_busy")
    assert old not in result.stdout + result.stderr
    assert (tree(records_root(desk)), session_count()) == (before, count)
    assert_record_forbidden(desk, open_argv(RID, "--takeover"), token=PLAIN_TOKEN)
    assert record_json(desk, RID)["session"] == old

    new = open_record(desk, RID, "--takeover")
    assert new != old
    assert record_json(desk, RID)["session"] == new
    assert revs(desk, RID) == [1]
    assert desk.state_lines(new) == want
    assert session_count() == count
    result = desk.commit(old, [node("B")])
    assert result.exit_code != 0
    assert "session_not_found" in result.stderr
    assert revs(desk, RID) == [1]
    desk.write(new, node("B"))
    assert revs(desk, RID) == [1, 2]


def test_s01_load_file_into_record_logs_revision(desk):
    plain = desk.open()
    desk.write(plain, node("B"))
    saved = save(desk, plain, "b.snap")
    first = open_record(desk, RID)
    desk.write(first, node("A"))
    close(desk, first)

    out = desk.ok(["session", "load", "--file", str(saved), "--record", RID]).stdout
    sid = new_sid(out)
    assert sid not in (plain, first)
    assert record_json(desk, RID)["session"] == sid
    assert revs(desk, RID) == [1, 2]
    assert record_entries(desk, RID)[-1]["kind"] == "load"
    assert record_entries(desk, RID)[-1]["changed"]["created"] == ["n:B"]
    assert record_entries(desk, RID)[-1]["changed"]["deleted"] == ["n:A"]
    assert desk.state_lines(sid) == desk.state_lines(plain)

    before = tree(records_root(desk))
    desk.refused(["session", "load", "--file", str(saved), "--record", RID], "record_busy")
    assert tree(records_root(desk)) == before


def test_s01_declare_migration_renames_log(desk):
    sid = desk.open()
    desk.write(sid, node("A"))
    old_dir = desk.state / "oplog" / sid
    old_log = (old_dir / "ops.jsonl").read_bytes()
    inode = (old_dir / "ops.jsonl").stat().st_ino

    declare(desk, sid, "--record", RID)
    assert not old_dir.exists()
    log = record_dir(desk, RID) / "ops.jsonl"
    assert log.stat().st_ino == inode  # renamed, not copied: no second history
    assert log.read_bytes().startswith(old_log)
    assert revs(desk, RID) == [1, 2]
    assert record_entries(desk, RID)[-1]["kind"] == "declare"
    info = record_json(desk, RID)
    assert (info["record"], info["owner"], info["session"]) == (RID, "desk", sid)
    desk.write(sid, node("B"))
    assert revs(desk, RID) == [1, 2, 3]
    assert not old_dir.exists()

    other = desk.open()
    desk.write(other, node("C"))
    before, log_before = tree(records_root(desk)), desk.log_bytes(other)
    result = desk.call(["session", "declare", "--session", other, "--record", RID])
    assert result.exit_code != 0, result.stdout
    assert "record" in result.stderr
    assert tree(records_root(desk)) == before
    assert desk.log_bytes(other) == log_before

    close(desk, sid)
    again = open_record(desk, RID)
    assert "A" in rows(desk, again) and "B" in rows(desk, again)


def test_s01_bad_record_id_and_persist_off_refused(desk):
    count = session_count()
    for bad in ("x" * 129, "has space", "mn_looks_like_a_session", "caf\u00e9", "tab\tid"):
        desk.refused(open_argv(bad), "invalid_field")
    assert session_count() == count
    assert tree(records_root(desk)) == {}
    sid = open_record(desk, "x" * 128)
    close(desk, sid)

    plain = desk.open()
    desk.write(plain, node("A"))
    saved = save(desk, plain, "plain.snap")
    log = desk.log_bytes(plain)
    desk.stop_persist()
    count, before = session_count(), tree(records_root(desk))
    code = "record_unavailable|persist_off"
    desk.refused(open_argv(RID), code)
    desk.refused(["session", "load", "--file", str(saved), "--record", RID], code)
    desk.refused(["session", "declare", "--session", plain, "--record", RID], code)
    assert (session_count(), tree(records_root(desk))) == (count, before)
    assert (desk.state / "oplog" / plain / "ops.jsonl").read_bytes() == log


def test_s01_gateway_record_owner_isolation_and_restart(desk):
    sid = open_record(desk, RID)
    desk.write(sid, node("A"))
    close(desk, sid)
    assert record_json(desk, RID)["owner"] == "desk"
    registry = desk.tmp_path / "owners.json.records.json"
    assert RID in registry.read_text(encoding="utf-8")
    plain = desk.open(token=PLAIN_TOKEN)
    saved = desk.tmp_path / "plain.snap"
    desk.ok(["session", "save", "--session", plain, "--file", str(saved)], token=PLAIN_TOKEN)
    foreign = (
        open_argv(RID),
        ["session", "open", "--map", MAP, f"--record={RID}"],
        open_argv(RID, "--record-owner", "plain"),
        ["query", "history", "--record", RID],
        ["session", "load", "--file", str(saved), "--record", RID],
    )
    # the id is also in use, so the code for this one is not pinned
    claim = ["session", "declare", "--session", plain, "--record", RID]

    def refused_to_plain() -> None:
        before, count = tree(records_root(desk)), session_count()
        for argv in foreign:
            assert_record_forbidden(desk, argv, token=PLAIN_TOKEN)
        result = desk.call(claim, token=PLAIN_TOKEN)
        assert result.exit_code != 0, result.stdout
        assert "record" in result.stderr, result.stderr
        assert (tree(records_root(desk)), session_count()) == (before, count)

    refused_to_plain()
    desk.gateway = ProductGateway.load(str(desk.config))
    refused_to_plain()
    registry.unlink()  # the engine's owner stamp still holds
    desk.gateway = ProductGateway.load(str(desk.config))
    refused_to_plain()

    again = open_record(desk, RID)
    desk.write(again, node("B"))
    assert revs(desk, RID) == [1, 2]
    assert [item.name for item in records_root(desk).iterdir()] == [sha256(RID)]


def test_s01_unowned_direct_record_refused_to_gateway(desk):
    out = run_argv(open_argv(RID))
    assert out["exit_code"] == 0, out
    sid = new_sid(out["stdout"])
    assert record_json(desk, RID)["owner"] is None
    out = run_argv(["session", "close", "--session", sid])
    assert out["exit_code"] == 0, out
    before, count = tree(records_root(desk)), session_count()
    assert_record_forbidden(desk, open_argv(RID))
    assert_record_forbidden(desk, open_argv(RID), token=PLAIN_TOKEN)
    assert_record_forbidden(desk, ["query", "history", "--record", RID])
    assert (tree(records_root(desk)), session_count()) == (before, count)
    out = run_argv(open_argv(RID))  # direct engine access stays trusted
    assert out["exit_code"] == 0, out


def test_s01_history_changes_expect_rev_as_of_across_sessions(desk):
    first = open_record(desk, RID)
    desk.write(first, node("A", "a"))
    at_one = rows(desk, first)
    close(desk, first)

    # history reads by record id need no attached session
    argv = ["query", "history", "--record", RID, "--from-rev", "0"]
    stat, ops = parse_history(desk.ok(argv).stdout)
    assert [op["rev"] for op in ops] == [0, 1]
    assert stat["head"] == "1"

    second = open_record(desk, RID)
    result = desk.commit(second, [rename("A", "a2"), node("B")], "--expect-rev", "1")
    assert result.exit_code == 0, result.stderr
    log = (record_dir(desk, RID) / "ops.jsonl").read_bytes()
    result = desk.commit(second, [node("C")], "--expect-rev", "1")
    assert result.exit_code != 0
    assert "rev_conflict|expected=1 current=2" in result.stderr
    assert (record_dir(desk, RID) / "ops.jsonl").read_bytes() == log

    _, ops = parse_history(desk.ok(argv).stdout)
    assert [op["rev"] for op in ops] == [0, 1, 2]
    _, by_session = parse_history(desk.ok(["query", "history", "--session", second]).stdout)
    assert [op["rev"] for op in by_session] == [0, 1, 2]
    stat, items = parse_changes(
        desk.ok(["query", "changes", "--session", second, "--from-rev", "1"]).stdout
    )
    assert (stat["from"], stat["to"]) == ("1", "2")
    got = {item["id"].removeprefix("n:"): item["op"] for item in items}
    assert got == {"A": "changed", "B": "added"}
    assert rows(desk, second, "--as-of", "1") == at_one


def test_s01_stable_ids_and_unique_keys_hold_across_sessions(desk):
    first = open_record(desk, RID, "--stable-ids", "--unique", "PRT.name")
    desk.write(first, node("A", "x"), node("B", "y"))
    desk.write(first, delete("B"))
    want = declared(desk, first)
    close(desk, first)
    bounce(desk)

    second = open_record(desk, RID)
    got = declared(desk, second)
    assert (got["stable_ids"], got["unique"]) == (want["stable_ids"], want["unique"])
    before = tree(records_root(desk))
    for lines, code in (
        ([node("B", "z")], "id_stable|retired"),
        ([node("C", "x")], "unique_violation|PRT.name"),
    ):
        result = desk.commit(second, lines)
        assert result.exit_code != 0, (lines, result.stdout)
        assert code in result.stderr, result.stderr
    assert tree(records_root(desk)) == before
    result = desk.commit(second, [node("B", "y")], "--revive", "B")
    assert result.exit_code == 0, result.stderr
    assert record_entries(desk, RID)[-1]["changed"]["revived"] == ["n:B"]


def test_s01_checkpoint_verify_records_and_missing_log_fails(desk, monkeypatch):
    monkeypatch.setenv("MEMNET_ADMIN_TOKEN", TOKEN)
    attached = open_record(desk, RID)
    desk.write(attached, node("A"))
    detached = open_record(desk, OTHER_RID)
    desk.write(detached, node("B"))
    desk.write(detached, node("C"))
    close(desk, detached)

    result = run_checkpoint(TOKEN)
    assert result.exit_code == 0, result.stderr_text()
    folder = result.manifest_path.parent
    manifest = json.loads((folder / MANIFEST_NAME).read_text(encoding="utf-8"))
    assert {row["record"]: row["rev"] for row in manifest["records"]} == {RID: 1, OTHER_RID: 2}
    row = next(row for row in manifest["sessions"] if row["session_id"] == attached)
    assert row["record_rev"] == 1
    assert "rev" not in row
    assert (record_dir(desk, RID) / "head.snap").is_file()
    assert verify_checkpoint(folder, TOKEN).exit_code == 0

    log = record_dir(desk, OTHER_RID) / "ops.jsonl"
    good = log.read_bytes()
    log.unlink()
    assert verify_checkpoint(folder, TOKEN).exit_code != 0
    log.write_bytes(b"{broken\n" + good.split(b"\n", 1)[1])
    assert verify_checkpoint(folder, TOKEN).exit_code != 0
    log.write_bytes(good)
    assert verify_checkpoint(folder, TOKEN).exit_code == 0


def test_s01_corrupt_record_log_fails_closed(desk):
    sid = open_record(desk, RID)
    desk.write(sid, node("A"))
    desk.write(sid, node("B"))
    close(desk, sid)
    log = record_dir(desk, RID) / "ops.jsonl"
    good = log.read_bytes()

    log.write_bytes(b"{broken\n" + good.split(b"\n", 1)[1])
    bounce(desk)
    before, count = tree(records_root(desk)), session_count()
    desk.refused(open_argv(RID), "record_corrupt")
    desk.refused(open_argv(RID), "record_corrupt")
    # nothing set aside, cut or re-seeded
    assert (tree(records_root(desk)), session_count()) == (before, count)

    log.write_bytes(good + b'{"rev":3,"ts":')  # only a torn last line is cut
    again = open_record(desk, RID)
    desk.write(again, node("C"))
    assert revs(desk, RID) == [1, 2, 3]


# --- S02: permanent records --------------------------------------------------------------


@pytest.mark.parametrize("save_on_expire", ["1", "0"])
def test_s02_permanent_survives_ttl_nonpermanent_expires_keeping_history(
    desk, monkeypatch, save_on_expire
):
    monkeypatch.setenv("MEMNET_SAVE_ON_EXPIRE", save_on_expire)
    kept = open_record(desk, RID, "--permanent", "--ttl", "1")
    plain = open_record(desk, OTHER_RID, "--ttl", "1")
    desk.write(kept, node("A"))
    desk.write(plain, node("B"))
    want = desk.state_lines(plain)
    assert record_json(desk, RID)["permanent"] is True
    assert record_json(desk, OTHER_RID)["permanent"] is False
    assert get_entry(kept).meta.expires_at.startswith("9999-12-31")

    later(10)
    assert kept in live_ids()
    assert plain not in live_ids()
    assert_unreadable(desk, plain)
    assert record_json(desk, OTHER_RID)["session"] is None
    assert (record_dir(desk, OTHER_RID) / "head.snap").is_file()
    assert revs(desk, OTHER_RID) == [1]
    # no second reloadable copy of a record session
    assert list(desk.state.rglob(f"*{plain}*")) == []
    desk.restart(kept)
    later(20)
    assert "A" in rows(desk, kept)

    again = open_record(desk, OTHER_RID)
    assert desk.state_lines(again) == want
    desk.write(again, node("C"))
    assert revs(desk, OTHER_RID) == [1, 2]


def test_s02_new_session_on_permanent_record_is_permanent(desk):
    first = open_record(desk, RID, "--permanent")
    desk.write(first, node("A"))
    close(desk, first)  # close still ends a permanent session
    assert first not in live_ids()
    assert record_json(desk, RID)["permanent"] is True

    second = open_record(desk, RID, "--ttl", "1")
    later(10)
    assert second in live_ids()
    assert "A" in rows(desk, second)
    assert revs(desk, RID) == [1]


def test_s02_permanent_not_evicted_at_cap(desk, monkeypatch):
    monkeypatch.setenv("MEMNET_SAVE_ON_EXPIRE", "1")
    monkeypatch.setenv("MEMNET_MAX_SESSIONS", "2")
    kept = open_record(desk, RID, "--permanent")
    plain = open_record(desk, OTHER_RID)
    desk.write(plain, node("B"))

    third = desk.open()  # evicts the record session, not the older permanent one
    assert live_ids() == {kept, third}
    assert record_json(desk, OTHER_RID)["session"] is None
    assert revs(desk, OTHER_RID) == [1]
    assert list(desk.state.rglob(f"*{plain}*")) == []

    close(desk, third)
    second = open_record(desk, "desk/board-3", "--permanent")
    desk.refused(["session", "open", "--map", MAP], "limit_exceeded")
    assert live_ids() == {kept, second}


def test_s02_no_permanent_restores_ttl(desk):
    sid = open_record(desk, RID, "--permanent", "--ttl", "5")
    desk.write(sid, node("A"))
    declare(desk, sid, "--no-permanent")
    assert record_json(desk, RID)["permanent"] is False
    assert record_entries(desk, RID)[-1]["kind"] == "declare"
    assert not get_entry(sid).meta.expires_at.startswith("9999")
    later(2)
    assert sid in live_ids()
    later(30)
    assert sid not in live_ids()
    assert revs(desk, RID) == [1, 2]
    assert record_json(desk, RID)["session"] is None


def test_s02_permanent_without_record_or_persist_refused(desk):
    count = session_count()
    result = desk.call(["session", "open", "--map", MAP, "--permanent"])
    assert result.exit_code != 0, result.stdout
    assert "record" in result.stderr, result.stderr
    assert session_count() == count

    plain = desk.open()
    desk.write(plain, node("A"))
    log, expires = desk.log_bytes(plain), get_entry(plain).meta.expires_at
    result = desk.call(["session", "declare", "--session", plain, "--permanent"])
    assert result.exit_code != 0, result.stdout
    assert "record" in result.stderr, result.stderr
    assert desk.log_bytes(plain) == log
    assert not get_entry(plain).meta.expires_at.startswith("9999")
    assert get_entry(plain).meta.expires_at >= expires

    desk.stop_persist()
    assert persist.active_worker() is None
    count = session_count()
    desk.refused(open_argv(RID, "--permanent"), "record_unavailable|persist_off")
    assert session_count() == count
    assert tree(records_root(desk)) == {}
