"""Issue #348 / MN-REQ-14.15 / MN-VER-14-S15: WHERE size bound on every surface.

A WHERE of about 3000 nested parentheses or a 3000-term OR chain used to end in
``@ERR: internal|RecursionError``: the WHERE parser, its evaluators and GraphGlot
(mutate accept path) recurse. Every WHERE surface now takes at most
``WHERE_MAX_DEPTH`` (32) nested brackets and ``WHERE_MAX_TERMS`` (256)
AND / OR / NOT / XOR words, and refuses past that with ``where_too_complex``
before anything recursive runs. Surfaces: mutate (MATCH ... WHERE ... SET /
DELETE, inline and relationship WHERE), ``query typed-walk --where`` and the
bounded read ``query gql-read``.
"""

from __future__ import annotations

import re

import pytest

from memnet import gql
from memnet import gql_read as gr
from memnet import typed_walk as tw
from memnet.exceptions import MemNetError
from memnet.in_process_engine import run_argv
from memnet.mutate_gate import MutateGate
from memnet.session import open_session

DEPTH = 32
TERMS = 256

_MAP = [
    "SCHEMA ASK ; fields=id title",
    "SCHEMA T ; fields=id x y",
]

HIT = "n.x = '7'"


def _nested(depth: int, pred: str = HIT) -> str:
    return "(" * depth + pred + ")" * depth


def _chain(word: str, ops: int) -> str:
    """``ops`` AND / OR words; only the first term matches N1 (OR) or all repeat it (AND)."""
    if word == "OR":
        terms = [HIT] + [f"n.x = 'v{i}'" for i in range(ops)]
    else:
        terms = [HIT] * (ops + 1)
    return f" {word} ".join(terms)


def _nots(ops: int) -> str:
    """An even count of NOT keeps the predicate's sense."""
    assert ops % 2 == 0
    return "NOT " * ops + HIT


AT_BOUND = {
    "depth": _nested(DEPTH),
    "or_chain": _chain("OR", TERMS),
    "and_chain": _chain("AND", TERMS),
    "not_chain": _nots(TERMS),
    "both": _nested(DEPTH, _nots(TERMS - 2) + " OR n.x = 'v'"),
}

OVER_BOUND = {
    "depth": _nested(DEPTH + 1),
    "or_chain": _chain("OR", TERMS + 1),
    "and_chain": _chain("AND", TERMS + 1),
    "not_chain": _nots(TERMS + 2),
    "issue_parens_3000": _nested(3000),
    "issue_or_3000": _chain("OR", 3000),
    "list_depth": "'a' IN " + "[" * (DEPTH + 1) + "]" * (DEPTH + 1),
}


def _apply(ss, *stmts):
    return MutateGate(ss).apply(list(stmts), mode="mutate", allow_new_relation=True)


@pytest.fixture
def board(memnet_temp):
    """ASK A1; T nodes N1 (x=7) and N2 (x=3), each PART_OF A1 with edge k='7' / '3'."""
    ss = open_session(map_lines=list(_MAP))
    _apply(
        ss,
        "CREATE (:ASK {id: 'A1', title: 'claim'})",
        "CREATE (:T {id: 'N1', x: '7'})",
        "CREATE (:T {id: 'N2', x: '3'})",
    )
    for nid, k in (("N1", "7"), ("N2", "3")):
        _apply(
            ss,
            f"MATCH (a {{id: '{nid}'}}), (b {{id: 'A1'}}) "
            f"CREATE (a)-[:PART_OF {{id: 'E{nid}', k: '{k}'}}]->(b)",
        )
    return ss


def _state(ss):
    rows = [
        (r.hid, tuple(sorted(r.fields.items())))
        for tag in ("ASK", "T", "EDG")
        for r in ss.store.list_records(tag)
    ]
    return sorted(rows)


def _hits(ss) -> list[str]:
    return sorted(r.fields["id"] for r in ss.store.list_records("T") if r.fields.get("y") == "hit")


# ----- the bound itself --------------------------------------------------------------


def test_bounds_are_fixed():
    assert gql.WHERE_MAX_DEPTH == DEPTH
    assert gql.WHERE_MAX_TERMS == TERMS


@pytest.mark.parametrize("name", sorted(AT_BOUND))
def test_at_bound_parses(name):
    gql.check_where_size(AT_BOUND[name])
    assert gql.parse_where_clause(AT_BOUND[name]) is not None


@pytest.mark.parametrize("name", sorted(OVER_BOUND))
def test_over_bound_refused_before_parse(name):
    with pytest.raises(gql.ParseError) as ei:
        gql.parse_where_clause(OVER_BOUND[name])
    assert ei.value.code == "where_too_complex"


def test_refusal_names_the_bound():
    with pytest.raises(gql.ParseError) as deep:
        gql.check_where_size(_nested(40))
    assert str(deep.value) == "WHERE nesting depth 40 > 32"
    with pytest.raises(gql.ParseError) as long:
        gql.check_where_size(_chain("OR", 300))
    assert str(long.value) == "WHERE has 300 AND/OR/NOT/XOR > 256"


@pytest.mark.parametrize(
    "where",
    [
        "n.x = '" + "(" * 100 + "'",
        'n.x = "' + "[" * 100 + '"',
        "n.x = '" + " OR " * 300 + "'",
        "n.x = 'it''s " + " AND " * 300 + "'",
        " AND ".join(["n.or = 'a'"] * 2) + " OR n.Not = 'b'" * 100,
        "n.x CONTAINS '" + ")" * 50 + "(" * 50 + "'",
    ],
)
def test_quotes_and_names_do_not_count(where):
    gql.check_where_size(where)


def test_xor_counts_as_a_term():
    with pytest.raises(gql.ParseError) as ei:
        gql.check_where_size(" XOR ".join([HIT] * (TERMS + 2)))
    assert ei.value.code == "where_too_complex"


def test_statement_counts_from_the_where_keyword():
    # The node pattern's own parenthesis is not part of an inline WHERE's depth.
    gql.check_statement_where_size(f"MATCH (n:T WHERE {_nested(DEPTH)}) SET n.y = 'hit'")
    with pytest.raises(gql.ParseError):
        gql.check_statement_where_size(f"MATCH (n:T WHERE {_nested(DEPTH + 1)}) SET n.y = 'hit'")
    # Brackets after the WHERE ends (a SET map) are not the WHERE's.
    deep_map = "{k: " + "[" * 40 + "]" * 40 + "}"
    gql.check_statement_where_size(f"MATCH (n:T) WHERE {HIT} SET n += {deep_map}")
    # Two WHEREs are bounded one by one.
    two = f"MATCH (a:T WHERE {_chain('AND', 200)}), (b:T WHERE {_chain('AND', 200)}) SET a.y = 'x'"
    gql.check_statement_where_size(two)


# ----- mutate --------------------------------------------------------------------------


@pytest.mark.parametrize("name", sorted(AT_BOUND))
def test_mutate_at_bound_filters(board, name):
    _apply(board, f"MATCH (n:T) WHERE {AT_BOUND[name]} SET n.y = 'hit'")
    assert _hits(board) == ["N1"]


@pytest.mark.parametrize("name", sorted(OVER_BOUND))
@pytest.mark.parametrize("verb", ["SET n.y = 'hit'", "DETACH DELETE n"])
def test_mutate_over_bound_refused(board, name, verb):
    before = _state(board)
    with pytest.raises(MemNetError) as ei:
        _apply(board, f"MATCH (n:T) WHERE {OVER_BOUND[name]} {verb}")
    assert ei.value.code == "where_too_complex", ei.value.message
    assert _state(board) == before


def test_mutate_inline_where_bound(board):
    _apply(board, f"MATCH (n:T WHERE {_nested(DEPTH)}) SET n.y = 'hit'")
    assert _hits(board) == ["N1"]
    before = _state(board)
    with pytest.raises(MemNetError) as ei:
        _apply(board, f"MATCH (n:T WHERE {_nested(DEPTH + 1)}) SET n.y = 'miss'")
    assert ei.value.code == "where_too_complex"
    assert _state(board) == before


def test_mutate_relationship_where_bound(board):
    at = _nested(DEPTH, "r.k = '7'")
    _apply(board, f"MATCH ()-[r:PART_OF]-() WHERE {at} SET r.k = '8'")
    before = _state(board)
    over = _nested(DEPTH + 1, "r.k = '8'")
    for verb in ("SET r.k = '9'", "DELETE r"):
        with pytest.raises(MemNetError) as ei:
            _apply(board, f"MATCH ()-[r:PART_OF]-() WHERE {over} {verb}")
        assert ei.value.code == "where_too_complex"
    assert _state(board) == before


@pytest.mark.parametrize("name", ["issue_parens_3000", "issue_or_3000"])
def test_mutate_cli_named_refusal_not_internal(board, name):
    before = _state(board)
    out = run_argv(
        ["mutate", "--stdin", "--session", board.session_id],
        stdin=f"MATCH (n:T) WHERE {OVER_BOUND[name]} SET n.y = 'hit'\n",
    )
    assert out["exit_code"] != 0, out
    assert "@ERR: where_too_complex|" in out["stderr"], out["stderr"]
    assert "internal" not in out["stderr"]
    assert "RecursionError" not in out["stderr"]
    assert _state(board) == before


# ----- query typed-walk --where -----------------------------------------------------


def _walk_cli(ss, where: str) -> dict:
    return run_argv(
        [
            "query",
            "typed-walk",
            "--from",
            "A1",
            "--type",
            "PART_OF",
            "--dir",
            "in",
            "--where",
            where,
            "--session",
            ss.session_id,
        ]
    )


@pytest.mark.parametrize("name", sorted(AT_BOUND))
def test_typed_walk_at_bound_filters(board, name):
    res = tw.typed_walk(
        board.store, start="A1", relation="PART_OF", direction="in", where=AT_BOUND[name]
    )
    assert [p.end.fields["id"] for p in res.paths] == ["N1"]
    out = _walk_cli(board, AT_BOUND[name])
    assert out["exit_code"] == 0, out["stderr"]
    assert out["stdout"].count("@PATH: ") == 1


@pytest.mark.parametrize("name", sorted(OVER_BOUND))
def test_typed_walk_over_bound_refused(board, name):
    with pytest.raises(MemNetError) as ei:
        tw.typed_walk(
            board.store, start="A1", relation="PART_OF", direction="in", where=OVER_BOUND[name]
        )
    assert ei.value.code == "where_too_complex"
    out = _walk_cli(board, OVER_BOUND[name])
    assert out["exit_code"] != 0
    assert "@ERR: where_too_complex|" in out["stderr"], out["stderr"]
    assert "internal" not in out["stderr"]
    assert "@PATH" not in out["stdout"]


# ----- query gql-read ------------------------------------------------------------------


def _read_text(where: str) -> str:
    return f"MATCH (n:T) WHERE {where} RETURN n.id AS id LIMIT 10"


def _read(ss, text: str) -> gr.ReadResult:
    from memnet.cli import _read_tag_of

    return gr.bounded_read(ss.store, text, tag_of=_read_tag_of(ss), session_id=ss.session_id)


@pytest.mark.parametrize("name", sorted(AT_BOUND))
def test_gql_read_at_bound_filters(board, name):
    res = _read(board, _read_text(AT_BOUND[name]))
    assert [list(r) for r in res.rows] == [["N1"]]
    out = run_argv(
        ["query", "gql-read", "--query", _read_text(AT_BOUND[name]), "--session", board.session_id]
    )
    assert out["exit_code"] == 0, out["stderr"]
    assert out["stdout"].count("@ROW: ") == 1


@pytest.mark.parametrize("name", sorted(OVER_BOUND))
def test_gql_read_over_bound_refused(board, name):
    with pytest.raises(MemNetError) as ei:
        _read(board, _read_text(OVER_BOUND[name]))
    assert ei.value.code == "where_too_complex"
    out = run_argv(
        [
            "query",
            "gql-read",
            "--query",
            _read_text(OVER_BOUND[name]),
            "--session",
            board.session_id,
        ]
    )
    assert out["exit_code"] != 0
    assert "@ERR: where_too_complex|" in out["stderr"], out["stderr"]
    assert "internal" not in out["stderr"]
    assert "@ROW" not in out["stdout"]


# ----- non-ASCII letters outside quotes: the scanner skips them -----------------------
# Refusal codes are master's (before the size scanner existed): the downstream parser
# decides, the scanner never raises an internal error.

NON_ASCII_MUTATE = [
    ("MATCH (n:T) WHERE n.é = 1 SET n.x = 1", "unsupported_predicate"),
    ("MATCH (n:T) WHERE n.名 = 1 SET n.x = 1", "unsupported_predicate"),
    ("MATCH (n:Café) WHERE n.a = 1 SET n.x = 1", "parse_error"),
    ("MATCH (n:T) WHERE n.a = 1 SET n.é = 1", "parse_error"),
]
NON_ASCII_WHERE = ["n.é = 1", "n.名 = 1", "n.x = '7' AND n.é = 1"]


@pytest.mark.parametrize(("stmt", "code"), NON_ASCII_MUTATE)
def test_mutate_non_ascii_refused_like_master(board, stmt, code):
    before = _state(board)
    with pytest.raises(MemNetError) as ei:
        _apply(board, stmt)
    assert ei.value.code == code, ei.value.message
    assert _state(board) == before


@pytest.mark.parametrize("where", NON_ASCII_WHERE)
def test_typed_walk_and_gql_read_non_ascii_refused_like_master(board, where):
    with pytest.raises(MemNetError) as ei:
        tw.typed_walk(board.store, start="A1", relation="PART_OF", direction="in", where=where)
    assert ei.value.code == "unsupported_predicate"
    with pytest.raises(MemNetError) as ei:
        _read(board, _read_text(where))
    assert ei.value.code == "unsupported_predicate"


def test_check_where_size_skips_non_ascii():
    gql.check_where_size("é = 1")
    gql.check_where_size("n.名 = 1 AND n.é = 2")
    gql.check_statement_where_size("MATCH (n:Café) WHERE n.a = 1 SET n.é = 1")


def test_non_ascii_cli_named_refusal_not_internal(board):
    before = _state(board)
    out = run_argv(
        ["mutate", "--stdin", "--session", board.session_id],
        stdin="MATCH (n:T) WHERE n.é = 1 SET n.x = 1\n",
    )
    assert out["exit_code"] != 0, out
    assert "@ERR: unsupported_predicate|" in out["stderr"], out["stderr"]
    assert "internal" not in out["stderr"]
    assert "AssertionError" not in out["stderr"]
    assert _state(board) == before


# ----- GraphGlot never parses a WHERE body ------------------------------------------------
# GraphGlot backtracks: about 2.5x slower per bracket level (8 s at 7 levels) and
# ~8 ms per AND / OR. Its accept parse gets each WHERE body as ``true``; our own
# parser honours or refuses the WHERE (MN-REQ-03.4).


@pytest.fixture
def graphglot_spy(monkeypatch):
    """Record each text GraphGlot is asked to parse; fail at once on a real WHERE body.

    The real parse backtracks without bound on a deep WHERE, so a regression would
    hang the suite instead of failing (#354). The spy stops it before that.
    """
    seen: list[str] = []
    real = gql.parse_program

    def spy(text):
        seen.append(text)
        if re.search(r"WHERE(?!\s+true\b)", text):
            pytest.fail(f"GraphGlot was given a WHERE body: {text[:120]!r}")
        return real(text)

    monkeypatch.setattr(gql, "parse_program", spy)
    gql._ACCEPTED_SHAPES.clear()
    yield seen
    gql._ACCEPTED_SHAPES.clear()


def test_graphglot_sees_where_as_true(board, graphglot_spy):
    _apply(
        board,
        f"MATCH (n:T WHERE {_nested(DEPTH)}) SET n.y = 'hit'",
        f"MATCH (n:T) WHERE n.x STARTS WITH 'q' OR {_nested(DEPTH)} SET n.y = 'hit2'",
    )
    ys = {r.fields["id"]: r.fields.get("y", "") for r in board.store.list_records("T")}
    assert ys == {"N1": "hit2", "N2": ""}
    assert len(graphglot_spy) == 2, graphglot_spy
    for text in graphglot_spy:
        assert "n.x" not in text and "WHERE true" in text, text


def test_graphglot_gets_true_for_each_where(graphglot_spy):
    gql._accept_parse(
        f"MATCH (a:T WHERE {_nested(8)}), (b:T WHERE {_chain('OR', 5)}) "
        f"WHERE {_chain('AND', 5)} SET a.y = 'x'",
        1,
    )
    assert len(graphglot_spy) == 1
    assert graphglot_spy[0].count("WHERE true") == 3, graphglot_spy[0]


def test_over_bound_statement_refused_without_graphglot(graphglot_spy):
    for where in (_nested(DEPTH + 1), _chain("OR", TERMS + 1)):
        with pytest.raises(gql.ParseError) as ei:
            gql._accept_parse(f"MATCH (n:T) WHERE {where} SET n.y = 'hit'", 1)
        assert ei.value.code == "where_too_complex"
    assert graphglot_spy == []


# ----- comments: skipped by the size scan, still refused by the WHERE parser (#353) ------

COMMENT_UNDER_BOUND = [
    "n.x = '7' /* ' */",
    "n.x = '7' /* \" */",
    "/* " + "(" * 100 + " */ n.x = '7'",
    "/* " + "[" * 100 + " */ n.x = '7'",
    "n.x = '7' /* " + " OR " * 300 + " */",
    "n.x = '7' // " + " AND " * 300,
    "n.x = '7' // '\n",
    "n.x = '7' // (((((" + "(" * 100,
    "n.x = '7' /* never closed ' " + "(" * 100,
    "/* ' */ " + _nested(DEPTH),
    "/* ' */ " + _chain("OR", TERMS),
]


@pytest.mark.parametrize("where", COMMENT_UNDER_BOUND)
def test_comment_contents_do_not_count(where):
    gql.check_where_size(where)


@pytest.mark.parametrize("where", COMMENT_UNDER_BOUND)
def test_comment_still_refused_by_where_parser(where):
    with pytest.raises(gql.ParseError) as ei:
        gql.parse_where_clause(where)
    assert ei.value.code == "unsupported_predicate"


@pytest.mark.parametrize(
    "where",
    [
        "/* ' */ " + _nested(DEPTH + 1),
        "/* ' */ " + _chain("OR", TERMS + 1),
        "// '\n" + _chain("AND", TERMS + 1),
        '/* " */ ' + _nested(DEPTH + 1),
    ],
)
def test_comment_quote_does_not_hide_an_over_bound_where(where):
    with pytest.raises(gql.ParseError) as ei:
        gql.check_where_size(where)
    assert ei.value.code == "where_too_complex"


def test_comment_quote_does_not_shift_statement_span(graphglot_spy):
    over = _chain("OR", TERMS + 1)
    for stmt in (
        f"/* ' */ MATCH (n:T) WHERE {over} SET n.y = 'hit'",
        f"MATCH (n:T) // '\nWHERE {over} SET n.y = 'hit'",
        f"MATCH (n:T) WHERE {over} /* ' */ SET n.y = 'hit'",
    ):
        with pytest.raises(gql.ParseError) as ei:
            gql.check_statement_where_size(stmt)
        assert ei.value.code == "where_too_complex", stmt
    assert graphglot_spy == []


def test_comment_with_where_word_opens_no_span():
    gql.check_statement_where_size(f"/* WHERE {_chain('OR', 300)} */ MATCH (n:T) SET n.y = 'x'")


def test_mutate_comment_in_where_refused_and_writes_nothing(board):
    before = _state(board)
    with pytest.raises(MemNetError) as ei:
        _apply(board, "MATCH (n:T) WHERE n.x = '7' /* ' */ SET n.y = 'hit'")
    assert ei.value.code == "unsupported_predicate", ei.value.message
    assert _state(board) == before


# ----- -- line comments (#359) ------

DASH_UNDER_BOUND = [
    "n.x = '7' -- " + " OR " * 300,
    "n.x = '7' -- " + " AND " * 300,
    "n.x = '7' -- " + "(" * 100,
    "n.x = '7' -- " + "[" * 100,
    "n.x = '7' --" + "{" * 100,
    "n.x = '7' -- '\n",
    "-- " + "(" * 100 + "\nn.x = '7'",
    "-- ' \n" + _nested(DEPTH),
    "-- ' \n" + _chain("OR", TERMS),
]


@pytest.mark.parametrize("where", DASH_UNDER_BOUND)
def test_dashdash_comment_contents_do_not_count(where):
    gql.check_where_size(where)


@pytest.mark.parametrize("where", DASH_UNDER_BOUND)
def test_dashdash_comment_still_refused_by_where_parser(where):
    with pytest.raises(gql.ParseError) as ei:
        gql.parse_where_clause(where)
    assert ei.value.code == "unsupported_predicate"


def test_dashdash_in_string_is_not_a_comment():
    over = _chain("OR", TERMS + 1)
    for where in (f"n.x = '--' AND {over}", f'n.x = "--" AND {over}', f"n.`--` = 1 AND {over}"):
        with pytest.raises(gql.ParseError) as ei:
            gql.check_where_size(where)
        assert ei.value.code == "where_too_complex", where
    gql.check_where_size("n.x = '-- (((((' " + " AND n.y = 1" * 3)


@pytest.mark.parametrize(
    "where",
    [
        "-- ' \n" + _nested(DEPTH + 1),
        "-- ' \n" + _chain("OR", TERMS + 1),
        "n.x = 1 -- c\nAND " + _chain("OR", TERMS + 1),
        "-- one\n-- two\n" + _chain("AND", TERMS + 1),
    ],
)
def test_dashdash_comment_does_not_hide_an_over_bound_where(where):
    with pytest.raises(gql.ParseError) as ei:
        gql.check_where_size(where)
    assert ei.value.code == "where_too_complex"


def test_dashdash_edge_pattern_hides_no_where(graphglot_spy):
    over = _chain("OR", TERMS + 1)
    for stmt in (
        f"MATCH (a:T)--(b:T) WHERE {over} SET a.y = 'hit'",
        f"MATCH (a:T)<--(b:T) WHERE {over} SET a.y = 'hit'",
        f"MATCH (a:T)-->(b:T) WHERE {over} SET a.y = 'hit'",
        f"MATCH (a:T)-- (b:T) WHERE {over} SET a.y = 'hit'",
    ):
        with pytest.raises(gql.ParseError) as ei:
            gql.check_statement_where_size(stmt)
        assert ei.value.code == "where_too_complex", stmt
    assert graphglot_spy == []


def test_dashdash_comment_does_not_shift_statement_span():
    over = _chain("OR", TERMS + 1)
    stmt = f"MATCH (n:T) WHERE n.x = '7' -- ' ((\n AND {over} SET n.y = 'hit'"
    with pytest.raises(gql.ParseError) as ei:
        gql.check_statement_where_size(stmt)
    assert ei.value.code == "where_too_complex"


def test_mutate_dashdash_comment_refused_and_writes_nothing(board):
    before = _state(board)
    with pytest.raises(MemNetError) as ei:
        _apply(board, "MATCH (n:T) WHERE n.x = '7' -- ((((\n SET n.y = 'hit'")
    assert ei.value.code == "unsupported_predicate", ei.value.message
    assert _state(board) == before


@pytest.mark.parametrize(
    "stmt",
    [
        f"MATCH (n:T) WHERE {HIT} RETURN n",
        f"MATCH (n:T) WHERE {HIT} WITH n SET n.y = 'hit'",
        "MATCH (n:T) WHERE n.x STARTS WITH '7' WITH n SET n.y = 'hit'",
        f"MATCH (n:T) WHERE {HIT} UNWIND [1] AS k SET n.y = 'hit'",
    ],
)
def test_product_gate_still_sees_clauses_after_where(board, stmt):
    before = _state(board)
    with pytest.raises(MemNetError) as ei:
        _apply(board, stmt)
    assert ei.value.code == "product_gate", ei.value.message
    assert _state(board) == before


@pytest.mark.parametrize(
    "where",
    [
        "n.x = ",
        "n.x = '7' AND",
        "(n.x = '7'",
        "n.x == '7'",
        "count(n) > 1",
        "EXISTS { MATCH (m) WHERE m.x = '7' }",
    ],
)
def test_bad_where_still_refused_without_graphglot(board, where):
    before = _state(board)
    with pytest.raises(MemNetError) as ei:
        _apply(board, f"MATCH (n:T) WHERE {where} SET n.y = 'hit'")
    assert ei.value.code != "internal", ei.value.message
    assert _state(board) == before
