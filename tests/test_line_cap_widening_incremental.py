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
from memnet.exceptions import MemNetError
from memnet.in_process_engine import run_argv
from memnet.session import SessionStore
from memnet.session_bytes import _sync_view, ledger_for
from memnet.snapshot import load_snapshot_text, snapshot_text

CAP = 120
MAP = ["--map", "SCHEMA PRT ; fields=id name role", "--map", "SCHEMA NTE ; fields=title body"]
_KEYS = ("zz", "yy", "ww")
_VALS = ("q", "q ", " ", "qq|", "")
_ROW = re.compile(r"line_bytes \d+/(\d+(?: [A-Z]+)?)(?: nick=\S+)?")
_TS = re.compile(r"\d{4}-\d\d-\d\dT[0-9:.]+Z|_el\d+|sn_[a-z]+_[0-9a-f]+")


def _open() -> str:
    o = run_argv(["session", "open", "--ttl", "60", *MAP])
    assert o["exit_code"] == 0, o["stderr"]
    return o["stdout"].split("@SESSION:", 1)[1].split("|", 1)[0].strip()


def _mutate(sid: str, stmts: list[str], *, exact: bool = False) -> tuple:
    r = run_argv(["mutate", "--stdin", "--session", sid], stdin="\n".join(stmts) + "\n")
    norm = [_TS.sub("TS", r[k].replace(sid, "SID")) for k in ("stdout", "stderr")]
    # Rows sit in sets of random hids, so with two rows over the cap either may be
    # named, on both paths: compare the refusal and its tag, not the row.
    if not exact:
        norm[1] = _ROW.sub(r"line_bytes N/\1", norm[1])
    return (r["exit_code"], *norm)


def _reload(sid: str) -> str:
    try:
        return load_snapshot_text(snapshot_text(SessionStore(sid))).session_id
    except MemNetError:
        return sid  # unsaveable (see _saved_widest): stay on the live session


def _copy(sid: str) -> str:
    r = run_argv(["session", "copy", "--from", sid])
    if r["exit_code"] != 0:
        return sid
    return r["stdout"].split("@SESSION:", 1)[1].split("|", 1)[0].strip()


def _index_widest(ss) -> tuple[dict[str, int], set[str]] | None:
    """Longest record line per tag as the ledger index sees it, and the tags it
    cannot tell (None: no exact ledger)."""
    view = _sync_view(ss)
    if view is None:
        return None
    hid_to_nick, emit_map = view
    led = ledger_for(ss)
    out: dict[str, int] = {}
    unknown = set()  # the index cannot tell: the check re-measures these in full
    for tag in emit_map.tags:
        w = led.widest_plain(tag)
        if w is None:
            unknown.add(tag)
        elif w:
            out[tag] = w
    for hid, (tag, _key, _trails) in led.xtrail.items():
        if tag in unknown:
            continue
        rec = ss.store._by_hid[hid]
        n = len(snap._emit_one_record_line(ss, rec, hid_to_nick, emit_map).encode())
        out[tag] = max(out.get(tag, 0), n)
    return {tag: w for tag, w in out.items() if tag not in unknown}, unknown


def _saved_widest(ss, tags) -> dict[str, int]:
    """Longest record line per tag as save emits it (without save's cap check: a
    delete that narrows a tag can leave a row over the cap, LATER of this check)."""
    out: dict[str, int] = {}
    for line in snap._emit_record_lines(ss)[0]:
        for tag in tags:
            if line.startswith(f"@{tag}: "):
                out[tag] = max(out.get(tag, 0), len(line.encode()))
    return out


def _stmt(rng: random.Random, ids: list[str]) -> list[str]:
    """One random batch: widening, narrowing, renames, row and tag removal, near-cap
    values. Mutate has no field removal; a refused batch's rollback removes the
    fields its first statement added."""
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
    if op == 2:  # a rename changes the nick on the row and its edge lines
        return [f"MATCH (n {{id: '{pick}'}}) SET n.id = 'P{rng.randrange(40)}'"]
    if op == 3:
        return [f"MATCH (n {{id: '{pick}'}}) SET n.role = '{role}'"]
    if op == 4:
        return [f"MATCH (n {{id: '{pick}'}}) DETACH DELETE n"]
    if op == 5:
        extra = f", {key}: '{val}'" if rng.random() < 0.3 else ""
        # NTE declares no id: each row holding one adds an id column to every row.
        if rng.random() < 0.4:
            extra += f", id: 'N{rng.randrange(6)}'"
        return [f"CREATE (:NTE {{title: 't{rng.randrange(9)}', body: '{role[:-40]}'{extra}}})"]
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
            hop = _reload(sid) if step == 25 else _copy(sid)
            replies.append(("hop", step, hop == sid))
            sid = hop
        replies.append(_mutate(sid, _stmt(rng, _ids(sid))))
        if check_index:
            ss = SessionStore(sid)
            got = _index_widest(ss)
            if got is not None:
                widest, unknown = got
                want = _saved_widest(ss, {"PRT", "NTE", "ZZT", "EDG"} - unknown)
                assert widest == want, step
    return replies


@pytest.mark.parametrize("seed", range(24))
def test_replies_equal_the_full_remeasure(memnet_temp, monkeypatch, seed):
    monkeypatch.setenv("MEMNET_MAX_LINE_BYTES", str(CAP))
    monkeypatch.setenv("MEMNET_MAX_VALUE_BYTES", str(CAP))
    # conftest sets MEMNET_DEBUG_SESSION_BYTES: every check also re-measures in
    # full and asserts the index agreed.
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
        replies.append(_mutate(sid, stmt, exact=True))
    assert replies[0] == replies[1]
    if refused:
        assert f"line_bytes {CAP + 1}/{CAP} PRT nick=P1" in replies[0][2]
    else:
        assert replies[0][0] == 0, replies[0]


def test_widening_write_on_a_large_tag_emits_only_the_rows_it_writes(memnet_temp, monkeypatch):
    monkeypatch.delenv("MEMNET_DEBUG_SESSION_BYTES")  # debug re-measures in full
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
        "MATCH (n {id: 'P9'}) DETACH DELETE n",  # narrow
        "MATCH (n {id: 'P2'}) DETACH DELETE n",  # back to the declared columns
    ):
        emitted.clear()
        reply = _mutate(sid, [stmt])
        assert reply[0] == 0, reply
        assert len(emitted) <= 4, (stmt, len(emitted))
