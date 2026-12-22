---
name: memnet-multitask
description: >-
  Enforceable MemNet doctrine for Cursor Multitask Mode and Task sub-agents:
  one shared session SSOT, TCP or streamable-http transport, parent/worker
  MUST/MUSTNOT, MN-REQ-12 usage, system-dev two-store pattern for modelbasedPrj-* / SysMLEdgePrj-*.
  Triggers: Multitask Mode, multitask, multi-agent, Task sub-agent, background
  worker, parent coordinator, delegate worker, shared session, memnet multitask,
  system-dev multitask, modelbasedPrj-* multitask, SysMLEdgePrj-*, MN-REQ-12, parallel workers,
  TSK_* settle, TCP serve, streamable-http MCP.
metadata:
  pattern: pipeline
  version: "2.3"
  domain: memnet
  product: memnet-llm==0.22.8
---

# MemNet + Multitask Mode

This checkout **vendors** the Multitask skill. Pair with [mcp-memnet](../mcp-memnet/SKILL.md) (tools) and [memnet-format](../memnet-format/SKILL.md) (GQL wire / shaped pin_map).

**Product ops SSOT (MemNet repo, developers):** `docs/operations/multi-agent-sessions.md`.
**System-repo adoption (applications):** MemNet `docs/application-notes/system/llm-system-dev-multitask.md`.
**Product shape / 0.8 teach:** MemNet `docs/SHAPE.md`. **Version map:** MemNet `docs/ROADMAP.md` (**1.0** = 0.5–0.8 claimed).
**Docs index:** MemNet `docs/README.md`. Chat is **never** mission SSOT.

## When to load

| Signal | Action |
|--------|--------|
| Multitask Mode on | Follow this skill + MemNet `docs/operations/multi-agent-sessions.md` |
| Spawning Task / background workers | Parent checklist below; pass session id in every worker prompt |
| `modelbasedPrj-*` system repo + Multitask | Also read MemNet `docs/application-notes/system/llm-system-dev-multitask.md`. Prefix is **repo-based**: git `sysml-models/` is model SSOT. **MUST NOT** use SysMLEdge as model SSOT |
| `SysMLEdgePrj-*` system repo + Multitask | Also read that note. **SysMLEdge-based** when bound (`working_ssot=graph`): desk is working model SSOT; MemNet is campaign working memory |
| Single-agent goldfish loop | [memnet-use](../memnet-use/SKILL.md) — default in-process MCP |

## Transport (shared store)

| Transport | Multitask |
|-----------|-----------|
| **MCP in-process** (default) | **MUST NOT** -- isolated graph per process |
| **CLI + `memnet serve`** (TCP `:18765`) | **MUST** when workers share one session id |
| **MCP streamable-http** (`:18766/mcp`) | Same as TCP when all agents hit the **same** HTTP process **bridged to that serve** |

Set `MEMNET_MCP_TRANSPORT=tcp` on the shared HTTP MCP (or use TCP CLI). Probe with `serve_status` before delegating if uncertain. Detail: [mcp-memnet](../mcp-memnet/SKILL.md).

## Parent coordinator

### MUST

- `session_open` / `session_load` **one** mission `session` id; pass it in every worker prompt.
- Mint and own **`TSK_*`** / **`USR_*`**: `status=active` -> `status=settled`; optional `led_to_success` edges. Prefer **one live `TSK`** (0.5 V5).
- Self-contained worker prompts: session id, cue locators (`kind` / `goal=` / `path=` / `qname=`), write scope (subgraph or relation types), return shape. leftover nickname `id` is leftover.
- Serialise writers whose neighbourhoods overlap (neighbourhood reserves were removed in 1.0, #375).
- **End the turn** after background spawn -- no poll, no await.
- Next coordinator turn: **`pin_map` first** (cue; `pin_map(..., depth=0)` for seeds if ego lost); act from refreshed slice -- do not redo worker investigation from chat.
- Prefer **one worker** per coherent workstream; parallel only when the **parent shell is already clear** and interiors are **disjoint** — [memnet-nested-sessions](../memnet-nested-sessions/SKILL.md).

### MUST NOT

- Treat chat, tool transcripts, or sub-agent prose as durable mission state.
- Settle `TSK_*` / `USR_*` from worker chat -- only from shared-session pin-map facts.
- Use in-process MCP for a shared mission.
- Run parallel writers on the **same** anchor slice.

## Worker agent

### MUST

- Use the parent's **session id**; **`pin_map`** with a real cue when a turn needs memory (or `pin_map(..., depth=0)` for the seeds first).
- Cue locators from the pin map -- **MUST NOT** invent a store key. leftover nickname `id` is leftover.
- Mutate only under the **assigned subgraph** (anchors + relations in the prompt).
- Return a concise result; durable facts live in MemNet rows.

### MUST NOT

- Open a different session unless explicitly assigned.
- Use in-process MCP when the parent uses shared TCP/HTTP.
- Settle parent-owned `TSK_*` / `USR_*` unless delegated.

## MN-REQ-12 usage (MemNet product repo)

When working **in** the MemNet engine repository:

| Step | Path |
|------|------|
| Requirements group | `sysml-models/models/requirements.sysml` -- **MN-REQ-12** leaves 12.1-12.13 |
| Verify package | `sysml-models/models/verify.sysml` -- **MN-VER-12-G00** + **S01…S14** |
| Worked scenario | `docs/case-studies/multitask-case-study.md` |

In downstream **`modelbasedPrj-*`** / **`SysMLEdgePrj-*`** repos: adopt via doc pointer or thin local mirror -- **do not** import `MemNetRequirements` into the product load tree unless the project owns a merged model. Detail: MemNet `docs/application-notes/system/llm-system-dev-multitask.md` section 6.

## System-dev working memory vs model host (`modelbasedPrj-*` / `SysMLEdgePrj-*`)

| Store | SSOT for |
|-------|----------|
| **MemNet session** (TCP/HTTP) | Shared working memory: `TSK_*`, `USR_*`, scoped `MOD_*` / `SYM_*`, `CLM_*` / `DEC_*`. **Not** the model graph. |
| **Model host** | **`modelbasedPrj-*`:** git `sysml-models/` (**MUST NOT** use SysMLEdge as model SSOT). **This engine:** the desk `memnet` is the truth; `sysml-models/` is its export only. **`SysMLEdgePrj-*`** and bound: SysMLEdge graph (`ask` / product `pin_map` / `propose`). git is backup after human Save. |
| **Source tree** | Code and artefacts on disk |

Two `pin_map` tools MUST NOT substitute. This MemNet engine repo is **desk-based** with a desk export in `sysml-models/` (`mustNotInventUploadBind`). **MUST NOT** copy a SysMLEdge host onto a `modelbasedPrj-*` tree. Recommended order when both model and code change: **SysML worker first**, then **code worker**. Full pattern: MemNet `docs/application-notes/system/llm-system-dev-multitask.md`.

MemNet keeps no SysML reader (#377): a SysML tool maps its model to nodes and edges itself, opens a session with its own map and writes with **`mutate`**. Export: **`export_pin_map`**.

## Shipped vs still design

| Capability | Status |
|------------|--------|
| Neighbourhood RSV | **Removed in 1.0** (#375) |
| Path-B ingest / catalog Snap | **Removed in 1.0** (#375, #377) |
| CapsPolicy ACL | **Shipped opt-in** (`session_acl_enable`) |
| AgensGraph cabinet | **Removed** (0.7 client had no runtime caller); `session_save` is the durable copy |
| Neo4j | **Retired** (#187). `MEMNET_NEO4J_*` ignored |
| HostSearch locators | Host's own search; locators via mutate (0.17 hook code removed; no `rag_query`) |
| Peak_L | Extra **0.18** (last-resort; not default goldfish) |
| Pin-map export | Extra **0.19** |
| Session ACL modes / `session_token` | **Design** — `docs/extras/memnet-security-multi-agent.md` |
| N-server | **Research** #47 |
| Overlapping writes | Last-write-wins; serialise them |

## Anti-patterns

| Anti-pattern | Why it fails |
|--------------|--------------|
| Chat as SSOT for ids / mission state | Parent and workers diverge |
| In-process MCP under Multitask | Each process gets its own graph |
| Parent polls or re-runs worker work | Token waste; violates turn boundary |
| Worker mints duplicate `TSK_*` | Parent owns task lifecycle |
| Teaching full ACL modes / `rag_query` as available | Full ACL modes still design; HostSearch is locators only (**0.17**) |
| Parallel mutate on overlapping anchors | Last-write-wins |

## Related (this vendor)

| Skill | Role |
|-------|------|
| [memnet-use](../memnet-use/SKILL.md) | Goldfish hub (single agent) |
| [mcp-memnet](../mcp-memnet/SKILL.md) | MCP tools, transport, session lifecycle |
| [memnet-format](../memnet-format/SKILL.md) | MemNet GQL wire / shaped pin_map |
| [memnet-nested-sessions](../memnet-nested-sessions/SKILL.md) | Look loop / nested `session=` |
| [sysml-memnet-documentation](../sysml-memnet-documentation/SKILL.md) | SysML relatives (pair when SysML + Multitask) |

Unsync waves / Bind atoms / checkpoint kinds (cite, do not fork this skill): MemNet `docs/application-notes/system/llm-unsync-checkpoint-pipeline.md`.
