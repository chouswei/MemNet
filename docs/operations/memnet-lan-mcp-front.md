# LAN MCP front (several MemNet serves)

Research [#191](https://github.com/sysci-labs/MemNet/issues/191) (closed): **one front** in front of **N LAN `memnet serve` backends**. Named move: **ClusterRoute** — where the session lives. Engine/tip topology only (**tip≠face**). Not the SysMLEdge product face. Not AccountFace. Not InvenTree.

**Status:** the shipped cut is the product gateway, `memnet-mcp --transport gateway` (0.19.20, MN-REQ-06.12, [`product-gateway-contract.md`](product-gateway-contract.md)). It is why #191 is closed. It shipped in 0.19.20, when the changelog recorded it as "Not deployed"; it has been deployed since as the front desk (MN-REQ-06.22, [`one-front-desk.md`](one-front-desk.md)). Status of record is in [`product-gateway-contract.md`](product-gateway-contract.md). The rest of the catalogue below (agent MCP tools that route by session, same-sid relocate) stays inventOnly on the parent part `MemNetLanMcpFront`; this note added no engine code and no SemVer of its own. What the gateway covers, question by question, is in [What the gateway covers](#what-the-gateway-covers).

**Two moves, do not conflate:** ClusterRoute (this note) is **not** SliceHandCarry. Contrast: [`cluster-route-vs-slice-hand-carry.md`](cluster-route-vs-slice-hand-carry.md).

Model: `MemNetLanMcpFront` outside `MemNetSystem` (`MN-REQ-06.9` / `MN-VER-06-S07`). Case study: [`docs/case-studies/lan-mcp-front-case-study.md`](../../docs/case-studies/lan-mcp-front-case-study.md).

**Cousin, not the same invent:** [#47](https://github.com/sysci-labs/MemNet/issues/47) / **SliceHandCarry** is a bounded copy into **another** session (handoff ≠ live hop; `import_slice` was removed in 1.0, #375). This note is **one MCP catalogue + N backends** (where the session lives). Cross-host slice still uses export→file copy→`mutate`, or `session_save` / `session_load`. `import_slice(from_url=…)` is **not** shipped.

Distinct from **MN-REQ-06.6** (`MemNetOpsFleet`): one droplet MemNet MCP bound to **that host’s** serve; device registries stay independent.

Any host that runs `memnet-mcp` installs `pip install 'memnet-llm[mcp]'`.

The sections from Placement to Rate cap are the research answers. Where the gateway differs from them, the gateway section below says so.

## Placement and routing

`SessionOwnerRegistry` is the owner of a session (sid → `backendId`). **Explicit pin** of a new session to a live backend is allowed. Silent hash of sid is **not** the sole routing policy (hash MAY hint placement; the registry row is the owner).

| Call | Behaviour |
|------|-----------|
| `session_open` | Honour an explicit pin if that backend is live; else pick a live backend, **write** the registry, forward open to that serve |
| `session_list` | Union reachable backend catalogues; each row tagged with owner `backendId`. MUST NOT look complete if any backend clipped or was unreachable |
| `session_current` | One current sid for this MCP connection, owned by exactly one backend. Owner down → loud fail |

## One owner per session

A session lives on **exactly one** serve. No cross-backend graph merge. Commit / `mutate` stays the owning serve’s one gate.

## Recall across backends

`pin_map` MUST NOT span sessions on different backends in one call. Copying atoms into another session is **SliceHandCarry**, not this cluster route.

## Caps and truncation

Hard `max_rows` / hops and truncation flags (`## Truncation`) MUST survive routing. A multi-backend answer MUST NOT look complete if any backend clipped or was unreachable.

## Failure

`serve_status` is **per-backend**. Owner backend down **fails loudly** (no silent retry on another serve). Session move is optional save then load via the snapshot dir — **not** silent migrate.

## TTL / expire-save

A deployment has **one** expired-session store: a single node's own snapshot dir, or in a cluster the store node's dir, reached by the other nodes through that node's serve (no network filesystem). Setup: [shared-expire-store](shared-expire-store.md). A shared graph DB under backends is retired ([#189](https://github.com/sysci-labs/MemNet/issues/189)).

## Auth and ACL

Session ACL follows the session to its backend. The LAN hop front↔backend needs its own auth (not an open port). **SysteMirage CEO lock:** no unauthenticated MemNet MCP on the public internet.

## Rate cap

Per-session (unchanged; MN-REQ-13 rate cap \(R\)). Per-backend is an optional ops overlay.

## What the gateway covers

| #191 question | Product gateway (shipped) |
|---------------|---------------------------|
| Placement and routing | Owner file (sid → backend id) is the owner, not a hash. `house` or `backend` pins a new session; with neither, the first live backend at the pinned version takes it. Later calls go to the owner only |
| One owner per session | Yes. A pin that names another backend is `gateway_forbidden_session`; the session is not moved. Commit stays on the owning serve |
| Recall across backends | `pin_map` goes to the owning serve only. Nothing spans backends |
| `session_list` | `session list` unions the product's backends and filters to its own sids. A down backend sets `exit_code` 2 and a `gateway_` line, so the list does not look complete. Rows are not tagged with a backend id |
| `session_current` | No connection-level current sid. Each call names its session |
| Caps and truncation | Passed through verbatim. The gateway adds no cap below the backend, only its body ceiling |
| Failure | Owner down is a loud `gateway_backend_unreachable` (after the restart pause). Failover only for a new, unpinned session. MCP `serve_status` on the gateway transport lists each backend of the product by id (`each_backend`, #391) |
| TTL / expire-save | Unchanged: each serve keeps its own snapshot dir |
| Auth and ACL | Per-product bearer (SHA-256), scoped to that product's backends. The gateway→serve hop has no token of its own; it relies on the network. A serve binds loopback unless `MEMNET_SERVE_ALLOW_REMOTE=1`, which allows any address, so put a remote serve on a tailnet address only. The CEO lock holds: the gateway refuses a public bind by default |
| Rate cap | Unchanged: per session on the serve |

**Not built, and not planned under #191:** agent MCP tools (stdio and streamable-http `pin_map` / `mutate`) that route by session through the registry; same-sid relocate between backends (SnapshotHandCarry); a shared owner file across several gateway processes; an app-level token on the gateway→serve hop. These are the gateway contract's open decisions. A new issue can pick any of them up.

## Decision (closed)

A **single serve already hosts many sessions** (projectId, then registry, then `mn_*` sid). The full catalogue adds a registry, LAN auth, truncation honesty across hosts, and loud failure — complexity for capacity, not a second product.

**Decision:** #191 is closed as done by the product gateway. One serve stays the default for agents. The narrow cut that online products needed, one authenticated front with one owner per session and loud failure, shipped as the gateway. The rest of the catalogue is not code-approved. The model keeps that split: `MemNetProductGateway` has `implemented=true`, and the parent `MemNetLanMcpFront` keeps `inventOnly=true`, `implemented=false`, `codeApproved=false`, `singleServeHostsManySessions=true`, `worthBuildingVisible=true` for the parts listed above as not built.
