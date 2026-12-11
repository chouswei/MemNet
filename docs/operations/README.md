# Operations

Agent operating doctrine for this product (not domain recipes).

| Doc | Role |
|-----|------|
| [`multi-agent-sessions.md`](multi-agent-sessions.md) | Multitask MUST — shared session, TCP/HTTP, parent settle |
| [`honesty-c-wire-audit.md`](honesty-c-wire-audit.md) | 0.19.10 honesty `c` — CueMiss/Peak_L vs CueConflict; snapshot locator SCHEMA warn; Path-B SysML CON; Truncation; hid / nickname |
| [`../cap-contract.md`](../cap-contract.md) | Product-gate cap contract: every refuse/clip, exact `@ERR` / Truncation, integrator checklist |
| [`tip-memnet-access-portal.md`](tip-memnet-access-portal.md) | Live sidecar: admin invite, Google login, Bearer for keyed tip MCP (tip≠face; not sysmledge) |
| [`memnet-lan-mcp-front.md`](memnet-lan-mcp-front.md) | #191 (closed): ClusterRoute over N LAN serves; shipped cut is the product gateway, rest inventOnly (tip≠face) |
| [`product-gateway-contract.md`](product-gateway-contract.md) | Product gateway on memnet-mcp (MN-REQ-06.12): per-product route to one owning serve |
| [`cluster-route-vs-slice-hand-carry.md`](cluster-route-vs-slice-hand-carry.md) | Two named moves: ClusterRoute vs SliceHandCarry (#191 / #47 cousin; inventOnly) |
| [`admin-usage-report.md`](admin-usage-report.md) | Admin-only serve usage JSON (opaque alias; not agent MCP; MN-REQ-06.11) |
| [`safe-upgrade.md`](safe-upgrade.md) | Drain and restore a live serve from inside memnet serve (MN-REQ-06.14) |
| [`backup.md`](backup.md) | Hourly checkpoint of loaded sessions, restic to R2, weekly checkpoint-verify (MN-REQ-06.15) |
| [`request-log.md`](request-log.md) | Opt-in per-request serve log: one JSON line per request, size-rotated, no statement text |
| [`live-persist.md`](live-persist.md) | Opt-in live persist worker: enable, files, metrics, SIGTERM drain, systemd TimeoutStopSec (MN-REQ-06.20) |
| [`one-session-per-document.md`](one-session-per-document.md) | Product gate: one serve session per document over loopback (no MCP); 0.19.18 probe |

Application pattern for `modelbasedPrj-*` / `SysMLEdgePrj-*`: [`../application-notes/system/llm-system-dev-multitask.md`](../application-notes/system/llm-system-dev-multitask.md). Index: [`../README.md`](../README.md).
