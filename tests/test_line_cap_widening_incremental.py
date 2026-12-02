"""The widening line-cap check refuses exactly what the full re-measure refuses.

Claim under test: when a write changes a tag's snapshot columns, mutate decides
whether any row of that tag goes over ``MEMNET_MAX_LINE_BYTES`` from the byte
ledger's per-tag width index plus the few rows that hold undeclared keys, instead
of re-emitting every row of the tag. Every reply (accept, or the refusal and its
message) equals the reply of the full re-measure, at the cap boundary, on
widening and narrowing, on row, field and tag removal, after a refused write,
and on reloaded and copied sessions. After every step the index gives the
longest line of each tag that save writes.
"""

from __future__ import annotations

import random
import re

import pytest

from memnet import snapshot as snap
from memnet.in_process_engine import run_argv
from memnet.session import SessionStore
from memnet.session_bytes import _sync_view, ledger_for
from memnet.snapshot import load_snapshot_text, snapshot_text

CAP = 120
MAP = ["--map", "SCHEMA PRT ; fields=id name role", "--map", "SCHEMA NTE ; fields=title body"]
_KEYS = ("zz", "yy", "ww")
_VALS = ("q", "q ", " ", "qq|", "")
_TS = re.compile(r"\d{4}-\d\d-\d\dT[0-9:.]+Z")


def _open() -> str:
    o = run_argv(["session", "open", "--ttl", "60", *MAP])
    assert o["exit_code"] == 0, o["stderr"]
    return o["stdout"].split("@SESSION:", 1)[1].split("|", 1)[0].strip()


def _mutate(sid: str, stmts: list[str]) -> tuple:
    r = run_argv(["mutate", "--stdin", "--session", sid], stdin="\n".join(stmts) + "\n")
    norm = [_TS.sub("TS", r[k].replace(sid, "SID")) for k in ("stdout", "stderr")]
    return (r["exit_code"], *norm)


def _reload(sid: str) -> str:
    return load_snapshot_text(snapshot_text(SessionStore(sid))).session_id


def _copy(sid: str) -> str:
    r = run_argv(["session", "copy", "--from", sid])
    assert r["exit_code"] == 0, r["stderr"]
    return r["stdout"].split("@SESSION:", 1)[1].split("|", 1)[0].strip()


def _index_widest(ss) -> dict[str, int] | None:
    """Longest record line per tag as the ledger index sees it (None: no exact ledger)."""
    view = _sync_view(ss)
    if view is None:
        return None
    hid_to_nick, emit_map = view
    led = ledger_for(ss)
    out: dict[str, int] = {}
    for tag in emit_map.tags:
        w = led.widest_plain(tag)
        if w:
            out[tag] = w
    for hid, (tag, _key, _trails) in led.xtrail.items():
        rec = ss.store._by_hid[hid]
        n = len(snap._emit_one_record_line(ss, rec, hid_to_nick, emit_map).encode())
        out[tag] = max(out.get(tag, 0), n)
    return out


def _saved_widest(ss, tags) -> dict[str, int]:
    out: dict[str, int] = {}
    for line in snapshot_text(ss).split("\n"):
        for tag in tags:
            if line.startswith(f"@{tag}: "):
                out[tag] = max(out.get(tag, 0), len(line.encode()))
    return out


def _stmt(rng: random.Random, ids: list[str]) -> list[str]:
    """One random batch: widening, narrowing, field/row/tag removal, near-cap values."""
    role = "x" * rng.randint(CAP - 30, CAP - 8) + rng.choice(("", " ", "  "))
    key, val = rng.choice(_KEYS), rng.choice(_VALS)
    pick = rng.choice(ids) if ids else "P0"
    op = rng.randrange(9)
    if op == 0 or not ids:
        nid = f"P{rng.randrange(40)}"
        extra = f", {key}: '{val}'" if rng.random() < 0.3 else ""
        return [f"CREATE (:PRT {{id: '{nid}', name: 'n{nid}', role: '{role}'{extra}}})"]
    if op == 1:
        return [f"MATCH (n {{id: '{pick}'}}) SET n.{key} = '{val}'"]
    if op == 2:
        return [f"MATCH (n {{id: '{pick}'}}) REMOVE n.{key}"]
    if op == 3:
        return [f"MATCH (n {{id: '{pick}'}}) SET n.role = '{role}'"]
    if op == 4:
        return [f"MATCH (n {{id: '{pick}'}}) DETACH DELETE n"]
    if op == 5:
        extra = f", {key}: '{val}'" if rng.random() < 0.3 else ""
        return [f"CREATE (:NTE {{title: 't{rng.randrange(9)}', body: '{role[:-20]}'{extra}}})"]
    if op == 6:
        return [f"CREATE (:ZZT {{id: 'Z{rng.randrange(6)}', a: '{role[:-40]}'}})"]
    if op == 7:
        other = rng.choice(ids)
        return [
            f"MATCH (a {{id: '{pick}'}}), (b {{id: '{other}'}}) "
            f"CREATE (a)-[:owns {{id: 'E{rng.randrange(30)}'}}]->(b)"
        ]
    # A batch whose second statement may be refused: the first one rolls back too.
    return [
        f"MATCH (n {{id: '{pick}'}}) SET n.{key} = '{val}'",
        f"CREATE (:PRT {{id: 'P{rng.randrange(40)}', name: 'b', role: '{role}', {key}: 'q'}})",
    ]


def _ids(sid: str) -> list[str]:
    ss = SessionStore(sid)
    return sorted(r.fields["id"] for r in ss.store._by_hid.values() if r.tag == "PRT")


def _run(seed: int, *, check_index: bool) -> list[tuple]:
    rng = random.Random(seed)
    sid = _open()
    replies = []
    for step in range(70):
        if step and step % 25 == 0:
            sid = _reload(sid) if step == 25 else _copy(sid)
            replies.append(("hop", step))
        replies.append(_mutate(sid, _stmt(rng, _ids(sid))))
        if check_index:
            ss = SessionStore(sid)
            got = _index_widest(ss)
            if got is not None:
                assert got == _saved_widest(ss, got.keys() | {"PRT", "NTE", "ZZT"}), step
    return replies


@pytest.mark.parametrize("seed", range(24))
def test_replies_equal_the_full_remeasure(memnet_temp, monkeypatch, seed):
    monkeypatch.setenv("MEMNET_MAX_LINE_BYTES", str(CAP))
    monkeypatch.setenv("MEMNET_MAX_VALUE_BYTES", str(CAP))
    # Debug: every check also re-measures in full and asserts the index agreed.
    monkeypatch.setenv("MEMNET_DEBUG_SESSION_BYTES", "1")
    incremental = _run(seed, check_index=True)
    monkeypatch.delenv("MEMNET_DEBUG_SESSION_BYTES")
    monkeypatch.setattr(snap, "_widened_rows_fit", lambda *a, **k: False)
    full = _run(seed, check_index=False)
    assert incremental == full
    assert any(code == 0 for code, *_ in incremental if code != "hop")
    assert any("line_bytes" in r[2] for r in incremental if r[0] != "hop"), "no line refusal"


def _big(rows: int, role_len: int) -> str:
    """A loaded session: ``rows`` PRT rows, P1's line ``11 + role_len`` bytes long."""
    sid = _open()
    head, rec = snapshot_text(SessionStore(sid)).split("# records\n", 1)
    lines = [f"@PRT: P1|a|{'x' * role_len}\n"]
    lines += [f"@PRT: P{i}|name {i}|role\n" for i in range(2, rows + 1)]
    return load_snapshot_text(head + "# records\n" + rec + "".join(lines)).session_id


@pytest.mark.parametrize(("offset", "refused"), [(-1, False), (0, False), (1, True)])
def test_widening_boundary_on_a_large_tag(memnet_temp, monkeypatch, offset, refused):
    # One undeclared key adds one ``|`` to P1's line: cap - 1 + 1 fits, cap + 1 - 1 + 1 not.
    monkeypatch.setenv("MEMNET_MAX_LINE_BYTES", str(CAP))
    monkeypatch.setenv("MEMNET_MAX_VALUE_BYTES", str(CAP))
    stmt = ["MATCH (n {id: 'P7'}) SET n.zz = 'q'"]
    replies = []
    for full in (False, True):
        if full:
            monkeypatch.setattr(snap, "_widened_rows_fit", lambda *a, **k: False)
        sid = _big(500, CAP - 11 - 1 + offset)
        replies.append(_mutate(sid, stmt))
    assert replies[0] == replies[1]
    if refused:
        assert f"line_bytes {CAP + 1}/{CAP} PRT nick=P1" in replies[0][2]
    else:
        assert replies[0][0] == 0, replies[0]


def test_widening_write_on_a_large_tag_emits_only_the_rows_it_writes(memnet_temp, monkeypatch):
    sid = _big(2_000, 10)
    assert _mutate(sid, ["MATCH (n {id: 'P2'}) SET n.zz = 'z '"])[0] == 0
    emitted = []
    real = snap._emit_one_record_line

    def counted(ss, rec, *a):
        emitted.append(rec.hid)
        return real(ss, rec, *a)

    monkeypatch.setattr(snap, "_emit_one_record_line", counted)
    for stmt in (
        "MATCH (n {id: 'P9'}) SET n.yy = 'q'",  # widen
        "MATCH (n {id: 'P9'}) REMOVE n.yy",  # narrow
        "MATCH (n {id: 'P2'}) REMOVE n.zz",  # back to the declared columns
    ):
        emitted.clear()
        assert _mutate(sid, [stmt])[0] == 0
        assert len(emitted) <= 4, (stmt, len(emitted))
