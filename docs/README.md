# MemNet documentation

Two classes only. **Developers** — engine, MCP, GQL wire, and agent operating doctrine. **Applications** — how to apply MemNet in downstream work.

Hub: [`AGENTS.md`](../AGENTS.md) · layout: [`LAYOUT.md`](../LAYOUT.md) · doctrine entry: [`README.md`](../README.md).

## Load order (agents)

1. Repo [`README.md`](../README.md) — what MemNet is and how to run it.
2. [`SHAPE.md`](SHAPE.md) — product from the problem.
3. [`grammar/gql-wire-profile.md`](grammar/gql-wire-profile.md) — **M1** agent wire (GQL only).
4. [`LLM-GUIDE.md`](LLM-GUIDE.md) — goldfish loop.
5. **One job folder** below — do not load every note.

Do **not** teach Layer / Tier A. **1.0** = claim of 0.5–0.8 (unclaimed).

---

## Identity

| Doc | Role |
|-----|------|
| [`SHAPE.md`](SHAPE.md) | Product shape from the problem (0.8 teach) |
| [`cap-contract.md`](cap-contract.md) | Hard caps a product gate can hit: refuse vs clip, wire output, integrator checklist; admin usage report pointer (MN-REQ-06.11) |
| [`ROADMAP.md`](ROADMAP.md) | **SemVer SSOT** — locked `a.b.c`; extras 0.10–0.19 in Hatch **0.19.11** |
| [`adr/ADR-001-gql-agent-wire.md`](adr/ADR-001-gql-agent-wire.md) | Accepted: GQL wire; **no Layer** |

## Wire — `grammar/`

GQL + 0.5 math + openCypher spelling. Index: [`grammar/README.md`](grammar/README.md).

| Doc | Role |
|-----|------|
| [`grammar/gql-wire-profile.md`](grammar/gql-wire-profile.md) | **M1 SSOT** — GQL wire + shaped-read |
| [`grammar/math-skeleton.md`](grammar/math-skeleton.md) | **0.5 math SSOT** — Recall(\(q\)) / Commit(\(\Delta\)) |
| [`grammar/openCypher.bnf`](grammar/openCypher.bnf) | Official BNF (Apache-2.0) |

## Cabinet — `cabinet/`

**Retired.** The durable cabinet client is removed; the file snapshot is the durable copy. Note: [`cabinet/README.md`](cabinet/README.md).

## Extras — `extras/`

Shipped extras and remaining design notes. Index: [`extras/README.md`](extras/README.md).

| Doc | Role |
|-----|------|
| [`extras/memnet-neighbourhood-reserve.md`](extras/memnet-neighbourhood-reserve.md) | Neighbourhood reserve (RSV shipped; this file is still the design note) |
| [`extras/memnet-host-search-nest.md`](extras/memnet-host-search-nest.md) | **Retired** — host locators into MutateGate; no MemNet hook ships |
| [`extras/memnet-session-strata.md`](extras/memnet-session-strata.md) | Sessions as strata (not Layer); 0.15 catalog Snap |
| [`extras/memnet-security-multi-agent.md`](extras/memnet-security-multi-agent.md) | Session ACL / multi-agent (design) |

## Operations — `operations/`

Multitask MUST for this product. Index: [`operations/README.md`](operations/README.md).

| Doc | Role |
|-----|------|
| [`operations/multi-agent-sessions.md`](operations/multi-agent-sessions.md) | Multitask operating model (as-is 0.8; RSV + Path-B ingest shipped; full ACL modes to-be) |
| [`operations/honesty-c-wire-audit.md`](operations/honesty-c-wire-audit.md) | 0.19.10 CueMiss/Peak_L vs CueConflict; snapshot locator SCHEMA warn; Path-B SysML CON; Truncation; hid emit audit |
| [`operations/tip-memnet-access-portal.md`](operations/tip-memnet-access-portal.md) | Sidecar: keyed tip MemNet MCP access (invite, Google, Bearer; tip≠face; not sysmledge) |
| [`operations/memnet-lan-mcp-front.md`](operations/memnet-lan-mcp-front.md) | Later invent #191: ClusterRoute — one MCP catalogue over N LAN serves (tip≠face; not shipped) |
| [`operations/product-gateway-contract.md`](operations/product-gateway-contract.md) | Product gateway on memnet-mcp (MN-REQ-06.12): route by product, house, or session |
| [`operations/cluster-route-vs-slice-hand-carry.md`](operations/cluster-route-vs-slice-hand-carry.md) | Two named moves: ClusterRoute vs SliceHandCarry (#191 / #47 cousin; inventOnly) |
| [`operations/admin-usage-report.md`](operations/admin-usage-report.md) | Admin-only serve usage JSON for a product-gate admin MCP (opaque alias; not agent MCP) |
| [`operations/safe-upgrade.md`](operations/safe-upgrade.md) | Drain, restart, and restore a live serve inside memnet serve (MN-REQ-06.14) |
| [`operations/backup.md`](operations/backup.md) | Hourly checkpoint of loaded sessions, restic to R2, weekly restore check (MN-REQ-06.15) |
| [`operations/live-persist.md`](operations/live-persist.md) | Opt-in live persist worker: enable, files, metrics, drain on stop (MN-REQ-06.20) |
| [`operations/one-session-per-document.md`](operations/one-session-per-document.md) | One MemNet session per document over loopback serve (no MCP front) |

## Design notes — `design/`

| Doc | Role |
|-----|------|
| [`design/serve-concurrency.md`](design/serve-concurrency.md) | Serve concurrency under desk load (proposal; nothing built) |
| [`design/incremental-persist.md`](design/incremental-persist.md) | Incremental live persist, stage 1 (MN-REQ-06.20; worker built, off by default; restore from live planned; stage 2 delta log planned, not approved) |

Product skill: [`.cursor/skills/memnet-reference/`](../.cursor/skills/memnet-reference/). SysML trail: MN-REQ-12 → [`sysml-models/outputs/multitask-case-study.md`](../sysml-models/outputs/multitask-case-study.md).

---

## Applications — `application-notes/`

Shared contract: [`application-notes/README.md`](application-notes/README.md). Dialect: **GQL only**.

### System

| Doc | Role |
|-----|------|
| [`application-notes/system/llm-system-dev-multitask.md`](application-notes/system/llm-system-dev-multitask.md) | Multitask in `modelbasedPrj-*` (git model SSOT; MUST NOT SysMLEdge) / `SysMLEdgePrj-*` (bound desk when SysMLEdge-based) |
| [`application-notes/system/llm-unsync-checkpoint-pipeline.md`](application-notes/system/llm-unsync-checkpoint-pipeline.md) | Unsync checkpoint pipeline (roles, Bind atoms, checkpoint kinds; cite, do not fork transport) |
| [`application-notes/system/llm-software-development.md`](application-notes/system/llm-software-development.md) | Multi-turn coding |
| [`application-notes/system/llm-sysml-v2-modeling.md`](application-notes/system/llm-sysml-v2-modeling.md) | SysML model host; relatives + sub-unit sessions; MemNet is campaign memory |
| [`../sysml-models/outputs/sysml-session-nest-cuts-case-study.md`](../sysml-models/outputs/sysml-session-nest-cuts-case-study.md) | Evidence: Turns A–I |
| [`application-notes/system/llm-build-on-memnet.md`](application-notes/system/llm-build-on-memnet.md) | Custom MCP + skill pack |

### Domains

| Doc | Role |
|-----|------|
| [`application-notes/domains/llm-tech-docs-decomposition.md`](application-notes/domains/llm-tech-docs-decomposition.md) | Manual / SCPI decomposition |
| [`application-notes/domains/llm-circuit-schematic.md`](application-notes/domains/llm-circuit-schematic.md) | Circuit schematic (GQL; see case study) |
| [`application-notes/domains/llm-nodal-analysis-formulas.md`](application-notes/domains/llm-nodal-analysis-formulas.md) | Nodal method (GQL; see case study) |
| [`application-notes/domains/llm-daily-news.md`](application-notes/domains/llm-daily-news.md) | Batch RSS digest |
| [`application-notes/domains/llm-mud.md`](application-notes/domains/llm-mud.md) | Multiplayer MUD |

### Examples

| Doc | Role |
|-----|------|
| [`application-notes/examples/inverting-amplifier-gql-case-study.md`](application-notes/examples/inverting-amplifier-gql-case-study.md) | InvAmp GQL-wire case study |
| [`application-notes/examples/inverting-amplifier-memnet.md`](application-notes/examples/inverting-amplifier-memnet.md) | InvAmp math SSOT |

**Multitask (application):** [`.cursor/skills/memnet-multitask/`](../.cursor/skills/memnet-multitask/); ops MUST from [`operations/multi-agent-sessions.md`](operations/multi-agent-sessions.md).
