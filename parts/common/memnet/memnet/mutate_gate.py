"""MutateGate — GQL parse → schema validate → pattern Commit (no NEW mint)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace

from memnet import proxy, record_decl
from memnet.config import standard_relation
from memnet.exceptions import MemNetError
from memnet.gql import (
    ParseError,
    RelDropRec,
    RelSetRec,
    emit_item,
    looks_like_gql,
    looks_like_legacy_layer_or_tier_a,
    soft_validate,
)
from memnet.gql_codec import GqlCodec
from memnet.id_allocator import AssignedIdMap, IdAllocator
from memnet.law_removed import refuse_law_lines
from memnet.legacy_pipe_import import import_pipe_lines, looks_like_pipe
from memnet.models import Record
from memnet.output import emit_record
from memnet.records import EdgeRec, Field, NodeRec, Op, Section
from memnet.same_thing_absorb import absorb_same_thing
from memnet.tag_map import check_value_bytes
from memnet.wire import parse_tag_line, split_payload

_MERGE_TRUE = frozenset({"true", "1", "yes"})
_DETACH_DELETE_RE = re.compile(r"\bDETACH\s+DELETE\s+[A-Za-z_]\w*\s*;?\s*$", re.IGNORECASE)
_LEGACY_HINT = (
    "Layer / Tier A agent wire is retired (ADR-001 M2). "
    "Use gated GQL — see docs/grammar/gql-wire-profile.md"
)


def _split_rename_fields(
    fields: list[Field],
) -> tuple[str | None, bool, list[Field]]:
    """Pull id= / merge= off a patch; remaining fields apply as normal patches."""
    rename_to: str | None = None
    merge = False
    kept: list[Field] = []
    for f in fields:
        if f.key == "id" and f.op == "=":
            rename_to = f.value
            continue
        if f.key == "merge" and f.op == "=":
            merge = f.value.lower() in _MERGE_TRUE
            continue
        kept.append(f)
    return rename_to, merge, kept


def looks_like_tier_a(line: str) -> bool:
    """Deprecated detector — retained for seed dialect helpers only."""
    return looks_like_legacy_layer_or_tier_a(line)


def classify_batch(lines: list[str]) -> str:
    """Return 'gql', 'pipe', or 'empty'. Reject Layer/Tier A and mixed."""
    kinds: set[str] = set()
    for line in lines:
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if looks_like_pipe(s):
            kinds.add("pipe")
        elif looks_like_legacy_layer_or_tier_a(s):
            raise MemNetError(
                "legacy_dialect_retired",
                _LEGACY_HINT,
                example=("CREATE (:TSK {goal: '…', status: 'in_progress'})"),
            )
        elif looks_like_gql(s):
            kinds.add("gql")
        else:
            raise MemNetError(
                "invalid_line",
                f"unrecognised ingest line (expect GQL or @TAG pipe): {s[:80]}",
                example="CREATE (:PLR {identity: 'Hero'})",
            )
    if not kinds:
        return "empty"
    if kinds == {"gql"}:
        return "gql"
    if kinds == {"pipe"}:
        return "pipe"
    raise MemNetError(
        "mixed_dialect",
        "do not mix GQL and legacy @TAG pipe in one batch",
    )


class _PendingIndex:
    """Same-batch rows (``pending``) indexed for relationship-end lookups.

    A batch of k lines resolves up to 2k ends; scanning ``pending`` per end was
    O(k^2). Lookups here give the same rows in the same (batch) order as the
    scan they replace, in O(hits). Built once the batch's rows are final; it
    reads each row's fields at build time.
    """

    def __init__(self, rows: list[Record]) -> None:
        self.rows = rows
        self._nodes = [r for r in rows if r.tag != "EDG"]
        self.hids = {r.hid for r in rows}
        self._by_tag: dict[str, list[Record]] | None = None
        self._by_prop: dict[str, dict[str, list[Record]]] = {}
        # First row (batch order) whose hid or id equals the token.
        self._token: dict[str | None, Record] = {}
        for r in rows:
            self._token.setdefault(r.hid, r)
            self._token.setdefault(r.fields.get("id"), r)

    def by_token(self, token: str) -> Record | None:
        return self._token.get(token)

    def _prop_rows(self, key: str, val: str) -> list[Record]:
        idx = self._by_prop.get(key)
        if idx is None:
            idx = {}
            for r in self._nodes:
                idx.setdefault(str(r.fields.get(key, "")), []).append(r)
            self._by_prop[key] = idx
        return idx.get(val, [])

    def match(self, tag_u: str | None, want: dict[str, str]) -> list[Record]:
        """Non-EDG rows with tag ``tag_u`` (case-folded) and every ``want`` property."""
        if not self._nodes:
            return []
        if want:
            key = "id" if "id" in want else next(iter(want))
            cands = self._prop_rows(key, want[key])
        elif tag_u:
            if self._by_tag is None:
                self._by_tag = {}
                for r in self._nodes:
                    self._by_tag.setdefault(r.tag.upper(), []).append(r)
            cands = self._by_tag.get(tag_u, [])
        else:
            cands = self._nodes
        return [
            r
            for r in cands
            if (not tag_u or r.tag.upper() == tag_u)
            and all(str(r.fields.get(k, "")) == v for k, v in want.items())
        ]


@dataclass
class MutateResult:
    records: list[Record] = field(default_factory=list)
    ack_lines: list[str] = field(default_factory=list)
    assigned: AssignedIdMap = field(default_factory=AssignedIdMap)
    warnings: list[str] = field(default_factory=list)
    dialect: str = "gql"


def _settled_warning(rec: Record, old: Record | None) -> list[str]:
    """mission_settled when a write moves a TSK to settled (pipe add and mutate alike)."""
    if (
        rec.tag == "TSK"
        and rec.fields.get("status") == "settled"
        and (old is None or old.fields.get("status") != "settled")
    ):
        return [f"mission_settled|{rec.id or rec.tag}|next read use query pin-map from cue"]
    return []


class MutateGate:
    """Orchestrate mutate: GQL parse → mint → commit into GraphStore."""

    def __init__(self, session_store, *, codec: GqlCodec | None = None) -> None:
        self.ss = session_store
        self.codec = codec or GqlCodec()

    def apply(
        self,
        lines: list[str],
        *,
        mode: str,
        dry_run: bool = False,
        allow_new_relation: bool = False,
        agent: str | None = None,
        caller: str | None = None,
        mission_id: str | None = None,
        lease: str | None = None,
        write_scope: str | None = None,
        require_bind: bool = True,
        revive: list[str] | None = None,
    ) -> MutateResult:
        from memnet.acl import check_bind, check_permission, parse_write_scope

        if mode not in ("add", "mutate"):
            raise ValueError(f"unknown MutateGate mode {mode!r}; use 'mutate' (or leftover 'add')")
        acl = getattr(self.ss, "acl", None)
        check_permission(acl, caller=caller, permission="mutate", agent=agent)
        check_bind(
            acl,
            mission_id=mission_id,
            lease=lease,
            require=require_bind,
        )
        override = parse_write_scope(write_scope)
        refuse_law_lines(lines)  # MN-REQ-16.4: before anything is parsed or written
        dialect = classify_batch(lines)
        if not dry_run:
            record_decl.require_writable(self.ss.decl)
        if dialect == "empty":
            record_decl.check_revive_ids(self.ss.decl, revive)
            return MutateResult(dialect="empty")
        if dialect == "pipe" and mode == "mutate":
            raise MemNetError(
                "leftover_pipe",
                "product mutate is GQL Commit only; leftover add may import @TAG pipe",
            )
        if dialect == "pipe":
            # Pipe rows upsert by nickname and skip the id and unique-key checks.
            if self.ss.decl.stable_ids or self.ss.decl.unique:
                raise MemNetError(
                    "leftover_pipe",
                    "a session with stable ids or unique keys takes GQL Commit only",
                )
            record_decl.check_revive_ids(self.ss.decl, revive)
            return self._apply_pipe(
                lines,
                mode=mode,
                dry_run=dry_run,
                allow_new_relation=allow_new_relation,
                agent=agent,
                caller=caller,
                write_scope_override=override,
            )
        return self._apply_gql(
            lines,
            mode=mode,
            dry_run=dry_run,
            allow_new_relation=allow_new_relation,
            agent=agent,
            caller=caller,
            write_scope_override=override,
            revive=revive,
        )

    def _apply_pipe(
        self,
        lines: list[str],
        *,
        mode: str,
        dry_run: bool,
        allow_new_relation: bool,
        agent: str | None,
        caller: str | None = None,
        write_scope_override=None,
    ) -> MutateResult:
        from memnet.acl import check_write_scope

        records = import_pipe_lines(lines, self.ss.tag_map, self.ss.caps)
        norm_warns = self._pipe_norm_warnings(lines, records)
        self._mint_pipe_edge_ids(records)
        check_write_scope(
            getattr(self.ss, "acl", None),
            caller=caller,
            records=records,
            store=self.ss.store,
            agent=agent,
            override_scope=write_scope_override,
        )
        result = self._commit_records(
            records,
            mode=mode,
            dry_run=dry_run,
            allow_new_relation=allow_new_relation,
            agent=agent,
            dialect="pipe",
        )
        result.warnings[:0] = norm_warns
        return result

    def _pipe_norm_warnings(self, lines: list[str], records: list[Record]) -> list[str]:
        """relation_normalized warnings for @EDG lines whose written type was folded."""
        edg = self.ss.tag_map.get("EDG")
        if not edg or "relation" not in edg.fields:
            return []
        idx = edg.fields.index("relation")
        written: list[str] = []
        for line in lines:
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            tag, payload = parse_tag_line(s)
            if tag == "EDG":
                vals = split_payload(payload)
                written.append(vals[idx] if idx < len(vals) else "")
        edges = [r for r in records if r.tag == "EDG"]
        return [
            f"relation_normalized|{w}->{r.fields['relation']}"
            for w, r in zip(written, edges, strict=False)
            if w and w != r.fields.get("relation")
        ]

    def _apply_gql(
        self,
        lines: list[str],
        *,
        mode: str,
        dry_run: bool,
        allow_new_relation: bool,
        agent: str | None,
        caller: str | None = None,
        write_scope_override=None,
        revive: list[str] | None = None,
    ) -> MutateResult:
        stable = self.ss.decl.stable_ids
        # Handles of nodes a DETACH DELETE removes (stable ids: their edges go too).
        detached: set[str] = set()
        text = "\n".join(lines)
        try:
            doc = self.codec.parse(text)
        except ParseError as exc:
            raise MemNetError(
                getattr(exc, "code", None) or "parse_error",
                str(exc),
                example=f"line {exc.line}" if exc.line else None,
            ) from exc

        norm_warns = [
            f"relation_normalized|{it.rel_written}->{it.rel}"
            for it in doc.items
            if isinstance(it, EdgeRec) and it.rel_written
        ]
        errors = [i for i in soft_validate(doc) if i.severity == "error"]
        if errors:
            first = errors[0]
            raise MemNetError(
                first.code,
                first.message,
                example=f"line {first.line}" if first.line else None,
            )

        for it in doc.items:
            if isinstance(it, Section):
                continue
            if it.op == Op.PRESENT:
                raise MemNetError(
                    "present_on_mutate",
                    "shaped pin-map lines are display-only; "
                    "use CREATE / MATCH…SET / MERGE / DELETE to mutate",
                )
            is_merge = isinstance(it, NodeRec) and it.raw.upper().lstrip().startswith("MERGE")
            is_absorb = isinstance(it, NodeRec) and it.same_thing
            if mode == "mutate":
                continue
            if mode == "add" and it.op in (Op.PATCH, Op.DROP) and not is_merge and not is_absorb:
                raise MemNetError(
                    "op_mode_mismatch",
                    f"{it.op.name} illegal on add; use mutate (or MERGE for upsert)",
                )

        # leftover IdAllocator / AssignedIdMap / NEW mint: not product Commit.
        assigned = AssignedIdMap()

        # Expand MERGE into CREATE when pattern absent; track upsert by hid.
        # Do not copy hid onto NodeRec.id — ack/emit is labels+props / nickname only.
        merge_upsert_ids: set[str] = set()
        merge_bound: dict[int, Record] = {}
        # MERGE items that match a node an earlier line of this batch CREATEs.
        merge_pending: set[int] = set()
        earlier_creates: list[Record] = []
        for it in doc.items:
            if isinstance(it, NodeRec) and it.op == Op.CREATE:
                earlier_creates.append(self._node_to_record(it))
                continue
            if (
                isinstance(it, NodeRec)
                and it.op == Op.PATCH
                and it.raw.upper().lstrip().startswith("MERGE")
            ):
                hits = self._pattern_hits(it)
                batch_hits = self._batch_hits(it, earlier_creates)
                if len(batch_hits) > 1:
                    raise MemNetError(
                        "cue_conflict",
                        f"MERGE |Q|={len(batch_hits)}; SHALL NOT pick one root or absorb",
                    )
                if not hits and batch_hits:
                    merge_pending.add(id(it))
                    continue
                if not hits:
                    it.op = Op.CREATE
                    earlier_creates.append(self._node_to_record(it))
                else:
                    merge_upsert_ids.add(hits[0].hid)
                    merge_bound[id(it)] = hits[0]

        drops: list[str] = []
        records: list[Record] = []
        pending: list[Record] = []
        deferred_edges: list[EdgeRec] = []
        # Same-batch edge CREATEs a later relationship DELETE dropped (by id()):
        # never stored. They keep their slot in deferred_edges (ghost indexes).
        dead_edges: set[int] = set()
        # Same-batch CREATEs a later DELETE dropped: (row, edges deferred by then).
        ghosts: list[tuple[Record, int]] = []
        renames: list[tuple[str, str, bool, Record, set[str]]] = []
        ack_items: list[NodeRec | EdgeRec] = []
        absorbs: list[tuple[Record, Record, dict[str, str]]] = []
        # Stored nodes as the earlier lines of this batch leave them (#471).
        # Lines still match the pre-batch store; only field values come from here.
        staged: dict[str, dict[str, str]] = {}

        def _stage(hid: str, writes: dict[str, str]) -> None:
            stored = self.ss.store._by_hid.get(hid)
            if stored is None:
                return
            staged.setdefault(hid, dict(stored.fields)).update(writes)
            # Renames commit after every patch: an earlier rename line must not
            # put its own value back over this later one.
            for old_id, _new, _merge, patch_rec, explicit in renames:
                if old_id == hid:
                    patch_rec.fields.update({k: v for k, v in writes.items() if k in explicit})

        for it in doc.items:
            if isinstance(it, Section):
                continue
            if isinstance(it, RelSetRec):
                batch_hits = self._batch_edge_hits(it, deferred_edges, dead_edges)
                if stable and any(f.key == "id" for f in it.fields):
                    it = self._drop_same_id_set(it, batch_hits)
                if batch_hits:
                    # Same-batch edge CREATE: fold the SET into the pending edge.
                    self._rel_set_check_fields(it)
                    for hit in batch_hits:
                        for f in it.fields:
                            for old in hit.fields:
                                if old.key == f.key:
                                    old.value = f.value
                                    break
                            else:
                                hit.fields.append(f)
                        ack_items.append(
                            EdgeRec(
                                op=Op.PATCH,
                                edge_id=hit.edge_id,
                                frm=hit.frm,
                                rel=hit.rel,
                                to=hit.to,
                                fields=list(it.fields),
                                raw=it.raw,
                            )
                        )
                try:
                    stored_recs = self._rel_set_records(it)
                except MemNetError as exc:
                    if exc.code != "not_found" or not batch_hits:
                        raise
                    stored_recs = []
                for rec in stored_recs:
                    records.append(rec)
                    pending.append(rec)
                    ack_items.append(
                        EdgeRec(
                            op=Op.PATCH,
                            edge_id=rec.fields.get("id") or rec.hid,
                            frm=rec.fields.get("src", ""),
                            rel=rec.fields.get("relation", ""),
                            to=rec.fields.get("dist", ""),
                            fields=list(it.fields),
                            raw=it.raw,
                        )
                    )
                continue
            if isinstance(it, EdgeRec) and it.op == Op.DROP:
                batch_hits = self._batch_edge_hits(it, deferred_edges, dead_edges)
                if batch_hits:
                    stored = self._stored_edge_drop_or_none(it, bool(it.edge_id))
                    if len(batch_hits) + (stored is not None) > 1:
                        raise MemNetError(
                            "cue_conflict",
                            f"relationship DELETE |Q|={len(batch_hits) + 1}; "
                            "SHALL NOT pick one root or absorb",
                        )
                    # Same-batch edge CREATE: never stored.
                    hit = batch_hits[0]
                    dead_edges.add(id(hit))
                    ack_items.append(
                        EdgeRec(
                            op=Op.DROP,
                            edge_id=hit.edge_id,
                            frm=hit.frm,
                            rel=hit.rel,
                            to=hit.to,
                            raw=it.raw,
                        )
                        if isinstance(it, RelDropRec)
                        else it
                    )
                    continue
            if isinstance(it, RelDropRec):
                hid = self._resolve_edge_drop(it)
                rec = self.ss.store._by_hid[hid]
                drops.append(hid)
                ack_items.append(
                    EdgeRec(
                        op=Op.DROP,
                        edge_id=rec.fields.get("id") or rec.hid,
                        frm=rec.fields.get("src", ""),
                        rel=rec.fields.get("relation", ""),
                        to=rec.fields.get("dist", ""),
                        raw=it.raw,
                    )
                )
                continue
            if isinstance(it, EdgeRec) and it.op == Op.DROP:
                hid = self._resolve_edge_drop(it)
                drops.append(hid)
                ack_items.append(it)
                continue
            if isinstance(it, NodeRec) and it.op == Op.DROP:
                hits = self._batch_hits(it, pending)
                if len(hits) > 1:
                    raise MemNetError(
                        "cue_conflict",
                        f"DELETE |Q|={len(hits)}; SHALL NOT pick one root or absorb",
                    )
                if not hits:
                    raise MemNetError("not_found", "DELETE matched no element")
                hit = hits[0]
                if stable and _DETACH_DELETE_RE.search(it.raw):
                    detached.add(hit.hid)
                if any(hit is p for p in pending):
                    # Same-batch CREATE: never stored. Edges written earlier keep
                    # their ends, as a stored-node delete leaves its edges.
                    pending[:] = [p for p in pending if p is not hit]
                    records[:] = [r for r in records if r is not hit]
                    ghosts.append((hit, len(deferred_edges)))
                    if hit.hid in self.ss.store._by_hid:
                        drops.append(hit.hid)
                else:
                    drops.append(hit.hid)
                ack_items.append(it)
                continue
            if isinstance(it, EdgeRec) and it.op == Op.CREATE:
                deferred_edges.append(it)
                continue
            if isinstance(it, (NodeRec, EdgeRec)) and it.op == Op.CREATE:
                for f in it.fields:
                    if f.op in ("+=", "-="):
                        raise MemNetError(
                            "invalid_field",
                            f"{f.key}{f.op} illegal on create; use =",
                            example=f"{f.key}={f.value}",
                        )
            if isinstance(it, NodeRec) and it.op == Op.PATCH and it.same_thing:
                if stable:
                    raise MemNetError("id_stable", "merge|absorb removes an id")
                keep_rec, drop_rec = self._same_thing_pair(it)
                rename_to, merge_flag, kept = _split_rename_fields(it.fields)
                if rename_to is not None or merge_flag:
                    raise MemNetError(
                        "invalid_merge",
                        "SameThingAbsorb is pattern collapse; "
                        "leftover merge=true / id= is not identity",
                    )
                extra: dict[str, str] = {}
                for f in kept:
                    if f.op != "=":
                        raise MemNetError(
                            "invalid_field",
                            f"{f.key}{f.op} illegal on SameThingAbsorb; use =",
                            example=f"{f.key}={f.value}",
                        )
                    extra[f.key] = f.value
                writes = {k: v for k, v in extra.items() if k != "id"}
                _stage(keep_rec.hid, writes)
                # Absorbs commit before every patch: an earlier SET of the
                # survivor must not put its value back over this later one.
                for prior in records:
                    if prior.hid == keep_rec.hid:
                        prior.fields.update(writes)
                absorbs.append((keep_rec, drop_rec, extra))
                ack_items.append(it)
                continue
            if isinstance(it, NodeRec) and it.op == Op.PATCH:
                rename_to, merge_flag, kept = _split_rename_fields(it.fields)
                bound = None
                is_merge = it.raw.upper().lstrip().startswith("MERGE")
                if is_merge:
                    bound = merge_bound.get(id(it))
                    if bound is None and it.id in merge_upsert_ids:
                        bound = self.ss.store._by_hid.get(it.id)
                    if bound is None and id(it) in merge_pending:
                        pend_hits = [
                            h for h in self._batch_hits(it, pending) if any(h is p for p in pending)
                        ]
                        if len(pend_hits) > 1:
                            raise MemNetError(
                                "cue_conflict",
                                f"MERGE |Q|={len(pend_hits)}; SHALL NOT pick one root or absorb",
                            )
                        if pend_hits:
                            bound = pend_hits[0]
                else:
                    hits = self._batch_hits(it, pending)
                    if len(hits) > 1:
                        raise MemNetError(
                            "cue_conflict",
                            f"SET |Q|={len(hits)}; SHALL NOT pick one root or absorb",
                        )
                    if not hits:
                        raise MemNetError("not_found", "SET matched no element|use add")
                    bound = hits[0]
                if stable:
                    current = bound.fields.get("id") if bound is not None else it.id
                    if merge_flag:
                        raise MemNetError("id_stable", "merge|merge=true removes an id")
                    if rename_to is not None and rename_to != current:
                        raise MemNetError("id_stable", f"rename|{current}")
                    rename_to = None
                if bound is not None and any(bound is p for p in pending):
                    # Same-batch CREATE: merge into the pending row.
                    merged_rec = self._item_to_record(
                        NodeRec(
                            op=it.op,
                            kind=it.kind,
                            id=it.id,
                            fields=[f for f in kept if f.key != "id"],
                            raw=it.raw,
                            match_props=it.match_props,
                        )
                    )
                    bound.fields.update({k: v for k, v in merged_rec.fields.items() if v != ""})
                    if rename_to is not None:
                        bound.fields["id"] = rename_to
                    ack_items.append(
                        it
                        if rename_to is None
                        else NodeRec(
                            op=Op.PATCH, kind=bound.tag, id=rename_to, fields=kept, raw=it.raw
                        )
                    )
                    continue
                patch_it = NodeRec(
                    op=it.op,
                    kind=it.kind,
                    id=it.id,
                    fields=kept,
                    raw=it.raw,
                    match_props=it.match_props,
                )
                rec = self._node_to_record(patch_it, staged=staged)
                if bound is not None:
                    rec.hid = bound.hid
                    if "id" not in rec.fields and bound.id:
                        rec.fields["id"] = bound.id
                explicit = {f.key for f in kept if f.op == "="}
                if rename_to is not None:
                    old_hid = bound.hid if bound is not None else ""
                    if not old_hid:
                        found = self.ss.store.resolve_one(it.id)
                        old_hid = found.hid if found is not None else it.id
                    rec.hid = old_hid
                    _stage(old_hid, {k: rec.fields[k] for k in explicit if k != "id"})
                    renames.append((old_hid, rename_to, merge_flag, rec, explicit))
                    ack_items.append(
                        NodeRec(
                            op=Op.PATCH,
                            kind=rec.tag,
                            id=rename_to,
                            fields=kept,
                            raw=it.raw,
                        )
                    )
                    continue
                # An empty value is not written at commit, so it is not staged.
                written = {f.key for f in kept if f.key != "id"}
                _stage(rec.hid, {k: rec.fields[k] for k in written if rec.fields[k] != ""})
                records.append(rec)
                ack_items.append(it)
                continue
            if isinstance(it, EdgeRec) and it.op == Op.PATCH:
                rename_to, merge_flag, kept = _split_rename_fields(it.fields)
                if stable and (merge_flag or rename_to is not None):
                    if merge_flag:
                        raise MemNetError("id_stable", "merge|merge=true removes an id")
                    found = self.ss.store.resolve_one(it.edge_id) if it.edge_id else None
                    current = found.fields.get("id") if found is not None else it.edge_id
                    if rename_to != current:
                        raise MemNetError("id_stable", f"rename|{current}")
                    it = EdgeRec(
                        op=it.op,
                        edge_id=it.edge_id,
                        frm=it.frm,
                        rel=it.rel,
                        to=it.to,
                        fields=kept,
                        raw=it.raw,
                    )
                    rename_to = None
                if rename_to is not None:
                    if merge_flag:
                        raise MemNetError(
                            "invalid_merge",
                            "merge=true applies to nodes only (not EDG)",
                        )
                    patch_it = EdgeRec(
                        op=it.op,
                        edge_id=it.edge_id,
                        frm=it.frm,
                        rel=it.rel,
                        to=it.to,
                        fields=kept,
                        raw=it.raw,
                    )
                    rec = self._item_to_record(patch_it)
                    found = self.ss.store.resolve_one(it.edge_id) if it.edge_id else None
                    old_eid = found.hid if found is not None else (it.edge_id or "")
                    rec.hid = old_eid
                    explicit = {f.key for f in kept if f.op == "="}
                    renames.append((old_eid, rename_to, False, rec, explicit))
                    ack_items.append(
                        EdgeRec(
                            op=Op.PATCH,
                            edge_id=rename_to,
                            frm=it.frm,
                            rel=it.rel,
                            to=it.to,
                            fields=kept,
                            raw=it.raw,
                        )
                    )
                    continue
            rec = self._item_to_record(it)
            records.append(rec)
            pending.append(rec)
            ack_items.append(it)

        # Every edge gets an E id: CREATE without one (deferred) and PATCH of a
        # legacy id-less edge (pending). The allocator is built only if needed.
        id_less_patch = [r for r in pending if r.tag == "EDG" and not r.fields.get("id")]
        live_edges = [e for e in deferred_edges if id(e) not in dead_edges]
        # Stable ids are the caller's: refused before anything is minted (MN-REQ-21.12).
        if stable and (
            id_less_patch
            or any(not e.edge_id for e in live_edges)
            or any(
                r.tag != "EDG" and not r.fields.get("id") and r.hid not in self.ss.store._by_hid
                for r in pending
            )
        ):
            raise MemNetError("id_stable", "missing", example="CREATE (:KIND {id: 'X1'})")
        if id_less_patch or any(not it.edge_id for it in live_edges):
            edge_alloc = self._edge_id_allocator(pending, live_edges)
            for it in live_edges:
                if not it.edge_id:
                    it.edge_id = edge_alloc.mint("E")
            for rec in id_less_patch:
                rec.fields["id"] = edge_alloc.mint("E")
        # pending is final here (ids minted above): index it once, not per end.
        pending_ix = _PendingIndex(pending)
        for n_edge, it in enumerate(deferred_edges):
            if id(it) in dead_edges:
                ack_items.append(it)  # acked like any CREATE; never stored
                continue
            # Rows a later DELETE dropped were still there for edges written before it.
            alive = [g for g, upto in ghosts if n_edge < upto]
            edge_ix = _PendingIndex(pending + alive) if alive else pending_ix
            for f in it.fields:
                if f.op in ("+=", "-="):
                    raise MemNetError(
                        "invalid_field",
                        f"{f.key}{f.op} illegal on create; use =",
                        example=f"{f.key}={f.value}",
                    )
            it.frm = self._resolve_end(it.frm, it.frm_label, it.frm_props, pending=edge_ix)
            it.to = self._resolve_end(it.to, it.to_label, it.to_props, pending=edge_ix)
            rec = self._item_to_record(it)
            records.append(rec)
            ack_items.append(it)

        from memnet.acl import check_write_scope

        # Include rename targets in scope check
        scope_records = list(records)
        for _old_id, _new_id, _merge, patch_rec, _explicit in renames:
            scope_records.append(patch_rec)
        check_write_scope(
            getattr(self.ss, "acl", None),
            caller=caller,
            records=scope_records,
            store=self.ss.store,
            agent=agent,
            override_scope=write_scope_override,
        )
        proxy.check_records(records)

        if dry_run:
            record_decl.check_revive_ids(self.ss.decl, revive)
            ack = [emit_item(x, as_mutate=True) for x in ack_items]
            return MutateResult(
                records=records,
                ack_lines=ack,
                assigned=assigned,
                warnings=list(norm_warns),
                dialect="gql",
            )

        warnings: list[str] = list(norm_warns)
        added: list[str] = []
        added_ids: set[str] = set()
        # Pre-batch snapshot of every stored row the batch changes in place or
        # deletes (first touch wins). A refusal puts these back as they were,
        # never through a validating write path (rename_id refuses ids that
        # CREATE and load accept, e.g. ``p-1``).
        replaced: list[Record] = []
        deleted_backup: list[Record] = []
        # Applied renames, for the line-cap / PROXY re-check only (undo is the
        # snapshots above): (survivor nickname, edges retargeted at it).
        applied_renames: list[tuple[str, list[str]]] = []
        replaced_ids: set[str] = set()

        def _snapshot(rec: Record) -> Record:
            return Record(
                tag=rec.tag,
                fields=dict(rec.fields),
                hid=rec.hid,
                agent=rec.agent,
                written_at=rec.written_at,
            )

        def _remember_replaced(rec: Record) -> None:
            # A row this batch added has no pre-batch state: rollback deletes it.
            if rec.hid not in replaced_ids and rec.hid not in added_ids:
                replaced.append(_snapshot(rec))
                replaced_ids.add(rec.hid)

        def _endpoint_changes_for(oid: str) -> list[str]:
            """Edges whose src or dist is ``oid`` (a merge retargets them in place)."""
            store = self.ss.store
            affected = set(store._edges_by_src.get(oid, ())) | set(
                store._edges_by_dist.get(oid, ())
            )
            out: list[str] = []
            for eid in affected:
                edge = store._by_hid.get(eid)
                if edge is None or edge.tag != "EDG":
                    continue
                if oid in (edge.fields.get("src"), edge.fields.get("dist")):
                    out.append(eid)
            return out

        # Deletes are journalled so a refused batch puts rows back in place:
        # write_order, RecordTable order and so walk output stay as before (D8).
        self.ss.store.begin_order_journal()
        # A declared session's refused write leaves no trace, marks and types included.
        marks = None
        if self.ss.decl.declared:
            marks = (self.ss.store.id_high_water(), set(self.ss.relations))
        try:
            absorb_warnings: list[str] = []
            for keep_rec, drop_rec, extra in absorbs:
                _remember_replaced(keep_rec)
                keep_hid, drop_hid = keep_rec.hid, drop_rec.hid
                for edge in list(self.ss.store.list_records("EDG")):
                    src = edge.fields.get("src", "")
                    dist = edge.fields.get("dist", "")
                    if src in (keep_hid, drop_hid) or dist in (keep_hid, drop_hid):
                        _remember_replaced(edge)
                deleted_backup.append(_snapshot(drop_rec))
                _keep, warns = absorb_same_thing(self.ss.store, keep_rec, drop_rec, extra=extra)
                absorb_warnings.extend(warns)
            warnings.extend(absorb_warnings)
            for eid in drops:
                old = self.ss.store.delete(eid)
                if old is None:
                    raise MemNetError("not_found", f"id {eid}|use add")
                deleted_backup.append(old)
            for rec in records:
                old = self.ss.store._by_hid.get(rec.hid)
                if old is None:
                    added.append(rec.hid)
                    added_ids.add(rec.hid)
                else:
                    _remember_replaced(old)
                if rec.hid in merge_upsert_ids and old is not None:
                    apply = self.ss.store.replace_row
                elif mode == "mutate":
                    apply = self.ss.store.add_row if old is None else self.ss.store.replace_row
                else:
                    apply = self.ss.store.add_row
                if (mode == "mutate" or rec.hid in merge_upsert_ids) and old is not None:
                    merged = dict(old.fields)
                    merged.update({k: v for k, v in rec.fields.items() if v != "" or k == "id"})
                    rec = Record(
                        tag=old.tag if not rec.tag else rec.tag,
                        fields=merged,
                        hid=old.hid,
                    )
                warns = apply(
                    rec,
                    agent=agent,
                    allow_new_relation=allow_new_relation,
                    relations=self.ss.relations,
                )
                warnings.extend(warns)
                warnings.extend(_settled_warning(rec, old))
            # An id rename is a mutate SET n.id (merge=true folds onto a taken
            # id). add refuses SET before this point, so only mutate gets here.
            for old_id, new_id, merge_flag, patch_rec, explicit in renames:
                old = self.ss.store.get(old_id)
                if old is None:
                    raise MemNetError("not_found", f"id {old_id}|use add")
                # The rows rename_id can touch are snapshotted first: the source
                # (renamed in place, or deleted by a merge) and, with merge=true
                # (merged or, onto a free id, renamed), the edges a merge retargets.
                ep_changes = _endpoint_changes_for(old.hid)
                _remember_replaced(old)
                if merge_flag:
                    for eid in ep_changes:
                        _remember_replaced(self.ss.store._by_hid[eid])
                orig_nick = old.fields.get("id") or ""
                field_keys = {k for k in explicit if k != "id"}
                if merge_flag:
                    if field_keys:
                        target_pre = self.ss.store.get(new_id)
                        if target_pre is not None:
                            _remember_replaced(target_pre)
                    warns = self.ss.store.rename_id(old.hid, new_id, merge=True)
                    warnings.extend(warns)
                    applied_renames.append((new_id, ep_changes))
                    if field_keys:
                        target = self.ss.store.get(new_id)
                        if target is None:
                            raise MemNetError("not_found", f"id {new_id}|use add")
                        merged = dict(target.fields)
                        for k in field_keys:
                            merged[k] = patch_rec.fields[k]
                        merged["id"] = new_id
                        warns = self.ss.store.replace_row(
                            Record(tag=target.tag, fields=merged, hid=target.hid),
                            agent=agent,
                            allow_new_relation=allow_new_relation,
                            relations=self.ss.relations,
                        )
                        warnings.extend(warns)
                else:
                    if field_keys:
                        merged = dict(old.fields)
                        for k in field_keys:
                            merged[k] = patch_rec.fields[k]
                        warns = self.ss.store.replace_row(
                            Record(tag=old.tag, fields=merged, hid=old.hid),
                            agent=agent,
                            allow_new_relation=allow_new_relation,
                            relations=self.ss.relations,
                        )
                        warnings.extend(warns)
                    warns = self.ss.store.rename_id(old.hid, new_id, merge=False)
                    warnings.extend(warns)
                    if orig_nick != new_id:
                        applied_renames.append((new_id, ep_changes))
            if detached:
                # DETACH DELETE takes the node's edges with it, so their ids retire.
                for edge in list(self.ss.store.list_records("EDG")):
                    if not detached & {edge.fields.get("src"), edge.fields.get("dist")}:
                        continue
                    if edge.hid in added_ids:
                        added.remove(edge.hid)
                        self.ss.store.delete(edge.hid)
                    else:
                        deleted_backup.append(self.ss.store.delete(edge.hid))
            self._refuse_over_field_cap()
            touched_lines = set(added) | {r.hid for r in replaced}
            for new_id, ep_changes in applied_renames:
                survivor = self.ss.store.resolve_one(new_id)
                if survivor is not None:
                    touched_lines.add(survivor.hid)
                touched_lines.update(ep_changes)
            # SET / MERGE / absorb / rename merge into stored rows: re-check PROXY shape.
            proxy.check_stored(self.ss.store, touched_lines)
            # A delete can narrow a tag's emitted columns (the last undeclared column
            # goes), so its rows are checked too, after the delete is applied. A
            # batch that only deletes never meets the byte budget (MN-REQ-14.11).
            self._refuse_over_line_cap(
                touched_lines | {r.hid for r in deleted_backup}, budget=bool(touched_lines)
            )
            # Last, so nothing can refuse once the retired list is replaced.
            if self.ss.decl.declared:
                self.ss.decl.retired = record_decl.check_batch(
                    self.ss.decl,
                    self.ss.store,
                    added=added,
                    deleted=deleted_backup,
                    touched=touched_lines,
                    revive=revive,
                )
            else:
                record_decl.check_revive_ids(self.ss.decl, revive)
            self.ss.mark_written()
        except MemNetError as refusal:
            self._roll_back(refusal, added, deleted_backup, replaced, replaced_ids)
            if marks is not None:
                self.ss.store.reset_id_high_water(marks[0])
                self.ss.relations.intersection_update(marks[1])
            raise
        finally:
            self.ss.store.end_order_journal()

        ack = [emit_item(x, as_mutate=True) for x in ack_items]
        return MutateResult(
            records=records,
            ack_lines=ack,
            assigned=assigned,
            warnings=warnings,
            dialect="gql",
        )

    def _roll_back(
        self,
        refusal: MemNetError,
        added: list[str],
        deleted_backup: list[Record],
        replaced: list[Record],
        replaced_ids: set[str],
    ) -> None:
        """Put the store back to its pre-batch state after ``refusal``.

        Only non-validating store primitives run here (``delete`` of rows the
        batch added, ``restore_row`` of pre-batch snapshots, ``finish_restore``),
        so no id spelling or occupancy check can stop the undo part-way. Every
        step runs even if one fails; if any does (a defect, not a refusal), the
        indexes are rebuilt from the rows left so the session stays consistent
        and saveable, and ``internal`` is raised with the refusal chained.
        """
        store = self.ss.store
        journal = store.end_order_journal()
        failures: list[BaseException] = []

        def step(fn, *args) -> None:
            try:
                fn(*args)
            except Exception as exc:  # noqa: BLE001 - keep undoing; reported below
                failures.append(exc)

        for rid in added:
            step(store.delete, rid)
        # Pre-batch snapshots win: a row both replaced and deleted is put back
        # from its replaced snapshot, once.
        for old in deleted_backup:
            if old.hid not in replaced_ids:
                step(store.restore_row, old, journal)
        for old in replaced:
            step(store.restore_row, old, journal)
        step(store.finish_restore, journal)
        if failures:
            store.load_records(list(dict.values(store._by_hid)))
            raise MemNetError(
                "internal",
                f"rollback_incomplete|{refusal.code}: {len(failures)} undo step(s) failed "
                f"({type(failures[0]).__name__}); indexes rebuilt, batch may be part-applied",
            ) from failures[0]

    def _refuse_over_field_cap(self) -> None:
        from memnet.snapshot import refuse_mutate_field_cap

        refuse_mutate_field_cap(self.ss)

    def _refuse_over_line_cap(self, hids: set[str], *, budget: bool = True) -> None:
        from memnet.snapshot import refuse_mutate_line_cap

        refuse_mutate_line_cap(self.ss, hids, budget=budget)

    def _item_to_record(self, it: NodeRec | EdgeRec) -> Record:
        if isinstance(it, EdgeRec):
            return self._edge_to_record(it)
        return self._node_to_record(it)

    def _pattern_hits(self, it: NodeRec) -> list[Record]:
        store = self.ss.store
        hits: list[Record] | None = None
        if it.id and it.id in store._by_hid:
            hits = [store._by_hid[it.id]]
        else:
            props = dict(it.match_props or {})
            if it.id and "id" not in props:
                one = store.resolve_one(it.id)
                if one is not None and not props:
                    hits = [one]
                elif it.id:
                    props["id"] = it.id
            if hits is None:
                tag = it.kind or None
                if not tag and not props and it.where is None:
                    return []
                hits = store.match_nodes(tag=tag, props=props)
        if it.where is not None:
            from memnet.gql import eval_where

            hits = [h for h in hits if eval_where(h, it.where)]
        return hits

    def _batch_hits(self, it: NodeRec, pending: list[Record]) -> list[Record]:
        """Stored hits plus same-batch CREATEd nodes (``pending``) matching ``it``."""
        hits = self._pattern_hits(it)
        props = {k: str(v) for k, v in (it.match_props or {}).items()}
        tag_u = it.kind.upper() if it.kind else None
        if not tag_u and not props and not it.id and it.where is None:
            return hits
        seen = {h.hid for h in hits}
        for rec in pending:
            if rec.tag == "EDG" or (tag_u and rec.tag.upper() != tag_u):
                continue
            if it.id and it.id not in (rec.hid, rec.fields.get("id")):
                continue
            if any(str(rec.fields.get(k, "")) != v for k, v in props.items()):
                continue
            if it.where is not None:
                from memnet.gql import eval_where

                if not eval_where(rec, it.where):
                    continue
            if rec.hid in seen:
                hits = [h for h in hits if h.hid != rec.hid]
            hits.append(rec)
            seen.add(rec.hid)
        return hits

    def _same_thing_pair(self, it: NodeRec) -> tuple[Record, Record]:
        keep_hits = self._pattern_hits(
            NodeRec(
                op=Op.PATCH,
                kind=it.kind,
                id="",
                match_props=dict(it.match_props or {}),
            )
        )
        drop_hits = self._pattern_hits(
            NodeRec(
                op=Op.PATCH,
                kind=it.absorb_kind,
                id="",
                match_props=dict(it.absorb_match_props or {}),
            )
        )
        if len(keep_hits) > 1:
            raise MemNetError(
                "cue_conflict",
                f"SameThingAbsorb keep |Q|={len(keep_hits)}; SHALL NOT pick one root",
            )
        if len(drop_hits) > 1:
            raise MemNetError(
                "cue_conflict",
                f"SameThingAbsorb drop |Q|={len(drop_hits)}; SHALL NOT pick one root",
            )
        if not keep_hits or not drop_hits:
            raise MemNetError(
                "not_found",
                "SameThingAbsorb MATCH missed a pattern (labels+properties)",
            )
        if keep_hits[0].hid == drop_hits[0].hid:
            raise MemNetError(
                "cue_conflict",
                "SameThingAbsorb patterns hit the same element; name is a candidate only",
            )
        return keep_hits[0], drop_hits[0]

    def _resolve_end(
        self,
        token: str,
        label: str,
        props: dict[str, str],
        *,
        pending: list[Record] | _PendingIndex | None = None,
    ) -> str:
        store = self.ss.store
        if not isinstance(pending, _PendingIndex):
            pending = _PendingIndex(pending or [])
        want = {k: str(v) for k, v in (props or {}).items() if str(v) != ""}
        if label or want:
            hits = self._match_nodes_with_pending(tag=label or None, props=want, pending=pending)
            pending_hits = [h for h in hits if h.hid in pending.hids]
            # Same-batch CREATE wins for wiring; not absorb of historical twins.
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
        row = pending.by_token(token)
        if row is not None:
            return row.hid
        raise MemNetError(
            "not_found",
            f"relationship end {token!r} unmatched (labels+properties)",
        )

    def _match_nodes_with_pending(
        self,
        *,
        tag: str | None,
        props: dict[str, str],
        pending: list[Record] | _PendingIndex | None,
    ) -> list[Record]:
        hits = list(self.ss.store.match_nodes(tag=tag, props=props))
        seen = {r.hid for r in hits}
        want = {k: str(v) for k, v in (props or {}).items() if v is not None}
        if not isinstance(pending, _PendingIndex):
            pending = _PendingIndex(pending or [])
        for rec in pending.match(tag.upper() if tag else None, want):
            if rec.hid not in seen:
                hits.append(rec)
                seen.add(rec.hid)
        hits.sort(key=lambda r: r.hid)
        return hits

    def _rel_set_hits(self, it: RelSetRec) -> list[Record]:
        """Relationships matching a relationship SET pattern and its WHERE."""
        from memnet.gql import eval_where

        store = self.ss.store
        if it.edge_id:
            one = store.resolve_one(it.edge_id)
            cands = [one] if one is not None and one.tag == "EDG" else []
        else:
            cands = store.list_records("EDG")
        src_hid = dst_hid = None
        if it.frm:
            src = store.resolve_one(it.frm)
            if src is None:
                raise MemNetError("not_found", "relationship SET matched no element")
            src_hid = src.hid
        if it.to:
            dst = store.resolve_one(it.to)
            if dst is None:
                raise MemNetError("not_found", "relationship SET matched no element")
            dst_hid = dst.hid
        hits: list[Record] = []
        for rec in cands:
            if it.rel and standard_relation(rec.fields.get("relation", "")) != it.rel:
                continue
            if src_hid is not None and rec.fields.get("src") != src_hid:
                continue
            if dst_hid is not None and rec.fields.get("dist") != dst_hid:
                continue
            if it.where is not None:
                view = Record(
                    tag="EDG",
                    fields={**_split_attrs(rec.fields.get("attrs", "")), **rec.fields},
                    hid=rec.hid,
                )
                if not eval_where(view, it.where):
                    continue
            hits.append(rec)
        hits.sort(key=lambda r: r.hid)
        return hits

    def _batch_edge_hits(
        self, it: EdgeRec, deferred: list[EdgeRec], dead: set[int]
    ) -> list[EdgeRec]:
        """Live same-batch edge CREATEs (still unresolved) a DELETE / SET pattern matches.

        Matches by id, relation type, end text as written and the WHERE over the
        attrs view, like the stored-edge path. Ends given as label/props patterns
        on either side are not compared (an id or relation pattern is the way).
        """
        from memnet.gql import eval_where

        where = getattr(it, "where", None)
        out: list[EdgeRec] = []
        for e in deferred:
            if id(e) in dead:
                continue
            if it.edge_id and e.edge_id != it.edge_id:
                continue
            if it.rel and e.rel != it.rel:
                continue
            if it.frm and e.frm != it.frm:
                continue
            if it.to and e.to != it.to:
                continue
            if where is not None:
                fields = {f.key: f.value for f in e.fields}
                fields.update(
                    {"id": e.edge_id or "", "relation": e.rel, "src": e.frm, "dist": e.to}
                )
                view = Record(
                    tag="EDG",
                    fields={**_split_attrs(fields.get("attrs", "")), **fields},
                    hid=e.edge_id or "",
                )
                if not eval_where(view, where):
                    continue
            out.append(e)
        return out

    def _stored_edge_drop_or_none(self, it: EdgeRec, by_id: bool) -> str | None:
        """Stored edge a DELETE would also hit; None if none. cue_conflict stays raised.

        An id names one edge: the same-batch CREATE wins, so no stored lookup.
        """
        if by_id:
            return None
        try:
            return self._resolve_edge_drop(it)
        except MemNetError as exc:
            if exc.code == "not_found":
                return None
            raise

    def _drop_same_id_set(self, it: RelSetRec, batch_hits: list[EdgeRec]) -> RelSetRec:
        """Stable ids: ``SET r.id`` to the id it has is a no-op; another id is a rename."""
        current = {e.edge_id for e in batch_hits}
        try:
            current |= {r.fields.get("id") for r in self._rel_set_hits(it)}
        except MemNetError as exc:
            if exc.code != "not_found" or not batch_hits:
                raise
        if not current:
            raise MemNetError("not_found", "relationship SET matched no element")
        if any(f.key == "id" and current != {f.value} for f in it.fields):
            raise MemNetError("id_stable", "rename|relationship SET cannot change id")
        return replace(it, fields=[f for f in it.fields if f.key != "id"])

    def _rel_set_check_fields(self, it: RelSetRec) -> None:
        for f in it.fields:
            if f.key in ("id", "merge", "src", "dist", "relation"):
                raise MemNetError(
                    "invalid_field",
                    f"relationship SET cannot change {f.key}",
                    example="MATCH ()-[r:links]-() WHERE r.kind = 'a' SET r.kind = 'b'",
                )

    def _rel_set_records(self, it: RelSetRec) -> list[Record]:
        """One updated EDG record per matching relationship (nothing dropped)."""
        for f in it.fields:
            if f.key in ("id", "merge", "src", "dist", "relation"):
                raise MemNetError(
                    "invalid_field",
                    f"relationship SET cannot change {f.key}",
                    example="MATCH ()-[r:links]-() WHERE r.kind = 'a' SET r.kind = 'b'",
                )
        hits = self._rel_set_hits(it)
        if not hits:
            raise MemNetError("not_found", "relationship SET matched no element")
        caps = getattr(self.ss, "caps", None)
        out: list[Record] = []
        for rec in hits:
            fields = dict(rec.fields)
            attrs = _split_attrs(fields.get("attrs", ""))
            for f in it.fields:
                if f.key in ("fromPort", "src_port"):
                    fields["src_port"] = f.value
                elif f.key in ("toPort", "dist_port"):
                    fields["dist_port"] = f.value
                elif f.key in ("at", "recycle", "carries", "wire"):
                    fields[f.key] = f.value
                else:
                    attrs[f.key] = f.value
            bare = [p for p in fields.get("attrs", "").split(";") if p and "=" not in p]
            fields["attrs"] = ";".join(bare + [f"{k}={v}" for k, v in attrs.items()])
            if caps is not None:
                for val in fields.values():
                    if val:
                        check_value_bytes(val, caps)
            out.append(Record(tag="EDG", fields=fields, hid=rec.hid))
        return out

    def _resolve_edge_drop(self, it: EdgeRec) -> str:
        from memnet.gql import eval_where

        store = self.ss.store
        where = it.where if isinstance(it, RelDropRec) else None

        def where_ok(rec: Record) -> bool:
            if where is None:
                return True
            view = Record(
                tag="EDG",
                fields={**_split_attrs(rec.fields.get("attrs", "")), **rec.fields},
                hid=rec.hid,
            )
            return eval_where(view, where)

        if it.edge_id:
            rec = store.resolve_one(it.edge_id)
            if rec is None or rec.tag != "EDG" or not where_ok(rec):
                raise MemNetError("not_found", "relationship DELETE matched no element")
            return rec.hid
        # Deprecated shape kept working: relation-only DELETE (no id, no ends, e.g.
        # MATCH (a)-[e:helps]->(b) DELETE e) resolves by relation alone. It still
        # goes through the cardinality rule below, so >1 match is cue_conflict,
        # never an arbitrary pick. Fully unscoped DELETE r stays bad_request.
        if not it.frm and not it.to and not it.rel:
            raise MemNetError(
                "bad_request",
                "relationship DELETE needs an id, end nodes, or a relation type",
                example="MATCH (a {id:'N1'})-[r]->(b {id:'N2'}) DELETE r",
            )
        src_hid = dst_hid = None
        if it.frm:
            src = store.resolve_one(it.frm)
            if src is None:
                raise MemNetError("not_found", "relationship DELETE matched no element")
            src_hid = src.hid
        if it.to:
            dst = store.resolve_one(it.to)
            if dst is None:
                raise MemNetError("not_found", "relationship DELETE matched no element")
            dst_hid = dst.hid
        hits: list[str] = []
        for rec in store.list_records("EDG"):
            if it.rel and standard_relation(rec.fields.get("relation", "")) != it.rel:
                continue
            if src_hid is not None and rec.fields.get("src") != src_hid:
                continue
            if dst_hid is not None and rec.fields.get("dist") != dst_hid:
                continue
            if not where_ok(rec):
                continue
            hits.append(rec.hid)
        if not hits:
            raise MemNetError("not_found", "relationship DELETE matched no element")
        if len(hits) > 1:
            raise MemNetError(
                "cue_conflict",
                f"relationship DELETE |Q|={len(hits)}; SHALL NOT pick one root or absorb",
            )
        return hits[0]

    def _node_to_record(
        self, node: NodeRec, *, staged: dict[str, dict[str, str]] | None = None
    ) -> Record:
        """Record for ``node``; ``staged`` overrides the stored row it fills from."""
        kind = node.kind
        bound = None
        if node.op == Op.PATCH:
            hits = self._pattern_hits(node)
            if len(hits) == 1:
                bound = hits[0]
                if not kind:
                    kind = bound.tag
        unlabeled = not kind
        if unlabeled:
            kind = ""
        tag_def = self.ss.tag_map.get(kind) if kind else None
        if kind and not tag_def:
            known = ",".join(self.ss.tag_map.tag_names())
            raise MemNetError("unknown_tag", f"{kind} not in schema known: {known}")
        if tag_def is not None:
            kind = tag_def.tag

        fields: dict[str, str] = {}
        base = dict((staged or {}).get(bound.hid, bound.fields)) if bound else {}
        nick = node.id
        if nick and not str(nick).startswith("_el"):
            fields["id"] = nick
        elif bound and bound.id:
            fields["id"] = bound.id

        for f in node.fields:
            if f.op in ("+=", "-="):
                cur = base.get(f.key, fields.get(f.key, "0"))
                try:
                    cur_n = float(cur)
                    delta = float(f.value)
                except ValueError as exc:
                    raise MemNetError(
                        "bad_numeric",
                        f"{f.key}{f.op}{f.value} requires numeric field",
                        example=(f"MATCH (n) SET n.{f.key} = <number>"),
                    ) from exc
                result = cur_n + delta if f.op == "+=" else cur_n - delta
                fields[f.key] = str(result).rstrip("0").rstrip(".")
                if fields[f.key] == "-0":
                    fields[f.key] = "0"
            else:
                fields[f.key] = f.value

        if tag_def:
            for fname in tag_def.fields:
                fields.setdefault(fname, base.get(fname, ""))
            if not fields.get("id"):
                fields.pop("id", None)
        caps = getattr(self.ss, "caps", None)
        if caps is not None:
            for val in fields.values():
                if val:
                    check_value_bytes(val, caps)
        rec = Record(tag=kind, fields=fields)
        if bound is not None:
            rec.hid = bound.hid
        return rec

    def _edge_id_allocator(self, batch: list[Record], deferred: list[EdgeRec]) -> IdAllocator:
        """IdAllocator that will not reuse any nickname in the store, the batch, or a CREATE id.

        Seeded from the store's per-prefix id high-water (never lowered, so no
        live or deleted id is minted again) plus the batch ids: O(batch), not
        O(store). Mints the same ids as seeding from the whole nickname set.
        """
        batch_ids = [r.fields["id"] for r in batch if r.fields.get("id")]
        alloc = IdAllocator.from_high_water(self.ss.store.id_high_water(), batch_ids)
        for it in deferred:
            if it.edge_id:
                alloc.observe(it.edge_id)
        return alloc

    def _mint_pipe_edge_ids(self, records: list[Record]) -> None:
        """Legacy pipe @EDG lines without an id get an E id (in place)."""
        if not any(r.tag == "EDG" and not r.fields.get("id") for r in records):
            return
        alloc = self._edge_id_allocator(records, [])
        for r in records:
            if r.tag == "EDG" and not r.fields.get("id"):
                r.fields["id"] = alloc.mint("E")

    def _edge_to_record(self, edge: EdgeRec) -> Record:
        tag_def = self.ss.tag_map.get("EDG")
        if not tag_def:
            raise MemNetError("unknown_tag", "EDG not in schema")
        eid = edge.edge_id or ""
        existing = self.ss.store.resolve_one(eid) if eid and edge.op == Op.PATCH else None
        base = dict(existing.fields) if existing else {}
        fields: dict[str, str] = {
            "src": edge.frm or base.get("src", ""),
            "relation": edge.rel or base.get("relation", ""),
            "dist": edge.to or base.get("dist", ""),
            "at": base.get("at", ""),
            "attrs": base.get("attrs", ""),
            "recycle": base.get("recycle", "persistent"),
        }
        if eid and not str(eid).startswith("_el"):
            fields["id"] = eid
        elif base.get("id"):
            # PATCH addressed by handle keeps the edge's existing id
            fields["id"] = base["id"]
        for k in ("src_port", "dist_port", "carries", "wire"):
            if k in base and base[k]:
                fields[k] = base[k]
        for f in edge.fields:
            if f.key in ("src", "relation", "dist", "at", "attrs", "recycle"):
                fields[f.key] = f.value
            elif f.key in ("fromPort", "src_port"):
                fields["src_port"] = f.value
            elif f.key in ("toPort", "dist_port"):
                fields["dist_port"] = f.value
            elif f.key in ("carries", "wire"):
                fields[f.key] = f.value
            elif f.key == "note":
                fields["attrs"] = f.value
            else:
                if fields["attrs"]:
                    fields["attrs"] = f"{fields['attrs']};{f.key}={f.value}"
                else:
                    fields["attrs"] = f"{f.key}={f.value}"
        for fname in tag_def.fields:
            fields.setdefault(fname, "")
        if not fields.get("id"):
            fields.pop("id", None)
        caps = getattr(self.ss, "caps", None)
        if caps is not None:
            for val in fields.values():
                if val:
                    check_value_bytes(val, caps)
        rec = Record(tag="EDG", fields=fields)
        if existing is not None:
            rec.hid = existing.hid
        return rec

    def _commit_records(
        self,
        records: list[Record],
        *,
        mode: str,
        dry_run: bool,
        allow_new_relation: bool,
        agent: str | None,
        dialect: str,
    ) -> MutateResult:
        proxy.check_records(records)
        if dry_run:
            ack = [emit_record(r, self.ss.tag_map) for r in records]
            return MutateResult(records=records, ack_lines=ack, dialect=dialect)

        warnings: list[str] = []
        added: list[str] = []
        replaced: list[Record] = []
        try:
            for rec in records:
                old = self.ss.store._by_hid.get(rec.hid)
                if old is None and rec.id:
                    old = self.ss.store.resolve_one(rec.id)
                    if old is not None:
                        rec.hid = old.hid
                if old is None:
                    added.append(rec.hid)
                else:
                    replaced.append(old)
                # Pipe rows only come through leftover add (mutate refuses pipe).
                warns = self.ss.store.add_row(
                    rec,
                    agent=agent,
                    allow_new_relation=allow_new_relation,
                    relations=self.ss.relations,
                )
                warnings.extend(warns)
                warnings.extend(_settled_warning(rec, old))
            self._refuse_over_field_cap()
            self._refuse_over_line_cap({r.hid for r in records})
            self.ss.mark_written()
        except MemNetError:
            for rid in added:
                self.ss.store.delete(rid)
            for old in replaced:
                self.ss.store.restore_row(old, {})
            raise

        ack = [emit_record(r, self.ss.tag_map) for r in records]
        return MutateResult(
            records=records,
            ack_lines=ack,
            warnings=warnings,
            dialect=dialect,
        )


def _split_attrs(raw: str) -> dict[str, str]:
    """``k=v`` pairs of EDG ``attrs`` (``k=v;k2=v2``), in order; bare notes skipped."""
    out: dict[str, str] = {}
    for part in (raw or "").split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k] = v
    return out
