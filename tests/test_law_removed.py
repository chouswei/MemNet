"""The built-in LAW tag is removed (MN-REQ-16.1..16.5, MN-VER-16-S01..S03).

S01 (16.1, 16.5): no LAW fixed tag, no MCP seed, no cap; every stored row counts.
S02 (16.2, 16.3): old snapshots / maps load; LAW rows, SCHEMA LAW and edges on LAW
rows are dropped; one counted notice per load, none when no LAW row was dropped.
S03 (16.4): a new LAW write is refused ``law_removed`` and writes nothing.
"""

from __future__ import annotations

import asyncio
import importlib
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from memnet.cli import app
from memnet.config import Caps
from memnet.exceptions import MemNetError
from memnet.fixed_tags import FIXED_TAGS
from memnet.help_text import agent_guide_text, examples_map_text, fields_text, guide_text
from memnet.mutate_gate import MutateGate
from memnet.output import reset_warn_budget
from memnet.pin_map_composer import PinMapComposer
from memnet.session import open_session
from memnet.snapshot import load_snapshot_text, snapshot_text

runner = CliRunner()
_FIXTURES = Path(__file__).parent / "fixtures"

_RELATIONS = "".join(f"@REL: {r}\n" for r in ("knows", "governs", "links", "seeks_help"))


def _snap(rows: list[str], *, schema_law: bool = True) -> str:
    return (
        "# memnet-snapshot-v1\n"
        "@SNAP: 2|mn_d961bc0b|2026-12-17T05:37:10.654884Z"
        "|2026-12-17T06:37:10.654884Z|60|1|2026-12-17T05:37:10.672172Z\n"
        '#@ACL:{"bind":null,"callers":[],"enabled":false}\n'
        "# map\n"
        "SCHEMA EDG ; fields=id src relation dist at attrs recycle\n"
        + ("SCHEMA LAW ; fields=id name cycle mechanism constraint\n" if schema_law else "")
        + "SCHEMA NPC ; fields=id name traits corruption craft funding_gap status recycle\n"
        "# relations\n" + _RELATIONS + "# records\n" + "".join(r + "\n" for r in rows)
    )


_NPC1 = "@NPC: N01|Guide|kind|0|none|0|active|persistent"
_NPC2 = "@NPC: N02|Smith|gruff|0|iron|0|active|persistent"
_OLD_ROWS = [
    "@LAW: LAW01|EDG|on_context|hide|settled_edg_unless_anchor",
    "@LAW: LAW02|*|on_add|unique|one_id_add_then_update",
    _NPC1,
    _NPC2,
    "@EDG: E01|N01|knows|N02||persistent",
    "@EDG: E02|LAW01|governs|N01||persistent",
    "@EDG: E03|N02|links|LAW02||persistent",
]


def _warns(err: str) -> list[str]:
    return [ln for ln in err.splitlines() if ln.startswith("@WRN: law_dropped")]


# ---- S01 / 16.1, 16.5 -------------------------------------------------------


def test_law_is_not_a_fixed_tag_or_cap(monkeypatch):
    assert "LAW" not in FIXED_TAGS
    monkeypatch.setenv("MEMNET_MAX_LAW", "1")
    caps = Caps()  # the variable is ignored, not an error
    assert not hasattr(caps, "max_law")
    for text in (guide_text(), guide_text(loose=True), agent_guide_text(), fields_text()):
        assert "LAW" not in text
    assert "LAW" not in examples_map_text()


def test_no_law_seed_module_or_row_special_case():
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("memnet_mcp.seed")
    from memnet.mem_store import MemStore

    assert not hasattr(MemStore, "law_count")


def test_mcp_session_open_commits_seed_lines_as_given(memnet_temp, schema_file):
    from memnet_mcp.server import housekeep_stats, session_open

    open_raw = asyncio.run(
        session_open(map_lines=schema_file.read_text(encoding="utf-8").strip().splitlines())
    )
    payload = json.loads(open_raw)
    assert payload["exit_code"] == 0, payload
    assert "LAW" not in payload["stdout"]
    stats = json.loads(asyncio.run(housekeep_stats(session=payload["session_id"])))
    assert "rows|0" in stats["stdout"], stats["stdout"]


def test_every_stored_row_counts_toward_the_row_cap(memnet_temp, schema_file):
    ss = open_session(map_file=str(schema_file))
    MutateGate(ss).apply(
        [
            "CREATE (:CFG {id: 'CFG01', world: 'w', economy: 'e', identity: 'i', "
            "core_ability: 'c', crisis: 'x'})",
        ],
        mode="mutate",
    )
    assert ss.store.row_count_non_law() == 1


# ---- S02 / 16.2, 16.3 -------------------------------------------------------


def test_old_snapshot_with_law_rows_loads_and_drops_them(memnet_temp, capsys):
    reset_warn_budget()
    ss = load_snapshot_text(_snap(_OLD_ROWS))
    assert ss.store.get("N01") is not None and ss.store.get("N02") is not None
    assert ss.store.get("LAW01") is None and ss.store.get("LAW02") is None
    assert "LAW" not in ss.tag_map.tag_names()
    assert ss.store.row_count_non_law() == 3  # N01, N02 and the one edge not touching a LAW row
    edges = [r for r in ss.store.list_records("EDG")]
    assert [e.fields.get("relation") for e in edges] == ["knows"]
    text = snapshot_text(ss)
    assert "LAW" not in text
    again = load_snapshot_text(text)
    assert again.store.row_count_non_law() == 3


def test_law_drop_reports_one_counted_notice_per_load(memnet_temp, capsys):
    reset_warn_budget()
    load_snapshot_text(_snap(_OLD_ROWS))
    err = capsys.readouterr().err
    assert _warns(err) == ["@WRN: law_dropped|2"], err  # once, a count, not per row


def test_load_without_law_rows_gives_no_notice(memnet_temp, capsys):
    reset_warn_budget()
    load_snapshot_text(_snap([_NPC1, _NPC2]))  # SCHEMA LAW line alone drops no row
    load_snapshot_text(_snap([_NPC1], schema_law=False))
    for name in ("snapshot-0.19.18.snap", "snapshot-0.19.27.snap"):
        load_snapshot_text((_FIXTURES / name).read_text(encoding="utf-8"))
    assert _warns(capsys.readouterr().err) == []


def test_law_rows_are_not_a_cap_on_load(memnet_temp, capsys):
    reset_warn_budget()
    rows = [f"@LAW: LAW{i:03d}|n|on_add|m|c" for i in range(150)] + [_NPC1]
    ss = load_snapshot_text(_snap(rows))
    assert ss.store.row_count_non_law() == 1
    assert _warns(capsys.readouterr().err) == ["@WRN: law_dropped|150"]


def test_session_open_map_with_schema_law_loads(memnet_temp, schema_file, capsys):
    reset_warn_budget()
    lines = schema_file.read_text(encoding="utf-8").strip().splitlines()
    lines.append("SCHEMA LAW ; fields=id name cycle mechanism constraint")
    ss = open_session(map_lines=lines)
    assert "LAW" not in ss.tag_map.tag_names()
    assert _warns(capsys.readouterr().err) == []  # a map has no rows to drop


def test_restart_restore_of_a_law_session_loads_cleanly(memnet_temp, capsys):
    reset_warn_budget()
    ss = load_snapshot_text(_snap(_OLD_ROWS), keep_id=True, preserve_clocks=True)
    assert ss.store.row_count_non_law() == 3
    assert _warns(capsys.readouterr().err) == ["@WRN: law_dropped|2"]


def test_pin_map_walk_and_outline_ignore_dropped_law(memnet_temp):
    ss = load_snapshot_text(_snap(_OLD_ROWS))
    out = PinMapComposer(ss).compose(anchor="N01")[1]
    assert "LAW" not in out and "Guide" in out
    outline = PinMapComposer(ss).compose()[1]
    assert "LAW" not in outline


# ---- S03 / 16.4 -------------------------------------------------------------

_LAW_WRITES = [
    ["CREATE (:LAW {id: 'LAW01', name: 'x', cycle: 'on_add', mechanism: 'm', constraint: 'c'})"],
    ["MERGE (:LAW {id: 'LAW01', name: 'x', cycle: 'on_add', mechanism: 'm', constraint: 'c'})"],
]


@pytest.mark.parametrize("lines", _LAW_WRITES)
def test_mutate_law_write_refused(memnet_temp, schema_file, lines):
    ss = open_session(map_file=str(schema_file))
    with pytest.raises(MemNetError) as exc:
        MutateGate(ss).apply(lines, mode="mutate")
    assert exc.value.code == "law_removed"
    assert ss.store.row_count_non_law() == 0


def test_leftover_add_law_write_refused(memnet_temp, schema_file):
    ss = open_session(map_file=str(schema_file))
    with pytest.raises(MemNetError) as exc:
        MutateGate(ss).apply(["@LAW: LAW01|x|on_add|m|c"], mode="add")
    assert exc.value.code == "law_removed"
    assert ss.store.row_count_non_law() == 0


def test_schema_law_declaration_in_a_write_refused(memnet_temp, schema_file):
    ss = open_session(map_file=str(schema_file))
    with pytest.raises(MemNetError) as exc:
        MutateGate(ss).apply(
            ["SCHEMA LAW ; fields=id name cycle mechanism constraint"], mode="add"
        )
    assert exc.value.code == "law_removed"
    assert "LAW" not in ss.tag_map.tag_names()


def test_refusal_does_not_partially_write_the_batch(memnet_temp, schema_file):
    ss = open_session(map_file=str(schema_file))
    batch = [
        "CREATE (:CFG {id: 'CFG01', world: 'w', economy: 'e', identity: 'i', "
        "core_ability: 'c', crisis: 'x'})",
        *_LAW_WRITES[0],
    ]
    with pytest.raises(MemNetError) as exc:
        MutateGate(ss).apply(batch, mode="mutate")
    assert exc.value.code == "law_removed"
    assert ss.store.row_count_non_law() == 0


def test_cli_mutate_law_write_names_law_removed(memnet_temp, schema_file):
    sid = open_session(map_file=str(schema_file)).session_id
    r = runner.invoke(app, ["mutate", "--session", sid, _LAW_WRITES[0][0]])
    assert r.exit_code != 0
    assert "law_removed" in r.output


def test_mcp_session_open_law_seed_line_refused(memnet_temp, schema_file):
    from memnet_mcp.server import session_open

    raw = asyncio.run(
        session_open(
            map_lines=schema_file.read_text(encoding="utf-8").strip().splitlines(),
            seed_lines=["@LAW: LAW01|x|on_add|m|c"],
        )
    )
    payload = json.loads(raw)
    assert payload["exit_code"] != 0
    assert any("law_removed" in e for e in payload["errors"]), payload["errors"]
