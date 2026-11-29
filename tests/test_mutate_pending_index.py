"""Same-batch relationship-end lookup is indexed and keeps behaviour.

A mutate batch resolves every ``MATCH (a ...), (b ...) CREATE (a)-[..]->(b)``
end against the store and against the rows the same batch creates
(``pending``). Before this change each end scanned all of ``pending``, so a
batch of k lines cost O(k^2). ``_PendingIndex`` looks those rows up by tag
and property instead.

The oracle is a frozen copy of the 0.20.8 scan (``_OldGate``), run on a twin
session with the same element-handle counter, so replies, warnings, refusals,
acks and the saved snapshot text must be identical byte for byte, on random
mixed batches: same-batch CREATE + MATCH, id-less rows, matches by a property
other than id, label case-fold, duplicate ids (cue_conflict), unmatched ends
(not_found), SET / DELETE / MERGE in the same batch and refused batches that
roll back.
"""

from __future__ import annotations

import itertools
import random

import pytest

from memnet import models
from memnet.exceptions import MemNetError
from memnet.models import Record
from memnet.mutate_gate import MutateGate, _PendingIndex
from memnet.session import open_session
from memnet.snapshot import snapshot_text

_MAP = [
    "SCHEMA PRT ; fields=id name role",
    "SCHEMA TSK ; fields=id goal status recycle",
]

# --- oracle: the 0.20.8 pending scan (copied, frozen) --------------------------


class _OldGate(MutateGate):
    """``_resolve_end`` / ``_match_nodes_with_pending`` as at ba1f044 (scan per end)."""

    def _resolve_end(self, token, label, props, *, pending=None):
        if isinstance(pending, _PendingIndex):
            pending = pending.rows
        store = self.ss.store
        want = {k: str(v) for k, v in (props or {}).items() if str(v) != ""}
        if label or want:
            hits = self._match_nodes_with_pending(tag=label or None, props=want, pending=pending)
            pending_set = {r.hid for r in (pending or [])}
            pending_hits = [h for h in hits if h.hid in pending_set]
            if len(pending_hits) == 1:
                return pending_hits[0].hid
            if len(pending_hits) > 1:
                raise MemNetError(
                    "cue_conflict",
                    f"relationship end |Q|={len(pending_hits)}; SHALL NOT pick one root or absorb",
                )
            if len(hits) > 1:
                raise MemNetError(
                    "cue_conflict",
                    f"relationship end |Q|={len(hits)}; SHALL NOT pick one root or absorb",
                )
            if len(hits) == 1:
                return hits[0].hid
        rec = store.resolve_one(token)
        if rec is not None:
            return rec.hid
        for row in pending or []:
            if row.hid == token or row.fields.get("id") == token:
                return row.hid
        raise MemNetError(
            "not_found",
            f"relationship end {token!r} unmatched (labels+properties)",
        )

    def _match_nodes_with_pending(self, *, tag, props, pending):
        if isinstance(pending, _PendingIndex):
            pending = pending.rows
        hits = list(self.ss.store.match_nodes(tag=tag, props=props))
        seen = {r.hid for r in hits}
        tag_u = tag.upper() if tag else None
        want = {k: str(v) for k, v in (props or {}).items() if v is not None}
        for rec in pending or []:
            if rec.tag == "EDG" or rec.hid in seen:
                continue
            if tag_u and rec.tag.upper() != tag_u:
                continue
            if all(str(rec.fields.get(k, "")) == val for k, val in want.items()):
                hits.append(rec)
                seen.add(rec.hid)
        hits.sort(key=lambda r: r.hid)
        return hits


# --- random batches ------------------------------------------------------------

_SEED = [
    "CREATE (:PRT {id: 'P1', name: 'n1', role: 'r1'})",
    "CREATE (:PRT {id: 'P2', name: 'n2'})",
    "CREATE (:PRT {id: 'P3', name: 'n3'})",
    "CREATE (:PRT {name: 'n5'})",
    "CREATE (:PRT {name: 'n5', role: 'r2'})",
    "CREATE (:PRT {name: 'n6'})",
    "CREATE (:TSK {id: 'T1', goal: 'g1'})",
    "CREATE (:TSK {id: 'T2', goal: 'g1'})",
    "CREATE (:TSK {id: 'T3', goal: 'g2'})",
    "MATCH (a:PRT {id: 'P1'}), (b:TSK {id: 'T1'}) CREATE (a)-[:links {id: 'E50'}]->(b)",
    "MATCH (a:PRT {id: 'P2'}), (b:TSK {id: 'T2'}) CREATE (a)-[:links {id: 'E51'}]->(b)",
]


def _end(rng: random.Random, ids: list[str], names: list[str]) -> str:
    """One MATCH end; mostly a row the store or this batch holds, sometimes a miss."""
    prt = rng.choice([":PRT", ":prt", ":Prt", ""])
    if rng.random() < 0.85:  # usually resolvable: by id (any label case) or by a name
        if rng.random() < 0.8:
            return f"{prt} {{id: '{rng.choice(ids)}'}}"
        return f"{prt} {{name: '{rng.choice(names)}'}}"
    shape = rng.randrange(8)
    if shape == 0:  # by id, wrong label: falls back to the first row with that id
        return f":TSK {{id: '{rng.choice(ids[3:] or ids)}'}}"
    if shape == 6:  # a relationship's id / attribute (same-batch SET rows are EDG)
        return rng.choice([f" {{id: 'E{rng.randrange(50, 53)}'}}", " {kind: 'k'}"])
    if shape == 1:
        return f"{prt} {{name: '{rng.choice(names)}', role: 'r{rng.randrange(1, 3)}'}}"
    if shape == 2:  # empty value is dropped from the pattern
        return f":TSK {{goal: 'g{rng.randrange(1, 3)}', id: ''}}"
    if shape == 3:  # label only
        return rng.choice([":PRT", ":TSK", ":prt"])
    if shape == 4:
        return f"{rng.choice([':TSK', ':tsk', ''])} {{id: 'T{rng.randrange(1, 5)}'}}"
    return " {role: 'r2'}"


def _batch(rng: random.Random) -> list[str]:
    """Same-batch CREATEs (some reusing stored ids / names), then edges and other ops."""
    ids = ["P1", "P2", "P3"]
    names = ["n1", "n2", "n6", "n5"]
    lines: list[str] = []
    for _ in range(rng.randrange(0, 6)):
        n = rng.randrange(2, 9)
        roll = rng.randrange(4)
        if roll < 2:
            label = rng.choice(["PRT", "prt"])
            lines.append(f"CREATE (:{label} {{id: 'P{n}', name: 'n{n}'}})")
            ids.append(f"P{n}")
        elif roll < 3:
            lines.append(f"CREATE (:PRT {{name: 'n{n}', role: 'r{rng.randrange(1, 3)}'}})")
            names.append(f"n{n}")
        else:
            lines.append(f"CREATE (:TSK {{id: 'T{rng.randrange(3, 5)}', goal: 'g2'}})")
    tail: list[str] = []
    for _ in range(rng.randrange(1, 6)):
        n = rng.randrange(1, 9)
        roll = rng.randrange(10)
        if roll < 7:
            eid = f" {{id: 'E{rng.randrange(52, 60)}'}}" if rng.random() < 0.2 else ""
            rel = rng.choice(["links", "uses"])
            a, b = _end(rng, ids, names), _end(rng, ids, names)
            tail.append(f"MATCH (a{a}), (b{b}) CREATE (a)-[:{rel}{eid}]->(b)")
        elif roll < 8:
            if rng.random() < 0.5:
                tail.append(f"MATCH (n:PRT {{id: 'P{n}'}}) SET n.role = 'set{n}'")
            else:
                eid = f"E{rng.randrange(50, 53)}"
                tail.append(f"MATCH ()-[r:links]-() WHERE r.id = '{eid}' SET r.kind = 'k'")
        elif roll < 9:
            tail.append(f"MERGE (:PRT {{id: 'P{n}', name: 'm{n}'}})")
        else:
            tail.append(f"MATCH (n:PRT {{id: 'P{n}'}}) DELETE n")
    merged = lines + tail
    if rng.random() < 0.5:
        rng.shuffle(merged)
    return merged


def _run(gate_cls, batches, mode, monkeypatch) -> list:
    monkeypatch.setattr(models, "_HID_SEQ", itertools.count(10_000))
    ss = open_session(map_lines=list(_MAP))
    out: list = []
    for batch in batches:
        try:
            res = gate_cls(ss).apply(batch, mode=mode, allow_new_relation=True)
            out.append(("ok", res.ack_lines, res.warnings))
        except MemNetError as exc:
            out.append(("err", exc.code, str(exc)))
        out.append(
            "\n".join(ln for ln in snapshot_text(ss).splitlines() if not ln.startswith("@SNAP:"))
        )
    return out


@pytest.mark.parametrize("mode", ["mutate", "add"])
def test_random_batches_match_old_scan(memnet_temp, monkeypatch, mode):
    rng = random.Random(f"pending-index-{mode}")
    ok = errs = edges = 0
    codes: set[str] = set()
    for _case in range(150):
        batches = [list(_SEED)] + [_batch(rng) for _ in range(rng.randrange(1, 5))]
        old = _run(_OldGate, batches, mode, monkeypatch)
        new = _run(MutateGate, batches, mode, monkeypatch)
        assert new == old, batches
        for item in new:
            if isinstance(item, tuple):
                if item[0] == "ok":
                    ok += 1
                    edges += sum("]->(" in a for a in item[1])
                else:
                    errs += 1
                    codes.add(item[1])
    # The batches exercised both success and every refusal this path can raise.
    assert ok > 200 and errs > 100 and edges > 150
    assert {"cue_conflict", "not_found"} <= codes


def test_large_mixed_batch_matches_old_scan(memnet_temp, monkeypatch):
    """k=400 same-batch nodes + edges by id and by name (the O(k^2) shape)."""
    k = 200
    batch = [f"CREATE (:PRT {{id: 'Q{j}', name: 'q{j}'}})" for j in range(k)]
    batch += [
        f"MATCH (a:PRT {{id: 'Q{j}'}}), (b:prt {{name: 'q{(j * 7) % k}'}}) CREATE (a)-[:links]->(b)"
        for j in range(k)
    ]
    # Second copy: same-batch row wins over the stored twin. Third: one id
    # created twice in the batch -> cue_conflict, batch rolled back.
    dup = [*batch[:k], "CREATE (:PRT {id: 'Q3'})", *batch[k:]]
    batches = [list(_SEED), batch, batch, dup]
    old = _run(_OldGate, batches, "mutate", monkeypatch)
    new = _run(MutateGate, batches, "mutate", monkeypatch)
    assert new == old
    assert new[2][0] == "ok" and len(new[2][1]) == 2 * k
    assert new[4][0] == "ok" and len(new[4][1]) == 2 * k
    assert new[6][:2] == ("err", "cue_conflict") and new[7] == new[5]


# --- the index alone vs the scan -----------------------------------------------


def _old_match(rows, tag_u, want):
    return [
        r
        for r in rows
        if r.tag != "EDG"
        and (not tag_u or r.tag.upper() == tag_u)
        and all(str(r.fields.get(k, "")) == v for k, v in want.items())
    ]


def _old_token(rows, token):
    for row in rows:
        if row.hid == token or row.fields.get("id") == token:
            return row
    return None


def test_index_lookups_equal_scan():
    rng = random.Random("pending-index-unit")
    for _case in range(300):
        rows = []
        for _ in range(rng.randrange(0, 30)):
            fields = {}
            for key in ("id", "name", "role"):
                if rng.random() < 0.7:
                    fields[key] = rng.choice(["", "a", "b", "E1", "_el3"])
            tag = rng.choice(["PRT", "prt", "Prt", "TSK", "EDG"])
            rows.append(Record(tag=tag, fields=fields, hid=f"_el{rng.randrange(1, 40)}"))
        ix = _PendingIndex(rows)
        assert ix.hids == {r.hid for r in rows}
        for _q in range(20):
            tag_u = rng.choice([None, "PRT", "TSK", "EDG", "NOPE"])
            want = {
                k: rng.choice(["", "a", "b", "E1"])
                for k in rng.sample(["id", "name", "role", "other"], rng.randrange(0, 3))
            }
            assert [id(r) for r in ix.match(tag_u, want)] == [
                id(r) for r in _old_match(rows, tag_u, want)
            ]
            token = rng.choice(["", "a", "b", "E1", "_el3", "_el7", "zz"])
            assert ix.by_token(token) is _old_token(rows, token)


# --- timing guard: same-batch end lookup is linear in the batch ----------------

_SMALL, _LARGE = 250, 2000  # node+edge pairs per batch (8x)
_MAX_RATIO = 20.0  # measured ~10x here; the per-end scan of 0.20.8 was ~48x


def _mixed_batch_s(k: int, tag: str) -> float:
    import time

    ss = open_session(map_lines=list(_MAP))
    lines = [f"CREATE (:PRT {{id: '{tag}{j}', name: 'n{j}'}})" for j in range(k)]
    lines += [
        f"MATCH (a:PRT {{id: '{tag}{j}'}}), (b:prt {{name: 'n{(j + 1) % k}'}}) "
        f"CREATE (a)-[:links]->(b)"
        for j in range(k)
    ]
    t0 = time.perf_counter()
    res = MutateGate(ss).apply(lines, mode="mutate", allow_new_relation=True)
    took = time.perf_counter() - t0
    assert len(res.ack_lines) == 2 * k
    return took


def test_mixed_batch_scales_linearly(memnet_temp, monkeypatch):
    monkeypatch.setenv("MEMNET_MAX_ROWS", "20000")
    small = min(_mixed_batch_s(_SMALL, f"S{i}_") for i in range(3))
    large = min(_mixed_batch_s(_LARGE, f"L{i}_") for i in range(3))
    assert large / small < _MAX_RATIO, (small, large)
