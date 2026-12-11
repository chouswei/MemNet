# LLM software development

> **Dialect:** GQL only — [`docs/grammar/gql-wire-profile.md`](../../grammar/gql-wire-profile.md). Do **not** teach Layer / Tier A. Wire shapes: [`examples/inverting-amplifier-gql-case-study.md`](../examples/inverting-amplifier-gql-case-study.md).

Multi-turn coding memory. Keep task scope, verified symbol locators, user constraints and open decisions in MemNet. Each turn, `pin_map` a small slice instead of pasting paths into chat.

Chart links are relationship types (`:defines`, `:implements`, …) between nodes. Electrical ports / bind: [`llm-circuit-schematic.md`](../domains/llm-circuit-schematic.md). Related skill: [`.cursor/skills/mcp-memnet/`](../../../.cursor/skills/mcp-memnet/) (`coding-memory.md`). SysML as SSOT: [`llm-sysml-v2-modeling.md`](llm-sysml-v2-modeling.md) (same two token laws).

## 1. Sources of truth

| Source | Role |
|--------|------|
| grep / LSP | Truth on disk this turn |
| git | Code history |
| Host index (Cursor etc.) | May propose locators. Verify with grep/LSP before `mutate`. Chunks never enter MemNet. Do not call `rag_query` on `memnet-mcp` |
| MemNet | Cross-turn task state and **verified** atoms: active `TSK`, touched `MOD`, confirmed `SYM`, open `DEC`, user constraints `USR` |

Design: [`memnet-host-search-nest.md`](../../extras/memnet-host-search-nest.md).

| Store in graph | Do not store |
|----------------|--------------|
| Repo metadata + version | Branch lists, env vars |
| Repo-relative `MOD.path`, summary ≤6 words | Whole file contents |
| `SYM` name, path, line hint, signature ≤40 chars | Function bodies |
| `USR` distilled user constraints | Chat transcript |
| `DEC` pending API/design forks | Assumptions without a row |
| Relations `:defines`, `:calls`, `:tests`, `:implements`, `:owns` | Unverified grep guesses |

## 2. Turn loop

Call `pin_map` only when the turn needs memory.

- Cue with `kind`, `locators` or `keyword`. An empty cue returns a session outline: use it once at job start.
- Drop prior map rows from the prompt. Keep env blobs in chat.
- MCP arg is `session`. In-process MCP is for one agent; to share a graph use serve ([`llm-system-dev-multitask.md`](llm-system-dev-multitask.md)).

1. **Read** — `pin_map(kind='TSK', locators=[…], depth=2)` for the live `TSK` (optional `view=shell` on that seed).
2. **Verify** — grep or LSP on disk. Re-check `SYM.line` before editing.
3. **Edit** — change source files. Code lives in git, not the graph.
4. **Capture** — user constraints → `USR`; open forks → `DEC`.
5. **Persist** — `mutate` for MOD / SYM / USR / DEC rows and relationships; refresh `SYM.line`. Do not use `add` / `update` (legacy).
6. **Loop** — settle the `TSK` when done; start the next mission on a new `TSK`.
7. **On error** — if `exit_code != 0`, read `errors[0]`:

| Code | Action |
|------|--------|
| `cue_conflict` (`mutate` match >1 node; `pin_map` shows `## CueConflict` in stdout, exit 0) | Add locators until one node matches; retry once |
| `unknown_relation` | Use an existing relation type, or pass `allow_new_relation=true` once |
| `unknown_tag` | Add the kind's `SCHEMA` line to the session map; retry once |
| `present_on_mutate` | You sent a display line. Send `CREATE` / `MATCH … SET` (§3) |
| `session_expired` | Detail `snap_available`: `session_load`, retry once. `snap_missing`: report, do not reopen |
| `no_session` | Pass `session` (MCP) or `--session` (CLI); retry once |
| `serve_required` | Serve is not running. Start it or report; do not loop |
| any other code | Stop. Report the code and the failing line |

## 3. Schema and write forms

| Label | Properties |
|-------|------------|
| `:CFG` | `id`, `repo`, `anchor`, `version`, `notes` |
| `:MOD` | `id`, `path`, `summary`, `status`, `recycle` |
| `:SYM` | `id`, `name`, `kind`, `path`, `line`, `signature`, `status`, `recycle` |
| `:TSK` | `id`, `goal`, `anchor`, `status`, `recycle` |
| `:USR` | `id`, `topic`, `content`, `status`, `recycle` |
| `:DEC` | `id`, `task`, `question`, `options`, `chosen`, `recycle` |

Relation = bare node ids plus a relationship type. Do not invent ports on `MOD` / `SYM` to force `:bind`.

Real `pin_map` output for the `SYM` rows written below (trimmed, run on 0.21.2). `pin_map` omits the nickname `id`, so match on the observable properties shown:

```cypher
(:SYM {name: 'session_load', kind: 'fn', path: 'parts/common/memnet/memnet/cli.py', status: 'active'})
(:SYM {name: 'session_load', kind: 'fn', path: 'parts/memnet-mcp/software/memnet_mcp/server.py', line: 304, signature: 'async def session_load(...)', status: 'active'})
(:SYM {name: 'session_load', kind: 'fn', path: 'parts/memnet-mcp/software/memnet_mcp/server.py', line: 304, signature: 'async def session_load(...)', status: 'active'})-[:implements]->(:SYM {name: 'session_load', kind: 'fn', path: 'parts/common/memnet/memnet/cli.py', status: 'active'})
```

Write with:

```cypher
CREATE (:TSK {id:'TSK_mcp_session_load', goal:'Expose session_load on memnet-mcp', status:'in_progress'})
CREATE (:SYM {id:'SYM_mcp_session_load', name:'session_load', kind:'fn', path:'parts/memnet-mcp/software/memnet_mcp/server.py', line:304, signature:'async def session_load(...)', status:'active'})
MATCH (a:SYM {id:'SYM_mcp_session_load'}), (b:SYM {id:'SYM_cli_session_load'}) CREATE (a)-[:implements {note:'wraps_cli'}]->(b)
CREATE (:DEC {id:'DEC_mcp_keep_id', task:'TSK_mcp_session_load', question:'keep_id default on session_load', options:'true / false', chosen:true, recycle:'delete_on_settle'})
```

Create both `SYM` nodes before the `MATCH … CREATE` edge.

## 4. Coding rules

- CODE01: grep/LSP before the first `SYM` row.
- CODE02: after every edit, `mutate` `MATCH (s:SYM {id:'…'}) SET s.line = <n>`.
- CODE03: store path + line + signature, not file text.
- CODE04: one `in_progress` `TSK` per session.
- MEMNET01: wrap the existing CLI; do not reimplement it.

`pin_map` may show engine `LAW01`… rows from the session seed. They are engine invariants: do not copy or edit them.

## 5. MCP turn sketch

```text
pin_map(kind="TSK", locators=["goal=Expose session_load on memnet-mcp"], session="mn_<masked>")
mutate(wire_lines=[
  "CREATE (:SYM {id:'SYM_mcp_session_load', name:'session_load', kind:'fn', path:'parts/memnet-mcp/software/memnet_mcp/server.py', line:304, signature:'async def session_load(...)', status:'active'})",
  "CREATE (:SYM {id:'SYM_cli_session_load', name:'session_load', kind:'fn', path:'parts/common/memnet/memnet/cli.py', status:'active'})",
  "MATCH (a:SYM {id:'SYM_mcp_session_load'}), (b:SYM {id:'SYM_cli_session_load'}) CREATE (a)-[:implements {note:'wraps_cli'}]->(b)",
], session="mn_<masked>")
mutate(wire_lines=[
  "MATCH (t:TSK {id:'TSK_mcp_session_load'}) SET t.status = 'settled', t.recycle = 'delete_on_settle'",
], session="mn_<masked>")
```

Never paste a real session id into docs or PRs; write `mn_<masked>`.

## Related

- [`llm-system-dev-multitask.md`](llm-system-dev-multitask.md) — Multitask and shared session
- [`../../grammar/gql-wire-profile.md`](../../grammar/gql-wire-profile.md) — GQL wire SSOT
- [`../../LLM-GUIDE.md`](../../LLM-GUIDE.md) Appendix A — CLI quick reference
