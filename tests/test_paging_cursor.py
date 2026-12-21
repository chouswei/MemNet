"""Paging cursor (#247 item 4; pin-map since #376) across engine, CLI and MCP.

Contract: a cursor is an opaque token (``c_`` + base32) from ``memnet.paging``.
It carries a position, the store change counter and a query fingerprint under
an HMAC keyed by the session id, so it shows no id and no ordering to compare.
pin-map pages the CueConflict list of a kind / locator / keyword cue, max_rows
hits a page. Refusals: ``bad_cursor`` (malformed, forged, foreign session, other
query kind), ``cursor_mismatch`` (the cue changed; ``--max-rows`` and
``--depth`` may change), ``stale_cursor`` (the session was changed since the
page was made). Paging is opt-in: a request with neither ``--cursor`` nor
``--paged`` is byte-for-byte what it was before.
"""

from __future__ import annotations

import asyncio
import base64
import json
import re

import pytest

from memnet import paging
from memnet.in_process_engine import run_argv
from memnet.mutate_gate import MutateGate
from memnet.session import open_session

_MAP = ["SCHEMA T ; fields=id name", "SCHEMA U ; fields=id name"]
_NICKS = [f"Q{c}" for c in "ABCDEFG"]


def _apply(ss, *stmts):
    return MutateGate(ss).apply(list(stmts), mode="mutate", allow_new_relation=True)


@pytest.fixture
def chain(memnet_temp):
    """QA -LINKS-> QB -> ... -> QG (7 T nodes, 6 edges)."""
    ss = open_session(map_lines=list(_MAP))
    _apply(ss, *[f"CREATE (:T {{id: '{n}', name: 'n{i}'}})" for i, n in enumerate(_NICKS)])
    for a, b in zip(_NICKS, _NICKS[1:], strict=False):
        _apply(ss, f"MATCH (a {{id: '{a}'}}), (b {{id: '{b}'}}) CREATE (a)-[:LINKS]->(b)")
    _apply(ss, "MATCH (a {id: 'QA'}), (b {id: 'QB'}) CREATE (a)-[:ALT]->(b)")
    return ss


def _cli(ss, *args: str) -> dict:
    return run_argv(["query", *args, "--session", ss.session_id])


def _pin(ss, *args: str) -> dict:
    return _cli(ss, "pin-map", "--kind", "T", *args)


def _stat(out: str, name: str) -> str:
    m = re.search(rf"^@STAT: {name}\|([^|]*)\|", out, re.M)
    assert m, out
    return m.group(1)


def _rows(out: str) -> list[str]:
    return [ln for ln in out.splitlines() if ln.startswith("(:")]


def _code(r: dict) -> str:
    assert r["exit_code"] != 0, r
    m = re.search(r"@ERR: (\w+)\|", r["stderr"])
    assert m, r
    return m.group(1)


# ----- the token -------------------------------------------------------------------


def _payload(tok: str) -> bytes:
    """The cursor bytes minus the trailing HMAC, which is keyed noise, not a carrier of ids."""
    raw = base64.b32decode(tok[2:].upper() + "=" * (-len(tok[2:]) % 8))
    return raw[: -paging._MAC_LEN]


def _assert_no_id(chain, tok: str) -> None:
    payload = _payload(tok)
    for nick in _NICKS:
        assert nick.encode() not in payload
    for rec in chain.store._by_hid.values():
        assert rec.hid.encode() not in payload


def test_cursor_is_opaque_and_carries_no_id(chain):
    tok = _stat(_pin(chain, "--max-rows", "2", "--paged")["stdout"], "pin_map_cursor")
    assert re.fullmatch(r"c_[a-z2-7]+", tok), tok
    _assert_no_id(chain, tok)


def test_cursor_mac_bytes_matching_a_nick_are_not_an_id_leak(chain):
    """Take the first session id whose HMAC bytes spell a nickname; the payload has no id."""
    fp = paging.fingerprint("pin_map", kind="T")
    count = chain.store.change_count
    nicks = [n.encode() for n in _NICKS]
    for i in range(100_000):
        tok = paging.encode_cursor(f"mn_{i:08x}", "pin_map", fp, count, 2)
        raw = base64.b32decode(tok[2:].upper() + "=" * (-len(tok[2:]) % 8))
        if any(n in raw[-paging._MAC_LEN :] for n in nicks):
            break
    else:
        pytest.fail("no session id with a nickname in the HMAC bytes")
    _assert_no_id(chain, tok)


def test_cursor_roundtrip_in_paging_module(chain):
    fp = paging.fingerprint("pin_map", kind="T")
    tok = paging.encode_cursor(chain.session_id, "pin_map", fp, chain.store.change_count, 5)
    assert paging.decode_cursor(chain.session_id, tok, "pin_map", fp, chain.store) == 5


@pytest.mark.parametrize("bad", ["", "nonsense", "c_", "c_!!!", "c_aaaa", "h_abc"])
def test_malformed_cursor_is_bad_cursor(chain, bad):
    assert _code(_pin(chain, "--max-rows", "2", "--cursor", bad)) == "bad_cursor"


def test_forged_cursor_is_bad_cursor(chain):
    tok = _stat(_pin(chain, "--max-rows", "2", "--paged")["stdout"], "pin_map_cursor")
    mid = len(tok) // 2  # not the last char: its low bits can be base32 padding
    flipped = tok[:mid] + ("a" if tok[mid] != "a" else "b") + tok[mid + 1 :]
    assert _code(_pin(chain, "--cursor", flipped)) == "bad_cursor"


def test_cursor_from_another_session_is_bad_cursor(chain):
    tok = _stat(_pin(chain, "--max-rows", "2", "--paged")["stdout"], "pin_map_cursor")
    other = open_session(map_lines=list(_MAP))
    _apply(other, *[f"CREATE (:T {{id: '{n}'}})" for n in _NICKS])
    r = run_argv(
        ["query", "pin-map", "--kind", "T", "--cursor", tok, "--session", other.session_id]
    )
    assert _code(r) == "bad_cursor"


def test_cursor_of_another_query_kind_is_bad_cursor(chain):
    fp = paging.fingerprint("pin_map", kind="T", locators=[], keyword="", cues=[])
    tok = paging.encode_cursor(chain.session_id, "find", fp, chain.store.change_count, 2)
    assert _code(_pin(chain, "--cursor", tok)) == "bad_cursor"


# ----- pin-map cue-list paging -----------------------------------------------------


def test_pages_cover_all_hits_once_in_order(chain):
    full = _rows(_pin(chain, "--max-rows", "7")["stdout"])
    assert len(full) == 7
    got: list[str] = []
    cursor = None
    pages = 0
    while True:
        args = ["--max-rows", "3", "--paged"] + (["--cursor", cursor] if cursor else [])
        out = _pin(chain, *args)["stdout"]
        assert "## CueConflict |Q|=7" in out  # the true count on every page
        got += _rows(out)
        pages += 1
        cursor = _stat(out, "pin_map_cursor")
        if cursor == "-":
            break
    assert pages == 3
    assert got == full


def test_exact_fit_last_page_has_no_cursor(chain):
    out = _pin(chain, "--max-rows", "7", "--paged")["stdout"]
    assert len(_rows(out)) == 7
    assert _stat(out, "pin_map_cursor") == "-"


def test_cursor_implies_paged_and_page_size_may_change(chain):
    tok = _stat(_pin(chain, "--max-rows", "3", "--paged")["stdout"], "pin_map_cursor")
    out = _pin(chain, "--max-rows", "2", "--depth", "0", "--cursor", tok)["stdout"]
    assert _rows(out) == ["(:T {name: 'n3'})", "(:T {name: 'n4'})"]
    assert _stat(out, "pin_map_cursor") != "-"


@pytest.mark.parametrize(
    "extra",
    [["--kind", "U"], ["--locator", "name=n1"], ["--keyword", "n1"], ["--cue", "QA"]],
)
def test_changed_cue_with_cursor_is_cursor_mismatch(chain, extra):
    tok = _stat(_pin(chain, "--max-rows", "3", "--paged")["stdout"], "pin_map_cursor")
    argv = ["pin-map", "--max-rows", "3", "--cursor", tok] + extra
    if "--kind" not in extra:
        argv += ["--kind", "T"]
    assert _code(_cli(chain, *argv)) == "cursor_mismatch"


def test_cursor_stale_after_change(chain):
    tok = _stat(_pin(chain, "--max-rows", "3", "--paged")["stdout"], "pin_map_cursor")
    _apply(chain, "CREATE (:T {id: 'QZ', name: 'late'})")
    assert _code(_pin(chain, "--max-rows", "3", "--cursor", tok)) == "stale_cursor"


def test_reads_do_not_stale_a_cursor(chain):
    tok = _stat(_pin(chain, "--max-rows", "3", "--paged")["stdout"], "pin_map_cursor")
    _pin(chain)
    _cli(chain, "pin-map", "--cue", "QA")
    _cli(chain, "walk", "--anchor", "QA")
    out = _pin(chain, "--max-rows", "3", "--cursor", tok)["stdout"]
    assert len(_rows(out)) == 3


def test_single_hit_has_dash_cursor(chain):
    r = _cli(chain, "pin-map", "--locator", "id=QC", "--depth", "0", "--paged")
    assert _stat(r["stdout"], "pin_map_cursor") == "-"
    assert _rows(r["stdout"]) == ["(:T {name: 'n2'})"]


@pytest.mark.parametrize(
    "args",
    [[], ["--kind", "T", "--keyword", "no-such-cue"]],
    ids=["outline", "miss"],
)
def test_outline_and_miss_have_dash_cursor(chain, args):
    """A nickname cue pages its neighbourhood since #438 (test_pin_map_neighbourhood_paging)."""
    r = _cli(chain, "pin-map", *args, "--max-rows", "2", "--paged")
    assert r["exit_code"] == 0, r["stderr"]
    if args == ["--cue", "QA"]:
        # #438: a nickname cue reaches a neighbourhood, so with --paged it ends
        # with a continuation token while rows remain. The pages joined, in
        # order, give the rows of one unpaged read.
        whole = [ln for ln in _cli(chain, "pin-map", "--cue", "QA")["stdout"].splitlines() if ln]
        assert len(whole) > 2
        got: list[str] = []
        argv = ["pin-map", "--cue", "QA", "--max-rows", "2", "--paged"]
        for _ in range(10):
            page = _cli(chain, *argv)
            assert page["exit_code"] == 0, page["stderr"]
            got += [ln for ln in page["stdout"].splitlines() if ln and not ln.startswith("@STAT:")]
            tok = _stat(page["stdout"], "pin_map_cursor")
            if tok == "-":
                break
            argv = ["pin-map", "--cue", "QA", "--max-rows", "2", "--cursor", tok]
        else:
            pytest.fail("cursor never reached '-'")
        assert got == whole
        return
    assert r["stdout"].splitlines()[-1] == "@STAT: pin_map_cursor|-|-"


# ----- back-compat: bytes unchanged when paging is not asked -----------------------


def test_backcompat_bytes_unchanged_without_paging(chain):
    r = _pin(chain, "--max-rows", "3")
    assert r["stdout"] == (
        "## CueConflict |Q|=7\n(:T {name: 'n0'})\n(:T {name: 'n1'})\n(:T {name: 'n2'})\n"
    )
    r = _cli(chain, "pin-map", "--locator", "id=QC", "--depth", "0")
    assert r["stdout"] == "(:T {name: 'n2'})\n"
    paged = _pin(chain, "--max-rows", "3", "--paged")["stdout"]
    assert paged.startswith("## CueConflict |Q|=7") and "pin_map_cursor" in paged
    assert "pin_map_cursor" not in _cli(chain, "pin-map", "--cue", "QA")["stdout"]


# ----- MCP -------------------------------------------------------------------------


def test_mcp_pin_map_pages(chain):
    from memnet_mcp.server import pin_map

    def call(**kw) -> str:
        got = json.loads(asyncio.run(pin_map(session=chain.session_id, kind="T", **kw)))
        return got["stdout"]

    first = call(max_rows=3, paged=True)
    tok = _stat(first, "pin_map_cursor")
    assert re.fullmatch(r"c_[a-z2-7]+", tok)
    second = call(max_rows=3, cursor=tok)
    assert _rows(second) == ["(:T {name: 'n3'})", "(:T {name: 'n4'})", "(:T {name: 'n5'})"]
    assert "pin_map_cursor" in second
    plain = call(max_rows=3)
    assert "pin_map_cursor" not in plain
    bad = json.loads(asyncio.run(pin_map(session=chain.session_id, kind="T", cursor="junk")))
    assert any("bad_cursor" in e for e in bad["errors"])
