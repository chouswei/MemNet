"""Property: for every session mutate accepts, the emitted snapshot parses back to
the same values.

Save, persist, checkpoint and copy no longer re-parse what they emit (the full
check is ``MEMNET_DEBUG_SNAPSHOT_VERIFY=1``). This test is what holds the codec
to that: hypothesis drives public ``mutate`` with values built from whitespace,
line separators, pipes and escapes, at both payload edges, on declared and
undeclared columns, edges and deletes. After the batch, the text that
``snapshot_text`` emits (debug check off) is parsed into an unregistered store
and compared, row by row in write order, with what the session holds.
"""

from __future__ import annotations

import pytest
from hypothesis import HealthCheck, example, given, settings
from hypothesis import strategies as st

from memnet.gql import _escape_str
from memnet.in_process_engine import run_argv
from memnet.session import SessionStore
from memnet.snapshot import materialise_snapshot_text, snapshot_text

MAP = ("SCHEMA PRT ; fields=id name role", "SCHEMA DOC ; fields=title body")
# Characters str.strip(), the loader's \s and str.splitlines() treat specially,
# the payload separator and the escape character, plus plain text and literal
# escape sequences that must stay literal.
_ALPHA = [" ", "\t", "\xa0", "　", "\x1f", " ", "\x85", "\n", "\r", "\x0b"]
_ALPHA += ["|", "\\", "a", "x y", "\\x20", "\\u3000", "é", "中"]
VALUES = st.lists(st.sampled_from(_ALPHA), max_size=4).map("".join)
KEYS = st.sampled_from(["name", "role", "zz", "yy"])


def _q(value: str) -> str:
    return "'" + _escape_str(value) + "'"


@st.composite
def _statements(draw) -> list[str]:
    out: list[str] = []
    n = 0
    for _ in range(draw(st.integers(1, 8))):
        kind = draw(st.integers(0, 5))
        if kind == 0 or n == 0:
            n += 1
            props = {"id": f"P{n}", "name": draw(VALUES), "role": draw(VALUES)}
            for key in draw(st.lists(st.sampled_from(["zz", "yy"]), unique=True, max_size=2)):
                props[key] = draw(VALUES)
            body = ", ".join(f"{k}: {_q(v)}" for k, v in props.items())
            out.append(f"CREATE (:PRT {{{body}}})")
        elif kind == 1:
            out.append(f"CREATE (:DOC {{title: {_q(draw(VALUES))}, body: {_q(draw(VALUES))}}})")
        elif kind == 2:
            a, b = draw(st.integers(1, n)), draw(st.integers(1, n))
            out.append(
                f"MATCH (a:PRT {{id: 'P{a}'}}), (b:PRT {{id: 'P{b}'}}) "
                f"CREATE (a)-[:links {{note: {_q(draw(VALUES))}}}]->(b)"
            )
        elif kind == 3:
            out.append(f"MATCH (x:PRT {{id: 'P{draw(st.integers(1, n))}'}}) DETACH DELETE x")
        else:
            key, value = draw(KEYS), draw(VALUES)
            out.append(
                f"MATCH (x:PRT {{id: 'P{draw(st.integers(1, n))}'}}) SET x.{key} = {_q(value)}"
            )
    return out


def _values(store) -> list[tuple[str, dict[str, str]]]:
    """Rows in write order: tag and non-empty fields, edge ends as endpoint ids.

    A reload adds empty columns and mints an id for an id-less row; neither is a
    value mutate stored.
    """
    by_hid = store._by_hid
    rows = []
    for rid in store.write_order:
        rec = by_hid.get(rid)
        if rec is None:
            continue
        fields = {k: v for k, v in rec.fields.items() if v}
        if rec.tag == "DOC":
            fields.pop("id", None)
        for end in ("src", "dist"):
            if end in fields and fields[end] in by_hid:
                fields[end] = by_hid[fields[end]].fields.get("id", "")
        rows.append((rec.tag, fields))
    return rows


@pytest.fixture
def no_debug(monkeypatch):
    monkeypatch.delenv("MEMNET_DEBUG_SNAPSHOT_VERIFY", raising=False)


@settings(
    max_examples=150,
    deadline=None,
    derandomize=True,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
@given(_statements())
@example(["CREATE (:PRT {id: 'P1', name: 'a', role: 'r '})"])
@example(["CREATE (:DOC {title: ' t', body: 'b'})"])
@example(["CREATE (:PRT {id: 'P1', name: 'a', role: 'r', zz: '\\t'})"])
def test_emitted_snapshot_parses_back_to_the_accepted_values(memnet_temp, no_debug, statements):
    argv = ["session", "open", "--ttl", "60"]
    for line in MAP:
        argv += ["--map", line]
    sid = run_argv(argv)["stdout"].split("@SESSION:", 1)[1].split("|", 1)[0].strip()
    try:
        for statement in statements:
            run_argv(["mutate", "--stdin", "--session", sid], stdin=statement + "\n")
        ss = SessionStore(sid)
        text = snapshot_text(ss)
        assert _values(materialise_snapshot_text(text).store) == _values(ss.store)
    finally:
        run_argv(["session", "close", sid])
