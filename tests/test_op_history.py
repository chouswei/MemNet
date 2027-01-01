"""Semantic operation log and history reads (MN-REQ-21.3, 21.4; MN-VER-21-S03, S04).

Driven through the product gateway (see ``record_fixtures``). History by record id
needs records and is not covered here.
"""

from __future__ import annotations

import asyncio
import json

import pytest

from memnet import oplog
from memnet.in_process_engine import run_argv
from record_fixtures import (
    DESK_TOKEN,
    PLAIN_TOKEN,
    Desk,
    dangling_edge,
    delete,
    link,
    node,
    parse_history,
    rename,
    sha256,
)

DESK_KEY = "key:desk/desk-cred-1"


@pytest.fixture
def desk(memnet_temp, tmp_path, monkeypatch):
    return Desk(tmp_path, monkeypatch)


def _changed(entry: dict) -> dict[str, list[str]]:
    return {key: sorted(value) for key, value in entry["changed"].items() if value}


def _history(desk: Desk, sid: str, *args: str, **kwargs) -> tuple[dict[str, str], list[dict]]:
    argv = ["query", "history", "--session", sid, *args]
    return parse_history(desk.ok(argv, **kwargs).stdout)


def _revs(desk: Desk, sid: str, *args: str) -> list[int]:
    return [op["rev"] for op in _history(desk, sid, *args)[1]]


# --- S03: what each committed write records ---------------------------------------------


@pytest.mark.parametrize("account", ["acct-17", None])
def test_s03_each_write_verb_with_and_without_agent_reason(desk, account):
    who = {"account": account} if account else {}
    writer = "account:desk/acct-17" if account else DESK_KEY
    sid = desk.open(**who)
    flags = ("--agent", "planner", "--reason", "seed the desk")
    result = desk.commit(sid, [node("A"), node("B")], *flags, **who)
    assert result.exit_code == 0, result.stderr
    result = desk.commit(sid, [dangling_edge("A", "E_d")], verb="add", **who)
    assert result.exit_code == 0, result.stderr
    for argv in (
        ["housekeep", "prune", "dangling", "--apply"],
        ["session", "set-limits", "--ttl", "30"],
        ["session", "acl-enable"],
        ["session", "acl-grant", "--caller", "bob"],
        ["session", "acl-bind", "--mission-id", "m1", "--lease", "l1"],
    ):
        desk.ok([*argv, "--session", sid], **who)
    entries = desk.entries(sid)
    assert [e["kind"] for e in entries] == [
        "mutate",
        "add",
        "prune",
        "set-limits",
        "acl-enable",
        "acl-grant",
        "acl-bind",
    ]
    assert [e["rev"] for e in entries] == list(range(1, 8))
    assert {e["writer"] for e in entries} == {writer}
    assert (entries[0]["agent"], entries[0]["reason"]) == ("planner", "seed the desk")
    for entry in entries[1:]:
        assert (entry["agent"], entry["reason"]) == ("", "")
    if account:
        assert {e["key"] for e in entries} == {"desk-cred-1"}


def test_s03_revision_zero_metadata_is_in_base_json(desk):
    sid = desk.open(account="acct-17")
    base = json.loads((desk.log_dir(sid) / "base.json").read_text(encoding="utf-8"))
    assert base["writer"] == "account:desk/acct-17"
    assert base["kind"]
    assert base["ts"]
    assert (base["agent"], base["reason"]) == ("", "")


def test_s03_create_update_delete_ids(desk):
    sid = desk.open()
    desk.write(sid, node("A"), node("B"))
    desk.write(sid, link("A", "B", "E1"))
    desk.write(sid, rename("A", "z"))
    desk.write(sid, "MATCH (n WHERE true)-[r {id: 'E1'}]->() DELETE r")
    desk.write(sid, delete("B"))
    changed = [_changed(e) for e in desk.entries(sid)]
    assert changed == [
        {"created": ["n:A", "n:B"]},
        {"created": ["e:E1"]},
        {"updated": ["n:A"]},
        {"deleted": ["e:E1"]},
        {"deleted": ["n:B"]},
    ]


def test_s03_caller_cannot_name_another_writer(desk):
    sid = desk.open()
    for number, flags in enumerate(
        (
            ("--writer", "account:desk/forged"),
            ("--writer=account:desk/forged",),
            ("--key", "forged-key"),
            ("--key=forged-key",),
        )
    ):
        result = desk.commit(sid, [node(f"N{number}")], *flags, account="acct-17")
        assert result.exit_code == 0, result.stderr
    entries = desk.entries(sid)
    assert len(entries) == 4
    assert {e["writer"] for e in entries} == {"account:desk/acct-17"}
    assert {e["key"] for e in entries} == {"desk-cred-1"}
    assert b"forged" not in desk.log_bytes(sid)


def test_s03_double_dash_cannot_skip_the_writer_stamp(desk):
    sid = desk.open()
    log, state = desk.log_bytes(sid), desk.state_lines(sid)
    argv = ["--", "mutate", "--writer", "account:desk/forged", "--session", sid, "--stdin"]
    desk.refused(argv, "forbidden", stdin=node("A"))
    assert (desk.log_bytes(sid), desk.state_lines(sid)) == (log, state)


def test_s03_account_from_product_without_accounts_refused(desk):
    sid = desk.open(token=PLAIN_TOKEN)
    result = desk.commit(sid, [node("A")], token=PLAIN_TOKEN)
    assert result.exit_code == 0, result.stderr
    assert desk.entries(sid)[-1]["writer"] == "key:plain/plain-cred-1"
    log, state = desk.log_bytes(sid), desk.state_lines(sid)
    result = desk.commit(sid, [node("B")], token=PLAIN_TOKEN, account="acct-17")
    assert result.exit_code != 0
    assert "forbidden" in result.stderr
    assert (desk.log_bytes(sid), desk.state_lines(sid)) == (log, state)


@pytest.mark.parametrize(
    ("flags", "account"),
    [
        ((), "user@example.com"),
        ((), "a" * 129),
        ((), "two words"),
        (("--agent", "a" * 129), "acct-17"),
        (("--reason", "r" * 1025), "acct-17"),
        (("--reason", "one\ntwo"), "acct-17"),
    ],
    ids=["email", "long-account", "spaced-account", "long-agent", "long-reason", "two-lines"],
)
def test_s03_oversize_reason_or_bad_account_refused(desk, flags, account):
    sid = desk.open()
    limit = ("--agent", "a" * 128, "--reason", "r" * 1024)
    result = desk.commit(sid, [node("A")], *limit, account="a" * 128)
    assert result.exit_code == 0, result.stderr
    log, state = desk.log_bytes(sid), desk.state_lines(sid)
    result = desk.commit(sid, [node("B")], *flags, account=account)
    assert result.exit_code != 0
    assert "invalid_field" in result.stderr
    assert (desk.log_bytes(sid), desk.state_lines(sid)) == (log, state)


def test_s03_no_token_or_hash_in_log(desk):
    sid = desk.open(account="acct-17")
    desk.write(sid, node("A"), account="acct-17")
    desk.write(sid, node("B"))
    assert desk.entries(sid)[-1]["writer"] == DESK_KEY
    for path in desk.log_dir(sid).iterdir():
        data = path.read_bytes()
        assert DESK_TOKEN.encode() not in data, path.name
        assert sha256(DESK_TOKEN).encode() not in data, path.name
    for argv in desk.forwarded:
        assert DESK_TOKEN not in argv and sha256(DESK_TOKEN) not in argv


def test_s03_direct_engine_writer_is_local(desk):
    sid = desk.open()
    for number, extra in enumerate(([], ["--caller", "bob"])):
        argv = ["mutate", "--session", sid, "--stdin", "--reason", "direct", *extra]
        out = run_argv(argv, stdin=node(f"L{number}"))
        assert out["exit_code"] == 0, out
    assert [e["writer"] for e in desk.entries(sid)] == ["local", "local:bob"]


def test_s03_recovered_state_is_written_by_engine(desk):
    sid = desk.open()
    desk.write(sid, node("A"))
    desk.stop_persist()
    desk.write(sid, node("B"))  # applied without a log
    desk.start_persist()
    oplog.recover(sid, desk.worker.io)
    entry = desk.entries(sid)[-1]
    assert (entry["rev"], entry["kind"], entry["writer"]) == (2, "recover", "engine")
    assert _changed(entry) == {"created": ["n:B"]}


def test_s03_metadata_survives_restart_and_restore(desk):
    sid = desk.open(account="acct-17")
    result = desk.commit(sid, [node("A")], "--reason", "why", account="acct-17")
    assert result.exit_code == 0, result.stderr
    assert desk.entries(sid)[0]["reason"] == "why"
    log = desk.log_bytes(sid)
    base = (desk.log_dir(sid) / "base.json").read_bytes()
    for come_back in (desk.restart, desk.restore):
        come_back(sid)
        assert desk.log_bytes(sid) == log
        assert (desk.log_dir(sid) / "base.json").read_bytes() == base


def test_s03_refused_and_dry_run_add_no_entry(desk):
    sid = desk.open()
    desk.write(sid, node("A"))
    assert desk.entries(sid)[0]["kind"] == "mutate"
    log, state = desk.log_bytes(sid), desk.state_lines(sid)
    assert desk.commit(sid, ["CREATE (:PRT {"]).exit_code != 0
    result = desk.commit(sid, [node("B")], "--dry-run", "--reason", "preview")
    assert result.exit_code == 0, result.stderr
    assert (desk.log_bytes(sid), desk.state_lines(sid)) == (log, state)


def test_s03_failed_append_marks_next_entry(desk):
    sid = desk.open()
    desk.write(sid, node("A"))
    desk.io.fail = {"oplog_write"}
    result = desk.commit(sid, [node("B")])
    assert "durable_failed" in result.stderr
    desk.io.fail = set()
    desk.write(sid, node("C"))
    desk.write(sid, node("D"))
    entries = desk.entries(sid)
    assert "unlogged_before" not in entries[0]
    assert entries[1]["unlogged_before"] is True
    assert "unlogged_before" not in entries[2]


# --- S04: reading history ---------------------------------------------------------------


def _seeded(desk: Desk) -> str:
    """Revisions 1..4: two writers, two agents, two kinds."""
    sid = desk.open(account="u1")
    for lines, agent, account, verb in (
        ([node("A")], "alpha", "u1", "mutate"),
        ([node("B")], "beta", "u2", "mutate"),
        ([rename("A", "z")], "alpha", "u2", "mutate"),
        ([node("C")], "beta", "u1", "add"),
    ):
        result = desk.commit(sid, lines, "--agent", agent, verb=verb, account=account)
        assert result.exit_code == 0, result.stderr
    return sid


def test_s04_history_in_revision_order_from_a_named_revision(desk):
    sid = _seeded(desk)
    log = desk.log_bytes(sid)
    stat, ops = _history(desk, sid, "--from-rev", "0")
    assert [op["rev"] for op in ops] == [0, 1, 2, 3, 4]
    assert (stat["head"], stat["more"]) == ("4", "0")
    assert all("ops" not in op for op in ops)
    assert ops[0]["writer"] == "account:desk/u1"
    assert ops[2]["writer"] == "account:desk/u2"
    assert ops[2]["agent"] == "beta"
    assert _changed(ops[2]) == {"created": ["n:B"]}
    assert _revs(desk, sid, "--from-rev", "2") == [2, 3, 4]
    assert _revs(desk, sid, "--from-rev", "4") == [4]
    assert _revs(desk, sid, "--from-rev", "1", "--to-rev", "3") == [1, 2, 3]
    assert desk.log_bytes(sid) == log


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (("--writer", "account:desk/u2"), [2, 3]),
        (("--agent", "alpha"), [1, 3]),
        (("--kind", "add"), [4]),
        (("--item", "n:A"), [1, 3]),
        (("--writer", "account:desk/u2", "--agent", "alpha"), [3]),
        (("--agent", "nobody"), []),
    ],
    ids=["writer", "agent", "kind", "item", "two-filters", "no-match"],
)
def test_s04_filters(desk, args, expected):
    sid = _seeded(desk)
    assert _revs(desk, sid, "--from-rev", "1", *args) == expected


def test_s04_paging_by_limit_and_offset(desk):
    sid = _seeded(desk)
    pages = []
    for offset, more in ((0, "1"), (2, "0")):
        argv = ("--from-rev", "1", "--limit", "2", "--offset", str(offset))
        stat, ops = _history(desk, sid, *argv)
        assert stat["more"] == more
        pages.append([op["rev"] for op in ops])
    assert pages == [[1, 2], [3, 4]]
    assert _revs(desk, sid, "--from-rev", "1", "--agent", "beta", "--offset", "1") == [4]


def test_s04_pre_025_entries_listed_unknown(desk):
    sid = desk.open()
    desk.write(sid, node("A"))
    desk.write(sid, node("B"))
    old = [{key: e[key] for key in ("rev", "ts", "sha", "ops")} for e in desk.entries(sid)]
    text = "".join(json.dumps(entry, separators=(",", ":")) + "\n" for entry in old)
    (desk.log_dir(sid) / "ops.jsonl").write_text(text, encoding="utf-8")
    (desk.log_dir(sid) / "base.json").unlink(missing_ok=True)
    _stat, ops = _history(desk, sid, "--from-rev", "0")
    assert [op["kind"] for op in ops] == ["base", "unknown", "unknown"]
    assert not any(op.get("writer") for op in ops)


def test_s04_unkept_rev_refused(desk):
    sid = _seeded(desk)
    log, state = desk.log_bytes(sid), desk.state_lines(sid)
    for rev in ("99", "-1"):
        desk.refused(["query", "history", "--session", sid, f"--from-rev={rev}"], "rev_unavailable")
    assert (desk.log_bytes(sid), desk.state_lines(sid)) == (log, state)


def test_s04_other_product_refused(desk):
    sid = _seeded(desk)
    argv = ["query", "history", "--session", sid, "--from-rev", "0"]
    result = desk.refused(argv, "forbidden", token=PLAIN_TOKEN)
    assert "@OP:" not in result.stdout
    assert _revs(desk, sid, "--from-rev", "0") == [0, 1, 2, 3, 4]


def test_s04_acl_denied(desk):
    sid = desk.open()
    desk.write(sid, node("A"))
    desk.ok(["session", "acl-enable", "--session", sid])
    desk.ok(["session", "acl-grant", "--session", sid, "--caller", "bob"])
    argv = ["query", "history", "--session", sid, "--from-rev", "0", "--caller"]
    denied = desk.refused([*argv, "alice"], "acl_")
    assert "@OP:" not in denied.stdout
    assert parse_history(desk.ok([*argv, "bob"]).stdout)[1]


def test_s04_persist_off_refused(desk):
    desk.stop_persist()
    sid = desk.open()
    desk.write(sid, node("A"))
    desk.refused(["query", "history", "--session", sid, "--from-rev", "0"], "persist_off")


def test_s04_after_restart_and_restore(desk):
    sid = _seeded(desk)
    before = _history(desk, sid, "--from-rev", "0")
    for come_back in (desk.restart, desk.restore):
        come_back(sid)
        assert _history(desk, sid, "--from-rev", "0") == before


def test_s04_mcp_history(desk):
    pytest.importorskip("mcp")
    from memnet_mcp import server

    sid = _seeded(desk)
    raw = json.loads(asyncio.run(server.history(from_rev=1, session=sid)))
    assert raw["exit_code"] == 0, raw
    assert [op["rev"] for op in parse_history(raw["stdout"])[1]] == [1, 2, 3, 4]
    raw = json.loads(
        asyncio.run(
            server.history(from_rev=0, to_rev=3, agent="alpha", limit=1, offset=1, session=sid)
        )
    )
    assert raw["exit_code"] == 0, raw
    assert [op["rev"] for op in parse_history(raw["stdout"])[1]] == [3]
