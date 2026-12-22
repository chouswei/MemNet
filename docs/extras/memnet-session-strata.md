# Sessions as strata (not Layer)

**Status:** 0.15 engine in package 0.19.3 (the SysML reader and catalog Snap were removed in 1.0, #377) — **not** a SemVer gate for **1.0**, **not** Layer / Tier A.  
**Audience:** product developers. British English.  
**Homograph.** *Layer* in this repo means the **retired dialect** (ADR-001). Do **not** teach it. Below, a **stratum** is a **named session** \(S_i\), not a wire tier and not `view=shell`.

**Locked:** one GQL dialect; Write = display; chat never SSOT; no `rag_query`; Absorb = Path-B slice only; do not raise goldfish \(M\). Wire: [`gql-wire-profile.md`](../grammar/gql-wire-profile.md). Cabinet (retired): [`../cabinet/README.md`](../cabinet/README.md). Multitask: [`../multi-agent-sessions.md`](../operations/multi-agent-sessions.md).

---

## Thesis

The old instinct (one fat \(S\), strata *inside* the dialect) is how Layer happened. The replacement is already in doctrine and under-taught:

**Partition the haystack into more sessions. Goldfish relatives of one cue in one session. Join with Absorb (slice), not merge, not ANN.**

That *is* “sessions as layers”: each stratum has a **session id**, a schema map, a budget \(M\), and a Shape. Token saving on a SysML SSOT is those two moves together: **relatives**, not the load tree; **sub-unit in another session**, not a nested dump. The catalog of ids is itself a small session (or a Snap of `session=` locators). The lead mission stays Path A until a second haystack or a second writer earns a new id.

---

## What a stratum is

| Kind | Session | Goldfish read | Write | Join |
|------|---------|---------------|-------|------|
| **Mission** | Lead \(S\) (Path A) | `pin_map` on live `TSK`/`USR` | Mutate Δ | Default; peers re-`pin_map` |
| **Member** | Worker \(S_w\) (Path B) | Same, under write scope | Mutate in \(S_w\) | Absorb a **slice** into lead |
| **Library pins** | \(S_{\mathrm{lib}}\) | `pin_map` of locators | Mutate locators only | Snap from corpus **into** \(S_{\mathrm{lib}}\); do not Absorb library nodes |
| **Catalog** | Index of `session=` ids | `view=shell` on the index, then one interior map | Parent mints/settles session rows | Look = `pin_map(session=…)`; join = Absorb slice |

Cabinet hydrate/flush is **not** a stratum. It is persistence of **one** named \(S\). An external corpus library is **not** a session; the caller may `mutate` locators into \(S_{\mathrm{lib}}\). (The 0.16 two-Neo4j-namespaces extra is retired, #187.)

`view=shell` / `interior` is **grain inside one \(S\)**, not a second session. Env blobs stay in the outer harness.

---

## When to mint a new session

Mint \(S_{i+1}\) when **at least one** holds:

1. **Different haystack** — library locators vs this mission’s `TSK`/`USR`.
2. **Different writer** that must not share Path A (Path B member; Absorb later).
3. **Over \(M\)** after narrowing ego and `view=shell` — partition, do not raise \(M\).

**MUST NOT** mint a session per `TSK` (HiAgent subgoal replace is **settle in \(S\)**, not a new id). **MUST NOT** mint a session per source **file** as a coding habit (`MOD_*` stay nodes in the mission). **Exception:** a **model Snap** (below) **does** mint several sessions — those are partitions of **one** model, not one session per disk file. **MUST NOT** mint a session so the catalog “looks like RAG.” Empty catalog seed → skip.

**Cross-session walk (#442, opt-in).** A graph that is sharded across sessions (Datumleaf's part graph split by manufacturer, say) is not a stack of strata: its cross-shard links are ordinary edges that happen to cross a session. For that case `pin_map --cross-hops N` (MCP `cross_hops`) follows PROXY nodes and `session=` + `qname=` / `requirementId=` locators into the target sessions, within the hop bound and the one reply's `max_rows`, and lists what it did not follow as `@FRONTIER` (LLM-GUIDE, "Cross-session walk"). It is not the default and it does not change the goldfish below: a catalog row with `session=` alone still names a whole session, which the walk never opens (`no_target`), and a strata read stays one catalog shell, then one interior `pin_map`.

V5 still holds: \(N\) interior maps on overlapping egos waste LAW. Across strata, the goldfish is **one** catalog shell (or skip) **then** **one** `pin_map` on the chosen `session=`. Not \(N\) maps in one generate.

---

## Goldfish across strata

```text
q  →  catalog Shape (session= ids, M≈50)
       empty → skip
       hit   → pin_map(session=S*)              # one interior this generate
                child session= needed → drop map; next generate pin_map(S_child)
                mutate Δ on S* only
                Path B: Absorb slice → lead
```

Same token law as one session: few LLM tokens; emit **co-responds** to \(q\). Recurse **across generates** (session in session), not \(N\) maps in one prompt. Sibling interiors whose parent shell is already in `.sysml` MAY be built as **parallel** `TSK_*` on disjoint `session=` ids ([`../application-notes/llm-sysml-v2-modeling.md`](../application-notes/system/llm-sysml-v2-modeling.md)). The catalog is a codebook of **session ids**, not passages. Ranking catalogs with cosine is Snap-on-sessions (forbidden). `find` on the catalog is seed-only, then Shape.

**Path A first.** One shared mission id is the cheap stratum. Path B and \(S_{\mathrm{lib}}\) are the expensive ones. Workers **MUST NOT** open a library session unless the parent assigned it.

---

## Steal / reject

| Cousin | Steal | Reject |
|--------|-------|--------|
| Archived **Layer** dialect | Nothing on the wire | Dual teach; strata as syntax |
| HiAgent subgoal replace | Settle finished `TSK_*` in **the same** \(S\) | One session per subgoal |
| Letta `system/` vs `$MEMORY_DIR` | Working vs cabinet **files** ≈ mission vs hydrate | Prose blocks as Shape; archival **inside** `pin_map` |
| OpenHands condenser | Summarise **env events** in the harness | Summarise as a MemNet stratum |
| GraphRAG communities | Partition a fat **library** into more \(S_{\mathrm{lib}}\) | Community reports as goldfish; Leiden in-engine |
| `view=shell` | Dual grain **inside** \(S\) | Calling shell a “layer session” |

---

## Critical objections

**1. Name.** If we say “layer” in teach, agents revive Layer. Product word = **session** / **stratum**. Catalog rows are `session=` locators.

**2. Explosion.** Unbounded session mint is GraphRAG global with extra ids. The mint rule above is the rate cap. Catalog \(M\) is the same \(M\).

**3. Absorb of whole \(S\)** is option C (forbidden). Slice only. Merging strata in chat is dump.

**4. Catalog as RAG.** A directory of sessions is still **named**. `find` then skip. Do not RRF session ids.

**5. 0.10 caller.** Stuffing maps from **every** stratum into one chat list is worse than one fat \(S\). Goldfish **drops** the previous map, including catalog rows, unless \(q\) still names that session.

**6. ACL.** CapsPolicy is per session when enabled. A stratum stack is not a privilege ladder unless GRANT says so. Do not invent Layer-like clearance in GQL labels.

---

## SysML: Snap **one model** into multiple sessions

The Snap is of **one model** (a load tree / root package). The sessions are **strata of that Snap**, not a pile of unrelated library stores.

MemNet keeps no SysML reader (#377): a SysML tool maps its model to nodes and edges itself, opens a session with its own map and writes with `mutate`. Below, Snap is that caller's job, not a MemNet verb.

**As-is (1.0).** The `ingest_sysml` / `snap model` reader (MN-REQ-11.16, 11.17), its `ingest_budget` refusal and the bundled SysML map were removed in 1.0 (#377). **`modelbasedPrj-*` are repo-based: `.sysml` stays structural SSOT there; MUST NOT use SysMLEdge as model SSOT on that family. This engine checkout is different: the desk memnet is the model truth and `sysml-models/` is its export only.** Downstream `SysMLEdgePrj-*` bound overlays: the desk graph is working model SSOT; MemNet remains a campaign cache.

**Wrong reading of “strata”.** Opening a new session for each file on disk and calling that Snap. That is N ingests, not **one model Snap**. Files are how this repo **stores** packages; they are not the Snap cardinality.

**Right reading.** `Snap(model) → (S_{\mathrm{cat}}, S_1, \ldots, S_k)`. One catalog plus \(k\) interiors, all **about the same model**. Goldfish still **one** \(S\) per generate. Join interiors with catalog look or Absorb a **slice** into the mission — not one `pin_map` across stores, not session merge.

### What “SysML layer” broke in the removed Snap

`ingest_sysml` (removed in 1.0, #377) walked braces and emitted `:contains` from parent to child (`contains_{parent}_{nid}`). That **is** SysML nesting, flattened into **one** session graph. Goldfish then pays for the nest:

| Issue | What happens in one session | Session stack |
|-------|-----------------------------|---------------|
| **PKG degree peak (V9)** | Raw `contains` fan makes `PKG` / root look like \(\mathrm{Peak}_L\). Shell of the model is the parent tree, not `REQ_MN_REQ_00`. | Catalog holds package **roots** as `session=` locators. Interior \(S_{\mathrm{req}}\) has REQ neighbourhood without the deploy nest. Topology cue is not required. |
| **Abstraction layers smashed** | Requirements, structure, verify, connections share one ego walk. `pin_map` depth 2 mixes layers. | Each SysML package (MBSE layer of **this** model) is an interior. Cue names the layer via catalog, then one Shape. |
| **`view=` vs SysML `view def`** | Ingest maps `view def` → `PRT`. Agents confuse `pin_map view=shell` with SysML views. | SysML `view`/`viewpoint` pins stay in the package interior. `view=` stays grain **inside one session**. Different words, different sessions if still over \(M\). |
| **Satisfy across layers** | `satisfies` only resolves if both ends were in the **same** ingest index. Cross-package miss was silent: Snap dropped the edge (`_edges_in` / per-package index). | Same Snap, two interiors. Catalog carries the satisfy as locators (`session=` + `qname=` on both ends, or a package-pair edge when unique ends exceed \(M\)). Interiors have **no** dangling dest node. `@WRN: cross_cut` counts the resolved cuts. Unresolved target is `@WRN: cross_cut_miss`. Second look or Absorb a slice — not a merged store and not a silent drop. |
| **Truncation as Shape** | `max_rows` / shell 8+12 / ingest mid-brace **look** complete; children and `satisfy` vanish. Same class of lie as silentPickOneRoot. Raising \(M\) only hides it. | \(M\) is a **fit test**. Interior reconstruct **fits whole** or Recall refuses. Split the nest (recurse); do not clip. |
| **Layer dialect relapse** | Nesting *feels* like MemNet Layer / Tier A, so agents revive the archived wire. | Nesting is **session ids**, GQL only. No `layer=` property. |

So: **SysML can nest everything.** Encoding that tree as `:contains` in one session (then clipping `pin_map`) is the bug. Multiple sessions of **one model Snap** are the encoding — **budget cuts on the containment tree**, not a kind zoo of layer sessions.

`Peak_L` (0.18 extra) stays last-resort for leftover `contains` **inside** an interior. It is not the fix for model-wide nesting. It is not default goldfish.

**Two budgets.** The caller's write = Commit into **that interior** (error if the subtree still will not fit — do not Commit a partial brace). Goldfish \(M\approx 50\) = Shape of that interior **whole** (about \(2M \approx 100\) pins per interior, MN-REQ-11.17). If it will not fit, cut again under the **same model Snap**. Do not raise goldfish \(M\). Do not `rag_query` `.sysml` bytes. Do not teach silent `max_rows` as Shape. A load tree of about 10k pins is this Snap: catalog plus interiors that fit, then one `pin_map` per generate. It is not one session of 10k, and it is not one session per requirement (`oneSessionPerReq=false`). Named sessions cap at 1024 (`MEMNET_MAX_SESSIONS`).

**Gap at that size (removed reader, 1.0, #377).** Projection aborted a single file above `max_nodes` (default 2000) or `max_edges` (default 2000) before `_split_interior` runs. This product model (1092 pins, 9 files) now fits those ingest caps; a ~10k file still does not Snap at the default. `_split_interior` is one shot: a kind band or a `qname` prefix of two segments, with no recurse. Lifting the cap on this tree Commits interiors still over \(2M\) (`MemNet` PRT 268, POR 198, `MN_REQ_00_MissionBridge` 114) and also mints one session per package-level requirement usage. A 10k sibling-usage package would head for the 1024 session cap; a 10k nest under one two-segment `qname` would Commit one fat interior. Model law is the recursive fit cut. That cutter is not what the code does.

### Interior grain (of the model)

Cut wherever a subtree exceeds ~2\(M\). A convenient **first** cut is the SysML **package** / `private import` tree, not “whatever `.sysml` files exist.” Recurse into nested `part` / `requirement` / other roots when that package still will not fit. Kind-band (REQ vs PRT) is optional only when kinds actually partition the haystack — the nest does not stay in bands. Application teach: [`../application-notes/llm-sysml-v2-modeling.md`](../application-notes/system/llm-sysml-v2-modeling.md).

Worked example — **this product model** (`ProjectMemNet` / `root.sysml` imports):

| Interior of **one** Snap | Package haystack |
|--------------------------|------------------|
| \(S_{\mathrm{req}}\) | `MemNetRequirements` |
| \(S_{\mathrm{ver}}\) | `MemNetVerification` |
| \(S_{\mathrm{dep}}\) | `MemNet` first; **recurse** when the part nest still will not fit \(M\) |
| \(S_{\mathrm{beh}}\) | `MemNetBehaviour` |
| \(S_{\mathrm{con}}\) | `MemNetConnections` |
| \(S_{\mathrm{cat}}\) | Root: `session=` + `qname=` of those packages (not the atoms) |

Mission \(S\) is **not** an interior of the model Snap. It holds `TSK_model_*` and locators into the catalog. The model Snap’s output is the **stack** \((S_{\mathrm{cat}}, S_{\mathrm{req}}, \ldots)\).

**MUST NOT** one session per `requirement def` or nested usage. **MUST NOT** dump the whole model into the mission or into a single library session. **MUST NOT** Snap a second interior for a `qname=` that already has a catalog `session=` — the parent **presents** that id (`typedBy` + `session=`); look = `pin_map` that \(S\); join = Absorb slice. **MUST NOT** Layer dialect. **MUST NOT** emit a truncated Shape of a fat nest.

### Snap loop (one model)

```text
Snap(ProjectMemNet)
  mint S_cat, S_req, S_ver, …          # one stack, one model
  project each package → Commit into its S_i   # locators, idempotent
  S_cat := session= + qname= of package roots

q = REQ_MN_REQ_00
  → pin_map(S_cat) or skip
  → pin_map(session=S_req, anchor=REQ_MN_REQ_00)   # one interior
  → edit the .sysml SSOT
  → mutate that package into S_req
  → mission Δ: TSK / TOUCHES only
```

`satisfy` from a part interior to a requirement interior: two interiors of the **same** Snap. Catalog Shape names both ends with `session=`. Second look, or Absorb a slice into the mission. Interiors MUST NOT grow a dangling dest node. No edge that points at another session’s store hid.

**Engine history.** `ingest_sysml(path, session=current)` was 1→1 and `memnet snap model` was 1→k (both removed in 1.0, #377). The SysML tool now walks the root, mints the stack, partitions and Commits with `mutate`. Caller 0.13 still drops old maps so the stack does not refill the prompt.

### Steal / reject (SysML)

| Cousin | Steal | Reject |
|--------|-------|--------|
| `root.sysml` imports | One model, several packages | Treating each file as an independent Snap |
| Package / part / requirement / **usage** tree | Interior grain = **fit**; defs vs usages = two interiors of **one** Snap | Flattening `:contains`; clipping `max_rows`; exploding multiplicity; pasting `subsets` ancestor; one session per leaf; Leiden |
| 6-step modelling note | Cue TSK → edit SSOT → delta; **any** nest kind | Chat as SSOT for `qname=`; one loop per construct name |
| Product vs application ([`../SHAPE.md`](../SHAPE.md)) | Same Snap-model grain downstream | Import `MemNetRequirements` into a customer load tree |

---

## SemVer

Fits **0.15 Catalog Snap** (in package 0.19.3; engine removed in 1.0, #377). **SysML model Snap** = one model → session stack. **0.13** owns the caller that does not keep the stack in one prompt. **1.0 MUST NOT** wait.

**MUST NOT** ship: Layer accept; `SessionMerge*`; ANN of the catalog; a `layer=` property as wire; HostSearch nested under `MemNetSystem`.

---

## Related

| Path | Role |
|------|------|
| [`gql-wire-profile.md`](../grammar/gql-wire-profile.md) | `view=` grain **inside** one \(S\) |
| [`../adr/ADR-001-gql-agent-wire.md`](../adr/ADR-001-gql-agent-wire.md) | No Layer |
| [`../multi-agent-sessions.md`](../operations/multi-agent-sessions.md) | Path A / Path B |
| [`../cabinet/README.md`](../cabinet/README.md) | Retired cabinet; file snapshot is the durable copy |
| [`../application-notes/llm-sysml-v2-modeling.md`](../application-notes/system/llm-sysml-v2-modeling.md) | Loop: relatives + sub-unit sessions |
| [`../../docs/case-studies/sysml-session-nest-cuts-case-study.md`](../../docs/case-studies/sysml-session-nest-cuts-case-study.md) | Evidence: Turns A–I |
