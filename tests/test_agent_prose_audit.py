"""Agent-facing prose must not drift from the code, the tool list, local paths or the model.

Scope (agent-facing prose): AGENTS.md, AGENT-CONTEXT.md, CLAUDE.md, .claude/skills/**,
.cursor/rules/**, .cursor/skills/**, docs/operations/multi-agent-sessions.md and
docs/application-notes/system/llm-system-dev-multitask.md.

Each check replaces a prose claim that used to be kept by hand. The checks are narrow on
purpose: a true historical line ("removed in 1.0") passes; a removed surface named as live
fails. Model ids are read from sysml-models/models/ (never changed here).
"""

from __future__ import annotations

import re
from pathlib import Path

from memnet import __version__

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "parts" / "memnet-mcp" / "software" / "memnet_mcp" / "server.py"
TOOL_TABLE = ROOT / ".cursor" / "skills" / "mcp-memnet" / "references" / "tool-parameters.md"
REQUIREMENTS = ROOT / "sysml-models" / "models" / "requirements.sysml"
VERIFY = ROOT / "sysml-models" / "models" / "verify.sysml"


_ROOTS = r"(?:docs|parts|sysml-models|tests|ops|scripts|refs|\.cursor|\.claude|\.github)"
_PATH_RE = re.compile(r"`(" + _ROOTS + r"/[^`\s*<>{}…|]+)`")
_LINK_RE = re.compile(r"\]\(([^)\s#]+)(?:#[^)\s]*)?\)")
_REQ_RE = re.compile(r"MN-REQ-\d+(?:\.\d+)*")
_VER_RE = re.compile(r"MN-VER-\d+-[A-Z]\d+")
_REQ_DECL_RE = re.compile(r'requirementId : String = "(MN-REQ-[^"]+)"')
_PRODUCT_RE = re.compile(
    r"^[ \t]*product:[ \t]*\"?(?:memnet-llm==)?(\d+\.\d+\.\d+)\"?[ \t]*$", re.M
)
_TOOL_DEF_RE = re.compile(r"@mcp\.tool\(\)\s*async def (\w+)\(")
_TOOL_ROW_RE = re.compile(r"^\| `(\w+)` \|", re.M)

# A surface that was removed must only be named with a removal marker in the same or the
# next line (tables and wrapped sentences).
_REMOVED_RE = re.compile(
    r"Path-B|ingest[_ ]sysml|snap[_ ]model|--ipc|`update`|`add`\s*/\s*`update`|leftover add/update",
    re.I,
)
_REMOVAL_MARK_RE = re.compile(r"remov|gone|retired|must not|teach|never", re.I)

# Statements that were true once and are false now, wherever they appear.
_STALE_STATEMENTS = [
    (
        re.compile(r"Path-B ingest\W{0,6}(is\W{0,6})?shipped", re.I),
        "Path-B ingest was removed in 1.0",
    ),
    (re.compile(r"\bunshipped\b", re.I), "stale 'unshipped' rule"),
    (re.compile(r"[A-Za-z]:\\[A-Za-z]"), "Windows path outside the repo"),
]


_REQUIRED = (
    "AGENTS.md",
    "AGENT-CONTEXT.md",
    "CLAUDE.md",
    ".claude/skills/memnet-repo/SKILL.md",
    ".cursor/rules/memnet-repo.mdc",
    ".cursor/rules/memnet-multitask.mdc",
    ".cursor/skills/SKILL-GRAPH.md",
    "docs/operations/multi-agent-sessions.md",
    "docs/application-notes/system/llm-system-dev-multitask.md",
)


def prose_files() -> list[Path]:
    files = [
        ROOT / "AGENTS.md",
        ROOT / "AGENT-CONTEXT.md",
        ROOT / "CLAUDE.md",
        ROOT / "docs" / "operations" / "multi-agent-sessions.md",
        ROOT / "docs" / "application-notes" / "system" / "llm-system-dev-multitask.md",
    ]
    files += sorted((ROOT / ".claude" / "skills").rglob("*.md"))
    files += sorted((ROOT / ".cursor" / "rules").glob("*.mdc"))
    files += sorted((ROOT / ".cursor" / "skills").rglob("*.md"))
    return files


def _rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def test_prose_scope_is_found():
    files = prose_files()
    assert len(files) >= 36, "agent prose scope shrank or moved; update prose_files()"
    missing = [_rel(f) for f in files if not f.is_file()]
    missing += [r for r in _REQUIRED if not (ROOT / r).is_file()]
    assert missing == [], f"in-scope prose file missing: {missing}"


def test_removed_surfaces_are_not_named_as_live():
    bad = []
    for f in prose_files():
        lines = f.read_text(encoding="utf-8").splitlines()
        for i, line in enumerate(lines):
            if not _REMOVED_RE.search(line):
                continue
            window = line + " " + (lines[i + 1] if i + 1 < len(lines) else "")
            if not _REMOVAL_MARK_RE.search(window):
                bad.append(f"{_rel(f)}:{i + 1}: {line.strip()[:100]}")
    assert bad == [], "removed surface named without a removal marker:\n" + "\n".join(bad)


def test_known_stale_statements_are_gone():
    bad = []
    for f in prose_files():
        for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), start=1):
            for rx, why in _STALE_STATEMENTS:
                if rx.search(line):
                    bad.append(f"{_rel(f)}:{i}: {why}")
    assert bad == [], "stale statement:\n" + "\n".join(bad)


def test_cited_repo_paths_exist():
    bad = []
    for f in prose_files():
        for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), start=1):
            if "restore" in line.lower():  # "do not restore `parts/novel-writer/`"
                continue
            for m in _PATH_RE.finditer(line):
                path = m.group(1)
                if ".memnet" in path:  # generated store dir
                    continue
                if not (ROOT / path).exists():
                    bad.append(f"{_rel(f)}:{i}: {path}")
    assert bad == [], "cited path does not exist:\n" + "\n".join(bad)


def test_relative_links_resolve():
    bad = []
    for f in prose_files():
        for m in _LINK_RE.finditer(f.read_text(encoding="utf-8")):
            target = m.group(1)
            if re.match(r"[A-Za-z][A-Za-z0-9+.-]*:", target):  # http:, mailto:
                continue
            if not (f.parent / target).resolve().exists():
                bad.append(f"{_rel(f)}: {target}")
    assert bad == [], "dead relative link:\n" + "\n".join(bad)


def test_cited_model_ids_exist():
    declared_req = set(_REQ_DECL_RE.findall(REQUIREMENTS.read_text(encoding="utf-8")))
    declared_ver = set(_VER_RE.findall(VERIFY.read_text(encoding="utf-8")))
    assert declared_req and declared_ver
    bad = []
    for f in prose_files():
        text = f.read_text(encoding="utf-8")
        bad += [f"{_rel(f)}: {r}" for r in sorted(set(_REQ_RE.findall(text)) - declared_req)]
        bad += [f"{_rel(f)}: {v}" for v in sorted(set(_VER_RE.findall(text)) - declared_ver)]
    assert bad == [], "model id cited but not declared in sysml-models/:\n" + "\n".join(bad)


def test_mcp_tool_table_matches_registered_tools():
    registered = set(_TOOL_DEF_RE.findall(SERVER.read_text(encoding="utf-8")))
    text = TOOL_TABLE.read_text(encoding="utf-8")
    section = text.split("## Tools", 1)[1].split("## Envelope", 1)[0]
    documented = set(_TOOL_ROW_RE.findall(section))
    assert registered, "no @mcp.tool found in server.py; update the pattern"
    missing = registered - documented
    extra = documented - registered
    assert missing == set(), f"tool missing from tool-parameters.md: {missing}"
    assert extra == set(), f"documented tool is not registered: {extra}"


def test_skill_product_version_matches_package():
    found = 0
    bad = []
    for f in prose_files():
        text = f.read_text(encoding="utf-8")
        for v in _PRODUCT_RE.findall(text):
            found += 1
            if v != __version__:
                bad.append(f"{_rel(f)}: product {v} != {__version__}")
        body = _PRODUCT_RE.sub("", text)
        if __version__ in body:
            bad.append(f"{_rel(f)}: body pins the package version (it lives in the package)")
    assert found >= 10, "no skill front matter carries product:"
    assert bad == [], "\n".join(bad)


# gql_read was removed in 1.0 (#376) and restored as a bounded lookup in 0.22.8 (#440).
# A line may say it was removed only if it also says it is back. The 0.22.5 release
# history (docs/ROADMAP.md) records the removal as a past event and is left alone.
_GQL_READ_RE = re.compile(r"gql[_-]read", re.I)
_REMOVED_WORD_RE = re.compile(r"remov|\bgone\b", re.I)
_BACK_RE = re.compile(r"\bback\b|restor", re.I)


def gql_read_docs() -> list[Path]:
    files = prose_files()
    files += [ROOT / "README.md"]
    files += sorted((ROOT / "docs").rglob("*.md"))
    return files


def test_gql_read_is_not_called_removed():
    bad = []
    for f in gql_read_docs():
        for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), start=1):
            if not _GQL_READ_RE.search(line) or not _REMOVED_WORD_RE.search(line):
                continue
            if _BACK_RE.search(line) or "0.22.5" in line:
                continue
            bad.append(f"{_rel(f)}:{i}: {line.strip()[:120]}")
    assert bad == [], (
        "gql_read named as removed, but it is back as a bounded lookup (#440):\n" + "\n".join(bad)
    )
