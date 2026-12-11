# LLM SysML v2 modeling

> **Dialect:** GQL only — [`docs/grammar/gql-wire-profile.md`](../../grammar/gql-wire-profile.md). Product shape: [`docs/SHAPE.md`](../../SHAPE.md). Shared contract: [`docs/application-notes/README.md`](../README.md). Do **not** teach Layer / Tier A. Map: `schema.sysml.example.txt` plus `schema.coding.example.txt`.

MemNet is **shared working memory**. The project-name prefix picks the model host:

- **`modelbasedPrj-*`** (and this engine checkout) is **repo-based**: git `sysml-models/` / `.sysml` is the structural SSOT. **MUST NOT** use SysMLEdge as model SSOT there.
- **`SysMLEdgePrj-*`** and bound is **SysMLEdge-based**: the model graph is on the bound desk and MemNet is campaign memory only. See [`llm-system-dev-multitask.md`](llm-system-dev-multitask.md).

Doctrine: [`docs/extras/memnet-session-strata.md`](../../extras/memnet-session-strata.md). Evidence: [`sysml-models/outputs/sysml-session-nest-cuts-case-study.md`](../../../sysml-models/outputs/sysml-session-nest-cuts-case-study.md).

## 1. Two laws (MN-REQ-00)

Never paste the load tree, a fat `.sysml` or a whole architecture file. Per turn, use both laws:

| # | Law | Do |
|---|-----|----|
| 1 | **Relatives of one cue** | `pin_map` the complete Shape of **this** parent: direct children, `typedBy`, incident edges. Then do **one** narrow Read at `SYM.line` (model first, then optional code or doc) |
| 2 | **Sub-unit in a separate session** | A nested part / package / requirement group that exceeds **M** (defined in §3), or already has its own session, stays in that session. The parent shell holds its **name** + `session=`. Look: `pin_map` that session. Join: `import_slice` of a neighbourhood |

Budget: one `pin_map` of one interior plus one brace Read per turn. If one `pin_map` emit exceeds about 8k tokens, tighten the cue ([`docs/grammar/math-skeleton.md`](../../grammar/math-skeleton.md)).

A clipped Shape spends the budget on the wrong rows. Copying an already-built sub-unit spends it twice.

## 2. Model host vs working memory

| Store | SSOT for | In the prompt |
|-------|----------|---------------|
| **Model host** | Nest, `satisfy`, ports, mapping | **repo-based:** one brace at `SYM.line` in `models/*.sysml`. **SysMLEdge-based** and bound: product `pin_map` / `ask` / `gql`; write with `propose` (a human Saves) |
| MemNet sessions | Relatives, locators, `TSK` / `USR` (**campaign working memory**, not the model graph) | One MemNet `pin_map`; drop it next turn |
| Source / docs tree | Implementation | One window after `SYM.path` |

Two `pin_map` tools exist (MemNet, product). MUST NOT substitute one for the other. This engine repo has no SysMLEdge product face.

Kinds. Each must be in the open map, or `mutate` fails `unknown_tag`: add `SCHEMA` lines to `map_lines` first. Both example maps define `TSK` and `USR` (same fields): concatenating them fails `@ERR: duplicate_tag`. Drop `TSK` / `USR` from the coding file, keep `CFG`, `MOD`, `SYM`, `DEC`.

| Kind | Role |
|------|------|
| `TSK` / `USR` | Campaign (mission session) |
| `PKG` / `PRT` / `POR` / `CON` / `REQ` | Projected atoms (interiors) |
| `MOD` / `SYM` | Locators into `.sysml` and code |
| `DEC` / short `TSK` | Transient (`recycle:'delete_on_settle'`) |

`:CON` is a **node** kind (`connectionDef` / `connectionUsage` / `linkUsage`); wire ends are edges (`connects`, `hasPort`, `typedBy`). Path-B honesty: [`docs/operations/honesty-c-wire-audit.md`](../../operations/honesty-c-wire-audit.md).

Relations: `:declaredIn`, `:typedBy`, `:inFile`, `:owns`, `:contains`, `:satisfies` (default vocabulary). `:about` is not: it needs `allow_new_relation=true`, else `unknown_relation`. Electrical `:CST` / `:bind` / `law`: [`llm-circuit-schematic.md`](../domains/llm-circuit-schematic.md). Write nodes with `CREATE`, never `id:'NEW'`.

## 3. Session stack (one model Snap)

- `ingest_sysml`: one path into the current session.
- **Model Snap** (`memnet snap model --root …` / MCP `snap_model`): one load tree into a catalog session plus interior sessions. Grain: package, then kind-band or nested package. Never one session per leaf. A second Snap of the same root replaces the live stack after the new one commits.
- **M** = `pin_map` `max_rows` (default 50). A subtree **fits** when `pin_map` of its parent returns all direct children with no truncation mark. Cut at a package first; recurse at a part / requirement group / nested package while a subtree still does not fit. Defs and usages are two interiors of the same Snap.

| Session | Holds |
|---------|-------|
| Catalog | `session=` + `qname=` of each cut |
| Interior | Relatives of **one** subtree that fits whole |
| Mission | `TSK` / `USR` / `SYM`; never the nest |

- One session per generate. Cross-cut `satisfy` / `allocate`: take a second look, or `import_slice` a neighbourhood.
- **Fit test, not slicer.** A subtree fits whole or you cut it into its own session. The parent shell lists **all direct** children (name + `session=` if cut away or already built). Never a clipped depth-2 walk.
- **Already built.** If a nested type already has a session, do not Snap it again. Shell = usage **name** + `:typedBy` + that `session=`. Keep configuration deltas (`subsets`, extra nested parts) on the usage pin.
- **Look loop.** Catalog → interior → child interior, one `pin_map` per generate:

```text
pin_map(catalog)   → pick session=
pin_map(interior)  → child has session=?  yes → drop this map, pin_map(child) next generate
                   → repeat until this brace fits M whole
edit .sysml of THAT cut → re-Snap THAT interior
```

- **Parallel sub-units.** Only when the parent shell is already clear in `.sysml` (children named, ports typed, `session=` assigned): the parent mints one `TSK_*` per sub-unit, passes that interior session id and ends the turn. Workers `pin_map` only their interior (TCP, IPC or streamable-http: [`llm-system-dev-multitask.md`](llm-system-dev-multitask.md)). If the parent nest is still being invented, stay serial: write the shell first. Cross-cut `satisfy` / `allocate` waits until both interiors exist. MUST NOT put two workers on the same interior, brace or overlapping `MOD_*` without an RSV lease.
- **Known ingest gaps.** `ingest_sysml` misses `interface` usages, `subsets` / `redefines`, multiplicity and attributes; named `connection` / `link` project as `CON`. Do not treat clipped output as complete. `import_slice` anchors are nickname (`id`) cues; ingested pins carry none, so an anchor by name or `qname=` ends `@ERR: empty_slice`. Join only rows that have an `id`; otherwise `pin_map` the child session.

## 4. One turn

MCP arg is `session`. In-process for a single agent; Multitask needs TCP / IPC / HTTP ([`llm-system-dev-multitask.md`](llm-system-dev-multitask.md)).

1. **Check serve.** Multitask: `serve_status`; if down, stop and report `serve_required`. Single agent: edit `.sysml` only until serve is up.
2. **Mission.** Cue `TSK_model_<short>`; `pin_map` that session. Copy `SYM.path` / `line`.
3. **Catalog.** `pin_map` the catalog on the parent `qname=` / `requirementId=`. The row carries the cut's `session=`.
4. **Relatives.** `pin_map` that one interior: parent + all direct children. If a child `session=` is the cue, drop this map and `pin_map` the child next generate. Never depth-2 a package; never stack maps.
5. **Edit the model host.** repo-based: narrow Read at `SYM.line`, write the nest in `.sysml`. SysMLEdge-based: `propose` (the desk Save is human; do not wait for it). Optional: one code or doc window at the same locator.
6. **Validate.** Run the repo's SysML check if the project names one; otherwise state "validate: none available" and continue.
7. **Re-Snap this subtree.** If it no longer fits M, cut the child. If that `qname=` already has a `session=`, reuse it. The parent keeps name + `typedBy` / `session=`, not the child's interior.
8. **Mission delta.** Sparse `mutate`: refresh `SYM.line`; optional `:about`. Do not `CREATE` the nest into the mission. Drop the prior `pin_map`. Settle transients; after heavy settlement run `housekeep prune recyclable --apply`.
9. **End.** Reply with changed paths and session ids.

### Errors

| Code / signal | Action |
|---------------|--------|
| `serve_required` | Serve is down: start it or report; do not retry in a loop |
| `no_map` | Pass `map_lines` / `map_file` to `session_open` |
| `unknown_tag` | Add the `SCHEMA` line; re-send once |
| `ingest_budget` | Snap a smaller subtree; do not raise `max_nodes` to the whole tree |
| `reserve_conflict` | Another worker holds the lease. End the turn and report |
| `session_expired` | Report to the parent; do not reopen |
| `## CueConflict`, `@ERR: cue_conflict` or a truncation mark | Treat the Shape as incomplete; tighten the cue |

## 5. Relatives per construct

The element is made on the model host. MemNet shows relatives of the parent cut. Mint a new interior only when the subtree exceeds M and the catalog has no row for that `qname=`.

| Nest | Parent cue | Relatives | Cut away when |
|------|------------|-----------|---------------|
| `part` / `part def` | parent `qname=` | usage names; def via `typedBy` + `session=` if already built | child exceeds M and has no interior |
| `requirement def` | parent `requirementId=` | direct child ids | child **group** exceeds M |
| `package` | parent `qname=` | child package + `session=` | nested package exceeds M (not per file) |
| `port` / `connection` / `action` / `item` | owning part | those direct children | owning part exceeds M (never one session per port) |
| `satisfy` / `allocate` | source interior | — | never; second look or slice |
| `view def` | owning package/part | view name | that def exceeds M; not `pin_map view=` |
| `subsets` / `redefines` | specialised usage | delta + locator to ancestor | never paste the ancestor |
| `interface` / `connect` / `flow` | owning part | interface name | nested port ends: second look |
| multiplicity `[n]` / `[n..m]` | the one usage | property | never explode n pins |

Sketch (mission holds locators only; interior cue `qname:'PkgPdu::PduController'`):

```sysml
part def PduController {
  port pwr_in : PowerIn;
  part sense : SenseAmp;
}
part def SenseAmp { port vin : AnalogIn; port vout : AnalogOut; }
```

`ingest_sysml` gives `sense` a `:contains` edge from `PduController` but no `:typedBy` (only `CON` nodes get one); the type stays in the `.sysml`, or add `:typedBy` with `mutate`. If `SenseAmp` has a session, present it. Else if this interior exceeds M, mint a session for it. The parent shell keeps the usage **name**, not `vin` / `vout`.

```cypher
CREATE (:TSK {id:'TSK_model_pdu', goal:'Model 6U CubeSat PDU', phase:'model', status:'in_progress'})
CREATE (:SYM {id:'SYM_PDUController', name:'PDUController', kind:'partDef', path:'project/pdu-controller.sysml', line:12})
```

## 6. Pitfalls

| Mistake | Fix |
|---------|-----|
| Paste the load tree or `WebShopArchitecture.sysml` | Laws 1 and 2: relatives of the part, then `SYM.line` |
| Clip `max_rows` / ingest mid-brace | Refuse; cut sessions; complete Shape |
| Kind-based sessions (`S_part`, `S_req`, `S_port`) | Cut by fit on the nest |
| One `ingest_sysml` per file as a Snap | One model Snap |
| One session per leaf / exploded `[4..5]` | One usage pin |
| Paste C1 into C2 because C2 `subsets` C1 | Delta + locator |
| Re-Snap a type that has a session | Present the existing `session=` |
| Depth-2 to a nested port | Parent shell, then re-anchor |
| `Peak_L` as the default cue | Cue `qname=` |
| `query_warm`, `rag_query`, `id:'NEW'`, `anchor=` | `pin_map` + `mutate` |
| Several `pin_map`s in one generate | Look loop: one per generate |
| Parallel workers before the parent names children | Serial until the shell is in `.sysml` |
| Two workers on the same interior | One `TSK_*` per disjoint `session=` |

## 7. Related

- [`.cursor/skills/memnet-nested-sessions/`](../../../.cursor/skills/memnet-nested-sessions/) — look loop, already-built `session=`
- [`sysml-session-nest-cuts-case-study.md`](../../../sysml-models/outputs/sysml-session-nest-cuts-case-study.md) — official examples, Turns A–I
- [`memnet-session-strata.md`](../../extras/memnet-session-strata.md)
- [`llm-system-dev-multitask.md`](llm-system-dev-multitask.md) — shared session transport
- [`llm-software-development.md`](llm-software-development.md) — coding when SysML is SSOT
- [`llm-circuit-schematic.md`](../domains/llm-circuit-schematic.md)
- [`docs/LLM-GUIDE.md`](../../LLM-GUIDE.md)
