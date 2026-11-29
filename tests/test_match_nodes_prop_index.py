"""``MemStore.match_nodes`` reads a property index, with the scan's results.

Every relationship end of a reproject batch, ``MATCH (a:TAG {qname: '...'})``,
used to scan every row of the tag: O(rows) per end, O(rows x edges) per
reproject. ``match_nodes`` now reads a per-(tag, key) value index, built once per
``change_count`` and dropped on the next write.

The oracle is a frozen copy of the 0.20.9 scan (``_scan_match_nodes``). It must
give the same rows in the same order (``ranked`` is a stable sort and does not
break ties by hid, so the pre-sort order is observable): after every step of
random write scripts through the production paths (mutate, SET, rename,
merge, SameThingAbsorb, delete, re-create, refused batches and bypass
rollbacks, in-place edits announced by ``reindex``), for queries with missing
keys, empty values, numeric values, several properties, ``id``, no tag and EDG.
End to end, a reproject-shaped CLI replay gives the same replies and the same
``session save`` bytes as the same replay on the scan.
"""

from __future__ import annotations

import itertools
import random
import re
from pathlib import Path

import pytest

from memnet import models
from memnet.in_process_engine import run_argv
from memnet.mem_store import MemStore
from memnet.models import Record
from memnet.observable_rank import ranked
from memnet.output import capture_request_stdio
from memnet.session import open_session
from memnet.tag_map import load_map_from_lines
from session_ops_lib import MAP, Script

# --- oracle: the 0.20.9 scan (copied, frozen) ----------------------------------


def _scan_match_nodes(self, *, tag=None, props=None):
    """``MemStore.match_nodes`` as at e69bfc3 (scan every row of the tag)."""
    tag_u = tag.upper() if tag else None
    id_val = str(props["id"]) if props and props.get("id") is not None else ""
    if id_val:
        rows = self.match_nickname(id_val)
        if tag_u:
            rows = [r for r in rows if r.tag == tag_u]
    elif tag_u:
        rows = [self._by_hid[i] for i in self._by_tag.get(tag_u, set()) if i in self._by_hid]
    else:
        rows = [r for r in self._by_hid.values() if r.tag != "EDG"]
    want = [(k, str(v)) for k, v in (props or {}).items() if v is not None]
    out = []
    for rec in rows:
        if rec.tag == "EDG":
            continue
        fields = rec.fields
        for k, val in want:
            if str(fields.get(k, "")) != val:
                break
        else:
            out.append(rec)
    return ranked(out, resolve=self.resolve_one)


_KEYS = ("name", "role", "goal", "status", "extra", "note", "w", "nokey", "id")
_TAGS = ("PRT", "TSK", "prt", "EDG", None)


def _values(store, key):
    vals = {str(r.fields.get(key, "")) for r in list(store._by_hid.values())}
    return sorted(vals) + ["", "MISS"]


def _random_query(store, rng):
    tag = rng.choice(_TAGS)
    keys = rng.sample(_KEYS[:-1], rng.choice((1, 1, 1, 2, 3)))
    if rng.random() < 0.1:
        keys.append("id")
    props = {k: rng.choice(_values(store, k)) for k in keys}
    if rng.random() < 0.05:
        props[rng.choice(keys)] = None
    return tag, props


def _check(store, tag, props):
    want = [id(r) for r in _scan_match_nodes(store, tag=tag, props=props)]
    # Asked twice: the first ask of a (tag, key) at a store version scans, the
    # second reads the index built for it. Same objects, same order, both times.
    first = [id(r) for r in store.match_nodes(tag=tag, props=props)]
    second = [id(r) for r in store.match_nodes(tag=tag, props=props)]
    assert first == want and second == want, (tag, props)
    return len(want)


# --- differential: random production write scripts ----------------------------


@pytest.mark.parametrize("seed", range(25))
def test_match_nodes_equals_scan_after_every_step(memnet_temp, seed):
    rng = random.Random(f"prop-index-{seed}")
    ss = open_session(map_lines=list(MAP))
    script = Script(ss, random.Random(seed))
    hits = queries = 0
    with capture_request_stdio(None):
        for _ in range(120):
            script.step()
            # Several queries per store state: the first builds, the rest reuse.
            for _q in range(6):
                tag, props = _random_query(ss.store, rng)
                hits += _check(ss.store, tag, props)
                queries += 1
    assert queries == 720 and hits > 0, script.trace


def test_index_follows_in_place_set_rename_and_delete(memnet_temp):
    """Queried, then changed by each write path, then queried again: never stale."""
    from memnet.mutate_gate import MutateGate

    ss = open_session(map_lines=list(MAP))
    gate = MutateGate(ss)
    gate.apply(
        [f"CREATE (:PRT {{id: 'P{i}', name: 'n{i % 3}', role: 'r'}})" for i in range(9)],
        mode="mutate",
    )
    store = ss.store

    def names(value):
        _check(store, "PRT", {"name": value})
        return sorted(r.fields["id"] for r in store.match_nodes(tag="PRT", props={"name": value}))

    assert names("n0") == ["P0", "P3", "P6"]
    gate.apply(["MATCH (n {id: 'P3'}) SET n.name = 'n1'"], mode="mutate")
    assert names("n0") == ["P0", "P6"] and "P3" in names("n1")
    rec = store.resolve_one("P6")
    rec.fields["name"] = "moved"
    store.reindex(rec.hid)
    store.mark_dirty(rec.hid)
    assert names("n0") == ["P0"] and names("moved") == ["P6"]
    gate.apply(["MATCH (n {id: 'P0'}) DETACH DELETE n"], mode="mutate")
    assert names("n0") == []
    gate.apply(["CREATE (:PRT {id: 'P0', name: 'n0', role: 'r'})"], mode="mutate")
    assert names("n0") == ["P0"]
    store.rename_id("P0", "Z0")
    assert names("n0") == ["Z0"]


def test_numeric_missing_and_multi_prop_values():
    tm = load_map_from_lines(["SCHEMA PRT ; fields=id name qname n"])
    store = MemStore(tm)
    rows = [
        {"id": "A", "qname": "q::a", "n": "1"},
        {"id": "B", "qname": "q::a", "n": "01"},
        {"id": "C", "n": "2"},
        {"id": "D", "qname": "", "name": "x"},
        {"id": "E", "qname": "q::e", "name": "x"},
    ]
    for f in rows:
        store.upsert(Record(tag="PRT", fields=dict(f)))
    store.upsert(Record(tag="EDG", fields={"src": "A", "dist": "B", "relation": "links"}))
    cases = [
        ("PRT", {"qname": "q::a"}),
        ("PRT", {"n": 1}),
        ("PRT", {"n": "1"}),
        ("PRT", {"qname": ""}),
        ("PRT", {"qname": "", "name": "x"}),
        ("PRT", {"qname": "q::a", "n": 1}),
        ("PRT", {"qname": "q::a", "name": ""}),
        ("prt", {"qname": "q::e", "name": "x"}),
        ("PRT", {"nokey": ""}),
        ("PRT", {"qname": None}),
        ("PRT", {"id": "C", "n": 2}),
        ("EDG", {"relation": "links"}),
        (None, {"qname": "q::a"}),
        ("NOPE", {"qname": "q::a"}),
    ]
    got = {repr(c): _check(store, *c) for c in cases}
    # Stored values are strings; a numeric query value compares as str(value).
    assert got[repr(cases[0])] == 2 and got[repr(cases[1])] == 1 == got[repr(cases[2])]
    assert got[repr(cases[3])] == 2 and got[repr(cases[4])] == 1
    assert got[repr(cases[8])] == 5 and got[repr(cases[11])] == 0


def test_index_holds_only_queried_keys_and_drops_on_write():
    """Built on the second ask of a (tag, key) at one store version, dropped on write."""
    tm = load_map_from_lines(["SCHEMA PRT ; fields=id name qname"])
    store = MemStore(tm)
    for i in range(50):
        store.upsert(Record(tag="PRT", fields={"id": f"P{i}", "name": "n", "qname": f"q{i}"}))

    def built():
        return sorted(store._prop_cache[1]) if store._prop_cache else []

    assert len(store.match_nodes(tag="PRT", props={"qname": "q7"})) == 1
    assert built() == []  # first ask scans
    assert len(store.match_nodes(tag="PRT", props={"qname": "q8"})) == 1
    assert built() == [("PRT", "qname")]
    assert len(store.match_nodes(tag="PRT", props={"qname": "q9", "name": "n"})) == 1
    assert built() == [("PRT", "qname")]
    store.upsert(Record(tag="PRT", fields={"id": "P99", "name": "n", "qname": "q99"}))
    # A write between every lookup (import keep policy) never builds.
    for i in range(3):
        assert len(store.match_nodes(tag="PRT", props={"name": "n"})) == 51 + i
        assert built() == []
        store.upsert(Record(tag="PRT", fields={"id": f"W{i}", "name": "n", "qname": "w"}))
    assert len(store.match_nodes(tag="PRT", props={"qname": "q99"})) == 1
    assert len(store.match_nodes(tag="PRT", props={"qname": "q99"})) == 1
    assert built() == [("PRT", "qname")]


# --- end to end: a reproject-shaped CLI replay ---------------------------------

_OPEN_MAP = [
    "SCHEMA PKG ; fields=id name qname path sysml_kind session grain kind_band recycle",
    "SCHEMA PRT ; fields=id name qname path partNumber sysml_kind recycle",
    "SCHEMA REQ ; fields=id name qname path requirementId sysml_kind recycle",
    "SCHEMA POR ; fields=id name qname path sysml_kind recycle",
    "SCHEMA CON ; fields=id name qname path sysml_kind kind recycle",
]
_WIRE_TAGS = ("PKG", "PRT", "PRT", "REQ", "POR", "POR", "CON")


def _wire(rng: random.Random) -> list[str]:
    """Node batch then edge batches, as SysMLEdge reproject sends them.

    Duplicate qnames (cue_conflict ends), a node without qname, ends that miss
    (not_found) and ends with the wrong label, so refusals are replayed too.
    """
    nodes, qn = [], []
    for i in range(400):
        tag = rng.choice(_WIRE_TAGS)
        q = f"Desk::M{i % 37}::e{i}" if rng.random() > 0.03 else f"Desk::dup{i % 4}"
        qn.append((tag, q))
        qpart = "" if rng.random() < 0.01 else f", qname: '{q}'"
        nodes.append(
            f"CREATE (:{tag} {{name: 'e{i}'{qpart}, path: 'models/m{i % 5}.sysml', "
            f"sysml_kind: 'part', recycle: 'persistent'}})"
        )
    batches = ["\n".join(nodes[:200]), "\n".join(nodes[200:])]
    rels = ("contains", "satisfies", "ends", "typedBy")
    for b in range(4):
        lines = []
        for _ in range(150):
            (ta, qa), (tb, qb) = rng.choice(qn), rng.choice(qn)
            if rng.random() < 0.02:
                qb = "Desk::missing"
            if rng.random() < 0.02:
                ta = "REQ" if ta != "REQ" else "PRT"
            lines.append(
                f"MATCH (a:{ta} {{qname: '{qa}'}}), (b:{tb} {{qname: '{qb}'}})\n"
                f"CREATE (a)-[:{rng.choice(rels)}]->(b)"
            )
        # Small batches mostly succeed; a refused one replays the error text.
        size = 3 if b < 3 else 150
        for k in range(0, len(lines), size):
            batches.append("\n".join(lines[k : k + size]))
    return batches


def _replay(tmp_path: Path, batches: list[str], tag: str) -> list:
    models._HID_SEQ = itertools.count(1)
    args = ["session", "open"]
    for line in _OPEN_MAP:
        args += ["--map", line]
    opened = run_argv(args)
    sid = re.search(r"mn_[0-9a-f]+", opened["stdout"]).group(0)
    rows: list = [(opened["exit_code"], opened.get("stderr", "").replace(sid, "SID"))]
    for body in batches:
        r = run_argv(["add", "--stdin", "--allow-new-relation", "--session", sid], stdin=body)
        rows.append((r["exit_code"], r.get("stdout", "").replace(sid, "SID"), r.get("stderr", "")))
    (tmp_path / tag).mkdir()
    snap = tmp_path / tag / "desk.snap"
    saved = run_argv(["session", "save", "--file", str(snap), "--session", sid])
    rows.append((saved["exit_code"], saved.get("stderr", "").replace(str(snap), "SNAP")))
    # Byte for byte, except the session id and the wall clocks on the @SNAP line.
    text = snap.read_bytes().replace(sid.encode(), b"SID")
    head, sep, body = text.partition(b"\n@SNAP: ")
    line, nl, rest = body.partition(b"\n")
    rows.append(head + sep + re.sub(rb"\d{4}-\d\d-\d\dT[\d:.]+Z", b"T", line) + nl + rest)
    return rows


def test_reproject_replay_matches_scan(memnet_temp, monkeypatch, tmp_path):
    monkeypatch.setattr(models, "_HID_SEQ", itertools.count(1))
    batches = _wire(random.Random("prop-index-wire"))
    with monkeypatch.context() as m:
        m.setattr(MemStore, "match_nodes", _scan_match_nodes)
        old = _replay(tmp_path, batches, "old")
    new = _replay(tmp_path, batches, "new")
    assert new[:-1] == old[:-1]
    assert new[-1] == old[-1]
    # The replay did the work: edges written, and both kinds of refusal seen.
    exits = [row[0] for row in new[1:-2]]
    errs = "".join(row[2] for row in new[1:-2])
    assert exits.count(0) > 100 and exits.count(1) >= 1, exits
    assert "cue_conflict" in errs and "not_found" in errs
    assert new[-1].count(b"\n") > 600


# --- scaling: an edge batch costs about the same on a big store ----------------


def _edge_batch_s(rows: int, ends: int) -> float:
    import time

    from memnet.mutate_gate import MutateGate

    ss = open_session(map_lines=["SCHEMA PRT ; fields=id name qname"])
    store = ss.store
    for i in range(rows):
        store.upsert(Record(tag="PRT", fields={"name": f"n{i}", "qname": f"Desk::p{i}"}))
    # Warm-up write: the first mutate after direct upserts builds the session
    # byte ledger over every row once; that is not edge-batch cost.
    MutateGate(ss).apply(["CREATE (:PRT {name: 'warm', qname: 'Desk::warm'})"], mode="mutate")
    step = rows // ends
    lines = [
        f"MATCH (a:PRT {{qname: 'Desk::p{j * step}'}}), (b:PRT {{qname: 'Desk::p{j * step + 1}'}})"
        " CREATE (a)-[:links]->(b)"
        for j in range(ends)
    ]
    t0 = time.perf_counter()
    res = MutateGate(ss).apply(lines, mode="mutate", allow_new_relation=True)
    took = time.perf_counter() - t0
    assert len(res.ack_lines) == ends
    return took


def test_edge_batch_cost_does_not_grow_with_rows(memnet_temp, monkeypatch):
    """200 edges by qname on 400 rows vs 12,000 rows (30x).

    The scan read every row per end: about 30x the match work on the big store.
    The index reads them once per batch. Measured on the dev box, min of 3:
    scan 0.035 s vs 1.59 s (ratio ~45), index 0.013 s vs 0.028 s (ratio ~2.2; the
    rest is per-batch O(rows) work outside match_nodes plus one scan and one build).
    """
    monkeypatch.setenv("MEMNET_MAX_ROWS", "20000")
    # conftest's byte-ledger cross-check recounts every row on each batch: test-only
    # O(rows) work that is not the edge-batch cost measured here.
    monkeypatch.delenv("MEMNET_DEBUG_SESSION_BYTES", raising=False)
    small = min(_edge_batch_s(400, 200) for _ in range(3))
    large = min(_edge_batch_s(12_000, 200) for _ in range(3))
    assert large / small < 5, (small, large)
