# One front desk for a MemNet cluster

**Status:** design plus one small code change (`memnet-mcp --transport streamable-http --with-gateway`). No live change is made by this note. Written from this repo only (code and `docs/operations/`). Other repos (SysMLEdge, Endleaf, Atelier, Copperleaf) are reasoned about only as far as this repo documents them. No secret values appear here; secrets are named by variable or path.

Principles used (pstack / poteto): subtract before you add (reuse the gateway, add one flag, no new process or router); laziness protocol (static map, no discovery service); prove it works (tests that fail without the change).

## 1. What exists today (0.21.5)

| Piece | What it is | Listens | Depends on |
|---|---|---|---|
| Pi `memnet-serve` | `memnet serve`, shared team memory, ~29 sessions, walled Weft / InstruMeasure sessions | `100.118.79.40:18765` (tailnet) | Reached by plain MCP (`MEMNET_MCP_TRANSPORT=tcp`, `MEMNET_SERVE_HOST/PORT`). Not reached by the gateway today. |
| Pi `endleaf-engine` | second `memnet serve` for Endleaf, 0 sessions | `:18795` | Gateway backend `pi-endleaf` |
| Droplet `mcp-http` | `memnet-mcp --transport streamable-http`; one MCP tool surface | `127.0.0.1:18766/mcp` (env `MEMNET_MCP_HTTP_HOST/PORT/PATH`), bearer `MEMNET_MCP_HTTP_TOKEN` | One serve, chosen by env, not by session. Does **not** read the gateway registry (contract open decision 1). |
| Droplet `gateway` | `memnet-mcp --transport gateway`; HTTP envelope router | `127.0.0.1:18770/gateway`, config `/etc/memnet/gateway.json` (via `MEMNET_GATEWAY_CONFIG`) | Config keys: `bind`, `port`, `path`, `body_max_bytes`, `state_path` (owner file), `version_cache_s`, `backend_timeout_s`, `admin.sha256`, `backends.<id>.{host,port}`, `products.<p>.{backends,houses,pinned_version,credentials[]}`. Credentials are SHA-256 digests; callers send `Authorization: Bearer`. |

Facts that matter, from the code: the gateway and streamable-http are two *transports* chosen by `--transport`; before this change one process could be only one of them. The gateway is a plain `ThreadingHTTPServer`; `ProductGateway.start()` already runs it on a daemon thread, so it composes with a blocking uvicorn loop. The two use different auth (product bearer digests vs `MEMNET_MCP_HTTP_TOKEN`) and different env, so they do not interfere.

How each desk reaches MemNet, as documented here:
- **Endleaf**: online product via the gateway (`namespace: endleaf`, backend `pi-endleaf`, pin in `products.endleaf.pinned_version`); the product host holds its plaintext bearer as `MEMNET_GATEWAY_TOKEN` (e.g. `/etc/endleaf/memnet-gateway.env`).
- **Atelier**: the gateway tests and contract use `atelier` as a second product id; how the Atelier repo calls MemNet today is **not documented here**. Treat as "gateway product" by design, verify with its owner.
- **SysMLEdge**: `docs/operations/tip-memnet-access-portal.md` says tip MemNet MCP keys (`mn_tip_`) are not the SysMLEdge face; the gateway refuses `mn_tip_` (open decision 9). SysMLEdge's own path to MemNet is **not documented here**.
- **Copperleaf**: not mentioned in this repo. Unknown.
- **Bots / Claude Code**: plain MCP, streamable-http with the shared bearer.

## 2. Target topology

```
 desks (SysMLEdge, Endleaf, Atelier, Copperleaf)      bots, Claude Code
        POST /gateway  (product bearer)                  POST /mcp (shared bearer)
                         \                                /
                  ONE droplet process:  memnet-mcp --transport streamable-http --with-gateway
                         |  gateway: product -> backends   |  plain MCP: one serve (env)
              tailnet TCP |                                 | tailnet TCP
        +----------+-----------+-----------+
        | serve A  | serve B   | serve C   | ...   (Pi, other machines; bind tailnet address only)
```

One droplet process, two listeners (two ports, two auth schemes), N serves behind it. No desk gets its own gateway; a desk is a **product entry** in the one config.

## 3. Routing model: static map, session ownership recorded

Pick the simplest that works: **the existing static config map plus the owner file**.
- Product → allowed backends (`products.<p>.backends`, ordered) and optional named `houses`. That is the desk-to-serve map, edited by the ops owner.
- Session → serve: first call that opens a session picks a backend (pinned by `house`/`backend`, else first live backend at the pinned version); the gateway records sid → backend in `state_path`; every later call goes to the owner only.
- Rejected: session-id prefix (sids are minted by the serve; a prefix would need engine change and breaks existing sids) and a discovery service (more moving parts than N≤a few serves needs).

**Plain MCP is the gap.** Plain MCP tools still talk to one serve chosen by `MEMNET_SERVE_HOST/PORT` (contract open decision 1). In the target, plain MCP stays bound to the shared team-memory serve (serve A); the cluster fan-out is for desk products. Routing plain MCP by session is a later, separate change, not needed for "one door": bots keep one team serve.

## 4. Walls

- **Between desks**: a product credential reaches only its own `backends`; sessions are owned per product (`gateway_forbidden_session` for another product's or unknown sids). Do not list a backend under two products unless sharing is intended. Cleanest wall: each desk's data on its own serve (Endleaf already: `endleaf-engine`), the two Weft/InstruMeasure sessions stay on serve A.
- **Inside a serve**: session walls rely on per-session ids and, when enabled, session ACL (`memnet.acl`, off by default; `docs/operations/multi-agent-sessions.md`). Weft / InstruMeasure walls on serve A are by session and ACL; **the gateway must never list serve A under a desk product**, and plain MCP callers can reach all of serve A's sessions they have ids for. Lane rule stays: InstruMeasure detail does not go into any desk config or doc.
- The gateway→serve hop has no token; serves must bind a tailnet address (`MEMNET_SERVE_ALLOW_REMOTE=1` allows any address, so firewall/tailnet ACL it).

## 5. Add / remove a serve

Add: start `memnet serve` on a tailnet address; add `backends.<id>`; append the id to the products that may use it (failover order = list order); set the product pin if versions differ; restart the front desk (config is read at start). Existing sessions do not move.
Remove: stop placing new sessions (drop it from `products.*.backends`, restart); sessions already owned there fail loudly (`gateway_backend_unreachable`) until the serve is back or the sessions are saved/loaded to another serve by hand (`session_save` → copy → `session_load`; SnapshotHandCarry / same-sid relocate is not built). Do not delete the owner file rows silently.

## 6. Health and failover

Per call the gateway probes TCP and checks `memnet version` (cached `version_cache_s`). New unpinned session: first live backend at the pin. Known session: owner only, waits through a serve restart (`MEMNET_SERVE_RETRY_S`, 30 s) then 502. No automatic return to a recovered preferred backend. There is no per-backend health verb or admin health route; `GET /gateway/admin/counts` gives per-product counts only. Add an external check (tailnet TCP + `memnet version`) in ops.

## 7. Versions and the per-product pin

`pinned_version` stays per product, and is the compatibility contract between a desk and **its** backends. Rules: upgrade serves one at a time; bump the pin and restart the front desk when that product's serves are all on the new version (mismatch refuses with 409, argv not sent). A cluster may be mixed only across products, never inside one product's backend list unless the pin matches each member. The front desk binary may be upgraded independently of the serves as long as the pins still match. Plain MCP has no pin: it must match serve A's version by deploy order (`docs/operations/safe-upgrade.md`).

## 8. Auth and keys

Two credential families, kept separate: `MEMNET_MCP_HTTP_TOKEN` (shared bearer for plain MCP; env file, mode 0600) and per-product bearers (config holds only SHA-256; callers hold plaintext in their own env, e.g. `MEMNET_GATEWAY_TOKEN`). Admin counts via `admin.sha256`. Rotate a product key by appending a new credential and revoking the old; restart. Listeners stay loopback/tailnet; the droplet's public ingress (reverse proxy/TLS) is outside this repo, and no unauthenticated MemNet MCP may be public (CEO lock). `mn_tip_` keys remain a separate access portal.

## 9. Cutover (ops owner; each step has a check and a rollback)

0. Pre: copy `/etc/memnet/gateway.json`, the owner file and both unit files aside. Check: copies exist. Rollback: n/a.
1. Release the version containing `--with-gateway` to the droplet venv (no serve upgrade). Check: `memnet-mcp --help` lists `--with-gateway`; `memnet version` equals the pins. Rollback: reinstall the previous version.
2. Start a **trial** front desk on spare ports (`--with-gateway --port <spare>`, config copy with a different `port` and its own `state_path` copy). Check: `POST /gateway` with an existing product bearer and `args:["version"]` returns the pin; `/mcp` initialize returns 200 with the shared bearer. Rollback: stop the trial.
3. Add the other desks as products (SysMLEdge, Atelier, Copperleaf) with their own backends/credentials in the trial config; verify each: 401 without bearer, `session list` shows only its own sids. Rollback: remove the product block.
4. Add further serves (if any) as backends; check each answers `version` at the pin. Rollback: remove backend block.
5. Cut: stop `gateway` unit, then `mcp-http` unit; start one unit `memnet-mcp --transport streamable-http --with-gateway` on the real ports (18766 and the config's 18770), same env files and `state_path`. Check: both ports answer as in step 2; owner file unchanged; Endleaf round trip with an existing session. Rollback: stop the new unit, start the two old units (config and owner file unchanged since step 0).
6. Point desks at the one door (their own config changes, owned elsewhere). Check: per-product counts rise on `/admin/counts`. Rollback: revert the desk's URL.
7. Retire the old two units after a soak period. Rollback: re-enable from the step 0 unit copies.

## 10. Risks

1. **One process, one failure domain**: a crash, bad config or deploy takes down desks and bots at once (previously two units). A bad gateway config now also stops plain MCP. Mitigation: validate config in trial first; keep the old units' files for rollback; supervisor restart.
2. **Plain MCP is not session-routed**: bots only reach one serve; the "one door" is two doors on one process until open decision 1 is built. Cross-serve sessions in plain MCP are impossible.
3. **Wall leaks by config**: listing a serve under the wrong product, or ACL left off on a shared serve, exposes sessions. Owner file is local and single-instance (no HA; second front desk unsupported, open decision 2).
4. Gateway→serve hop is unauthenticated (network only); version cache window lets an upgraded serve be reached briefly; no automatic failback or session relocate.

## 11. Not determined here

How SysMLEdge, Atelier and Copperleaf call MemNet today, which port the droplet proxy publishes, and the real serve list beyond the two Pi serves: not in this repo.
