# Daily news digest

Wire: GQL only ([`gql-wire-profile.md`](../../grammar/gql-wire-profile.md)). Loop: [`LLM-GUIDE.md`](../../LLM-GUIDE.md).

Use: a multi-stage RSS digest with session-scoped working memory. The graph is built during one run, queried for analysis and drives the final prose. Readers see Markdown or HTML, never wire lines. MemNet is not the published briefing.

Project files (sketch, `daily-news`): bridge `memnet_bridge.py`, schema `memnet_schema.txt`, orchestrator `generate.py`.

## 1. Purpose

The pipeline ingests about 100 articles a day, more than fits in context. MemNet gives you:

1. Articles as nodes and relationships as they arrive.
2. One `KYWD` node per keyword for the whole session. Reuse it.
3. Cross-article links through `:supports` / `:covers` / `:relates`.
4. Theme clusters (`CLU`) and narrative arcs (`SYN`) above the raw readings.
5. Bounded `pin_map` text for each LLM stage.

## 2. Stages

| Stage | MemNet role | LLM |
|-------|-------------|-----|
| Skeleton | `DAY`, `SEC`, per-article `ENT` / `SRC` / `THM` | No |
| 1: atomise | `KYWD` nodes and `supports` / `covers` / `relates` edges | Yes |
| Finalise | `THM -[:continues]->` and `FC` fact-check nodes | No |
| 2: analyse | `CLU`, then `SYN`; analyst reads the keyword map | Yes |
| 3, 4: prose | `pin_map` to graph context to news and investment prose | Yes |

## 3. Session setup

1. Open: `session_open(map_file='memnet_schema.txt', ttl=120)`. The map must declare every kind you write: `CFG KYWD ENT SRC THM DAY SEC CLU SYN FC CST`, with every property you set. Default TTL is 60 minutes; sessions are run-scoped, not an archive.
2. Same-day interrupt: `session_load` the snapshot. New calendar day: open fresh and seed.
3. Edge verbs `supports`, `covers`, `relates`, `reports`, `part_of`, `continues` are not in the default relation set. Pass `allow_new_relation=true` on the first `mutate` that uses each.

Minimal map for the snippets below (`memnet_schema.txt`; add every property you write):

```text
SCHEMA CFG ; fields=id corpus anchor version notes
SCHEMA KYWD ; fields=id hits
SCHEMA ENT ; fields=id kind code day status
SCHEMA SRC ; fields=id name url tier day
SCHEMA THM ; fields=id
SCHEMA DAY ; fields=id
SCHEMA SEC ; fields=id
SCHEMA CLU ; fields=id
SCHEMA SYN ; fields=id
SCHEMA FC ; fields=id
SCHEMA CST ; fields=id role name law
```

Seed (omit the default `recycle`):

```cypher
CREATE (c:CFG {id:'CFG01', corpus:'daily_news', anchor:'CFG01', version:3, notes:'knowledge_graph_digest'})
CREATE (:CST {id:'LAW_atomise', role:'rule', name:'atomise', law:'$tokens_only$'})
CREATE (:CST {id:'LAW_graph', role:'rule', name:'graph', law:'$relations_via_edges$'})
CREATE (:CST {id:'LAW_short', role:'rule', name:'short_term', law:'$session_scoped$'})
```

## 4. Ingest shapes

Lines without `CREATE` / `MATCH` are real `pin_map` output (trimmed, run on 0.21.2). `pin_map` omits the nickname `id` and edge ids, so match nodes on the observable properties shown. Write nodes as `CREATE (:KYWD {...})`. Write edges as `MATCH (a:ENT {id:'…'}), (b:KYWD {id:'…'}) CREATE (a)-[:supports {id:'…'}]->(b)`.

```cypher
(:KYWD {hits: 11})
(:KYWD {hits: 6})
(:ENT {kind: 'event', code: 'iran_war_live', day: '2026-06-12', status: 'active'})-[:supports]->(:KYWD {hits: 11})
(:THM)-[:covers]->(:KYWD {hits: 11})
(:KYWD {hits: 11})-[:relates]->(:KYWD {hits: 6})
(:SRC {name: 'nytimes', url: 'https://…', tier: 'tier1', day: '2026-06-12'})-[:reports]->(:ENT {kind: 'event', code: 'iran_war_live', day: '2026-06-12', status: 'active'})
(:ENT {kind: 'event', code: 'iran_war_live', day: '2026-06-12', status: 'active'})-[:part_of]->(:DAY)
(:SEC)-[:covers]->(:ENT {kind: 'event', code: 'iran_war_live', day: '2026-06-12', status: 'active'})
```

A node whose only property is `id` (`THM`, `DAY`, `SEC`) shows as a bare label such as `(:THM)`. The two `KYWD` rows differ only by `hits`, so cue with `keyword` or add a property you can see.

Rules: no sentences in properties (tokens and codes only). Relations are relationships, not id lists inside properties. Replace `https://…` with the real URL before writing.

## 5. Agent loop

Single agent: in-process MCP. Tool arg is `session`.

1. Open or load the session (section 3).
2. Write the skeleton: `DAY`, `SEC`, empty `ENT` shells.
3. Stage 1: the LLM returns keywords. Write `KYWD` nodes and edges with `mutate`. Do not use `add` or `update`.
4. Finalise: write continues edges and fact-check nodes.
5. Analyst: cue by keyword or cluster id (or `pin_map` `depth=0` for the seeds), then `pin_map`, then write `SYN`.
6. Editorial stages read `pin_map` slices. Never read the whole session.

At each read: no seed matches means skip `pin_map`. A truncation mark means the Shape is incomplete; narrow the cue.

## 6. Errors and pitfalls

| Case | Action |
|------|--------|
| `unknown_tag` | Add the kind to the map. Retry once |
| `unknown_relation` | Pass `allow_new_relation=true`. Retry once |
| `cue_conflict` | Add a locator. Retry once |
| `session_expired`, `session_not_found`, `no_session` | `session_load` (or open fresh); retry once |
| any other code | Stop. Report the code and the failing line |
| Prose in `KYWD` / `ENT` properties | Store tokens and codes only |
| `anchor=` | Use `pin_map` from a cue |
