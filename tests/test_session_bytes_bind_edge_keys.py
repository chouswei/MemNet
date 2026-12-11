"""The session byte ledger stays exact while edges hold bind ports, carries or wire.

The optional EDG keys (``fixed_tags.EDG_OPTIONAL_FIELDS``) widen the snapshot's
SCHEMA EDG by one column each, in first-seen order, however many rows hold one.
Before the ledger knew them, a session holding one made every write walk the
whole session (``incremental_total`` None). Now the incremental total equals the
saved bytes after every write, a write re-encodes only the rows it touched, and
the ledger a load seeds equals the one a rebuild makes.
"""

from __future__ import annotations

import random

import pytest

from memnet.exceptions import MemNetError
from memnet.mutate_gate import MutateGate
from memnet.session import open_session
from memnet.session_bytes import _sync_view, full_recount_total, incremental_total, ledger_for
from memnet.snapshot import load_snapshot_text, snapshot_text

MAP = ["SCHEMA CMP ; fields=id name ports"]
# Values with edge whitespace: the column that ends the EDG line takes an escape.
VALUES = ["p", "inm", "q ", "out  ", " lead", "", "x|y"]


def _body_bytes(ss) -> int:
    out = 0
    section = ""
    for ln in snapshot_text(ss).splitlines():
        if ln in ("# map", "# relations", "# records"):
            section = ln
        elif section in ("# map", "# records") and ln:
            out += len(ln.encode("utf-8"))
    return out


def _assert_exact(ss) -> None:
    body = _body_bytes(ss)
    assert full_recount_total(ss) == body
    inc = incremental_total(ss)
    assert inc is not None, "ledger fell back to the full path"
    assert inc == body, f"incremental {inc} != saved {body}"


def _opt_state(led) -> dict:
    emit = led._emit_map
    return {
        "opt": dict(led.opt),
        "holders": {k: set(v) for k, v in led.opt_holders.items()},
        "min": {k: v[:2] for k, v in led.opt_min.items()},
        "trail": {k: v for k, v in led.opt_trail.items() if v},
        "bytes": led.opt_bytes,
        "last": led._opt_last,
        "edg": None if emit is None else list(emit.tags["EDG"].fields),
        "core": dict(led.core),
        "total": led._total,
    }


def _rebuilt(ss):
    from memnet.session_bytes import SessionBytes

    led = SessionBytes()
    led._store = ss.store
    led._rebuild(ss, tuple((t, tuple(td.fields)) for t, td in ss.tag_map.tags.items()))
    return led


def _assert_live_equals_rebuilt(ss) -> None:
    _sync_view(ss)
    live, fresh = ledger_for(ss), _rebuilt(ss)
    a, b = _opt_state(live), _opt_state(fresh)
    a.pop("total"), b.pop("total")
    assert a == b
    assert live._total(ss) == fresh._total(ss) == full_recount_total(ss)


class _World:
    def __init__(self, rng: random.Random) -> None:
        self.rng = rng
        self.ss = open_session(map_lines=list(MAP))
        self.nodes: list[str] = []
        self.edges: list[str] = []
        self.n = 0

    def _id(self, prefix: str) -> str:
        self.n += 1
        return f"{prefix}{self.n}"

    def _apply(self, stmts, mode="mutate") -> None:
        try:
            MutateGate(self.ss).apply(stmts, mode=mode, allow_new_relation=True)
        except MemNetError:
            pass  # a refusal is a legal outcome; the ledger must still be exact

    def step(self) -> None:
        rng = self.rng
        op = rng.random()
        if len(self.nodes) < 3 or op < 0.15:
            nid = self._id("c")
            self._apply([f"CREATE (:CMP {{id: '{nid}', name: 'N', ports: 'a;b'}})"])
            self.nodes.append(nid)
            return
        a, b = rng.sample(self.nodes, 2)
        if op < 0.40:
            eid = self._id("b")
            fp, tp = rng.choice(VALUES) or "p", rng.choice(VALUES) or "q"
            extra = "".join(
                f", {k}: '{rng.choice(VALUES)}'" for k in ("carries", "wire") if rng.random() < 0.3
            )
            self._apply(
                [
                    f"MATCH (a {{id: '{a}'}}), (b {{id: '{b}'}}) CREATE (a)-[:bind "
                    f"{{id: '{eid}', fromPort: '{fp}', toPort: '{tp}'{extra}}}]->(b)"
                ]
            )
            self.edges.append(eid)
        elif op < 0.60:
            eid = self._id("h")
            keys = [k for k in ("wire", "carries") if rng.random() < 0.5]
            rng.shuffle(keys)
            props = "".join(f", {k}: '{rng.choice(VALUES)}'" for k in keys)
            self._apply(
                [
                    f"MATCH (a {{id: '{a}'}}), (b {{id: '{b}'}}) "
                    f"CREATE (a)-[:helps {{id: '{eid}'{props}}}]->(b)"
                ]
            )
            self.edges.append(eid)
        elif op < 0.70 and self.edges:
            eid = rng.choice(self.edges)
            key = rng.choice(("carries", "wire"))
            self._apply([f"MATCH ()-[r {{id: '{eid}'}}]->() SET r.{key} = '{rng.choice(VALUES)}'"])
        elif op < 0.82 and self.edges:
            eid = self.edges.pop(rng.randrange(len(self.edges)))
            self._apply([f"MATCH ()-[r {{id: '{eid}'}}]->() DELETE r"])
        elif op < 0.90:
            nid = self.nodes.pop(rng.randrange(len(self.nodes)))
            self._apply([f"MATCH (n {{id: '{nid}'}}) DETACH DELETE n"])
        elif op < 0.95:
            old = rng.choice(self.nodes)
            new = self._id("r")
            self._apply([f"MATCH (n {{id: '{old}'}}) SET n.id = '{new}'"], mode="update")
            if self.ss.store.resolve_one(new) is not None:
                self.nodes[self.nodes.index(old)] = new
        else:
            self._apply([f"MATCH (n {{id: '{a}'}}) SET n.name = 'M{self.n}'"])


@pytest.mark.parametrize("seed", range(40))
def test_random_writes_keep_the_ledger_exact(memnet_temp, monkeypatch, seed):
    monkeypatch.setenv("MEMNET_DEBUG_SESSION_BYTES", "1")
    world = _World(random.Random(seed))
    for i in range(60):
        world.step()
        _assert_exact(world.ss)
        if i % 15 == 14:
            _assert_live_equals_rebuilt(world.ss)
    # A load seeds the ledger: the same state a rebuild makes, and still exact.
    loaded = load_snapshot_text(snapshot_text(world.ss))
    seeded = ledger_for(loaded)
    a, b = _opt_state(seeded), _opt_state(_rebuilt(loaded))
    a.pop("total"), b.pop("total")
    assert a == b
    _assert_exact(loaded)


def _session_with_binds(n: int):
    ss = open_session(map_lines=list(MAP))
    gate = MutateGate(ss)
    gate.apply(
        [f"CREATE (:CMP {{id: 'c{i}', name: 'C', ports: 'a;b'}})" for i in range(n)],
        mode="mutate",
    )
    gate.apply(
        [
            f"MATCH (a {{id: 'c{i}'}}), (b {{id: 'c{i + 1}'}}) "
            f"CREATE (a)-[:bind {{id: 'e{i}', fromPort: 'a', toPort: 'b'}}]->(b)"
            for i in range(n - 1)
        ],
        mode="mutate",
    )
    return ss


def test_first_holder_order_decides_the_last_column(memnet_temp):
    """The key whose first holder comes last ends the line, ties broken by the
    holder's own key order; deleting a first holder can reorder the columns."""
    ss = open_session(map_lines=list(MAP))
    gate = MutateGate(ss)
    gate.apply(
        [
            "CREATE (:CMP {id: 'a', name: 'A', ports: 'p'})",
            "CREATE (:CMP {id: 'b', name: 'B', ports: 'p'})",
        ],
        mode="mutate",
    )
    gate.apply(
        [
            "MATCH (a {id: 'a'}), (b {id: 'b'}) "
            "CREATE (a)-[:bind {id: 'E1', fromPort: 'p ', toPort: 'q'}]->(b)",
            "MATCH (a {id: 'a'}), (b {id: 'b'}) CREATE (a)-[:helps {id: 'E2', wire: 'w  '}]->(b)",
            "MATCH (a {id: 'a'}), (b {id: 'b'}) "
            "CREATE (a)-[:bind {id: 'E3', fromPort: 'x', toPort: 'y '}]->(b)",
        ],
        mode="mutate",
    )
    _assert_exact(ss)
    assert ledger_for(ss)._opt_last == "wire"
    gate.apply(["MATCH ()-[r {id: 'E1'}]->() DELETE r"], mode="mutate")
    _assert_exact(ss)
    # src_port / dist_port now first appear on E3, after E2's wire.
    assert ledger_for(ss)._opt_last == "dist_port"
    _assert_live_equals_rebuilt(ss)


def test_a_write_with_bind_edges_re_encodes_few_rows(memnet_temp, monkeypatch):
    import memnet.output
    import memnet.wire

    monkeypatch.delenv("MEMNET_DEBUG_SESSION_BYTES", raising=False)
    ss = _session_with_binds(400)
    MutateGate(ss).apply(["MATCH (n {id: 'c0'}) SET n.name = 'warm'"], mode="mutate")
    calls = []
    real = memnet.wire.join_payload

    def counting(values):
        calls.append(1)
        return real(values)

    monkeypatch.setattr(memnet.output, "join_payload", counting)
    monkeypatch.setattr(memnet.wire, "join_payload", counting)
    MutateGate(ss).apply(["MATCH (n {id: 'c100'}) SET n.name = 'changed'"], mode="mutate")
    assert len(calls) <= 25, f"SET re-encoded {len(calls)} lines"
    calls.clear()
    MutateGate(ss).apply(
        [
            "MATCH (a {id: 'c5'}), (b {id: 'c9'}) "
            "CREATE (a)-[:bind {id: 'NEW', fromPort: 'a', toPort: 'b'}]->(b)"
        ],
        mode="mutate",
    )
    assert len(calls) <= 25, f"bind CREATE re-encoded {len(calls)} lines"
    _assert_exact(ss)


def test_line_cap_counts_a_port_value(memnet_temp, monkeypatch):
    """A port value that pushes its own line over the cap is refused, as before."""
    monkeypatch.setenv("MEMNET_DEBUG_SESSION_BYTES", "1")
    ss = _session_with_binds(5)
    body = snapshot_text(ss).split("# map\n", 1)[1].splitlines()
    widest = max(len(ln.encode()) for ln in body if ln.startswith(("SCHEMA", "@EDG")))
    monkeypatch.setenv("MEMNET_MAX_LINE_BYTES", str(widest + 10))
    ss = _session_with_binds(5)
    with pytest.raises(MemNetError) as exc:
        MutateGate(ss).apply(
            [
                "MATCH (a {id: 'c0'}), (b {id: 'c2'}) "
                f"CREATE (a)-[:bind {{id: 'e9', fromPort: '{'z' * 120}', toPort: 'b'}}]->(b)"
            ],
            mode="mutate",
        )
    assert "line_bytes" in exc.value.message
    _assert_exact(ss)


def test_clone_of_a_ledger_with_bind_edges_equals_a_seed_and_shares_no_holders(memnet_temp):
    from memnet.session_bytes import SessionBytes

    ss = load_snapshot_text(snapshot_text(_session_with_binds(30)))
    MutateGate(ss).apply(
        [
            "MATCH (a {id: 'c1'}), (b {id: 'c3'}) "
            "CREATE (a)-[:helps {id: 'H1', carries: 'I ', wire: 'w'}]->(b)"
        ],
        mode="mutate",
    )
    led = ledger_for(ss)
    assert _sync_view(ss) is not None
    clone = led.clone()
    seeded = SessionBytes()
    seeded.seed(ss)
    for other in (led, seeded):
        a, b = _opt_state(clone), _opt_state(other)
        a.pop("total"), b.pop("total")
        assert a == b
    assert all(clone.opt_holders[k] is not led.opt_holders[k] for k in led.opt_holders)
