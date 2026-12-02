"""The write-time session byte budget measures the bytes save writes, edge escapes included.

Snapshot emit writes whitespace at the two ends of a record payload as ``\\xHH`` or
``\\uHHHH`` (a trailing space costs 4 bytes). Claims:

- after every accepted write, live and after a reload, the incremental budget total
  equals the SCHEMA and record bytes of the saved file (seeded fuzz over declared and
  undeclared keys, first and last columns, id-less rows, key order, deletes);
- the budget refuses exactly one byte past the cap, with edge whitespace in the column
  that ends the line, including a reloaded SCHEMA that repeats a column;
- a write's budget check does not re-emit every row when an undeclared value ending in
  whitespace ends its tag's line.
"""

from __future__ import annotations

import random

import pytest

from memnet import snapshot
from memnet.gql import _escape_str
from memnet.in_process_engine import run_argv
from memnet.session import SessionStore
from memnet.session_bytes import incremental_total
from memnet.snapshot import load_snapshot_text, snapshot_text

MAPS = ("SCHEMA PRT ; fields=id name role", "SCHEMA DOC ; fields=title body")
UNDECLARED = ("zz", "yy", "xx")
ALPHA = ["a", "b", " ", "\t", "\xa0", "　", "\x1f", "\x85", "|", "\\", "\n", "x y", "-"]


def _open() -> str:
    argv = ["session", "open", "--ttl", "60"]
    for line in MAPS:
        argv += ["--map", line]
    out = run_argv(argv)
    assert out["exit_code"] == 0, out
    return out["stdout"].split("@SESSION:", 1)[1].split("|", 1)[0].strip()


def _q(value: str) -> str:
    return "'" + _escape_str(value) + "'"


def _mutate(sid: str, statement: str) -> dict:
    return run_argv(["mutate", "--stdin", "--session", sid], stdin=statement + "\n")


def _file_bytes(text: str) -> int:
    """UTF-8 bytes of the SCHEMA and record lines of a saved snapshot (MN-REQ-14.10)."""
    schema = [ln for ln in text.splitlines() if ln.startswith("SCHEMA ")]
    records = text[text.index("# records\n") + len("# records\n") :].splitlines()
    return sum(len(ln.encode("utf-8")) for ln in schema + records)


def _statement(rng: random.Random, n: int) -> tuple[str | None, int]:
    def val() -> str:
        return "".join(rng.choice(ALPHA) for _ in range(rng.randint(0, 4)))

    def row() -> str:
        return f"x:PRT {{id: 'P{rng.randint(1, n)}'}}"

    k = rng.randrange(8)
    if k == 0:
        n += 1
        return f"CREATE (:PRT {{id: 'P{n}', name: {_q(val())}, role: {_q(val())}}})", n
    if k == 1:
        n += 1
        extra = "".join(f", {key}: {_q(val())}" for key in rng.sample(UNDECLARED, 2))
        return f"CREATE (:PRT {{id: 'P{n}', name: {_q(val())}, role: {_q(val())}{extra}}})", n
    if k == 2:
        return f"CREATE (:DOC {{title: {_q(val())}, body: {_q(val())}}})", n
    if k == 3:
        key = rng.choice(UNDECLARED)
        return f"CREATE (:DOC {{title: {_q(val())}, body: {_q(val())}, {key}: {_q(val())}}})", n
    if n == 0:
        return None, n
    if k == 4:
        sets = ", ".join(f"x.{key} = {_q(val())}" for key in rng.sample(UNDECLARED, 2))
        return f"MATCH ({row()}) SET {sets}", n
    if k == 5:
        return f"MATCH ({row()}) DETACH DELETE x", n
    if k == 6 and n >= 2:
        return (
            f"MATCH (a:PRT {{id: 'P1'}}), (b:PRT {{id: 'P2'}}) "
            f"CREATE (a)-[:links {{note: {_q(val())}}}]->(b)",
            n,
        )
    key = rng.choice(["name", "role", *UNDECLARED])
    return f"MATCH ({row()}) SET x.{key} = {_q(val())}", n


@pytest.mark.parametrize("seed", range(30))
def test_budget_total_equals_the_saved_bytes_live_and_after_reload(memnet_temp, seed):
    rng = random.Random(seed)
    sid = _open()
    n = accepted = 0
    for _ in range(14):
        statement, n = _statement(rng, n)
        if statement is None or _mutate(sid, statement)["exit_code"] != 0:
            continue
        accepted += 1
        ss = SessionStore(sid)
        text = snapshot_text(ss)
        assert incremental_total(ss) == _file_bytes(text), statement
        reloaded = load_snapshot_text(text)
        assert incremental_total(reloaded) == _file_bytes(snapshot_text(reloaded)), statement
    assert accepted


# --- refusal exactly at the cap


def _twins(statements: list[str], reload: bool) -> tuple[str, str]:
    """Two sessions holding the same rows (reloaded from one save when ``reload``)."""
    sid = _open()
    for statement in statements:
        out = _mutate(sid, statement)
        assert out["exit_code"] == 0, out
    if not reload:
        other = _open()
        for statement in statements:
            assert _mutate(other, statement)["exit_code"] == 0
        return sid, other
    text = snapshot_text(SessionStore(sid))
    return load_snapshot_text(text).session_id, load_snapshot_text(text).session_id


SHAPES = {
    # An undeclared key ends PRT's line and its value ends in whitespace.
    "undeclared_last": (
        [
            "CREATE (:PRT {id: 'P1', name: 'n', role: 'r', zz: 'z　'})",
            "CREATE (:PRT {id: 'P2', name: ' n', role: 'r', yy: 'y', zz: 'q '})",
        ],
        False,
        "CREATE (:PRT {id: 'P3', name: 'n', role: 'r', zz: '\tz '})",
    ),
    # Save widened PRT with ``xx`` once per row; the reload declares ``xx xx``.
    "reloaded_repeated_column": (
        [
            "CREATE (:PRT {id: 'P1', name: 'n', role: 'r', xx: 'a '})",
            "CREATE (:PRT {id: 'P2', name: 'n', role: 'r', xx: 'b'})",
        ],
        True,
        "CREATE (:PRT {id: 'P3', name: 'n', role: 'r', xx: 'c '})",
    ),
    # Id-less tag: the first column takes the leading escape.
    "idless_first_and_undeclared_last": (
        ["CREATE (:DOC {title: '　t', body: 'b', zz: 'z '})"],
        False,
        "CREATE (:DOC {title: ' t', body: '', zz: '\xa0'})",
    ),
}


@pytest.mark.parametrize("shape", sorted(SHAPES))
def test_budget_refuses_exactly_one_byte_past_the_cap(memnet_temp, monkeypatch, shape):
    """Production mode (no debug recount): accepted at the saved size, refused one byte below."""
    monkeypatch.delenv("MEMNET_DEBUG_SESSION_BYTES", raising=False)
    setup, reload, write = SHAPES[shape]
    at_cap, below_cap = _twins(setup, reload)
    probe = _twins(setup, reload)[0]
    assert _mutate(probe, write)["exit_code"] == 0
    size = _file_bytes(snapshot_text(SessionStore(probe)))

    monkeypatch.setenv("MEMNET_MAX_SESSION_BYTES", str(size))
    out = _mutate(at_cap, write)
    assert out["exit_code"] == 0, out
    assert _file_bytes(snapshot_text(SessionStore(at_cap))) == size

    monkeypatch.setenv("MEMNET_MAX_SESSION_BYTES", str(size - 1))
    out = _mutate(below_cap, write)
    assert out["exit_code"] != 0
    assert f"@ERR: limit_exceeded|session_bytes {size}/{size - 1}" in out["stderr"]


# --- a write does not re-emit the session


def _lines_emitted_by_one_write(monkeypatch, rows: int) -> int:
    sid = _open()
    statements = [
        "CREATE (:PRT {id: 'P0', name: 'n', role: 'r', zz: 'z '})",
        *(f"CREATE (:PRT {{id: 'P{i}', name: 'n{i}', role: 'r'}})" for i in range(1, rows)),
    ]
    assert _mutate(sid, "\n".join(statements))["exit_code"] == 0
    calls = 0
    emit = snapshot._emit_one_record_line

    def counting(*args, **kwargs):
        nonlocal calls
        calls += 1
        return emit(*args, **kwargs)

    monkeypatch.setattr(snapshot, "_emit_one_record_line", counting)
    out = _mutate(sid, "MATCH (x:PRT {id: 'P1'}) SET x.name = 'm '")
    monkeypatch.setattr(snapshot, "_emit_one_record_line", emit)
    assert out["exit_code"] == 0, out
    return calls


def test_budget_check_cost_does_not_grow_with_the_session(memnet_temp, monkeypatch):
    """Undeclared ``zz`` ending in whitespace ends PRT's line: a one-row write emits
    the same number of lines in a 40-row and a 400-row session."""
    monkeypatch.delenv("MEMNET_DEBUG_SESSION_BYTES", raising=False)
    small = _lines_emitted_by_one_write(monkeypatch, 40)
    large = _lines_emitted_by_one_write(monkeypatch, 400)
    assert small == large
