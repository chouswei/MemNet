# Multiplayer MUD

Wire: GQL only ([`gql-wire-profile.md`](../../grammar/gql-wire-profile.md)).

Use: a multiplayer text MUD whose shared world graph lives in MemNet. Sample world: Lewis Carroll's *Alice's Adventures in Wonderland* (public domain). Exits and containment are relationships (`:exit`, `:contains`, `:located`). Read with `pin_map` from the player's current `ROM`.

The shared world needs `memnet serve` or streamable-http. In-process MCP is single-agent only.

| Side | Job | LLM |
|------|-----|-----|
| Server MUD agent | Active rooms, ticks, NPC movement, combat maths, quest state | Optional (usually rules only) |
| Client player agent | `pin_map` (or receive a delta), write room prose | Yes |

The two sides do not talk to each other. A gateway moves shaped graph rows, never prose. No sentences in graph rows: the client writes room descriptions and dialogue from `pin_map` data.

## 1. Session setup

Open the world session with a map that declares every kind you write, with every property you set. Kinds used here: `REG ROM LORE CHR OBJ QST BEAT EVT BOND CST`.

Minimal map for the snippets below (add every property you write):

```text
SCHEMA ROM ; fields=id key zone flags
SCHEMA CHR ; fields=id name kind cur size status
SCHEMA OBJ ; fields=id name kind code
SCHEMA BEAT ; fields=id key kind recycle
SCHEMA EVT ; fields=id kind actor room when recycle
SCHEMA CST ; fields=id role name law
SCHEMA REG ; fields=id
SCHEMA LORE ; fields=id
SCHEMA QST ; fields=id
SCHEMA BOND ; fields=id
```

Verbs `exit`, `located`, `active` are not in the default relation set (`contains` is). Pass `allow_new_relation=true` on the first `mutate` that uses each.

Sessions expire after 60 minutes by default. For a long game open with `ttl=<minutes>` or call `session_save` periodically.

## 2. Tiers

| Tier | Examples | Recycle |
|------|----------|---------|
| Persistent world | `ROM`, `OBJ`, exits, lore | default (persistent) |
| Soft state | NPC location, quest flags | persistent until changed |
| Beat / event | `BEAT`, `EVT` | default while live; set `delete_on_settle` when done |

## 3. Shapes

Lines without `CREATE` / `MATCH` are real `pin_map` output (trimmed, run on 0.21.2). `pin_map` omits the nickname `id` and edge ids and edge properties such as `note`, so match nodes on the observable properties shown. Write nodes as `CREATE (:ROM {...})`. Write edges as in section 4.

```cypher
(:ROM {key: 'hall_of_doors', zone: 'underground', flags: 'lit'})
(:ROM {key: 'hall_of_doors', zone: 'underground', flags: 'lit'})-[:exit]->(:ROM {key: 'long_hall', zone: 'underground', flags: 'lit'})
(:ROM {key: 'hall_of_doors', zone: 'underground', flags: 'lit'})-[:exit]->(:ROM {key: 'garden', zone: 'surface', flags: 'lit'})
(:ROM {key: 'hall_of_doors', zone: 'underground', flags: 'lit'})-[:contains]->(:OBJ {name: 'drink_me', kind: 'bottle', code: 'shrink'})
```

Domain rules, stored as `CST` nodes with `role:'rule'`:

```cypher
(:CST {role: 'rule', name: 'no_sentences', law: '$break_to_nodes_edges$'})
(:CST {role: 'rule', name: 'cue_room', law: '$cue_rom_or_plr$'})
(:CST {role: 'rule', name: 'no_prose', law: '$client_generates_descriptions$'})
(:CST {role: 'rule', name: 'validate_exit', law: '$exit_edge_must_exist$'})
```

Reading all four rules with `role=rule` starts the reply with `## CueConflict |Q|=4`; the rows are still returned.

## 4. Wonderland seed (abbreviated)

```cypher
CREATE (r1:ROM {id:'ROM01', key:'riverbank', zone:'surface', flags:'lit'})
CREATE (r2:ROM {id:'ROM02', key:'rabbit_hole', zone:'surface', flags:'dark'})
CREATE (r3:ROM {id:'ROM03', key:'long_hall', zone:'underground', flags:'lit'})
CREATE (alice:CHR {id:'PLR01', name:'Alice', kind:'plr', cur:10, size:'norm', status:'idle'})
CREATE (rabbit:CHR {id:'NPC02', name:'White_Rabbit', kind:'npc', cur:8, size:'norm', status:'idle'})
CREATE (bottle:OBJ {id:'OBJ01', name:'drink_me', kind:'bottle', code:'shrink'})
MATCH (a:ROM {id:'ROM01'}), (b:ROM {id:'ROM02'}) CREATE (a)-[:exit {note:'south'}]->(b)
MATCH (b:ROM {id:'ROM02'}), (c:ROM {id:'ROM03'}) CREATE (b)-[:exit {note:'down'}]->(c)
MATCH (p:CHR {id:'PLR01'}), (a:ROM {id:'ROM01'}) CREATE (p)-[:located]->(a)
MATCH (n:CHR {id:'NPC02'}), (a:ROM {id:'ROM01'}) CREATE (n)-[:located]->(a)
```

## 5. Beats

Client look: `pin_map(kind='ROM', locators=['key=rabbit_hole'], session=...)`. Write prose from keys, flags and edges. Do not use `pin_map(anchor=ROM02)`.

Go south (Alice at ROM01). Keep one `:located` edge per actor:

```cypher
MATCH (p:CHR {id:'PLR01'}) SET p.status = 'moving'
MATCH (p:CHR {id:'PLR01'})-[e:located]->() DELETE e
MATCH (p:CHR {id:'PLR01'}), (r:ROM {id:'ROM02'}) CREATE (p)-[:located]->(r)
```

Server tick (rabbit flees):

```cypher
CREATE (bt:BEAT {id:'BT01', key:'rabbit_chase', kind:'pursuit'})
CREATE (ev:EVT {id:'EVT01', kind:'flee', actor:'NPC02', room:'ROM01', when:'late'})
MATCH (n:CHR {id:'NPC02'}) SET n.status = 'fled'
MATCH (n:CHR {id:'NPC02'})-[e:located]->() DELETE e
MATCH (n:CHR {id:'NPC02'}), (r:ROM {id:'ROM02'}) CREATE (n)-[:located]->(r)
MATCH (rom:ROM {id:'ROM01'}), (bt:BEAT {id:'BT01'}) CREATE (rom)-[:active]->(bt)
```

Settle the beat when it is done (separate `mutate`):

```cypher
MATCH (bt:BEAT {id:'BT01'}) SET bt.recycle = 'delete_on_settle'
MATCH (ev:EVT {id:'EVT01'}) SET ev.recycle = 'delete_on_settle'
```

A record that carries `recycle='delete_on_settle'` is hidden from `pin_map` as soon as it has that value (checked: a `BEAT` created with it never shows). So create beats with the session default and set it only on settle. Do not re-create a settled record. To keep a record visible, leave `recycle` at the default.

## 6. Agent loop

Tool arg is `session`. Shared world = TCP or HTTP.

1. Server: cue active rooms, `pin_map`, apply tick rules, write deltas with `mutate`. Do not use `add` or `update`.
2. Client: cue the player's `ROM` / `CHR`, `pin_map`, write prose only.
3. When a beat is done, settle it (`recycle=delete_on_settle`).
4. Never put room descriptions in `ROM` properties.

At each read: no seed matches means skip `pin_map`. A truncation mark means the Shape is incomplete; narrow the cue.

## 7. Errors and pitfalls

| Case | Action |
|------|--------|
| `unknown_tag` | Add the kind to the map. Retry once |
| `unknown_relation` | Pass `allow_new_relation=true`. Retry once |
| `cue_conflict` | Add a locator. Retry once |
| `session_expired`, `session_not_found`, `no_session` | `session_load` (or open fresh); retry once |
| any other code | Stop. Report the code and the failing line |
| Prose in graph rows | Client writes it from keys |
| `query warm` or `anchor=` | `pin_map` from a cue (`kind` / `locators` / `cue`) |
| Exit written without an edge | Check the `:exit` edge exists first |
