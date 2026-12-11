"""Bind ports, ``carries`` and ``wire`` on an edge commit, save and load back.

On 0.21.2 a ``:bind`` edge with ``fromPort`` / ``toPort`` could not be written
to a session: mutate refused ``snapshot_unsaveable|EDG nick=E_vin
field=src_port fixed_tag extra``, because the engine stores the ports as
``src_port`` / ``dist_port`` on the EDG row and the fixed EDG SCHEMA had no
such columns. ``carries`` and ``wire`` on any edge failed the same way.

These four keys are now optional EDG columns. Save names the ones some row
holds after the fixed EDG fields, each once however many rows hold it, and
load reads them back. A snapshot with none of them is byte-identical to one
0.21.2 writes. Any other key on a fixed-tag row still fails closed.
"""

from __future__ import annotations

import pytest

from memnet.exceptions import MemNetError
from memnet.fixed_tags import EDG_FIELDS
from memnet.mutate_gate import MutateGate
from memnet.pin_map_composer import record_to_gql_line
from memnet.session import open_session
from memnet.session_bytes import full_recount_total, incremental_total
from memnet.snapshot import load_snapshot, load_snapshot_text, snapshot_text, write_snapshot

MAP = ["SCHEMA CMP ; fields=id name ports"]
PLAIN_EDG = "SCHEMA EDG ; fields=" + " ".join(EDG_FIELDS)


def _session():
    ss = open_session(map_lines=list(MAP))
    MutateGate(ss).apply(
        [
            "CREATE (:CMP {id: 'vin', name: 'Vin', ports: 'p;n'})",
            "CREATE (:CMP {id: 'rin', name: 'Rin', ports: 'a;b'})",
            "CREATE (:CMP {id: 'u1', name: 'U1', ports: 'inm;inp;out'})",
        ],
        mode="mutate",
    )
    return ss


def _bind(ss, eid: str, a: str, b: str, fp: str, tp: str, extra: str = "") -> None:
    MutateGate(ss).apply(
        [
            f"MATCH (a {{id: '{a}'}}), (b {{id: '{b}'}}) "
            f"CREATE (a)-[:bind {{id: '{eid}', fromPort: '{fp}', toPort: '{tp}'{extra}}}]->(b)"
        ],
        mode="mutate",
    )


def _edge(ss, eid: str):
    return ss.store.resolve_one(eid)


def _no_ends(rec) -> dict[str, str]:
    return {k: v for k, v in rec.fields.items() if k not in ("src", "dist")}


def _schema_line(text: str, tag: str) -> str:
    return next(ln for ln in text.split("\n") if ln.startswith(f"SCHEMA {tag} ;"))


def _body(text: str) -> str:
    """The snapshot from its map section on (the @SNAP line carries the session id)."""
    return text[text.index("\n# map") :]


def test_bind_edge_with_ports_commits(memnet_temp):
    ss = _session()
    _bind(ss, "E_vin", "vin", "rin", "p", "a", ", carries: 'I'")
    edge = _edge(ss, "E_vin")
    assert edge is not None
    assert edge.fields["src_port"] == "p"
    assert edge.fields["dist_port"] == "a"
    assert edge.fields["carries"] == "I"
    line = record_to_gql_line(edge, store=ss.store)
    assert "[:bind {fromPort: 'p', toPort: 'a', carries: 'I'}]" in line


@pytest.mark.parametrize("prop", ["carries: 'I'", "wire: 'w1'"])
def test_carries_and_wire_on_a_relation_commit(memnet_temp, prop):
    ss = _session()
    MutateGate(ss).apply(
        [
            "MATCH (a {id: 'vin'}), (b {id: 'rin'}) "
            f"CREATE (a)-[:helps {{id: 'E1', {prop}}}]->(b)"
        ],
        mode="mutate",
    )
    key, value = prop.split(": ")
    assert _edge(ss, "E1").fields[key] == value.strip("'")
    assert _edge(ss, "E1").fields[key] in snapshot_text(ss)


def test_save_and_load_keep_the_ports(memnet_temp, tmp_path):
    ss = _session()
    _bind(ss, "E_vin", "vin", "rin", "p", "a", ", carries: 'I'")
    _bind(ss, "E_inm", "rin", "u1", "b", "inm")
    text = snapshot_text(ss)
    assert _schema_line(text, "EDG") == f"{PLAIN_EDG} src_port dist_port carries"
    path = tmp_path / "amp.snap"
    write_snapshot(ss, path)
    loaded = load_snapshot(path)
    for eid in ("E_vin", "E_inm"):
        # src / dist hold internal handles, which a load mints afresh.
        assert _no_ends(_edge(loaded, eid)) == _no_ends(_edge(ss, eid))
    # No empty optional key is made up on load: E_inm had no carries.
    assert "carries" not in _edge(loaded, "E_inm").fields
    line = record_to_gql_line(_edge(loaded, "E_inm"), store=loaded.store)
    assert "[:bind {fromPort: 'b', toPort: 'inm'}]" in line
    assert _body(snapshot_text(loaded)) == _body(text)


def test_optional_key_is_one_column_however_many_rows_hold_it(memnet_temp):
    ss = _session()
    for i in range(30):
        _bind(ss, f"E{i}", "vin", "rin", f"p{i}", f"a{i}", ", carries: 'I'")
    assert _schema_line(snapshot_text(ss), "EDG") == f"{PLAIN_EDG} src_port dist_port carries"


def test_snapshot_without_optional_keys_is_unchanged(memnet_temp):
    ss = _session()
    MutateGate(ss).apply(
        ["MATCH (a {id: 'vin'}), (b {id: 'rin'}) CREATE (a)-[:helps {id: 'E1'}]->(b)"],
        mode="mutate",
    )
    assert _schema_line(snapshot_text(ss), "EDG") == PLAIN_EDG


def test_deleting_the_last_bind_edge_narrows_edg_again(memnet_temp):
    ss = _session()
    _bind(ss, "E_vin", "vin", "rin", "p", "a")
    MutateGate(ss).apply(
        ["MATCH (a {id: 'vin'}), (b {id: 'u1'}) CREATE (a)-[:helps {id: 'E2'}]->(b)"],
        mode="mutate",
    )
    MutateGate(ss).apply(["MATCH ()-[r {id: 'E_vin'}]->() DELETE r"], mode="mutate")
    assert _edge(ss, "E_vin") is None
    assert _schema_line(snapshot_text(ss), "EDG") == PLAIN_EDG
    # The byte ledger is exact again once no row holds an optional key.
    assert incremental_total(ss) == full_recount_total(ss)


def test_other_fixed_tag_keys_still_fail_closed(memnet_temp):
    ss = _session()
    _bind(ss, "E_vin", "vin", "rin", "p", "a")
    _edge(ss, "E_vin").fields["bogus"] = "v"
    with pytest.raises(MemNetError) as ei:
        snapshot_text(ss)
    assert ei.value.code == "snapshot_unsaveable"
    assert ei.value.message == "EDG nick=E_vin field=bogus fixed_tag extra"


def test_load_does_not_widen_edg_by_unknown_keys(memnet_temp):
    ss = _session()
    _bind(ss, "E_vin", "vin", "rin", "p", "a")
    text = snapshot_text(ss).replace("src_port dist_port", "src_port bogus")
    with pytest.raises(MemNetError) as ei:
        load_snapshot_text(text)
    assert ei.value.code == "FIELD_COUNT"
