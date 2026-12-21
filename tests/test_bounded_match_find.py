"""BoundedMatchFind (#73) — the pin-map cue list (find folded into pin-map, #376)."""

from __future__ import annotations

from typer.testing import CliRunner

from memnet.cli import app
from memnet.config import examples_dir

runner = CliRunner()
_CODING_MAP = examples_dir() / "schema.coding.example.txt"


def _open(memnet_temp) -> str:
    del memnet_temp
    r = runner.invoke(app, ["session", "open", "--map-file", str(_CODING_MAP)])
    assert r.exit_code == 0, r.stderr
    return r.stdout.strip().split("|")[0].replace("@SESSION: ", "")


def _seed_three_tsk(sid: str) -> None:
    batch = (
        "\n".join(
            [
                "CREATE (:TSK {id: 'TSK_a', goal: 'alpha', status: 'in_progress'})",
                "CREATE (:TSK {id: 'TSK_b', goal: 'beta', status: 'in_progress'})",
                "CREATE (:TSK {id: 'TSK_c', goal: 'gamma', status: 'in_progress'})",
                "CREATE (:MOD {id: 'MOD_z', path: 'z.py', summary: 'file', status: 'active'})",
            ]
        )
        + "\n"
    )
    add = runner.invoke(app, ["add", "--stdin", "--session", sid], input=batch)
    assert add.exit_code == 0, add.stderr


def test_find_verbs_are_gone(memnet_temp):
    """#376: query find / typed-walk and their MCP tools are removed (gql-read is back, #440)."""
    import asyncio

    from memnet_mcp import server

    sid = _open(memnet_temp)
    for verb in ("find", "typed-walk"):
        r = runner.invoke(app, ["query", verb, "--session", sid])
        assert r.exit_code == 2, (verb, r.output)
        assert f"No such command '{verb}'" in r.output
    names = {t.name for t in asyncio.run(server.mcp.list_tools())}
    assert "pin_map" in names
    assert not names & {"find", "typed_walk"}
    assert "gql_read" in names


def test_find_kind_cue_conflict_not_silent_first_n(memnet_temp):
    sid = _open(memnet_temp)
    _seed_three_tsk(sid)
    r = runner.invoke(
        app, ["query", "pin-map", "--kind", "TSK", "--max-rows", "2", "--session", sid]
    )
    assert r.exit_code == 0, r.stderr
    assert "CueConflict" in r.stdout
    assert "|Q|=3" in r.stdout
    assert "MOD_z" not in r.stdout
    assert "RETURN" not in r.stdout
    assert "(:LAW" not in r.stdout
    assert "-[:" not in r.stdout
    assert r.stdout.count("(:TSK") == 2  # one page of Q; |Q| is the true count


def test_depth_zero_is_the_seed_only(memnet_temp):
    """#376: pin-map --depth 0 gives the seed node with no neighbourhood (find's one hit)."""
    sid = _open(memnet_temp)
    _seed_three_tsk(sid)
    link = "MATCH (a {id: 'TSK_a'}), (b {id: 'MOD_z'}) CREATE (a)-[:uses]->(b)\n"
    add = runner.invoke(app, ["add", "--stdin", "--session", sid], input=link)
    assert add.exit_code == 0, add.stderr
    base = ["query", "pin-map", "--locator", "id=TSK_a", "--session", sid]
    seed = runner.invoke(app, [*base, "--depth", "0"])
    assert seed.exit_code == 0, seed.stderr
    assert seed.stdout == "(:TSK {goal: 'alpha', status: 'in_progress'})\n"
    hood = runner.invoke(app, [*base, "--depth", "1"])
    assert "MOD" in hood.stdout and "-[:" in hood.stdout


def test_find_locator_and_keyword(memnet_temp):
    sid = _open(memnet_temp)
    _seed_three_tsk(sid)
    loc = runner.invoke(
        app,
        [
            "query",
            "pin-map",
            "--kind",
            "MOD",
            "--locator",
            "path=z.py",
            "--depth",
            "0",
            "--session",
            sid,
        ],
    )
    assert loc.exit_code == 0, loc.stderr
    assert "path: 'z.py'" in loc.stdout
    kw = runner.invoke(
        app,
        ["query", "pin-map", "--keyword", "gamma", "--depth", "0", "--session", sid],
    )
    assert kw.exit_code == 0, kw.stderr
    assert "goal: 'gamma'" in kw.stdout
    assert "goal: 'alpha'" not in kw.stdout
