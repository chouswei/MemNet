# One front desk for a MemNet cluster

**Status:** operations note. **MN-REQ-06.22** / **MN-VER-06-S26**. Model: `MemNetProductGateway` in `sysml-models/models/deploy.sysml`. Code: `parts/memnet-mcp/software/memnet_mcp/product_gateway.py`. No live change is made by this note, and no secret values appear in it.

The gateway is the front desk. Every desk built on MemNet (SysMLEdge, Endleaf, Atelier, Copperleaf) is one `products.<p>` entry in `MEMNET_GATEWAY_CONFIG`, and a cluster of `memnet serve` processes sits behind it. No desk runs its own gateway or reaches a serve except through it. Contract: [`product-gateway-contract.md`](product-gateway-contract.md) (MN-REQ-06.12).

**Plain MCP through the desk (shipped, opt-in).** Set `MEMNET_MCP_TRANSPORT=gateway`, `MEMNET_GATEWAY_URL` (the full gateway URL, for example `http://127.0.0.1:18770/gateway`) and `MEMNET_GATEWAY_TOKEN` (the product bearer, never logged). `client.run_memnet` then POSTs the same argv and stdin to the gateway and returns the serve envelope unchanged. The client goes through `HTTP_PROXY` or `HTTPS_PROXY` unless `NO_PROXY` matches the gateway host; a proxy it cannot use, such as `socks5://`, fails the call with `gateway_unreachable` instead of going direct, and `ALL_PROXY` is not read ([product-gateway-contract.md](product-gateway-contract.md)). Plain MCP is one more `products.<p>` entry (for example `plain-mcp`) with the same ownership, pin, list filter and walls. The default transport is unchanged (in-process, or `tcp` to one serve). `serve_status` asks the desk for `session expire-status` on every backend of the product and lists each by id under `backends`; the top-level flags sum them, and a down backend is listed with its error (#391). Model: `gatewayClientTransportImplemented` and `plainMcpRoutedThroughDesk` are true. Proof: `tests/test_mcp_gateway_transport.py`.

**LATER (needs a gateway change).** Session-less verbs: the gateway routes only `session open|load --file`, `session list`, `version` and `session expire-status` without a session. Any other verb with no session (`housekeep stats`, `usage`, `query pin-map` with no `--session`) is refused with `@ERR: gateway_bad_request|session required`, and the client passes that envelope through. Pass a session. Adopting sids that already live on a serve: the gateway owns only sessions it placed, so an existing sid is refused with `gateway_forbidden_session` (contract open decision 12). Open a new session through the desk, or copy the data into one.

## 1. Topology

```
 desks (SysMLEdge, Endleaf, Atelier, Copperleaf)
        POST /gateway  (product bearer)
                  |
        gateway process: memnet-mcp --transport gateway   (the front desk)
                  |  product -> backends, session owner file
        +---------+---------+---------+
        | serve A | serve B | serve C |   (tailnet or loopback bind only)
```

Plain MCP (bots, Claude Code) joins the desk when `MEMNET_MCP_TRANSPORT=gateway`; by default it still talks to one serve by env.

## 2. Routing: static map plus session owner

- Product to serves: `products.<p>.backends` (ordered) and optional named `houses`. The ops owner edits it.
- Session to serve: the first call that opens a session picks a backend (pinned by `house` or `backend`, else the live backend at the pinned version with the most headroom, see below). The gateway records sid to backend in `state_path`, and every later call goes to the owner only.
- Placement (MN-REQ-06.24): for a new unpinned session the gateway asks each live, pin-matching backend for `session load-report` (MN-REQ-06.23, free session slots, cached `version_cache_s`) and takes the one with the most room: its free slots, scaled down by how much of its optional `memory_budget_bytes` the serve's `rss_bytes` already uses (#388; no budget means free slots alone). A tie keeps list order. A candidate that lacks the verb or whose report fails ranks after every candidate with free slots and before any that reported none; its failure is remembered for `load_fail_cache_s` (default 5 s). The probes run in parallel with their own short timeout, `load_probe_timeout_s` (default 1 s), so a slow backend costs one probe timeout per placement, not one per backend ([contract](product-gateway-contract.md#placement-probes)). The engine only reports; the choice is the gateway's. A known session never moves, and placement does not move existing ones. `session load-report` is also allowed session-less through the gateway (it answers from the backend placement would pick, or the one named by `house` or `backend`).
- Rejected: a session-id prefix (sids are minted by the serve) and a discovery service (more parts than a few serves need).

## 3. Walls

- **Between desks.** A product credential reaches only its own `backends`. Sessions are owned per product (`gateway_forbidden_session` for another product's or an unknown sid). Do not list a backend under two products unless sharing is intended. The cleanest wall is one serve per desk.
- **Shared team serve.** The owner lifted the old ban (card t255s1553, t206s1265): plain MCP goes through the front desk, so the shared team serve may be a backend of `products.plain-mcp` (MN-REQ-06.22 item 3). The wall between desks stays: list it under another product only if sharing is intended. Inside a serve, walls rely on session ids and, when enabled, session ACL (`memnet.acl`, off by default; [`multi-agent-sessions.md`](multi-agent-sessions.md)).
- **Hop to the serve.** The gateway to serve hop has no token. Serves bind a loopback or tailnet address only. `MEMNET_SERVE_ALLOW_REMOTE=1` allows any address, so firewall it. The three bind flags (`MEMNET_SERVE_ALLOW_REMOTE`, `MEMNET_MCP_ALLOW_REMOTE`, `MEMNET_GATEWAY_ALLOW_PUBLIC`) each guard one listener of the same wall and are kept separate on purpose.

## 4. Add or remove a serve

Add: start `memnet serve` on a tailnet address, add `backends.<id>`, append the id to the products that may use it (failover order is list order), set the product pin if versions differ, and restart the gateway (config is read at start). Existing sessions do not move.

Remove: drop the id from `products.*.backends` and restart. Sessions already owned there fail with `gateway_backend_unreachable` until the serve returns or the sessions are moved by hand (`session_save`, copy, `session_load`). Same-sid relocation (SnapshotHandCarry) is not built. Do not delete owner-file rows silently.

## 5. Add a desk

Add one `products.<p>` block (credential as a SHA-256 digest, `backends`, optional `houses`, `pinned_version`) and restart. Check: 401 without the bearer, `session list` shows only that product's sids. Rollback: remove the block.

## 6. Health and failover

Per call the gateway probes TCP and checks `memnet version` (cached `version_cache_s`). A new unpinned session takes the live backend at the pin with the most headroom (section 2), or the first in list order when no report is available from any of them. A known session goes to its owner and waits through a serve restart (`MEMNET_SERVE_RETRY_S`, MN-REQ-06.19) before a 502. There is no automatic return to a recovered backend and no per-backend health route; `GET <path>/admin/counts` gives per-product counts only. Run an external check (TCP plus `memnet version`). Keep `version_cache_s` above `0` (default 15): at `0` every call also sends `version` to the serve first. Every product calls this one front desk; do not run a gateway on each product's host. Each network hop costs a round trip, so keep connections kept alive and the version check cached instead of moving the desk ([product-gateway-contract.md](product-gateway-contract.md), Concurrency).

## 7. Versions

`pinned_version` is per product and is the compatibility contract between a desk and its backends. Upgrade serves one at a time, then bump the pin and restart the gateway when all of that product's serves match. A mismatch is refused with 409 and argv is not sent. See [`safe-upgrade.md`](safe-upgrade.md).

## 8. Credentials

Product bearers are stored as SHA-256 digests in the gateway config. Callers hold the plaintext in their own env (for example `MEMNET_GATEWAY_TOKEN`). Rotate by adding a new credential, revoking the old one, and restarting. The streamable-http memnet-mcp listener checks its bearer against the `products.plain-mcp` entry of the same `MEMNET_GATEWAY_CONFIG` file (same SHA-256 digest check as every other product); a token of another product is refused with 401. The listener reads the config at start, so restart it after changing credentials. If the file has no `plain-mcp` product and no legacy token is set, the listener refuses to start. `MEMNET_MCP_HTTP_TOKEN` is deprecated: it is still accepted for this release with a stderr warning, and is removed in the next release. `MEMNET_MCP_ALLOW_REMOTE` is unchanged. No unauthenticated MemNet MCP may be public. `mn_tip_` keys belong to the separate [access portal](tip-memnet-access-portal.md).

## 9. Risks

1. The owner file is local and single-instance. There is no HA, and a second gateway is unsupported.
2. A serve listed under the wrong product, or ACL left off on a shared serve, exposes sessions.
3. The gateway to serve hop is unauthenticated, and the version cache can let an upgraded serve be reached briefly.
4. Plain MCP is behind the desk only when `MEMNET_MCP_TRANSPORT=gateway` is set; otherwise bots reach one serve.

## 10. Not determined here

How SysMLEdge, Atelier and Copperleaf call MemNet today, which port the droplet proxy publishes, and the live serve list are not in this repo. Plain-MCP open points are in the LATER note at the top.

The cutover plan in the closed PR #327 assumed a `--with-gateway` flag that runs the gateway and streamable-http in one process. That flag is not shipped and is not planned; its cutover steps are dropped.
