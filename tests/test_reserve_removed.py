"""Neighbourhood reserves are removed in 1.0 (#375).

No reserve / extend / release verb or MCP tool, no mutate llm_id / rid, no
``## Reserves`` section on pin-map replies, no reserve state on a session, and a
snapshot that 0.22.x wrote while a lease was held still loads.
"""

from __future__ import annotations

import asyncio
import importlib
import inspect

import pytest
from typer.testing import CliRunner

from memnet.admin_usage import _pressure_snapshot, note_error, reset_pressure
from memnet.cli import app
from memnet.mutate_gate import MutateGate
from memnet.pin_map_composer import PinMapComposer
from memnet.registry import SessionEntry
from memnet.session import SessionStore, open_session
from memnet.snapshot import load_snapshot_text, snapshot_text

runner = CliRunner()

_SEED = [
    "CREATE (:PLR {id: 'PLR01', identity: 'Hero', wealth: 1, cashflow: 0, monopoly: 0, "
    "reputation: 0, inventory: 'bag'})",
    "CREATE (:NPC {id: 'N01', name: 'Guide', traits: 'kind', corruption: 0, craft: 'none', "
    "funding_gap: 0, status: 'active', recycle: 'persistent'})",
    "CREATE (:NPC {id: 'N02', name: 'Smith', traits: 'gruff', corruption: 0, craft: 'iron', "
    "funding_gap: 0, status: 'active', recycle: 'persistent'})",
    "MATCH (a {id: 'N01'}), (b {id: 'PLR01'}) "
    "CREATE (a)-[:seeks_help {id: 'E01', recycle: 'persistent'}]->(b)",
    "MATCH (a {id: 'N02'}), (b {id: 'PLR01'}) "
    "CREATE (a)-[:knows {id: 'E02', recycle: 'persistent'}]->(b)",
]

_SMITH = (
    "(:NPC {name: 'Smith', traits: 'gruff', corruption: 0, craft: 'iron', funding_gap: 0, "
    "status: 'active'})"
)
_GUIDE = (
    "(:NPC {name: 'Guide', traits: 'kind', corruption: 0, craft: 'none', funding_gap: 0, "
    "status: 'active'})"
)
_HERO = (
    "(:PLR {identity: 'Hero', wealth: 1, cashflow: 0, monopoly: 0, reputation: 0, "
    "inventory: 'bag'})"
)

# Replies of the code before this change (origin/master 22b5da1) for the same session,
# which held no lease: the reply bytes must not move.
_PLAIN_REPLY = (
    f"{_SMITH}\n{_GUIDE}\n{_HERO}\n{_SMITH}-[:knows]->{_HERO}\n{_GUIDE}-[:seeks_help]->{_HERO}\n"
)
_TRUNCATED_REPLY = (
    f"## Truncation truncated=true M=2 omitted=3 reason=max_rows\n{_SMITH}\n{_HERO}\n"
)

# Written by memnet 0.22.4 ``snapshot_text`` while llm_id=coder_a held lease R1 on PLR01
# (``reserve(..., anchor="PLR01", depth=1, ttl_s=3600)``). 0.22.x never wrote reserve
# lines into a snapshot, so the file is plain graph state.
_RELATIONS = """
allocates bind binds calls connects constrained_by contains declaredIn
defines delegates dependsOn documents flowOf governs hasPort helps
implements inFile includes knows links maps_to memberOf member_of
mentions next on_net overrides owns paired_with pipe preempts
produces realizes reports_to satisfies seeks_help tests triggers typedBy
uses
""".split()
_SNAPSHOT_0_22_4 = (
    "# memnet-snapshot-v1\n"
    "@SNAP: 2|mn_d961bc0b|2026-12-17T05:37:10.654884Z"
    "|2026-12-17T06:37:10.654884Z|60|1|2026-12-17T05:37:10.672172Z\n"
    '#@ACL:{"bind":null,"callers":[],"enabled":false}\n'
    "# map\n"
    "SCHEMA BIZ ; fields=id name type location profit cashflow employees recycle\n"
    "SCHEMA CFG ; fields=id world economy identity core_ability crisis\n"
    "SCHEMA EDG ; fields=id src relation dist at attrs recycle\n"
    "SCHEMA LAW ; fields=id name cycle mechanism constraint\n"
    "SCHEMA NPC ; fields=id name traits corruption craft funding_gap status recycle\n"
    "SCHEMA PLR ; fields=id identity wealth cashflow monopoly reputation inventory\n"
    "SCHEMA PRD ; fields=id name type cost price status\n"
    "SCHEMA SYS ; fields=id round time deficit revenue chaos exchange_rate\n"
    "SCHEMA TEC ; fields=id name domain status effect\n"
    "SCHEMA TSK ; fields=id goal deadline status recycle\n"
    + "# relations\n"
    + "".join(f"@REL: {rel}\n" for rel in _RELATIONS)
    + "# records\n"
    + "@PLR: PLR01|Hero|1|0|0|0|bag\n"
)


def _cli(*argv: str):
    return runner.invoke(app, list(argv))


@pytest.mark.parametrize(
    "argv",
    [
        ("reserve", "--anchor", "PLR01", "--llm-id", "a"),
        ("extend", "--llm-id", "a", "--rid", "R1"),
        ("release", "--llm-id", "a", "--rid", "R1"),
    ],
)
def test_reserve_verbs_are_gone(memnet_temp, argv):
    r = _cli(*argv)
    assert r.exit_code == 2
    assert f"No such command '{argv[0]}'" in r.output


def test_reserve_tools_are_gone():
    from memnet_mcp import server

    names = {t.name for t in asyncio.run(server.mcp.list_tools())}
    assert "mutate" in names and "pin_map" in names
    assert not names & {"reserve", "extend", "release"}


def test_mutate_takes_no_llm_id_or_rid(memnet_temp, schema_file):
    from memnet_mcp import server

    sid = open_session(map_file=str(schema_file)).session_id
    for flag in ("--llm-id", "--rid"):
        r = _cli("mutate", "--session", sid, flag, "x", "MATCH (n {id: 'N'}) SET n.a = 1")
        assert r.exit_code == 2, flag
        assert "No such option" in r.output, flag
    for tool in (server.mutate, server.add):
        params = inspect.signature(tool).parameters
        assert "llm_id" not in params and "rid" not in params
        assert "lease" in params, "the SessionBind lease (ACL) stays"
    gate = inspect.signature(MutateGate.apply).parameters
    assert "llm_id" not in gate and "rid" not in gate


def test_reserve_module_and_session_state_are_gone(memnet_temp, schema_file):
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("memnet.neighbourhood_reserve")
    assert "reserves" not in SessionEntry.__dataclass_fields__
    assert not hasattr(SessionStore, "reserves")
    reset_pressure()
    note_error("reserve_conflict", "x")
    assert "reserve_conflict" not in _pressure_snapshot()


def test_pin_map_reply_bytes_unchanged_without_reserves(memnet_temp, schema_file):
    ss = open_session(map_file=str(schema_file))
    MutateGate(ss).apply(_SEED, mode="add")
    assert PinMapComposer(ss).compose(anchor="PLR01")[1] == _PLAIN_REPLY
    assert PinMapComposer(ss).compose(anchor="PLR01", max_rows=2)[1] == _TRUNCATED_REPLY
    assert "## Reserves" not in _PLAIN_REPLY


def test_0_22_snapshot_saved_under_a_lease_still_loads(memnet_temp):
    ss = load_snapshot_text(_SNAPSHOT_0_22_4)
    assert ss.store.get("PLR01").fields["identity"] == "Hero"
    assert ss.store.row_count_non_law() == 1
    assert not hasattr(ss, "reserves")
    text = PinMapComposer(ss).compose(anchor="PLR01")[1]
    assert "## Reserves" not in text and "RSV" not in text
    MutateGate(ss).apply(["MATCH (n {id: 'PLR01'}) SET n.wealth = 9"], mode="mutate")
    assert ss.store.get("PLR01").fields["wealth"] == "9"
    assert "@PLR: PLR01|Hero|9|0|0|0|bag" in snapshot_text(ss)
