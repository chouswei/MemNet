# MemNet — Agent Playbook (for LLMs)

Package 0.25.0 (`memnet-llm==0.25.0`). Index: [`docs/README.md`](README.md). Product shape: [`SHAPE.md`](SHAPE.md). Version map: [`ROADMAP.md`](ROADMAP.md).

Wire format = GQL only: [`grammar/gql-wire-profile.md`](grammar/gql-wire-profile.md) (ADR: [`adr/ADR-001-gql-agent-wire.md`](adr/ADR-001-gql-agent-wire.md)). Engine and MCP accept openCypher-shaped GQL and emit shaped `pin_map`. Do not use Layer, Tier A or the `@TAG` pipe.

**You are a goldfish.** Your memory is unreliable. Durable state lives in the MemNet session graph, not in chat and not in a RAG index. Your host's search may propose locators; you commit them with `mutate` or an ingest tool. MemNet has no `rag_query` and no embeddings.

---

## Essentials (read this first)

### Core contract

- Everything the current task needs is in this session's graph.
- Write with `mutate` (GQL under MemNet gates). Read a bounded slice with `pin_map`.
- Settle finished work (`status` / `recycle`) so it leaves future pin maps.
- Never rely on your earlier messages for ids or facts.
- Handoff between agents = session id (+ write scope). The receiver reads with `pin_map` from a cue. Never put a session id in a public repo, issue or PR; write it as `mn_<masked>`.

### Read order (non-negotiable)

1. Cue: `pin_map(kind=..., depth=0, max_rows=N)`, or `locators` / `keyword`, returns the seed nodes only.
2. `pin_map(kind=..., locators=[...])` reads the neighbourhood of the seeds.
3. An empty cue returns the session outline. Ask for it once, at job start only.
4. Do not dump the session. Do not paste earlier maps into the prompt. Do not use raw tabular `RETURN` as your memory read.

Atomise: one idea per property; relations are edges; no prose blobs in a property value.

### Step 0 — open a session (once per job)

MCP: `session_open(map_lines=["SCHEMA TSK ; fields=goal status recycle", "SCHEMA NPC ; fields=name status recycle"])`.

Business keys: if you cue a kind by a key of your own (`part_id`, `spec_id`), declare it as an index in the map: `SCHEMA PART ; fields=id part_id name ; index=part_id` (up to 4 keys, each a field of the kind, never `id`, which is always indexed). Then `pin_map(kind="PART", locators=["part_id=LM555"])` is a lookup, not a scan of every PART. Without the declaration the same cue still works, but it reads every row of the kind. The declaration is saved with the session.

- A map is required (`map_lines` or `map_file`), else `@ERR: no_map`. A ready map: `memnet examples map | grep -v '^SCHEMA \(EDG\|PROXY\) ' > map.txt`, then `--map-file map.txt` (the filter drops the built-in kinds, which `session_open` refuses to redefine: `fixed_tag` for EDG, `user_proxy_tag` for PROXY). There is no built-in LAW kind: a LAW write is refused `law_removed`, and an old snapshot's LAW rows are dropped on load with one `@WRN: law_dropped|<n>`.
- Every kind you CREATE needs a `SCHEMA` line, else `unknown_tag`. Write only fields the line declares.
- Read the session id from `session_id` in the reply (CLI: `MEMNET_SESSION=mn_...` on stderr).
- Pass that id as `session=<id>` on every MCP call and `--session <id>` on every CLI call. No call binds a session for you.
- Relation verbs outside `memnet/examples/relations.seed.txt` need `allow_new_relation=true`, else `unknown_relation`. List them with `memnet relations list --session <id>`.

### GQL wire

Kind = primary label (`:TSK`, `:CST`). Sketches and bind/`law` rules for circuits: [`grammar/gql-wire-profile.md`](grammar/gql-wire-profile.md); case study: [`application-notes/examples/inverting-amplifier-gql-case-study.md`](application-notes/examples/inverting-amplifier-gql-case-study.md).

Write sketch (`mutate`):

```cypher
CREATE (t:TSK {goal:'Clear warehouse', status:'in_progress'})
CREATE (n:NPC {name:'Ana', status:'active'})
MATCH (n:NPC {name:'Ana'}), (t:TSK {goal:'Clear warehouse'}) CREATE (n)-[:helps {note:'labour'}]->(t)
```

A `MATCH ... SET` cannot see nodes created earlier in the same `mutate` batch (`not_found`). Send the `CREATE` lines first, then the `MATCH` lines in a later `mutate`:

```cypher
MATCH (t:TSK {goal:'Clear warehouse'}) SET t.status = 'settled', t.recycle = 'delete_on_settle'
```

Read output of `pin_map` (shaped GQL), trimmed:

```cypher
(:NPC {name: 'Ana', status: 'active'})
(:TSK {goal: 'Clear warehouse', status: 'in_progress'})
(:NPC {name: 'Ana', status: 'active'})-[:helps]->(:TSK {goal: 'Clear warehouse', status: 'in_progress'})
```

- Lines that start with `(` are display only. `mutate` refuses them (`present_on_mutate`). Send `CREATE` / `MATCH ... SET` instead.
- **Identity = kind + properties.** Copy `(:Kind {prop:'value'})` from a `pin_map` row to match. No `id` is required and none is minted. An `id` property is only a nickname: use it to match, never read meaning from it, never compare ids as ranges. Never send `id:'NEW'`.
- `CREATE` always makes a new node. `MERGE (:Kind {props})` creates when nothing matches, else matches: use it for "ensure it exists".
- `SET` / `DELETE`: `MATCH` by labels + properties. External artefact pins: locators are properties, not a primary key.
- CueConflict = the `pin_map` cue matched more than one node; the reply says so. Do not pick one at random and do not `SET` / `DELETE`. Add locators until one node matches.
- Merge two nodes that are the same thing only on purpose: `MATCH (a:TSK {goal:'alpha'}), (b:TSK {goal:'beta'}) SET a += b`. Two same-name nodes stay two until you do.

### Transport (default: in-process MCP)

| Mode | When | Setup |
|------|------|-------|
| MCP in-process | One local agent (default) | Register `memnet-mcp` in your MCP host config (Cursor: `.cursor/mcp.json`). Install: `pip install 'memnet-llm[mcp]'`. No `memnet serve` |
| CLI + serve | Scripts, shared process | Terminal 1: `memnet serve`. Terminal 2: every verb gets `--session mn_<masked>`. Serve ignores `MEMNET_SESSION` and your shell env |
| MCP streamable-http | Remote shared graph | `memnet-mcp --transport streamable-http` on `:18766/mcp` |

`serve_status` probes TCP serve. Skip it under in-process MCP.

### Goldfish loop (when a turn needs memory)

Budget: max 1 `pin_map` per generate. Exception: when blocked on a topic hub, 1 extra `pin_map(..., view="shell")` on that seed, then the interior on the live `TSK`. Never more. `view=shell` is not the session outline.

1. **Seed.** `pin_map(kind='TSK', depth=0, max_rows=L)` / `memnet query pin-map --kind TSK --depth 0 --max-rows L`: the seed node(s) only, at most `L` listed under `## CueConflict` when several match. Empty result on a `kind` cue: skip, do not invent.
2. **Read one slice.** MCP: `pin_map(kind=..., locators=[...], keyword=...)`. CLI: `memnet query pin-map --kind ... --locator ... --keyword ...`. Prefer a tighter cue or a higher `max_rows` over truncation. `pin_map` takes `max_rows` 1..500 (default 50); anything else is refused `limit_out_of_range`, never clamped.
3. **Check truncation.** If the reply has a line starting `## Truncation truncated=true`, the map is incomplete: do not claim it is complete; tighten kind / locators / keyword or raise `max_rows` (at most 500; page beyond that), then read once more.
4. **Act** using only the live map and the current request. Drop earlier maps from the prompt (keeping them is the failure `stuffed_maps`).
5. **Commit a sparse change.** `CREATE` / `SET` on changed elements only. Do not echo the fetched map. MCP: `mutate(wire_lines=[...], session=<id>)`. CLI: `memnet mutate --session <id> --stdin`. Keep test logs and screenshots outside MemNet.
6. **Settle** finished work: `status='settled'`, `recycle='delete_on_settle'`. `pin_map` hides recyclable rows. To remove a row for good, `mutate` a `MATCH (n:Label {…}) DETACH DELETE n` (the engine has no recycle prune verb since 1.0, #375).

On a later turn that needs memory, repeat from step 1.

Before a long idle, call `session_save`. After expiry, `session_load(session=<sid>)` restores a session you held (unless the operator set `MEMNET_SAVE_ON_EXPIRE=0`; `serve_status` shows `save_on_expire`, `expire_snapshot_dir_set`; `null` means the serve did not say). With `MEMNET_RELOAD_EXPIRED=1` on the serve, the next call on that id restores it by itself. On a serve with live persist (the default), a write reply comes only once the write is on disk; `durable=true` is not needed. Do not open a database connection: MemNet has no Bolt or Neo4j path.

### On error

Detect: MCP reply JSON has `exit_code != 0` or non-empty `errors`; CLI prints `@ERR: <code>|...` on stderr. A failed `mutate` wrote nothing, except `durable_failed`: that batch is applied but not confirmed on disk, so do not resend its `CREATE` lines. Never retry unchanged. Read the code:

| Code | Action |
|------|--------|
| `no_map` | Open with `map_lines` / `map_file` |
| `no_session` | Pass `session` / `--session` |
| `session_expired`, `session_not_found` | `session_load(session=<sid>)` if saved, else stop and report |
| `unknown_tag` | Add the `SCHEMA` line or fix the kind. Do not rename existing data |
| `unknown_relation` | Use a seeded verb. Retry once with `allow_new_relation=true` only if the verb is intended |
| `seed_rolled_back` (`session_open` with `seed_lines`) | The seed wrote nothing, but the named session stays open, empty, and counts toward the session cap. `session_close` it first. Then, with `cause=unknown_relation ... fix=allow_new_relation=true`, open again with `allow_new_relation=true`; otherwise fix the seed line the next error names, then open again |
| `present_on_mutate` | You sent a display line. Send `CREATE` / `MATCH ... SET` |
| `cue_conflict` (`mutate`), or a `## CueConflict` mark (`pin_map` reply) | Your `MATCH` / cue matched more than one node. Add a locator (the nickname `id`, or a second property) until one node matches, then retry once. If the nickname itself is duplicated, narrow by another property instead |
| `not_found` | `MATCH` matched nothing. Re-run the `pin_map` cue. Do not `CREATE` a duplicate |
| `no_limit` (`session_set_limits`) | Give `ttl`, `max_rows` or `max_bytes` |
| `bad_cursor`, `cursor_mismatch`, `stale_cursor` | A `pin_map` page token was not this session's, the cue changed, or a token with no revision met a written session. Read again without `cursor` |
| `rev_unavailable` | The revision asked for (`as_of`, `from_rev`, `expect_rev`, or a cursor's) cannot be used: persist is off, or the op log does not hold it. Read without `as_of` / `cursor` |
| `rev_conflict` (`mutate` with `expect_rev`) | Someone wrote first; nothing was written. Read again (`changes` from your revision), rebuild the batch, retry once with the new revision |
| `durable_failed\|unsettled` (`expect_rev`) | An earlier write is not in the op log yet. Nothing was written. Stop and report |
| `id_stable` (stable ids) | Give every created node and edge an `id`; do not rename or merge. `retired\|X`: use a new id, or pass `revive=["X"]` only to bring back the same element |
| `unique_violation\|KIND.prop` | Another node of that kind holds the value. Read it and update that node, or use another value |
| `record_unavailable\|persist_off` | A declared session or a record needs `MEMNET_PERSIST=full`. Stop and report |
| `record_busy` | Another session holds the record. Use that session, or `takeover=true` only when told to |
| `record_deleted`, `record_forbidden`, `record_corrupt` | Stop and report. Never retry |
| `limit_exceeded` | Settle or prune, retry once. Else stop and report |
| `parse_error`, `invalid_field`, `bad_numeric` | Fix the line. Max 1 retry |
| `user_proxy_tag` | A map declared `SCHEMA PROXY` as a user tag. Rename it (for example `PROXYH`) in the `SCHEMA` line and every row, then reopen |
| `acl_*` | Stop and report. Never retry |
| `serve_required` | Start `memnet serve`, or use in-process MCP |
| Any other code | Stop and report. Exact lines: [`cap-contract.md`](cap-contract.md) |

### `recycle` field

- `persistent` (default): stays in pin map reads.
- `delete_on_settle`: hidden after settle (tasks, settled edges).
- `delete_on_expire`: hidden (transient edges).

Settlement pattern. Nodes: match by properties. Edges: match by the edge `id` printed in the `mutate` echo (`CREATE ...[:helps {id: 'E1', ...}]...`); a label or property match on an edge fails (`unsupported_predicate` with unlabelled ends, `parse_error` with labelled ends):

```cypher
MATCH (t:TSK {goal:'Clear warehouse'}) SET t.status = 'settled', t.recycle = 'delete_on_settle'
MATCH ()-[e {id:'E1'}]->() SET e.recycle = 'delete_on_settle'
```

Next turn: `pin_map` on a live cue; settled rows are absent. `pin_map` excludes rows with `recycle=delete_on_settle` or `delete_on_expire`. To switch task: settle the old `TSK`, then `pin_map` the next one.

### Do not use (legacy)

`add`, `read_list`, `query_walk`, `pin_map(anchor=...)`, `--anchor` on reads, `id:'NEW'`, `@TAG` pipe. Use `mutate` and `pin_map`. `update`, `read get`, `find`, `typed_walk`, `delete`, `session resume` and `query path` / `context` / `neighbors` are gone (pin_map is the memory read, and `gql_read` is back as a bounded lookup, #440; delete with `mutate`: `MATCH (n {id:'A'}) DETACH DELETE n`); rename an id with `mutate`: `MATCH (n {id:'A'}) SET n.id = 'B'` (add `n.merge = true` to fold onto a taken `B`). A session with stable ids refuses both.

### MCP quick reference (core loop tools)

Other tools (`export_pin_map`, `session_current`, `session_acl_*`): see the sections below and [`parts/memnet-mcp/README.md`](../parts/memnet-mcp/README.md).

| Tool | Use |
|------|-----|
| `session_open` | Open a session (needs a map). Optional `seed_lines`; auto-seeds LAW01–LAW05 |
| `session_declare` | Add stable ids or unique keys to a live session (one-way); with neither, print them |
| `session_list` | Live session ids and `@STAT: sessions\|<n>/<max>` |
| `session_close` | Close one session id |
| `session_limits` / `session_set_limits` | Read or change TTL and row / byte caps (never above the serve cap; below current usage is refused, rows are never dropped) |
| `session_save` / `session_load` | Snapshot to / from a file |
| `session_copy` | Exact in-memory copy under a new id. See "Session copy" |
| `gql_read` | Bounded lookup: `MATCH ... [WHERE ...] RETURN ... [ORDER BY ...] LIMIT n` (1..500), with chosen properties, `count`, `DISTINCT`; over 20,000 candidate reads is refused `read_budget`. Not the memory read |
| `pin_map` | Read a live pin map. `depth=0` gives the seed node(s) only. Paging the seed list or a neighbourhood: see below |
| `mutate` | Write: gated GQL `CREATE` / `MERGE` / `SET` / `DELETE` |
| `housekeep_stats` | Caps and row counts |
| `serve_status` | TCP serve probe (optional in-process) |
| `follow_proxy` | Follow a `PROXY` one hop. See "PROXY nodes" |
| `history` | Who changed what, oldest first. Filters: `writer`, `agent`, `kind`, `item` (`n:<id>` / `e:<id>`) |
| `changes` | Net nodes and edges added, changed, removed between `from_rev` and `to_rev` (default: newest) |

Give `mutate` a short `agent` label (max 128 bytes) and `reason` (one line, max 1024 bytes); `history` shows them. Never put secrets or personal data in either. Pass `expect_rev=<n>` to write only if the session is still at revision `n`.

Stable ids and unique keys (opt-in, one-way, need persist): `session_open(..., stable_ids=true, unique=["PRT.name"])` or `session_declare` (CLI `--stable-ids`, `--unique KIND.prop`). With stable ids you supply every node and edge id, a deleted id stays reserved, and `revive=["A"]` (CLI `--revive A`) creates it again with the same kind, or the same source, relation and target. `stable_ids` on existing data is refused `id_stable|unnamed|<count>` until each node and edge is named with `SET n.id` / `SET r.id`. Loading a file that already breaks a unique key warns `unique_violated`; writes touching those nodes are refused until fixed.

Records (opt-in, needs persist): a record keeps history after its session ends. `session_open(map_lines=..., record="desk-1")` creates it, or opens a new session at its latest state (the map is then ignored, `record_map_ignored`); `session_declare(record="desk-1")` turns a live session into one; `history(record="desk-1")` reads it with no session. One session holds a record: `record_busy` means use that session id, or pass `takeover=true` only when told to. `permanent=true` (with `record`) stops expiry and eviction. A record id is 1 to 128 printable ASCII characters, no spaces, not starting `mn_`. `record_deleted` is final: do not retry. Deleting a record is the operator's command, not yours.

`pin_map` path (opt-in): add `to` (nickname), `to_kind`, `to_locators` or `to_keyword` for the other end, and the reply is one shortest path from the cue's node within `depth` hops (at most 4): `## Path hops=N`, then the nodes and edges in path order, or `## Path none within=D`. `relations` and `dir` narrow it. Each end must be one node (`not_found`, `cue_conflict`). `searched=partial` means the search stopped early, so "none" is not proven.

`pin_map` paging (opt-in; without it the reply is unchanged):

- A `kind` / `locators` / `keyword` cue that matches more nodes than `max_rows` lists one page of seeds under `## CueConflict`. Pass `paged=true` (CLI `--paged`) and the reply ends `@STAT: pin_map_cursor|<token>|-`.
- `-` as the token means nothing remains. Otherwise pass the token back as `cursor` (CLI `--cursor`) with the same cue; `max_rows` may change. Never parse or build a cursor.
- A cue that reaches a neighbourhood (one node, or nickname cues) pages that neighbourhood with `paged=true`: `max_rows` rows a page, in the same order as one unpaged read. A page cut is not a Truncation; the token is the continuation. For a neighbourhood token only `max_rows` may change: a changed `depth`, `view`, `relations` or `dir` is `cursor_mismatch`. A `view` with soft shell caps is not paged.
- A miss and an empty cue (outline) always end `pin_map_cursor|-|-`.
- On a serve with persist on, a token stays good after writes, restart and restore: later pages come from the graph as it was at the first page.
- Refusals: `bad_cursor` (not this session's token, or not a pin_map token), `cursor_mismatch` (the cue changed), `stale_cursor` (a token with no revision, and the session was written since: read again without `cursor`).
- `as_of=N` (CLI `--as-of N`) on `pin_map`, `query_walk` and `gql_read` reads the session as it stood at revision `N` (the `@STAT: rev|<n>` of a write reply).

### Session lifecycle

- One job = one session id. A big model may be a catalog session plus package interiors that your tool opens and fills; never one session per leaf.
- Open at start; pass `session=<id>` / `--session <id>` on every call.
- `session_list` shows `@STAT: sessions|n/max`, then ids. `session_close` frees a slot (default cap 1024; operator sets `MEMNET_MAX_SESSIONS`). Close sessions you no longer need.
- Default TTL 60 minutes; override with `ttl` on open / load.
- After `session_load`, change existing rows with `MATCH ... SET` via `mutate`; `CREATE` would add a duplicate.
- Handoff: give the receiver the session id (+ write scope). It reads with `pin_map`. To bring a member's neighbourhood into another session, `export_pin_map` it and `mutate` the GQL into that session.

### PROXY nodes (one-hop pointer to another session)

`PROXY` is a built-in kind (like `EDG`); never declare it in your map. It points at one node in a session, possibly another session:

```cypher
CREATE (:PROXY {id: 'P_spec', target_session: '<session id>', target: '<node nickname>'})
CREATE (:PROXY {id: 'P_far', target_session: '<session id>', target: '<node nickname>', target_backend: '<backend label>'})
MATCH (t:TSK {goal:'Clear warehouse'}), (p:PROXY {id: 'P_spec'}) CREATE (t)-[:dependsOn]->(p)
```

- `target_session` and `target` are required (non-empty, `A-Za-z0-9_.-`), else `proxy_shape` and nothing is written. `target_backend` is an optional label; nothing routes by it.
- The target need not exist when you write the PROXY.
- `pin_map` and walks do not follow a PROXY unless you ask (`cross_hops`, below); they show it as a plain node.
- `follow_proxy(id='P_spec', session=...)` (CLI `memnet query follow --id P_spec`) follows one hop. Results:
  - `follow|ok` + the target node.
  - `follow|dangling|reason=target_missing`: target session is here, node is gone.
  - `follow|not_reachable` + an `@FOLLOW:` line: target session is not reachable from here. This does not mean it is gone.
  - Errors: `not_proxy`, `not_found`, `acl_*`.
- If the target is itself a PROXY you get that PROXY back. Call again to take the next hop.
- ACL: you need `pin_map` on both sessions.
- This is not a cross-session join: without `cross_hops`, `pin_map` stays inside one session.
- `housekeep dangling` lists dangling PROXY rows. `prune dangling` never deletes a PROXY. Delete one yourself with `mutate`.

Evidence on a cross-session link (#443). A PROXY's own fields are fixed (`id`, `target_session`, `target`, `target_backend`); any other field on it is refused at save. Put the link's type, citation and state on the edge from your node to the PROXY instead:

```cypher
CREATE (:PROXY {id: 'P_ne555', target_session: '<session id>', target: 'NE555'})
MATCH (a:PART {part_id: 'LM555'}), (p:PROXY {id: 'P_ne555'}) CREATE (a)-[:equivalent {citation: 'sha256:9f2c', state: 'checked'}]->(p)
MATCH ()-[r:equivalent]->() WHERE r.state = 'checked' SET r.state = 'disputed'
```

- The edge type is the link type (`equivalent`, `pinCompatible`, `replaces`, ...), and `pin_map` shows it like any other edge.
- Relationship properties other than `src`, `relation`, `dist`, `at`, the port keys and `recycle` are kept in the edge's `attrs` as `key=value` pairs. They survive save, load, checkpoint and expiry restore like any other field.
- Read them back with `pin_map` on your node or the PROXY: today the edge line shows them together as one `note`, for example `-[:equivalent {note: 'citation=sha256:9f2c;state=checked'}]->`. Split on `;` and `=` to get each one.
- Keep `;` and `=` out of the values (a sha256 or a short state word is fine): they separate the pairs, so a value holding them is read back wrong. A free-text citation belongs on a node: make a `CITATION` node in your map and link it.
- Writing a property named `note` replaces all of them. To change one, use a relationship `SET` with a `WHERE` on the edge: `MATCH ()-[r:equivalent]->() WHERE r.state = 'checked' SET r.state = 'disputed'`. An end-node id alone does not make a relationship `SET` valid (it is refused, MN-VER-14-D02); `pin_map` shows no edge ids, so to target one edge by id read its id from the EDG dump (`read list --tag EDG`) and use `MATCH ()-[r {id: 'E_eq'}]-() SET r.state = 'disputed'`.
- Following the PROXY gives the target node only. Read the evidence from the edge in your own session before or after you follow.

#### Cross-session walk (opt-in, #442)

When a graph is split across sessions (for example one session per manufacturer), `pin_map(cue=..., cross_hops=N)` (CLI `--cross-hops N`, N from 0 to 3) reads the neighbourhood as usual and then follows the cross-session links it found, up to N session hops:

- a `PROXY` node: its `target` in its `target_session`;
- a catalog locator: a node with a `session` field and a `qname` (or `requirementId`) field; the target is the one node of that session with the same value. A `session` field alone names a whole session and is not followed (`no_target`): read that session with its own `pin_map`.

Each followed link adds one section: `## CrossSession hop=H kind=K session=S target=T`, then the target node's neighbourhood with the same `depth`, `relations` and `dir` (no LAW rows; `view` applies to your first read only). Each section's rows belong to the session named in its header.

Links not followed are listed `@FRONTIER: kind|session|target|reason`, so you know the result is incomplete:

- `hop_bound`: past `cross_hops`. Ask again with more hops, or start a `pin_map` in that session.
- `no_target`: a bare `session=` row.
- `not_reachable`: the session is not here, you may not read it, or (through the gateway) it is not your product's. This never means it is gone.
- `dangling`: the session is readable but the node is not in it.
- `cue_conflict`: the locator value names several nodes there.
- `fanout` (more than 16 links), `rows` (`max_rows` used up), `bytes` (256 KiB of sections).

The reply ends `@STAT: cross_session|followed=N|frontier=M|hops=H|rows=R`, and the whole reply stays within `max_rows`, so raise `max_rows` (at most 500) when you need more of the far side. `cross_hops=0` lists the links without following any. A cross-session read is not paged and does not combine with path mode. Without `cross_hops` nothing changes.

Through the gateway (front desk) the gateway makes every hop, by its record of which product owns which session; another product's session is never followed or confirmed.

### Session copy

Copy a live session to try a change on a side session without re-uploading the graph.

- MCP `session_copy(session=<source id>, caller=None)`. CLI `memnet session copy --from <source id> [--caller <id>]`.
- Reply (stdout): `@SESSION: <new id>|<expires_at>|<ttl_minutes>`, `@STAT: copied|<rows>|-`, `@STAT: nodes|<n>|-`, `@STAT: edges|<n>|-`. stderr: `MEMNET_SESSION=<new id>`. The source id is not echoed.
- The copy keeps nicknames, relations, tag map, caps, product label and ACL, and returns the same rows in the same order. It gets a fresh TTL (the source's `ttl_minutes`). After the copy the two sessions are independent; the source is untouched. No file is written.
- On failure nothing is registered.
- Refusals: `session_not_found`, `session_expired`, `limit_exceeded` (session cap; the source is never evicted), `acl_*` (you need `pin_map` on the source).

### External models and files (no ingest)

MemNet keeps no file readers. The codebase, PCBA and skills/rules ingests were removed in 1.0 (#375), and `ingest sysml` and `snap model` (MCP `ingest_sysml` and `snap_model`) in 1.0 (#377). A SysML tool maps its model to nodes and edges itself, opens a session with its own map and writes with `mutate`. For other files, read them yourself and `mutate` the nodes and edges you checked. Locators such as `path=` and `qname=` stay properties, not ids.

- Export: `memnet export pin-map` / `export_pin_map` writes a cue `pin_map` (or the empty-cue outline) as shaped GQL.

### Multi-agent / Multitask

When Multitask Mode or Task sub-agents are in play you **MUST** follow [`operations/multi-agent-sessions.md`](operations/multi-agent-sessions.md). One shared session id; the parent settles `TSK_*` / `USR_*`; workers `pin_map` from a real cue when a turn needs memory. **MUST NOT** use default in-process MCP for a shared graph: use TCP serve or streamable-http.

### Model host (prefix)

MemNet stays **shared working memory for agents**. It is not the structural model graph. Prefix is the host — not a README flip. Detail: [`application-notes/system/llm-system-dev-multitask.md`](application-notes/system/llm-system-dev-multitask.md).

- **`modelbasedPrj-*`**: **repo-based**. git `sysml-models/` is model SSOT. MemNet Snap / relatives are a cache. **MUST NOT** use SysMLEdge as model SSOT. This engine checkout is desk-based: the desk `memnet` is the truth and `sysml-models/` is its export only (never hand-edit; export PR after each Save; repo lags until it merges).
- **`SysMLEdgePrj-*`** and bound (`rev_status`: this `projectId`, `working_ssot=graph`): **SysMLEdge-based**. The SSOT graph is hosted by SysMLEdge. Read `ask` / `gql` / product `pin_map`; write `propose`. git `sysml-models/` is backup after human Save. Checkpoint model facts from the desk, not from tip MemNet `pin_map`. Operator README on that overlay states SysMLEdge-based.
- Two `pin_map` tools. MUST NOT substitute SysMLEdge `pin_map` for MemNet `pin_map` (or the reverse). Tip MemNet is campaign goldfish; tip≠face.
- **MUST NOT** invent `openProject` / `projectId` / upload-bind in this engine repo. Desk Save is human, not an agent finish.

### Tip MemNet access (operator service)

Keyed access to the tip MemNet MCP only. Get the endpoint and Bearer from your operator. Never print or store the Bearer.

- Call the tip MCP URL with `Authorization: Bearer <key>`. No Bearer, or a revoked one, is refused.
- Unauthenticated MemNet MCP on that public URL is off.
- Details: [`operations/tip-memnet-access-portal.md`](operations/tip-memnet-access-portal.md). The portal (`ops/tip_access_portal`) is not part of the `memnet-llm` wheel.

Endpoint, `/status` probe and admin flow are operator facts kept in the note above.

### Not available (do not call, do not simulate)

- Pin-map re-ingest. SysML v2 text export and round-trip are SysMLEdge's, not MemNet's.
- `rag_query`. Your host runs its own search and commits locators with `mutate`.
- Full ACL roles and `session_token`. CapsPolicy ACL applies only when enabled.
- `view=` grains other than `shell` / `interior`.
- Auto-emit of field formulas from `law` nodes.

### Two processes on one host (MN-REQ-06.3)

Run one `memnet serve` (TCP), then from another terminal:

```bash
memnet examples map | grep -v '^SCHEMA \(EDG\|PROXY\) ' > map.txt   # drop built-in kinds
memnet session open --map-file map.txt      # stderr: MEMNET_SESSION=mn_<masked>
memnet query pin-map --session "$SID" --kind TSK
```

TCP `memnet serve` (`127.0.0.1:18765`) is the Multitask / LAN fallback.

### Common failure modes

| Mistake | Fix |
|---------|-----|
| Whole-session read | Cue, then `pin_map` |
| `CREATE` when the pattern already matches | `MATCH ... SET`, or `MERGE` |
| `SET` / `DELETE` after CueConflict | Narrow the cue until one node matches |
| Settled but `recycle=persistent` | Set `delete_on_settle` on settle |
| New undeclared key refused `@ERR: limit_exceeded\|line_bytes <n>/<max> <TAG> nick=<nick>` | The key adds a column to every row of the tag and the named row would overflow. Shorten that row or drop the key |
| Ignoring stderr `@WRN:` | Read warnings (caps, staleness, TTL). In MCP they are also in the reply's `warnings` list |
| Layer / `@TAG` pipe / Tier A | GQL only: [`grammar/gql-wire-profile.md`](grammar/gql-wire-profile.md) |
| Unbounded tabular `MATCH` / `RETURN` as memory read | Shaped `pin_map` only |
| Chat or graph dump as handoff | Session id + cue; receiver runs `pin_map` |
| Every `pin_map` pasted into `messages` | Drop earlier maps; test logs stay outside |
| Truncated map treated as complete | Check for `## Truncation`; tighten the cue or raise `max_rows` (at most 500) |

### Minimal complete turn (MCP)

```text
# 0. Open once (keep the id)
r = session_open(map_lines=[
  "SCHEMA TSK ; fields=goal status recycle",
  "SCHEMA NPC ; fields=name status recycle",
])
sid = <session_id from r>        # pass session=sid below

# 1. Commit
mutate(session=sid, wire_lines=[
  "CREATE (:TSK {goal:'Negotiate with the guild', status:'in_progress', recycle:'persistent'})",
  "CREATE (:NPC {name:'Guild', status:'active', recycle:'persistent'})",
  "MATCH (b:NPC {name:'Guild'}), (t:TSK {goal:'Negotiate with the guild'}) CREATE (b)-[:seeks_help {note:'terms', recycle:'persistent'}]->(t)",
])

# 2. Recall
pin_map(session=sid, kind='TSK', depth=0, max_rows=8)
pin_map(session=sid, kind='TSK', locators=['goal=Negotiate with the guild'], depth=2, max_rows=30)

# 3. Later: settle
mutate(session=sid, wire_lines=[
  "MATCH (t:TSK {goal:'Negotiate with the guild'}) SET t.status = 'settled', t.recycle = 'delete_on_settle'",
])

# 4. Next turn: outline once, then pin from a seen cue
pin_map(session=sid)
pin_map(session=sid, kind='TSK')
```

### Application notes

Under `docs/application-notes/` (GQL wire). Index: [`docs/README.md`](README.md).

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

Multitask rules: [`multi-agent-sessions.md`](operations/multi-agent-sessions.md).

---

## Appendix A — CLI quick reference

- `memnet serve` — TCP daemon (`127.0.0.1:18765`). Every other command except `version`, `guide` and `examples` needs it unless `MEMNET_TEST_INLINE=1`.
- `memnet query pin-map --session <id> --kind TSK --depth 0 --max-rows 8` — seed nodes (add `--paged` to page the list).
- `memnet query pin-map --session <id> --kind TSK` — live pin map from a cue.
- `memnet mutate --session <id> --stdin` — GQL write.
- `memnet housekeep stats` · `memnet housekeep dangling` · `memnet housekeep prune dangling --apply`
- `memnet query follow --id P1` — follow a PROXY one hop.
- `memnet session copy --from <session id>` — see "Session copy".
- The server reads `--map-file` / `--path` files, so use absolute paths (a relative path resolves against the server's cwd: `@ERR: internal|FileNotFoundError`).
- `memnet guide --loose` — short cheat sheet (no serve needed).
- In-process stdio MCP needs no serve. Use serve or streamable-http for a graph shared across processes.

## Appendix B — Schema discovery

```bash
memnet examples map                          # a ready SCHEMA map (no serve)
memnet tagmap fields --tag TSK               # field order of one tag in the bundled example map (no --session)
memnet tagmap show --session "$SID"          # all tags of this session
memnet relations list --session "$SID"      # relation verbs of this session
```

Never guess field order. Copy property shapes from shaped `pin_map` output or the GQL profile.

---

Rules in one line: cue, then one live `pin_map`; write sparse changes with `mutate`; settle with `recycle`; drop earlier maps.
