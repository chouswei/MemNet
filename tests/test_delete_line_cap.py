"""A mutate batch that deletes rows runs the same line-cap check as a widening one.

Claim under test: deleting rows can narrow a tag's emitted columns (the last
undeclared column goes away), so a trailing-whitespace value in a plain row's
last declared column now needs a ``\\xHH`` escape and its line can pass
``MEMNET_MAX_LINE_BYTES``. Mutate refuses such a batch (``limit_exceeded``,
``line_bytes|n/cap <TAG> nick=<id>``, as for a widening write) and the store is
left as it was. A delete that leaves every row within the cap is still accepted,
and a delete-only batch is still never refused for the session byte budget
(MN-REQ-14.11).
"""

from __future__ import annotations

import random

import pytest

from memnet import snapshot as snap
from memnet.exceptions import MemNetError
from memnet.session import SessionStore
from memnet.snapshot import snapshot_text
from test_line_cap_widening_incremental import (
    CAP,
    _big,
    _copy,
    _ids,
    _mutate,
    _open,
    _reload,
    _stmt,
)

# role = x * L + " ": with an undeclared ``zz`` column the line ends in ``|`` and is
# 13 + L bytes; without it the last column's trailing space is escaped.
_FITS_WITH_ZZ = 106  # 120 bytes after the delete: exactly the cap


def _caps(monkeypatch) -> None:
    monkeypatch.setenv("MEMNET_MAX_LINE_BYTES", str(CAP))
    monkeypatch.setenv("MEMNET_MAX_VALUE_BYTES", str(CAP))


def _seed(role_len: int) -> str:
    """Row A holds the only ``zz`` key; row B's role ends in a space."""
    sid = _open()
    for stmt in (
        "CREATE (:PRT {id: 'A', name: 'a', role: 'r', zz: 'q'})",
        f"CREATE (:PRT {{id: 'B', name: 'b', role: '{'x' * role_len} '}})",
    ):
        assert _mutate(sid, [stmt])[0] == 0
    return sid


def _rows(sid: str) -> list[tuple]:
    store = SessionStore(sid).store
    return [(r.tag, tuple(r.fields.items())) for r in store._by_hid.values()]


def _saveable(sid: str) -> bool:
    try:
        snapshot_text(SessionStore(sid))
    except MemNetError:
        return False
    return True


DELETE_A = "MATCH (n {id: 'A'}) DETACH DELETE n"


@pytest.mark.parametrize("over", [1, 2])
def test_narrowing_delete_that_exposes_an_escape_is_refused_and_rolled_back(
    memnet_temp, monkeypatch, over
):
    _caps(monkeypatch)
    sid = _seed(_FITS_WITH_ZZ + over)
    before = _rows(sid)
    code, out, err = _mutate(sid, [DELETE_A], exact=True)
    assert code != 0, (out, err)
    assert f"line_bytes {CAP + over}/{CAP} PRT nick=B" in err, err
    assert _rows(sid) == before  # rolled back, row A still there
    assert _saveable(sid)


@pytest.mark.parametrize(("extra", "refused"), [(-1, False), (0, False), (1, True)])
def test_delete_boundary(memnet_temp, monkeypatch, extra, refused):
    _caps(monkeypatch)
    sid = _seed(_FITS_WITH_ZZ + extra)
    code, _out, err = _mutate(sid, [DELETE_A], exact=True)
    assert (code != 0) is refused, err
    assert _saveable(sid)
    assert any(r[1][0][1] == "A" for r in _rows(sid) if r[0] == "PRT") is refused


def test_delete_that_keeps_the_columns_stays_accepted(memnet_temp, monkeypatch):
    _caps(monkeypatch)
    sid = _seed(_FITS_WITH_ZZ + 1)
    # B is over the cap once zz is gone, but deleting B (not A) keeps zz.
    assert _mutate(sid, ["MATCH (n {id: 'B'}) DETACH DELETE n"])[0] == 0
    assert _saveable(sid)


def test_delete_of_the_over_cap_row_itself_is_accepted_after_a_widening(memnet_temp, monkeypatch):
    _caps(monkeypatch)
    sid = _seed(_FITS_WITH_ZZ + 1)
    # A second holder of zz: deleting A keeps the column, so B still fits.
    assert _mutate(sid, ["CREATE (:PRT {id: 'C', name: 'c', role: 'r', zz: 'q'})"])[0] == 0
    assert _mutate(sid, [DELETE_A])[0] == 0
    assert _saveable(sid)


def test_detach_delete_with_edges_is_refused_and_edges_come_back(memnet_temp, monkeypatch):
    _caps(monkeypatch)
    sid = _seed(_FITS_WITH_ZZ + 1)
    link = "MATCH (a {id: 'A'}), (b {id: 'B'}) CREATE (a)-[:owns {id: 'E1'}]->(b)"
    assert _mutate(sid, [link])[0] == 0
    before = _rows(sid)
    code, _out, err = _mutate(sid, [DELETE_A], exact=True)
    assert code != 0 and "line_bytes 121/120 PRT nick=B" in err, err
    assert _rows(sid) == before
    assert any(r[0] == "EDG" for r in _rows(sid))
    assert _saveable(sid)


def test_refused_on_a_copied_session(memnet_temp, monkeypatch):
    _caps(monkeypatch)
    sid = _copy(_seed(_FITS_WITH_ZZ + 1))
    before = _rows(sid)
    code, _out, err = _mutate(sid, [DELETE_A], exact=True)
    assert code != 0 and "line_bytes 121/120 PRT nick=B" in err, err
    assert _rows(sid) == before


def test_reloaded_session_declares_the_column_so_the_delete_is_accepted(memnet_temp, monkeypatch):
    # Save writes ``zz`` into the SCHEMA line, so after a reload deleting A does not
    # narrow the columns: B keeps its 120-byte line and the delete is not refused.
    _caps(monkeypatch)
    sid = _reload(_seed(_FITS_WITH_ZZ + 1))
    assert _mutate(sid, [DELETE_A])[0] == 0
    assert _saveable(sid)


def test_delete_only_batch_is_not_refused_for_the_byte_budget(memnet_temp, monkeypatch):
    _caps(monkeypatch)
    sid = _seed(20)
    ss = SessionStore(sid)
    # Lower the session budget below its use: a delete shrinks it and must pass.
    ss.meta.max_session_bytes = 10
    assert _mutate(sid, ["MATCH (n {id: 'B'}) DETACH DELETE n"])[0] == 0


def _delete_stmt(rng: random.Random, ids: list[str]) -> list[str]:
    """Near-boundary rows: undeclared-key holders, trailing-space roles, deletes."""
    pick = rng.choice(ids) if ids else "P0"
    op = rng.randrange(5)
    if op == 0:
        return [f"CREATE (:PRT {{id: 'P{rng.randrange(12)}', name: 'h', role: 'r', zz: 'q'}})"]
    if op == 1:
        role = "x" * rng.randint(_FITS_WITH_ZZ - 3, _FITS_WITH_ZZ + 2) + rng.choice((" ", ""))
        return [f"CREATE (:PRT {{id: 'P{rng.randrange(12)}', name: 'b', role: '{role}'}})"]
    if op == 2:
        return [f"MATCH (n {{id: '{pick}'}}) SET n.zz = 'q'"]
    return [f"MATCH (n {{id: '{pick}'}}) DETACH DELETE n"]


def _run(seed: int) -> list[tuple]:
    rng = random.Random(seed)
    sid = _open()
    replies = []
    for step in range(80):
        if step and step % 30 == 0:
            sid = _reload(sid) if step == 30 else _copy(sid)
        ids = _ids(sid)
        stmts = _delete_stmt(rng, ids) if rng.random() < 0.7 else _stmt(rng, ids)
        before = _rows(sid)
        reply = _mutate(sid, stmts)
        replies.append(reply)
        assert _saveable(sid), (seed, step, stmts, reply)  # accepted or refused
        if reply[0] != 0:
            assert _rows(sid) == before, (seed, step, stmts)
    return replies


@pytest.mark.parametrize("seed", range(24))
def test_fuzz_every_session_stays_saveable_and_refusals_roll_back(memnet_temp, monkeypatch, seed):
    _caps(monkeypatch)
    incremental = _run(seed)
    monkeypatch.delenv("MEMNET_DEBUG_SESSION_BYTES")
    monkeypatch.setattr(snap, "_widened_rows_fit", lambda *a, **k: False)
    full = _run(seed)  # the old full re-measure decides every column change
    assert incremental == full
    assert any("line_bytes" in r[2] for r in incremental), "no line refusal"


def test_delete_on_a_large_tag_emits_only_the_rows_it_must(memnet_temp, monkeypatch):
    monkeypatch.delenv("MEMNET_DEBUG_SESSION_BYTES")  # debug re-measures in full
    sid = _big(2_000, 10)
    assert _mutate(sid, ["MATCH (n {id: 'P2'}) SET n.zz = 'z '"])[0] == 0
    emitted: list[str] = []
    real = snap._emit_one_record_line

    def counted(ss, rec, *a):
        emitted.append(rec.hid)
        return real(ss, rec, *a)

    monkeypatch.setattr(snap, "_emit_one_record_line", counted)
    # Deleting the only zz holder narrows the tag; a plain delete keeps its columns.
    for stmt in (
        "MATCH (n {id: 'P5'}) DETACH DELETE n",
        "MATCH (n {id: 'P2'}) DETACH DELETE n",
        "MATCH (n {id: 'P6'}) DETACH DELETE n",
    ):
        emitted.clear()
        reply = _mutate(sid, [stmt])
        assert reply[0] == 0, reply
        assert len(emitted) <= 4, (stmt, len(emitted))
