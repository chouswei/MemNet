"""Declared locator index (#444, #450, MN-REQ-04.15, MN-VER-04-S09).

A map line may declare up to 4 fields to index:
``SCHEMA PART ; fields=id part_id name ; index=part_id``. A ``pin_map`` cue with
that kind and a locator on a declared key reads the matching rows from the
index instead of scanning every row of the kind, and gives the same answer.
"""

from __future__ import annotations

import re

import pytest

from memnet.exceptions import MemNetError
from memnet.in_process_engine import run_argv
from memnet.mutate_gate import MutateGate
from memnet.pin_map_composer import bounded_match_find
from memnet.registry import get_entry
from memnet.session import close_session, open_session
from memnet.tag_map import MAX_INDEX_KEYS, emit_schema_line, parse_schema_index

_FIELDS = ["id", "part_id", "name", "colour", "lot", "bin"]
_INDEXED = "SCHEMA PART ; fields=" + " ".join(_FIELDS) + " ; index=part_id"
_PLAIN = "SCHEMA PART ; fields=" + " ".join(_FIELDS)


def _apply(ss, *stmts):
    return MutateGate(ss).apply(list(stmts), mode="mutate", allow_new_relation=True)


def _seed(map_line: str):
    ss = open_session(map_lines=[map_line])
    rows = [
        ("P1", "PN-1", "bolt", "red"),
        ("P2", "PN-2", "nut", "blue"),
        ("P3", "PN-2", "nut", "red"),
        ("P4", "PN-3", "washer", "red"),
    ]
    rows += [(f"F{i}", f"FILL-{i}", "filler", "grey") for i in range(30)]
    _apply(
        ss,
        *[
            f"CREATE (:PART {{id: '{i}', part_id: '{p}', name: '{n}', colour: '{c}'}})"
            for i, p, n, c in rows
        ],
    )
    return ss


class _CountingTags(dict):
    """Counts reads of a kind's row set: the scan path in bounded_match_find."""

    def __init__(self, src, log):
        super().__init__(src)
        self._log = log

    def get(self, key, default=None):
        self._log.append(key)
        return super().get(key, default)


def _count_kind_walks(store) -> list:
    log: list = []
    store._by_tag = _CountingTags(store._by_tag, log)
    return log


def _code(exc: MemNetError) -> str:
    return exc.code


# --- the declaration is parsed -------------------------------------------------


def test_declaration_parsed(memnet_temp):
    line = "SCHEMA PART ; fields=" + " ".join(_FIELDS)
    assert parse_schema_index(line, _FIELDS) == []
    assert parse_schema_index(line + " ; index=part_id name", _FIELDS) == ["part_id", "name"]
    four = "part_id name colour lot"
    assert MAX_INDEX_KEYS == 4
    assert parse_schema_index(line + f" ; index={four}", _FIELDS) == four.split()
    ss = open_session(map_lines=[line + f" ; index={four}"])
    assert ss.tag_map.tags["PART"].index == four.split()
    assert emit_schema_line("PART", _FIELDS, four.split()) == line + f" ; index={four}"
    assert emit_schema_line("PART", _FIELDS, []) == line


# --- a cue on a declared key is a lookup, not a scan ----------------------------


def test_cue_on_declared_key_is_lookup_not_scan(memnet_temp):
    ss = _seed(_INDEXED)
    assert [r.fields["id"] for r in ss.store.match_value("PART", "part_id", "PN-2")] == [
        "P2",
        "P3",
    ]
    assert ss.store.match_value("PART", "name", "nut") is None  # undeclared key: scan

    walks = _count_kind_walks(ss.store)
    got = bounded_match_find(
        ss.store, kind="PART", locators=[("part_id", "PN-2")], keyword=None, limit=10
    )
    assert sorted(r.fields["id"] for r in got.seeds) == ["P2", "P3"]
    assert got.total == 2
    assert "PART" not in walks, "a cue on a declared key must not scan the kind"

    r = run_argv(
        [
            "query",
            "pin-map",
            "--kind",
            "PART",
            "--locator",
            "part_id=PN-2",
            "--session",
            ss.session_id,
        ]
    )
    assert r["exit_code"] == 0, r
    assert r["stdout"].splitlines()[0] == "## CueConflict |Q|=2"
    assert r["stdout"].count("part_id: 'PN-2'") == 2
    assert "PART" not in walks, "pin_map on a declared key must not scan the kind"


def test_cue_on_undeclared_key_still_scans(memnet_temp):
    ss = _seed(_INDEXED)
    walks = _count_kind_walks(ss.store)
    got = bounded_match_find(
        ss.store, kind="PART", locators=[("name", "nut")], keyword=None, limit=10
    )
    assert sorted(r.fields["id"] for r in got.seeds) == ["P2", "P3"]
    assert "PART" in walks, "an undeclared key scans the kind as before"


# --- the cue gives the same answer without the declaration ----------------------


@pytest.mark.parametrize(
    "args",
    [
        ["--kind", "PART", "--locator", "part_id=PN-2"],
        ["--kind", "PART", "--locator", "part_id=PN-2", "--locator", "colour=red"],
        ["--kind", "PART", "--locator", "part_id=PN-2", "--keyword", "nut"],
        ["--kind", "PART", "--locator", "name=nut"],
        ["--locator", "part_id=PN-2"],
        ["--kind", "PART", "--locator", "part_id=NONE"],
        ["--kind", "PART", "--locator", "id=P1"],
    ],
)
def test_cue_same_answer_without_declaration(memnet_temp, args):
    indexed = _seed(_INDEXED)
    plain = _seed(_PLAIN)
    a = run_argv(["query", "pin-map", *args, "--session", indexed.session_id])
    b = run_argv(["query", "pin-map", *args, "--session", plain.session_id])
    assert a["exit_code"] == b["exit_code"], (a, b)
    assert a["stdout"] == b["stdout"]


# --- the declaration survives session save/load ---------------------------------


def test_declaration_survives_session_save_load(memnet_temp, tmp_path):
    ss = _seed(_INDEXED)
    sid = ss.session_id
    path = tmp_path / "locator.snap"
    saved = run_argv(["session", "save", "--file", str(path), "--session", sid])
    assert saved["exit_code"] == 0, saved["stderr"]
    assert "; index=part_id" in path.read_text(encoding="utf-8")
    close_session(sid)
    loaded = run_argv(["session", "load", "--file", str(path), "--keep-id"])
    assert loaded["exit_code"] == 0, loaded["stderr"]
    entry = get_entry(sid)
    assert entry is not None
    assert entry.tag_map.tags["PART"].index == ["part_id"]
    hits = entry.store.match_value("PART", "part_id", "PN-2")
    assert hits is not None and sorted(r.fields["id"] for r in hits) == ["P2", "P3"]


# --- an invalid declaration refuses invalid_schema ------------------------------


@pytest.mark.parametrize(
    ("decl", "message"),
    [
        ("id", "SCHEMA PART index: id is always indexed"),
        ("weight", "SCHEMA PART index: weight is not a field"),
        ("part_id name colour lot bin", "SCHEMA PART index: at most 4 keys"),
    ],
)
def test_invalid_declaration_refuses_invalid_schema(memnet_temp, decl, message):
    line = "SCHEMA PART ; fields=" + " ".join(_FIELDS) + f" ; index={decl}"
    with pytest.raises(MemNetError) as ei:
        parse_schema_index(line, _FIELDS)
    assert _code(ei.value) == "invalid_schema"
    assert message in str(ei.value)
    with pytest.raises(MemNetError) as ej:
        open_session(map_lines=[line])
    assert _code(ej.value) == "invalid_schema"
    assert message in str(ej.value)


def test_invalid_declaration_refuses_on_cli_open(memnet_temp, tmp_path):
    path = tmp_path / "bad.map"
    path.write_text("SCHEMA PART ; fields=" + " ".join(_FIELDS) + " ; index=id\n", encoding="utf-8")
    r = run_argv(["session", "open", "--map-file", str(path)])
    assert r["exit_code"] != 0, r
    m = re.search(r"@ERR: (\w+)\|", r["stderr"])
    assert m and m.group(1) == "invalid_schema", r
