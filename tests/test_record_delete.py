"""Operator-only deletion of a kept record (MN-REQ-21.2; MN-VER-21-S02).

``memnet admin record-delete`` runs in process here, as ``admin checkpoint`` does.
"""

from __future__ import annotations

import asyncio

import pytest

from memnet.in_process_engine import run_argv
from record_fixtures import DESK_TOKEN, MAP, PLAIN_TOKEN, Desk, node
from test_record_lifecycle import (
    OTHER_RID,
    RID,
    TOKEN,
    bounce,
    close,
    live_ids,
    open_argv,
    open_record,
    record_dir,
    record_json,
    records_root,
    tree,
)
from test_stable_ids import save, session_count

DATA_FILES = ("base.snap", "base.json", "ops.jsonl", "head.snap")


@pytest.fixture
def desk(memnet_temp, tmp_path, monkeypatch):
    built = Desk(tmp_path, monkeypatch)
    monkeypatch.setenv("MEMNET_ADMIN_TOKEN", TOKEN)
    return built


def _argv(rid: str, *flags: str, token: str | None = TOKEN) -> list[str]:
    argv = ["admin", "record-delete", "--record", rid, *flags]
    return argv if token is None else [*argv, "--token", token]


def _delete(rid: str, *flags: str) -> str:
    out = run_argv(_argv(rid, *flags))
    assert out["exit_code"] == 0, out
    return out["stdout"]


def _refused(argv: list[str], code: str) -> None:
    out = run_argv(argv)
    assert out["exit_code"] != 0, out
    assert code in out["stderr"], out


def _detached(desk: Desk, rid: str = RID) -> str:
    """A closed record with one write; returns the old session id."""
    sid = open_record(desk, rid)
    desk.write(sid, node("A", "secretname"))
    close(desk, sid)
    return sid


def test_delete_needs_admin_token(desk, monkeypatch):
    _detached(desk)
    before = tree(records_root(desk))
    _refused(_argv(RID, token=None), "admin_denied")
    _refused(_argv(RID, token="wrong-token"), "admin_denied")
    _refused(_argv(RID, token=DESK_TOKEN), "admin_denied")
    monkeypatch.delenv("MEMNET_ADMIN_TOKEN")
    _refused(_argv(RID), "admin_unconfigured")
    assert tree(records_root(desk)) == before


def test_gateway_and_mcp_cannot_delete(desk):
    _detached(desk)
    before = tree(records_root(desk))
    for token in (DESK_TOKEN, PLAIN_TOKEN):
        desk.refused(_argv(RID), "forbidden", token=token)
        desk.refused(["--", *_argv(RID)], "forbidden", token=token)
    assert tree(records_root(desk)) == before

    pytest.importorskip("mcp")
    from memnet_mcp import server

    names = [tool.name for tool in asyncio.run(server.mcp.list_tools())]
    assert [n for n in names if "delete" in n and "record" in n] == []
    assert [n for n in names if n.startswith("admin")] == []


def test_delete_attached_refused_without_detach(desk):
    sid = open_record(desk, RID)
    desk.write(sid, node("A"))
    before = tree(records_root(desk))
    _refused(_argv(RID), "record_busy")
    assert tree(records_root(desk)) == before
    assert sid in live_ids()
    desk.write(sid, node("B"))

    _delete(RID, "--detach")
    assert sid not in live_ids()
    assert not (desk.state / "live" / sid).exists()
    result = desk.commit(sid, [node("C")])
    assert result.exit_code != 0
    assert "session_not_found" in result.stderr
    assert record_json(desk, RID)["deleted"] is True
    assert set(tree(record_dir(desk, RID))) == {"record.json"}


def test_delete_removes_data_and_keeps_tombstone_across_restart(desk):
    _detached(desk)
    _detached(desk, OTHER_RID)
    other = tree(record_dir(desk, OTHER_RID))
    folder = record_dir(desk, RID)
    assert all((folder / name).is_file() for name in DATA_FILES)
    (folder / "unmerged-20270101T000000Z.snap").write_bytes((folder / "head.snap").read_bytes())
    (folder / "ops.jsonl.stale.1").write_bytes((folder / "ops.jsonl").read_bytes())

    _delete(RID)
    assert set(tree(folder)) == {"record.json"}
    assert b"secretname" not in (folder / "record.json").read_bytes()
    info = record_json(desk, RID)
    assert (info["record"], info["deleted"]) == (RID, True)
    assert tree(record_dir(desk, OTHER_RID)) == other

    bounce(desk)
    assert record_json(desk, RID)["deleted"] is True
    desk.refused(open_argv(RID), "record_deleted")
    assert set(tree(folder)) == {"record.json"}


def test_deleted_record_id_refused(desk):
    plain = desk.open()
    desk.write(plain, node("B"))
    saved = save(desk, plain, "plain.snap")
    _detached(desk)
    _delete(RID)
    before, count = tree(records_root(desk)), session_count()
    log = desk.log_bytes(plain)

    for flags in ((), ("--takeover",), ("--permanent",)):
        desk.refused(open_argv(RID, *flags), "record_deleted")
    desk.refused(["session", "load", "--file", str(saved), "--record", RID], "record_deleted")
    desk.refused(["session", "declare", "--session", plain, "--record", RID], "record_deleted")
    result = desk.call(["query", "history", "--record", RID])
    assert result.exit_code != 0, result.stdout
    assert "@OP:" not in result.stdout
    _refused(["session", "open", "--map", MAP, "--record", RID], "record_deleted")

    assert (tree(records_root(desk)), session_count()) == (before, count)
    assert desk.log_bytes(plain) == log


def test_dry_run_changes_nothing(desk):
    _detached(desk)
    before = tree(records_root(desk))
    assert RID in _delete(RID, "--dry-run")
    assert tree(records_root(desk)) == before

    sid = open_record(desk, RID)
    before, live = tree(records_root(desk)), live_ids()
    _refused(_argv(RID, "--dry-run"), "record_busy")
    assert RID in _delete(RID, "--dry-run", "--detach")
    assert (tree(records_root(desk)), live_ids()) == (before, live)
    desk.write(sid, node("B"))
