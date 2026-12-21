"""Neighbourhood paging for pin_map (#438, MN-REQ-14.13).

With ``--paged`` a cue that reaches a neighbourhood returns ``--max-rows`` rows
of it and a ``pin_map_cursor`` token while rows remain. Pages joined give the
rows of one unpaged read, in the same order, with LAW rows on the first page
only. The token is bound to the cue, depth, view and walk filters, and to the
session's change counter.
"""

from __future__ import annotations

import re

import pytest

from memnet.in_process_engine import run_argv
from memnet.mutate_gate import MutateGate
from memnet.session import open_session

_MAP = ["SCHEMA T ; fields=id name"]


def _apply(ss, *stmts):
    return MutateGate(ss).apply(list(stmts), mode="mutate", allow_new_relation=True)


@pytest.fixture
def star(memnet_temp):
    """HUB linked to twelve T nodes (six LINKS out, six ALT in)."""
    ss = open_session(map_lines=list(_MAP))
    _apply(ss, "CREATE (:T {id: 'HUB', name: 'hub'})")
    _apply(ss, *[f"CREATE (:T {{id: 'N{i}', name: 'n{i:02d}'}})" for i in range(12)])
    for i in range(6):
        _apply(ss, f"MATCH (a {{id: 'HUB'}}), (b {{id: 'N{i}'}}) CREATE (a)-[:LINKS]->(b)")
    for i in range(6, 12):
        _apply(ss, f"MATCH (a {{id: 'N{i}'}}), (b {{id: 'HUB'}}) CREATE (a)-[:ALT]->(b)")
    return ss


def _pin(ss, *args: str) -> dict:
    r = run_argv(["query", "pin-map", "--cue", "HUB", *args, "--session", ss.session_id])
    return r


def _body(out: str) -> list[str]:
    return [ln for ln in out.splitlines() if not ln.startswith("@STAT:")]


def _tok(out: str) -> str:
    m = re.search(r"^@STAT: pin_map_cursor\|([^|]*)\|", out, re.M)
    assert m, out
    return m.group(1)


def _code(r: dict) -> str:
    assert r["exit_code"] != 0, r
    m = re.search(r"@ERR: (\w+)\|", r["stderr"])
    assert m, r
    return m.group(1)


def _all_pages(ss, *args: str, page: int = 5) -> list[list[str]]:
    pages: list[list[str]] = []
    r = _pin(ss, *args, "--max-rows", str(page), "--paged")
    while True:
        assert r["exit_code"] == 0, r
        pages.append(_body(r["stdout"]))
        tok = _tok(r["stdout"])
        if tok == "-":
            return pages
        r = _pin(ss, *args, "--max-rows", str(page), "--cursor", tok)


def test_pages_join_into_the_unpaged_read(star):
    whole = _body(_pin(star, "--depth", "1", "--max-rows", "500")["stdout"])
    pages = _all_pages(star, "--depth", "1")
    assert len(pages) > 1
    joined = [row for p in pages for row in p]
    assert joined == whole
    assert len(joined) == len(set(joined))


def test_a_page_cut_is_not_a_truncation(star):
    first = _pin(star, "--depth", "1", "--max-rows", "5", "--paged")["stdout"]
    assert "## Truncation" not in first
    assert _tok(first) != "-"
    plain = _pin(star, "--depth", "1", "--max-rows", "5")["stdout"]
    assert "## Truncation truncated=true" in plain and "pin_map_cursor" not in plain


def test_filtered_neighbourhood_pages_too(star):
    whole = _body(_pin(star, "--depth", "1", "--relation", "links", "--max-rows", "500")["stdout"])
    joined = [
        row for p in _all_pages(star, "--depth", "1", "--relation", "links", page=4) for row in p
    ]
    assert joined == whole
    assert not any("alt" in row for row in joined)


def test_changed_walk_shape_is_cursor_mismatch(star):
    tok = _tok(_pin(star, "--depth", "1", "--max-rows", "5", "--paged")["stdout"])
    for args in (["--depth", "2"], ["--relation", "links"], ["--dir", "out"], ["--view", "shell"]):
        assert _code(_pin(star, "--depth", "1", *args, "--max-rows", "5", "--cursor", tok)) in {
            "cursor_mismatch"
        }, args
    ok = _pin(star, "--depth", "1", "--max-rows", "3", "--cursor", tok)
    assert ok["exit_code"] == 0, ok


def test_write_since_the_page_is_stale_cursor(star):
    tok = _tok(_pin(star, "--depth", "1", "--max-rows", "5", "--paged")["stdout"])
    _apply(star, "CREATE (:T {id: 'NEW', name: 'new'})")
    assert _code(_pin(star, "--depth", "1", "--max-rows", "5", "--cursor", tok)) == "stale_cursor"


def test_foreign_or_bad_token_is_bad_cursor(star, memnet_temp):
    tok = _tok(_pin(star, "--depth", "1", "--max-rows", "5", "--paged")["stdout"])
    other = open_session(map_lines=list(_MAP))
    _apply(other, "CREATE (:T {id: 'HUB', name: 'hub'})")
    r = run_argv(
        ["query", "pin-map", "--cue", "HUB", "--cursor", tok, "--session", other.session_id]
    )
    assert _code(r) == "bad_cursor"
    assert _code(_pin(star, "--cursor", "c_junk")) == "bad_cursor"


def test_small_neighbourhood_ends_with_dash(star):
    r = _pin(star, "--depth", "1", "--max-rows", "500", "--paged")
    assert _tok(r["stdout"]) == "-"


def test_without_paging_the_reply_is_unchanged(star):
    r = _pin(star, "--depth", "1", "--max-rows", "5")
    assert "pin_map_cursor" not in r["stdout"]
    assert len([ln for ln in r["stdout"].splitlines() if ln.startswith("(:")]) == 5
