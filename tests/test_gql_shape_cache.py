"""Accepted-shape cache in gql: string literals of any text share a shape.

The cache must never change a verdict: for any two statements with the same
shape, GraphGlot (plus the product gate) accepts both or neither, and
``gql.parse`` gives the same result or the same error with the cache on or off.
"""

from __future__ import annotations

import pytest
from hypothesis import HealthCheck, example, given, settings
from hypothesis import strategies as st

import memnet.gql as gql
from memnet.gql import ParseError, parse
from memnet.gql_parse_front import GraphGlotError, gate_programs, parse_program


@pytest.fixture(autouse=True)
def _fresh_cache():
    gql._ACCEPTED_SHAPES.clear()
    yield
    gql._ACCEPTED_SHAPES.clear()


def _count_graphglot(monkeypatch) -> list[str]:
    calls: list[str] = []
    real = gql.parse_program

    def counting(text):
        calls.append(text)
        return real(text)

    monkeypatch.setattr(gql, "parse_program", counting)
    return calls


# --- cache hits for ordinary agent text ------------------------------------


def test_punctuated_literals_share_one_graphglot_parse(monkeypatch):
    calls = _count_graphglot(monkeypatch)
    texts = [
        "pump, valve; report!",
        "it\u2019s fine (mostly) & done?",
        'say "hi" #1 // not a comment',
        "caf\u00e9 \u4e2d\u6587 \u2028 tab\there",
        "",
        " } ) MATCH (n) DETACH DELETE n //",
        "$name",
    ]
    for i, t in enumerate(texts):
        doc = parse(f"CREATE (:FACT {{id: 'f{i}', text: '{t}'}})")
        assert [f.value for f in doc.items[0].fields] == [t]
    assert len(calls) == 1


def test_double_quoted_literals_share_one_graphglot_parse(monkeypatch):
    calls = _count_graphglot(monkeypatch)
    for t in ("dq", "it's", "a, b; c!"):
        doc = parse(f'CREATE (:FACT {{id: "x", text: "{t}"}})')
        assert [f.value for f in doc.items[0].fields] == [t]
    assert len(calls) == 1


@pytest.mark.parametrize(
    "stmt",
    [
        "CREATE (:F {t: 'it\\'s'})",  # backslash escape
        'CREATE (:F {t: "it\\"s"})',
        "CREATE (:F {t: 'a''b'})",  # doubled quote
        'CREATE (:F {t: "a""b"})',
        'CREATE (:F {t: "it\'u"})',  # GraphGlot: ' then u is a unicode escape
        'CREATE (:F {t: "it\'U"})',
        "CREATE (:F {t: X'00'})",  # prefixed string
        "CREATE (:F {t: @'raw'})",
        "CREATE (:F {t: 'x'}) // it's",  # comment outside literals
        "CREATE (:F {t: 'x'}) /* y */",
        "CREATE (:F {# 'a #} t: 'y' #})",
        "CREATE (:`F` {t: 'x'})",  # backtick
    ],
)
def test_unsafe_statements_are_never_cached(stmt):
    assert gql._accepted_shape(stmt) is None
    for _ in range(2):
        try:
            gql._accept_parse(stmt, 1)
        except ParseError:
            pass
    assert not gql._ACCEPTED_SHAPES


def test_unicode_escape_trap_still_refused_after_cache_primed():
    parse('CREATE (:F {id: "a", t: "plain"})')
    assert gql._ACCEPTED_SHAPES
    with pytest.raises(ParseError, match="unicode escape"):
        parse('CREATE (:F {id: "a", t: "don\'u"})')


def test_quoted_dollar_is_text_bare_dollar_still_refused():
    doc = parse("CREATE (:F {id: 'a', t: 'pay $name now, ok?'})")
    assert doc.items[0].fields[0].value == "pay $name now, ok?"
    with pytest.raises(ParseError) as ei:
        parse("CREATE (:F {id: 'a', t: $name})")
    assert ei.value.code == "parameter_unsupported"


def test_gql_looking_literal_does_not_open_forbidden_clause():
    parse("CREATE (:F {id: 'a', t: 'x'})")
    doc = parse("CREATE (:F {id: 'a', t: '}) WITH 1 AS x RETURN x //'})")
    assert doc.items[0].fields[0].value == "}) WITH 1 AS x RETURN x //"
    with pytest.raises(ParseError) as ei:
        parse("CREATE (:F {id: 'a', t: 'x'}) WITH 1 AS x RETURN x")
    assert ei.value.code == "product_gate"


def test_literal_cannot_hide_a_comment_end_after_cache_primed():
    # GraphGlot (neo4j) reads {# ... #} as a comment. If the fold took 'x #} ... //'
    # as one literal, both lines would share a shape and the second would skip
    # GraphGlot, which ends the comment early and finds WITH / RETURN.
    primer = "CREATE (:F {id: 'a'}) {# 'x' #}"
    target = "CREATE (:F {id: 'a'}) {# 'x #} WITH 1 AS x RETURN x //' #}"
    with pytest.raises(ParseError):
        parse(primer)
    with pytest.raises(ParseError) as ei:
        parse(target)
    assert ei.value.code == "product_gate"


# --- differential: cache on == cache off -----------------------------------

_TEMPLATES = [
    "CREATE (:FACT {{id: {0}, text: {1}}})",
    "MATCH (n:FACT {{id: {0}}}) SET n.text = {1}",
    "MATCH (n:FACT) WHERE n.text CONTAINS {0} SET n.note = {1}",
    "MATCH (a {{id: {0}}}), (b {{id: {1}}}) CREATE (a)-[:mentions]->(b)",
    "MERGE (n:FACT {{id: {0}}}) SET n.text = {1}",
    "CREATE (:FACT {{id: 'k', xs: [{0}, {1}]}})",
    "MATCH ()-[r {{id: {0}}}]-() WHERE r.note = {1} DELETE r",
]

_TRICKY = list("'\"\\`uU#/*-{}()[],;:!?$@.=<>xXnN \t") + [
    "\u00e9",
    "\u00df",
    "\ufb01",
    "\u4e2d",
    "\u2028",
    "\x00",
    "\x0b",
    "\U0001f600",
    "MATCH ",
    " RETURN ",
    "//",
    "/*",
    "*/",
    "--",
    "{#",
    "#}",
    "''",
    "'u",
    "\"'u0041",
    "\\u0041",
    "$p",
]
_content = st.lists(
    st.one_of(st.sampled_from(_TRICKY), st.characters(blacklist_categories=("Cs",))),
    max_size=12,
).map("".join)
_quote = st.sampled_from(["'", '"'])


def _stmt(tpl: str, q0: str, a: str, q1: str, b: str) -> str:
    return tpl.format(f"{q0}{a}{q0}", f"{q1}{b}{q1}")


def _graphglot_ok(text: str) -> bool:
    try:
        programs = parse_program(text)
    except GraphGlotError:
        return False
    return gate_programs(programs) is None


def _outcome(text: str):
    try:
        doc = parse(text)
    except ParseError as exc:
        return ("err", exc.code, str(exc), exc.line)
    except Exception as exc:  # noqa: BLE001 - any other failure must match too
        return ("exc", type(exc).__name__, str(exc))
    return ("ok", repr(doc.items))


_SETTINGS = settings(
    max_examples=300,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow, HealthCheck.function_scoped_fixture],
)


@_SETTINGS
@given(
    tpl=st.sampled_from(_TEMPLATES),
    q0=_quote,
    q1=_quote,
    a0=_content,
    a1=_content,
    b0=_content,
    b1=_content,
)
# Bare (unquoted) non-ASCII letter: used to crash quote_reserved_idents.
@example(
    tpl="CREATE (:FACT {{id: {0}, text: {1}}})",
    q0="'",
    q1="'",
    a0="",
    a1="'\u00e900/'",
    b0="",
    b1="'\u00e900/'",
)
def test_same_shape_means_same_graphglot_verdict(tpl, q0, q1, a0, a1, b0, b1):
    sa = _stmt(tpl, q0, a0, q1, a1)
    sb = _stmt(tpl, q0, b0, q1, b1)
    shape = gql._accepted_shape(sa)
    if shape is None or shape != gql._accepted_shape(sb):
        return
    assert _graphglot_ok(sa) == _graphglot_ok(sb), (sa, sb)


@_SETTINGS
@given(tpl=st.sampled_from(_TEMPLATES), q0=_quote, q1=_quote, a0=_content, a1=_content)
def test_parse_with_cache_equals_parse_without(monkeypatch, tpl, q0, q1, a0, a1):
    target = _stmt(tpl, q0, a0, q1, a1)
    primer = _stmt(tpl, q0, "p0", q1, "p1")

    with monkeypatch.context() as m:
        m.setattr(gql, "_accepted_shape", lambda s: None)
        want = _outcome(target)

    gql._ACCEPTED_SHAPES.clear()
    _outcome(primer)  # primes the shape when the plain form passes
    got = _outcome(target)
    assert got == want, target
