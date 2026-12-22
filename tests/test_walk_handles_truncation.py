"""query walk: display labels on the wire (no _elN) and a Truncation mark when clipped.

WalkQuery hiddenHandleOnWire=false; MN-REQ-04.5 (a clipped read says so).
"""

from __future__ import annotations

import re

from cap_contract_lib import _clean, _star_session
from memnet.walk_query import WalkQuery

_HANDLE = re.compile(r"_el\d+")


def test_walk_lines_use_nicknames_not_hidden_handles() -> None:
    _clean()
    ss = _star_session(leaves=3)
    lines = WalkQuery(ss).hops(anchor="N00", depth=1, max_rows=50)
    assert lines
    for ln in lines:
        assert ln.startswith("@WALK:")
        assert not _HANDLE.search(ln), ln
    assert "@WALK: N00 -[member_of]-> N01" in lines


def test_walk_clip_emits_truncation_footer() -> None:
    _clean()
    ss = _star_session(leaves=8)
    lines = WalkQuery(ss).hops(anchor="N00", depth=2, max_rows=3)
    walk = [ln for ln in lines if ln.startswith("@WALK:")]
    assert len(walk) == 3
    assert lines[-1] == "## Truncation truncated=true M=3 omitted=5 reason=max_rows"


def test_walk_exact_fit_has_no_truncation() -> None:
    _clean()
    ss = _star_session(leaves=3)
    lines = WalkQuery(ss).hops(anchor="N00", depth=1, max_rows=3)
    assert len(lines) == 3
    assert not any(ln.startswith("## Truncation") for ln in lines)
