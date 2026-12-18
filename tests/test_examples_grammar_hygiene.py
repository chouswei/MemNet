"""Honesty-c bundled examples grammar hygiene (teach only)."""

from __future__ import annotations

from pathlib import Path

from memnet.config import examples_dir
from memnet.mutate_gate import MutateGate
from memnet.session import open_session

_EXAMPLES = examples_dir()
_PIPE_BANNER = "LEFTOVER @TAG PIPE"
_NICK_BANNER = "leftover nickname"


def _schema_fields(kind: str, map_text: str) -> list[str]:
    for line in map_text.splitlines():
        stripped = line.strip()
        if stripped.startswith(f"SCHEMA {kind} "):
            _, rhs = stripped.split("fields=", 1)
            return rhs.split()
    raise AssertionError(f"SCHEMA {kind} missing")


def test_demo_gql_seed_keeps_nickname_lookup(memnet_temp):
    """CLI/MCP nickname fixtures stay: get('CFG01') after leftover-id seed."""
    header = (_EXAMPLES / "workflow.example.txt").read_text(encoding="utf-8")[:800]
    assert _NICK_BANNER in header.lower() or "leftover nickname" in header
    assert "not GraphElement identity" in header or "Not GraphElement identity" in header
    assert "leftover LAW text" in header
    ss = open_session(map_file=str(_EXAMPLES / "schema.example.txt"))
    result = MutateGate(ss).apply(
        (_EXAMPLES / "workflow.example.txt").read_text(encoding="utf-8").splitlines(),
        mode="add",
    )
    assert result.dialect == "gql"
    assert ss.store.get("CFG01") is not None
    assert ss.store.get("N01") is not None
    assert ss.store.get("E01") is not None


def test_coding_gql_seed_keeps_nickname_lookup(memnet_temp):
    header = (_EXAMPLES / "workflow.coding.example.txt").read_text(encoding="utf-8")[:900]
    assert "leftover nickname" in header
    ss = open_session(map_file=str(_EXAMPLES / "schema.coding.example.txt"))
    result = MutateGate(ss).apply(
        (_EXAMPLES / "workflow.coding.example.txt").read_text(encoding="utf-8").splitlines(),
        mode="add",
    )
    assert result.dialect == "gql"
    assert ss.store.get("CFG01") is not None
    assert ss.store.get("MOD_cli") is not None


def test_pipe_seeds_quarantined_not_gql_teach():
    for name in (
        "workflow.rto-remote.example.txt",
        "workflow.memnet-codebase.snap.txt",
    ):
        head = (_EXAMPLES / name).read_text(encoding="utf-8")[:600]
        assert _PIPE_BANNER in head
        assert "NOT agent GQL" in head
        assert "Do not teach this file as mutate" in head
        body_lines = [
            ln.strip()
            for ln in Path(_EXAMPLES / name).read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.strip().startswith("#")
        ]
        assert body_lines[0].startswith("@"), name
        assert not body_lines[0].startswith("CREATE"), name


def test_examples_readme_pipe_section_and_no_sysml_reader():
    readme = (_EXAMPLES / "README.md").read_text(encoding="utf-8")
    assert "leftover pipe quarantine" in readme.lower() or "leftover `@TAG` pipe" in readme
    assert 'get("CFG01")' in readme
    # #377: MemNet keeps no SysML reader, so no SysML map or snippet ships here.
    assert not (_EXAMPLES / "schema.sysml.example.txt").exists()
    assert not (_EXAMPLES / "workflow.sysml.snippet.example.txt").exists()
    assert "schema.sysml.example.txt" not in readme
