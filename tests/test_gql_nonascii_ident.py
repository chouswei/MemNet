"""Unquoted non-ASCII letters get a clean GQL parse error, not AssertionError.

The GraphGlot reserved-word quoting scan used ``str.isalpha`` (Unicode) to
spot an identifier start but matched it with ASCII ``_IDENT``, so a bare
``é`` crashed with ``@ERR: internal|AssertionError``. MemNet identifiers stay
ASCII (lowering ``_IDENT`` / ``_LABEL``); a bare non-ASCII letter is refused
with ``parse_error``, as any other unquoted junk (``§``) is. Quoted ``'é'``
values are unchanged.
"""

from __future__ import annotations

import pytest

from memnet.exceptions import MemNetError
from memnet.gql import ParseError, parse
from memnet.gql_parse_front import quote_reserved_idents
from memnet.in_process_engine import run_argv
from memnet.mutate_gate import MutateGate
from memnet.session import open_session

_MAP = ["SCHEMA FACT ; fields=id text"]

_BARE_NON_ASCII = [
    ("CREATE (:FACT {id: 'x2', text: é})", "@ERR: parse_error|unrecognised value near 'é}'|line 1"),
    (
        "CREATE (:FACT {id: 'x1', text: ''é00/''})",
        "@ERR: parse_error|Expected RIGHT_BRACE. Line 1, Col: 37.|line 1",
    ),
]


def _facts(ss) -> list[dict[str, str]]:
    return [dict(r.fields) for r in ss.store.list_records("FACT")]


def _cli_mutate(ss, stmt: str) -> dict:
    return run_argv(["mutate", "--stdin", "--session", ss.session_id], stdin=stmt + "\n")


@pytest.mark.parametrize(("stmt", "err"), _BARE_NON_ASCII)
def test_cli_mutate_bare_non_ascii_is_parse_error(stmt, err):
    ss = open_session(map_lines=_MAP)
    out = _cli_mutate(ss, stmt)
    assert out["exit_code"] == 1, out
    assert err in out["stderr"], out["stderr"]
    assert "internal" not in out["stderr"], out["stderr"]
    assert out["stdout"] == ""
    assert _facts(ss) == []


def test_cli_mutate_bare_non_ascii_matches_other_bare_junk():
    ss = open_session(map_lines=_MAP)
    junk = _cli_mutate(ss, "CREATE (:FACT {id: 'x3', text: §})")
    accent = _cli_mutate(ss, "CREATE (:FACT {id: 'x2', text: é})")
    assert junk["stderr"].startswith("@ERR: parse_error|unrecognised value near '§}'")
    assert accent["exit_code"] == junk["exit_code"] == 1
    assert accent["stderr"].replace("é", "§") == junk["stderr"]
    assert _facts(ss) == []


def test_cli_mutate_quoted_non_ascii_round_trips():
    ss = open_session(map_lines=_MAP)
    out = _cli_mutate(ss, "CREATE (:FACT {id: 'x4', text: 'é'})")
    assert out["exit_code"] == 0, out
    assert out["stdout"] == "CREATE (:FACT {id: 'x4', text: 'é'})\n"
    assert _facts(ss) == [{"id": "x4", "text": "é"}]


@pytest.mark.parametrize(
    "stmt",
    [
        "CREATE (:FACT {id: 'x2', text: é})",
        "CREATE (:FACT {id: 'x1', text: ''é00/''})",
        "CREATE (:FACT {id: 'x', text: abcé})",
        "CREATE (:FACT {é: 'x'})",
        "CREATE (:é {id: 'x'})",
        "CREATE (:Fé {id: 'x'})",
        "CREATE (:FACT {id: 'x', text: 中})",
    ],
)
def test_gate_refuses_bare_non_ascii_with_parse_error(stmt):
    ss = open_session(map_lines=_MAP)
    with pytest.raises(ParseError) as ei:
        parse(stmt)
    assert ei.value.code == "parse_error"
    with pytest.raises(MemNetError) as gi:
        MutateGate(ss).apply([stmt], mode="mutate")
    assert gi.value.code == "parse_error", gi.value.message
    assert _facts(ss) == []


@pytest.mark.parametrize(
    "text",
    [
        "CREATE (:FACT {id: 'x2', text: é})",
        "CREATE (:FACT {id: 'x1', text: ''é00/''})",
        "CREATE (:FACT {id: 'x', text: abcé})",
        "CREATE (:é {id: 'x'})",
        "CREATE (:FACT {id: 'é', text: 'café'})",
    ],
)
def test_quote_reserved_idents_passes_non_ascii_through(text):
    assert quote_reserved_idents(text) == text


def test_quote_reserved_idents_still_quotes_keywords_beside_non_ascii():
    text = "CREATE (:DEC {round: é, next: 'é'})"
    assert quote_reserved_idents(text) == "CREATE (:`DEC` {`round`: é, `next`: 'é'})"
