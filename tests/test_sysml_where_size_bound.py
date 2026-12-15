"""MN-REQ-14.15 model pins: the WHERE size bound (issue #348) is in the
requirement before the code, with a WhereSizeBound part that satisfies it and
an S15 verify case."""

from __future__ import annotations

import re
from pathlib import Path

from memnet import gql

MODELS = Path(__file__).resolve().parents[1] / "sysml-models" / "models"


def _text(name: str) -> str:
    return (MODELS / name).read_text(encoding="utf-8")


def _block(text: str, marker: str) -> str:
    start = text.index(marker)
    open_at = text.index("{", start)
    depth = 0
    for i in range(open_at, len(text)):
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        if depth == 0:
            return " ".join(text[start : i + 1].split())
    raise AssertionError(marker)


def test_14_15_leaf_states_the_bound():
    d = _block(_text("requirements.sysml"), "requirement def MN_REQ_14_15_WhereSizeBound")
    assert "Status: implemented" in d and 'requirementId : String = "MN-REQ-14.15"' in d
    assert f"WHERE_MAX_DEPTH = {gql.WHERE_MAX_DEPTH}" in d
    assert f"WHERE_MAX_TERMS = {gql.WHERE_MAX_TERMS}" in d
    for word in ("where_too_complex", "typed-walk", "gql-read", "GraphGlot", "#348"):
        assert word in d, word
    assert "tests/test_where_size_bound.py" in d and "MN-VER-14-S15" in d
    assert "replaced by true" in d


def test_index_lists_14_15_implemented():
    t = _text("requirements.sysml")
    line = next(ln for ln in t.splitlines() if re.match(r"\s*MN-REQ-14\.15\s", ln))
    assert "implemented" in line and "where_too_complex" in line


def test_part_and_verify_case_exist():
    imp = _block(_text("implementation.sysml"), "part def WhereSizeBound")
    assert "MN_REQ_14_15_WhereSizeBound" in imp
    assert f"whereMaxDepth : Integer = {gql.WHERE_MAX_DEPTH}" in imp
    assert f"whereMaxTerms : Integer = {gql.WHERE_MAX_TERMS}" in imp
    ver = _block(_text("verify.sysml"), "verification def MN_VER_14_S15_WhereSizeBound")
    assert "whereSizeBoundReq" in ver and "tests/test_where_size_bound.py" in ver
    assert "whereSizeBoundReq" in _text("requirements.sysml")
    assert "whereSizeBoundVerify" in _text("verify.sysml")


def test_s15_cites_tests_that_exist():
    repo = MODELS.parents[1]
    ver = _block(_text("verify.sysml"), "verification def MN_VER_14_S15_WhereSizeBound")
    cites = re.findall(r"(tests/test_\w+\.py)::(test_\w+)", ver)
    assert cites, "the verify case cites no ::test names"
    assert {f for f, _ in cites} == {"tests/test_where_size_bound.py"}
    for rel, name in cites:
        text = (repo / rel).read_text(encoding="utf-8")
        assert re.search(rf"^def {name}\(", text, re.M), (rel, name)


def test_s15_refusal_code_is_the_one_the_code_emits():
    ver = _block(_text("verify.sysml"), "verification def MN_VER_14_S15_WhereSizeBound")
    codes = set(re.findall(r"refused (\w+_\w+)", ver))
    assert codes == {"where_too_complex"}, codes
    src = (MODELS.parents[1] / "parts/common/memnet/memnet/gql.py").read_text(encoding="utf-8")
    for code in codes:
        assert f'code="{code}"' in src, code
