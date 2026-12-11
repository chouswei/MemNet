# System development with Multitask — A MemNet application note

> **Dialect:** GQL only — [`docs/grammar/gql-wire-profile.md`](../../grammar/gql-wire-profile.md). Product shape: [`docs/SHAPE.md`](../../SHAPE.md). Shared contract: [`docs/application-notes/README.md`](../README.md). Do **not** teach Layer / Tier A. Wire shapes: [`examples/inverting-amplifier-gql-case-study.md`](../examples/inverting-amplifier-gql-case-study.md).

**Class:** downstream system repos (`modelbasedPrj-*`; `SysMLEdgePrj-*` when a SysMLEdge desk overlay is present).
**Use when:** Cursor Multitask Mode (or Task sub-agents) runs multi-step system, software or SysML work. MemNet stays **shared working memory for agents** (mission `TSK_*`, locators, campaign `pin_map`). It is **not** the structural model graph.

**Model host is set by prefix.** `modelbasedPrj-*` is **repo-based**: git `sysml-models/` is the SSOT and agents **MUST NOT** use SysMLEdge as model SSOT. `SysMLEdgePrj-*` is **SysMLEdge-based** when bound: the SSOT graph is hosted by SysMLEdge.

Read next:

- [`docs/operations/multi-agent-sessions.md`](../../operations/multi-agent-sessions.md) — enforceable Multitask doctrine (RSV and Path-B ingest are shipped)
- [`sysml-models/outputs/multitask-case-study.md`](../../../sysml-models/outputs/multitask-case-study.md) — product SysML walk-through (MN-REQ-12)
- [`llm-sysml-v2-modeling.md`](llm-sysml-v2-modeling.md) — SysML loop; parallel interiors need TCP / IPC / HTTP
- [`llm-software-development.md`](llm-software-development.md) — single-agent coding memory
- [`llm-unsync-checkpoint-pipeline.md`](llm-unsync-checkpoint-pipeline.md) — unsync waves, Bind atoms, checkpoint kinds
- Skill: `.cursor/skills/memnet-multitask/`. Index: [`docs/README.md`](../../README.md)

In a system project, adopt MN-REQ-12 through a short local requirement mirror or a doc link. Do **not** import `MemNetRequirements` from the MemNet repo into that project's SysML load tree.

## 1. Working memory vs model SSOT

Chat is never mission SSOT (MN-REQ-12.1; extends MN-REQ-10.1). Two MCP namespaces have two `pin_map` tools: MUST NOT substitute one for the other.

| Store | Role | SSOT for |
|-------|------|----------|
| **MemNet session** (shared TCP / IPC / HTTP) | Campaign: `TSK_*`, `USR_*`, scoped `MOD_*` / `SYM_*`, `CLM_*` / `DEC_*` | Mission ids, paths, task status, agent-verified locators. **Not** the model graph |
| **Model host** | Structural model (requirements, deploy, behaviour, satisfy/allocate) | **`modelbasedPrj-*` / this engine:** git `sysml-models/`. **`SysMLEdgePrj-*`** and bound (`working_ssot=graph` for this `projectId`): the SysMLEdge graph. Git `sysml-models/` is a backup after human Save while bound |
| **Source tree** (`parts/`, firmware, docs) | Git history | Code and artefacts on disk |

| Host | Who has it | Model read / write | MemNet |
|------|------------|--------------------|--------|
| **repo-based** | `modelbasedPrj-*`; this engine checkout | Edit git `.sysml`. **MUST NOT** use SysMLEdge as model SSOT. MemNet Snap / relatives are a cache | Campaign `pin_map` / `mutate` |
| **SysMLEdge-based** | `SysMLEdgePrj-*` with the product face **and** `rev_status` showing this `projectId` with `working_ssot=graph` | Read `rev_status` / `ask` / `gql` / product `pin_map`. Write `propose`. Desk Save is **human**; do not wait for it. Operator README on that overlay states SysMLEdge-based | Campaign `pin_map` only; **not** model SSOT |

Rules for the SysMLEdge face (`user-sysmledge`; its own `pin_map`; many `projectId`s; human-gated `openProject`):

- MUST NOT invent a `projectId`.
- MUST NOT skip the face because the graph lags the files.
- MUST NOT substitute SysMLEdge `pin_map` for MemNet `pin_map`, or the reverse.
- MUST NOT invent an upload or bind that this engine overlay forbids (`mustNotInventUploadBind`).
- MUST NOT copy a SysMLEdge host onto a `modelbasedPrj-*` tree.

## 2. Transport (required under Multitask)

Parent and every worker MUST bind to the **same** GraphStore (MN-REQ-12.2). Default in-process MCP gives each process its own graph: MUST NOT use it for shared missions.

| Transport | How |
|-----------|-----|
| TCP serve | `MEMNET_MCP_TRANSPORT=tcp`, `:18765` |
| IPC (same host; preferred over TCP when listening) | `memnet serve --ipc` with `MEMNET_IPC_SOCKET` |
| streamable-http | `:18766/mcp`. Every agent uses the same URL. Do not mix HTTP and TCP stores |

Run `serve_status` before delegating if the transport is uncertain.

| Pattern | When |
|---------|------|
| **One mission session id** | Default: the parent passes `session` in every worker prompt |
| **Separate session ids** | Independent missions only. At settle the parent may `import_slice` a member slice (prefer import over session merge) |

## 3. Parent coordinator

MUST:

- `session_open` / `session_load` **one** mission id before spawning; pass it in worker prompts.
- Mint and own `TSK_*` / `USR_*`: `status=active` → `status=settled`; optional `led_to_success` edges.
- Give each worker a self-contained prompt with its **write scope** (anchor ids + allowed relation types).
- **End the turn** after a background spawn: no poll, no await (MN-REQ-12.6).
- Next turn: `pin_map` first. Act on a refreshed slice that holds the load-bearing kinds. Do not redo worker investigation from chat.
- Prefer **one worker** per coherent workstream. Run parallel workers only on **disjoint** anchors or **separate** sessions (MN-REQ-12.5).

MUST NOT:

- Settle a parent `TSK_*` from worker chat; only from shared-session `pin_map` facts.
- Assume full session ACL modes (`private` / `shared` / `open` + `session_token`) or pin-map export round-trip (MN-REQ-12.7; MN-VER-12-S09). RSV and Path-B ingest are shipped.

## 4. Worker agent

MUST:

- Use the parent's session id. Call `pin_map` with a real cue when a turn needs memory.
- Copy assigned ids from the `pin_map` slice. MUST NOT invent ids the parent already minted.
- Mutate only inside the assigned subgraph (anchors + relations in the prompt).
- Return a concise result; keep durable facts in MemNet rows.

MUST NOT:

- Open a different session unless assigned.
- Settle parent-owned `TSK_*` / `USR_*` unless delegated.
- Use in-process MCP when the parent uses shared TCP / IPC / HTTP.

**Truncation (parent and worker).** Keep load-bearing kinds (`FND`, checklist, fundamentals) in the slice: filter out noise, tighten the cue, or raise `max_rows`. Engine caps are hard rejects; do not soften them. If the emit carries a truncation mark, treat the Shape as incomplete and never claim a complete extract ([`README.md`](../README.md) contract).

## 5. Serial SysML then code (recommended)

When work touches both the model host and implementation files:

| Order | Worker | Scope | Why |
|-------|--------|-------|-----|
| **1** | SysML worker | Model `qname=` / `REQ_*` / `SYM_*`. repo-based: `MOD_*` under `sysml-models/`. SysMLEdge-based: product `pin_map` / `ask`, then `propose` | Structure lands in the model host first |
| **2** | Code worker | `parts/`, tests, firmware | Follows the model; disjoint `MOD_*` anchors |

Use one worker if the mission is small and files do not overlap.

MUST NOT run two workers on the **same** anchor slice without serialising or holding an **RSV** lease (without either, last write wins).

When the SysML parent shell is already clear (children named, `session=` assigned), sibling interiors are disjoint: one `TSK_*` per interior session; workers `pin_map` only that interior. If the parent nest is still being invented, stay serial: write the shell first. Detail: [`llm-sysml-v2-modeling.md`](llm-sysml-v2-modeling.md).

## 6. Adopting MN-REQ-12 in a system repo

The product models Multitask in `MemNetRequirements::MN_REQ_12_*` and `MemNetVerification` (MN-VER-12-G00, S01…S09). A `modelbasedPrj-*` or `SysMLEdgePrj-*` repo picks one:

| Approach | Do |
|----------|----|
| **Doc pointer** | Link `docs/operations/multi-agent-sessions.md` and this note in `AGENTS.md` / project rules |
| **Thin local mirror** | Add `SYS_REQ_MT_*` leaves to the project's own `requirements.sysml` that restate the operational SHALLs. No git submodule of MemNet SysML |
| **Verify (optional)** | Project verify cases that `verify` the local requirements and cite the MemNet case study. Do not copy the full MemNet verify package |

Do **not** add `import MemNetRequirements::*` from the MemNet repo into the system load tree unless the project owns a merged model (rare).

## 7. Path-B pin ingest

Path-B `PinMapIngest_*` domains are shipped (MN-REQ-11).

| CLI | MCP | Locators |
|-----|-----|----------|
| `memnet ingest sysml --path …` | `ingest_sysml` | `path=`, `qname=`; one path into the current session (not a model Snap) |
| `memnet snap model --root …` | `snap_model` | catalog `session=` + `qname=`; one model into a session stack |
| `memnet ingest codebase --path …` | `ingest_codebase` | `path=`, `line=`, `signature=` |
| `memnet ingest pcba --path …` | `ingest_pcba` | `refdes=`, `net=`, `pin=`, `path=` |
| `memnet ingest skills --path …` | `ingest_skills` | `skill_id=`, `phrase=` |

SysML load trees: use a **model Snap**. Never one `ingest_sysml` per file, and never a truncated `pin_map` of a fat `:contains` nest ([`llm-sysml-v2-modeling.md`](llm-sysml-v2-modeling.md)).

Write with `mutate`. Do not use `add` or `id:'NEW'`. Ingest is not export: to write a cue's `pin_map` out as GQL use `memnet export pin-map`, then re-ingest later.

| Method | When |
|--------|------|
| Path-B `ingest …` | Primary: selective artefact → pins |
| `session_open` `seed_lines` | Mission-start bootstrap without an artefact path |
| `mutate` | Incremental locators after grep/LSP confirms them |

After ingest or seed, `pin_map` again. Workers copy locators and cues from the shaped slice (labels + observable properties), never from nickname ids.

## 8. Pin taxonomy (system-dev missions)

| Prefix | Owner | Use |
|--------|-------|-----|
| `TSK_*`, `USR_*` | **Parent** | Mission task, user constraints |
| `MOD_*`, `SYM_*`, `REQ_*`, `PRT_*` | Worker, inside its scope | Files, symbols, requirements, parts |
| `DEC_*` | Worker (`mutate` `CREATE`) | Open decisions |
| `CLM_*` | Worker, only if `CLM` is declared in the session map (else `unknown_tag`: add its `SCHEMA` line) | Findings |

Edges: `owns`, `about`, `constrained_by`, `led_to_success` (parent settle), plus domain relations from the product grammar.

## 9. Failure modes

| Failure | Symptom | Do |
|---------|---------|----|
| In-process MCP under Multitask | Worker writes invisible to parent | Use TCP / IPC / HTTP; check `serve_status` |
| `serve_required` | Serve is down | Start it or report; do not retry in a loop |
| Chat as SSOT | Duplicate ids, stale paths | `pin_map` when a turn needs memory; parent reconciles from the session |
| Parent polls or re-investigates | Wasted tokens; gate violation | End the turn after spawn; next turn `pin_map` only |
| Parallel writers on one anchor | Silent clobber | Serial worker or disjoint scopes |
| Assuming full ACL modes / `session_token` | False isolation | Use CapsPolicy when enabled. RSV and Path-B ingest are shipped; full modes are not |
| SysML vs MemNet drift | Model and campaign pins disagree | Model host wins for structure (git when repo-based; bound SysMLEdge graph when SysMLEdge-based). MemNet holds locators and mission state |
| MemNet `pin_map` used as the model graph | Agent edits `.sysml` or settles structure from campaign pins while a bound desk is SSOT | Use product `pin_map` / `ask` / `propose` for the model; MemNet `pin_map` for the campaign |
| Worker settles a parent `TSK_*` | Lifecycle violation | Parent-only settle unless delegated |
| Clipped `pin_map` used as the slice | Load-bearing kinds missing; false-complete extract | §4 Truncation |

## 10. Open decisions (record each in a `DEC_*`)

- Local IPC (`memnet serve --ipc`, shipped) or TCP: choose per host.
- Add product-specific `SYS_REQ_MT_*` leaves, or doc-only adoption.
- Single worker, or SysML-then-code split, per mission class.
- Full ACL modes / `session_token` are not shipped; `WorkerWriteScope` **hard-rejects** when session ACL is enabled.

References: [`sysml-models/models/requirements.sysml`](../../../sysml-models/models/requirements.sysml), [`sysml-models/models/verify.sysml`](../../../sysml-models/models/verify.sysml), [`docs/extras/memnet-security-multi-agent.md`](../../extras/memnet-security-multi-agent.md), [`docs/extras/memnet-neighbourhood-reserve.md`](../../extras/memnet-neighbourhood-reserve.md).
