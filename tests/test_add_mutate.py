"""leftover add vs product mutate, and the removed update verb (#369)."""

from __future__ import annotations

import asyncio

from typer.testing import CliRunner

from memnet.cli import app
from memnet.session import get_session

runner = CliRunner()


def _open(schema_file) -> str:
    r1 = runner.invoke(app, ["session", "open", "--map-file", str(schema_file)])
    return r1.stdout.strip().split("|")[0].replace("@SESSION: ", "")


def _mutate(sid: str, text: str):
    return runner.invoke(app, ["mutate", "--stdin", "--session", sid], input=text + "\n")


def test_add_then_mutate_set(memnet_temp, schema_file):
    sid = _open(schema_file)
    line = "@PLR: PLR01|Beggar|1|0|0|0|bag"
    assert runner.invoke(app, ["add", line, "--session", sid]).exit_code == 0
    r = _mutate(sid, "MATCH (n:PLR {id: 'PLR01'}) SET n.wealth = 2")
    assert r.exit_code == 0, r.stderr
    got = runner.invoke(app, ["query", "pin-map", "--cue", "PLR01", "--session", sid])
    assert got.exit_code == 0, got.stderr
    assert "wealth: '2'" in got.stdout or "wealth: 2" in got.stdout


def test_add_two_same_nickname_gql(memnet_temp, schema_file):
    sid = _open(schema_file)
    line = (
        "CREATE (:PLR {id: 'PLR01', identity: 'Beggar', wealth: 1, "
        "cashflow: 0, monopoly: 0, reputation: 0, inventory: 'bag'})\n"
    )
    assert runner.invoke(app, ["add", "--stdin", "--session", sid], input=line).exit_code == 0
    dup = runner.invoke(app, ["add", "--stdin", "--session", sid], input=line)
    assert dup.exit_code == 0, dup.stderr


def test_mutate_set_not_found(memnet_temp, schema_file):
    sid = _open(schema_file)
    miss = _mutate(sid, "MATCH (n:PLR {id: 'PLR0l'}) SET n.wealth = 1")
    assert miss.exit_code != 0
    assert "not_found" in miss.stderr


def test_update_verb_is_gone(memnet_temp, schema_file):
    """#369: update is not a CLI command or an MCP tool; mutate takes its lines."""
    from memnet_mcp import server

    sid = _open(schema_file)
    r = runner.invoke(app, ["update", "--stdin", "--session", sid], input="MATCH (n) SET n.x = 1\n")
    assert r.exit_code == 2
    assert "No such command 'update'" in r.output
    tools = asyncio.run(server.mcp.list_tools())
    names = {t.name for t in tools}
    assert "mutate" in names
    assert "update" not in names


def test_mutate_renames_id(memnet_temp, schema_file):
    """#369: SET n.id renames on mutate (it was update-only); edges follow."""
    from memnet.mutate_gate import MutateGate

    sid = _open(schema_file)
    MutateGate(get_session(sid)).apply(
        [
            "CREATE (:PLR {id: 'PLR_BAD', identity: 'Hero', wealth: 1, cashflow: 0, "
            "monopoly: 0, reputation: 0, inventory: 'bag'})",
            "CREATE (:NPC {id: 'N01', name: 'Guide', traits: 'kind', corruption: 0, "
            "craft: 'none', funding_gap: 0, status: 'active', recycle: 'persistent'})",
            "MATCH (a {id: 'N01'}), (b {id: 'PLR_BAD'})\n"
            "CREATE (a)-[:seeks_help {id: 'NEW', recycle: 'persistent'}]->(b)",
        ],
        mode="add",
    )
    r = _mutate(sid, "MATCH (n {id: 'PLR_BAD'}) SET n.id = 'PLR01'")
    assert r.exit_code == 0, r.stderr
    ss = get_session(sid)
    assert ss.store.get("PLR_BAD") is None
    plr = ss.store.get("PLR01")
    assert plr is not None and plr.fields["identity"] == "Hero"
    edges = [e for e in ss.store.list_records("EDG") if e.fields.get("dist") == plr.hid]
    assert len(edges) == 1


def test_mutate_rename_merge_onto_taken_id(memnet_temp, schema_file):
    """#369: n.merge = true folds a renamed node onto the id already taken."""
    sid = _open(schema_file)
    r = _mutate(
        sid,
        "CREATE (:PLR {id: 'PLR_BAD', identity: 'Wrong'})\n"
        "CREATE (:PLR {id: 'PLR01', identity: 'Hero'})",
    )
    assert r.exit_code == 0, r.stderr
    refused = _mutate(sid, "MATCH (n {id: 'PLR_BAD'}) SET n.id = 'PLR01'")
    assert refused.exit_code != 0
    assert "id_occupied" in refused.stderr
    r = _mutate(sid, "MATCH (n {id: 'PLR_BAD'}) SET n.id = 'PLR01', n.merge = true")
    assert r.exit_code == 0, r.stderr
    assert "merged|PLR_BAD->PLR01" in r.stderr + r.stdout
    ss = get_session(sid)
    assert ss.store.get("PLR_BAD") is None
    assert ss.store.get("PLR01").fields["identity"] == "Hero"
