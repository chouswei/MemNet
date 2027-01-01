"""As-of reads, revision-bound cursors, restore drill and rollback readability.

MN-REQ-20.3, 20.5, 20.14, 20.15, 20.16. Commands run in process through
``run_argv`` with a persist worker that has no thread (see ``test_oplog``).
"""

from __future__ import annotations

import asyncio
import base64
import json
import re
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

from memnet import oplog, paging, persist
from memnet.checkpoint import run_checkpoint, verify_checkpoint
from memnet.exceptions import MemNetError
from memnet.gql_read import parse_reply
from memnet.in_process_engine import run_argv
from memnet.session import open_session
from memnet.upgrade import state_dir
from test_oplog import _forget, _log_dir, _reload, _snapshot, _start_worker

TOKEN = "test-admin-token"
MAP = ["SCHEMA PART ; fields=id name", "SCHEMA CAT ; fields=id name session qname"]
QUERY = "MATCH (p:PART) RETURN p.name ORDER BY p.name LIMIT 2"


def _run(sid: str, *argv: str, stdin: str | None = None) -> dict:
    return run_argv([*argv, "--session", sid], stdin=stdin)


def _ok(out: dict) -> str:
    assert out["exit_code"] == 0, out
    return out["stdout"]


def _open() -> str:
    argv = ["session", "open"]
    for line in MAP:
        argv += ["--map", line]
    return _ok(run_argv(argv)).split("@SESSION:", 1)[1].strip().split("|")[0]


def _write(sid: str, *lines: str) -> None:
    _ok(_run(sid, "mutate", "--stdin", "--allow-new-relation", stdin="\n".join(lines)))


def _part(key: str, name: str) -> str:
    return f"CREATE (:PART {{id: '{key}', name: '{name}'}})"


def _link(a: str, rel: str, b: str) -> str:
    return f"MATCH (a {{id: '{a}'}}), (b {{id: '{b}'}}) CREATE (a)-[:{rel}]->(b)"


def _star(sid: str) -> None:
    """One revision: HUB and six neighbours."""
    _write(sid, _part("HUB", "hub"), *[_part(f"N{i}", f"n{i}") for i in range(6)])
    _write(sid, *[_link("HUB", "links", f"N{i}") for i in range(6)])


def _pin(sid: str, *args: str) -> str:
    return _ok(_run(sid, "query", "pin-map", "--cue", "HUB", *args))


def _no_cursor(text: str) -> list[str]:
    return [line for line in text.splitlines() if not line.startswith("@STAT: pin_map_cursor|")]


def _cursor(text: str) -> str:
    line = next(x for x in text.splitlines() if x.startswith("@STAT: pin_map_cursor|"))
    return line.split("|")[1]


def _names(sid: str, *args: str) -> tuple[list[str], str | None]:
    reply = parse_reply(_ok(_run(sid, "query", "gql-read", "--query", QUERY, *args)))
    assert reply is not None
    return [next(iter(row.values())) for row in reply["rows"]], reply["stats"].get("cursor")


def _restart(sid: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    text = _snapshot(sid, tmp_path)
    _forget(sid)
    persist.reset_for_test()
    _reload(text)
    _start_worker(tmp_path, monkeypatch)


# --- as-of reads (MN-REQ-20.3, 20.14) ---------------------------------------------------


def test_as_of_reads_the_named_revision_and_leaves_the_live_session(
    memnet_temp, tmp_path, monkeypatch
):
    _start_worker(tmp_path, monkeypatch)
    sid = _open()
    _write(sid, _part("A", "a"), _part("B", "b"))
    then = _names(sid)[0]
    pinned = _ok(_run(sid, "query", "pin-map", "--cue", "A"))
    _write(sid, "MATCH (n {id: 'A'}) SET n.name = 'z'")
    live = _snapshot(sid, tmp_path)
    log = (_log_dir(sid) / "ops.jsonl").read_bytes()

    assert _names(sid, "--as-of", "1")[0] == then == ["a", "b"]
    assert _names(sid, "--as-of", "0")[0] == []
    assert _ok(_run(sid, "query", "pin-map", "--cue", "A", "--as-of", "1")) == pinned
    assert _names(sid)[0] == ["b", "z"]
    # Live reads slide the expiry clock, so compare the state, not the header.
    assert oplog.same_body(_snapshot(sid, tmp_path).split("\n"), live.split("\n"))
    assert (_log_dir(sid) / "ops.jsonl").read_bytes() == log

    _restart(sid, tmp_path, monkeypatch)
    assert _names(sid, "--as-of", "1")[0] == ["a", "b"]


def test_as_of_walk_shows_the_edges_of_that_revision(memnet_temp, tmp_path, monkeypatch):
    _start_worker(tmp_path, monkeypatch)
    sid = _open()
    _write(sid, _part("A", "a"), _part("B", "b"))
    _write(sid, _link("A", "links", "B"))

    def walk(*args: str) -> str:
        return _ok(_run(sid, "query", "walk", "--anchor", "A", *args))

    assert "@WALK:" not in walk("--as-of", "1")
    assert "@WALK:" in walk("--as-of", "2")


@pytest.mark.parametrize("rev", ["2", "-1"])
def test_as_of_an_unknown_revision_is_refused(memnet_temp, tmp_path, monkeypatch, rev):
    _start_worker(tmp_path, monkeypatch)
    sid = _open()
    _write(sid, _part("A", "a"))
    out = _run(sid, "query", "pin-map", "--cue", "A", f"--as-of={rev}")
    assert out["exit_code"] != 0
    assert "@ERR: rev_unavailable|" in out["stderr"]


def test_as_of_without_persist_is_refused(memnet_temp):
    persist.reset_for_test()
    sid = open_session(map_lines=list(MAP)).session_id
    out = _run(sid, "query", "pin-map", "--cue", "A", "--as-of", "0")
    assert out["exit_code"] != 0
    assert "@ERR: rev_unavailable|persist_off" in out["stderr"]


def test_as_of_returns_cross_session_links_as_they_stood(memnet_temp, tmp_path, monkeypatch):
    _start_worker(tmp_path, monkeypatch)
    home, other = _open(), _open()
    _write(other, "CREATE (:CAT {id: 'c1', name: 'far', qname: 'Pkg::C1'})")
    _write(
        home,
        _part("A", "a"),
        f"CREATE (:CAT {{id: 'L1', name: 'loc', session: '{other}', qname: 'Pkg::C1'}})",
    )
    _write(home, _link("A", "satisfies", "L1"))
    _write(home, "MATCH (n {id: 'L1'}) DETACH DELETE n")

    def crossed(*args: str) -> str:
        return _ok(_run(home, "query", "pin-map", "--cue", "A", "--cross-hops", "1", *args))

    section = f"## CrossSession hop=1 kind=qname session={other} target=Pkg::C1"
    assert section in crossed("--as-of", "2")
    assert section not in crossed()


# --- revision-bound cursors (MN-REQ-20.5) -----------------------------------------------


def test_gql_read_cursor_survives_writes_restart_and_restore(memnet_temp, tmp_path, monkeypatch):
    _start_worker(tmp_path, monkeypatch)
    sid = _open()
    _write(sid, *[_part(f"P{i}", f"p{i}") for i in range(6)])
    first, cursor = _names(sid, "--paged")
    assert first == ["p0", "p1"] and cursor
    _write(sid, _part("NEW", "a-new"), "MATCH (n {id: 'P2'}) DETACH DELETE n")

    second, cursor = _names(sid, "--cursor", cursor)
    assert second == ["p2", "p3"] and cursor
    _restart(sid, tmp_path, monkeypatch)
    assert _names(sid, "--cursor", cursor)[0] == ["p4", "p5"]


def test_pin_map_cursor_serves_the_same_page_after_a_write(memnet_temp, tmp_path, monkeypatch):
    _start_worker(tmp_path, monkeypatch)
    sid = _open()
    _star(sid)
    token = _cursor(_pin(sid, "--max-rows", "4", "--paged"))
    before = _pin(sid, "--max-rows", "4", "--cursor", token)
    _write(sid, _part("N9", "n9"), _link("HUB", "links", "N9"))
    assert _no_cursor(_pin(sid, "--max-rows", "4", "--cursor", token)) == _no_cursor(before)
    _restart(sid, tmp_path, monkeypatch)
    assert _no_cursor(_pin(sid, "--max-rows", "4", "--cursor", token)) == _no_cursor(before)


def test_cursor_whose_revision_cannot_be_read_is_refused(memnet_temp, tmp_path, monkeypatch):
    _start_worker(tmp_path, monkeypatch)
    sid = _open()
    _star(sid)
    token = _cursor(_pin(sid, "--max-rows", "4", "--paged"))
    persist.reset_for_test()  # as a restart with MEMNET_PERSIST=off
    out = _run(sid, "query", "pin-map", "--cue", "HUB", "--max-rows", "4", "--cursor", token)
    assert out["exit_code"] != 0
    assert "@ERR: rev_unavailable|" in out["stderr"]


def test_version_1_cursor_resumes_only_while_unchanged():
    body = b"1|read|2|7|fp"
    raw = base64.b32encode(body + paging._mac("s1", body)).decode("ascii")
    token = paging.CURSOR_PREFIX + raw.rstrip("=").lower()
    same = SimpleNamespace(change_count=7)
    assert paging.decode_cursor("s1", token, "read", "fp", same, rev=3) == 2
    with pytest.raises(MemNetError) as exc:
        paging.decode_cursor("s1", token, "read", "fp", SimpleNamespace(change_count=8), rev=4)
    assert exc.value.code == "stale_cursor"


# --- refused writes leave no log (MN-REQ-20.4) ------------------------------------------


def test_refused_write_and_dry_run_do_not_start_a_log(memnet_temp, tmp_path, monkeypatch):
    _start_worker(tmp_path, monkeypatch)
    sid = open_session(map_lines=list(MAP)).session_id  # no log yet
    assert _run(sid, "mutate", "--stdin", stdin="CREATE (:PART {")["exit_code"] != 0
    _ok(_run(sid, "mutate", "--stdin", "--dry-run", stdin=_part("A", "a")))
    assert not _log_dir(sid).exists()
    before = _snapshot(sid, tmp_path)
    out = _run(sid, "mutate", "--stdin", stdin=_part("B", "b"))
    assert "@STAT: rev|1" in out["stderr"], out
    assert oplog.same_body(oplog.text_at(sid, 0).split("\n"), before.split("\n"))


# --- restore drill (MN-REQ-20.15) --------------------------------------------------------


@pytest.fixture
def backup(memnet_temp, tmp_path, monkeypatch):
    """A checkpoint and op logs of one session, copied to a scratch directory."""
    monkeypatch.setenv("MEMNET_ADMIN_TOKEN", TOKEN)
    _start_worker(tmp_path, monkeypatch)
    sid = _open()
    _write(sid, _part("A", "a"))
    _write(sid, _part("B", "b"), _link("A", "links", "B"))
    assert run_checkpoint(TOKEN).exit_code == 0
    _write(sid, _part("C", "c"))  # the log may be ahead of the checkpoint
    restored = tmp_path / "restore"
    shutil.copytree(state_dir() / "checkpoint", restored / "checkpoint")
    shutil.copytree(state_dir() / "oplog", restored / "oplog")
    return SimpleNamespace(sid=sid, root=restored, log=restored / "oplog" / sid / "ops.jsonl")


def _manifest(root: Path) -> Path:
    return root / "checkpoint" / "checkpoint-manifest.json"


def _codes(root: Path) -> list[str]:
    result = verify_checkpoint(root / "checkpoint", TOKEN)
    assert (result.exit_code == 0) == (not result.failed)
    return [row["code"] for row in result.failed]


def test_restore_drill_passes_with_op_logs(backup):
    assert json.loads(_manifest(backup.root).read_text())["sessions"][0]["rev"] == 2
    result = verify_checkpoint(backup.root / "checkpoint", TOKEN)
    assert result.exit_code == 0, result.stderr_text()
    assert result.stdout_text() == (
        "@STAT: checkpoint_verify|ok|1|failed|0\n@STAT: checkpoint_verify_oplog|ok|1|failed|0\n"
    )


def test_restore_drill_fails_without_the_log(backup):
    shutil.rmtree(backup.root / "oplog")
    assert _codes(backup.root) == ["checkpoint_oplog_missing"]


def test_restore_drill_fails_on_a_damaged_entry(backup):
    lines = backup.log.read_bytes().split(b"\n")
    lines[1] = lines[1][:-5]
    backup.log.write_bytes(b"\n".join(lines))
    assert _codes(backup.root) == ["checkpoint_oplog"]


def test_restore_drill_fails_when_the_log_lacks_the_revision(backup):
    backup.log.write_bytes(backup.log.read_bytes().split(b"\n")[0] + b"\n")
    assert _codes(backup.root) == ["checkpoint_oplog"]


def test_restore_drill_fails_when_the_log_disagrees(backup):
    manifest = json.loads(_manifest(backup.root).read_text())
    manifest["sessions"][0]["rev"] = 1
    _manifest(backup.root).write_text(json.dumps(manifest))
    assert _codes(backup.root) == ["checkpoint_oplog_mismatch"]


# --- rollback readability (MN-REQ-20.16) -------------------------------------------------


def _line_kinds(text: str) -> set[str]:
    return {re.match(r"\W*\w*", line)[0] for line in text.split("\n") if line}


def test_snapshots_stay_format_2_and_load_without_an_op_log(memnet_temp, tmp_path, monkeypatch):
    persist.reset_for_test()
    plain = _open()
    _star(plain)
    _start_worker(tmp_path, monkeypatch)
    sid = _open()
    _star(sid)
    text = _snapshot(sid, tmp_path)
    assert text.split("\n")[1].startswith("@SNAP: 2|")
    assert _line_kinds(text) == _line_kinds(_snapshot(plain, tmp_path))

    rows = _pin(sid)
    _forget(sid)
    persist.reset_for_test()
    shutil.rmtree(state_dir() / "oplog")
    _reload(text)
    assert _pin(sid) == rows


# --- agent surface (MN-REQ-20.3) ---------------------------------------------------------


@pytest.mark.parametrize("tool", ["pin_map", "query_walk", "gql_read"])
def test_mcp_read_tools_pass_as_of(monkeypatch, tool):
    from memnet_mcp import server

    seen: list[list[str]] = []

    async def fake_run(argv, **_kwargs):
        seen.append(argv)
        return ""

    def fake_memnet(argv, **_kwargs):
        seen.append(argv)
        return SimpleNamespace(exit_code=1, session_id=None, stdout="", errors=[])

    monkeypatch.setattr(server, "_run", fake_run)
    monkeypatch.setattr(server, "run_memnet", fake_memnet)
    args = {"query": QUERY} if tool == "gql_read" else {"cue": "A"}
    asyncio.run(getattr(server, tool)(**args, as_of=3))
    assert seen[0][seen[0].index("--as-of") + 1] == "3"
