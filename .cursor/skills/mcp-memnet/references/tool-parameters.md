# MemNet MCP — tool parameters

Product **`memnet-llm` 0.22.4**. Tools return JSON text. Arg **`session`** (not `session_id`). SSOT: `parts/memnet-mcp/software/memnet_mcp/server.py`.

Optional extra HTTP `memnet-pi` is a human-machine path — not this cloud VM.

## Invoke order

1. `serve_status` — TCP only; skip under in-process
2. `session_open` — `map_file` or `map_lines`
3. Ego unknown: `pin_map(kind=..., depth=0, max_rows=N)` lists the seed nodes only
4. `pin_map` from a **cue**, only when the turn needs memory
5. `mutate` (`wire_lines`; `llm_id` under RSV)
6. Optional: `session_save` / `export_pin_map` / `housekeep_stats`

Path-B: `ingest_*` into the current session. Catalog Snap: `snap_model`. Join a slice: `import_slice`. Envelope: [mcp-policy.md](mcp-policy.md). Map: [tool-grammar.md](tool-grammar.md).

## Tools

| Tool | Required | Optional | Notes |
|------|----------|----------|-------|
| `serve_status` | — | — | `{running, host, port, save_on_expire, expire_snapshot_dir_set}` |
| `session_open` | `map_lines` **or** `map_file` | `ttl`, `seed_lines`, `allow_new_relation` | SysML map: `schema.sysml.example.txt`. A refused seed writes nothing: first error `seed_rolled_back` (`fix=allow_new_relation=true` when an unknown relation caused it) |
| `session_list` | — | — | `@STAT: sessions|n/max` then live ids (named strata; not ANN; default max **1024**) |
| `session_close` | `session` | — | Close that id; does not dump \(S\) |
| `session_limits` | `session` | `caller` | TTL, caps in force (`session` / `process`) and usage |
| `session_set_limits` | `session` | `ttl`, `max_rows`, `max_bytes`, `caller` | All or nothing; `"default"` clears a cap; cap ≤ serve cap; below usage refuses |
| `session_save` | `file` | `session` | Snapshot |
| `session_copy` | `session` (the source) | `caller` | New id in `@SESSION` and `MEMNET_SESSION=`; `@STAT: copied`, `nodes`, `edges`; no file |
| `session_load` | `file` **or** `session` | `keep_id`, `ttl` | Resume. Omit `file` + pass known `session` to load expire-dir `{sid}.snap` (`keep_id`). |
| `session_current` | — | `session` | |
| `pin_map` | cue: `kind` / `locators` / `keyword` / `cue` / empty outline | `depth`, `max_rows`, `view`, `paged`, `cursor`, `session`, `caller`, leftover `anchor`/`anchors` | The one read. `depth=0` = seed node(s) only. `paged=true` / `cursor=` pages a cue's seed list (page = `max_rows`): reply ends `@STAT: pin_map_cursor|<token>|-` (`-` = no more); same cue with the token; `bad_cursor` / `cursor_mismatch` / `stale_cursor` |
| `follow_proxy` | `id` (PROXY nickname) | `session`, `caller` | One hop: `follow\|ok` + node, `follow\|dangling\|reason=target_missing`, or `follow\|not_reachable` + `@FOLLOW:` |
| `mutate` | `wire_lines` | `allow_new_relation`, `session`, `llm_id`, `rid`, `caller`, `mission_id`, `lease`, `write_scope`, `durable` | Product Commit. `durable=true`: reply only once on disk (serve with `MEMNET_PERSIST=full`) |
| `snap_model` | `root` | `map_file`, `max_nodes`, `max_edges`, `max_files`, `ttl` | Catalog + interiors |
| `ingest_sysml` | `path` | `max_nodes`, `max_edges`, `max_files`, `root`, `dry_run`, `session` | 1 path → this session |
| `ingest_codebase` / `ingest_pcba` / `ingest_skills` | `path` | same family | Locator pins |
| `export_pin_map` | same cue family as `pin_map` | `out`, `view`, `session`, leftover `anchor`/`anchors` | Cue GQL write-out |
| `import_slice` | `from_session`, leftover nick `anchors` | `depth`, `max_rows`, `view`, `session`, leftover `id_policy` | Slice Absorb |
| `reserve` | leftover nick `anchor`, `llm_id` | `depth`, `ttl_s`, `session` | RSV |
| `extend` / `release` | `llm_id` | `rid` or leftover nick, `session` | |
| `read_list` | — | `tag`, `active_only`, `where`, `session` | Enumerate |
| `housekeep_stats` | — | `session` | Caps |
| `session_acl_enable` | — | `session` | CapsPolicy opt-in |
| `session_acl_grant` | `caller` | `pin_map`, `mutate`, `write_scope`, `session` | |
| `session_acl_bind` | `mission_id`, `lease` | `session` | `lease` is `read` or `write`. No `caller` on bind |

leftover façades (registered, not TARGET): `add`, `update`, `query_walk`. **No** `read_get`. leftover `id_policy` on import is leftover.

## Envelope (all except `serve_status`)

```json
{ "exit_code": 0, "stdout": "…", "stderr": "…", "session_id": "mn_…", "errors": [] }
```

Parse **`stdout`**. Join `wire_lines` with `\n`.

## Environment

| Variable | Purpose |
|----------|---------|
| `MEMNET_MCP_TRANSPORT` | `tcp` when sharing a serve graph |
| `MEMNET_SERVE_HOST` / `MEMNET_SERVE_PORT` | Serve bind (library default `127.0.0.1:18765`) |
| `MEMNET_SESSION` | Default session after open/load |
| `MEMNET_NEO4J_*` | Retired (#187). Ignored. Engine starts |

## wire_lines (product)

```cypher
CREATE (t:TSK {goal:'Clear warehouse', status:'in_progress'})
MATCH (t:TSK {goal:'Clear warehouse'}) SET t.status = 'settled', t.recycle = 'delete_on_settle'
```
