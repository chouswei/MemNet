# MCP tools ↔ MemNet GQL wire

SSOT: `parts/memnet-mcp/software/memnet_mcp/server.py`. Product **0.22.8**. Wire: [memnet-format](../../memnet-format/SKILL.md); `docs/grammar/gql-wire-profile.md`.

Envelope JSON is transport. **`stdout` / `wire_lines`** carry GQL. `serve_status` is the only non-envelope JSON.

| Tool | Purpose | Wire |
|------|---------|------|
| `session_open` | Map + optional seed | `SCHEMA …`; optional CREATE seed |
| `session_list` | Live ids + `sessions|n/max` | text |
| `session_close` | Close that id | `@SESSION: …|closed` |
| `pin_map` | The one read | shaped subgraph (real cue; empty q = outline, once at job start; `depth=0` = seeds only; `paged` / `cursor` page the seed list) |
| `mutate` | Product Commit | CREATE / MERGE / SET / DELETE |
| `export_pin_map` | Cue map write-out | shaped GQL; not Absorb |
| `read_list` | Enumerate | rows |

leftover: `add`/`update` (façades), `query_walk`. **No** `read_get`. leftover `anchor=` is leftover.

| Situation | Tool |
|-----------|------|
| This turn's Shape | `pin_map` from cue |
| Create / patch | `mutate` |
| Nested interior | `pin_map(session=…)` on a session the caller opened; see [memnet-nested-sessions](../../memnet-nested-sessions/SKILL.md) |

MemNet keeps no SysML reader (#377): a SysML tool maps its model to nodes and edges itself, opens a session with its own map and writes with `mutate`.
