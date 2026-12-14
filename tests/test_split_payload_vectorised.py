"""wire.split_payload is a regex scan, field-for-field identical to the old per-char loop.

Issue #342: snapshot load spent most of its time in the per-char loop whenever a
payload held one escape (a newline in a body is enough), so reload from disk was far
slower than a rebuild.
"""

from __future__ import annotations

import time
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

import memnet.wire
from memnet.config import Caps
from memnet.snapshot import load_snapshot, snapshot_text
from memnet.wire import escape_payload_edges, join_payload, split_payload

FIXTURES = Path(__file__).parent / "fixtures"
SNAPSHOTS = ["snapshot-0.19.18.snap", "snapshot-0.19.27.snap"]
_HEX = frozenset("0123456789abcdefABCDEF")


def _old_split_payload(payload: str) -> list[str]:
    """The per-char loop split_payload used before #342 (the reference)."""
    if "\\" not in payload:
        return payload.split("|")
    fields: list[str] = []
    current: list[str] = []
    i = 0
    n = len(payload)
    while i < n:
        ch = payload[i]
        if ch == "\\" and i + 1 < n:
            nxt = payload[i + 1]
            if nxt in ("|", "\\"):
                current.append(nxt)
                i += 2
                continue
            if nxt == "n":
                current.append("\n")
                i += 2
                continue
            if nxt == "r":
                current.append("\r")
                i += 2
                continue
            if nxt == "v":
                current.append("\x0b")
                i += 2
                continue
            if nxt == "f":
                current.append("\x0c")
                i += 2
                continue
            if nxt == "x" and i + 3 < n:
                hx = payload[i + 2 : i + 4]
                if hx[0] in _HEX and hx[1] in _HEX:
                    current.append(chr(int(hx, 16)))
                    i += 4
                    continue
            if nxt == "u" and i + 5 < n:
                hx = payload[i + 2 : i + 6]
                if all(c in _HEX for c in hx):
                    current.append(chr(int(hx, 16)))
                    i += 6
                    continue
        if ch == "|":
            fields.append("".join(current))
            current = []
            i += 1
            continue
        current.append(ch)
        i += 1
    fields.append("".join(current))
    return fields


# Raw payloads, escaped or not: backslashes next to every escape letter, half escapes,
# hex digits of both cases, non-hex letters, the Unicode digits \d would take.
_RAW = st.text(
    alphabet=st.one_of(
        st.sampled_from(list("\\\\\\|nrvfxuXU0123456789abcdefABCDEFgz \n")),
        st.sampled_from(["\u0663", "\uff10", "é", "\U0001f600", "\U0010fffe", "\U0010ffff"]),
        st.characters(blacklist_categories=["Cs"]),
    ),
    max_size=80,
)
_FIELD = st.text(
    alphabet=st.one_of(
        st.sampled_from(list("\\|\n\r\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029 \t\xa0abc0")),
        st.characters(blacklist_categories=["Cs"]),
    ),
    max_size=60,
)


@settings(max_examples=1000, deadline=None)
@given(_RAW)
def test_split_payload_matches_old_loop(payload):
    assert split_payload(payload) == _old_split_payload(payload)
    assert memnet.wire._split_scan(payload) == _old_split_payload(payload)


@settings(max_examples=300, deadline=None)
@given(st.lists(_FIELD, min_size=1, max_size=8))
def test_split_payload_round_trips_join(fields):
    wire = join_payload(fields)
    assert split_payload(wire) == fields == _old_split_payload(wire)
    edged = escape_payload_edges(wire)
    assert split_payload(edged) == _old_split_payload(edged)


@pytest.mark.parametrize(
    "payload",
    [
        "\\",
        "a\\",
        "\\\\|",
        "a\\\\|b",
        "\\q\\|",
        "\\x4|b",
        "\\x7c|b",
        "\\x7C",
        "\\x",
        "\\x4",
        "\\u004",
        "\\u0041",
        "\\u00e9z",
        "\\u0663\\u0663\\u0663\\u0663",
        "\\u\\x41",
        "|\\n|",
        "\\x20a\\x20",
        "\\u005c\\n|\\x7c",
        "\\\\\\n",
        "\\n\\\\n",
        "\U0010fffe\\|\\\\",
        "a\\|\U0010ffff|b\\n",
    ],
)
def test_split_payload_edge_cases(payload):
    assert split_payload(payload) == _old_split_payload(payload)


@pytest.mark.parametrize("name", SNAPSHOTS)
def test_snapshot_load_unchanged(memnet_temp, monkeypatch, name):
    current = snapshot_text(load_snapshot(FIXTURES / name, caps=Caps()))
    monkeypatch.setattr(memnet.wire, "split_payload", _old_split_payload)
    monkeypatch.setattr("memnet.tag_map.split_payload", _old_split_payload)
    old = snapshot_text(load_snapshot(FIXTURES / name, caps=Caps()))

    def body(text: str) -> str:  # @SNAP carries a fresh id and clocks per load
        return "\n".join(ln for ln in text.split("\n") if not ln.startswith("@SNAP:"))

    assert body(old) == body(current)


def _best(fn, payloads, n=3):
    best = float("inf")
    for _ in range(n):
        t0 = time.perf_counter()
        for p in payloads:
            fn(p)
        best = min(best, time.perf_counter() - t0)
    return best


def test_split_payload_is_much_faster_than_old_loop():
    # About 1 MB of multi-line text, the shape issue #342 measured.
    line = "plain text with a few words on one line|"
    body = join_payload([(line[:-1] + "\n") * 180, "x|y\\z"])
    payloads = [f"P{i}|name|{body}" for i in range(140)]
    assert sum(len(p) for p in payloads) > 1_000_000
    assert [split_payload(p) for p in payloads] == [_old_split_payload(p) for p in payloads]
    new = _best(split_payload, payloads)
    old = _best(_old_split_payload, payloads)
    assert new <= old / 5, f"new={new:.4f}s old={old:.4f}s ratio={old / new:.2f}"
