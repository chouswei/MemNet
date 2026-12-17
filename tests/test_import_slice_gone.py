"""The removed Path-B import verb (#375): import-slice and its ImportGuard hook."""

from __future__ import annotations

import asyncio
import importlib.util

from typer.testing import CliRunner

from memnet.cli import app
from memnet.mutate_gate import MutateGate
from memnet.session import open_session
from memnet.snapshot import load_snapshot_text, snapshot_text

runner = CliRunner()


def test_import_slice_verb_is_gone(memnet_temp, schema_file):
    """#375: import-slice is not a CLI command or an MCP tool."""
    from memnet_mcp import server

    sid = open_session(map_file=str(schema_file)).session_id
    r = runner.invoke(
        app, ["import-slice", "--from-session", sid, "--anchor", "TSK_a", "--session", sid]
    )
    assert r.exit_code == 2
    assert "No such command 'import-slice'" in r.output
    names = {t.name for t in asyncio.run(server.mcp.list_tools())}
    assert "mutate" in names
    assert "import_slice" not in names


def test_import_engine_modules_are_gone():
    """#375: the absorb engine and its optional cheap-LLM guard went with the verb."""
    assert importlib.util.find_spec("memnet.import_absorb") is None
    assert importlib.util.find_spec("memnet.cheap_llm_import_guard") is None


def test_snapshot_with_import_decision_rows_still_loads(memnet_temp):
    """#375: a decision row an import wrote (IGD tag in the session map) loads as a plain row."""
    ss = open_session(map_lines=["SCHEMA IGD ; fields=id outcome reason note"])
    MutateGate(ss).apply(
        [
            "CREATE (:IGD {id: 'IGD1', outcome: 'allow', reason: 'ok', "
            "note: 'import_guard:allow:ok'})"
        ],
        mode="mutate",
    )
    text = snapshot_text(ss)
    out = load_snapshot_text(text)
    row = out.store.get("IGD1")
    assert row is not None
    assert row.fields["outcome"] == "allow"
    assert snapshot_text(out).split("# map", 1)[1] == text.split("# map", 1)[1]
