"""LLM-GUIDE #443 PROXY evidence snippets run as written (#474, MN-VER-14-D02).

The cypher block and the inline MATCH...SET examples in the "Evidence on a
cross-session link (#443)" section are executed in order against an in-process
store. The old form (end-node ids only, no WHERE) stays refused
(WhereSetRefusalFix, behaviour.sysml:1935-1938). pin_map output is not asserted
(the guide's `note` claim is #475).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from memnet.exceptions import MemNetError
from memnet.in_process_engine import run_argv
from memnet.mutate_gate import MutateGate
from memnet.session import open_session

_GUIDE = Path(__file__).resolve().parents[1] / "docs" / "LLM-GUIDE.md"
_MAP = ["SCHEMA PART ; fields=id part_id name"]
_OLD = (
    "MATCH (a:PART {part_id: 'LM555'})-[r:equivalent]->(p:PROXY {id: 'P_ne555'}) "
    "SET r.state = 'disputed'"
)


def _section() -> str:
    text = _GUIDE.read_text(encoding="utf-8")
    start = text.index("Evidence on a cross-session link (#443)")
    end = text.index("#### Cross-session walk", start)
    return text[start:end]


def _snippets() -> tuple[list[str], list[str], list[str]]:
    """(cypher block lines, inline WHERE-form SETs, inline edge-id-form SETs)."""
    sec = _section()
    block = re.search(r"```cypher\n(.*?)```", sec, re.S)
    assert block, "no cypher block in the #443 section"
    stmts = [ln.strip() for ln in block.group(1).splitlines() if ln.strip()]
    inline = re.findall(r"`(MATCH [^`]*? SET [^`]*)`", sec)
    where = [s for s in inline if " WHERE " in s]
    by_id = [s for s in inline if " WHERE " not in s]
    return stmts, where, by_id


def _gate(ss, stmt: str):
    return MutateGate(ss).apply([stmt], mode="mutate", allow_new_relation=True)


def _setup(block: list[str], upto: int):
    """Target session with NE555, own session with LM555, then block[:upto] run."""
    target = open_session(map_lines=_MAP)
    _gate(target, "CREATE (:PART {id: 'N1', part_id: 'NE555', name: 'ne555'})")
    ss = open_session(map_lines=_MAP)
    _gate(ss, "CREATE (:PART {id: 'N2', part_id: 'LM555', name: 'lm555'})")
    for stmt in block[:upto]:
        _gate(ss, stmt.replace("<session id>", target.session_id))
    return ss


def _attrs(ss) -> list[str]:
    return [e.fields.get("attrs", "") for e in ss.store.list_records("EDG")]


def test_guide_snippets_found():
    block, where, by_id = _snippets()
    assert len(block) == 3 and block[0].startswith("CREATE (:PROXY")
    assert where, "expected an inline WHERE-form SET example"
    assert by_id, "expected an inline edge-id-form SET example"


def test_guide_proxy_snippets_run_in_order(memnet_temp):
    block, where, _ = _snippets()
    # Only the two CREATE lines: the block's own WHERE-form SET would move the
    # edge to 'disputed' and the inline example would then match nothing.
    ss = _setup(block, 2)
    for stmt in where:
        _gate(ss, stmt)
    attrs = _attrs(ss)
    assert len(attrs) == 1 and "state=disputed" in attrs[0], attrs
    assert "citation=sha256:9f2c" in attrs[0]


def test_guide_edge_id_form_runs(memnet_temp):
    block, _, by_id = _snippets()
    ss = _setup(block, 2)
    edges = ss.store.list_records("EDG")
    assert len(edges) == 1
    eid = edges[0].fields["id"]
    _gate(ss, by_id[0].replace("E_eq", eid))
    assert "state=disputed" in _attrs(ss)[0]
    # the EDG dump the guide points at lists the id
    out = run_argv(["read", "list", "--tag", "EDG", "--session", ss.session_id])
    assert out["exit_code"] == 0, out
    assert eid in str(out)


def test_old_end_node_id_form_still_refused(memnet_temp):
    block, _, _ = _snippets()
    ss = _setup(block, 2)
    before = _attrs(ss)
    with pytest.raises(MemNetError) as ei:
        _gate(ss, _OLD)
    assert ei.value.code in {"parse_error", "unsupported_predicate"}, ei.value
    assert _attrs(ss) == before
