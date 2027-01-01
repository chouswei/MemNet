"""MN-REQ-01.11 ``session copy --from <sid>``: an exact in-memory copy under a new id.

Driven through the public surfaces: the CLI argv (the same handler serve runs), the
MCP tool and the persist worker. Expected values come from the live source session,
read back through the same verbs, never from the code under test.
"""

from __future__ import annotations

import asyncio
import json
import random
import threading
from datetime import UTC, datetime, timedelta

import pytest

from memnet.acl import acl_to_dict
from memnet.exceptions import MemNetError
from memnet.in_process_engine import run_argv
from memnet.mutate_gate import MutateGate
from memnet.output import capture_request_stdio
from memnet.persist import MANIFEST_NAME, PersistConfig, PersistWorker
from memnet.registry import get_entry
from memnet.serve_retry import RequestKind, argv_kind
from memnet.session import SessionStore, get_session, open_session, set_now_override
from memnet.snapshot import load_snapshot_text, snapshot_text, write_snapshot
from session_ops_lib import CALLER, MAP, Script

BASE = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)
MAP_ARGS = [arg for line in MAP for arg in ("--map", line)]


def _iso(dt: datetime) -> str:
    return dt.isoformat().replace("+00:00", "Z")


def _run(*argv: str, stdin: str | None = None) -> dict:
    return run_argv(list(argv), stdin=stdin)


def _ok(*argv: str, stdin: str | None = None) -> str:
    raw = _run(*argv, stdin=stdin)
    assert raw["exit_code"] == 0, raw["stderr"]
    return raw["stdout"]


def _err(raw: dict) -> str:
    assert raw["exit_code"] != 0, raw["stdout"]
    line = next(x for x in raw["stderr"].splitlines() if x.startswith("@ERR: "))
    return line.removeprefix("@ERR: ").split("|", 1)[0]


def _sid(stdout: str) -> str:
    return stdout.split("@SESSION:", 1)[1].split("|", 1)[0].strip()


def _open(ttl: int = 60) -> str:
    return _sid(_ok("session", "open", *MAP_ARGS, "--ttl", str(ttl)))


def _mutate(sid: str, gql: str) -> None:
    _ok("mutate", "--stdin", "--session", sid, stdin=gql)


def _copy(src: str, *extra: str) -> dict:
    return _run("session", "copy", "--from", src, *extra)


def _copied(src: str, *extra: str) -> str:
    raw = _copy(src, *extra)
    assert raw["exit_code"] == 0, raw["stderr"]
    return _sid(raw["stdout"])


def _live_ids() -> list[str]:
    out = _ok("session", "list")
    return [_sid(line) for line in out.splitlines() if line.startswith("@SESSION:")]


def _reads(sid: str, anchors: list[str]) -> list[str]:
    """The product reads plus the leftover row dump (which shows edge handles)."""
    out = []
    for kind in ("PRT", "TSK"):
        out.append(_ok("query", "pin-map", "--kind", kind, "--max-rows", "500", "--session", sid))
        out.append(_ok("query", "pin-map", "--kind", kind, "--depth", "0", "--session", sid))
    for cue in anchors:
        out.append(_ok("query", "pin-map", "--cue", cue, "--session", sid))
        out.append(_ok("query", "walk", "--anchor", cue, "--depth", "3", "--session", sid))
    out.append(_ok("read", "list", "--session", sid))
    return [text.replace(sid, "<sid>") for text in out]


def _body(sid: str) -> str:
    """Snapshot text without the @SNAP header line (id and clocks differ by design)."""
    text = snapshot_text(get_session(sid, touch=False))
    return "\n".join(x for x in text.splitlines() if not x.startswith("@SNAP:"))


@pytest.fixture
def clock(memnet_temp):
    set_now_override(BASE)
    yield BASE
    set_now_override(None)


# --- copy equals source --------------------------------------------------------------


def test_copy_reads_equal_the_source_where_save_then_load_reorders(memnet_temp):
    # Props written in another order than SCHEMA declares: save-then-load rewrites
    # them in SCHEMA order, which is the reorder SysMLEdge measured.
    src = _open()
    _mutate(
        src,
        "CREATE (:PRT {role: 'lead', id: 'P1', name: 'Ada'})\n"
        "CREATE (:TSK {status: 'open', goal: 'ship', id: 'T1'})\n"
        "MATCH (a {id: 'P1'}), (b {id: 'T1'}) CREATE (a)-[:links]->(b)\n",
    )
    want = _reads(src, ["P1", "T1"])
    loaded = load_snapshot_text(snapshot_text(get_session(src, touch=False))).session_id
    assert _reads(loaded, ["P1", "T1"]) != want, "probe must see the save-then-load reorder"
    dst = _copied(src)
    assert dst != src
    assert _reads(dst, ["P1", "T1"]) == want


@pytest.mark.parametrize("seed", [3, 11, 29])
def test_copy_equals_source_after_random_writes(memnet_temp, monkeypatch, seed):
    ss = open_session(map_lines=list(MAP))
    script = Script(ss, random.Random(seed))
    with capture_request_stdio(None):
        for _ in range(160):
            with ss.lock(exclusive=True):
                script.step()
    monkeypatch.setenv("MEMNET_CALLER", CALLER)
    src = ss.session_id
    anchors = sorted(script._nicks())[:4]
    want_reads = _reads(src, anchors)
    want_body = _body(src)
    dst = _copied(src)
    assert _reads(dst, anchors) == want_reads
    # Same hids, nicknames, write order, id high-water, tag map, relations, ACL, limits.
    assert _body(dst) == want_body
    assert get_entry(dst).store.verify_indexes() == []
    assert get_entry(dst).meta.product == get_entry(src).meta.product


def test_copy_mints_the_next_id_the_source_would_mint(memnet_temp):
    src = _open()
    _mutate(src, "CREATE (:PRT {id: 'P1', name: 'a', role: 'r'})\n")
    _mutate(
        src,
        "CREATE (:PRT {id: 'P2', name: 'b', role: 'r'})\n"
        "MATCH (a {id: 'P1'}), (b {id: 'P2'}) CREATE (a)-[:links]->(b)\n",
    )
    # Delete the minted edge, so its id is only in the high-water.
    _mutate(src, "MATCH (a {id: 'P1'})-[r:links]->(b {id: 'P2'}) DELETE r\n")
    dst = _copied(src)
    edge = "MATCH (a {id: 'P2'}), (b {id: 'P1'}) CREATE (a)-[:links]->(b)\n"
    _mutate(src, edge)
    _mutate(dst, edge)
    assert _reads(dst, ["P1"]) == _reads(src, ["P1"])
    assert _body(dst) == _body(src)


def test_reply_shape_and_no_source_id(clock):
    src = _open(ttl=45)
    _mutate(
        src,
        "CREATE (:PRT {id: 'P1', name: 'a', role: 'r'})\n"
        "CREATE (:PRT {id: 'P2', name: 'b', role: 'r'})\n"
        "MATCH (a {id: 'P1'}), (b {id: 'P2'}) CREATE (a)-[:links]->(b)\n",
    )
    set_now_override(BASE + timedelta(minutes=7))
    raw = _copy(src)
    assert raw["exit_code"] == 0, raw["stderr"]
    dst = _sid(raw["stdout"])
    assert dst.startswith("mn_") and dst != src
    assert raw["stdout"].splitlines() == [
        f"@SESSION: {dst}|{_iso(BASE + timedelta(minutes=52))}|45",
        "@STAT: copied|3|-",
        "@STAT: nodes|2|-",
        "@STAT: edges|1|-",
    ]
    assert f"MEMNET_SESSION={dst}" in raw["stderr"].splitlines()
    assert src not in raw["stdout"] + raw["stderr"]


def test_copy_is_a_write_for_serve_retry():
    assert argv_kind(["session", "copy", "--from", "x"]) is RequestKind.WRITE


# --- source untouched -------------------------------------------------------------------


def _source_state(sid: str) -> tuple:
    e = get_entry(sid)
    return (
        e.meta.model_dump(),
        e.touch_seq,
        e.evicting,
        e.evict_unsaveable,
        e.expire_save_failed,
        e.store.change_count,
    )


def test_source_clocks_and_marks_are_untouched_and_copy_gets_fresh_clocks(clock):
    src = _open(ttl=30)
    _mutate(src, "CREATE (:PRT {id: 'P1', name: 'a', role: 'r'})\n")
    get_entry(src).evict_unsaveable = True
    before = _source_state(src)
    later = BASE + timedelta(minutes=20)
    set_now_override(later)
    dst = _copied(src)
    assert _source_state(src) == before
    meta = get_entry(dst).meta
    assert meta.created_at == _iso(later)
    assert meta.modified_at == _iso(later)
    assert meta.expires_at == _iso(later + timedelta(minutes=30))
    assert meta.ttl_minutes == 30
    assert not get_entry(dst).evict_unsaveable and not get_entry(dst).evicting


def test_expired_source_is_refused_and_left_in_place(clock):
    src = _open(ttl=5)
    entry = get_entry(src)
    before = _source_state(src)
    set_now_override(BASE + timedelta(minutes=6))
    raw = _copy(src)
    assert _err(raw) == "session_expired"
    assert src not in raw["stderr"]
    assert get_entry(src) is entry, "an expired source is not dropped by copy"
    assert _source_state(src) == before


def test_missing_source_is_not_found_without_echo(memnet_temp):
    raw = _copy("sid_missing")
    assert _err(raw) == "session_not_found"
    assert "sid_missing" not in raw["stdout"] + raw["stderr"]


# --- atomic visibility and caps ---------------------------------------------------------


def test_failed_consistency_check_registers_nothing_and_releases_the_slot(memnet_temp, monkeypatch):
    """The full re-parse (debug env) as the failing check. The default-path guards
    have their own case: tests/test_snapshot_reload_debug.py
    ::test_copy_of_a_session_that_would_not_reload_registers_nothing."""
    import memnet.snapshot as snapshot

    monkeypatch.setenv("MEMNET_DEBUG_SNAPSHOT_VERIFY", "1")
    monkeypatch.setenv("MEMNET_MAX_SESSIONS", "2")
    src = _open()
    _mutate(src, "CREATE (:PRT {id: 'P1', name: 'a', role: 'r'})\n")
    before = _live_ids()

    def broken(*_a, **_k):
        raise MemNetError("snapshot_unsaveable", "seam")

    monkeypatch.setattr(snapshot, "_verify_emitted_snapshot", broken)
    assert _err(_copy(src)) == "snapshot_unsaveable"
    assert _live_ids() == before
    monkeypatch.undo()
    monkeypatch.setenv("MEMNET_MAX_SESSIONS", "2")
    # At cap 2 with one session live, a leaked claim would refuse this copy.
    assert _copied(src) in _live_ids()


def test_cap_refuses_when_the_only_victim_is_the_source(memnet_temp, monkeypatch, tmp_path):
    monkeypatch.setenv("MEMNET_MAX_SESSIONS", "1")
    monkeypatch.setenv("MEMNET_EXPIRE_SNAPSHOT_DIR", str(tmp_path))
    src = _open()
    _mutate(src, "CREATE (:PRT {id: 'P1', name: 'a', role: 'r'})\n")
    entry = get_entry(src)
    assert _err(_copy(src)) == "limit_exceeded"
    assert get_entry(src) is entry
    assert _live_ids() == [src]
    assert list(tmp_path.iterdir()) == [], "the source was not evict-saved"


def test_cap_evicts_another_session_not_the_source(clock, monkeypatch, tmp_path):
    monkeypatch.setenv("MEMNET_MAX_SESSIONS", "2")
    monkeypatch.setenv("MEMNET_EXPIRE_SNAPSHOT_DIR", str(tmp_path))
    other = _open()
    set_now_override(BASE + timedelta(minutes=1))
    src = _open()
    # Make the source the least recently touched session: it would be the LRU victim.
    set_now_override(BASE + timedelta(minutes=2))
    _ok("session", "limits", "--session", other)
    dst = _copied(src)
    assert sorted(_live_ids()) == sorted([src, dst])
    assert get_entry(other) is None


def test_cap_without_evict_dir_refuses(memnet_temp, monkeypatch):
    monkeypatch.setenv("MEMNET_MAX_SESSIONS", "1")
    src = _open()
    assert _err(_copy(src)) == "limit_exceeded"
    assert _live_ids() == [src]


# --- ACL ----------------------------------------------------------------------------------


def test_acl_who_check_and_acl_copied(memnet_temp):
    src = _open()
    _mutate(src, "CREATE (:PRT {id: 'P1', name: 'a', role: 'r'})\n")
    ss = get_session(src, touch=False)
    ss.enable_acl()
    ss.grant_caller("reader", can_mutate=False)
    ss.grant_caller("writer", can_pin_map=False, write_scope="labels=PRT")
    ss.set_bind("M_fake", "lease_fake")
    assert _err(_copy(src)) == "acl_who"
    assert _err(_copy(src, "--caller", "stranger")) == "acl_denied"
    assert _err(_copy(src, "--caller", "writer")) == "acl_forbidden"
    dst = _copied(src, "--caller", "reader")
    assert get_entry(dst).meta.acl_enabled
    assert acl_to_dict(get_entry(dst).acl) == acl_to_dict(get_entry(src).acl)
    assert get_entry(dst).acl is not get_entry(src).acl
    # The copy enforces the copied grants.
    assert _ok("query", "pin-map", "--kind", "PRT", "--session", dst, "--caller", "reader")
    raw = _run("query", "pin-map", "--kind", "PRT", "--session", dst, "--caller", "writer")
    assert _err(raw) == "acl_forbidden"


# --- concurrency and independence ---------------------------------------------------------


def test_concurrent_writes_do_not_tear_the_copy(memnet_temp):
    """A copy asked for while a writer is mid-write sees all of that write or none of it."""
    ss = open_session(map_lines=list(MAP))
    src = ss.session_id
    mid, go = threading.Event(), threading.Event()

    def writer() -> None:
        with capture_request_stdio(None), ss.lock(exclusive=True):
            MutateGate(ss).apply(["CREATE (:PRT {id: 'P1', name: 'n', role: 'r'})"], mode="mutate")
            mid.set()
            go.wait(5)
            MutateGate(ss).apply(
                [
                    "CREATE (:TSK {id: 'T1', goal: 'g', status: 'open'})",
                    "MATCH (a {id: 'P1'}), (b {id: 'T1'}) CREATE (a)-[:links]->(b)",
                ],
                mode="mutate",
            )

    result: dict = {}
    w = threading.Thread(target=writer)
    w.start()
    assert mid.wait(5)
    c = threading.Thread(target=lambda: result.update(_copy(src)))
    c.start()
    c.join(0.5)  # a copy that ignored the writer's lock would finish here, torn
    go.set()
    w.join(5)
    c.join(5)
    assert result["exit_code"] == 0, result["stderr"]
    store = get_entry(_sid(result["stdout"])).store
    tags = {tag: len(store._by_tag.get(tag, ())) for tag in ("PRT", "TSK", "EDG")}
    assert tags == {"PRT": 1, "TSK": 1, "EDG": 1}


def test_copy_and_source_are_independent(memnet_temp):
    src = _open()
    _mutate(
        src,
        "CREATE (:PRT {id: 'P1', name: 'a', role: 'r'})\n"
        "CREATE (:TSK {id: 'T1', goal: 'g', status: 'open'})\n",
    )
    dst = _copied(src)
    src_reads = _reads(src, ["P1"])
    # Writes to the copy (rows, a new key, a new relation, limits) leave the source alone.
    _mutate(dst, "MATCH (n {id: 'P1'}) SET n.name = 'changed', n.extra = 'x'\n")
    _ok(
        "mutate",
        "--stdin",
        "--allow-new-relation",
        "--session",
        dst,
        stdin="MATCH (a {id: 'P1'}), (b {id: 'T1'}) CREATE (a)-[:mentors]->(b)\n",
    )
    _ok("session", "set-limits", "--session", dst, "--max-rows", "50")
    assert _reads(src, ["P1"]) == src_reads
    assert "mentors" not in _ok("relations", "list", "--session", src)
    assert get_entry(src).meta.max_rows is None
    # And the other way round; closing the source leaves the copy live.
    dst_reads = _reads(dst, ["P1"])
    _mutate(src, "CREATE (:PRT {id: 'P9', name: 'z', role: 'r'})\n")
    assert _reads(dst, ["P1"]) == dst_reads
    _ok("session", "close", src)
    assert _reads(dst, ["P1"]) == dst_reads


def test_cap_overrides_and_product_are_copied(memnet_temp):
    src = _sid(_ok("session", "open", *MAP_ARGS, "--product", "sysmledge"))
    _ok("session", "set-limits", "--session", src, "--max-rows", "40", "--max-bytes", "90000")
    dst = _copied(src)
    m = get_entry(dst).meta
    assert (m.product, m.max_rows, m.max_session_bytes) == ("sysmledge", 40, 90000)
    assert get_entry(dst).store.effective_max_rows() == 40


# --- persist ------------------------------------------------------------------------------


def test_copy_is_dirty_from_birth_under_persist_full(memnet_temp, tmp_path):
    src = _open()
    _mutate(src, "CREATE (:PRT {id: 'P1', name: 'a', role: 'r'})\n")
    cfg = PersistConfig("full", tmp_path / "live", 1000, 60, 20000, 0)
    w = PersistWorker(cfg, clock=lambda: 1000.0)
    w.prepare()
    w.run_pass()
    assert w.stats.flush_count == 1
    w.run_pass()
    assert w.stats.flush_count == 1, "nothing dirty"
    dst = _copied(src)
    w.run_pass()
    assert w.stats.flush_count == 2, "the copy is saved on the next pass"
    d = cfg.live_dir / dst
    man = json.loads((d / MANIFEST_NAME).read_text())
    expected = tmp_path / "expected.snap"
    with capture_request_stdio(None):
        write_snapshot(SessionStore(dst), expected)
    assert (d / man["base"]["file"]).read_bytes() == expected.read_bytes()


# --- MCP ----------------------------------------------------------------------------------


def test_mcp_session_copy_tool(memnet_temp):
    from memnet_mcp.server import session_copy

    src = _open()
    _mutate(src, "CREATE (:PRT {id: 'P1', name: 'a', role: 'r'})\n")
    resp = json.loads(asyncio.run(session_copy(session=src)))
    text = json.dumps(resp)
    dst = text.split("@SESSION: ", 1)[1].split("|", 1)[0]
    assert dst != src and get_entry(dst) is not None
    assert src not in text
    assert _reads(dst, ["P1"]) == _reads(src, ["P1"])


# --- product gateway ----------------------------------------------------------------------


# MN-REQ-21.3: a pin of 0.25.0 or later gets the gateway's --writer; an older one does not.
@pytest.mark.parametrize(
    ("pin", "records_writer"),
    [("0.24.0", False), ("0.25.0", True)],
    ids=["pin-0.24.0", "pin-0.25.0"],
)
def test_gateway_checks_ownership_of_the_copy_source(monkeypatch, tmp_path, pin, records_writer):
    from memnet_mcp.product_gateway import ProductGateway
    from test_product_gateway import ATELIER, ENDLEAF, _config

    forwarded: list[list[str]] = []
    opened = iter(["sid_endleaf", "sid_atelier"])

    def fake_send(args, stdin=None, host=None, port=None, timeout=None, **_kw):
        if args == ["version"]:
            return {"exit_code": 0, "stdout": f"@VER: memnet|{pin}\n", "stderr": ""}
        forwarded.append(list(args))
        sid = next(opened) if args[:2] == ["session", "open"] else "sid_copy"
        return {"exit_code": 0, "stdout": f"@SESSION: {sid}|soon|60\n", "stderr": ""}

    monkeypatch.setattr("memnet_mcp.product_gateway.send_command", fake_send)
    cfg = tmp_path / "gw.json"
    _config(cfg, tmp_path / "owners.json", 1, 2, pin=pin)
    gw = ProductGateway.load(str(cfg))

    def call(token: str, payload: dict):
        return gw.handle(
            method="POST",
            path="/gateway",
            authorization=f"Bearer {token}",
            body=json.dumps(payload).encode(),
        )

    open_args = ["session", "open", "--map-file", "m.txt"]
    assert call(ENDLEAF, {"args": open_args}).exit_code == 0
    assert call(ATELIER, {"args": open_args}).exit_code == 0
    endleaf = ["--writer", "key:endleaf/endleaf-1"] if records_writer else []
    atelier = ["--writer", "key:atelier/atelier-1"] if records_writer else []
    assert [args for args in forwarded if args[:2] == ["session", "open"]] == [
        ["session", "open", *endleaf, "--map-file", "m.txt"],
        ["session", "open", *atelier, "--map-file", "m.txt"],
    ]
    n = len(forwarded)
    # Another product's session as the source: refused before anything is forwarded,
    # whether or not the payload names a session it does own.
    for payload, code in (
        ({"args": ["session", "copy", "--from", "sid_endleaf"]}, "forbidden_session"),
        ({"args": ["session", "copy", "--from=sid_endleaf"]}, "forbidden_session"),
        (
            {"args": ["session", "copy", "--from", "sid_endleaf"], "session": "sid_atelier"},
            "bad_request",
        ),
        # A repeated --from: the backend uses the last value, so a last value it owns is copied.
        (
            {"args": ["session", "copy", "--from", "sid_atelier", "--from=sid_endleaf"]},
            "forbidden_session",
        ),
        (
            {"args": ["session", "copy", "--from", "sid_atelier", "--from", "sid_endleaf"]},
            "forbidden_session",
        ),
    ):
        assert call(ATELIER, payload).stderr.startswith(f"@ERR: gateway_{code}|"), payload
    assert len(forwarded) == n
    # Its own session: forwarded, and the new id is owned by the copier.
    assert call(ENDLEAF, {"args": ["session", "copy", "--from", "sid_endleaf"]}).exit_code == 0
    assert forwarded[-1] == ["session", "copy", *endleaf, "--from", "sid_endleaf"]
    # Repeated --from whose last value the copier owns: forwarded.
    assert (
        call(
            ATELIER, {"args": ["session", "copy", "--from=sid_endleaf", "--from", "sid_atelier"]}
        ).exit_code
        == 0
    )
    repeated = ["--from=sid_endleaf", "--from", "sid_atelier"]
    assert forwarded[-1] == ["session", "copy", *atelier, *repeated]
    assert gw.owners["sid_copy"].product == "endleaf"
