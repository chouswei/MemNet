# MemNet — Agent Playbook (for LLMs)

**Class:** developers — MemNet engine / MCP / GQL wire / agent operating doctrine. Index: [`docs/README.md`](README.md). Product shape: [`SHAPE.md`](SHAPE.md). **Package 0.21.1** (`memnet-llm==0.21.1`). **1.0** = 0.5–0.8 claimed (unclaimed). SemVer `a.b.c`: [`ROADMAP.md`](ROADMAP.md).

**Dialect teach = GQL only** — [`grammar/gql-wire-profile.md`](grammar/gql-wire-profile.md). ADR: [`adr/ADR-001-gql-agent-wire.md`](adr/ADR-001-gql-agent-wire.md).  
**M2 shipped:** engine/MCP accept openCypher-shaped GQL and emit shaped `pin_map`. Do **not** teach Layer / Tier A / `@TAG` pipe as agent wire.

**You are a goldfish.** Your working memory is unreliable. MemNet is the mission session graph — durable state lives there, not in chat, and not in a RAG index. Host search MAY propose locators; you commit them with mutate or ingest. In-session recall is **serial**: codebook-token cue (kind / properties / keyword / `find`), then ShapeWalk `pin_map`. Do not expect `rag_query`, embeddings, or GraphRAG on `memnet-mcp`.

---

## Essentials (read this first)

### Core contract

- Everything you need for the current task lives in the MemNet graph for this session.
- You **mutate** with openCypher-shaped GQL under MemNet gates; you **read** a bounded shaped subgraph via **`pin_map`**.
- When a turn needs memory, you re-inject only the live slice via **`pin_map`** (MCP) or **`query pin-map`** (CLI).
- When a sub-task is done, **settle** it (`status` / recycle policy) so it disappears from future pin maps.
- Never rely on your own previous messages for durable ids or facts.
- Handoff between agents = **session id** (+ write scope). Re-`pin_map` from a cue. Prefer **import** for absorbing a member slice — chat is never SSOT.

### Non-negotiable rules

> **Always read from a seed set \(Q\)** — cue/`find` (RelativeSeed MATCH_L) then `pin_map(q)` (ShapeWalk from those graph elements). leftover 0.9 `pin_map(anchor=…)` / `--anchor` / copy-id is leftover engine, not TARGET law. Empty \(q\) is **session outline** (0.11). Do not dump the whole session. Do not stuff prior maps. Do not treat raw tabular `RETURN` as the goldfish read.

> **Atomise** — GQL elements: **node** (vertex), **edge** (relationship), **property**. One idea per property; wire relations as edges. No prose blobs in a property value.

### GQL wire (Write = display redefined)

**Product teach (0.8) = GQL** — primary label ≈ kind (`:TSK`, `:CST`, …); bind = `:bind` + `fromPort`/`toPort`; chart links = other rel types on bare node ids; law = node property `law`. Profile: [`grammar/gql-wire-profile.md`](grammar/gql-wire-profile.md). Case study: [`application-notes/examples/inverting-amplifier-gql-case-study.md`](application-notes/examples/inverting-amplifier-gql-case-study.md).

**Mutate sketch:**

```cypher
CREATE (t:TSK {goal:'Clear warehouse', status:'in_progress'})
MATCH (n:NPC {role:'helper'}), (t:TSK {goal:'Clear warehouse'})
CREATE (n)-[:helps {note:'labour'}]->(t)
MATCH (t:TSK {goal:'Clear warehouse'}) SET t.status = 'settled', t.recycle = 'delete_on_settle'
```

After **CueConflict** (\(|Q|>1\) on find/`pin_map`), SameThingAbsorb is a **Commit rule** (not a third operator): `MATCH (a:TSK {goal:'alpha'}), (b:TSK {goal:'beta'}) SET a += b`. Two same-name nodes stay two until that Commit. ImportAbsorb does not entity-resolve.

**Shaped `pin_map` out** (observable properties; nickname `id` stays off this emit):

```cypher
(:TSK {goal:'Clear warehouse', status:'in_progress'})
(:NPC {role:'helper', status:'active'})
(:NPC {role:'helper'})-[:helps {note:'labour'}]->(:TSK {goal:'Clear warehouse'})
```

Circuit / law-leaf sketch:

```cypher
(:CST {R:50, ports:{a:{direc:'inout', V:'@va', I:'@ia'}, b:{direc:'inout', V:'@vb', I:'@ib'}}, law:'$@va-@vb=@ia*R$,$@ia=-@ib$'})
(:CST {name:'Src'})-[:bind {fromPort:'p', toPort:'a', carries:'I'}]->(:CST {R:50})
```

- **Create:** `CREATE (:Kind {props})` — GraphElement identity; no required `id`. leftover `id:'NEW'` mint is leftover, not product.
- **Update / settle:** MATCH by labels+properties; SET/DELETE. When \(|Q|>1\), CueConflict — do not pick one root.
- **External artefact pins:** locators are properties, not a PK. **no** client `NEW`.

Formal wire: [`grammar/gql-wire-profile.md`](grammar/gql-wire-profile.md).

### Transport (default: in-process MCP)

| Mode | When | Setup |
|------|------|-------|
| **MCP in-process** | Cursor / local agents (**primary**) | Register `memnet-mcp` in `.cursor/mcp.json`; extra `[mcp]`. `pip install 'memnet-llm[mcp]'`. **No** `memnet serve` |
| **CLI + serve** | Scripts, TCP shared process | Terminal 1: `memnet serve`; Terminal 2: CLI with `MEMNET_SESSION` |
| **MCP streamable-http** | Remote shared graph | `memnet-mcp --transport streamable-http` on `:18766/mcp` |

`serve_status` probes TCP serve — optional under in-process. Do not block on serve when MCP is in-process.

### Goldfish loop (when a turn needs memory)

Interact only with **relevant slices** of the session — never dump the graph. Call `pin_map(q)` only when the turn needs something from memory, with a real cue; otherwise skip, and at most **one** per generate. **Drop** prior map rows from the prompt before the next generate — stuffing MCP JSON into a growing chat list is a fail (`stuffed_maps`). Prefer **filter-out** (drop news / tighten cue) or uncapped / high enough `max_rows` over hard truncate that drops `FND` / checklist / fundamentals. Engine \(M\) caps stay hard rejects — change cue/filter/scope. When ShapeWalk **does** hit a hard cap (`max_rows` / hop / budget) and the offer is clipped, the emit **MUST** carry an explicit truncation signal — same honesty family as **CueConflict** (visible on the wire, not silent). Treat that as an **incomplete Shape**; never claim a complete extract. Wire-flag honesty `c` MAY land in a sibling PR; the MUST holds even if the emit token follows. Commit a **sparse** Δ (`add`/`update` of what changed only). Env blobs (pytest logs, screenshots) stay in the outer harness. That writeback is not Path-B absorb.

1. **Seed relative nodes** — cue \(q\) (kind / labels+props / keyword). `find(kind='TSK', limit=L)` / `memnet query find --kind TSK --limit L` yields \(Q\). Empty \(q\) (no cue) ⇒ **session outline** (0.11: kinds + LIMIT exemplars of \(S\)); ask for it once at job start, then pick one seen cue. Empty \(Q\) on a *kind* cue ⇒ skip (do not invent). leftover 0.9: copy an id then `--anchor` is leftover, not this loop.
2. **ShapeWalk one slice** from \(Q\) (one \(M\), not \(M\times|Q|\)):

   MCP: `pin_map` from the cue/pattern (`kind` / `locators` / `keyword`)  
   CLI: `memnet query pin-map --kind … --locator … --keyword …`

   leftover engine may still take `--anchor` as a **nickname** cue — not TARGET law.

   If the walk hits \(M\) / hop / budget and clips: the emit MUST show the truncation mark (CueConflict family). That slice is incomplete — tighten cue or raise `max_rows`; do not reason as if \(\tilde{X}\) were whole \(S\).

   Blocked on a topic hub: at most one extra `pin_map(..., view=shell)` **on that seed**, then interior on the live `TSK`. `view=shell` is grain on a seed — **not** session outline (0.11). Do **not** issue \(N\) full maps (duplicate LAW / overlap). Do not fuse ranks.
3. **Act / reason** using only the **live** pin-map slice + the current user request. Do not keep turn-\(n-1\) maps in the pack.
4. **Commit sparse Δ** — CREATE / SET on changed elements only. Do not echo the fetched map. leftover `id_exists` / NEW mint is leftover.

   MCP: `mutate(wire_lines=[…])`  
   CLI: `memnet mutate --stdin`  
   leftover `add` / `update` names remain leftover façades (do not mint NEW; not TARGET).
5. **Settle** finished work (`status=settled`, `recycle=delete_on_settle`) — HiAgent replace of the old subgoal.
6. (Occasionally) prune recyclable rows.

Process death / TTL: `session save` / `session load` is the offered file durable. Expire-time save is **off by default**. Set ``MEMNET_SAVE_ON_EXPIRE=1`` so `session save --file` still writes after TTL (then the live id is dropped). Set ``MEMNET_EXPIRE_SNAPSHOT_DIR`` as well to auto-write `{session_id}.snap` on purge/get expire. After expire, restore a sid you already hold with MCP `session_load(session=sid)` (no serve-host file path). `serve_status` reports whether expire-save is armed (`save_on_expire`, `expire_snapshot_dir_set`). There is no durable cabinet: the 0.7 AgensGraph client is removed. Neo4j is retired. `MEMNET_NEO4J_*` is ignored; the engine still starts. Agents still MUST NOT talk Bolt. **0.8** teach: product shape [`SHAPE.md`](SHAPE.md); version map [`ROADMAP.md`](ROADMAP.md).

Repeat only when a later turn needs memory: `pin_map(q)` with a real cue. Drop the previous map from the pack.

### MCP quick reference (primary)

| Tool | Role |
|------|------|
| `session_open` | Open session; optional `seed_lines`; auto-seeds LAW01–LAW05 |
| `session_list` | Live ids plus `@STAT: sessions|n/max` (named strata; not ANN) |
| `session_close` | Close that id (does not dump \(S\)) |
| `session_limits` / `session_set_limits` | Read or change the live TTL and row / byte caps (never above the serve cap; below usage refuses, rows are never dropped) |
| `session_save` / `session_load` | Snapshot durability |
| `session_copy` | Exact in-memory copy of a live session under a new id (fresh TTL; source untouched; no file). See "Session copy" |
| `pin_map` | **Live pin map** — primary read (`query_warm` = leftover alias) |
| `mutate` | **Product Commit** — gated GQL CREATE / MERGE / SET / DELETE |
| leftover `add` / `update` | leftover façades (GQL; no NEW mint). Prefer `mutate` |
| `find` paging | `find(..., paged=true)` or `cursor=` ends the reply with `@STAT: find_cursor\|<token>\|-` (`-` when no hits remain). Pass the token as `cursor` with the same cues. Same three refusals as `typed_walk` |
| `read_list` | leftover enumeration. Product read is find then `pin_map` |
| leftover `read_get` | **Not** an MCP or product CLI tool |
| `housekeep_stats` | Caps and row counts |
| `serve_status` | TCP serve probe (optional in-process) |
| `typed_walk` | Typed walk over one edge type, handles only: `start` is a handle (`h_...`) from an earlier row or a nickname from `find`; continue from a row's end-node handle. Limit 1-500 (default 50), 20,000 edge reads, 1 MiB reply. An edge type no edge has is refused `unknown_relation`; a foreign or deleted handle is refused `stale_handle`. **Paging:** pass `limit` (or a `cursor`) and, while rows remain, the reply has `next_cursor`; pass it back as `cursor` with the same params (`limit` may change). Never parse or build a cursor. `bad_cursor`, `cursor_mismatch` (params changed), `stale_cursor` (the session changed since the page: restart) |
| leftover `query_walk` | leftover hop debug, not goldfish |
| `follow_proxy` | Follow a `PROXY` node **one hop** (`id` = the PROXY's nickname). `@STAT: follow\|ok` + the target node, `follow\|dangling\|reason=target_missing`, or `follow\|not_reachable` (not a confirmed delete). `not_proxy` / `not_found` / `acl_*`. See "PROXY nodes" |

Always pass the same `session` id across tools in one job.

### leftover `add` vs `update` vs product `mutate`

| Intent | Product | leftover façade | Wrong-way signal |
|--------|---------|-----------------|------------------|
| **Commit Δ** | `mutate` | leftover `add`/`update` split | leftover NEW mint; pipe as agent wire |
| **New element** | `CREATE` via `mutate` | leftover `add` | `id_exists` on leftover add |
| **Change** | `MATCH…SET` via `mutate` | leftover `update` | `not_found` on leftover update |

Copy locators from `pin_map` (labels + observable properties) — never treat nickname `id` as identity. There is no upsert.

### IDs

- IDs are **global within a session** and unique per kind.
- **Reuse** the same id for the same thing forever.
- **Never mint a duplicate** for something already in the graph.
- Unsure? cue/`find` then `pin_map`. leftover `read_get` / CLI `read get` are unshipped from the product surface.

### `recycle` field

- `persistent` (default) → stays in pin map reads.
- `delete_on_settle` → hidden after settle (tasks, settled edges).
- `delete_on_expire` → hidden (transient edges).

**Settlement pattern:**

```cypher
MATCH (t:TSK {id:'TSK_01'}) SET t.status = 'settled', t.recycle = 'delete_on_settle'
MATCH ()-[e {id:'E_01'}]->() SET e.recycle = 'delete_on_settle'
```

Next turn: `pin_map(q)` on a live cue — settled rows absent. Optionally `housekeep prune recyclable --apply`.

### Reading strategy

- **Normal turn:** one `pin_map(kind='TSK', locators=[…], depth=2, max_rows=50)` (or skip). If that window would clip load-bearing kinds, **tighten the cue** or raise `max_rows` — prefer filter-out over truncate. If the engine still clips, the emit MUST carry a **truncation signal** (CueConflict honesty family, on the wire — not stderr-only). Treat as incomplete Shape. Optional `view=shell` on a **seeded** topic hub only when blocked, then interior on the task. leftover `--anchor` / `anchor=` is a leftover nickname alias, not law.
- Pin map includes engine LAW rows (prepended) — that is why \(N\) maps waste tokens.
- Excludes rows with `recycle=delete_on_settle` or `delete_on_expire` (unless leftover nickname cue touches endpoints per LAW01).
- leftover `read_list(active_only=True)` may enumerate; product is `find` then one `pin_map`.
- New facts: sparse GQL `mutate`. Do not echo the fetched slice. Do not call that absorb.
- Switch task: settle the old `TSK`, then `pin_map` the next ego — do not RAG/embed the session.
- leftover `query_walk` — hop debug only, not goldfish.
- leftover `query context` — audit only; empty cue allowed (not `require_anchor` as product law). Do not use every turn.

### PROXY nodes (one-hop pointer to another session)

A `PROXY` is a built-in node kind (like `LAW`; **never declare it in your map**) that points at one node in a session, which may be another session:

```cypher
CREATE (:PROXY {id: 'P_spec', target_session: '<session id>', target: '<node nickname>'})
CREATE (:PROXY {id: 'P_far', target_session: '<session id>', target: '<node nickname>', target_backend: '<backend label>'})
MATCH (t:TSK {id: 'TSK_01'}), (p:PROXY {id: 'P_spec'}) CREATE (t)-[:dependsOn]->(p)
```

- `target_session` and `target` are required (non-empty, `A-Za-z0-9_.-`), else `proxy_shape` and nothing is written. `target_backend` is an optional label; nothing routes by it.
- The target **need not exist** when you write the PROXY. Sessions are independent.
- `pin_map`, `find` and walks **do not follow** a PROXY: they show it as a plain node with its target fields.
- `follow_proxy(id='P_spec', session=...)` (CLI `memnet query follow --id P_spec`) follows **one hop**. Results: `follow|ok` and the target node; `follow|dangling|reason=target_missing` (target session here, node gone); `follow|not_reachable` plus an `@FOLLOW:` line (target session not reachable from here; not proof that it is gone). If the target is itself a PROXY you get that PROXY back; call again on purpose if you need the next hop.
- ACL: you need `pin_map` on both sessions. A denial is the usual `acl_*` and says nothing about the target. Follow checks the target ACL before it renews that session's TTL.
- Through the product gateway, a `not_reachable` from the first serve is hopped once to the backend the gateway knows owns the target session (same product only). This is not a general cross-session join: `pin_map` / `find` stay inside one session.
- `housekeep dangling` lists dangling PROXY rows with a reason line; `housekeep stats` adds `dangling_proxies`. An ACL-protected target is listed `not_reachable` (never `target_missing`, never a confirmation that the node exists). `prune dangling`, `prune orphans` and `prune stale` never delete a PROXY (it is orphan-exempt, like `LAW`). Delete a PROXY yourself with `mutate`.
- A 0.20.8 map or snapshot that declared `SCHEMA PROXY` as a **user** tag is refused `user_proxy_tag`. Rename the tag (for example to `PROXYH`) in the SCHEMA line and every row, then open or load. Rolling back to 0.20.8: sessions with no PROXY rows load; a session whose snapshot contains PROXY rows is refused `unknown_tag` and is unavailable until you open it on this build again.

### Session copy

Use a copy to try a change on a checked side session without uploading the graph again.

- MCP `session_copy(session=<source id>, caller=None)`. CLI `memnet session copy --from <source id> [--caller <id>]`. It is a write verb, so serve retry never replays it.
- Reply (stdout): `@SESSION: <new id>|<expires_at>|<ttl_minutes>`, `@STAT: copied|<rows>|-`, `@STAT: nodes|<n>|-`, `@STAT: edges|<n>|-`. stderr: `MEMNET_SESSION=<new id>`. The source id is never echoed.
- The copy keeps hids, nicknames, write order, relations, tag map, caps, product label and ACL. `pin_map`, `find` and walks on the copy return the same rows in the same order as the source.
- The copy gets a fresh TTL from the source's `ttl_minutes` and no reserves. After the copy the two sessions are independent. The source is not touched. Its TTL does not slide, and the copy never evicts it. No file is written.
- Atomic: the copy runs the same checks as `session save` before it is registered: the header lines reload, every line fits the line and value caps, and the session fits the byte budget. On failure nothing is registered and the slot is released. Every accepted write keeps the session saveable, so neither verb parses its lines back. `MEMNET_DEBUG_SNAPSHOT_VERIFY=1` on the serve turns the full re-parse back on.
- Refusals: `session_not_found`, `session_expired`, `limit_exceeded` (session cap; the source is never evicted), and `acl_*` (you need `pin_map` on the source).
- Under `MEMNET_PERSIST=full` the copy is saved on the next worker pass like any new session.

### Session lifecycle

- One big job → one session id.
- `session_open` at start; `MEMNET_SESSION` env for CLI follow-ups.
- Registry: `session_list` shows `@STAT: sessions|n/max` then ids; `session_close` frees a slot (default cap **1024**; `MEMNET_MAX_SESSIONS` overrides). `snap_model` mints catalog + package interiors that **stay live** (never one session per leaf); a second Snap of the same root replaces after commit. Close unused strata rather than filling the serve registry.
- Milestones: `session_save` / `session_load` (MCP or CLI). After TTL with expire-save armed, `session_load(session=<sid>)` restores `{expire_dir}/{sid}.snap` (`keep_id`); no client-supplied serve path.
- Default TTL 60 minutes; override with `ttl` on open/load.
- After `session_load`, existing elements need `MATCH…SET` via `mutate` (leftover `update`, not leftover `add`).
- Agent handoff: deliver **session id** (+ anchors / write scope); peers **re-pin_map**. Prefer **import** when absorbing a member working-memory slice.

### Path B ingest

**PinMapIngest_*** domains are shipped — selective external artefact → pins with deterministic locator ids (MN-REQ-11.16; #31 / #64):

| Engine | CLI | MCP | Locators (examples) |
|--------|-----|-----|---------------------|
| Sysml | `memnet ingest sysml --path …` | `ingest_sysml` | `path=`, `qname=`, `requirementId=` |
| **Model Snap (0.15)** | `memnet snap model --root …` | `snap_model` | catalog `session=` + `qname=` (package / kind-band / nested package; never one session per leaf; same root replaces; look loop = one `pin_map` per generate). Application: `llm-sysml-v2-modeling.md` |
| Codebase | `memnet ingest codebase --path …` | `ingest_codebase` | `path=`, `line=`, `signature=` |
| PCBA `.ato` | `memnet ingest pcba --path …` | `ingest_pcba` | `refdes=`, `net=`, `pin=`, `path=` |
| Skills/rules | `memnet ingest skills --path …` | `ingest_skills` | `skill_id=`, `phrase=` |

Client `NEW` is rejected for source pins. Bounded (`--max-nodes` / `--max-files`). Ingest is not export. 0.19 pin-map export writes a cue `pin_map` (or empty-q outline) as shaped GQL (`memnet export pin-map` / MCP `export_pin_map`). Re-ingest / `.sysml` reverse (MN-REQ-11.5 SHOULD) remains later (#66).

### ImportGuard (optional soft LLM)

Path-B **slice absorb** (`import_slice` / CLI `memnet import-slice` / ImportAbsorb) works **without** an LLM API key. Hard ImportAbsorb gates always run. Path A (shared session, re-`pin_map`) never enters this nest.

**CheapLlmImportGuard** is a **user-selectable** optional soft policy (MN-REQ-12.11 / #63). The adapter **stays shipped** — leave it off unless you want LLM review. Soft review is not SSOT.

| State | Behaviour |
|-------|-----------|
| `MEMNET_IMPORT_GUARD_API_KEY` unset | Guard **off** (passthrough). Absorb still works. |
| Key set on the **serve** process (or the in-process MCP / CLI process that runs absorb) | Soft LLM review (`allow` / `trim` / `reject`); **hard gates still run after**. |
| `--no-guard` (MCP `enable_guard=false`) | Skip the soft guard for **that call**, even when the key is set. |

Activate: set `MEMNET_IMPORT_GUARD_API_KEY` on serve (do not paste keys into chat or docs). Optional `MEMNET_IMPORT_GUARD_BASE_URL` (default `https://api.openai.com/v1`) and `MEMNET_IMPORT_GUARD_MODEL` (default `gpt-4.1-mini`). Leave the key unset to keep the guard off. Transport or parse failure **soft-skips** (passthrough + `@WRN`); import does not hang.

Do **not** confuse this key with `MEMNET_MCP_HTTP_TOKEN`, CapsPolicy `session_token`, or RSV `llm_id`. Host `ImportGuardHook` (`set_import_guard`) is a separate optional plug-in; `--no-guard` skips that too.

### Multi-agent / Multitask

**MUST** follow `docs/operations/multi-agent-sessions.md` when Multitask Mode or Task sub-agents are in play. One shared session id; parent settles `TSK_*` / `USR_*`; workers re-`pin_map` (real cue) when a turn needs memory. **MUST NOT** use default in-process MCP for shared Multitask graphs — use TCP serve or streamable-http. Path-B join: ImportGuard is optional — see **ImportGuard (optional soft LLM)** above.

### Model host (prefix)

MemNet stays **shared working memory for agents**. It is not the structural model graph. Prefix is the host — not a README flip. Detail: [`application-notes/system/llm-system-dev-multitask.md`](application-notes/system/llm-system-dev-multitask.md).

- **`modelbasedPrj-*`** (and this engine checkout): **repo-based**. git `sysml-models/` is model SSOT. MemNet Snap / relatives are a cache. **MUST NOT** use SysMLEdge as model SSOT.
- **`SysMLEdgePrj-*`** and bound (`rev_status`: this `projectId`, `working_ssot=graph`): **SysMLEdge-based**. The SSOT graph is hosted by SysMLEdge. Read `ask` / `gql` / product `pin_map`; write `propose`. git `sysml-models/` is backup after human Save. Checkpoint model facts from the desk, not from tip MemNet `pin_map`. Operator README on that overlay states SysMLEdge-based.
- Two `pin_map` tools. **MUST NOT** substitute SysMLEdge `pin_map` for MemNet `pin_map` (or the reverse). Tip MemNet is campaign goldfish; tip≠face.
- **MUST NOT** invent `openProject` / `projectId` / upload-bind in this engine repo. Desk Save is human, not an agent finish.

### Tip MemNet access (ops sidecar)

Keyed access to **tip** MemNet MCP only. Not the SysMLEdge product and not `openProject`. Model: `MN-REQ-06.8`. Teach: [`operations/tip-memnet-access-portal.md`](operations/tip-memnet-access-portal.md). Code: `ops/tip_access_portal` (`memnet-tip-portal`). Not part of the `memnet-llm` wheel.

- Admin **Szu-Wei** (`MEMNET_TIP_ADMIN_EMAIL`) mints an invite link. The invitee signs in with Google. The portal shows that user's Bearer once and stores a hash.
- Call `https://memnet.139-59-255-181.nip.io/mcp` with `Authorization: Bearer <key>`. nginx `auth_request` calls `GET /auth/validate`, then forwards to the Pi tip. No Bearer, or a revoked Bearer, is refused.
- Unauthenticated MemNet MCP on that WWW URL is off. Free MemNet for strangers is the SysMLEdge free tier or self-hosted `memnet-llm`, not this portal.
- `portalWebImplemented=true`. Do not sell it as invent_2_green.
- `/status` is a look-only probe of configured MemNet listeners and (admin) Bearer last-used. It does not unpark the engine usage dashboard HTTP.

### Not implemented (design only)

- Full session ACL modes / roles / `session_token` (CapsPolicy ACL ships when enabled)
- Full `view=` grain filters (shell/interior caps exist; flowchart/parts/statechart soft-deferred)
- Field-formula auto-emit from law nodes
- SysML file reverse / pin-map re-ingest (MN-REQ-11.5 SHOULD / #66) — 0.19 GQL write-out is not identity merge
- Host search / RAG as a MemNet MCP tool — no MemNet hook; a host runs its own search **outside** `MemNetSystem` and commits locators via mutate (`docs/extras/memnet-host-search-nest.md`, retired); no `rag_query`

### Neighbourhood reserve (MN-REQ-12.13)

```bash
memnet reserve --anchor PLR01 --llm-id coder_a --depth 2 --ttl 120   # leftover --anchor nickname
memnet query pin-map --cue PLR01   # may show ## Reserves / RSV […]
memnet mutate --stdin --llm-id coder_a …
memnet release --rid R1 --llm-id coder_a
```

Design: `docs/extras/memnet-neighbourhood-reserve.md`. After ACL when both are enabled.

### Local IPC (MN-REQ-06.2)

Prefer AF_UNIX over TCP when two processes on one host share one registry:

```bash
export MEMNET_IPC_SOCKET=/tmp/memnet.sock   # same path for server + clients
memnet serve --ipc                          # or: memnet serve --ipc-path "$MEMNET_IPC_SOCKET"
# other terminal (MEMNET_IPC_SOCKET set):
memnet session open --map-file schema.example.txt
memnet query pin-map --cue …
```

TCP `memnet serve` (`127.0.0.1:18765`) remains the Multitask / LAN fallback (MN-REQ-06.3).

See `docs/grammar/` for targets. Durable online GQL store adapter = **M2.5** (0.7: adapter + operator round trip, no runtime caller, against an external cabinet; Fake + URL skip in CI). Neo4j is not a backend.

### Common failure modes

| Mistake | Fix |
|---------|-----|
| Whole-session read | Cue then `pin_map` only |
| leftover `add` when the pattern already matches | leftover `update` / product `MATCH…SET` by labels+properties |
| SET/DELETE when \(|Q|>1\) | CueConflict — do not pick one root; do not absorb on Recall. SameThingAbsorb is a later Commit (`SET a += b`) |
| Settled but `recycle=persistent` | Set `delete_on_settle` on settle |
| New undeclared key refused `limit_exceeded\|line_bytes <n>/<max> <TAG> nick=<row>` | The key adds a column to every row of the tag and the named row would overflow. Shorten that row or drop the key |
| Ignoring stderr `@WRN:` | Read warnings (caps, staleness) |
| Teaching Layer / `@TAG` pipe / Tier A | **GQL only** — [`grammar/gql-wire-profile.md`](grammar/gql-wire-profile.md) |
| Unbounded tabular `MATCH`/`RETURN` as goldfish read | Shaped `pin_map` only |
| Chat / graph dump as handoff | Session id + cue / re-`pin_map` (import for path B) |
| leftover `id:'NEW'` / copy-id `--anchor` as law | Pattern Commit; cue `pin_map` (those are leftover 0.9) |
| Stuffing every `pin_map` into `messages` | Drop prior map rows; env blobs stay in the harness (`stuffed_maps`) |
| Hard-truncate `pin_map` / Shape (drop FND / checklist / fundamentals) | Filter-out or raise `max_rows`; never claim a complete extract. Do not soften engine \(M\) |
| Silent clip (no truncation mark on emit) | Same honesty family as CueConflict: clipped Shape MUST be marked on the wire. Incomplete until cue/filter/scope changes. Flag token MAY follow in a sibling honesty `c` PR |

### Minimal complete turn (MCP)

```text
# 1. Commit (first time) — GQL clauses in wire_lines
mutate(wire_lines=[
  "CREATE (t:TSK {goal:'Negotiate with the guild', status:'in_progress', recycle:'persistent'})",
  "MATCH (b {name:'Guild'}), (t:TSK {goal:'Negotiate with the guild'}) CREATE (b)-[:seeks_help {note:'terms', recycle:'persistent'}]->(t)",
])

# 2. Recall
find(kind='TSK', limit=8)
pin_map(kind='TSK', locators=['goal=Negotiate with the guild'], depth=2, max_rows=30)

# 3. Later — settle
mutate(wire_lines=[
  "MATCH (t:TSK {goal:'Negotiate with the guild'}) SET t.status = 'settled', t.recycle = 'delete_on_settle'",
])

# 4. Next turn — empty cue outlines S (0.11); then pin from a seen cue
pin_map()
pin_map(kind='TSK')
```

leftover 0.9 `id:'NEW'` / leftover `add`/`update` / `pin_map(anchor=…)` / copy-id is leftover engine, not this loop.

### Application notes

**Class:** applications. Full index: [`docs/README.md`](README.md).

Under `docs/application-notes/` — domain examples (**GQL teach**):

| # | Note | Summary |
|---|------|---------|
| 0 | `system/llm-system-dev-multitask.md` | Multitask in `modelbasedPrj-*` (git model SSOT; MUST NOT SysMLEdge) / `SysMLEdgePrj-*` (bound desk when SysMLEdge-based) |
| 1 | `system/llm-software-development.md` | Multi-turn coding in Cursor |
| 2 | `domains/llm-daily-news.md` | Batch RSS digest |
| 3 | `domains/llm-tech-docs-decomposition.md` | Manual / SCPI decomposition |
| 4 | `system/llm-sysml-v2-modeling.md` | SysML model host; relatives + sub-unit sessions; MemNet is campaign memory |
| 5 | `domains/llm-circuit-schematic.md` | Circuit schematic / s-domain (see GQL case study for wire) |
| 5b | `domains/llm-nodal-analysis-formulas.md` | Nodal method ↔ node `law` + `:bind` |
| 5c | `examples/inverting-amplifier-gql-case-study.md` | InvAmp GQL-wire case study |
| 6 | `domains/llm-mud.md` | Multiplayer MUD (shared serve) |
| 7 | `system/llm-build-on-memnet.md` | Builder guide for custom MCP |

Operational Multitask MUST/MUSTNOT (developers): [`multi-agent-sessions.md`](operations/multi-agent-sessions.md).

---

## Appendix A — Retired dialects (pointer only)

**Layer / Tier A ASCII and `@TAG` pipe are retired from product accept and teach** (ADR-001 supersession; M2). Do **not** use them for new agent work.

- Wire teach: [`grammar/gql-wire-profile.md`](grammar/gql-wire-profile.md)

Older docs may mention `query warm` — use **`pin_map`** / `query pin-map`. `@WRN:` stderr lines (caps, staleness, TTL) still apply; read them.

### CLI quick reference

- `memnet serve` — TCP daemon (`127.0.0.1:18765`); required for CLI unless `MEMNET_TEST_INLINE=1`
- `memnet query pin-map --kind TSK` — live pin map from a cue (`query warm` = leftover alias). leftover `--anchor` = leftover nickname alias.
- `memnet mutate --stdin` — product GQL Commit. leftover `add`/`update` named leftover.
- `memnet housekeep stale` · `memnet housekeep prune recyclable --apply`
- `memnet query follow --id P1` — follow a PROXY node one hop (`housekeep dangling` lists dangling ones)
- `memnet session copy --from <session id>`: exact in-memory copy under a new id (see "Session copy")
- `memnet guide --loose` — short cheat sheet

**0.8 default (single agent):** in-process stdio MCP needs no serve. Use serve or streamable-http when you need a **shared** graph across processes.

---

## Appendix B — Schema discovery

```powershell
memnet examples map
memnet tagmap fields
memnet tagmap show
memnet relations list
```

Never guess field order. Prefer copying property shapes from shaped `pin_map` / the GQL profile.

---

Stay disciplined with **atomisation**, settlement `recycle`, and **cue then one live pin_map** (drop prior maps). Product write is **GQL Commit** (`mutate`). leftover `add`/`update` named leftover. Everything else follows.
