# Application notes

How to **use** MemNet (not engine internals). Folders: `system/` (repos, SysML, builder), `domains/` (worked domains), `examples/` (InvAmp). Index: [`../README.md`](../README.md).

- Product shape: [`../SHAPE.md`](../SHAPE.md).
- **Dialect:** openCypher-shaped **GQL**. Read with shaped `pin_map`; write with `mutate`: [`../grammar/gql-wire-profile.md`](../grammar/gql-wire-profile.md). Package `memnet-llm==0.22.5`.
- Playbook: [`../LLM-GUIDE.md`](../LLM-GUIDE.md). Decision: [`../adr/ADR-001-gql-agent-wire.md`](../adr/ADR-001-gql-agent-wire.md). Versions: [`../ROADMAP.md`](../ROADMAP.md). Changelog: [`../../CHANGELOG.md`](../../CHANGELOG.md).
- Worked GQL example: [`examples/inverting-amplifier-gql-case-study.md`](examples/inverting-amplifier-gql-case-study.md).
- Only if a `pin_map` emit looks clipped or conflicted: [`../operations/honesty-c-wire-audit.md`](../operations/honesty-c-wire-audit.md).

Note bodies teach GQL. Do **not** use Layer, Tier A or the line codec as agent wire. Do **not** use `add`, `--anchor`, `anchor=` or `id:'NEW'` (legacy; use `pin_map` and `mutate`).

## Shared contract (every note)

MemNet is **mission working memory**: a named session, a bounded `pin_map` result (the **Shape**) and gated writes. Chat is never the source of truth (SSOT). Corpus RAG belongs to the host (locators only), not the session.

| MUST | MUST NOT |
|------|----------|
| `session_open` with `SCHEMA` lines covering every kind you mutate (`map_file` / `map_lines`) | Use `schema.example.txt` unless that is the domain |
| Cue, then `pin_map` by labels + observable properties or keyword. Skip `pin_map` if a cued seed is empty. A cue matching more than one seed emits a `## CueConflict` mark (`mutate` refuses `@ERR: cue_conflict`): add locators until one node matches. Drop prior maps from the prompt. Empty cue = session outline (not `view=shell`) | Dump the session; stuff every map into `messages`; use `rag_query` or ANN on the session; use Neo4j/Bolt as the agent loop |
| Write with `mutate` (`CREATE`, `MATCH … SET`). Store locators as properties. Identity is the graph element | Silent MERGE-by-name; treat the nickname `id` or `hid` as identity |
| Treat `pin_map` emit as labels + observable properties only (`SHAPE_DROP_KEYS` drops `hid`, `_memnet_hid`, `elementId`; nickname `id` stays off the wire) | Copy `hid`, `_memnet_hid`, `elementId` or nickname `id` from an emit as identity |
| MCP tool arg `session` | Tool arg `session_id` (the JSON envelope still *returns* `session_id`) |
| In-process MCP for a single agent | In-process MCP under Multitask (use TCP, IPC or streamable-http) |
| Keep load-bearing kinds (`FND`, checklist, fundamentals) in the Shape: drop news, tighten the cue, narrow the scope, or raise `max_rows`. Engine caps are hard rejects: change cue, filter or scope | Hard-truncate a Shape so load-bearing kinds drop; soften an engine cap |
| When a cap (`max_rows`, hop, budget) clips the emit, expect an explicit **truncation mark** on the wire. Treat that Shape as **incomplete** | Ignore a truncation mark; rely on stderr `@WRN:` alone; claim a complete extract from a clipped Shape |

Kinds not in the open map fail `unknown_tag`: add `SCHEMA` lines first. Bundled maps: `parts/common/memnet/memnet/examples/schema.*.example.txt`.

## Notes

| Note | Role | Default map |
|------|------|-------------|
| [`examples/inverting-amplifier-gql-case-study.md`](examples/inverting-amplifier-gql-case-study.md) | InvAmp through the GQL wire (`CST_*` locators as properties) | `SCHEMA CST` + `TSK` in `map_lines` (no bundled circuit map) |
| [`examples/inverting-amplifier-memnet.md`](examples/inverting-amplifier-memnet.md) | InvAmp maths SSOT (not wire teaching) | — |
| [`llm-circuit-schematic.md`](domains/llm-circuit-schematic.md) | Schematic / s-domain | as GQL case study |
| [`llm-nodal-analysis-formulas.md`](domains/llm-nodal-analysis-formulas.md) | Node method | as GQL case study |
| [`llm-sysml-v2-modeling.md`](system/llm-sysml-v2-modeling.md) | SysML work, single agent; sub-unit in a separate session | the SysML tool's own map plus `schema.coding.example.txt` (no bundled SysML map, #377) |
| [`llm-system-dev-multitask.md`](system/llm-system-dev-multitask.md) | Multitask in `modelbasedPrj-*` (repo-based) or `SysMLEdgePrj-*` (SysMLEdge-based) | SysML tool's own map + coding (+ codebase / PCBA / skills maps) |
| [`llm-unsync-checkpoint-pipeline.md`](system/llm-unsync-checkpoint-pipeline.md) | Unsync waves: roles, Bind, checkpoints | as multitask |
| [`llm-software-development.md`](system/llm-software-development.md) | Multi-turn coding memory | `schema.coding.example.txt`; locators via `mutate` |
| [`llm-tech-docs-decomposition.md`](domains/llm-tech-docs-decomposition.md) | Manual / SCPI atomisation | `schema.techdocs.example.txt` |
| [`llm-daily-news.md`](domains/llm-daily-news.md) | RSS digest pipeline | project `memnet_schema.txt` (list `KYWD` / `ENT` / …) |
| [`llm-mud.md`](domains/llm-mud.md) | Multiplayer MUD | project world map (`ROM` / `CHR` / `OBJ` / …); shared serve |
| [`llm-build-on-memnet.md`](system/llm-build-on-memnet.md) | Builders only: write a custom MCP or skill pack. Agents doing normal work skip it | — |
