"""Random write scripts over one session, for the frozen-view and order-invariant tests.

``random_step`` applies one operation through the production write paths (the
GQL mutate gate, including refused batches that roll back; renames, merges and
SameThingAbsorb; bypass-guarded deletes with a forced rollback; ACL grant and
bind; set-limits; minted ids then deletes, so ``#@IDHW:`` appears) plus a few
direct store writes that only import or a pre-fix store can make (id-less and
dangling edges, undeclared keys on a node). A refused operation is fine: the
tests check the state after every step, refused or not.
"""

from __future__ import annotations

import random

from memnet.bypass_caps import bypass_guard
from memnet.exceptions import MemNetError
from memnet.mem_store import _ID_TOKEN_RE
from memnet.models import Record
from memnet.mutate_gate import MutateGate
from memnet.session import set_session_limits

MAP = [
    "SCHEMA PRT ; fields=id name role",
    "SCHEMA TSK ; fields=id goal status",
]
CALLER = "w1"
MISSION, LEASE = "M_fake", "lease_fake"

_OPS = (
    "node", "node", "node", "edge", "edge", "edge_minted", "undeclared", "set",
    "rename", "merge", "absorb", "detach_delete", "edge_delete", "recreate",
    "refused", "refused", "refused_rename", "law", "acl", "bind", "limits", "relation",
    "legacy_edge", "legacy_node",
    "bypass_delete", "bypass_rollback", "in_place",
)  # fmt: skip


class Script:
    """One session plus what the script needs to remember across steps."""

    def __init__(self, ss, rng: random.Random) -> None:
        self.ss = ss
        self.rng = rng
        self.n = 0
        self.acl = False
        self.bind = False
        self.trace: list[str] = []

    # --- helpers ---------------------------------------------------------------

    def _nicks(self, tags=("PRT", "TSK")) -> list[str]:
        return [
            r.fields["id"]
            for r in list(self.ss.store._by_hid.values())
            if r.tag in tags and r.fields.get("id")
        ]

    def _pick(self, tags=("PRT", "TSK")) -> str:
        nicks = self._nicks(tags)
        if nicks and self.rng.random() < 0.9:
            return self.rng.choice(nicks)
        return f"MISS{self.rng.randint(0, 3)}"

    def _pick_renamable(self) -> str:
        """A rename source whose nickname ``rename_id`` would accept back.

        Undoing a rename of any other row (an id such as ``p-1``, valid on
        CREATE) raises inside the mutate rollback and leaves the batch half
        applied: a pre-existing bug, held as strict xfails in
        test_order_invariant.py. The scripts stay off that trigger and off
        the merge-onto-a-free-id one (``_op_refused_rename``).
        """
        nicks = [n for n in self._nicks() if _ID_TOKEN_RE.match(n)]
        if nicks and self.rng.random() < 0.9:
            return self.rng.choice(nicks)
        return f"MISS{self.rng.randint(0, 3)}"

    def _apply(self, lines: list[str], mode: str = "mutate", **kw) -> None:
        if self.acl:
            kw.setdefault("caller", CALLER)
        if self.bind:
            kw.setdefault("mission_id", MISSION)
            kw.setdefault("lease", LEASE)
        MutateGate(self.ss).apply(lines, mode=mode, **kw)

    def _create(self) -> str:
        self.n += 1
        tag = self.rng.choice(("PRT", "TSK"))
        nick = (
            f"{tag[0]}{self.n}" if self.rng.random() < 0.8 else f"{tag[0]}{self.rng.randint(0, 9)}"
        )
        if tag == "PRT":
            return f"CREATE (:PRT {{id: '{nick}', name: 'n{self.n}', role: 'r|x'}})"
        return f"CREATE (:TSK {{id: '{nick}', goal: 'g{self.rng.randint(0, 4)}', status: 'open'}})"

    def _edge(self, *, with_id: bool = True) -> str:
        self.n += 1
        a, b = self._pick(), self._pick()
        props = f" {{id: 'E{self.n}'}}" if with_id else ""
        rel = self.rng.choice(("links", "dependsOn", "contains"))
        return f"MATCH (a {{id: '{a}'}}), (b {{id: '{b}'}}) CREATE (a)-[:{rel}{props}]->(b)"

    # --- one step --------------------------------------------------------------

    def step(self) -> str:
        op = self.rng.choice(_OPS)
        self.trace.append(op)
        try:
            getattr(self, f"_op_{op}")()
        except MemNetError as exc:
            self.trace[-1] = f"{op}!{exc.code}"
        return op

    def _op_node(self) -> None:
        self._apply([self._create() for _ in range(self.rng.randint(1, 3))])

    def _op_edge(self) -> None:
        self._apply([self._edge()])

    def _op_edge_minted(self) -> None:
        self._apply([self._edge(with_id=False)])

    def _op_undeclared(self) -> None:
        key = self.rng.choice(("extra", "note", "w"))
        self._apply([f"MATCH (n {{id: '{self._pick()}'}}) SET n.{key} = 'u{self.n}'"])

    def _op_set(self) -> None:
        self._apply([f"MATCH (n {{id: '{self._pick(('PRT',))}'}}) SET n.name = 'x{self.n}'"])

    def _op_rename(self) -> None:
        self.n += 1
        self._apply(
            [f"MATCH (n {{id: '{self._pick_renamable()}'}}) SET n.id = 'R{self.n}'"], mode="update"
        )

    def _op_merge(self) -> None:
        a, b = self._pick_renamable(), self._pick()
        self._apply([f"MATCH (n {{id: '{a}'}}) SET n.id = '{b}', n.merge = true"], mode="update")

    def _op_absorb(self) -> None:
        g1, g2 = self.rng.sample(range(5), 2)
        self._apply([f"MATCH (a:TSK {{goal: 'g{g1}'}}), (b:TSK {{goal: 'g{g2}'}})\nSET a += b"])

    def _op_detach_delete(self) -> None:
        self._apply([f"MATCH (n {{id: '{self._pick()}'}}) DETACH DELETE n"])

    def _op_edge_delete(self) -> None:
        edges = self._nicks(("EDG",))
        if edges:
            self._apply([f"MATCH ()-[e {{id: '{self.rng.choice(edges)}'}}]->() DELETE e"])

    def _op_recreate(self) -> None:
        # Re-use a nickname that may have been deleted or renamed away.
        nick = f"P{self.rng.randint(1, max(1, self.n))}"
        self._apply([f"CREATE (:PRT {{id: '{nick}', name: 'again', role: 'r'}})"])

    def _op_refused(self) -> None:
        """A batch that creates, deletes and patches, then is refused after the writes.

        Five 30 kB values put one record line over MEMNET_MAX_LINE_BYTES (each
        value is under the value cap), so the refusal comes from the line-cap
        check that runs after every write: the order-journal rollback runs.
        """
        big = "y" * 30000
        lines = [self._create()]
        nicks = self._nicks()
        for nick in self.rng.sample(nicks, min(len(nicks), self.rng.randint(0, 3))):
            lines.append(f"MATCH (n {{id: '{nick}'}}) DETACH DELETE n")
        if self.rng.random() < 0.5:
            lines.append(f"MATCH (n {{id: '{self._pick()}'}}) SET n.note = 'z'")
        lines.append(
            f"CREATE (:PRT {{id: 'BIG{self.n}', name: '{big}', role: '{big}', "
            f"a: '{big}', b: '{big}', c: '{big}'}})"
        )
        self.rng.shuffle(lines)
        self._apply(lines)

    def _op_refused_rename(self) -> None:
        """Rename then merge in one update batch, refused after both applied."""
        self.n += 1
        a, b = self._pick_renamable(), self._pick_renamable()
        # The merge target must still exist when the merge runs (not renamed away by
        # the first line): a merge onto a free id is not undone (second xfail gap).
        targets = [n for n in self._nicks() if n not in (a, b)]
        if not targets:
            return
        big = "y" * 30000
        lines = [
            f"MATCH (n {{id: '{a}'}}) SET n.id = 'RR{self.n}'",
            f"MATCH (n {{id: '{b}'}}) SET n.id = '{self.rng.choice(targets)}', n.merge = true",
            f"MATCH (n {{id: '{self._pick()}'}}) SET n.name = '{big}', n.role = '{big}', "
            f"n.a = '{big}', n.b = '{big}', n.c = '{big}'",
        ]
        self._apply(lines, mode="update")

    def _op_law(self) -> None:
        self.n += 1
        self._apply(
            [
                f"CREATE (:LAW {{id: 'LAW{self.n % 50:02d}', name: 'n', cycle: 'c', "
                "mechanism: 'm', constraint: '*'})"
            ]
        )

    def _op_acl(self) -> None:
        self.ss.grant_caller(CALLER)
        self.ss.grant_caller(f"r{self.n}", can_mutate=False)
        self.acl = True

    def _op_bind(self) -> None:
        if self.acl:
            self.ss.set_bind(MISSION, LEASE)
            self.bind = True

    def _op_limits(self) -> None:
        rows = self.ss.store.row_count_non_law()
        cap = self.rng.choice((rows + 50, "default", 5000))
        set_session_limits(self.ss, max_rows=cap, max_bytes=self.rng.choice((10**7, "default")))

    def _op_relation(self) -> None:
        self.n += 1
        a, b = self._pick(), self._pick()
        line = f"MATCH (a {{id: '{a}'}}), (b {{id: '{b}'}}) CREATE (a)-[:rel{self.n % 7}]->(b)"
        self._apply([line], allow_new_relation=True)

    def _op_legacy_edge(self) -> None:
        """An edge only import or a pre-fix store makes: id-less and/or dangling."""
        self.n += 1
        nicks = self._nicks()
        src = self.rng.choice(nicks) if nicks else "GONE"
        dist = self.rng.choice((f"GONE{self.n}", f"_el{self.n}", src))
        eid = self.rng.choice(("", f"EL{self.n}"))
        rec = Record(tag="EDG", fields={"id": eid, "src": src, "relation": "links", "dist": dist})
        self.ss.store.upsert(rec, relations=self.ss.relations)

    def _op_legacy_node(self) -> None:
        """A node with no id or an id save cannot write: it saves under an sn_ nickname."""
        self.n += 1
        fields = {"name": f"l{self.n}", "role": "r"}
        if self.rng.random() < 0.5:
            fields["id"] = f"bad id {self.n}"
        self.ss.store.upsert(Record(tag="PRT", fields=fields))

    def _op_bypass_delete(self) -> None:
        nicks = self._nicks()
        if not nicks:
            return
        with bypass_guard(self.ss, budget=False) as guard:
            rec = self.ss.store.delete(self.rng.choice(nicks))
            if rec:
                guard.verify({rec.hid})

    def _op_bypass_rollback(self) -> None:
        """Deletes and an in-place rename inside a bypass guard, then a refusal."""
        store = self.ss.store
        with bypass_guard(self.ss):
            for nick in self.rng.sample(self._nicks(), min(2, len(self._nicks()))):
                store.delete(nick)
            nicks = self._nicks()
            if nicks:
                self.n += 1
                store.rename_id(self.rng.choice(nicks), f"BR{self.n}")
            raise MemNetError("limit_exceeded", "forced|1/0")

    def _op_in_place(self) -> None:
        """An in-place edit announced the way stores must (reindex + mark_dirty)."""
        rows = [r for r in list(self.ss.store._by_hid.values()) if r.tag == "PRT"]
        if rows:
            rec = self.rng.choice(rows)
            rec.fields["role"] = f"ip{self.n}"
            self.ss.store.reindex(rec.hid)
            self.ss.store.mark_dirty(rec.hid)
