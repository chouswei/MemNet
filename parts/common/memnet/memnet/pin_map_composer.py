"""PinMapComposer / PinMapShapedRead — live pin map as shaped GQL subgraph.

Emits openCypher-family node and relationship lines (gql-wire-profile §5).
Nickname property ``id`` stays off this emit (``include_nickname=False``).
Store-identity keys (``hid`` / ``_memnet_hid`` / ``elementId``) are dropped by
``gql.SHAPE_DROP_KEYS`` on every GQL emit. Cue / match_nickname may
still look up a nickname.
Optional ``view=`` grain: ``shell`` / ``interior`` taught; ``flowchart`` /
``parts`` / ``statechart`` accepted with soft shell caps.

Empty cue is session outline (0.11): kinds + LIMIT exemplars of S. ``view=shell``
without a seed is still that census, not a 1-hop of the session.

Non-empty codebook miss (tokens present, MATCH_L empty) is Peak_L last-resort
residual cue (0.18), then ShapeWalk — not outline, not default goldfish.
CueConflict is MATCH_L |Q|>1 (or leftover nickname multi-hit) only. A codebook
miss MUST emit ``## CueMiss`` / ``## Peak_L``, never ``## CueConflict``.
"""

from __future__ import annotations

from dataclasses import dataclass

from memnet.config import (
    DEFAULT_QUERY_DEPTH,
    DEFAULT_QUERY_MAX_ROWS,
    MAX_QUERY_MAX_ROWS,
    OUTLINE_EXEMPLAR_LIMIT,
    standard_relation,
)
from memnet.exceptions import MemNetError
from memnet.gql import emit_node_shaped
from memnet.models import Record
from memnet.observable_rank import (
    node_rank_key,
    ranked,
    record_rank_key,
    resolve_from_rows,
)

# Soft shell caps (docs/grammar — view budget).
SHELL_MAX_NODES = 8
SHELL_MAX_EDGES = 12

PIN_MAP_VIEWS_TEACH = frozenset({"shell", "interior"})
PIN_MAP_VIEWS_SOFT = frozenset({"flowchart", "parts", "statechart"})
PIN_MAP_VIEWS = PIN_MAP_VIEWS_TEACH | PIN_MAP_VIEWS_SOFT


def normalize_view(view: str | None) -> str | None:
    """Return canonical view token, or None for default depth/max_rows behaviour."""
    if view is None:
        return None
    text = str(view).strip().lower()
    if not text or text in ("default", "all"):
        return None
    if text not in PIN_MAP_VIEWS:
        raise MemNetError(
            "bad_view",
            f"unknown view={view!r}; expected shell|interior|flowchart|parts|statechart (or omit)",
        )
    return text


def resolve_view_budget(
    view: str | None,
    *,
    depth: int,
    max_rows: int,
) -> tuple[int, int, bool]:
    """Map ``view=`` to (depth, max_rows, apply_shell_soft_cap)."""
    v = normalize_view(view)
    if v is None or v == "interior":
        return depth, max_rows, False
    return min(depth, 1), max_rows, True


def apply_shell_soft_cap(
    rows: list[Record],
    *,
    anchor: str | None,
    max_nodes: int = SHELL_MAX_NODES,
    max_edges: int = SHELL_MAX_EDGES,
) -> list[Record]:
    """Truncate NODE/EDGE payload to soft shell caps."""
    nodes: list[Record] = []
    edges: list[Record] = []
    for rec in rows:
        if rec.tag == "EDG" or getattr(rec, "kind", None) == "edge":
            edges.append(rec)
        else:
            nodes.append(rec)

    if anchor:
        nodes = sorted(
            nodes,
            key=lambda r: (
                0 if r.hid == anchor or r.id == anchor else 1,
                node_rank_key(r),
            ),
        )
    else:
        nodes = ranked(nodes)
    nodes = nodes[:max_nodes]
    kept = {r.hid for r in nodes}
    resolve = resolve_from_rows(nodes + edges)

    def _edge_rank(e: Record) -> tuple:
        src = e.fields.get("src", "")
        dist = e.fields.get("dist", "")
        both = int(src in kept) + int(dist in kept)
        return (-both, record_rank_key(e, resolve))

    filtered: list[Record] = []
    for e in sorted(edges, key=_edge_rank):
        src = e.fields.get("src", "")
        dist = e.fields.get("dist", "")
        if src in kept or dist in kept:
            filtered.append(e)
        if len(filtered) >= max_edges:
            break

    return nodes + filtered


def _payload_count(rows: list[Record]) -> int:
    return len(rows)


def emit_truncation(
    notes: list[dict],
    *,
    max_rows: int,
) -> str:
    """Shaped emit mark when a hard cap clipped the neighbourhood. Not a command."""
    if not notes:
        return ""
    try:
        from memnet.admin_usage import note_truncation

        note_truncation([str(note.get("reason") or "max_rows") for note in notes])
    except Exception:  # noqa: BLE001 — tally must not change emit
        pass
    reasons: list[str] = []
    omitted = 0
    for note in notes:
        reason = str(note.get("reason") or "max_rows")
        if reason not in reasons:
            reasons.append(reason)
        offered = note.get("offered")
        kept = note.get("kept")
        if reason in {"max_rows", "shell", "fanout"} and offered is not None and kept is not None:
            omitted = max(omitted, int(offered) - int(kept))
    reason_s = ",".join(reasons) if reasons else "max_rows"
    return f"## Truncation truncated=true M={max_rows} omitted={omitted} reason={reason_s}\n"


def _endpoint_label(store, node_id: str) -> str:
    rec = store.get(node_id) if store is not None else None
    if rec is not None and rec.tag and rec.tag != "EDG":
        return rec.tag
    return "NODE"


def record_to_gql_line(rec: Record, *, store=None) -> str:
    """Project an internal Record to one shaped GQL present line."""
    if rec.tag == "EDG":
        src = rec.fields.get("src", "")
        dist = rec.fields.get("dist", "")
        src_line = _endpoint_shaped(store, src)
        dst_line = _endpoint_shaped(store, dist)
        rel = standard_relation(rec.fields.get("relation", "related") or "related")
        rel_fields = dict(rec.fields)
        from memnet.gql import _emit_props

        rel_props: dict[str, str] = {}
        for store_key, wire_key in (
            ("fromPort", "fromPort"),
            ("toPort", "toPort"),
            ("src_port", "fromPort"),
            ("dist_port", "toPort"),
            ("carries", "carries"),
        ):
            if store_key in rel_fields and rel_fields[store_key]:
                rel_props[wire_key] = rel_fields[store_key]
        # No edge id on pin_map (wire profile 2: nickname id MUST NOT appear on pin_map,
        # edges included). Edge ids are shown on the EDG dump only (Record.edge_handle),
        # and an edge is deleted on pin_map by its ends. Minted E ids depend on CREATE
        # order, so showing them here would break the shuffle-invariant pin_map order.
        # MN-REQ-08.10: the edge's stored properties (attrs: key=value pairs and the
        # bare note) show as one ``note`` holding attrs as stored, after the port keys
        # and carries. Always a quoted string, so a numeric or JSON-looking value
        # round-trips through mutate as the same text. Empty attrs: no note.
        from memnet.gql import _escape_str

        attrs = rel_fields.get("attrs", "")
        parts = [p for p in (_emit_props(rel_props)[1:-1] if rel_props else "",) if p]
        if attrs:
            parts.append(f"note: '{_escape_str(attrs)}'")
        rel_s = f":{rel} {{{', '.join(parts)}}}" if parts else f":{rel}"
        return f"{src_line}-[{rel_s}]->{dst_line}"
    fields = {k: v for k, v in rec.fields.items() if k != "id"}
    return emit_node_shaped(
        rec.tag if rec.tag != "NODE" else rec.tag,
        rec.id,
        fields,
        include_nickname=False,
    )


def _endpoint_shaped(store, token: str) -> str:
    rec = None
    if store is not None and hasattr(store, "resolve_one"):
        rec = store.resolve_one(token)
    if rec is None:
        return emit_node_shaped("NODE", "", {}, include_nickname=False)
    fields = {k: v for k, v in rec.fields.items() if k != "id"}
    kind = rec.tag if rec.tag and rec.tag != "EDG" else "NODE"
    return emit_node_shaped(kind, rec.id, fields, include_nickname=False)


class PinMapComposer:
    """Compose anchored live pin map; emit shaped openCypher-family subgraph.

    SysML target name: PinMapShapedRead.
    """

    def __init__(self, session_store) -> None:
        self.ss = session_store
        # After compose: offset of the next CueConflict page of a kind / locator /
        # keyword cue, or None (one hit, a miss, a nickname cue, the outline, or the
        # last page). Paging (MN-REQ-14.13) reads it; the reply never shows it.
        self.next_offset: int | None = None
        # After compose with walk_offset: offset of the next neighbourhood page
        # (#438), or None (last page, or the read was a cue list / outline / miss).
        self.next_walk_offset: int | None = None
        # After compose: the rows of the seeded neighbourhood read, or None when
        # the reply was a cue list, a miss or the outline. The cross-session walk
        # (#442) looks for links in these rows only.
        self.walk_rows: list[Record] | None = None

    def compose(
        self,
        *,
        anchor: str | None,
        anchors: list[str] | None = None,
        kind: str | None = None,
        locators: list[tuple[str, str]] | None = None,
        keyword: str | None = None,
        limit: int | None = None,
        offset: int = 0,
        depth: int = DEFAULT_QUERY_DEPTH,
        max_rows: int = DEFAULT_QUERY_MAX_ROWS,
        active_only: bool = True,
        require_anchor: bool = False,
        view: str | None = None,
        caller: str | None = None,
        agent: str | None = None,
        relations: list[str] | None = None,
        direction: str | None = None,
        walk_offset: int | None = None,
    ) -> tuple[list[Record], str]:
        """Return (records, shaped GQL text).

        ``offset`` skips that many ranked hits of a kind / locator / keyword cue
        (the CueConflict list page); it does not touch a nickname cue or the
        outline. ``depth=0`` gives the seed node(s) with no neighbourhood.
        ``relations`` keeps only edges of those types in the neighbourhood and
        ``direction`` (out / in / both) only edges in that direction, both
        during the walk (MN-REQ-04.13); neither changes the seeds.
        ``walk_offset`` (not None) pages the neighbourhood of the seeds (#438):
        ``max_rows`` rows from that offset; ``next_walk_offset`` is set when more
        remain. A view with soft shell caps is not paged.
        """
        from memnet.acl import check_permission

        self.next_offset = None
        self.next_walk_offset = None
        self.walk_rows = None
        check_permission(
            getattr(self.ss, "acl", None),
            caller=caller,
            permission="pin_map",
            agent=agent,
        )
        if max_rows <= 0:
            raise MemNetError("limit_out_of_range", "max_rows must be >= 1")
        if depth < 0:
            raise MemNetError("limit_out_of_range", "depth must be >= 0")
        rel_filter = resolve_relation_filter(self.ss, relations)
        walk_dir = resolve_direction(direction)
        seed_ids: list[str] = []
        cue_on = bool(kind or locators or (keyword and str(keyword).strip()))
        leftover_nicks: list[str] = []
        for aid in list(anchors or []):
            if aid and aid not in leftover_nicks:
                leftover_nicks.append(aid)
        if anchor and anchor not in leftover_nicks:
            leftover_nicks.append(anchor)
        if require_anchor and not leftover_nicks and not cue_on:
            raise MemNetError(
                "no_anchor",
                "pin map leftover --anchor is not product; cue with kind/locator/keyword",
            )
        Q: list[Record] = []
        honesty_prefix = ""
        if cue_on:
            page = limit or max(1, max_rows)
            found = bounded_match_find(
                self.ss.store,
                kind=kind,
                locators=list(locators or []),
                keyword=keyword,
                limit=page,
                offset=offset,
            )
            Q = list(found.seeds)
            if found.conflict:
                # MATCH_L lists one page of Q; cardinality is the true hit count.
                if offset + page < found.total:
                    self.next_offset = offset + page
                seeds = ranked(found.seeds, resolve=self.ss.store.resolve_one)
                text = emit_cue_conflict(seeds, cardinality=found.total, store=self.ss.store)
                return seeds, text
            if not Q:
                # Last-resort Peak_L: non-empty codebook miss, not empty-q outline.
                # Honesty: miss is CueMiss/Peak_L, never CueConflict (that mark is MATCH_L |Q|>1).
                from memnet.peak_l import peak_l

                peaks, npeak = peak_l(
                    self.ss.store,
                    limit=limit or max(1, max_rows),
                    active_only=active_only,
                )
                miss_text = emit_cue_miss_peak(peaks, cardinality=npeak, store=self.ss.store)
                if npeak > 1:
                    return ranked(peaks, resolve=self.ss.store.resolve_one), miss_text
                if not peaks:
                    return [], miss_text
                Q = list(peaks)
                honesty_prefix = emit_cue_miss_peak_banners(npeak)
            Q = ranked(Q, resolve=self.ss.store.resolve_one)
            seed_ids = [r.hid for r in Q]
        elif leftover_nicks:
            seen_h: set[str] = set()
            for nick in leftover_nicks:
                hits = self.ss.store.match_nickname(nick)
                one = self.ss.store.resolve_one(nick)
                if len(hits) > 1:
                    text = emit_cue_conflict(hits, cardinality=len(hits), store=self.ss.store)
                    return hits, text
                if one is None:
                    continue
                if one.hid not in seen_h:
                    seen_h.add(one.hid)
                    Q.append(one)
            if not Q:
                return [], ""
            Q = ranked(Q, resolve=self.ss.store.resolve_one)
            seed_ids = [r.hid for r in Q]
        else:
            # Empty q: Recall census of S (0.11 outline). Ask the session, not a
            # node. view=shell is grain on a seed — ignore it here (not a 1-hop
            # of everything). leftover empty-seed skip is leftover only.
            return compose_session_outline(
                self.ss.store,
                active_only=active_only,
                max_rows=max_rows,
            )
        stale_warnings: list = []
        clip_notes: list[dict] = []
        eff_depth, eff_max_rows, soft_cap = resolve_view_budget(
            view, depth=depth, max_rows=max_rows
        )
        page: dict | None = None
        if walk_offset is not None and not soft_cap:
            page = {"offset": walk_offset}
        rows = self.ss.store.context_pack(
            anchor_ids=seed_ids,
            depth=eff_depth,
            max_rows=eff_max_rows,
            active_only=active_only,
            stale_warnings=stale_warnings,
            clip_notes=clip_notes,
            relations=rel_filter,
            direction=walk_dir,
            page=page,
        )
        if page is not None:
            self.next_walk_offset = page.get("next")
        if soft_cap:
            before = rows
            rows = apply_shell_soft_cap(rows, anchor=seed_ids[0])
            offered_n = _payload_count(before)
            kept_n = _payload_count(rows)
            if offered_n > kept_n:
                clip_notes.append({"reason": "shell", "offered": offered_n, "kept": kept_n})
        self.walk_rows = rows
        text = self.emit_gql(rows)
        trunc_text = emit_truncation(clip_notes, max_rows=eff_max_rows)
        prefix = honesty_prefix + trunc_text
        if prefix:
            text = prefix + text
        return rows, text

    def _one_node(
        self,
        *,
        which: str,
        nicks: list[str],
        kind: str | None,
        locators: list[tuple[str, str]],
        keyword: str | None,
    ) -> Record:
        """The one node a path end names; refuse ``not_found`` / ``cue_conflict``."""
        store = self.ss.store
        hits: list[Record] = []
        if nicks:
            for nick in nicks:
                for rec in store.match_nickname(nick):
                    if rec not in hits:
                        hits.append(rec)
        elif kind or locators or (keyword and keyword.strip()):
            found = bounded_match_find(
                store, kind=kind, locators=list(locators), keyword=keyword, limit=2
            )
            hits = list(found.seeds)
            if found.total > 1:
                raise MemNetError(
                    "cue_conflict", f"path {which} matches {found.total} nodes; narrow the cue"
                )
        else:
            raise MemNetError("no_anchor", f"path needs a {which} cue")
        if not hits:
            raise MemNetError("not_found", f"path {which} matches no node")
        if len(hits) > 1:
            raise MemNetError("cue_conflict", f"path {which} matches {len(hits)} nodes")
        return hits[0]

    def compose_path(
        self,
        *,
        anchors: list[str] | None = None,
        kind: str | None = None,
        locators: list[tuple[str, str]] | None = None,
        keyword: str | None = None,
        to: list[str] | None = None,
        to_kind: str | None = None,
        to_locators: list[tuple[str, str]] | None = None,
        to_keyword: str | None = None,
        depth: int = DEFAULT_QUERY_DEPTH,
        relations: list[str] | None = None,
        direction: str | None = None,
        caller: str | None = None,
        agent: str | None = None,
    ) -> tuple[list[Record], str]:
        """Shortest path between two nodes, as shaped lines in path order (#439).

        Each end is one node, named by nickname cue(s) or by kind / locator /
        keyword (refused ``not_found`` or ``cue_conflict`` otherwise). ``depth``
        is the hop bound, clipped to ``max_depth`` (Truncation reason=depth).
        The walk filters apply as in pin_map (MN-REQ-04.13). Reply: ``## Path
        hops=N`` then the path's nodes and its edges, each in path order; or
        ``## Path none within=D`` when there is none within the bound, or
        ``## Path none within=D searched=partial`` with Truncation
        reason=path_budget when the search budget ran out first.
        """
        from memnet.acl import check_permission

        check_permission(
            getattr(self.ss, "acl", None), caller=caller, permission="pin_map", agent=agent
        )
        rel_filter = resolve_relation_filter(self.ss, relations)
        walk_dir = resolve_direction(direction)
        if depth < 1:
            raise MemNetError("limit_out_of_range", "path depth must be >= 1")
        start = self._one_node(
            which="start",
            nicks=list(anchors or []),
            kind=kind,
            locators=list(locators or []),
            keyword=keyword,
        )
        goal = self._one_node(
            which="end",
            nicks=list(to or []),
            kind=to_kind,
            locators=list(to_locators or []),
            keyword=to_keyword,
        )
        store = self.ss.store
        notes: list[dict] = []
        max_hops = depth
        if depth > store.caps.max_depth:
            notes.append({"reason": "depth", "offered": depth, "kept": store.caps.max_depth})
            max_hops = store.caps.max_depth
        path, exhausted = store.shortest_path(
            start.hid,
            goal.hid,
            max_hops=max_hops,
            relations=rel_filter,
            direction=walk_dir,
        )
        if exhausted:
            notes.append({"reason": "path_budget"})
        trunc = emit_truncation(notes, max_rows=max_hops) if notes else ""
        if path is None:
            tail = " searched=partial" if exhausted else ""
            return [], f"{trunc}## Path none within={max_hops}{tail}\n"
        nodes = [r for r in path if r.tag != "EDG"]
        edges = [r for r in path if r.tag == "EDG"]
        lines = [f"## Path hops={len(edges)}"]
        lines += [record_to_gql_line(r, store=store) for r in nodes]
        lines += [record_to_gql_line(r, store=store) for r in edges]
        return path, trunc + "\n".join(lines) + "\n"

    def emit_gql(self, rows: list[Record]) -> str:
        """Emit shaped subgraph lines (nodes, then edges)."""
        nodes: list[Record] = []
        edges: list[Record] = []
        for rec in rows:
            if rec.tag == "EDG":
                edges.append(rec)
            else:
                nodes.append(rec)
        store = self.ss.store
        resolve = store.resolve_one
        nodes = ranked(nodes, resolve=resolve)
        edges = ranked(edges, resolve=resolve)
        lines: list[str] = []
        for r in nodes:
            lines.append(record_to_gql_line(r, store=store))
        for r in edges:
            lines.append(record_to_gql_line(r, store=store))
        return "\n".join(lines) + ("\n" if lines else "")

    # Back-compat alias used by older call sites / tests during M2 cutover
    def emit_tier_a(self, rows: list[Record]) -> str:
        return self.emit_gql(rows)


def compose_session_outline(
    store,
    *,
    active_only: bool = True,
    max_rows: int = DEFAULT_QUERY_MAX_ROWS,
    exemplar_limit: int = OUTLINE_EXEMPLAR_LIMIT,
) -> tuple[list[Record], str]:
    """Empty-q Recall of S: kinds that exist plus LIMIT exemplars.

    Teach name = outline. Still one Recall operator. No edges, no MATCH seed,
    no dump of S, no hidden handle on the wire. CueConflict if shown
    exemplars collide on a nickname cue (two roots stay two).
    """
    per_kind = max(1, exemplar_limit)
    total_cap = max(1, max_rows)
    rows = [r for r in store.list_records(active_only=active_only) if r.tag != "EDG"]
    by_kind: dict[str, list[Record]] = {}
    for rec in rows:
        by_kind.setdefault(rec.tag, []).append(rec)
    kinds = sorted(by_kind.keys(), key=lambda k: (k == "", k))
    kind_names = [k if k else "(unlabeled)" for k in kinds]
    kinds_s = ",".join(kind_names)
    lines = [f"## outline LIMIT={per_kind} kinds={kinds_s}"]
    census_offer = sum(min(per_kind, len(by_kind[k])) for k in kinds)
    exemplars: list[Record] = []
    nick_counts: dict[str, int] = {}
    for kind in kinds:
        if len(exemplars) >= total_cap:
            break
        bucket = ranked(by_kind[kind], resolve=getattr(store, "resolve_one", None))
        room = min(per_kind, total_cap - len(exemplars))
        taken = bucket[:room]
        exemplars.extend(taken)
        for rec in taken:
            nick = rec.id
            if nick:
                nick_counts[nick] = nick_counts.get(nick, 0) + 1
            lines.append(record_to_gql_line(rec, store=store))
    if census_offer > len(exemplars):
        lines.insert(
            1,
            emit_truncation(
                [{"reason": "max_rows", "offered": census_offer, "kept": len(exemplars)}],
                max_rows=total_cap,
            ).rstrip(),
        )
    colliding_nicks = {n for n, c in nick_counts.items() if c > 1}
    text = "\n".join(lines) + "\n"
    if colliding_nicks:
        hits = [r for r in exemplars if r.id in colliding_nicks]
        text += emit_cue_conflict(hits, cardinality=len(hits), store=store)
    return exemplars, text


PIN_MAP_DIRECTIONS = ("out", "in", "both")


def check_max_rows(max_rows: int) -> None:
    """Refuse a pin_map caller's ``max_rows`` outside 1..500 (MN-REQ-04.3, 04.16).

    Never clamps. ``query pin-map`` calls it before any mode is chosen.
    """
    if max_rows <= 0:
        raise MemNetError("limit_out_of_range", "max_rows must be >= 1")
    if max_rows > MAX_QUERY_MAX_ROWS:
        raise MemNetError(
            "limit_out_of_range", f"max_rows {max_rows} must be 1..{MAX_QUERY_MAX_ROWS}"
        )


def resolve_direction(direction: str | None) -> str:
    """The walk direction for ``dir`` (default ``both``); refuse anything else.

    Refusal: ``invalid_direction`` (the code the removed typed walk used).
    """
    if direction is None:
        return "both"
    if direction not in PIN_MAP_DIRECTIONS:
        raise MemNetError(
            "invalid_direction",
            f"pin_map dir {direction!r} must be out, in or both",
        )
    return direction


def resolve_relation_filter(session_store, relations: list[str] | None) -> frozenset[str] | None:
    """Standard names of the ``relations`` filter, or None when not asked.

    Each name is checked and folded as on a write (``invalid_relation`` for a
    bad shape). A name that is neither in the session's relation set nor on any
    stored edge is refused ``unknown_relation``, so a typo is not read as an
    empty neighbourhood. A known type with no edges is allowed (empty result).
    """
    if not relations:
        return None
    from memnet.config import normalize_relation

    known = set(getattr(session_store, "relations", None) or ())
    store = session_store.store
    out: set[str] = set()
    for raw in relations:
        rel = normalize_relation(str(raw).strip())
        if rel not in known and not store.relation_present(rel):
            raise MemNetError(
                "unknown_relation",
                f"{rel}: no edge of this type, and not in the session's relations",
            )
        out.add(rel)
    return frozenset(out)


def parse_find_locators(raw: list[str] | None) -> list[tuple[str, str]]:
    """Parse ``KEY=VAL`` locator cues."""
    out: list[tuple[str, str]] = []
    for item in raw or []:
        if "=" not in item:
            raise MemNetError("bad_locator", f"locator must be KEY=VAL, got {item!r}")
        key, val = item.split("=", 1)
        key = key.strip()
        if not key:
            raise MemNetError("bad_locator", f"locator must be KEY=VAL, got {item!r}")
        out.append((key, val))
    return out


@dataclass
class FindResult:
    seeds: list[Record]
    total: int

    @property
    def conflict(self) -> bool:
        return self.total > 1


def emit_cue_conflict(seeds: list[Record], *, cardinality: int, store=None) -> str:
    """Shaped emit mark for MATCH_L |Q|>1 (or leftover nickname multi-hit). Not a command."""
    resolve = store.resolve_one if store is not None and hasattr(store, "resolve_one") else None
    ordered = ranked(seeds, resolve=resolve)
    lines = [f"## CueConflict |Q|={cardinality}"]
    for rec in ordered:
        lines.append(record_to_gql_line(rec, store=store))
    return "\n".join(lines) + ("\n" if lines else "")


def emit_cue_miss_peak_banners(cardinality: int) -> str:
    """Honesty banners for a codebook miss that last-resorts Peak_L. Not CueConflict."""
    return f"## CueMiss MATCH_L=0\n## Peak_L |Q|={cardinality}\n"


def emit_cue_miss_peak(peaks: list[Record], *, cardinality: int, store=None) -> str:
    """List Peak_L seeds after a MATCH_L miss. SHALL NOT use CueConflict."""
    resolve = store.resolve_one if store is not None and hasattr(store, "resolve_one") else None
    ordered = ranked(peaks, resolve=resolve)
    lines = [emit_cue_miss_peak_banners(cardinality).rstrip()]
    for rec in ordered:
        lines.append(record_to_gql_line(rec, store=store))
    return "\n".join(lines) + "\n"


def bounded_match_find(
    store,
    *,
    kind: str | None,
    locators: list[tuple[str, str]],
    keyword: str | None,
    limit: int,
    offset: int = 0,
) -> FindResult:
    """Seed-only codebook match (BoundedMatchFind): the pin-map cue list. Hard LIMIT.

    pin_map seeds from it (MATCH_L); |Q| > 1 is the CueConflict list. ``offset``
    skips that many ranked hits (paging); ``total`` stays all hits.
    """
    if limit < 1:
        raise MemNetError("limit_out_of_range", "pin-map cue limit must be >= 1")
    kind_u = kind.upper() if kind else None
    id_val = next((val for key, val in locators if key == "id"), "")
    by_hid = getattr(store, "_by_hid", None)
    indexed: list[Record] | None = None
    if not id_val and kind_u and hasattr(store, "match_value"):
        # Declared locator index (#444): O(hits) for a locator on an indexed key.
        for key, val in locators:
            indexed = store.match_value(kind_u, key, val)
            if indexed is not None:
                break
    if id_val and hasattr(store, "match_nickname"):
        # Nickname index: O(hits), no list_records walk.
        rows = store.match_nickname(id_val)
    elif indexed is not None:
        rows = indexed
    elif by_hid is not None and hasattr(store, "_by_tag"):
        if kind_u:
            rows = [by_hid[i] for i in store._by_tag.get(kind_u, ()) if i in by_hid]
        else:
            rows = list(by_hid.values())
    else:
        rows = None
    needle = (keyword or "").strip().lower()

    def _loc_ok(rec: Record) -> bool:
        for key, val in locators:
            if str(rec.fields.get(key, "")) != val:
                return False
        return True

    def _kw_ok(rec: Record) -> bool:
        if not needle:
            return True
        return any(needle in str(v).lower() for v in rec.fields.values())

    if rows is None:
        if kind_u:
            rows = store.list_records(kind_u, active_only=True)
        else:
            rows = [r for r in store.list_records(active_only=True) if r.tag != "EDG"]
    elif kind_u:
        rows = [r for r in rows if r.tag == kind_u and not r.is_recyclable()]
    else:
        rows = [r for r in rows if r.tag != "EDG" and not r.is_recyclable()]
    # Filter first, then rank only the hits.
    hits = [r for r in rows if _loc_ok(r) and _kw_ok(r)]
    hits = ranked(hits, resolve=getattr(store, "resolve_one", None))
    return FindResult(seeds=hits[offset : offset + limit], total=len(hits))


# SysML-facing alias
PinMapShapedRead = PinMapComposer
BoundedMatchFind = bounded_match_find
SessionOutline = compose_session_outline
