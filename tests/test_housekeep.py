"""Housekeeping tests."""

from __future__ import annotations

import asyncio

import pytest
from typer.testing import CliRunner

from memnet.cli import app

runner = CliRunner()

_GONE = [
    ["housekeep", "stale"],
    ["housekeep", "orphans"],
    ["housekeep", "recyclable"],
    ["housekeep", "prune", "stale"],
    ["housekeep", "prune", "orphans"],
    ["housekeep", "prune", "recyclable"],
    ["housekeep", "prune", "recyclable", "--apply"],
]


def _open(schema_file) -> str:
    r = runner.invoke(app, ["session", "open", "--map-file", str(schema_file)])
    return r.stdout.strip().split("|")[0].replace("@SESSION: ", "")


@pytest.mark.parametrize("argv", _GONE, ids=lambda a: " ".join(a))
def test_housekeep_policy_verbs_are_gone(memnet_temp, schema_file, argv):
    """#375: stale / orphans / recyclable and their prunes are not CLI commands."""
    sid = _open(schema_file)
    r = runner.invoke(app, [*argv, "--session", sid])
    assert r.exit_code == 2
    assert "No such command" in r.output


def test_housekeep_policy_verbs_are_not_mcp_tools():
    """#375: MCP keeps housekeep_stats only; no stale / orphans / recyclable / prune tool."""
    pytest.importorskip("mcp")
    from memnet_mcp import server

    names = {t.name for t in asyncio.run(server.mcp.list_tools())}
    assert "housekeep_stats" in names
    assert not {n for n in names if "prune" in n or "orphan" in n or "recyclable" in n}
    assert not {n for n in names if n.startswith("housekeep_") and n != "housekeep_stats"}


def test_kept_housekeep_verbs_still_run(memnet_temp, schema_file, workflow_file):
    """#375: stats, dangling and prune dangling stay; stats still counts recyclable rows."""
    sid = _open(schema_file)
    runner.invoke(app, ["add", "--file", str(workflow_file), "--session", sid])
    runner.invoke(
        app,
        ["mutate", "--stdin", "--session", sid],
        input=(
            "MATCH (n:TSK {id: 'T01'}) "
            "SET n.deadline = '0', n.status = 'settled', n.recycle = 'delete_on_settle'\n"
        ),
    )
    stats = runner.invoke(app, ["housekeep", "stats", "--session", sid])
    assert stats.exit_code == 0, stats.output
    recyclable = next(ln for ln in stats.stdout.splitlines() if ln.startswith("@STAT: recyclable|"))
    assert int(recyclable.split("|")[1]) >= 1
    dangling = runner.invoke(app, ["housekeep", "dangling", "--session", sid])
    assert dangling.exit_code == 0, dangling.output
    dry = runner.invoke(app, ["housekeep", "prune", "dangling", "--session", sid])
    assert dry.exit_code == 0, dry.output
    assert "would-delete" in dry.stderr
    still = runner.invoke(
        app, ["read", "list", "--tag", "TSK", "--where", "id=T01", "--session", sid]
    )
    assert still.exit_code == 0
    assert "T01" in still.stdout
