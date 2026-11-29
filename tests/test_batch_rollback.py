"""A refused update batch leaves the session exactly as before the batch.

The mutate gate snapshots every stored row a batch changes in place or deletes
(first touch wins) and, on a refusal, deletes the rows it added and puts the
snapshots back through non-validating store primitives. Undo never goes through
``rename_id``, so it does not care how the original id is spelt (``p-1`` from
CREATE, ``bad id 1`` from load) or whether ``SET n.id = X, n.merge = true``
merged or, with no row ``X``, renamed.

Checked after each refusal: the refusal code is the real cause, snapshot text
(minus ``#@IDHW:``, gate ruling M1: a refused batch's ids are burnt) is the
pre-batch text, ``verify_indexes() == []`` (I1 included), the session saves and
reloads, and later writes give what they give on a twin session where the
batch never ran.
"""

from __future__ import annotations

import random
import re

import pytest

from memnet.exceptions import MemNetError
from memnet.in_process_engine import run_argv
from memnet.models import Record
from memnet.mutate_gate import MutateGate
from memnet.output import capture_request_stdio
from memnet.session import open_session
from memnet.snapshot import load_snapshot, load_snapshot_text, snapshot_text, write_snapshot

MAP = ["SCHEMA PRT ; fields=id name role", "SCHEMA TSK ; fields=id goal status"]
_BIG = "y" * 30000
# Five 30 kB values (each under the value cap) put one line over the line cap:
# the refusal comes from the check that runs after every write of the batch.
OVER = (
    f"MATCH (n {{id: 'A'}}) SET n.name = '{_BIG}', n.role = '{_BIG}', n.a = '{_BIG}', "
    f"n.b = '{_BIG}', n.c = '{_BIG}'"
)


def _state(ss) -> str:
    """Snapshot text without the clock line and the burnt-id ``#@IDHW:`` line."""
    return "\n".join(
        ln for ln in snapshot_text(ss).split("\n") if not ln.startswith(("@SNAP:", "#@IDHW:"))
    )


def _twin_state(ss) -> str:
    """``_state`` with the per-hid stand-in nickname of an unsaveable id masked
    (``bad id 1`` saves as ``sn_prt_<hash of hid>``; twins have other hids)."""
    return re.sub(r"sn_[a-z]+_[0-9a-f]{16}", "sn_*", _state(ss))


def _session():
    """Nodes with ids CREATE accepts but rename_id refuses, one from a load-only path,
    and edges at the rows the batches rename or merge."""
    ss = open_session(map_lines=list(MAP))
    MutateGate(ss).apply(
        [
            *(
                f"CREATE (:PRT {{id: '{n}', name: 'n', role: 'r'}})"
                for n in ("A", "p-1", "M1", "M2", "q-2", "Solo")
            ),
            "MATCH (a {id: 'p-1'}), (b {id: 'M1'}) CREATE (a)-[:links {id: 'e-1'}]->(b)",
            "MATCH (a {id: 'M1'}), (b {id: 'A'}) CREATE (a)-[:dependsOn]->(b)",
            "MATCH (a {id: 'M2'}), (b {id: 'M1'}) CREATE (a)-[:links {id: 'EM'}]->(b)",
        ],
        mode="mutate",
    )
    # A stored id only load / import accept (a space): rename_id would refuse it.
    ss.store.upsert(Record(tag="PRT", fields={"id": "bad id 1", "name": "l", "role": "r"}))
    MutateGate(ss).apply(
        ["MATCH (a {id: 'bad id 1'}), (b {id: 'A'}) CREATE (a)-[:links {id: 'EB'}]->(b)"],
        mode="mutate",
    )
    return ss


# Each batch writes, then OVER refuses it (line cap). Targets carry no numeric
# suffix unless the case is about one, so the full snapshot text must match.
CASES = {
    "rename_dashed": ["MATCH (n {id: 'p-1'}) SET n.id = 'Rx'"],
    "rename_load_only_id": ["MATCH (n {id: 'bad id 1'}) SET n.id = 'Rx'"],
    "merge_onto_free": ["MATCH (n {id: 'M1'}) SET n.id = 'Fresh', n.merge = true"],
    "merge_onto_free_after_rename": [
        "MATCH (n {id: 'M2'}) SET n.id = 'Rx'",
        "MATCH (n {id: 'M1'}) SET n.id = 'M2', n.merge = true",
    ],
    "merge_onto_occupied": ["MATCH (n {id: 'M1'}) SET n.id = 'M2', n.merge = true"],
    "merge_dashed_onto_occupied_with_fields": [
        "MATCH (n {id: 'p-1'}) SET n.id = 'Solo', n.merge = true, n.name = 'kept'"
    ],
    # MATCH binds at plan time (pre-batch store), so a later line names the row by
    # its pre-batch id: these rename one row several times or swap two rows.
    "repeated_renames": [
        "MATCH (n {id: 'p-1'}) SET n.id = 'Ra'",
        "MATCH (n {id: 'p-1'}) SET n.id = 'Rb', n.name = 'z'",
        "MATCH (n {id: 'p-1'}) SET n.id = 'Rc'",
    ],
    "chain_back": [
        "MATCH (n {id: 'M1'}) SET n.id = 'Tmp'",
        "MATCH (n {id: 'M1'}) SET n.id = 'M1'",
    ],
    "swap": [
        "MATCH (n {id: 'M1'}) SET n.id = 'Tmp'",
        "MATCH (n {id: 'M2'}) SET n.id = 'M1'",
        "MATCH (n {id: 'M1'}) SET n.id = 'M2'",
    ],
    "deletes_relations_renames": [
        "MATCH (n {id: 'Solo'}) DETACH DELETE n",
        "MATCH ()-[r {id: 'EM'}]->() DELETE r",
        "MATCH ()-[r {id: 'e-1'}]->() SET r.kind = 'k'",
        "MATCH (n {id: 'bad id 1'}) SET n.id = 'Rx', n.merge = true",
        "MATCH (n {id: 'q-2'}) SET n.id = 'M2', n.merge = true",
    ],
    "numeric_suffix_target": ["MATCH (n {id: 'p-1'}) SET n.id = 'RR7'"],
    # Refused by the user-facing rename check itself, after earlier writes: the
    # refusal is invalid_id (the real cause) and the earlier writes are undone.
    "rename_to_dashed": [
        "MATCH (n {id: 'M1'}) SET n.id = 'Tmp'",
        "MATCH (n {id: 'p-1'}) SET n.id = 'z-9'",
    ],
    "rename_back_to_dashed": [
        "MATCH (n {id: 'p-1'}) SET n.id = 'Tmp'",
        "MATCH (n {id: 'p-1'}) SET n.id = 'p-1'",
    ],
}
REAL_CAUSE = {"rename_to_dashed": "invalid_id", "rename_back_to_dashed": "invalid_id"}


@pytest.mark.parametrize("case", sorted(CASES))
def test_refused_update_batch_restores_pre_batch_state(memnet_temp, tmp_path, case):
    ss = _session()
    twin = _session()
    before = _state(ss)
    order = list(ss.store.write_order)
    nicks = {h: r.fields.get("id") for h, r in ss.store._by_hid.items()}
    with pytest.raises(MemNetError) as ei:
        MutateGate(ss).apply([*CASES[case], OVER], mode="update")
    if case in REAL_CAUSE:
        assert ei.value.code == REAL_CAUSE[case]
    else:
        assert (ei.value.code, ei.value.message.split("|")[0]) == ("limit_exceeded", "line_bytes")
    assert _state(ss) == before
    if case != "numeric_suffix_target":  # no burnt id: even #@IDHW: matches the twin
        assert [ln for ln in snapshot_text(ss).split("\n") if ln.startswith("#@IDHW:")] == [
            ln for ln in snapshot_text(twin).split("\n") if ln.startswith("#@IDHW:")
        ]
    assert _twin_state(ss) == _twin_state(twin)
    assert ss.store.write_order == order
    assert {h: r.fields.get("id") for h, r in ss.store._by_hid.items()} == nicks
    assert ss.store.verify_indexes() == []
    # Saveable and reloadable.
    path = tmp_path / "s.snap"
    write_snapshot(ss, path)
    loaded = load_snapshot(path)
    assert _state(loaded) == _state(ss)
    assert loaded.store.verify_indexes() == []
    # Later writes behave as on the twin where the batch never ran.
    later = [
        "MATCH (n {id: 'p-1'}) SET n.id = 'Later'",
        "MATCH (n {id: 'M1'}) SET n.id = 'M2', n.merge = true",
        "MATCH (n {id: 'A'}) SET n.name = 'after'",
    ]
    acks = []
    for s in (ss, twin):
        MutateGate(s).apply(later, mode="update")
        res = MutateGate(s).apply(
            ["MATCH (a {id: 'A'}), (b {id: 'Later'}) CREATE (a)-[:links]->(b)"], mode="mutate"
        )
        # Process-local _elN hids differ between twins; minted E ids must not.
        acks.append([re.sub(r"_el\d+", "_el*", ln) for ln in res.ack_lines])
        assert s.store.verify_indexes() == []
    assert acks[0] == acks[1]
    assert _twin_state(ss) == _twin_state(twin)


def test_numeric_suffix_target_burns_only_the_high_water(memnet_temp):
    """Gate ruling M1 stays: RR7 is burnt (``#@IDHW:``), nothing else differs."""
    ss = _session()
    with pytest.raises(MemNetError, match="line_bytes"):
        MutateGate(ss).apply([*CASES["numeric_suffix_target"], OVER], mode="update")
    assert ss.store.id_high_water().get("RR") == 7
    assert '"RR":7' in snapshot_text(ss)


def test_change_count_moves_forward_on_rollback(memnet_temp):
    """change_count is a monotonic token (paging cursors, caches): a rollback bumps it."""
    ss = _session()
    c0 = ss.store.change_count
    with pytest.raises(MemNetError):
        MutateGate(ss).apply([*CASES["merge_onto_free_after_rename"], OVER], mode="update")
    assert ss.store.change_count > c0


def test_cli_update_refused_batch_rolls_back(memnet_temp):
    """The same through the CLI ``update`` verb (in-process argv path)."""
    ss = _session()
    before = _state(ss)
    stdin = "\n".join(
        [
            *CASES["merge_onto_free_after_rename"],
            "MATCH (n {id: 'p-1'}) SET n.id = 'Ry'",
            OVER,
        ]
    )
    out = run_argv(["update", "--stdin", "--session", ss.session_id], stdin=stdin + "\n")
    assert out["exit_code"] == 1, out
    assert "@ERR: limit_exceeded|line_bytes" in out["stderr"], out["stderr"]
    assert "invalid_id" not in out["stderr"] and "id_occupied" not in out["stderr"]
    assert _state(ss) == before
    assert ss.store.verify_indexes() == []


def test_undo_failure_is_loud_and_leaves_indexes_consistent(memnet_temp, monkeypatch):
    """A defect inside the undo does not stop it part-way silently: every other step
    runs, the indexes are rebuilt from the rows left, and ``internal`` is raised."""
    ss = _session()
    store = ss.store
    real = store.restore_row
    calls = {"n": 0}

    def flaky(rec, journal):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("injected")
        return real(rec, journal)

    monkeypatch.setattr(store, "restore_row", flaky)
    with pytest.raises(MemNetError) as ei:
        MutateGate(ss).apply([*CASES["deletes_relations_renames"], OVER], mode="update")
    assert ei.value.code == "internal"
    assert ei.value.message.startswith("rollback_incomplete|limit_exceeded")
    assert isinstance(ei.value.__cause__, RuntimeError)
    assert calls["n"] > 1  # later undo steps still ran
    assert store.verify_indexes() == []
    assert load_snapshot_text(snapshot_text(ss)).store.verify_indexes() == []


# --- seeded fuzz -------------------------------------------------------------

_ODD = ("p-{n}", "x.{n}", "{n}lead", "sp {n}", "Ok{n}", "u_{n}")


class _Fuzz:
    def __init__(self, seed: int) -> None:
        self.rng = random.Random(seed)
        self.ss = open_session(map_lines=list(MAP))
        self.n = 0

    def nick(self) -> str:
        """A new nickname: often one CREATE accepts but rename_id refuses."""
        self.n += 1
        return self.rng.choice(_ODD).format(n=self.n)

    def target(self) -> str:
        """A rename target: mostly one rename_id accepts (so the batch gets as far as
        the line cap), sometimes not (the batch refuses there, on invalid_id)."""
        self.n += 1
        if self.rng.random() < 0.15:
            return self.rng.choice(_ODD).format(n=self.n)
        return self.rng.choice(("R{n}", "Ok_{n}", "t{n}x")).format(n=self.n)

    def nicks(self, tags=("PRT", "TSK")) -> list[str]:
        return [
            r.fields["id"]
            for r in list(self.ss.store._by_hid.values())
            if r.tag in tags and r.fields.get("id")
        ]

    def seed_rows(self) -> None:
        # ``A`` carries the over-cap SET; batches never rename or delete it.
        lines = ["CREATE (:PRT {id: 'A', name: 'n', role: 'r'})"]
        for _ in range(self.rng.randint(4, 8)):
            lines.append(f"CREATE (:PRT {{id: '{self.nick()}', name: 'n', role: 'r'}})")
        MutateGate(self.ss).apply(lines, mode="mutate")
        # One stored id only load accepts (a space), as an import can leave.
        self.ss.store.upsert(
            Record(tag="PRT", fields={"id": f"ld {self.n}", "name": "l", "role": "r"})
        )
        self.edges(self.rng.randint(2, 5))

    def edges(self, k: int) -> None:
        nicks = self.nicks()
        lines = []
        for _ in range(k):
            a, b = self.rng.choice(nicks), self.rng.choice(nicks)
            eid = f" {{id: 'e-{self.n}'}}" if self.rng.random() < 0.5 else ""
            self.n += 1
            lines.append(
                f"MATCH (a {{id: '{a}'}}), (b {{id: '{b}'}}) CREATE (a)-[:links{eid}]->(b)"
            )
        try:
            MutateGate(self.ss).apply(lines, mode="mutate")
        except MemNetError:
            pass  # a cue_conflict on a duplicate nickname is fine

    def batch(self) -> list[str]:
        """Update-batch lines over the current nicknames (some may refuse early)."""
        live = [n for n in self.nicks() if n != "A"]
        lines: list[str] = []
        # MATCH binds at plan time against the pre-batch store, so every line names
        # its row by a pre-batch id; renaming one row again or back reuses that id.
        renamed: list[str] = []
        for _ in range(self.rng.randint(1, 6)):
            pool = live
            if not pool:
                break
            src = self.rng.choice(pool)
            op = self.rng.choice(
                ["rename", "rename", "rename_back", "merge_free", "merge_occ", "delete",
                 "edge_set", "edge_del", "set"]
            )  # fmt: skip
            if op == "rename":
                new = self.target()
                lines.append(f"MATCH (n {{id: '{src}'}}) SET n.id = '{new}'")
                renamed.append(src)
            elif op == "rename_back" and renamed:
                back = self.rng.choice(renamed)
                lines.append(f"MATCH (n {{id: '{back}'}}) SET n.id = '{back}'")
            elif op == "merge_free":
                lines.append(
                    f"MATCH (n {{id: '{src}'}}) SET n.id = '{self.target()}', n.merge = true"
                )
            elif op == "merge_occ":
                tgt = self.rng.choice(pool)
                extra = ", n.name = 'm'" if self.rng.random() < 0.3 else ""
                lines.append(f"MATCH (n {{id: '{src}'}}) SET n.id = '{tgt}', n.merge = true{extra}")
            elif op == "delete":
                lines.append(f"MATCH (n {{id: '{src}'}}) DETACH DELETE n")
            elif op == "edge_set":
                eids = self.nicks(("EDG",))
                if eids:
                    eid = self.rng.choice(eids)
                    lines.append(f"MATCH ()-[r {{id: '{eid}'}}]->() SET r.kind = 'k{self.n}'")
            elif op == "edge_del":
                eids = self.nicks(("EDG",))
                if eids:
                    lines.append(f"MATCH ()-[r {{id: '{self.rng.choice(eids)}'}}]->() DELETE r")
            else:
                lines.append(f"MATCH (n {{id: '{src}'}}) SET n.name = 's{self.n}'")
        return lines


@pytest.mark.parametrize("seed", range(25))
def test_refused_update_batch_rollback_fuzz(memnet_temp, seed):
    fz = _Fuzz(seed)
    fz.seed_rows()
    store = fz.ss.store
    with capture_request_stdio(None):
        for it in range(12):
            before = _state(fz.ss)
            order = list(store.write_order)
            lines = fz.batch()
            at = fz.rng.randint(0, len(lines))
            batch = [*lines[:at], OVER, *lines[at:]] if fz.rng.random() < 0.2 else [*lines, OVER]
            try:
                MutateGate(fz.ss).apply(batch, mode="update")
            except MemNetError:
                pass
            else:  # pragma: no cover - OVER always refuses
                raise AssertionError("over-cap batch accepted")
            ctx = (seed, it, batch[:-1] if len(batch) < 8 else len(batch))
            assert _state(fz.ss) == before, ctx
            assert store.write_order == order, ctx
            assert store.verify_indexes() == [], ctx
            # Commit something between refusals so later batches see new shapes.
            # A commit that refuses on its own (invalid_id, not_found, cue_conflict,
            # id_occupied, ...) must roll back just as fully.
            commit = fz.batch()
            pre = _state(fz.ss)
            try:
                MutateGate(fz.ss).apply(commit, mode="update")
            except MemNetError:
                assert _state(fz.ss) == pre, (seed, it, commit)
            assert store.verify_indexes() == [], (seed, it, commit)
            if fz.rng.random() < 0.3:
                fz.edges(1)
    assert load_snapshot_text(snapshot_text(fz.ss)).store.verify_indexes() == []
