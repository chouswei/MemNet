---
name: mcp-memnet
description: >-
  MemNet MCP tools: cue then pin_map, GQL mutate, session, ingest, snap_model,
  export_pin_map, reserve. Triggers: memnet mcp, MCP pin_map, MCP mutate,
  session_open, ingest_sysml, snap_model, export_pin_map, reserve, RSV.
metadata:
  pattern: tool-wrapper
  version: "7.3"
  domain: memnet
  product: memnet-llm==0.22.4
token_guardrails: |
  - Product read is pin_map from a cue (kind / locators / keyword / session). leftover anchor= is leftover.
  - Product write is mutate (CREATE/MERGE/SET/DELETE). leftover add/update / id:'NEW' are leftover façades.
  - Parse envelope stdout. Wire SSOT: memnet-format + docs/grammar/gql-wire-profile.md.
---

# MemNet MCP

**Use** MemNet via MCP. This checkout vendors the skill. Tool SSOT: `parts/memnet-mcp/software/memnet_mcp/server.py`. Wire: [memnet-format](../memnet-format/SKILL.md). Nest: [memnet-nested-sessions](../memnet-nested-sessions/SKILL.md). Hub: [memnet-use](../memnet-use/SKILL.md).

Package **0.22.4**. Arg **`session`** (the id), not `session_id` (envelope may still *return* `session_id`). Novel-writer is out of scope.

## Transport

| Role | How |
|------|-----|
| Single agent | In-process `memnet-mcp` (stdio); no serve |
| Shared / Multitask | TCP `:18765` or streamable-http; load [memnet-multitask](../memnet-multitask/SKILL.md) |

`serve_status` is a TCP probe. **Skip** it under default in-process.

## Agent loop

```text
session_open(map) → cue → pin_map → reason → mutate → pin_map
```

1. **Map** — `session_open` needs `map_file` or `map_lines` else `no_map`.
2. **Cue** — `kind` / `locators` (`qname=`, `path=`, `goal=`, …) / `keyword` / nickname `cue`. Use a real cue; empty cue = **session outline** (0.11), once at job start, not every turn. Ego unknown: `pin_map(..., depth=0, max_rows=…)` for the seeds, then `pin_map` from labels+props (`paged=true` pages a long seed list). Prefer one live `TSK_*`. When MATCH_L \(|Q|>1\), CueConflict — do not pick one root. A locator/keyword miss is CueMiss / Peak_L, not CueConflict.
3. **`pin_map`** — call only when the turn needs memory; one \(S\) per generate. MCP `session=` selects the stratum. Drop the prior map next turn. leftover `anchor=` / `anchors=` are leftover nicknames.
4. **`mutate`** — sparse GraphElement `CREATE` / `MATCH`…`SET`/`DELETE`. No leftover `id:'NEW'` mint. Under RSV pass `llm_id`.
5. Persist if needed: `session_save` (file; the only durable copy — the AgensGraph cabinet client is removed). Neo4j is retired. Expire-time save is opt-in (`MEMNET_SAVE_ON_EXPIRE`). Agents MUST NOT talk Bolt.

**MCP missing:** skip MemNet; plain Markdown only.

## Maps (this repo)

| Job | `map_file` |
|-----|------------|
| SysML ingest / Snap | `parts/common/memnet/memnet/examples/schema.sysml.example.txt` |
| Coding memory | `…/schema.coding.example.txt` |
| Codebase MOD/SYM (mutate) | `…/schema.codebase.example.txt` |
| Tech docs | `…/schema.techdocs.example.txt` |
| Skills / rules | `…/schema.skills.example.txt` |
| PCBA ATO | `…/schema.pcba.example.txt` |
| Game / toy | `…/schema.example.txt` — not SysML |

## Product tools

| Tool | Role |
|------|------|
| `session_open` | Map required |
| `session_list` | Live ids plus `@STAT: sessions|n/max` (named strata; not ANN; default max **1024**) |
| `session_close` | Close that id (SessionLifecycle; does not dump \(S\)) |
| `session_limits` / `session_set_limits` | Live TTL and row / byte caps (MN-REQ-05.6); `"default"` clears a cap; below usage refuses `limit_below_usage` |
| `session_save` / `session_load` / `session_current` | Snapshot / resume. `session_load(session=sid)` restores expire-dir snap |
| `session_copy` | Exact in-memory copy under a new id (MN-REQ-01.11); same reads, order included; source untouched; needs pin_map when ACL is on |
| `follow_proxy` | Follow a `PROXY` node one hop (`pin_map` / walks never follow); `ok`, `dangling`, or `not_reachable` + `@FOLLOW:` |
| `pin_map` | The one read, only when the turn needs memory, with a real cue. Empty q = outline (once at job start). `view=shell` is grain on a seed, not outline. `depth=0` = seeds only; `paged` / `cursor` page the seed list. `find`, `typed_walk`, `gql_read` removed in 1.0 (#376) |
| `mutate` | Product Commit |
| `snap_model` | One load tree → catalog + interiors (`session=` + `qname=`). Look: nested-sessions |
| `ingest_sysml` | Path-B SysML locators into **this** session (1→1). Not Snap. Not export. (`ingest_codebase` / `ingest_pcba` / `ingest_skills` were removed in 1.0, #375) |
| `export_pin_map` | Write out a cue `pin_map` as GQL. Not ingest. Not Absorb. Not `.sysml` reverse |
| `import_slice` | Absorb a **slice** (not a whole \(S\)) |
| `reserve` / `extend` / `release` | RSV; pass `llm_id` on mutate |
| `read_list` | Enumerate by kind / where |
| `housekeep_stats` | Caps |
| `session_acl_enable` / `session_acl_grant` / `session_acl_bind` | CapsPolicy **opt-in** (off by default). Not full `session_token` modes |

## leftover (do not teach as product)

| Name | Status |
|------|--------|
| `add` / `update` | leftover façades; still registered. Prefer **`mutate`**. Path-B `session_open` seed still uses leftover `add` internally |
| `query_walk` | leftover hop debug |
| `anchor=` / `--anchor` | leftover nickname |
| `read_get` | **not** on this MCP |
| `id:'NEW'` | leftover mint; not product Commit |

Args: [references/tool-parameters.md](references/tool-parameters.md). Policy: [references/mcp-policy.md](references/mcp-policy.md). Map: [references/tool-grammar.md](references/tool-grammar.md).

## MUST NOT

- `rag_query` / ANN of \(S\) / dump \(S\) / stack \(N\) nested maps in one generate.
- Invent ids already on the map. Pipe `@TAG` / Layer / TOON as agent I/O.
- Treat ingest as pin-map export or as `.sysml` reverse.
- Restore novel-writer tools.
