"""MN-REQ-14.14 model pins: bounded GQL read recorded as implemented, with a
BoundedGqlReadAction behaviour, a BoundedGqlRead part that satisfies it and an
S14 verify case (issue #341)."""

from __future__ import annotations

import ast
import re
from pathlib import Path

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


def test_14_14_leaf_implemented_and_stated():
    d = _block(_text("requirements.sysml"), "requirement def MN_REQ_14_14_BoundedGqlRead")
    assert "Status: implemented" in d and 'requirementId : String = "MN-REQ-14.14"' in d
    for word in ("gql_read", "read_budget", "no_limit", "unsupported_order", "product_gate"):
        assert word in d, word
    assert "tests/test_gql_read.py" in d
    assert "MN-VER-14-S14" in d and "BoundedGqlReadAction" in d


def test_index_lists_14_14_implemented():
    t = _text("requirements.sysml")
    line = next(ln for ln in t.splitlines() if re.match(r"\s*MN-REQ-14\.14\s", ln))
    assert "implemented" in line and "PARKED" not in line


def test_part_action_and_verify_case_exist():
    imp = _block(_text("implementation.sysml"), "part def BoundedGqlRead")
    assert "MN_REQ_14_14_BoundedGqlRead" in imp
    assert "MemNetBehaviour::BoundedGqlReadAction" in imp
    assert "action def BoundedGqlReadAction" in _text("behaviour.sysml")
    ver = _block(_text("verify.sysml"), "verification def MN_VER_14_S14_BoundedGqlRead")
    assert "boundedGqlReadReq" in ver and "tests/test_gql_read.py" in ver
    assert "boundedGqlReadReq" in _text("requirements.sysml")
    assert "boundedGqlReadVerify" in _text("verify.sysml")


PACKAGE = Path(__file__).resolve().parents[1] / "parts" / "common" / "memnet" / "memnet"
REPO = Path(__file__).resolve().parents[1]


def cited_tests(block: str) -> list[tuple[str, str]]:
    return re.findall(r"(tests/test_\w+\.py)::(test_\w+)", block)


def assert_cited_tests_exist(block: str, own_file: str) -> None:
    cites = cited_tests(block)
    assert cites, "the verify case cites no ::test names"
    assert own_file in {f for f, _ in cites}
    for rel, name in cites:
        path = REPO / rel
        assert path.is_file(), rel
        assert re.search(rf"^def {name}\(", path.read_text(encoding="utf-8"), re.M), (rel, name)


def package_codes() -> set[str]:
    found: set[str] = set()
    for path in PACKAGE.glob("*.py"):
        found |= set(re.findall(r'"([a-z]+(?:_[a-z]+)+)"', path.read_text(encoding="utf-8")))
    return found


def test_s14_cites_tests_that_exist():
    ver = _block(_text("verify.sysml"), "verification def MN_VER_14_S14_BoundedGqlRead")
    assert_cited_tests_exist(ver, "tests/test_gql_read.py")


def test_s14_refusal_codes_are_codes_the_code_emits():
    ver = _block(_text("verify.sysml"), "verification def MN_VER_14_S14_BoundedGqlRead")
    named = re.search(r"\(f\) every refusal is named \(([^)]*)\)", ver)
    assert named, "S14 case (f) no longer lists the refusal codes"
    codes = {c.strip() for c in named.group(1).split(",") if c.strip()}
    assert len(codes) >= 8, codes
    emitted = package_codes()
    assert codes <= emitted, sorted(codes - emitted)
    for code in codes & {"read_budget", "unsupported_clause", "unsupported_order"}:
        assert f'"{code}"' in (PACKAGE / "gql_read.py").read_text(encoding="utf-8"), code


def code_literals(path: Path) -> set[str]:
    """Every literal code gql_read.py passes to _refuse(...) or MemNetError(...)."""
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Call) and node.args:
            fn = node.func
            name = getattr(fn, "id", getattr(fn, "attr", None))
            first = node.args[0]
            if name in {"_refuse", "MemNetError"} and isinstance(first, ast.Constant):
                found.add(first.value)
    return found


def test_s14_names_every_refusal_code_gql_read_returns():
    ver = _block(_text("verify.sysml"), "verification def MN_VER_14_S14_BoundedGqlRead")
    emitted = code_literals(PACKAGE / "gql_read.py")
    assert len(emitted) >= 10, emitted
    missing = sorted(c for c in emitted if not re.search(rf"\b{c}\b", ver))
    assert not missing, f"gql_read returns codes the S14 model does not name: {missing}"
