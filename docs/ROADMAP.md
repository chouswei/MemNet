# MemNet roadmap

**Status:** SemVer SSOT (claimed vs planned vs Later). Package `memnet-llm` uses locked **`a.b.c`** below.

**Audience:** product developers. Dialect teach = **GQL** ([`grammar/gql-wire-profile.md`](grammar/gql-wire-profile.md)). Product shape: [`SHAPE.md`](SHAPE.md). British English.

**Package now:** Hatch **0.25.0** (`memnet.__version__`), published as **`memnet-llm==0.25.0`**. Numbered extras **0.10–0.19** are in this package (unchanged). Changes after 0.20.0 (0.20.1 to 0.25.0, including PROXY nodes, live persist and session copy) are in [`../CHANGELOG.md`](../CHANGELOG.md). Earlier cuts: **0.19.27** honesty `c` was relationship DELETE by end nodes, multi-match refusal, minted edge ids (#224). **0.19.26** honesty `c` was session cap LRU evict plus mutate `rid=` lost lease (#220, #221, MN-REQ-05.5). **0.19.25** honesty `c` was the fields-per-tag cap 64 with mutate refusing over-cap so save is never stricter than write (#217, MN-REQ-05.4). **0.19.24** honesty `c` was session ACL in snapshots (#215, MN-REQ-06.16): `@SNAP` format 2 carries the ACL (fail closed if missing), 0600 atomic writes, lease digest, one-time `.v1.bak` before the first v2 write. **0.19.23** honesty `c` was the admin checkpoint (#211, MN-REQ-06.15): `memnet admin checkpoint` saves every loaded session without draining (atomic write, manifest, unsaveable sessions skipped) and `memnet admin checkpoint-verify` checks a restored copy. **0.19.22** honesty `c` was the safe serve upgrade path (#208 trimmed by #210, MN-REQ-06.14): admin `upgrade-prepare` drain, lossless snapshot with manifest, startup restore under the same ids, and automatic retire after a clean restore. **0.19.21** honesty `c` was serve per-request output isolation, LF-only statement split, undeclared-property snapshot save, label case-fold, and housekeep GQL endpoint orphans with `prune_referenced` refusal (#206). **0.19.20** honesty `c` was the memnet-mcp product gateway (`--transport gateway`, #203, MN-REQ-06.12). **0.19.19** honesty `c` was the one-session-per-document readiness probe (#201) plus lossless snapshot round-trip, one decoded value cap, honoured-or-refused WHERE, ACL who on save/load/close, and expire-save failures kept live (#202). **0.19.18** honesty `c` was snap_model bounded session grain (#199; removed in 1.0, #377). **0.19.17** honesty `c` was the product-gate cap contract (#196) and admin-only serve usage report (#197). **0.19.16** honesty `c` was shared Path-B ingest defaults (2000 nodes / 2000 edges; removed in 1.0, #375 and #377). **0.19.15** honesty `c` was storage role labels (#186), Path-B SysML ingest kinds (#188; removed in 1.0, #377), and Neo4j retired (#189). **0.19.14** honesty `c` was TTL expire restore by known sid. **0.19.11** honesty `c` was the tip roll for [#168](https://github.com/sysci-labs/MemNet/pull/168) (catalog cross-session satisfy locators + `CousinSysMLEdge` `mustNotInventUploadBind`; do not claim tip=face). **0.19.10** honesty `c` keeps CueConflict for MATCH_L `|Q|>1` only; codebook miss emits CueMiss / Peak_L. **0.19.9** honesty `c` mapped Path-B SysML `connection` / `link` to `:CON` (teach already said CON; ingest had mapped defs to PRT; removed in 1.0, #377). **0.19.8** honesty `c` mints leftover nicknames on **all** snapshot records (not only catalog PKG) and accepts camelCase product relations (`inFile`) so `session_save` → `session_load` round-trips mission graphs. GraphGlot parse front is on master (#109 @ 73a63c9b). Neo4j cabinet is retired (#187); **0.7** is adapter + operator round trip (no runtime caller). **1.0** is still unclaimed (0.5–0.8).

**Last updated:** 2026-12-16 (`a.b.c` law locked; package **0.22.0** `b` cut (query_warm alias and LocalIpc door removed, MEMNET_MCP_HTTP_TOKEN deprecated, opt-in plain-mcp gateway transport; #330, #332, #333), then **0.22.1** `c` cut (opt-in per-session raised row cap #338, request-log `client` field and benchmark fix #336), then **0.22.2** `c` cut (gql_read bounded read #346, where_too_complex bound #351, expire-snapshot fixes #343 #345, wire decode perf #344), then **0.22.3** `c` cut (null, empty or non-string id is a usage error #366, #367), then **0.22.4** `c` cut (session load-report and capacity-aware gateway placement #385, anyio in the mcp extra #380, MEMNET_CALL log line #381, export pin-map parent directories #382, session copy blank --from #379, model audit #384), then **0.22.6** `c` cut (gateway-transport serve_status answers through the gateway #383 and lists every backend #419, optional per-backend memory_budget_bytes #420, removal of ingest, snap, update, find, typed-walk, gql-read, import-slice and unused verbs #369 #375 #376 #377), then **0.22.6** `c` cut (README rewritten as graph memory for LLMs #427, two stale docs dropped #428), then **0.22.7** `c` cut (same-batch mutate visibility fix #433 #434, shared expired-session store #431, model exports #430 #432), then **0.22.8** `c` cut (pin_map relation and direction filters and inbound fan-out clamp #445, neighbourhood paging #446, shortest path #447, cross-session link docs #448, bounded gql_read restored #449, declared locator index #450); extras **0.10–0.19** unchanged; Hatch and PyPI **0.22.8**; do not claim **1.0**; do not invent a **0.20** extra; do not claim tip=face).

Patch notes: [`../CHANGELOG.md`](../CHANGELOG.md). CHANGELOG still follows Keep a Changelog. This file is how MemNet **interprets** SemVer — not a silent switch to npm-strict major=breaking for 0.x extras.

---

## `a.b.c` (law)

Package **`memnet-llm`** uses **`a.b.c`**. Coordinator lock 2026-08-23. This is law, not a suggestion.

### `a` — claim / generation

- **`0`** = **1.0** is unclaimed.
- **`1`** = coordinator claim of **0.5 + 0.6 + 0.7 + 0.8** (goldfish, honesty, Agens adapter + operator round trip with no runtime caller, GQL teach). Not GraphRAG. Not a new engine. Not cabinet-only.
- **`a` moves only if the product contract breaks:** two operators (Recall = `pin_map` / Commit = `mutate`), GraphElement identity, GQL-only wire.
- Do **not** bump `a` for extras, efficiency, N-server, or a new cabinet adapter.

### `b` — revision (usage method)

Feature changes that change **how an agent uses MemNet**. `b` moves **only** when the usage method changes: a new required loop step, a new tool they must learn as product, a cue / outline / identity law change, a new goldfish verb.

Historical **0.10–0.19** extras were this (identity, outline, SameThingAbsorb, caller, live Neo4j, catalog Snap, two namespaces, HostSearch, Peak_L, pin-map export).

**N-server ([#47](https://github.com/sysci-labs/MemNet/issues/47)) is not a `b`.** It stays Later research, unnumbered. **LAN MCP front ([#191](https://github.com/sysci-labs/MemNet/issues/191))** is closed: its shipped cut is the product gateway (0.19.20, MN-REQ-06.12); the rest of the catalogue stays invent-only, not a `b`, not a SemVer cut.

One concern per `b`. Do **not** fuse two usage-method changes into one `b`. Skip a `b` only if the coordinator writes the skip in CHANGELOG.

**`0.20` exists only if a later cut changes usage method.** Do **not** add a 0.20 extra row for efficiency.

### `c` — cut on this revision

Same usage method. Honesty, leftover naming, docs / skills, wheel / tag, caps, façade, **faster same goldfish loop** (`cue → pin_map → mutate` with no new agent step).

**0.19.1–0.19.11** were this (`session_close` + `sessions|n/max` + cap 1024 + ranking + nickname-off-`pin_map` + `SHAPE_DROP_KEYS` + Truncation-on-clip + catalog leftover nicknames + snapshot leftover nicks on every record + camelCase `:inFile` + Path-B SysML connection → CON + CueMiss/Peak_L vs CueConflict + catalog cross-session satisfy locators shipped as `c` because the loop stayed the same).

Pure efficiency / speed on the current loop is **`0.19.c`**, not `0.20`.

A `c` cut (wheel, tag, GitHub release, version bump) happens only when the owner asks for that release; a merge alone is never a cut.

### Consequences

- Package is **0.25.0**. Extras **0.10–0.19** stay the owns table below. **1.0** stays unclaimed.
- 0.22.1: `b` moved by owner decision because public surfaces (query_warm, --ipc door) were removed.
- **1.0 does not wait** on 0.19.c, efficiency, HostSearch, Peak_L, catalog Snap, N-server, or GraphGlot.
- A new cabinet adapter does **not** move `a`. First-class `PORT`, and full ACL modes / `session_token` stay Later / unnumbered until a cut exists.

---

## One picture

MemNet is **mission working memory** — the **memory plane of an agent harness**, not the harness, not the library, not the cabinet.

```text
  outer harness (Cursor, OpenHands, SWE-agent, Inspect, …)
  owns: completion API, bash, sandbox, eval, chat list
                    |
                    |  MCP / CLI   session id + cue / re-pin
                    v
              memnet-llm  /  memnet-mcp     ← this repo (engine + generic MCP)
              Recall  pin_map(q)   Commit Δ
                    |
         +----------+------------------+
         |                             |
    host Snap (RAG)              file snapshot
    locators only                session save / load
    host's own search            (0.7 Agens cabinet client
    outside MemNetSystem          removed; Neo4j retired #187)
```

| Layer | Job | This repo? |
|-------|-----|------------|
| Outer harness | Loop, tools, env blob, eval tape | **No** |
| Memory plane | Named session \(S\); goldfish Shape; sparse mutate; Path-B Absorb | **Yes** — engine + `memnet-mcp` |
| Library RAG | Corpus → locators (Snap) | **No** — host's own search outside `MemNetSystem`; locators via mutate (0.17 hook code removed) |
| Durable copy | Persist one \(S\) | File snapshot. Agens **0.7** cabinet client removed. Neo4j retired (#187) |

Handoff = **session id** (+ cue / write scope). Peers **re-`pin_map`** from labels+properties (or a kind/keyword cue). Chat is never SSOT. The durable copy (file snapshot) **backs** \(S\); it is not the handle and not the default teach surface. **MUST NOT** reframe MemNet as a Cypher proxy or as GraphRAG.

**Two operators only.** Recall and Commit. CueConflict is an **emit mark**, not a command. SameThingAbsorb is a **Commit rule**, not a third operator. **MUST NOT** invent a replacement application store key (locator-as-PK, qname-as-PK, minted string-as-PK). GraphElement is identity. Optional property `id` is a nickname.

**Two channels (thesis leftover, not a SemVer gate).** Mission names (`TSK`/`USR`/`MOD`) live on \(S\). Env blobs (test logs, screenshots) stay in the outer harness (or its condenser). Do not put bash on \(S\) and call that Shape.

**Goldfish caller (thesis leftover, not 1.0).** Shape saves tokens only if the harness **drops** old `pin_map` rows from the chat list. Stuffing MCP JSON into growing `messages` saves zero. That caller is **unshipped** in public harnesses; user-pack `mcp-memnet` is how **Cursor** is taught. Do not hold **1.0** for OpenHands/SWE-agent adoption. The contract in this repo is **0.13**.

---

## Version map (locked)

| Version | Owns | Status |
|---------|------|--------|
| **0.5.0** | Goldfish leftover: paradox V1/V3/V4/V6; BoundedMatchFind (#73) seed-only `find`; multi-ego `pin_map` under one \(M\) + one LAW | **Shipped** (`v0.5.0`) |
| **0.6.0** | Honesty: V5 LAW×N pytest; snapshot as offered durable; version-map docs | **Shipped** (`v0.6.0`) |
| **0.7.0** | Adapter + operator round trip (no runtime caller); `liveCabinetClaimed=true`. Server not vendored. Fake + live-skip in CI. No runtime hydrate/flush caller | **Shipped** (`v0.7.0`); claim narrowed (#187); cabinet client and `agensgraph` extra **later removed** |
| **0.8.0** | GQL-only **teach** + product **shape for people** (`SHAPE.md`, playbook, application-note contract, Multitask honesty). Docs only. **No** engine cut. (Cabinet client later removed) | **Shipped** (`v0.8.0`) |
| **0.9.0** | Neo4j `DurableStoreAdapter` client (`memnet-llm[neo4j]`); factory both-URL rule. Live round-trip claimed later as extra **0.14**. Cabinet extra, **not** a 1.0 gate | **Shipped** (`v0.9.0` era; extras later packaged as 0.19.0) |
| **0.10–0.19** | Numbered extras (table below). Each row is one `b` (usage-method revision). Same pattern as 0.9: **not** 1.0 gates | **Packaged** (Hatch and PyPI **0.25.0**; extras first shipped as 0.19.0) |
| **1.0.0** | **Claim** of **0.5 + 0.6 + 0.7 + 0.8**. Shape mature for people. Not GraphRAG. Not cabinet-only. Not a new engine. This is `a=1` | **Claim when coordinator tags** — package **0.25.0** does not claim 1.0 |
| **Later** | Grammar Open / hosted product / leftover ACL; N-server research (#47); the rest of the LAN MCP front catalogue (#191 closed by the product gateway). GraphGlot parse-front is **shipped**. If **1.0 tags first**, remaining extras become **1.1, 1.2, …** with the same owns (`b` after the claim) | **Out** of 1.0 |

**1.0 MAY ship from 0.9** (claim only). **0.10+ MAY ship before 1.0** as extras (`b` on `a=0`). Do not wait for the other. User-pack GQL rewrite is **sibling** (`chouswei/cursor-user-skills`), not this repo.

**1.0 MUST NOT** wait on 0.10+ — not HostSearch, not live Neo4j, not Peak_L, not catalog Snap, not a second Neo4j database name, not OpenHands/SWE-agent adoption, not GraphGlot, not N-server, not 0.19.c, not efficiency on the current loop.

**GraphGlot** ([#109](https://github.com/sysci-labs/MemNet/issues/109) @ 73a63c9b) is **shipped** as parse-front only. ProductGqlGate still runs after parse. Layer stays retired. HOLD is lifted (0.10 already shipped).

---

## Code vs TARGET (0.9 leftover)

The nest on master (#108–#118) models GraphElement identity, CueConflict on emit, empty-cue **session outline** (MN-REQ-04.9 / `#118`), and SameThingAbsorb (SysML `implemented=false`; 0.12 engine already on master: agent-gated Commit `MATCH (a),(b) SET a += b` after CueConflict). The **0.11** engine cut emits the outline census (in package 0.19.0). leftover empty-seed skip is leftover only. Outline SHALL NOT absorb. Do **not** claim **1.0**. Do not revert the 0.11 nest or the 0.12 Commit rule. Live Neo4j is extra **0.14** (claimed on master); not this leftover-store gap.

The **0.9 engine** still runs leftover invented store. Numbered extras start at **0.10** because this gap is not named in 0.5–0.9:

| Leftover (as-is 0.9) | TARGET (model) |
|----------------------|----------------|
| `by_id` **is** the graph | GraphElement is identity; hidden handle off the wire |
| `gql.py` NEW / require ground `id` / `CREATE ()` illegal | `CREATE ()` legal; MERGE/SET/DELETE by labels+properties; emit does not require `{id}` |
| MCP/CLI `pin_map --anchor`; `require_anchor` as product | `pin_map` from cue; no `require_anchor` as product |
| `find` teaches copy-id then `--anchor` | Seed \(Q\) (the `pin_map` cue list since `find` was folded in, #376), then `pin_map` from labels+props. When \(|Q|>1\), emit **CueConflict** (do not pick one root; do not absorb) |
| SCHEMA `id_first` | SCHEMA not `id_first` |
| import keep = MERGE-by-id | ImportAbsorb keep = pattern MERGE (labels+props / type+ends) |
| ingest `allocate_from_locator` | Locators are properties, not a PK |
| leftover `read_get` / NEW / AssignedIdMap / `import_slice id_policy` as product commands | Not product commands |
| Application notes still teach leftover 0.9 as law | 0.10 owns the TARGET teach rewrite |

Do **not** treat leftover 0.9 identity as a live-Neo4j claim. Do **not** claim **1.0** from 0.10.

---

## Numbered extras (0.10–0.19)

One concern per **`b`** (usage-method revision). Dependency order. **In package 0.19.0** (git tag by coordinator). Skip a `b` only if the coordinator writes the skip in CHANGELOG; do not fuse two usage-method changes into one `b`. Cuts on the same method are **`c`** (0.19.1–0.19.27). There is **no** 0.20 extra row.

| Version | Owns | Depends on | MUST NOT |
|---------|------|------------|----------|
| **0.10.0** | **Identity + leftover façade.** **Done / in package 0.19.0**. Engine: GraphElement identity; hidden handle off the wire; `CREATE ()` legal; MERGE/SET/DELETE by labels+properties; SCHEMA not `id_first`; emit does not require `{id}`. Façade: `pin_map` from cue (no `require_anchor` as product); find emit **CueConflict** when \(|Q|>1\) (do not pick one root; do not absorb); leftover `read_get` / NEW / AssignedIdMap / `import_slice id_policy` / ingest `allocate_from_locator` are not product commands. Tests that lock leftover as success are rewritten. Application-note + LLM-GUIDE example rewrite (TARGET loop; leftover named leftover). SysML README nest sync. | Nest on master (#108–#114); 0.9 package | Invent a new store key; claim live Neo4j; merge GraphGlot into the identity cut (historical fence); third operator; silent MERGE-by-name; Layer |
| **0.11.0** | **Session outline.** **Done / in package 0.19.0**. Empty cue is Recall of \(S\): kinds + hard-LIMIT exemplars (Neo4j Browser / `db.labels` + `LIMIT k` pattern). Model first if not yet in SysML, then code. Still one Recall. Name conflict among exemplars is CueConflict. | 0.10 (need pattern cue, not `--anchor`) | Dump \(S\); `getAllPages`; RAG search; third operator; `view=shell` as the outline (that is grain on a seed) |
| **0.12.0** | **SameThingAbsorb implemented.** **Done / in package 0.19.0**. Agent-gated Commit after CueConflict. Pattern collapse (labels+props), not MERGE-by-id. Distinct from ImportAbsorb. SysML nest flag still `implemented=false` (Sysmler). | 0.10 CueConflict | Silent LLM merge in Recall; name-as-identity; third operator |
| **0.13.0** | **Goldfish caller contract** (old 0.10). **Done / in package 0.19.0**. Playbook + pytest: stuffed history of maps is a fail; drop prior map rows; sparse Δ. | 0.10 teach | Patch OpenHands/SWE-agent; `rag_query`; raise \(M\); claim **1.0** |
| **0.14.0** | **Live Neo4j claimed** (old 0.11). Historical operator proof rpi5-syson @ d23cc71. **Retired** from the current package (#187): model on `MemNetArchive`; adapter and extra removed; `MEMNET_NEO4J_*` ignored. | 0.10 identity (else live claim cements leftover_MERGE_by_id) | Vendor Neo4j server; LLM↔Bolt; restore the cabinet; claim hydrate-by-hid proven on live |
| **0.15.0** | **Catalog Snap** + session strata + model Snap (old 0.12). **Done / in package 0.19.0** (#124 @ 7767ed84). Engine Snap removed in 1.0 (#377): MemNet keeps no SysML reader; a SysML tool maps its model to nodes and edges itself, opens a session with its own map and writes with `mutate`. [`extras/memnet-session-strata.md`](extras/memnet-session-strata.md). Catalog cut's own fence: that extra does not own `liveNeo4jClaimed`. | ImportAbsorb pattern match (0.10); ingest locators as props | ANN rank sessions; Absorb whole \(S\); Layer; one session per REQ |
| **0.16.0** | **Two Neo4j namespaces** (old 0.13). Was in package 0.19.0 (#127 @ c32d4c52). **Retired** with the Neo4j cabinet (#187). | 0.14 live claim | Fuse RRF/PPR into `pin_map`; `rag_query`; Snap-on-session; restore Neo4j; LLM↔Bolt |
| **0.17.0** | **HostSearch locators** (old 0.14). **Done / in package 0.19.0** (#129 @ 00e74dfb). Hook was **outside** `MemNetSystem`; locators into MutateGate / ingest; skip is valid. **`RagHostHook` code later removed** (no product caller); hosts run their own search and commit locators via mutate. | 0.16 | `rag_query` MCP; Snap-on-session |
| **0.18.0** | **Peak_L** last-resort (old 0.15). **Done / in package 0.19.0** (#128 @ dc464cd4). Topology cue on residual \(\rho^*\) when codebook miss; never default goldfish; V9 paradox pytest. | 0.5 find | Peak as default |
| **0.19.0** | **Pin-map export** (old 0.16 / [#66](https://github.com/sysci-labs/MemNet/issues/66)). **Done / in package 0.19.0** (#123 @ 2c460e7d). Ingest ≠ export. | Shaped emit | Export as Absorb |

**After 0.19 (still Later, unnumbered until a cut exists):** first-class `PORT` NODE / SCHEMA vocab freeze; full ACL modes / `session_token` (CapsPolicy already ships when enabled). N-server session pipe stays research (no cut; [#47](https://github.com/sysci-labs/MemNet/issues/47)).

**Not a `memnet-llm` `b`:** cache-hit dump vs Shape+Flash (measure, do not ship a SKU); OpenHands condenser patches; Inspect dual-tape; Letta MemFS; **pure efficiency / speed on the current goldfish loop** (that is **`0.19.c`**). Teach Cursor via user-pack `mcp-memnet`. Sibling skills repo may absorb 0.13 caller text; this engine still owns the **fail-the-stuffed-maps** test.

**0.10 MUST NOT** wait on 0.14. **0.11 MUST NOT** wait on HostSearch. **0.14 MUST NOT** happen before 0.10. Parallel only when the Depends-on cell is already shipped.

**0.8 MUST:** one dialect teach (GQL only; Layer archive only); Write = display = bounded shaped `pin_map`; session id = handoff handle; working memory ≠ corpus (no `rag_query`). Wire SSOT: [`grammar/gql-wire-profile.md`](grammar/gql-wire-profile.md).

**0.8 MUST NOT:** Peak_L / HostSearch / N-server / export / `rag_query`; second **live** cabinet claim; vendor AgensGraph/Neo4j servers; restore Layer teach or novel-writer.

**0.9 MUST NOT:** vendor a Neo4j server; hold **1.0** for live Neo4j, HostSearch, N-server, Peak_L, catalog Snap, OpenHands adoption, or GraphGlot. Extra **0.14** claimed `liveNeo4jClaimed` while the package was still 0.9.0; coordinated bump is **0.19.0**.

**0.10 MUST NOT:** wait on live Neo4j, HostSearch, Peak_L, catalog Snap, or GraphGlot.

---

## Later (unnumbered remainder)

Numbered fill is **0.10–0.19** above. This list is the overflow. **MUST NOT** treat design docs as implemented.

| Item | Notes |
|------|--------|
| First-class `PORT` NODE; SCHEMA vocab freeze | Grammar Open; ports stay properties |
| Full ACL modes / roles / `session_token` | CapsPolicy cut already ships when enabled |
| GraphGlot parse-front (#109 @ 73a63c9b) | **Shipped** as parse-front only on master. ProductGqlGate still runs after parse. Not a store. Layer stays retired. |
| N-server session pipe ([#47](https://github.com/sysci-labs/MemNet/issues/47)) | **Research** — no cut exists; **not a `b`**; **MUST NOT** treat the issue as a SemVer owns. Shared \(S\) across serve processes without Snap-on-session stays a research question. Not in 0.8; **1.0 MUST NOT** wait on it. |

### Not this repo’s SemVer (harness leftovers)

| Item | Notes |
|------|--------|
| Goldfish caller in **other** harnesses | 0.13 owns the **contract** in this repo. OpenHands/SWE-agent/Inspect patches are not `memnet-llm` SemVer. |
| Cache-hit dump vs Shape+Flash | MN-REQ-00 unmeasured. Do not pretend dump always loses. |
| Env-blob channel | Harness condenser of pytest logs ≠ MemNet Shape. |
| Eval dual-tape | Inspect (and cousins) keep a transcript for scoring; \(S\) is not that tape. |

**GQL:** agent teach/wire only. **MUST NOT** revive Layer teach.

**Durable:** the file snapshot is the durable copy. The **0.7** AgensGraph client (no runtime caller) is removed. Any future cabinet sits **behind** sessions — **not** a MemNet substitute, **not** the handoff handle, never dual-written without one owner. **MUST NOT** teach LLM ↔ Bolt as the miss path. Neo4j is retired (#187).

---

## Where we are (M-phases — all done)

| Phase | Owns | Shipped? |
|-------|------|----------|
| **M1** | GQL wire profile SSOT; Layer archive; no Layer teach | **Done** (docs) |
| **M2** | Engine/MCP: GQL accept + shaped `pin_map` emit; retire Layer/Tier A from product accept | **Done** |
| **M3** | In-repo `LLM-GUIDE` + application-notes bodies → GQL examples | **Done** for **Layer retirement**. **0.10** TARGET teach rewrite (in package 0.19.0): cue/`pin_map` + pattern Commit; leftover `--anchor` / `id:'NEW'` named leftover. |
| **M2.5** | Durable store **behind** working memory (MemNet ↔ AgensGraph hydrate/flush; one sync owner) | **Done** (0.7 adapter + operator round trip, no runtime caller). Neo4j retired (#187). Cabinet client **later removed** |

Durable (retired): [`cabinet/README.md`](cabinet/README.md). Numbered extras **0.10–0.19** above (in package **0.19.0**).

### Already shipped (from 0.4.x — do not list as deferred)

CapsPolicy ACL (off by default). Path-B ingest domains (#64) shipped in 0.4.x and are removed in 1.0 (#375, #377). Neighbourhood reserve (RSV) is removed in 1.0 (#375). ImportAbsorb + ImportGuard / CheapLlmImportGuard (`import-slice`) shipped in 0.4.x and are removed in 1.0 (#375). See [`../CHANGELOG.md`](../CHANGELOG.md) and [`../README.md`](../README.md).

---

## Locks that survive 1.0 (teach / ops)

### 1. One remote entry

| MUST | MUST NOT |
|------|----------|
| Teach Cursor remote as **`memnet-pi`** via `"url"` → streamable-http (`:18766/mcp`) | Treat project **`memnet-local`** (stdio) as the default remote/shared path |
| Keep stdio local MCP **optional / dev-only** | Document stdio and HTTP as equal “primary” remotes |

Local single-agent may still use in-process stdio when no shared graph is needed. Multitask / shared graph → HTTP or TCP only.

### 2. One dialect teach

| MUST | MUST NOT |
|------|----------|
| Teach **GQL (openCypher-shaped)** as the **only** agent wire ([`grammar/gql-wire-profile.md`](grammar/gql-wire-profile.md); family authority = openCypher CIP / oC9) | Teach Layer / Tier A as wire, peer, or accept path |
| Redefine **Write = display** as **bounded shaped GQL subgraph** via `pin_map`-class tool | Ship unbounded tabular `MATCH`/`RETURN` as primary goldfish read |
| Keep **`pin_map` as the one read** for 1.0: a cue lists its seeds (`--depth 0` = seeds only) and pages a long list opt-in (`--paged` / `--cursor`, `@STAT: pin_map_cursor`). `find` and `typed-walk` were removed (#376); `gql-read` was removed (#376) and is back as a bounded lookup (#440) | Add a second product read beside `pin_map` |
| Do **not** restore Layer / Tier A sources into `docs/` | Invent a third peer dialect |

Decision SSOT: [`adr/ADR-001-gql-agent-wire.md`](adr/ADR-001-gql-agent-wire.md) (supersession: no Layer).

### 3. One graph owner on Pi

| MUST | MUST NOT |
|------|----------|
| Bridge HTTP MCP to **`memnet serve`** (TCP `:18765`) so one process owns the store | Run HTTP MCP with a separate `InProcessEngine` **and** TCP serve as two writers |
| Default remote HTTP so tools share the serve graph | Dual-write the same mission across two engines |

### 4. Footguns (Cursor just works)

| Concern | Default / gate |
|---------|----------------|
| Host | LAN bind + `MEMNET_MCP_HTTP_TRUSTED_HOSTS` |
| Token | `products.plain-mcp` bearer (`MEMNET_GATEWAY_CONFIG`); legacy `MEMNET_MCP_HTTP_TOKEN` deprecated; Cursor `Authorization: Bearer …` |
| `view=` | Omit → shell-safe default; teach `shell` / `interior` first |

**MUST NOT** advertise empty-token LAN MCP as safe.

### 5. Working memory ≠ corpus

| MUST | MUST NOT |
|------|----------|
| Keep retrieve / generate / remember unfused. Goldfish = serial cue then `pin_map` | Add `rag_query` (or equivalent) to `memnet-mcp` |
| Host search MAY propose **locators** into MutateGate / ingest; skip is valid | Store embeddings or chunk bodies as the memory surface |
| [#73](https://github.com/sysci-labs/MemNet/issues/73) `find` (since #376 the `pin_map` cue list; `--depth 0` = seed nodes only) is **graph** lookup (then `pin_map` from labels+props), not corpus RAG. Do **not** teach copy-id then `--anchor`. When \(|Q|>1\), CueConflict on emit (0.10) | Run HippoRAG PPR / Graphiti RRF / OpenIE / ANN **inside** the engine |

Design (retired): [`extras/memnet-host-search-nest.md`](extras/memnet-host-search-nest.md). Math: [`grammar/math-skeleton.md`](grammar/math-skeleton.md). Research: [#77](https://github.com/sysci-labs/MemNet/issues/77).

---

## Related

| Path | Role |
|------|------|
| [`SHAPE.md`](SHAPE.md) | Product shape from the problem (identity SSOT) |
| [`extras/memnet-session-strata.md`](extras/memnet-session-strata.md) | Sessions as strata (not Layer); 0.15 catalog |
| [`../README.md`](../README.md) | Doctrine / how to run |
| [`adr/ADR-001-gql-agent-wire.md`](adr/ADR-001-gql-agent-wire.md) | GQL wire; no Layer |
| [`grammar/gql-wire-profile.md`](grammar/gql-wire-profile.md) | **M1 SSOT** |
| [`cabinet/README.md`](cabinet/README.md) | Retired durable cabinet (**M2.5** client removed) |
| [`grammar/math-skeleton.md`](grammar/math-skeleton.md) | 0.5 Recall/Commit math |
| [`extras/memnet-host-search-nest.md`](extras/memnet-host-search-nest.md) | Host search nest (retired; no MemNet hook) |
| [`application-notes/examples/inverting-amplifier-gql-case-study.md`](application-notes/examples/inverting-amplifier-gql-case-study.md) | InvAmp GQL case study |
| [`../sysml-models/models/root.sysml`](../sysml-models/models/root.sysml) | Nested SysML outline |
| [`../parts/memnet-mcp/README.md`](../parts/memnet-mcp/README.md) | HTTP env / Pi paste |
| [`operations/multi-agent-sessions.md`](operations/multi-agent-sessions.md) | Multitask transport MUST |
| [`../.cursor/mcp.json.example`](../.cursor/mcp.json.example) | `memnet-pi` primary |
