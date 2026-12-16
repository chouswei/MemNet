"""MN-ASM-01 model pins (#378): goldfish is a caller assumption, not a rule.

The assumption is a constraint def nested in the MN-REQ-10 group (not a
requirement def, no SHALL, not a caller policy). Engine requirements for
bounded reads, stable identity and disk-backed sessions trace to it by
`dependency goldfishTrace_<leaf> from <requirement> to <assumption>`, and the
assumption's doc lists the same requirement ids.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "sysml-models" / "models"
REQUIREMENTS = MODELS / "requirements.sysml"
BEHAVIOUR = MODELS / "behaviour.sysml"

ASM = "MN_ASM_01_GoldfishCaller"
ASM_ID = "MN-ASM-01"
GROUP = "MN_REQ_10_LlmPropertiesAndLimits"
ASM_QNAME = f"MN_REQ_00_MissionBridge::{GROUP}::{ASM}"

# requirementId -> the theme it answers.
TRACED = {
    "MN-REQ-10.1": "session",
    "MN-REQ-10.2": "bounded",
    "MN-REQ-04.3": "bounded",
    "MN-REQ-04.6": "bounded",
    "MN-REQ-05.2": "bounded",
    "MN-REQ-14.14": "bounded",
    "MN-REQ-02.8": "identity",
    "MN-REQ-14.4": "identity",
    "MN-REQ-01.4": "disk",
    "MN-REQ-01.9": "disk",
    "MN-REQ-06.17": "disk",
    "MN-REQ-06.20": "disk",
}


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _blank_comments(text: str) -> str:
    """Blank out /* */ and // comments, keeping offsets."""
    text = re.sub(r"/\*.*?\*/", lambda m: " " * len(m.group(0)), text, flags=re.S)
    return re.sub(r"//[^\n]*", lambda m: " " * len(m.group(0)), text)


def _block(text: str, start: int) -> str:
    open_at = text.index("{", start)
    depth = 0
    for i in range(open_at, len(text)):
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        if depth == 0:
            return text[start : i + 1]
    raise AssertionError(f"unbalanced braces after offset {start}")


def _def_block(text: str, kind: str, name: str) -> str:
    m = re.search(rf"\b{kind} def {name}\b", text)
    assert m, f"{kind} def {name} not found"
    return _block(text, m.start())


def _qualified_defs(text: str) -> dict[str, tuple[int, int]]:
    """Qualified name -> (start, end) of every requirement / constraint def."""
    code = _blank_comments(text)
    found: dict[str, tuple[int, int]] = {}
    stack: list[str | None] = []
    pending: str | None = None
    head = re.compile(r"\b(?:requirement def|constraint def|package)\s+(\w+)|[{};]")
    for m in head.finditer(code):
        tok = m.group(0)
        if tok == "{":
            stack.append(pending)
            pending = None
        elif tok == "}":
            stack.pop()
        elif tok == ";":
            pending = None
        else:
            pending = m.group(1)
            qname = "::".join([s for s in stack if s] + [pending])
            start = m.start()
            found[qname] = (start, start + len(_block(code, start)))
    return found


def _requirement_id(block: str) -> str:
    m = re.search(r'attribute requirementId : String = "([^"]+)";', _blank_comments(block))
    assert m, "no requirementId"
    return m.group(1)


def _own_requirement_id(text: str, span: tuple[int, int]) -> str:
    """requirementId of the def at span, ignoring nested defs."""
    body = _blank_comments(text[span[0] : span[1]])
    open_at = body.index("{")
    depth = 0
    flat = []
    for ch in body[open_at:]:
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
        flat.append(ch if depth <= 1 else " ")
    return _requirement_id("".join(flat))


def _goldfish_traces(text: str) -> dict[str, tuple[str, str]]:
    code = _blank_comments(text)
    traces: dict[str, tuple[str, str]] = {}
    for m in re.finditer(
        r"\bdependency\s+(goldfishTrace_\w+)\s+from\s+(\S+)\s+to\s+(\S+)\s*\{", code
    ):
        traces[m.group(1)] = (m.group(2), m.group(3))
    return traces


def test_assumption_is_a_constraint_def_in_the_mn_req_10_group():
    text = _text(REQUIREMENTS)
    defs = _qualified_defs(text)
    qname = f"MemNetRequirements::{ASM_QNAME}"
    assert qname in defs, "MN-ASM-01 is not nested in the MN-REQ-10 group"
    block = text[defs[qname][0] : defs[qname][1]]
    assert block.startswith(f"constraint def {ASM}")
    assert f'attribute assumptionId : String = "{ASM_ID}";' in block
    # An assumption, not a requirement: no requirementId, no SHALL, no requirement def.
    assert "requirementId" not in _blank_comments(block)
    assert "requirement def" not in _blank_comments(block)
    assert not re.search(
        r"\b(SHALL|SHOULD|MUST)\b", " ".join(block.split()).replace("not a SHALL", "")
    )
    assert "engineReliesOnCallerMemory : Boolean = false" in block
    doc = " ".join(block.split())
    for phrase in ("forgets between turns", "drifts", "not a caller policy"):
        assert phrase in doc, phrase
    assert re.search(r"Nothing in the engine relies on the caller remembering", doc)


def test_each_traced_requirement_has_a_dependency_to_the_assumption():
    text = _text(REQUIREMENTS)
    defs = _qualified_defs(text)
    traces = _goldfish_traces(text)
    traced_ids: set[str] = set()
    for name, (src, dst) in traces.items():
        assert dst == ASM_QNAME, (name, dst)
        full = f"MemNetRequirements::{src}"
        assert full in defs, f"{name}: {src} is not a requirement def path"
        rid = _own_requirement_id(text, defs[full])
        assert rid.startswith("MN-REQ-"), (name, rid)
        assert name == "goldfishTrace_" + rid.removeprefix("MN-REQ-").replace(".", "_"), name
        traced_ids.add(rid)
    assert traced_ids == set(TRACED), sorted(traced_ids ^ set(TRACED))


def test_assumption_doc_lists_every_traced_requirement():
    text = _text(REQUIREMENTS)
    doc = " ".join(_def_block(text, "constraint", ASM).split())
    listed = set(re.findall(r"MN-REQ-\d+\.\d+", doc))
    assert listed == set(TRACED), sorted(listed ^ set(TRACED))
    for theme in ("bounded reads", "stable identity", "disk-backed sessions"):
        assert theme in doc, theme


def test_header_lists_the_assumption_id():
    header = _text(REQUIREMENTS).split("*/", 1)[0]
    line = next(ln for ln in header.splitlines() if ln.strip().startswith(ASM_ID))
    assert "assumption" in line.lower()


def test_goldfish_loop_cites_the_assumption_not_a_rule():
    doc = " ".join(_def_block(_text(BEHAVIOUR), "state", "GoldfishLoop").split("*/", 1)[0].split())
    assert ASM_ID in doc
    assert "caller assumption" in doc and "not an engine rule" in doc
