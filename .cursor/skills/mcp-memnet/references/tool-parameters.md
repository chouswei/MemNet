# MemNet MCP — tool parameters

Tools return JSON text. Arg **`session`** (not `session_id`). SSOT: `parts/memnet-mcp/software/memnet_mcp/server.py`; `tests/test_agent_prose_audit.py` fails if this table and the registered tools differ. Each tool's docstring holds its full argument contract.

Optional extra HTTP `memnet-pi` is a human-machine path — not this cloud VM.

## Invoke order

1. `serve_status` — TCP only; skip under in-process
2. `session_open` — `map_file` or `map_lines`
3. Ego unknown: `pin_map(kind=..., depth=0, max_rows=N)` lists the seed nodes only
4. `pin_map` from a **cue**, only when the turn needs memory
5. `mutate` (`wire_lines`)
6. Optional: `session_save` / `export_pin_map` / `housekeep_stats`

SysML: MemNet keeps no SysML reader (#377); a SysML tool opens a session with its own map and writes with `mutate`. Envelope: [mcp-policy.md](mcp-policy.md). Map: [tool-grammar.md](tool-grammar.md).

## Tools

| Tool | Required | Optional | Notes |
|------|----------|----------|-------|
| `serve_status` | — | — | `{running, host, port, save_on_expire, expire_snapshot_dir_set}` |
| `serve_load_report` | — | — | Counts only: sessions, rows, bytes, rss, caps, free slots |
| `session_open` | `map_lines` **or** `map_file` | `ttl`, `seed_lines`, `allow_new_relation`, `stable_ids`, `unique`, `record`, `permanent`, `takeover` | A refused seed writes nothing: first error `seed_rolled_back` (`fix=allow_new_relation=true` when an unknown relation caused it). `record=ID` creates the record or attaches at its head (the map is then ignored); held record: `record_busy` unless `takeover`. `permanent` needs `record` |
| `session_declare` | — | `session`, `stable_ids`, `unique`, `record`, `permanent`, `caller`, `agent`, `reason`, `expect_rev` | Add stable ids, `KIND.prop` unique keys or a record (all one-way; needs persist), or set `permanent` true / false. None given: `@STAT: declared|{json}` |
| `session_list` | — | — | `@STAT: sessions|n/max` then live ids (named strata; not ANN; default max **1024**) |
| `session_close` | `session` | — | Close that id; does not dump \(S\) |
| `session_limits` | `session` | `caller` | TTL, caps in force (`session` / `process`) and usage |
| `session_set_limits` | `session` | `ttl`, `max_rows`, `max_bytes`, `caller` | All or nothing; `"default"` clears a cap; cap ≤ serve cap; below usage refuses |
| `session_save` | `file` | `session` | Snapshot |
| `session_copy` | `session` (the source) | `caller` | New id in `@SESSION` and `MEMNET_SESSION=`; `@STAT: copied`, `nodes`, `edges`; no file |
| `session_load` | `file` **or** `session` | `keep_id`, `ttl`, `revive` | Resume. Omit `file` + pass known `session` to load expire-dir `{sid}.snap` (`keep_id`). |
| `session_current` | — | `session` | |
| `pin_map` | cue: `kind` / `locators` / `keyword` / `cue` / empty outline | `depth`, `max_rows`, `view`, `paged`, `cursor`, `relations`, `dir`, `cross_hops`, `to` / `to_kind` / `to_locators` / `to_keyword`, `session`, `caller`, leftover `anchor`/`anchors` | The memory read. `depth=0` = seed node(s) only. `paged=true` / `cursor=` pages a cue's seed list or neighbourhood (page = `max_rows`): reply ends `@STAT: pin_map_cursor|<token>|-` (`-` = no more); same cue with the token. `relations` / `dir` filter the walk. `cross_hops=N` (0-3, #442) follows PROXY and `session=` + `qname=` locator links into other sessions: `## CrossSession` sections, `@FRONTIER` lines for links not followed, `@STAT: cross_session|...`; not paged. `to*` names the other end: one shortest path within `depth`. |
| `gql_read` | `query` | `session`, `caller`, `cursor`, `paged` | Bounded lookup (`MATCH … RETURN … LIMIT n`), beside `pin_map`, not the memory read. Back in #440 |
| `follow_proxy` | `id` (PROXY nickname) | `session`, `caller` | One hop: `follow\|ok` + node, `follow\|dangling\|reason=target_missing`, or `follow\|not_reachable` + `@FOLLOW:` |
| `mutate` | `wire_lines` | `allow_new_relation`, `session`, `caller`, `mission_id`, `lease`, `write_scope`, `durable`, `revive` | Product Commit. `durable=true`: reply only once on disk (serve with `MEMNET_PERSIST=full`) |
| `export_pin_map` | same cue family as `pin_map` | `out`, `view`, `session`, leftover `anchor`/`anchors` | Cue GQL write-out |
| `read_list` | — | `tag`, `active_only`, `where`, `session`, `as_of`, `caller` | Enumerate. `as_of=N` lists rows as at revision N (needs persist; ACL `pin_map`) |
| `history` | — | `from_rev`, `to_rev`, `writer`, `agent`, `kind`, `item`, `limit`, `offset`, `session`, `record`, `caller` | Who changed what, oldest first: `@STAT: history` line, then one `@OP:` per revision. `record` (instead of `session`) reads a record, attached or not. Needs persist; ACL `pin_map` |
| `changes` | `from_rev` | `to_rev`, `limit`, `offset`, `session`, `caller` | Net difference between two revisions (`to_rev` default newest): `@STAT: changes` line, then one `@CHANGE:` per node or edge. Needs persist; ACL `pin_map` |
| `housekeep_stats` | — | `session` | Caps |
| `session_acl_enable` | — | `session` | CapsPolicy opt-in |
| `session_acl_grant` | `caller` | `pin_map`, `mutate`, `write_scope`, `session` | |
| `session_acl_bind` | `mission_id`, `lease` | `session` | `lease` is `read` or `write`. No `caller` on bind |
| `add` | `wire_lines` | as `mutate` | leftover create-only façade, registered, not TARGET; prefer `mutate` |
| `query_walk` | `cue` | `anchor`, `depth`, `max_rows`, `session` | leftover hop debug, registered, not TARGET |

## Envelope (all except `serve_status`)

```json
{ "exit_code": 0, "stdout": "…", "stderr": "…", "session_id": "mn_…", "errors": [], "warnings": [] }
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
