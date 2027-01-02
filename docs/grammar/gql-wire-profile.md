# GQL wire profile (MemNet agent teach)

**Status:** **M2 shipped** (engine/MCP GQL accept + shaped `pin_map` emit). **M1 SSOT** for conventions remains this file.  
**Teach cut (2026-08-19):** GraphElement is identity. `CREATE ()` is legal; `properties()` MAY be empty. Later MATCH/MERGE = labels + properties; an edge is type + end elements. Optional property `id` = nickname only. Hidden store handle (`elementId`-style) is **not** a property, **not** on the wire, **not** a business key. **MUST NOT** invent a replacement application store key. Breaking teach, not a 0.9 Python patch, not a 1.0 SemVer gate. **0.9 leftover invented store:** `leftover_by_id` / `leftover_id_first` / `leftover_NEW_mint` / `leftover_MERGE_by_id` / `leftover_allocate_from_locator` / `leftover_ingestIsIdRule`.  
**Grammar SSOT:** vendored official [`openCypher.bnf`](openCypher.bnf) (Apache-2.0; [`NOTICE-openCypher.md`](NOTICE-openCypher.md)). Spelling/identity only — not TCK compliance, not a second accept path.  
**Audience:** product developers; M3 in-repo playbook / app-note authors. (User-pack skill migration is separate — see §6.)  
**Brand:** MemNet (Net of Memory). **Dialect:** **GQL only** (openCypher-shaped, AgensGraph-compatible).  
**Decision:** [`../adr/ADR-001-gql-agent-wire.md`](../adr/ADR-001-gql-agent-wire.md) — **superseded on Layer:** user directed **no Layer / Tier A** as agent wire or accept path; see ADR supersession note.  
**British English.** ASCII ids.

**Pointer chain:** product shape [`../SHAPE.md`](../SHAPE.md) → ADR-001 → **this file** → `sysml-models/`. The **M2.5** durable store client (0.7) is removed; see [`../cabinet/README.md`](../cabinet/README.md).

---

## 0. Product locks (M1)

| Lock | Rule |
|------|------|
| **One dialect** | Agent teach and wire = **GQL (openCypher-shaped)** only. |
| **Three GQL elements** | ISO/IEC 39075 names: **node** (synonym **vertex**), **edge** (synonym **relationship**), **property**. Labels name kinds; they are not a fourth element. Ports, law, `id`, locators are **property** values — not a fourth graph-element kind. |
| **No store key** | GraphElement is the identity. `CREATE ()` is legal; properties MAY be empty. MATCH/MERGE = labels + properties; edge = type + ends. **MUST NOT** invent an application store key. Optional `id` = nickname only. Hidden store handle stays in the store, off the wire — not a property, not a business key. Official BNF has no store-key production. |
| **pin_map order** | Emitted `pin_map` sequence is a function of Shape observables (kind + remaining payload; edges: type + endpoint observables). Hid / `_elN` and nickname `id` are **not** ranking keys. CREATE order is not a ranking key. Hid stays off the emit. Nickname property `id` **MUST NOT** appear on `pin_map` emit (nodes or edges). The cue / `match_nickname` MAY still look up a nickname. |
| **No Layer** | Do **not** teach, accept, or dual-path MemNet Layer / Tier A as agent wire. Those sources are **dropped** from `docs/` — not product doctrine. |
| **Write = display (redefined)** | Primary agent read = **bounded shaped subgraph** in the same openCypher-family graph shapes used for mutate — not raw tabular `RETURN`. |
| **Shaped-read option** | **B with A’s emit shape:** keep a `pin_map`-class tool (optional nickname, depth, view budget) that wraps GQL internally and emits a shaped subgraph. Goldfish seeds from cue/pattern (the `pin_map` cue list) first. |
| **MemNet buffer** | Sessions, budgets, Multitask graph owner stay MemNet. Thin Cypher-relay-only is out. |
| **Not the corpus** | MemNet is working memory, not RAG / GraphRAG. Host search MAY propose locators; in-session recall is serial cue then `pin_map`. |

### External dialect authority

MemNet’s agent wire is **openCypher-shaped** (GQL family). Pattern spelling and identity (node / relationship / property; no store key) use the **vendored official BNF**. Cypher family evolution is defined **externally** by openCypher CIP materials — MemNet does **not** re-specify the full language here, and does **not** claim TCK compliance or the Cypher® / “openCypher” names.

| Authority | Role for MemNet |
|-----------|-----------------|
| **Vendored official BNF** [`openCypher.bnf`](openCypher.bnf) | **Spelling / identity SSOT** (Apache-2.0; [`NOTICE-openCypher.md`](NOTICE-openCypher.md); [`LICENSE-Apache-2.0.txt`](LICENSE-Apache-2.0.txt)). One file only. |
| [openCypher CIP tree](https://github.com/opencypher/openCypher/tree/main/cip) | Family home for Improvement Proposals — **not** vendored |
| [oC9 baseline](https://github.com/opencypher/openCypher/tree/main/cip/0.baseline) (`openCypher9.pdf`) | Baseline Cypher 9 dialect — **not** vendored |
| [Adopted CIPs](https://github.com/opencypher/openCypher/tree/main/cip/1.adopted) / [testable CIPs](https://github.com/opencypher/openCypher/tree/main/cip/2.testable) | Incremental family features — **not** vendored |
| [ISO/IEC 39075 GQL](https://www.iso.org/standard/76120.html) | Normative for **GQL-native** features |
| Optional: [CIP process](https://opencypher.org/cips/) | Process / site overview |

**Productions locked for MemNet identity teach** (cite the BNF; do not rewrite it):

```
<node pattern> ::=
  <left paren> [ <node pattern filler> ] <right paren>

<property key value pair> ::=
  <property name> <colon> <value expression>

<create statement> ::=
  CREATE <create graph pattern>

<merge statement> ::=
  MERGE <merge graph pattern> [ <merge action> ]
```

Filler and property maps are optional. Property is any `<property name> : <value expression>` — `id` is not a required production. CREATE / MERGE have **no store-key production**.

**Behaviour cite (not a vendored suite, not a compliance claim):** upstream TCK `tck/features/clauses/create/Create1.feature` scenario `[1] Create a single node` (`CREATE ()`). Empty node pattern is legal.

**Accept parse** is GraphGlot (`graphglot>=0.14.2`); the MemNet **product gate** still runs after a successful parse. GraphGlot gets each WHERE body as `true` (MN-REQ-14.15, #348): its parser backtracks, about 2.5x slower per bracket level, so MemNet's own WHERE parser accepts or refuses the WHERE (§1.2) and the gate still sees every clause after it. Grammar spelling/identity SSOT remains vendored [`openCypher.bnf`](openCypher.bnf). GraphGlot is not a second accept dialect and not a store.

**Gated subset wins:** MemNet agent surface = `pin_map`-class read + gated mutate (§1) — **not** full language / every CIP / WITH / UNWIND / CALL / unbounded `MATCH` as goldfish. Vendoring the BNF is spelling/identity SSOT, **not** a promise to accept the whole language, **not** a second Python accept path (do **not** generate a parser/visitor from this BNF). SysML pointer: [`../../docs/case-studies/system-design-notes.md`](../../docs/case-studies/system-design-notes.md) (`GqlCodec`).

---

## 1. Allowed agent-facing clauses

Subset of openCypher-shaped GQL for **agent** I/O. Full ISO GQL DDL / analytic Cypher is **not** the agent surface.

### 1.1 Primary read — `pin_map` envelope (not free `MATCH`)

Agents **MUST** read via the MemNet **`pin_map`-class** tool (MCP `pin_map` / CLI `query pin-map`) after a cue/pattern seed, or when a nickname is already in hand:

| Input | Meaning | Default / notes |
|-------|---------|-----------------|
| cue (`kind` / `locators` / `keyword`) | Recall seed: label + properties (bounded MATCH, at most `max_rows` seeds; §1.5) | Primary goldfish entry; not `--anchor` as law |
| `anchor` | leftover nickname `id` when one exists | leftover alias for product `cue`; omit when no nickname; leftover engine may still accept it |
| `depth` | Hop budget from the seed | Typical `2`; `0` = the seed node(s) only |
| `view` | Grain budget **inside one session** | Omit → shell-safe default; teach `shell` / `interior` first **on a seed**. Not session outline (0.11). Not a second session ([`memnet-session-strata.md`](../extras/memnet-session-strata.md)) |
| `max_rows` | Hard row / element cap | Engine default (e.g. 50); `1..500`, else `limit_out_of_range` |

Runtime **MAY** compile the envelope to internal `MATCH` / path patterns. Agents **MUST NOT** be taught unbounded `MATCH … RETURN` as the primary goldfish read.

**Caller (0.13).** Call `pin_map` only when the turn needs memory, with a real cue; each generate packs **at most one** live `pin_map`. Request the empty-q outline once at job start, not every turn. Drop prior map rows from the chat list. Sparse Commit Δ. Env blobs (test logs, screenshots) stay in the outer harness. `view=shell` is grain on a seed — **not** session outline (0.11). Empty cue is outline of \(S\) (kinds + LIMIT exemplars). leftover `--anchor` is not law. Pytest fail code: `stuffed_maps`. Sibling user-pack may absorb caller text; this repo owns the fail.

**Emit:** shaped subgraph (§5) — openCypher-family **node / edge / property** patterns (or equivalent structured graph), neighbourhood-bounded and view-filtered. Emit **MUST NOT** include nickname property `{id:'…'}` (hid already stays off). Cue by nickname remains a leftover/product cue, not identity.

**Honesty:** SysML nests `BoundedMatchFind` beside `PinMapShapedRead` under `Recall` / `AgentShapedRead` (parent `RecallCommit`). Same Recall operator; seed rule is cue/pattern first, optional leftover nickname for a later walk. `pin_map --depth 0` emits the **hit nodes only** (the former `query find` / MCP `find`, removed in 1.0, #376); a deeper `pin_map` walks from them. Do **not** teach MATCH…RETURN as goldfish. Product math: [`math-skeleton.md`](math-skeleton.md). leftover `PinMapComposer.require_anchor` / `by_id` — leftoverIssue, not TARGET.

### 1.2 Mutate — openCypher-shaped writes (gated)

Allowed **agent mutate** clause shapes (session-scoped; MutateGate / MCP `mutate` envelope; leftover `add` named leftover; the leftover `update` verb is removed, #369):

| Intent | Allowed shape (sketch) | Notes |
|--------|------------------------|-------|
| Create node | `CREATE ()` or `CREATE (:TSK {goal:'…'})` | GraphElement identity. Empty properties legal. No required `id`. Optional nickname if you will point again |
| Create relationship | `MATCH` ends by label + properties, then `CREATE (a)-[:TYPE {…}]->(b)` | Ends by type + properties; leftover 0.9 still MATCH `{id}` |
| Merge / upsert | `MERGE (n:TSK {goal:'…'}) SET n += {…}` | Per-write lookup of labels+props — **not** a primary key. `{id}` MERGE is leftover nickname. When \|Q\|>1, CueConflict (do not absorb) |
| SameThingAbsorb (Commit rule) | `MATCH (a:Label {…}), (b:Label {…}) SET a += b` | After CueConflict: agent-gated collapse of two patterns into one GraphElement (`aka` on the survivor). Not a product verb. Not MERGE-by-id / MERGE-by-name |
| Patch properties | `MATCH (n:Label {goal:'…'}) SET n.key = value` | No mint on patch |
| Rename an id | `MATCH (n {id:'A'}) SET n.id = 'B'`, or `… SET n.id = 'B', n.merge = true` | Edges follow the renamed node. A taken `B` refuses `id_occupied` unless `n.merge = true`, which folds `A` onto `B` and retargets its edges (warning `merged\|A->B`). On mutate since #369 (was leftover `update` only) |
| Delete | `MATCH (n:Label {…}) DETACH DELETE n`, or `MATCH (a {id:'A'})-[r:TYPE]->(b {id:'B'}) DELETE r` | Settle / recycle policy elsewhere. **0.20 leftover:** relationship DELETE resolves ends by nickname `id` only; label or property ends refuse `parse_error`. Pinned in `tests/test_gql_codec.py` |
| Filter (WHERE) | `MATCH (n:Label) WHERE n.k >= 5 SET …` / `DELETE n`; `MATCH ()-[r:TYPE]-() WHERE r.k < 'b' SET …` / `DELETE r` | Honoured: `true`/`false`, `=` `<>` `!=`, `CONTAINS`, `STARTS WITH`, `ENDS WITH`, `=~`, `'k' IN n.list`, range `<` `>` `<=` `>=`, with `AND`/`OR`/`NOT`. Range RHS is a number literal or a quoted string only; number vs numeric field compares numerically, string vs non-numeric field by code point. A quoted number (`n.k > '123'`) refuses `@ERR: where_type_mismatch\|WHERE > on n.k: quoted number '123'; use a number literal`; a quoted string vs a stored number (non-finite included) refuses `@ERR: where_type_mismatch\|WHERE < on n.k: stored number vs quoted string; use a number literal`, whatever the `AND`/`OR` sibling order. Missing or empty fields, a number literal vs a non-numeric field, and a non-finite field vs a number literal never match (no error). Equality is exact text: `n.rowRev = 124` does not match `'000124'`; use `n.rowRev = '000124'` or a range (see `docs/cap-contract.md` MATCH WHERE). Node SET/DELETE and rel DELETE need exactly one match; rel SET updates every match. Other forms: `@ERR: unsupported_predicate\|WHERE {name} is not honoured` |
| WHERE size (MN-REQ-14.15) | Any WHERE: mutate (separate, inline, relationship) | At most **32** nested brackets `(` `[` `{` (counted from the `WHERE` keyword; an inline WHERE does not count its node pattern's parenthesis) and at most **256** `AND` / `OR` / `NOT` / `XOR` words. Brackets and words inside quoted strings or backtick names, and names such as `n.or`, do not count. Past either bound the statement is refused before it is parsed: `@ERR: where_too_complex\|WHERE nesting depth {d} > 32` or `@ERR: where_too_complex\|WHERE has {t} AND/OR/NOT/XOR > 256`; nothing written. Fixed, not an environment setting. GraphGlot never parses a WHERE body (§0) |
| Range on id | `MATCH (n) WHERE n.id < 'P2' SET …` | Refused: `@ERR: unsupported_predicate\|WHERE < on id is not honoured` (any range op, node or rel, under `AND`/`OR`/`NOT`). Ids are opaque: no meaning from value, order or sequence |

**Leftover invented store (not TARGET):** leftover_by_id / leftover_NEW_mint / leftover_id_first / leftover_MERGE_by_id / leftover_allocate_from_locator / leftover_ingestIsIdRule. **0.9 engine still does this.** Do not teach it as identity. Do not replace it with another application PK.

**Batch:** one mutate payload = ordered list of such clauses (or structured equivalents). Response **MAY** list nicknames if any were assigned; it **MUST NOT** teach hidden storage handles (`elementId` style).

### 1.3 Forbidden on the agent teach surface

| MUST NOT | Why |
|----------|-----|
| Unbounded `MATCH` without anchor/depth/view envelope as primary read | Breaks goldfish / token budget |
| Primary tabular `RETURN` columns / binding tables as goldfish read | Breaks redefined Write = display |
| Full GQL **DDL** / graph-type / schema teach in first cut | SCHEMA deferred |
| Variable-length / shortest-path as default agent read | Store/DBA only |
| Dual-teach Layer ASCII / Tier A lines as peer or accept wire | User: **no Layer** |
| Invent a replacement application store key | Grammar has none; locators/`id` are properties, not PK |
| Invent a third peer dialect | One dialect = GQL |
| Put constitutive **law** on a relationship | Law lives on the **node** (`law` property) |

### 1.4 Accepted subset (as built)

The engine accepts only the shapes below. Anything else refuses. Shape refusals (multi-label, comma CREATE, semicolon, comments, relationship DELETE by label or property) are `parse_error` with free text. Parameters refuse `parameter_unsupported`. Gate refusals are `product_gate`. WHERE refusals carry the codes in §1.2, including the size bound (`where_too_complex`). Pinned in `tests/test_gql_codec.py`.

| Form | Accepted | Refused |
|------|----------|---------|
| Statement keywords | Case-insensitive (`create` = `CREATE`) | — |
| Node labels | Zero or one label per node | `(:A:B {…})` → `parse_error` |
| CREATE | One pattern per statement | Comma list `CREATE (…), (…)` → `parse_error` (use one statement per line) |
| Statement separator | Newline | `;` → `parse_error` |
| Comments | none | `//` line → `parse_error` |
| Property values | string, number, `true`/`false`, `null`, list, map | — (store keeps text; round trip not specified here) |
| Rel DELETE ends | Nickname `id` ends | Label or property ends → `parse_error` |
| Parameters | none | `$name` → `parameter_unsupported` (no binding; write the literal) |
| Read clauses | none in `mutate` (use `pin_map`; §1.5) | `RETURN`, `WITH`, `UNWIND`, `CALL` → `product_gate` |

Open: label case-sensitivity (`:tsk` vs `:TSK`) is not defined here; and `id:'NEW'` is accepted silently on CREATE (leftover sugar, stripped).

A session that declared stable ids (MN-REQ-21.12) narrows the accepted writes: a `CREATE` without `id`, a `SET` that changes an `id`, `merge = true` and same-thing absorb refuse `id_stable`, and a retired id needs `--revive`. A unique key (MN-REQ-21.13) refuses `unique_violation|KIND.prop` on the state after the whole batch, so two nodes may swap values in one batch.

### 1.5 Pin-map cue list and paging (`find` folded in, #376)

`pin_map` is the one read. A cue by `kind` / `locators` / `keyword` is a bounded MATCH (`BoundedMatchFind`, MN-REQ-04.6): at most `max_rows` seed nodes; when more than one matches, the reply lists them under `## CueConflict |Q|=n` (n is the total) and walks from the listed page.

| Ask | CLI | MCP `pin_map` |
|-----|-----|---------------|
| Seed node(s) only, no neighbourhood | `--depth 0` | `depth=0` |
| Page the seed list | `--paged`, then `--cursor <token>` with the same cue | `paged=true`, then `cursor=<token>` |

- The page size is `max_rows` and may change between pages; the cursor's fingerprint is the cue (kind, locators, keyword, nickname cues).
- A paged reply ends `@STAT: pin_map_cursor|<token>|-`; the token is `-` when no seeds remain, and always `-` for a one-node hit, an empty cue (outline), a nickname cue or a cue miss.
- Refusals: `bad_cursor` (malformed, forged, another session's or another query kind's token), `cursor_mismatch` (the cue changed), `stale_cursor` (a cursor with no revision, and the session was written since; reads do not count), `rev_unavailable` (the cursor's revision can no longer be read). MN-REQ-14.13.
- On a serve with persist on, a cursor names the session revision it was issued at: later pages come from the graph at that revision, through writes, restart and restore (MN-REQ-20.5). A version 1 token from an older build is still accepted while the session is unchanged, else `stale_cursor`.
- `--as-of <rev>` (MCP `as_of`) reads the session as it stood at that revision, without changing it (MN-REQ-20.3). It refuses `rev_unavailable` for a revision the op log does not hold, and with persist off. Cross-session links come back as they stood at that revision; the sessions they point to are read as they are now (MN-REQ-20.14).
- Without `--paged` / `--cursor` the reply bytes are unchanged.
- `memnet query history` (MCP `history`, MN-REQ-21.4) replies `@STAT: history|from|N|to|M|head|H|more|0/1` and one `@OP: <json>` per revision. `memnet query changes --from-rev A [--to-rev B]` (MCP `changes`, MN-REQ-21.11) replies `@STAT: changes|from|A|to|B|added|x|changed|y|removed|z|more|0/1` and one `@CHANGE: {"op","tag","id","fields"}` per node or edge in key order (`removed` has no `fields`). Both page with `--limit` (default 200) and `--offset`.
- A write with `--expect-rev N` (MCP `expect_rev`, MN-REQ-21.10) refuses `rev_conflict|expected=N current=M` unless the session is at revision `N`; `--dry-run` reports it too.

**Removed in 1.0 (#376):** `memnet query find` / MCP `find` (use the cue list above), and `memnet query typed-walk` / MCP `typed_walk` (MN-REQ-14.3). `memnet query gql-read` / MCP `gql_read` was removed in 1.0 (#376) and is back as a bounded lookup (#440, MN-REQ-14.14); `pin_map` stays the memory read. Each removed CLI verb exits 2. `mutate` still refuses `RETURN` (`product_gate`).

The limit codes are the same on every verb (#350): a missing limit refuses `no_limit` and a limit outside its range refuses `limit_out_of_range`, on Peak_L and `session set-limits`. `bad_limit` is retired.

---

## 2. No store key (optional nickname)

### 2.1 GraphElement is the identity

GraphElement (node or edge) **is** the identity. `CREATE ()` is legal. `properties()` MAY be empty. Three GQL elements: node, edge, property. Later MATCH/MERGE looks up **labels + properties**; an edge is **type + end elements**. That lookup is per-write, not a primary key.

Hidden store handle (`elementId`-style) stays **inside the store**. It is **not** a property, **not** on the wire, **not** a business key.

MemNet `leftover_by_id` / `leftover_id_first` / required property `id` / `leftover_NEW_mint` / `leftover_MERGE_by_id` / `leftover_allocate_from_locator` / `leftover_ingestIsIdRule` are a **store we invented**. That is the TARGET-vs-leftover split. **MUST NOT** invent a replacement application store key (locator-as-PK, qname-as-PK, minted string-as-PK). Optional property `id` = **nickname only**.

| Rule | Detail |
|------|--------|
| **No grammar PK** | Identity = GraphElement. Lookup = labels + properties (or rel type + ends) on that write. |
| **Empty create** | `CREATE ()` is legal. Properties MAY be empty. |
| **Nickname** | Property `id` MAY exist so an agent can point at a row again. House prefixes `TSK_*`, `USR_*`, … when present. |
| **Hidden handle** | Cabinet-internal. **MUST NOT** teach on the wire. **MUST NOT** treat as a property or business key. |
| **SCHEMA** | **MUST NOT** put `id` first as a required field. **0.9 leftover:** `leftover_id_first` / `validate_id`. |
| **Id-exists / not-found** | Valid **only when** an optional nickname is present (MN-REQ-03.1 / 03.2). |

**Struck law:** “every durable node and relationship has property `id`.” That over-fitted GQL by treating `id` as a store key. **0.9 leftover:** `leftover_by_id` still keys the Python store — leftoverIssue, not TARGET. This cut does **not** rewrite MutateGate / pin_map / store.

### 2.2 leftover_NEW_mint (not a product MUST)

`NEW` is leftover mint sugar from the invented `leftover_by_id` store, **not** a product rule. TARGET create is `CREATE ()` or `CREATE (:TSK {goal:'…'})`.

| Case | TARGET | 0.9 leftover (invented store) |
|------|--------|------------------------------|
| **Create (LLM goldfish)** | Omit `id`; empty properties legal | Client `id: 'NEW'`; IdAllocator keys a string in `leftover_by_id` |
| **Update / settle** | MATCH label + properties | `NEW` illegal; known nickname only |
| **External locators** (SysML, `.ato`, paths) | Locator **properties** on GraphElement — not a replacement PK | leftover_allocate_from_locator into leftover_by_id |
| **Relationship ends** | Type + end elements | Known ids after mint |
| **Cabinet MERGE** | Per-write lookup of labels + properties | leftover_MERGE_by_id when a nickname exists |

Surface spelling of leftover mint is the string **`NEW`** in property `id`. Do **not** teach `NEW` as identity. Hidden `elementId` stays off-wire.

### 2.3 Labels vs kinds

| Concern | Convention |
|---------|------------|
| **Primary label** | One primary GQL label per node ≈ former “kind” (`:TSK`, `:CST`, `:MOD`, …). |
| **Avoid label zoo** | Prefer properties (`role`, `status`, …) over many labels. |
| **Relationship type** | Upper/lower openCypher type name = sense (`:bind`, `:about`, `:helps`, …). |
| **Law** | Node property `law` (LaTeX string). **Never** on a relationship. |
| **Ports** | Node property `ports` (map / structured bag). See §3. |
| **Omit defaults** | Do not emit session-default noise (e.g. default recycle) on shaped read when product policy says omit. |

---

## 3. Dual-EDGE encoding (bind vs relation)

GQL has one relationship primitive. MemNet preserves **two endpoint grains** via **type + endpoint properties**:

| Grain | Rel type | Endpoints | Encoding (**locked for M1 → M2**) |
|-------|----------|-----------|-----------------------------------|
| **Bind** (ideal pipe / copper / continuity) | `:bind` | Port↔port | Rel properties **`fromPort`** / **`toPort`** (port names on the incident nodes). Optional `carries`. Nodes hold `ports` bags. |
| **Relation** (chart / semantic) | Other types (`:about`, `:helps`, `:derives_result`, …) | Bare node↔node | **No** `fromPort`/`toPort`. Ends are nodes (labels + observable properties). Nickname `id` stays off `pin_map` emit. |

**MUST:**

- Preserve grain: bind stays port-qualified; relation stays bare-node.
- Keep continuity implied by `:bind` (no Ohm/KCL/gain on the relationship).

**MUST NOT:**

- Silently flatten bind into a chart label without ports.
- Mix grains on one relationship (one end port-qualified, other bare) — reject in soft-validate / MutateGate.
- Introduce first-class `PORT` nodes in M1 (deferred); ports are **property** values, not a fourth graph-element kind.

**Alternate encodings** (synthetic port nodes, etc.) are **out** unless a later ADR revises this freeze. Case study: [`../application-notes/examples/inverting-amplifier-gql-case-study.md`](../application-notes/examples/inverting-amplifier-gql-case-study.md).

---

## 4. Explicit MUST / MUST NOT (summary)

**MUST**

- Teach **GQL only** as the agent wire: **node** (vertex), **edge** (relationship), **property**. GraphElement is the identity; grammar has no store key. `CREATE ()` is legal.
- Seed goldfish from cue/pattern (the `pin_map` cue list); use **`pin_map`-class** walks (depth / view / max_rows). Nickname `anchor` is optional.
- Emit **shaped subgraph** for primary agent read (same family as mutate). `pin_map` **MUST NOT** emit nickname `{id:'…'}`.
- Treat MATCH/MERGE as labels + properties (edge = type + ends), not a PK. Optional `id` = nickname. leftover_NEW_mint is leftover sugar.
- Encode bind as `:bind` + `fromPort`/`toPort`; law on node.

**MUST NOT**

- Require property `id` on every node or relationship; invent a replacement application store key; teach HiddenStoreHandle on the wire or as a property/business key; put `id` first as a required SCHEMA field.
- Treat leftover `--anchor TSK1` as law for goldfish (cue/pattern first; leftover `--anchor` named leftover).
- Unbounded `MATCH` as primary agent read.
- Primary tabular `RETURN` / binding-table goldfish.
- Layer / Tier A / MemNet Layer as agent wire, peer teach, or product accept path.
- Dual-teach two agent dialects.
- Delete mission budgets (sessions, view, Multitask owner) in favour of raw store access.
- Require the durable cabinet for goldfish / M1–M2 wire (sync is **M2.5 / 0.7**; optional; Fake + URL skip in CI). Do **not** vendor a cabinet. The 0.16 two-Neo4j-namespaces extra is retired (#187).
- Teach full GQL DDL as agent surface in first cut.
- Pretend the 0.9 Python already dropped `by_id` / `validate_id` / `id_first`.
- Vendor the whole openCypher repo, TCK, CIP tree, or ANTLR tools; generate a parser/visitor from [`openCypher.bnf`](openCypher.bnf) as a second accept path; claim TCK compliance; describe MemNet as “Cypher” or “openCypher”.

---

## 5. Shaped-read contract

### 5.1 Relation to `pin_map`

| Item | Contract |
|------|----------|
| **Tool** | Keep MCP `pin_map` / CLI `query pin-map`. |
| **Internal** | Composer wraps GQL / graph walk; agents do not author the internal query. |
| **Primary emit** | Shaped subgraph (§5.2). |
| **Non-goal** | Raw `RETURN n, r, m` tables as the default tool result. |

Option **C** (raw tables as primary) is **out**. Option **D** (`query_gql` escape hatch) may exist later for DBA/debug — **MUST NOT** be dual-taught as the goldfish path in M1–M3.

### 5.2 Emit shape

Shaped subgraph = ordered openCypher-family lines (or isomorphic structured graph) such as:

```gql
(:Label {goal:'…'})
(:Label {goal:'…'})-[:TYPE {note:'…'}]->(:Label {status:'…'})
```

**Rules:**

- Include the seed neighbourhood and in-budget neighbours only (depth / view / max_rows).
- **MUST NOT** emit nickname `{id:'…'}` on nodes or edges. Match the next mutate by labels + observable properties. The cue MAY still accept a nickname the agent already holds.
- **MUST NOT** emit store-identity keys `hid` / `_memnet_hid` / `elementId` (`SHAPE_DROP_KEYS`). Cabinet MERGE may keep `_memnet_hid` off this wire.
- Hide recyclable / out-of-budget neighbours (MN-REQ-04).
- When a hard cap clips the neighbourhood (`max_rows` \(M\), hop \(k\) vs `max_depth`, fan-out, or `view=shell` grain), the emit **MUST** carry a **Truncation** mark (`## Truncation truncated=true M=… omitted=… reason=…`) in the same honesty family as CueConflict / Reserves. Caps stay hard. SHALL NOT silent-clip. When the offer fits, omit the mark.
- **CueConflict** (`## CueConflict |Q|=N`) is MATCH_L `|Q|>1` (BoundedMatchFind `total>1`) or leftover nickname multi-hit. A non-empty codebook miss (MATCH_L empty, Peak_L last-resort) **MUST** emit `## CueMiss MATCH_L=0` and `## Peak_L |Q|=N` — **MUST NOT** spell CueConflict. Empty \(q\) stays outline.
- Engine-law / control preamble rows **MAY** prepend when authorised — still not a binding table.
- Ranking already excludes nickname `id` from the rank key. This cut also drops it from the composed text.

### 5.3 Write = display (redefined)

| Era | Meaning |
|-----|---------|
| **This profile (0.8 teach)** | Agent **reads** shaped openCypher-family graph lines and **writes** the same family under gates. |
| **Out** | “Whatever `RETURN` produced” as the teach surface. |

---

## 6. Boundary vs M2 / M2.5 / M3

**Order (done):** M1 → M2 → **M2.5** → M3. Next SemVer is **1.0 = claim** of 0.5–0.8, not a new M-phase.

| Phase | Owns | This file does **not** |
|-------|------|-------------------------|
| **M1 (done)** | Conventions, MUST/MUST NOT, shaped-read contract, GQL-only teach | Engine code, app-note marathon, store adapter |
| **M2 (done)** | `GqlCodec` accept; `PinMapShapedRead` emit; MutateGate GQL path; Layer/Tier A **retired** from product accept | — |
| **M2.5 (done, 0.7)** | Durable online GQL store adapter (MemNet ↔ AgensGraph; one sync owner; 0.7 is adapter + operator round trip, no runtime caller). Neo4j retired (#187). **Client later removed** — [`../cabinet/README.md`](../cabinet/README.md) | Agent Bolt / LLM↔store direct teach; hosted cabinet; a Neo4j backend |
| **M3 (done, 0.8 docs)** | In-repo `LLM-GUIDE` + application-notes GQL examples | User-pack skill rewrite (sibling repo) |
| **User-pack (parallel)** | `memnet-format` / `mcp-memnet` / … → GQL-only in `chouswei/cursor-user-skills` | **In flight separately** — not this repo’s M1–M3 gate |

**As-is note:** Engine/MCP product path is **GQL** (`memnet.gql_codec.GqlCodec`, `PinMapComposer` shaped emit). Layer/Tier A modules are deleted; default mutate accept **rejects** those dialects (`legacy_dialect_retired`). Mutate record classes live in `memnet.records`. The **M2.5** cabinet client is removed; the file snapshot (`session save` / `session load`) is the durable copy.

---

## 7. Related

| Path | Role |
|------|------|
| [`openCypher.bnf`](openCypher.bnf) | Official grammar BNF (spelling/identity SSOT; Apache-2.0) |
| [`NOTICE-openCypher.md`](NOTICE-openCypher.md) | Attribution; MIT product vs Apache vendored file |
| [`LICENSE-Apache-2.0.txt`](LICENSE-Apache-2.0.txt) | Apache License 2.0 text (upstream `LICENSE`) |
| [`../adr/ADR-001-gql-agent-wire.md`](../adr/ADR-001-gql-agent-wire.md) | Decision + supersession (no Layer) |
| [`../SHAPE.md`](../SHAPE.md) | Product shape from the problem |
| [`../ROADMAP.md`](../ROADMAP.md) | SemVer map SSOT |
| [`math-skeleton.md`](math-skeleton.md) | 0.5 Recall/Commit math SSOT (operator domains; one \(S\) per generate) |
| [`../cabinet/README.md`](../cabinet/README.md) | Retired durable cabinet (**M2.5** client removed) |
| [`../application-notes/examples/inverting-amplifier-gql-case-study.md`](../application-notes/examples/inverting-amplifier-gql-case-study.md) | Worked GQL encoding |
| [`memnet-session-strata.md`](../extras/memnet-session-strata.md) | Named sessions as strata (not Layer wire) |
| [`../../sysml-models/models/behaviour.sysml`](../../sysml-models/models/behaviour.sysml) | Nested `GqlCodec` / `PinMapShapedRead` |
