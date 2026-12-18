# Honesty `c` wire audit (0.19.10)

**Date:** 2026-09-12. **Package:** Hatch **0.19.10** (same-method cut on **0.19**). Last published PyPI wheel remains **`memnet-llm==0.19.6`** until upload. Numbered extras **0.10–0.19** unchanged. No usage-method `b`. No claim `a`. No 0.20. No 1.0. No `rag_query`.

This note records CueMiss / Peak_L vs CueConflict (0.19.10), Path-B SysML `connection` → CON (0.19.9; the SysML reader was removed in 1.0, #377), leftover nicknames on **all** snapshot records (0.19.8), camelCase product relation types on leftover pipe load, Truncation honesty (0.19.6), and the 0.19.5 hid / nickname audit. Chat is not SSOT. Goldfish loop stays `cue → pin_map → mutate`.

## Surfaces checked (unreleased — catalog cross-cut satisfy; removed in 1.0, #377)

| Surface | Result |
|---------|--------|
| `snap_model` per-package project | Cross-package `satisfy` is no longer a silent drop. Engine resolves dest against the Snap union (qname, then unique `::` leaf / name). |
| Catalog | Locator stubs `session=` + `qname=` / `requirementId=` (`grain=cross_cut`) and `:satisfies` when unique ends ≤ goldfish \(M\). Else package-pair `:satisfies` only. |
| Interiors | MUST NOT grow a dangling dest node. In-package `satisfies` stays in that interior. |
| CLI / MCP `snap model` | `@WRN: cross_cut\|satisfies N` when any cut resolved. `@WRN: cross_cut_miss\|satisfies N` when a target is absent. |
| Map | `schema.sysml.example.txt` SCHEMA REQ / PRT gain `session` `grain` (catalog locators). Interiors leave those columns empty. |
| Out of scope | Join-across-sessions protocol. Absorb of a whole \(S\). N-server (#47). `allocate` (ingest has no allocate walker). |

Regression: `tests/test_catalog_snap.py` (`test_cross_cut_satisfy_is_catalog_locator_not_interior_dangle`) (removed in 1.0, #377).

## Surfaces checked (0.19.10 CueMiss / Peak_L + snapshot locator warn)

| Surface | Result |
|---------|--------|
| `PinMapComposer` MATCH_L `total>1` | Still `## CueConflict \|Q\|=N`. Not Peak_L. leftover nickname multi-hit unchanged. |
| `PinMapComposer` codebook miss (kind / locator / keyword; MATCH empty) | `## CueMiss MATCH_L=0` + `## Peak_L \|Q\|=N`. **MUST NOT** emit CueConflict. `npeak>1` lists Peak_L seeds (no ShapeWalk). `npeak=1` prefixes banners then ShapeWalk. `npeak=0` banners only. |
| CLI `query pin-map` / MCP `pin_map` | Same composer text. |
| `query find` / MCP `find` (removed in 1.0, #376; now `pin-map --depth 0`) | Still seed-only; codebook miss stays empty skip (no Peak_L). CueConflict only when `total>1`. |
| `export_pin_map` `conflict=` | Still true only when body contains `## CueConflict`. Peak_L miss is not `conflict=1`. |
| `write_snapshot` / `session_save` | **0.19.10:** `@WRN: snapshot_schema_drop` when RAM locator keys (`qname`, `path`, `requirementId`, `skill_id`) are absent from SCHEMA columns; extras vanished. **Later honesty `c` (MN-REQ-01.9):** extras persist by widening the snapshot SCHEMA; live SCHEMA unchanged; `snapshot_schema_drop` remains only for fixed-tag extras that cannot persist. |

Regression: `tests/test_peak_l.py` (`test_two_peaks_cue_miss_not_cue_conflict`); `tests/test_bounded_match_find.py` / `tests/test_honesty_c_wire.py` CueConflict; `tests/test_snapshot.py` (`test_session_save_qname_not_in_schema_persists`).

**H2 hypothesis:** warn on `write_snapshot` is enough. Foam bind used a narrow SCHEMA without `PRT.qname`; save dropped RAM `qname`; keep-id reload then missed `qname=` and Peak_L looked like CueConflict. Fix the lie on emit + warn on save. Do not silently widen SCHEMA. Nest SysML still says “two peaks → CueConflict” until a later nest pass — engine wire is Peak_L.

## Cut in 0.19.10

CueConflict sold a codebook miss as multi-match. Honesty: two marks. CueConflict stays MATCH_L multi-seed. Peak_L last-resort stays one Recall operator, never default goldfish.

## Surfaces checked (0.19.9 Path-B SysML CON; removed in 1.0, #377)

| Surface | Result |
|---------|--------|
| `PinMapIngest_Sysml` `_KIND_FOR_KW` | `connection def` / `connection` / `link def` / `link` → CON. Not PRT. |
| `_DEF_HEAD` | Named bare `connection` / `link` usages project. Anonymous `#derivation connection {` still skipped (no name). |
| CON props | `kind` = `connectionDef` / `connectionUsage` / `linkUsage`. `sysml_kind` stays `connection_def` / `connection`. |
| Cheap rels | `typedBy` (usage → def), `hasPort` (def end → POR), `connects` (`::>` / `connect … to`). Nest `contains` / `satisfies` unchanged. |
| Map | `schema.sysml.example.txt` SCHEMA CON. Canonical kind was already CON. |
| `pin_map` | Cue `kind=CON` + `name` / `qname`. Loop still `cue → pin_map → mutate`. |

Regression: `tests/test_pin_map_ingest.py` (`test_project_sysml_connection_def_is_con`, `test_ingest_sysml_connection_rels`, `test_ingest_connections_sysml_con_count`) (removed in 1.0, #377).

**Precedent (CON as node).** Schummer & Hyba (2022) map each SysML connector to a labelled-property-graph **`:HYPERNODE`** — a connector *node*, not a bare binary edge — because an LPG edge joins exactly two vertices (Florian Schummer & Maximillian Hyba, *An Approach for System Analysis with MBSE and Graph Data Engineering*, [arXiv:2201.06363](https://arxiv.org/abs/2201.06363); HTML [v1](https://arxiv.org/html/2201.06363v1); *Data-Centric Engineering*). MemNet Path-B is the same schema class: `connection def` / `connection` / `link` project as node kind **CON** (`connectionDef` / `connectionUsage` / `linkUsage`); ends are edges (`connects`, `hasPort`, `typedBy`). CON is not a mission `TSK`.

## Surfaces checked (0.19.8 snapshot leftover nick + `:inFile`)

| Surface | Result |
|---------|--------|
| `snapshot_text` / `session_save` | Every `# memnet-snapshot-v1` record has leftover nickname length 1–64. Empty GraphElement `id` mints `sn_<kind>_<digest>` from hid. EDG `src`/`dist` hid rewritten to that nick. SHALL NOT mint `TSK_model_*`. |
| `parse_line` / `session_load` | Empty first field mints the same leftover nick class. Old foam empty-id lines no longer `invalid_id`. |
| Relation pattern | Write paths accept `^[A-Za-z][A-Za-z0-9_]*$` (one constant, `memnet.config`) and fold the name to one lowerCamel standard (`inFile`, `declaredIn`, `typedBy`, `memberOf`, `hasFact`). Snapshots store and verify only `^[a-z][a-zA-Z0-9_]*$`. Seed includes product verbs. |
| `pin_map` | Still kind + locators. Nickname off shaped read (0.19.4). Hid off emit (0.19.5). |

Regression: `tests/test_snapshot.py` (`test_mission_empty_nick_infile_save_load`). Catalog PKG mint (0.19.7) was `tests/test_catalog_snap.py` (removed in 1.0, #377).

## Surfaces checked (0.19.7 catalog leftover nick; removed in 1.0, #377)

| Surface | Result |
|---------|--------|
| `snap_model` `_commit_catalog` | Catalog PKG CREATE carries leftover `id: 'pkg_…'` (slug from `qname` / `kind_band`, hash if over 64). Not GraphElement identity. |
| Snapshot `# memnet-snapshot-v1` | `@PKG:` first field length 1–64. `session_save` → `session_load` parses. |
| `pin_map` on catalog | Still kind + `qname` / locators. Nickname off shaped read (0.19.4). |
| Catalog vs mission | SHALL NOT mint `TSK_model_*`. Interiors unchanged (Path-B CREATE still locator-only). |

Regression: `tests/test_catalog_snap.py` (`test_catalog_session_save_load_roundtrip`) (removed in 1.0, #377).

## Surfaces checked (0.19.6 Truncation)

| Surface | Result |
|---------|--------|
| `PinMapComposer` / CLI `query pin-map` | When ShapeWalk clips (`max_rows` \(M\), hop \(k\) vs `max_depth`, fan-out, `view=shell`), emit `## Truncation truncated=true M=… omitted=… reason=…`. When the offer fits, the mark is absent. Caps stay hard. |
| Outline (empty \(q\)) | Same mark when \(M\) clips the census (per-kind `LIMIT=` stays on `## outline`). |
| `export_pin_map` | Body is composer text; header MAY add `truncated=1`. |
| MCP `pin_map` JSON envelope | `stdout` is CLI pin-map (Truncation in `stdout`, CueConflict family). Not a second JSON dialect. |
| `SHAPE_DROP_KEYS` / hid | Unchanged from 0.19.5. Truncation lines carry no hid. |

Regression: `tests/test_pin_map_truncation.py`. Hid regression remains `tests/test_honesty_c_wire.py`.

## Surfaces checked (0.19.5 hid)

| Surface | Result |
|---------|--------|
| `PinMapComposer` / CLI `query pin-map` | Nickname `id` already off (0.19.4). Store-identity keys now dropped by `SHAPE_DROP_KEYS` even if present in `Record.fields`. |
| Outline, CueConflict, `query find` / MCP `find` (removed in 1.0, #376) | Same composer / `emit_gql` / `record_to_gql_line` path. PASS after drop. |
| `export_pin_map` / CLI `export pin-map` / MCP `export_pin_map` | Body is composer text. PASS. |
| MCP `pin_map` JSON envelope | `stdout` is CLI pin-map. PASS (regression in `tests/test_honesty_c_wire.py`). |
| Mutate / GQL ack | `emit_item(..., as_mutate=True)` may echo nickname `id` the agent wrote. Hid / `_elN` / `_memnet_hid` / `elementId` stripped via `_emit_props`. |
| jsonl (`MemStore.to_jsonl_rows`) | `Record.hid` already `exclude=True`. Field copies of `SHAPE_DROP_KEYS` now popped. |
| Rank / offer order | `RANK_EXCLUDE_KEYS` = `{id, src, dist}` ∪ `SHAPE_DROP_KEYS`. Seed-first in `view=shell` still prefers the cued element, not peer hid. |
| RSV product errors | Were leaking hid (`id {_elN} already held…`). Then `anchor=` + `llm_id` only. RSV removed in 1.0 (#375). |
| Cabinet `_memnet_hid` MERGE | Gone: the durable cabinet client (`memnet.durable`) and its adapter Cypher are removed. |

## Allowed leftovers (not this cut)

- Cue / find / `match_nickname` **lookup** by nickname the agent already holds.
- leftover CLI `query walk` `@WALK:` hops still use endpoint **hids** (leftover hop debug, not goldfish). leftover `read list` pipe `@TAG` may show nickname `id` as the first field.
- leftover `add` façade (`update` removed, #369); leftover `--anchor`.
- Snapshot files (`# memnet-snapshot-v1`) are operator save/load, not `pin_map`.
- leftover `query context`, `query path` and `query neighbors` were removed in 1.0 (#375).

## Cut in 0.19.9

Teach (`sysml-gql`, `sysml-memnet-patterns`) already said SysML connection is `:CON`. Path-B ingest mapped `connection def` to PRT and skipped named `connection` usages, so Foam connection defs and deploy usages were CON=0. Honesty: project CON with the closed `kind` enum; emit cheap end rels when names exist; do not change the goldfish loop.

## Cut in 0.19.8

Mission `CREATE (:TSK {goal})` (and PRT/SYM/MOD/…) still had empty leftover `id` on snapshot emit after 0.19.7 catalog PKG mint. Load failed `invalid_id`. Hand-mint then failed `invalid_relation` on `:inFile` (camelCase vs lowercase-only pattern). Honesty: mint leftover nicks on **all** snapshot records (and on empty-id parse); allow product camelCase relation types on leftover pipe; do not teach identity-by-id; do not change the goldfish loop.

## Cut in 0.19.7

Catalog Snap wrote PKG without a leftover nickname (`CREATE (:PKG {qname, session, …})`). Snapshot emit is leftover `@TAG` with required id length 1–64, so empty id (`@PKG: ||qname|…`) failed `session_load` (`invalid_id`). Honesty: mint leftover nicknames on catalog emit; do not teach identity-by-id; do not change the goldfish loop.

## Cut in 0.19.6

Silent `context_pack[:max_rows]` was the same class of lie as silentPickOneRoot. Honesty: keep hard caps; highlight clip on the shaped emit (`emit_truncation`, CueConflict spelling). Agents cut a nested session rather than treating a clipped map as Shape.

## Cut in 0.19.5

`#148` documented `DROP_KEYS={id,hid}` but `wire.py` had no strip and `_emit_props` would print `hid` / `_memnet_hid` / `elementId` if those keys sat on `Record.fields` (cabinet leftover / poison). SSOT is now `memnet.models.SHAPE_DROP_KEYS`, applied on GQL emit and jsonl. Nickname `id` stays off **shaped read** only (`include_nickname=False`).
