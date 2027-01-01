"""Stable ids and explicit revival (MN-REQ-21.12, 02.8, 14.6; MN-VER-21-S12).

Driven through the product gateway (see ``record_fixtures``). Records are not
covered here.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from memnet.in_process_engine import run_argv
from record_fixtures import MAP, Desk, dangling_edge, delete, link, node, rename
from test_oplog import _snapshot

OTHER_MAP = "SCHEMA OTH ; fields=id name role"
STABLE = ("--stable-ids",)
NO_ID_NODE = "CREATE (:PRT {name: 'x', role: 'r'})"
NO_ID_EDGE = "MATCH (a {id: 'A'}), (b {id: 'B'}) CREATE (a)-[:links]->(b)"
DELETE_E1 = "MATCH (n WHERE true)-[r {id: 'E1'}]->() DELETE r"


@pytest.fixture
def desk(memnet_temp, tmp_path, monkeypatch):
    return Desk(tmp_path, monkeypatch)


# --- helpers (also used by test_unique_keys) ---------------------------------------------


def new_sid(out: str) -> str:
    return out.split("@SESSION:", 1)[1].strip().split("|")[0]


def open_with(desk: Desk, *flags: str) -> str:
    argv = ["session", "open", "--map", MAP, "--map", OTHER_MAP, *flags]
    return new_sid(desk.ok(argv).stdout)


def declare(desk: Desk, sid: str, *flags: str) -> None:
    desk.ok(["session", "declare", "--session", sid, *flags])


def declared(desk: Desk, sid: str) -> dict:
    out = desk.ok(["session", "declare", "--session", sid]).stdout
    prefix = "@STAT: declared|"
    line = next(line for line in out.splitlines() if line.startswith(prefix))
    return json.loads(line[len(prefix) :])


def snapshot_lines(desk: Desk, sid: str) -> list[str]:
    return _snapshot(sid, desk.tmp_path).split("\n")


def retired_ids(desk: Desk, sid: str) -> set[str]:
    prefix = "#@RETIRED: "
    return {
        json.loads(line[len(prefix) :])["id"]
        for line in snapshot_lines(desk, sid)
        if line.startswith(prefix)
    }


def log_of(desk: Desk, sid: str) -> Path:
    return desk.log_dir(sid) / "ops.jsonl"


def frozen(desk: Desk, sid: str, log: Path | None = None) -> tuple[bytes, list[str]]:
    """Log bytes plus the whole state, declaration lines included, without the clock."""
    path = log or log_of(desk, sid)
    data = path.read_bytes() if path.exists() else b""
    return data, [line for line in snapshot_lines(desk, sid) if not line.startswith("@SNAP:")]


def refused_write(desk: Desk, sid: str, code: str, *lines: str, flags=(), verb="mutate") -> None:
    before = frozen(desk, sid)
    result = desk.commit(sid, lines, *flags, verb=verb)
    assert result.exit_code != 0, (lines, result.stdout)
    assert code in result.stderr, (lines, result.stderr)
    assert frozen(desk, sid) == before


def refused_call(desk: Desk, sid: str, code: str, argv: list[str]) -> None:
    before = frozen(desk, sid)
    desk.refused(argv, code)
    assert frozen(desk, sid) == before


def save(desk: Desk, sid: str, name: str) -> Path:
    path = desk.tmp_path / name
    desk.ok(["session", "save", "--session", sid, "--file", str(path)])
    return path


def session_count() -> str:
    out = run_argv(["session", "list"])
    assert out["exit_code"] == 0, out
    return next(line for line in out["stdout"].splitlines() if "sessions|" in line)


def as_kind(kind: str, key: str, name: str = "n") -> str:
    return f"CREATE (:{kind} {{id: '{key}', name: '{name}', role: 'r'}})"


def edge_between(a: str, b: str, edge: str, relation: str = "links") -> str:
    return (
        f"MATCH (a {{id: '{a}'}}), (b {{id: '{b}'}}) CREATE (a)-[:{relation} {{id: '{edge}'}}]->(b)"
    )


def _changed(entry: dict, key: str) -> list[str]:
    return sorted(entry["changed"].get(key, []))


# --- MN-REQ-21.12: ids are the caller's ---------------------------------------------------


def test_s12_missing_node_and_edge_id_refused(desk):
    sid = open_with(desk, *STABLE)
    refused_write(desk, sid, "id_stable|missing", NO_ID_NODE)
    desk.write(sid, node("A"), node("B"))
    refused_write(desk, sid, "id_stable|missing", NO_ID_EDGE)
    refused_write(desk, sid, "id_stable|missing", node("C"), NO_ID_NODE)
    refused_write(desk, sid, "id_stable|missing", NO_ID_NODE, verb="add")
    desk.write(sid, link("A", "B", "E1"))


def test_s12_rename_and_merge_refused_same_id_set_allowed(desk):
    sid = open_with(desk, *STABLE)
    desk.write(sid, node("A", "na"), node("B", "nb"))
    desk.write(sid, link("A", "B", "E1"))
    refused_write(desk, sid, "id_stable|rename", "MATCH (n {id: 'A'}) SET n.id = 'Z'")
    refused_write(desk, sid, "id_stable|rename", "MATCH ()-[r {id: 'E1'}]-() SET r.id = 'E2'")
    refused_write(
        desk, sid, "id_stable|merge", "MATCH (n {id: 'A'}) SET n.id = 'B', n.merge = true"
    )
    refused_write(
        desk, sid, "id_stable|merge", "MATCH (a:PRT {name: 'na'}), (b:PRT {name: 'nb'})\nSET a += b"
    )
    desk.write(sid, "MATCH (n {id: 'A'}) SET n.id = 'A', n.name = 'kept'")
    desk.write(sid, "MATCH ()-[r {id: 'E1'}]-() SET r.id = 'E1'")
    assert retired_ids(desk, sid) == set()


@pytest.mark.parametrize("flags", [STABLE, ("--unique", "PRT.name")], ids=["stable", "unique"])
def test_s12_leftover_pipe_refused(desk, flags):
    sid = open_with(desk, *flags)
    desk.write(sid, node("A"))
    refused_write(desk, sid, "leftover_pipe", "@PRT: P1|pname|r", verb="add")
    refused_write(desk, sid, "leftover_pipe", dangling_edge("A", "E_d"), verb="add")


# --- MN-REQ-21.12 and 14.6: retired ids and explicit revival ------------------------------


def test_s12_deleted_id_retired_and_refused_without_revive(desk):
    sid = open_with(desk, *STABLE)
    desk.write(sid, node("A"), node("B"))
    desk.write(sid, link("A", "B", "E1"))
    desk.write(sid, delete("A"))
    assert retired_ids(desk, sid) == {"A", "E1"}
    refused_write(desk, sid, "id_stable|retired", node("A"))
    refused_write(desk, sid, "id_stable|retired", node("A"), verb="add")
    refused_write(desk, sid, "id_stable|retired", node("C"), link("B", "C", "E1"))
    # one id space for nodes and edges, in both directions
    refused_write(desk, sid, "id_stable|retired", node("E1"))
    refused_write(desk, sid, "id_stable|retired", node("C"), link("B", "C", "A"))


def test_s12_explicit_revive_same_sig_succeeds_and_logs_revived(desk):
    sid = open_with(desk, *STABLE)
    desk.write(sid, node("A"), node("B"))
    desk.write(sid, link("A", "B", "E1"))
    desk.write(sid, delete("A"))
    flags = ("--revive", "A", "--revive", "E1")
    result = desk.commit(sid, [node("A", "other"), link("A", "B", "E1")], *flags)
    assert result.exit_code == 0, result.stderr
    assert _changed(desk.entries(sid)[-1], "revived") == ["e:E1", "n:A"]
    assert retired_ids(desk, sid) == set()
    desk.write(sid, delete("B"))
    assert retired_ids(desk, sid) == {"B", "E1"}
    result = desk.commit(sid, [node("B")], "--revive", "B", verb="add")
    assert result.exit_code == 0, result.stderr
    assert _changed(desk.entries(sid)[-1], "revived") == ["n:B"]


def test_s12_revive_mismatch_and_non_retired_refused(desk):
    sid = open_with(desk, *STABLE)
    desk.write(sid, node("A"), node("B"), node("C"))
    desk.write(sid, link("A", "B", "E1"))
    desk.write(sid, DELETE_E1)
    desk.write(sid, node("D"))
    desk.write(sid, delete("D"))
    mismatch = "id_stable|revive_mismatch"
    refused_write(desk, sid, mismatch, as_kind("OTH", "D"), flags=("--revive", "D"))
    revive = ("--revive", "E1")
    refused_write(desk, sid, mismatch, edge_between("A", "C", "E1"), flags=revive)
    refused_write(desk, sid, mismatch, edge_between("C", "B", "E1"), flags=revive)
    refused_write(desk, sid, mismatch, edge_between("A", "B", "E1", "cites"), flags=revive)
    refused_write(desk, sid, mismatch, node("E1"), flags=revive)
    for key in ("B", "NEVER"):
        refused_write(desk, sid, "invalid_field", node("F"), flags=("--revive", key))
    result = desk.commit(sid, [link("A", "B", "E1")], "--revive", "E1")
    assert result.exit_code == 0, result.stderr


def test_s12_prune_and_load_retire_vanished_ids(desk):
    sid = desk.open()
    desk.write(sid, node("A"))
    desk.write(sid, dangling_edge("A", "E_d"), verb="add")
    declare(desk, sid, *STABLE)
    desk.ok(["housekeep", "prune", "dangling", "--apply", "--session", sid])
    assert retired_ids(desk, sid) == {"E_d"}
    refused_write(desk, sid, "id_stable|retired", node("E_d"))

    only_a = save(desk, sid, "only-a.snap")
    desk.write(sid, node("B"))
    desk.write(sid, link("A", "B", "E1"))
    with_b = save(desk, sid, "with-b.snap")
    load = ["session", "load", "--keep-id", "--file"]
    assert new_sid(desk.ok([*load, str(only_a)]).stdout) == sid
    assert retired_ids(desk, sid) == {"E_d", "B", "E1"}
    refused_write(desk, sid, "id_stable|retired", node("B"))
    refused_call(desk, sid, "id_stable|retired", [*load, str(with_b)])
    desk.ok([*load, str(with_b), "--revive", "B", "--revive", "E1"])
    assert retired_ids(desk, sid) == {"E_d"}
    assert _changed(desk.entries(sid)[-1], "revived") == ["e:E1", "n:B"]


# --- declaring on a live session ----------------------------------------------------------


def test_s12_declare_on_existing_data_unnamed_refused_and_log_retired_recovered(desk):
    sid = desk.open()
    desk.write(
        sid,
        "CREATE (:PRT {name: 'u1', role: 'r'})",
        "CREATE (:PRT {name: 'u2', role: 'r'})",
        node("A"),
        node("B"),
        node("C"),
    )
    desk.write(sid, delete("B"))
    desk.write(sid, "MATCH (n {id: 'C'}) SET n.id = 'D'")
    argv = ["session", "declare", "--session", sid, "--stable-ids"]
    refused_call(desk, sid, "id_stable|unnamed|2", argv)
    desk.write(sid, "MATCH (n {name: 'u1'}) SET n.id = 'U1'")
    desk.write(sid, "MATCH (n {name: 'u2'}) SET n.id = 'U2'")
    declare(desk, sid, *STABLE)
    assert desk.entries(sid)[-1]["kind"] == "declare"
    assert declared(desk, sid)["stable_ids"] is True
    assert {"B", "C"} <= retired_ids(desk, sid)
    refused_write(desk, sid, "id_stable|retired", node("B"))
    refused_write(desk, sid, "id_stable|retired", node("C"))
    # declarations are only ever added
    desk.write(sid, "MATCH (n {id: 'A'}) SET n.name = 'a'")  # A and D both started as 'n'
    declare(desk, sid, "--unique", "PRT.name")
    got = declared(desk, sid)
    assert (got["stable_ids"], got["unique"]) == (True, {"PRT": ["name"]})


def test_s12_declare_header_persists_across_restart_and_copy(desk):
    sid = open_with(desk, *STABLE, "--unique", "PRT.name")
    desk.write(sid, node("A", "x"), node("B", "y"))
    desk.write(sid, delete("B"))
    desk.ok(["session", "set-limits", "--session", sid, "--max-rows", "500"])
    lines = snapshot_lines(desk, sid)
    assert any(line.startswith("#@LIM:") for line in lines)
    decl = [i for i, line in enumerate(lines) if line.startswith("#@DECL: ")]
    assert len(decl) == 1
    header = json.loads(lines[decl[0]][len("#@DECL: ") :])
    assert (header["stable_ids"], header["unique"]) == (True, {"PRT": ["name"]})
    for i, line in enumerate(lines):
        if line.startswith("#@LIM:"):
            assert i < decl[0]
        if line.startswith("#@RETIRED: "):
            assert "sig" in json.loads(line[len("#@RETIRED: ") :])

    want = declared(desk, sid)
    desk.restart(sid)
    assert declared(desk, sid) == want
    assert retired_ids(desk, sid) == {"B"}
    refused_write(desk, sid, "id_stable|retired", node("B"))

    saved = save(desk, sid, "declared.snap")
    copied = new_sid(desk.ok(["session", "copy", "--from", sid]).stdout)
    loaded = new_sid(desk.ok(["session", "load", "--file", str(saved)]).stdout)
    for other in (copied, loaded):
        got = declared(desk, other)
        assert (got["stable_ids"], got["unique"]) == (True, {"PRT": ["name"]})
        assert retired_ids(desk, other) == {"B"}
        refused_write(desk, other, "id_stable|retired", node("B"))
        refused_write(desk, other, "unique_violation|PRT.name", node("C", "x"))

    for prefix in ("#@DECL: ", "#@RETIRED: "):
        text = saved.read_text(encoding="utf-8")
        bad = "\n".join(prefix + "{" if x.startswith(prefix) else x for x in text.split("\n"))
        path = desk.tmp_path / "malformed.snap"
        path.write_text(bad, encoding="utf-8")
        count = session_count()
        result = desk.call(["session", "load", "--file", str(path)])
        assert result.exit_code != 0, (prefix, result.stdout)
        assert session_count() == count


def test_s12_persist_off_refused(desk):
    plain = desk.open()
    sid = open_with(desk, *STABLE)
    desk.write(sid, node("A"))
    declared_log, plain_log = log_of(desk, sid), log_of(desk, plain)
    desk.stop_persist()
    code = "record_unavailable|persist_off"
    count = session_count()
    for flags in (STABLE, ("--unique", "PRT.name")):
        desk.refused(["session", "open", "--map", MAP, *flags], code)
    assert session_count() == count
    before = frozen(desk, plain, plain_log)
    desk.refused(["session", "declare", "--session", plain, "--stable-ids"], code)
    assert frozen(desk, plain, plain_log) == before
    before = frozen(desk, sid, declared_log)
    for lines in ([node("B")], [delete("A")]):
        result = desk.commit(sid, lines)
        assert result.exit_code != 0
        assert code in result.stderr
    assert frozen(desk, sid, declared_log) == before


def test_s12_undeclared_session_keeps_engine_assigned_ids(desk):
    """MN-REQ-02.8: ids stay optional unless the session declares them stable."""
    sid = desk.open()
    desk.write(sid, NO_ID_NODE, node("A"), node("B"))
    desk.write(sid, NO_ID_EDGE)
    created = _changed(desk.entries(sid)[-1], "created")
    assert len(created) == 1
    assert created[0].startswith("e:E")
    desk.write(sid, "MATCH (n {id: 'A'}) SET n.id = 'Z'")
    desk.write(sid, delete("Z"))
    desk.write(sid, node("Z"))
    desk.write(sid, dangling_edge("B", "E_d"), verb="add")
    assert not any(x.startswith(("#@DECL", "#@RETIRED")) for x in snapshot_lines(desk, sid))


def test_s12_mcp_session_open_declare_and_revive(desk):
    pytest.importorskip("mcp")
    from memnet_mcp import server

    def call(coro) -> dict:
        return json.loads(asyncio.run(coro))

    raw = call(server.session_open(map_lines=[MAP], stable_ids=True))
    assert raw["exit_code"] == 0, raw
    sid = raw["session_id"]
    for lines in ([node("A", "x")], [delete("A")]):
        raw = call(server.mutate(lines, session=sid))
        assert raw["exit_code"] == 0, raw
    raw = call(server.mutate([node("A", "x")], session=sid))
    assert raw["exit_code"] != 0
    assert "id_stable|retired" in raw["stderr"]
    raw = call(server.mutate([node("A", "x")], session=sid, revive=["A"]))
    assert raw["exit_code"] == 0, raw
    assert _changed(desk.entries(sid)[-1], "revived") == ["n:A"]

    raw = call(server.session_declare(session=sid, unique=["PRT.name"]))
    assert raw["exit_code"] == 0, raw
    raw = call(server.session_declare(session=sid))
    assert raw["exit_code"] == 0, raw
    assert "@STAT: declared|" in raw["stdout"]
    raw = call(server.mutate([rename("A", "x"), node("B", "x")], session=sid))
    assert "unique_violation|PRT.name" in raw["stderr"]

    other = call(server.session_open(map_lines=[MAP]))["session_id"]
    raw = call(server.session_declare(session=other, stable_ids=True))
    assert raw["exit_code"] == 0, raw
    raw = call(server.mutate([NO_ID_NODE], session=other))
    assert "id_stable|missing" in raw["stderr"]
