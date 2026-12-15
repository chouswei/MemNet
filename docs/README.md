# MemNet documentation

The docs fall into two classes. Developer docs cover the engine, the MCP server, the GQL wire, and agent operating rules. Application notes show how to apply MemNet in downstream work.

Start with the repository [`README.md`](../README.md): what MemNet is, install, quickstart and configuration. Contributor rules: [`AGENTS.md`](../AGENTS.md) and [`LAYOUT.md`](../LAYOUT.md). Release notes: [`CHANGELOG.md`](../CHANGELOG.md).

## Topics

| Topic | Where |
|-------|-------|
| Agent loop, session open, error table, core MCP tools, CLI quick reference | [`LLM-GUIDE.md`](LLM-GUIDE.md) |
| PROXY nodes and `follow_proxy` | [`LLM-GUIDE.md`](LLM-GUIDE.md) ("PROXY nodes") |
| Session copy (`session copy`, `session_copy`) | [`LLM-GUIDE.md`](LLM-GUIDE.md) ("Session copy") |
| Live persist and save spacing | [`operations/live-persist.md`](operations/live-persist.md) |
| Environment variables | [`../README.md`](../README.md) ("Configuration") and [`../.env.example`](../.env.example) |

## Load order (agents)

1. Repository [`README.md`](../README.md): what MemNet is and how to run it.
2. [`SHAPE.md`](SHAPE.md): the product shape, derived from the problem.
3. [`grammar/gql-wire-profile.md`](grammar/gql-wire-profile.md): the agent wire (GQL only).
4. [`LLM-GUIDE.md`](LLM-GUIDE.md): the goldfish loop.
5. One job folder below. Do not load every note.

Do not teach Layer or Tier A. Version 1.0 is the claim of 0.5 to 0.8 and is not claimed yet.

---

## Identity

| Doc | Role |
|-----|------|
| [`SHAPE.md`](SHAPE.md) | Product shape from the problem (0.8 teach) |
| [`cap-contract.md`](cap-contract.md) | Hard caps a product gate can hit: refuse vs clip, wire output, integrator checklist; admin usage report pointer (MN-REQ-06.11) |
| [`ROADMAP.md`](ROADMAP.md) | **SemVer SSOT**: locked `a.b.c`; package 0.22.2; extras 0.10–0.19 unchanged |
| [`adr/ADR-001-gql-agent-wire.md`](adr/ADR-001-gql-agent-wire.md) | Accepted: GQL wire; **no Layer** |

## Wire format

GQL + 0.5 math + openCypher spelling. Index: [`grammar/README.md`](grammar/README.md).

| Doc | Role |
|-----|------|
| [`grammar/gql-wire-profile.md`](grammar/gql-wire-profile.md) | GQL wire and shaped read (source of truth) |
| [`grammar/math-skeleton.md`](grammar/math-skeleton.md) | 0.5 math: Recall(\(q\)) and Commit(\(\Delta\)) (source of truth) |
| [`grammar/openCypher.bnf`](grammar/openCypher.bnf) | Official BNF (Apache-2.0) |

## Cabinet (retired)

**Retired.** The durable cabinet client is removed; the file snapshot is the durable copy. Note: [`cabinet/README.md`](cabinet/README.md).

## Extras

Shipped extras and remaining design notes. Index: [`extras/README.md`](extras/README.md).

| Doc | Role |
|-----|------|
| [`extras/memnet-neighbourhood-reserve.md`](extras/memnet-neighbourhood-reserve.md) | Neighbourhood reserve (RSV shipped; this file is still the design note) |
| [`extras/memnet-host-search-nest.md`](extras/memnet-host-search-nest.md) | Retired: host locators go through MutateGate; no MemNet hook ships |
| [`extras/memnet-session-strata.md`](extras/memnet-session-strata.md) | Sessions as strata (not Layer); 0.15 catalog Snap |
| [`extras/memnet-security-multi-agent.md`](extras/memnet-security-multi-agent.md) | Session ACL / multi-agent (design) |

## Operations

Multitask rules (MUST) for this product. Index: [`operations/README.md`](operations/README.md).

| Doc | Role |
|-----|------|
| [`operations/multi-agent-sessions.md`](operations/multi-agent-sessions.md) | Multitask operating model (as-is 0.8; RSV + Path-B ingest shipped; full ACL modes to-be) |
| [`operations/honesty-c-wire-audit.md`](operations/honesty-c-wire-audit.md) | 0.19.10 CueMiss/Peak_L vs CueConflict; snapshot locator SCHEMA warn; Path-B SysML CON; Truncation; hid emit audit |
| [`operations/tip-memnet-access-portal.md`](operations/tip-memnet-access-portal.md) | Sidecar: keyed tip MemNet MCP access (invite, Google, Bearer; tip≠face; not sysmledge) |
| [`operations/memnet-lan-mcp-front.md`](operations/memnet-lan-mcp-front.md) | #191 (closed): ClusterRoute over N LAN serves; shipped cut is the product gateway, rest inventOnly (tip≠face) |
| [`operations/product-gateway-contract.md`](operations/product-gateway-contract.md) | Product gateway on memnet-mcp (MN-REQ-06.12): route by product, house, or session |
| [`operations/one-front-desk.md`](operations/one-front-desk.md) | One front desk (MN-REQ-06.22): the gateway fronts every desk; plain MCP through it is planned |
| [`operations/cluster-route-vs-slice-hand-carry.md`](operations/cluster-route-vs-slice-hand-carry.md) | Two named moves: ClusterRoute vs SliceHandCarry (#191 / #47 cousin; inventOnly) |
| [`operations/admin-usage-report.md`](operations/admin-usage-report.md) | Admin-only serve usage JSON for a product-gate admin MCP (opaque alias; not agent MCP) |
| [`operations/safe-upgrade.md`](operations/safe-upgrade.md) | Drain, restart, and restore a live serve inside memnet serve (MN-REQ-06.14) |
| [`operations/backup.md`](operations/backup.md) | Hourly checkpoint of loaded sessions, restic to R2, weekly restore check (MN-REQ-06.15) |
| [`operations/request-log.md`](operations/request-log.md) | Opt-in per-request serve log (one JSON line per request, size-rotated) |
| [`operations/live-persist.md`](operations/live-persist.md) | Opt-in live persist worker: enable, files, metrics, save spacing, drain on stop (MN-REQ-06.20) |
| [`operations/one-session-per-document.md`](operations/one-session-per-document.md) | One MemNet session per document over loopback serve (no MCP front) |

## Design notes

| Doc | Role |
|-----|------|
| [`design/serve-concurrency.md`](design/serve-concurrency.md) | Serve concurrency under desk load (proposal; nothing built) |
| [`design/incremental-persist.md`](design/incremental-persist.md) | Incremental live persist, stage 1 (MN-REQ-06.20; worker, restart restore from live and save spacing built, off by default; stage 2 delta log planned, not approved) |

Product skill: [`.cursor/skills/memnet-reference/`](../.cursor/skills/memnet-reference/). SysML trail for MN-REQ-12: [`sysml-models/outputs/multitask-case-study.md`](../sysml-models/outputs/multitask-case-study.md).

---

## Application notes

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
