"""Issue #341 / MN-REQ-14.14: bounded GQL read (RETURN, count, ORDER BY, LIMIT).

``memnet query gql-read --query "MATCH ... [WHERE ...] RETURN ... [ORDER BY ...]
LIMIT n"`` and MCP ``gql_read``. Engine: ``memnet.gql_read.bounded_read``.
Covers the Datumleaf ask (spec records for parameter X under condition Y,
ordered by value), joins of two node sets, property-to-property WHERE, the
refusals, the candidate-read budget, the reply-byte cap and cursor paging.
"""

from __future__ import annotations

import asyncio
import json

import pytest

from memnet import gql_read as gr
from memnet.exceptions import MemNetError
from memnet.in_process_engine import run_argv
from memnet.mutate_gate import MutateGate
from memnet.session import open_session

_MAP = [
    "SCHEMA SPEC ; fields=id value unit lo hi",
    "SCHEMA PARAM ; fields=id name",
    "SCHEMA COND ; fields=id temp",
]
# id, value, parameter, condition, lo, hi
_SPECS = (
    ("S1", "3.5", "X", "Y", "1", "4"),
    ("S2", "10", "X", "Y", "11", "20"),
    ("S3", "2", "X", "W", "1", "3"),
    ("S4", "7", "Z", "Y", "1", "9"),
    ("S5", "", "X", "Y", "0", "1"),
)


def _apply(ss, *stmts):
    return MutateGate(ss).apply(list(stmts), mode="mutate", allow_new_relation=True)


@pytest.fixture
def specs(memnet_temp):
    ss = open_session(map_lines=list(_MAP))
    _apply(
        ss,
        "CREATE (:PARAM {id: 'X', name: 'vout'})",
        "CREATE (:PARAM {id: 'Z', name: 'iq'})",
        "CREATE (:COND {id: 'Y', temp: '25'})",
        "CREATE (:COND {id: 'W', temp: '85'})",
        *(
            f"CREATE (:SPEC {{id: '{s}', value: '{v}', unit: 'V', lo: '{lo}', hi: '{hi}'}})"
            for s, v, _p, _c, lo, hi in _SPECS
        ),
    )
    for s, _v, p, c, _lo, _hi in _SPECS:
        _apply(
            ss,
            f"MATCH (a {{id: '{s}'}}), (b {{id: '{p}'}}) CREATE (a)-[:FOR_PARAM]->(b)",
            f"MATCH (a {{id: '{s}'}}), (b {{id: '{c}'}}) "
            f"CREATE (a)-[:underCond {{note: 'n{s}'}}]->(b)",
        )
    return ss


def _tag_of(ss):
    from memnet.cli import _read_tag_of

    return _read_tag_of(ss)


def _read(ss, text: str, **kw) -> gr.ReadResult:
    return gr.bounded_read(ss.store, text, tag_of=_tag_of(ss), session_id=ss.session_id, **kw)


def _rows(ss, text: str, **kw) -> list[dict]:
    res = _read(ss, text, **kw)
    return [dict(zip(res.columns, row, strict=True)) for row in res.rows]


def _refused(ss, code: str, text: str) -> MemNetError:
    with pytest.raises(MemNetError) as ei:
        _read(ss, text)
    assert ei.value.code == code, (text, ei.value.code, ei.value.message)
    return ei.value


def _cli(ss, *args: str) -> dict:
    return run_argv(["query", "gql-read", *args, "--session", ss.session_id])


# ----- the Datumleaf ask ---------------------------------------------------------


def test_specs_for_parameter_under_condition_ordered_by_value(specs):
    rows = _rows(
        specs,
        "MATCH (s:Spec)-[:forParam]->(:Param {id: 'X'}), (s)-[:underCond]->(:Cond {id: 'Y'}) "
        "RETURN s.id AS spec, s.value AS value ORDER BY value LIMIT 10",
    )
    # numbers order numerically ('3.5' < '10'), a missing value is null and last
    assert rows == [
        {"spec": "S1", "value": "3.5"},
        {"spec": "S2", "value": "10"},
        {"spec": "S5", "value": None},
    ]


def test_order_by_desc_reverses_and_puts_missing_first(specs):
    rows = _rows(
        specs,
        "MATCH (s:Spec)-[:FOR_PARAM]->(:Param {id: 'X'}) "
        "RETURN s.id ORDER BY s.value DESC LIMIT 10",
    )
    assert [r["s.id"] for r in rows] == ["S5", "S2", "S1", "S3"]


def test_order_by_a_property_not_returned_and_two_keys(specs):
    rows = _rows(
        specs,
        "MATCH (s:Spec)-[:underCond]->(c:Cond) RETURN s.value, c.temp "
        "ORDER BY c.temp DESC, s.lo LIMIT 10",
    )
    assert [r["c.temp"] for r in rows] == ["85", "25", "25", "25", "25"]
    assert rows[0]["s.value"] == "2"


# ----- count and grouping --------------------------------------------------------


def test_count_groups_by_the_other_items(specs):
    rows = _rows(
        specs,
        "MATCH (s:Spec)-[:forParam]->(p:Param) RETURN p.name AS param, count(*) AS n "
        "ORDER BY n DESC LIMIT 5",
    )
    assert rows == [{"param": "vout", "n": 4}, {"param": "iq", "n": 1}]


def test_count_forms(specs):
    rows = _rows(
        specs,
        "MATCH (s:Spec) RETURN count(*) AS n, count(s) AS ns, count(s.value) AS valued, "
        "count(DISTINCT s.unit) AS units LIMIT 1",
    )
    assert rows == [{"n": 5, "ns": 5, "valued": 4, "units": 1}]


def test_count_with_no_match_is_one_zero_row_and_grouped_is_none(specs):
    assert _rows(specs, "MATCH (s:Spec {unit: 'A'}) RETURN count(*) AS n LIMIT 1") == [{"n": 0}]
    assert _rows(specs, "MATCH (s:Spec {unit: 'A'}) RETURN s.lo, count(*) LIMIT 5") == []


def test_order_by_count_expression_any_spelling(specs):
    rows = _rows(
        specs,
        "MATCH (c:Cond)<-[:underCond]-(s:Spec) RETURN c.temp, count(s) ORDER BY COUNT( s ) LIMIT 5",
    )
    assert rows == [{"c.temp": "85", "count(s)": 1}, {"c.temp": "25", "count(s)": 4}]


def test_distinct_rows(specs):
    assert _rows(specs, "MATCH (s:Spec) RETURN DISTINCT s.unit LIMIT 5") == [{"s.unit": "V"}]


# ----- property-to-property WHERE --------------------------------------------------


def test_where_property_to_property_on_one_node(specs):
    rows = _rows(specs, "MATCH (s:Spec) WHERE s.value > s.lo RETURN s.id ORDER BY s.lo LIMIT 10")
    # S2 (10 > 11) fails; S5 has no value, so the comparison is unknown
    assert sorted(r["s.id"] for r in rows) == ["S1", "S3", "S4"]


def test_join_two_node_sets_on_equal_properties(specs):
    rows = _rows(
        specs,
        "MATCH (a:Spec), (b:Spec) WHERE a.lo = b.lo AND a.value < b.value "
        "RETURN a.id, b.id ORDER BY a.value, b.value LIMIT 10",
    )
    assert [(r["a.id"], r["b.id"]) for r in rows] == [("S3", "S1"), ("S3", "S4"), ("S1", "S4")]


def test_join_uses_a_hash_index_not_the_cross_product(specs, monkeypatch):
    # 5 candidates indexed + 5 scanned + 3 probe hits each <= 5*5 pairs
    res = _read(specs, "MATCH (a:Spec), (b:Spec) WHERE a.lo = b.lo RETURN a.id, b.id LIMIT 50")
    assert len(res.rows) == 3 * 3 + 2  # lo=1: S1,S3,S4 (9 pairs); S2, S5 with themselves
    assert res.examined < 25


def test_number_against_text_property_is_unknown(memnet_temp):
    ss = open_session(map_lines=["SCHEMA T ; fields=id a b"])
    _apply(
        ss,
        "CREATE (:T {id: 't1', a: '5', b: 'x'})",
        "CREATE (:T {id: 't2', a: 'abc', b: 'abd'})",
        "CREATE (:T {id: 't3', a: '2', b: '10'})",
    )
    rows = _rows(ss, "MATCH (t:T) WHERE t.a < t.b RETURN t.id LIMIT 5")
    # t2: text < text; t3: 2 < 10 as numbers (as text '2' > '10'); t1: number vs text
    assert sorted(r["t.id"] for r in rows) == ["t2", "t3"]
    rows = _rows(ss, "MATCH (t:T) WHERE NOT t.a < t.b RETURN t.id LIMIT 5")
    assert rows == []  # t1 is unknown both ways


def test_property_on_the_right_stays_refused_on_other_surfaces(specs):
    with pytest.raises(MemNetError) as ei:
        _apply(specs, "MATCH (s:SPEC) WHERE s.lo < s.hi SET s.unit = 'mV'")
    assert ei.value.code == "unsupported_predicate"
    out = run_argv(
        [
            "query",
            "typed-walk",
            "--from",
            "S1",
            "--type",
            "forParam",
            "--where",
            "n.name = n.id",
            "--session",
            specs.session_id,
        ]
    )
    assert out["exit_code"] != 0 and "@ERR: unsupported_predicate|" in out["stderr"]


def test_regex_against_a_property_is_refused(specs):
    q = "MATCH (s:Spec) WHERE s.id =~ s.unit RETURN s.id LIMIT 1"
    _refused(specs, "unsupported_predicate", q)


def test_range_against_an_id_property_is_refused(specs):
    _refused(specs, "unsupported_predicate", "MATCH (s:Spec) WHERE s.lo < s.id RETURN s.lo LIMIT 1")


# ----- relationships ---------------------------------------------------------------


def test_relationship_properties_and_directions(specs):
    rows = _rows(
        specs,
        "MATCH (c:Cond {id: 'W'})<-[r:underCond]-(s) RETURN s.id, r.note LIMIT 5",
    )
    assert rows == [{"s.id": "S3", "r.note": "nS3"}]
    rows = _rows(specs, "MATCH (c:Cond {id: 'W'})-[:underCond]-(s) RETURN s.id LIMIT 5")
    assert rows == [{"s.id": "S3"}]
    assert _rows(specs, "MATCH (c:Cond {id: 'W'})-[:underCond]->(s) RETURN s.id LIMIT 5") == []
    rows = _rows(
        specs,
        "MATCH (s)-[r:underCond {note: 'nS4'}]->(c) WHERE r.note STARTS WITH 'n' "
        "RETURN s.id, c.id LIMIT 5",
    )
    assert rows == [{"s.id": "S4", "c.id": "Y"}]


def test_one_edge_is_not_matched_twice_in_a_pattern(memnet_temp):
    ss = open_session(map_lines=["SCHEMA T ; fields=id"])
    _apply(ss, "CREATE (:T {id: 'a'})", "CREATE (:T {id: 'b'})")
    _apply(ss, "MATCH (a {id: 'a'}), (b {id: 'b'}) CREATE (a)-[:L]->(b)")
    q = "MATCH (x:T)-[:L]->(y:T)<-[:L]-(z:T) RETURN count(*) AS n LIMIT 1"
    assert _rows(ss, q) == [{"n": 0}]
    _apply(ss, "MATCH (a {id: 'a'}), (b {id: 'b'}) CREATE (a)-[:L]->(b)")
    assert _rows(ss, q) == [{"n": 2}]


def test_join_index_build_counts_against_the_read_budget(memnet_temp, monkeypatch):
    ss = open_session(map_lines=["SCHEMA A ; fields=id", "SCHEMA B ; fields=id"])
    _apply(ss, "CREATE (:A {id: 'a1', k: 'x'})")
    _apply(ss, *(f"CREATE (:B {{id: 'b{i}', k: 'y{i}'}})" for i in range(12)))
    monkeypatch.setattr(gr, "READ_MAX_EXAMINED", 10)
    q = "MATCH (a:A), (b:B) WHERE a.k = b.k RETURN a.id LIMIT 5"
    # one scan read plus 12 index-build reads, and no probe matches: only the build is over
    err = _refused(ss, "read_budget", q)
    assert "10 candidate reads" in err.message
    monkeypatch.setattr(gr, "READ_MAX_EXAMINED", 20)
    assert _rows(ss, q) == []


def test_edge_expansion_counts_against_the_read_budget(memnet_temp, monkeypatch):
    ss = open_session(map_lines=["SCHEMA H ; fields=id", "SCHEMA T ; fields=id"])
    _apply(ss, "CREATE (:H {id: 'h'})", "CREATE (:T {id: 't'})")
    for i in range(12):
        _apply(ss, f"MATCH (a {{id: 'h'}}), (b {{id: 't'}}) CREATE (a)-[:L {{note: 'n{i}'}}]->(b)")
    monkeypatch.setattr(gr, "READ_MAX_EXAMINED", 10)
    q = "MATCH (h:H {id: 'h'})-[:L {note: 'none'}]->(t:T) RETURN t.id LIMIT 5"
    # one scan read plus 12 edge reads, none of which match: only the expansion is over
    _refused(ss, "read_budget", q)
    monkeypatch.setattr(gr, "READ_MAX_EXAMINED", 20)
    assert _rows(ss, q) == []


@pytest.mark.parametrize("word", ["é", "ñandú", "日本"])
def test_bare_non_ascii_word_in_where_is_a_named_refusal(specs, word):
    q = f"MATCH (s:Spec) WHERE {word} = 1 RETURN s.id LIMIT 1"
    _refused(specs, "unsupported_predicate", q)
    out = _cli(specs, "--query", q)
    assert out["exit_code"] != 0 and "@ERR: unsupported_predicate|" in out["stderr"]
    assert "internal" not in out["stderr"]


def test_unknown_relation_is_refused(specs):
    _refused(specs, "unknown_relation", "MATCH (s:Spec)-[:nothere]->(c) RETURN s.id LIMIT 1")


# ----- refusals ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("code", "text"),
    [
        ("no_limit", "MATCH (s:Spec) RETURN s.id"),
        ("limit_out_of_range", "MATCH (s:Spec) RETURN s.id LIMIT 0"),
        ("limit_out_of_range", "MATCH (s:Spec) RETURN s.id LIMIT 501"),
        ("unsupported_clause", "MATCH (s:Spec) RETURN s.id SKIP 1 LIMIT 2"),
        ("unsupported_clause", "MATCH (s:Spec) WITH s RETURN s.id LIMIT 2"),
        ("unsupported_clause", "MATCH (s:Spec) SET s.unit = 'A' RETURN s.id LIMIT 2"),
        ("unsupported_clause", "MATCH (s:Spec) DETACH DELETE s RETURN s.id LIMIT 2"),
        ("parse_error", "RETURN 1 LIMIT 1"),
        ("parse_error", "MATCH (s:Spec) LIMIT 1"),
        ("parse_error", "MATCH (s:Spec) LIMIT 1 RETURN s.id"),
        ("unsupported_return", "MATCH (s:Spec) RETURN s LIMIT 1"),
        ("unsupported_return", "MATCH (s:Spec) RETURN s.id, s.id LIMIT 1"),
        ("unsupported_return", "MATCH (s:Spec) RETURN sum(s.lo) LIMIT 1"),
        ("unsupported_return", "MATCH (s:Spec)-[r:underCond]->(c) RETURN r.src LIMIT 1"),
        ("unsupported_return", "MATCH (s:Spec) RETURN s.hid LIMIT 1"),
        ("unknown_variable", "MATCH (s:Spec) RETURN x.id LIMIT 1"),
        ("unknown_variable", "MATCH (s:Spec) WHERE x.v = 1 RETURN s.id LIMIT 1"),
        ("unsupported_order", "MATCH (s:Spec) RETURN s.lo ORDER BY s.id LIMIT 1"),
        ("unsupported_order", "MATCH (s:Spec) RETURN s.id AS k ORDER BY k LIMIT 1"),
        ("unsupported_order", "MATCH (s:Spec) RETURN count(*) AS n ORDER BY s.lo LIMIT 1"),
        ("unsupported_pattern", "MATCH (s:Spec)-[:forParam*1..2]->(p) RETURN s.lo LIMIT 1"),
        ("unsupported_pattern", "MATCH (s:Spec)-->(p) RETURN s.lo LIMIT 1"),
        ("unsupported_pattern", "MATCH (s:Spec WHERE s.lo = '1') RETURN s.lo LIMIT 1"),
        ("unsupported_pattern", "MATCH (s:Spec:Param) RETURN s.lo LIMIT 1"),
        ("parameter_unsupported", "MATCH (s:Spec {lo: $x}) RETURN s.lo LIMIT 1"),
        ("unknown_tag", "MATCH (s:Nope) RETURN s.lo LIMIT 1"),
        (
            "read_too_wide",
            "MATCH (a:Spec), (b:Spec), (c:Spec), (d:Spec), (e:Spec), (f:Spec) RETURN a.lo LIMIT 1",
        ),
    ],
)
def test_refusals(specs, code, text):
    _refused(specs, code, text)


def test_quoted_keywords_and_properties_do_not_split_clauses(specs):
    _apply(specs, "CREATE (:PARAM {id: 'P_LIMIT', name: 'RETURN x SKIP 1 LIMIT 2'})")
    rows = _rows(
        specs,
        "MATCH (p:Param) WHERE p.name CONTAINS 'SKIP' RETURN p.name AS name LIMIT 5",
    )
    assert rows == [{"name": "RETURN x SKIP 1 LIMIT 2"}]


# ----- bounds ------------------------------------------------------------------------


def test_budget_refuses_rather_than_a_partial_count(specs, monkeypatch):
    monkeypatch.setattr(gr, "READ_MAX_EXAMINED", 3)
    err = _refused(specs, "read_budget", "MATCH (s:Spec) RETURN count(*) LIMIT 1")
    assert "3" in err.message
    monkeypatch.setattr(gr, "READ_MAX_EXAMINED", 5)
    assert _rows(specs, "MATCH (s:Spec) RETURN count(*) AS n LIMIT 1") == [{"n": 5}]


def test_plain_lookup_stops_at_its_limit(specs, monkeypatch):
    monkeypatch.setattr(gr, "READ_MAX_EXAMINED", 3)
    res = _read(specs, "MATCH (s:Spec) RETURN s.lo LIMIT 2")
    assert len(res.rows) == 2 and res.truncated == "limit"


def test_reply_byte_cap_cuts_rows_and_keeps_a_cursor(specs):
    res = _read(specs, "MATCH (s:Spec) RETURN s.id, s.unit ORDER BY s.lo LIMIT 5", paged=True)
    full = gr.emit_read(res)
    cap = sum(len(x) + 1 for x in full) - 1
    cut = gr.emit_read(res, max_bytes=cap)
    assert sum(len(x.encode()) + 1 for x in cut) <= cap
    rows = [x for x in cut if x.startswith("@ROW: ")]
    assert 0 < len(rows) < 5
    assert "@STAT: read_truncated|bytes|-" in cut
    tok = next(x for x in cut if x.startswith("@STAT: read_cursor|")).split("|")[1]
    nxt = _read(specs, "MATCH (s:Spec) RETURN s.id, s.unit ORDER BY s.lo LIMIT 5", cursor=tok)
    assert nxt.offset == len(rows)


# ----- paging ------------------------------------------------------------------------


def test_pages_join_into_the_unpaged_rows(specs):
    q = "MATCH (s:Spec) RETURN s.id, s.value ORDER BY s.value LIMIT {n}"
    whole = _read(specs, q.format(n=10)).rows
    first = _read(specs, q.format(n=2), paged=True)
    assert first.cursor and first.truncated == "limit"
    second = _read(specs, q.format(n=2), cursor=first.cursor)
    third = _read(specs, q.format(n=4), cursor=second.cursor)  # LIMIT may change
    assert third.cursor is None and third.truncated is None
    assert first.rows + second.rows + third.rows == whole


def test_cursor_mismatch_and_stale(specs):
    first = _read(specs, "MATCH (s:Spec) RETURN s.id ORDER BY s.lo LIMIT 2", paged=True)
    with pytest.raises(MemNetError) as ei:
        _read(specs, "MATCH (s:Spec) RETURN s.id ORDER BY s.hi LIMIT 2", cursor=first.cursor)
    assert ei.value.code == "cursor_mismatch"
    _apply(specs, "CREATE (:PARAM {id: 'Q', name: 'new'})")
    with pytest.raises(MemNetError) as ei:
        _read(specs, "MATCH (s:Spec) RETURN s.id ORDER BY s.lo LIMIT 2", cursor=first.cursor)
    assert ei.value.code == "stale_cursor"


# ----- CLI and MCP -------------------------------------------------------------------


def test_cli_reply_lines_and_nothing_written(specs):
    before = specs.store.change_count
    out = _cli(
        specs,
        "--query",
        "MATCH (s:Spec)-[:forParam]->(p:Param) RETURN p.id AS p, count(*) AS n ORDER BY n LIMIT 1",
    )
    assert out["exit_code"] == 0, out["stderr"]
    lines = out["stdout"].splitlines()
    assert lines[0] == '@READ: columns=["p","n"]|limit=1'
    assert lines[1] == '@ROW: 1|{"p":"Z","n":1}'
    assert lines[2:] == [
        "@STAT: read_rows|1|1",
        "@STAT: read_truncated|limit|-",
        "@STAT: read_cursor|-|-",
    ]
    assert specs.store.change_count == before


def test_cli_refusal_and_paging(specs):
    out = _cli(specs, "--query", "MATCH (s:Spec) RETURN s")
    assert out["exit_code"] != 0 and "@ERR: no_limit|" in out["stderr"]
    out = _cli(specs, "--query", "MATCH (s:Spec) RETURN s.lo ORDER BY s.lo LIMIT 3", "--paged")
    tok = next(x for x in out["stdout"].splitlines() if x.startswith("@STAT: read_cursor|"))
    tok = tok.split("|")[1]
    assert tok.startswith("c_")
    q = "MATCH (s:Spec) RETURN s.lo ORDER BY s.lo LIMIT 3"
    out = _cli(specs, "--query", q, "--cursor", tok)
    assert out["exit_code"] == 0, out["stderr"]
    assert out["stdout"].splitlines()[1].startswith("@ROW: 4|")


def test_mutate_return_stays_product_gated(specs):
    with pytest.raises(MemNetError) as ei:
        _apply(specs, "MATCH (s:SPEC) RETURN s")
    assert ei.value.code in {"product_gate", "parse_error"}


def test_mcp_gql_read_envelope(specs):
    pytest.importorskip("mcp")
    from memnet_mcp.server import gql_read

    got = json.loads(
        asyncio.run(
            gql_read(
                query="MATCH (s:Spec) RETURN s.id, s.value ORDER BY s.value DESC LIMIT 2",
                session=specs.session_id,
                paged=True,
            )
        )
    )
    assert got["ok"] is True and got["exit_code"] == 0
    assert got["columns"] == ["s.id", "s.value"]
    assert got["rows"] == [{"s.id": "S5", "s.value": None}, {"s.id": "S2", "s.value": "10"}]
    assert got["stats"]["truncated"] == "limit" and got["next_cursor"]
    bad = json.loads(
        asyncio.run(gql_read(query="MATCH (s:Spec) RETURN s", session=specs.session_id))
    )
    assert bad["ok"] is False and bad["error"]["code"] == "no_limit"
