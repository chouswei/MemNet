# parts/memnet-mcp

Generic MemNet MCP server (`memnet_mcp`). It runs the goldfish-loop tools through **InProcessEngine** by default. Set `MEMNET_MCP_TRANSPORT=tcp` to use a running `memnet serve` instead.

| Item | Value |
|------|-------|
| SysML | `MemNetMcpServer` / `McpFacade` |
| Role | host-local software surface |
| Package | `software/memnet_mcp/` |
| Entry | `python -m memnet_mcp` / console script `memnet-mcp` |

## Tools (thin)

Primary read: **`pin_map`**. Emits shaped
openCypher-family subgraph (GQL wire). Cue with `kind` / `locators` /
`keyword`; leftover `anchor` is a nickname cue. `depth=0` gives the seed
node(s) only; `paged=true` / `cursor=` pages a cue's seed list (reply ends
`@STAT: pin_map_cursor|<token>|-`). `find` and `typed_walk` were removed in
1.0 (#376). `gql_read`, a bounded `MATCH ... RETURN ... LIMIT` lookup, was
removed then too and restored by #440; `pin_map` stays the memory read. Empty cue is session outline
(0.11: kinds + LIMIT exemplars of S). Goldfish caller (0.13): call
`pin_map(q)` only when the turn needs memory, with a real cue (outline once at
job start if needed, not every turn); **drop**
prior map rows from the prompt; sparse Δ; env blobs stay in the harness.
Optional additive `view=` — teach `shell` | `interior` **on a seed** (not
session outline); soft-accept `flowchart` | `parts` | `statechart`
(shell-like caps). Product write is **`mutate`** (gated GQL only); leftover
`add` remains a façade (`update` is removed; Layer/Tier A retired). Pin-map export:
**`export_pin_map`** (same cues; empty q = outline; ingest is not export). See
`docs/grammar/gql-wire-profile.md`.

| Tool | Reply |
|------|-------|
| `session_copy(session, caller=None)` | Exact in-memory copy of the live session `session` under a new id: fresh TTL, source untouched, no file. Write verb. `@SESSION: <new id>\|<expires_at>\|<ttl_minutes>`, `@STAT: copied\|<rows>\|-`, `@STAT: nodes\|<n>\|-`, `@STAT: edges\|<n>\|-`. The source id is never echoed. Needs `pin_map` on the source when its ACL is on |
| `follow_proxy(id, session=None, caller=None)` | Follows the `PROXY` node `id` one hop (`pin_map` and walks never follow one). `@STAT: follow\|ok` and the target node; `@STAT: follow\|dangling\|reason=target_missing`; or `@STAT: follow\|not_reachable\|...` and `@FOLLOW: <target_session>\|<target>\|<target_backend>`. Refused `not_found`, `not_proxy`, `acl_*` |

The full tool table is in [`docs/LLM-GUIDE.md`](../../docs/LLM-GUIDE.md) ("MCP quick reference").

## Transports

| Transport | When | Command |
|-----------|------|---------|
| **stdio** (default) | Local Cursor `command` | `memnet-mcp` |
| **streamable-http** (opt-in) | Remote Cursor `"url"` | `memnet-mcp --transport streamable-http` |
| **gateway** (opt-in) | Product HTTP in front of N serves | `memnet-mcp --transport gateway` |

`--transport gateway` is the product gateway (MN-REQ-06.12). It is off unless `MEMNET_GATEWAY_CONFIG` points at a registry JSON. stdio and streamable-http ignore that file and keep today's single backend (`MEMNET_SERVE_HOST` / `MEMNET_SERVE_PORT`). Contract: [`docs/operations/product-gateway-contract.md`](../../docs/operations/product-gateway-contract.md).

HTTP is **not** the default. Doctrine remains **in-process first**; HTTP is for a dedicated remote MCP endpoint (e.g. Pi) without touching Inventree on `:80` / `:443`.

### streamable-http defaults

| Env | Default | Notes |
|-----|---------|-------|
| `MEMNET_MCP_HTTP_HOST` | `127.0.0.1` | Loopback only unless allow-remote |
| `MEMNET_MCP_HTTP_PORT` | `18766` | Distinct from TCP `memnet serve` `:18765` |
| `MEMNET_MCP_HTTP_PATH` | `/mcp` | Cursor URL path |
| `MEMNET_MCP_ALLOW_REMOTE` | unset | Required for non-loopback bind (mirrors `MEMNET_SERVE_ALLOW_REMOTE`) |
| `MEMNET_GATEWAY_CONFIG` | unset | Gateway config file. When set, the listener requires `Authorization: Bearer <token>` of its `products.plain-mcp` entry (SHA-256 digest, like every product); other products' tokens get 401. No `plain-mcp` entry and no legacy token: refuses to start |
| `MEMNET_MCP_HTTP_TOKEN` | empty | **Deprecated, removed next release.** Still accepted as a bearer with a stderr warning; use `products.plain-mcp` instead |
| `MEMNET_MCP_HTTP_TRUSTED_HOSTS` | unset | Comma-separated Host allowlist for FastMCP DNS-rebinding checks (e.g. `10.0.0.10`). Always includes loopback. Sole `*` / `off` disables Host checks. Binding `0.0.0.0` without this env disables Host checks (with warning). |

CLI overrides: `--host`, `--port`, `--path`.

**Unsafe:** no bearer gate (no `MEMNET_GATEWAY_CONFIG`, no legacy token) plus LAN bind (`MEMNET_MCP_ALLOW_REMOTE=1`). Add a `products.plain-mcp` entry before advertising the URL.

**Host header:** FastMCP rejects unknown `Host` values (`Invalid Host header` / 421) when DNS-rebinding protection is on. A specific LAN bind (e.g. `MEMNET_MCP_HTTP_HOST=10.0.0.10`) is added to the allowlist automatically; for `0.0.0.0` set `MEMNET_MCP_HTTP_TRUSTED_HOSTS=10.0.0.10`.

Same tool surface as stdio; the HTTP process owns the graph via InProcessEngine (do not dual-write to TCP unless you deliberately set `MEMNET_MCP_TRANSPORT=tcp`).

### Cursor `url` example (default remote — one path)

Teach **`memnet-pi`** only for remote / shared graph. Project **`memnet-local`** (stdio) is **optional / dev-only** — omit by default; do not run it alongside Pi HTTP as a second writer. See [`docs/ROADMAP.md`](../../docs/ROADMAP.md) and [`.cursor/mcp.json.example`](../../.cursor/mcp.json.example).

```json
{
  "mcpServers": {
    "memnet-pi": {
      "url": "http://10.0.0.10:18766/mcp",
      "headers": {
        "Authorization": "Bearer REPLACE_WITH_SHARED_TOKEN"
      }
    }
  }
}
```

Optional local stdio (dev-only; not Multitask / not default teach):

```json
{
  "mcpServers": {
    "memnet-local": {
      "command": "memnet-mcp"
    }
  }
}
```
### Pi install / restart (paste-friendly)

Do **not** bind `:80` / `:443` (Inventree). Use **18766** for MCP HTTP and **18765** for optional TCP serve.

```bash
# install / upgrade (example)
cd ~/MemNet   # or your clone path
pip install -e ".[mcp]"

# optional: TCP serve on loopback (CLI clients)
# MEMNET_SERVE_HOST=127.0.0.1 MEMNET_SERVE_PORT=18765
# memnet serve

# MCP HTTP for remote Cursor (LAN bind + bearer)
export MEMNET_MCP_HTTP_HOST=0.0.0.0
export MEMNET_MCP_HTTP_PORT=18766
export MEMNET_MCP_HTTP_PATH=/mcp
export MEMNET_MCP_ALLOW_REMOTE=1
export MEMNET_MCP_HTTP_TRUSTED_HOSTS=10.0.0.10
export MEMNET_GATEWAY_CONFIG=/etc/memnet/gateway.json   # has products.plain-mcp
memnet-mcp --transport streamable-http
```

systemd sketch (adjust paths/user):

```ini
[Unit]
Description=MemNet MCP streamable-http
After=network.target

[Service]
Type=simple
WorkingDirectory=/home/pi/MemNet
Environment=MEMNET_MCP_HTTP_HOST=0.0.0.0
Environment=MEMNET_MCP_HTTP_PORT=18766
Environment=MEMNET_MCP_ALLOW_REMOTE=1
Environment=MEMNET_MCP_HTTP_TRUSTED_HOSTS=10.0.0.10
EnvironmentFile=-/home/pi/MemNet/.env.memnet-mcp
ExecStart=/home/pi/MemNet/.venv/bin/memnet-mcp --transport streamable-http
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

Put `MEMNET_GATEWAY_CONFIG=…` in `.env.memnet-mcp` (gitignored); the caller sends the plain-mcp product's plaintext bearer. Restart: `sudo systemctl restart memnet-mcp-http`.
