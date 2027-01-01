# Product gateway contract

**Status:** implemented and deployed. **MN-REQ-06.12** / **MN-VER-06-S10**. Model: `MemNetProductGateway`, the part `productGateway` beside `MemNetLanMcpFront`, not nested under it (`sysml-models/models/deploy.sysml`). Code: `parts/memnet-mcp/software/memnet_mcp/product_gateway.py`.

The gateway is `memnet-mcp --transport gateway`. It is not a separate droplet shim. The #191 catalogue (MCP tool union, SnapshotHandCarry) stays invent-only on the parent part.

Online products reach a `memnet serve` only through this process. Sample pin below is **0.20.0**. Backend ids are arbitrary strings. The live Endleaf backend id is `pi-endleaf`.

stdio and streamable-http do not read the registry. With no `MEMNET_GATEWAY_CONFIG`, one memnet-mcp process stays a single in-process or streamable-http server.

## Credentials

The gateway process reads `MEMNET_GATEWAY_CONFIG` (a JSON file). It stores each product credential as a SHA-256 hex digest and compares `Authorization: Bearer <secret>` to that digest.

The product side names its bearer `MEMNET_GATEWAY_TOKEN`, for example in `/etc/<product>/memnet-gateway.env`. The gateway process does not read `MEMNET_GATEWAY_TOKEN`. The caller puts that value in the `Authorization` header.

The streamable-http memnet-mcp listener authenticates against this config's `products.plain-mcp` entry (see [one-front-desk.md](one-front-desk.md)). `MEMNET_MCP_HTTP_TOKEN` is deprecated, accepted for one more release, and never authenticates the gateway route itself. The gateway does not accept an `mn_tip_` key.

## Endpoint

`POST <path>` (default `/gateway`) with `Content-Type: application/json` and:

```http
Authorization: Bearer <product credential>
```

The JSON is the serve envelope plus routing fields. Only `args` and `stdin` are forwarded. `session`, `namespace`, `product`, `house`, `backend` and `each_backend` are not sent to the serve. `admin_token` in the body is dropped, so a product credential cannot call the backend admin report.

```json
{
  "args": ["mutate", "--stdin", "--session", "mn_…"],
  "stdin": "MATCH (n {id: 'TSK_gw'}) SET n.status = 'settled'\n",
  "session": "mn_…",
  "namespace": "endleaf",
  "house": "syson"
}
```

`namespace` or `product`, when present, must equal the product of the credential. `session`, when present both in the field and in `args`, must be the same string. The gateway does not insert `--session` into `args`.

`house` is a name in that product's `houses` map (a backend id). `backend` is an explicit backend id in that product's list. Either one pins placement of a **new** session. If the pinned backend is down or the version does not match, the gateway refuses. It does not fail over away from a pin.

With neither `house` nor `backend`, a new session walks `products.<id>.backends` in order and uses the first that accepts TCP and whose `memnet version` line equals `pinned_version`.

A later call for a known session goes to the owning backend only. A `house` or `backend` that names a different backend is `gateway_forbidden_session`. The session is not moved.

`each_backend: true` on a probe verb (`version`, `session expire-status`, `session load-report`) asks every backend of the product instead of one (#391). The backends are asked in parallel, with no pause through a restart, and the reply carries one envelope per backend under `backends`, in the product's list order, each with its `backend` id:

```json
{"exit_code": 0, "stdout": "", "stderr": "",
 "backends": [{"backend": "a", "exit_code": 0, "stdout": "@STAT: save_on_expire|1\n…", "stderr": ""},
              {"backend": "b", "exit_code": 2, "stdout": "", "stderr": "@ERR: gateway_backend_unreachable|b\n"}]}
```

A backend that is down or off the version pin is listed with its `gateway_` error, never left out. The top `exit_code` is 0 when any backend answered, else 2 with `gateway_backend_unreachable|none`. `each_backend` with `house` or `backend`, on any other verb, or not a boolean is `gateway_bad_request`. The MCP `serve_status` tool on the gateway transport uses it.

## Writer principal (MN-REQ-21.3)

The gateway says who writes. On a write verb (`mutate`, `add`, `housekeep prune dangling`, `session open`, `copy`, `load`, `set-limits`, `acl-enable`, `acl-grant`, `acl-bind`) it drops a client's `--writer` and `--key` and adds its own right after the command words, for products whose `pinned_version` is 0.25.0 or later (older serves do not take the flags):

- `--writer key:<product>/<credential id>`, or
- `--writer account:<product>/<account> --key <credential id>` when the body carries `account`.

`account` is an opaque id of the product's own end account, 1 to 128 characters of `A-Z a-z 0-9 . _ : -` (so never an email address; else `gateway_invalid_field`, HTTP 400). It is accepted only when the product config has `"accounts": true`, else `gateway_forbidden` (HTTP 403). Neither the bearer nor its hash is written to the op log.

## Records (MN-REQ-21.1, 21.2)

A record belongs to the product that created it. `--record <id>` is forwarded only on `session open`, `session load`, `session declare` and `query history`; elsewhere, or with `each_backend`, it is `gateway_forbidden`. Two different `--record` values in one call are `gateway_bad_request`.

The gateway drops a client's `--record-owner` and inserts `--record-owner <product>`. The engine stores that owner in `record.json` and checks it, so ownership holds even if the gateway's records file is lost (`record_forbidden`). A record made directly on the serve has no owner and is refused to gateway products.

The gateway keeps `{record id: product, backend}` in `<state_path>.records.json`, a file separate from the sessions file so an older gateway does not overwrite it. Back it up with the sessions file. A record stays on its backend: another product's record, or a `house` / `backend` naming a different one, is `gateway_forbidden_record` (HTTP 403). `session open --record` on a known record and `query history --record` without `--session` go to that backend. `session declare --record` needs an owned session on it.

Deleting a record is an operator command on the serve (`admin record-delete`); the gateway refuses `admin`.

## Reply

```json
{"exit_code": 0, "stdout": "…", "stderr": "…"}
```

Engine `exit_code`, stdout, and stderr are the backend's bytes, including `@ERR`, `@WRN`, and `@STAT`, with one exception: `session list` drops `@SESSION` rows this product does not own and rewrites `@STAT: sessions|n/max` so `n` is the filtered count. `max` stays the backend's figure (the first successful backend's max). Other control lines are copied. If any allowed backend is down or the pin does not match, stderr also carries a `gateway_` line and `exit_code` is 2, so the list does not look complete.

HTTP status is a hint. The body is always the envelope. Backend engine errors stay HTTP 200 with the engine `exit_code`.

| HTTP | Code | When |
|------|------|------|
| 200 | engine lines | Backend reply, including engine `exit_code` other than 0 |
| 200 | list, some backends down | `session list` when at least one backend answered. `exit_code` is 2 if any backend was a gateway error |
| 400 | `gateway_bad_request` | Body is not a JSON object; `args` is not a list of strings; `stdin` is not a string; `session` field and `--session` disagree; `house` or `backend` is not a string; `session` is required and missing; `each_backend` is not a boolean, comes with `house` or `backend`, or is on a verb that is not a probe |
| 401 | `gateway_auth` | Missing, unknown, or revoked bearer; namespace does not match the credential; admin bearer missing or wrong |
| 403 | `gateway_forbidden_session` | Unknown session, another product's session, or a pin that would move the owner. The detail does not say which |
| 403 | `gateway_forbidden` | `house` or `backend` is outside the product, or argv is `admin` or `serve`, or argv holds `--`, or `--record` is on a command that does not take it |
| 403 | `gateway_forbidden_record` | Another product's record, or a pin that would move it |
| 404 | `gateway_bad_request` | Method or path is not `POST <path>`. The detail is `POST ` plus the configured path |
| 404 | `gateway_unconfigured` | `GET <path>/admin/counts` when `admin.sha256` is unset |
| 409 | `gateway_backend_version_mismatch` | `memnet version` is not the product pin |
| 413 | `gateway_body_too_large` | Body above `body_max_bytes` |
| 502 | `gateway_backend_unreachable` | The backend stayed unreachable past the restart pause (`MEMNET_SERVE_RETRY_S`, default 30 s; MN-REQ-06.19), the version command did not answer, the client wait expired, or `session list` and no backend answered |

No HTTP response (the process exits 2 instead):

| Exit | Code | When |
|------|------|------|
| 2 | `gateway_unconfigured` | `MEMNET_GATEWAY_CONFIG` is missing |
| 2 | `gateway_bad_request` | The config file does not load, or the bind address is refused |

`exit_code` on HTTP refusals is 2. They are not engine lines. An engine `@ERR: not_found|…` stays `not_found`.

## Concurrency

The gateway is a threaded HTTP server. Each POST is one `send_command` to the owning `memnet serve`. The serve is a threaded TCP server. MN-REQ-06.13: each command's stdout, stderr, and `exit_code` are captured on that request's context, not by swapping process-global `sys.stdout`. One session's records do not appear in another session's envelope. A failed mutate does not come back as another call's `ok=1 fail=0`.

There is no serve-wide lock. Requests on different sessions still overlap. The cost is a context-local lookup on each write, not a queue. On this VM, 12 successful TCP mutates at once took 0.494 s against 0.525 s one after another (ratio 0.94). The work is CPU-bound under the GIL, so the overlap is small. A lock would queue every command and could not beat that serial time. The TCP listen backlog is 128 so a burst is queued instead of refused at `accept`.

The HTTP listener speaks HTTP/1.1 with keep-alive and sets `TCP_NODELAY` on each connection, so a caller that reuses its connection does not wait for a delayed ACK between the headers and the body (about 40 ms per call with Nagle on). The plain-MCP gateway client keeps one connection per thread. When the gateway has closed it, a write is sent again only if it cannot have reached the gateway; a read is retried once on a new connection, the same rule as the serve pool (MN-REQ-06.19). The client honours `HTTP_PROXY`, `HTTPS_PROXY` and `NO_PROXY` the way Python's urllib does (#398): an `http` gateway URL is sent to `HTTP_PROXY` as an absolute URL, an `https` one is tunnelled with `CONNECT` through `HTTPS_PROXY`, credentials in the proxy URL are sent as Basic `Proxy-Authorization`, and a host that `NO_PROXY` matches is reached directly. With none set it connects directly. To keep a gateway on loopback direct while a proxy is set, list it in `NO_PROXY`. A proxy variable that is set but cannot be used (a `socks5://` or other non-HTTP scheme, a URL with no host or a bad port) fails the call with `@ERR: gateway_unreachable|<VAR> ...`, which names the variable and the scheme but never the credentials; the client never falls back to a direct connection (#407). `ALL_PROXY` is not read, as in urllib: set `HTTP_PROXY` or `HTTPS_PROXY` for the gateway's scheme. When the proxy changes, the connection kept under the old one is closed.

The hop itself is small next to the serve, but each network hop costs a round trip. Every product calls the one shared front desk ([one-front-desk.md](one-front-desk.md)), so a product on another host crosses the network twice: product to desk, then desk to serve. On a network that crosses sites each hop can cost tens of milliseconds, and an uncached version check or a new connection per call adds another full round trip. Keep those down by reusing the kept-alive connection and keeping `version_cache_s` above `0`; do not run a gateway on each product's host to save the hop.

## Limits

The gateway does not enforce `MEMNET_MAX_ROWS`, `MEMNET_MAX_BATCH_LINES`, or `MEMNET_MAX_VALUE_BYTES`. Engine defaults are `MEMNET_MAX_ROWS` 5000, batch 1000 lines, value 32768 decoded bytes, line 135168 escaped bytes (`parts/common/memnet/memnet/config.py`). A product may send `--max-rows` and a mutate stdin up to the body ceiling. The backend still applies its own caps. Those refusals come back verbatim.

`session limits` and `session set-limits` (MN-REQ-05.6) carry `--session`, so they route as owned verbs like `mutate`: a product reaches only the sessions it owns (`gateway_forbidden_session` otherwise). The gateway forwards them unchanged and adds no code for them; a cap set this way can never exceed the backend's own.

`session copy --from <sid>` (MN-REQ-01.11) routes as an owned verb on its `--from` id: the source must be owned by the calling product (`gateway_forbidden_session` otherwise, and a payload `session` that disagrees with `--from` is `gateway_bad_request`). The new id in the reply is recorded as owned by that product on the same backend.

The gateway body ceiling is `body_max_bytes`, default **4194304** (4 MiB), the same figure as `MEMNET_SERVE_MAX_FRAME_BYTES`. State it in the config. Leave the gateway process's `MEMNET_SERVE_MAX_FRAME_BYTES` at least that large so the TCP client does not refuse a body the contract already accepted.

## Version pin

Each product has `pinned_version` (sample below, `0.20.0`). Before a forward, the gateway calls `version` on that backend and requires `@VER: memnet|<pin>`. A mismatch is `gateway_backend_version_mismatch` and the argv is not sent. Upgrading a serve without changing the pin refuses the product. Changing the pin is how the owner is notified: edit the config and restart the gateway.

`version_cache_s` defaults to 15. Set `0` to check every call. A serve upgraded inside a non-zero window can still be reached until the cache expires. `0` costs a second round trip to the serve on every call (the `version` command before the forward), which roughly doubles a call when the serve hop is the slow part, so keep a non-zero value unless upgrades happen without a gateway restart.

## Placement probes

For a new unpinned session with more than one live backend, the gateway asks each live, pin-matching backend for `session load-report` (MN-REQ-06.24). Two keys bound what that costs, and one optional key on a backend weighs its memory:

| Key | Default | Meaning |
|-----|---------|---------|
| `load_probe_timeout_s` | the smaller of `1` and `backend_timeout_s` | Timeout for one load-report probe. Must be above `0`. It applies only to these probes; forwarded calls and `version` checks keep `backend_timeout_s`. |
| `load_fail_cache_s` | `5` | How long a failed or missing report is remembered as unknown, capped by `version_cache_s`. `0` turns it off, so every placement asks that backend again. Must not be negative. |
| `backends.<id>.memory_budget_bytes` | unset | Optional memory budget for that backend's serve, in bytes (#388). When it is set and the report gives `rss_bytes`, the backend's room is its free slots times `max(0, 1 - rss_bytes / memory_budget_bytes)`, so a serve at or over its budget ranks with the full ones. Unset, or a report with no `rss_bytes`, counts free slots alone. Must be a positive integer. It only ranks backends; it never refuses a placement or evicts. |

The load reports are probed in parallel, so a cold cache costs about one `load_probe_timeout_s`, not one per backend. The `version` checks before them stay serial, because the last candidate's pause through a serve restart (MN-REQ-06.19) depends on list order. A good report is cached for `version_cache_s`. Backends that reported room rank first (most room wins, a tie keeps list order; room is free slots, weighed by memory where a budget is set), then backends whose report is unknown, in list order, then backends that reported no free slots, in list order, since placing there evicts a session (MN-REQ-05.5). Each placement takes one slot off the chosen backend's cached report, keeping its memory share, so a burst inside one cache window spreads. That count is kept per gateway process, so a second gateway or a restart starts again from the next report. The load report itself stays a whole-serve count, as MN-REQ-06.23 says.

```json
"backends": {
  "a": {"host": "127.0.0.1", "port": 18790, "memory_budget_bytes": 2147483648},
  "b": {"host": "127.0.0.1", "port": 18791}
}
```

## Admin counts

`GET <path>/admin/counts` with `Authorization: Bearer <admin credential>`.

The admin secret is stored as `admin.sha256` only. The JSON lists each product's `requests`, `gateway_refusals`, and `backend_errors`. It has no graph text and no session id. Counts are in memory and reset when the process stops. If `admin.sha256` is unset, the route is `gateway_unconfigured` (HTTP 404).

## Listener

Default bind `127.0.0.1`. Tailnet addresses in `100.64.0.0/10` and Tailscale IPv6 `fd7a:115c:a1e0::/48` are allowed. `0.0.0.0` and other public addresses are refused unless `MEMNET_GATEWAY_ALLOW_PUBLIC=1`. Bind the loopback, or the host's own tailnet address. Do not publish the port.

## Examples

Credential and session ids below are placeholders. The backend id `pi-endleaf` is the live Endleaf id; any other string is valid if the config uses it consistently.

### session open

```http
POST /gateway
Authorization: Bearer <endleaf credential>
Content-Type: application/json

{
  "args": ["session", "open", "--map-file", "/var/memnet/schema.product.txt"],
  "namespace": "endleaf",
  "backend": "pi-endleaf"
}
```

```json
{
  "exit_code": 0,
  "stdout": "@SESSION: mn_example|2026-10-08T16:00:00Z|60\n",
  "stderr": "MEMNET_SESSION=mn_example\n"
}
```

The gateway records `mn_example` → backend `pi-endleaf`. The map path is on that serve, because `args` are not rewritten.

### MATCH … SET

```json
{
  "args": ["mutate", "--stdin", "--session", "mn_example"],
  "stdin": "MATCH (n {id: 'TSK_gw'}) SET n.status = 'settled'\n",
  "session": "mn_example",
  "namespace": "endleaf"
}
```

Reply `exit_code`, stdout, and stderr are the serve's. A missing element comes back as the engine line `@ERR: not_found|…`, not a `gateway_` line.

### Edge delete

```json
{
  "args": ["mutate", "--stdin", "--session", "mn_example"],
  "stdin": "MATCH ()-[r {id: 'E_gw'}]->() DELETE r\n",
  "session": "mn_example"
}
```

On 0.19.20 this empty-paren form deletes the edge (see closed decision 11). The gateway still forwards the bytes unchanged. It does not rewrite the statement. `MATCH (n WHERE true)-[r {id: 'E_gw'}]->() DELETE r` remains a valid spelling as well.

## Endleaf configuration

Hash the product credential and an admin credential. Do not commit the plaintext.

```bash
python -c "import hashlib,sys; print(hashlib.sha256(sys.argv[1].encode()).hexdigest())" 'REPLACE_WITH_ENDLEAF_CREDENTIAL'
```

The product host exports the plaintext bearer as `MEMNET_GATEWAY_TOKEN` (for example from `/etc/endleaf/memnet-gateway.env`). That file is not read by `memnet-mcp`. `MEMNET_MCP_HTTP_TOKEN` is deprecated and does not authenticate this route.

`/etc/memnet/gateway.json` (mode 0600, not in git). Backend ids are chosen by the operator. This sample uses the live id:

```json
{
  "bind": "127.0.0.1",
  "port": 18770,
  "path": "/gateway",
  "body_max_bytes": 4194304,
  "state_path": "/var/lib/memnet/gateway-owners.json",
  "version_cache_s": 15,
  "backend_timeout_s": 30,
  "load_probe_timeout_s": 1,
  "load_fail_cache_s": 5,
  "admin": {"sha256": "<sha256 hex of the admin bearer>"},
  "backends": {
    "pi-endleaf": {
      "host": "100.118.79.40",
      "port": 18795
    }
  },
  "products": {
    "endleaf": {
      "backends": ["pi-endleaf"],
      "houses": {"syson": "pi-endleaf"},
      "pinned_version": "0.20.0",
      "credentials": [
        {"id": "endleaf-1", "sha256": "<sha256 hex>", "revoked": false}
      ]
    }
  }
}
```

The gateway host needs the mcp extra: `pip install 'memnet-llm[mcp]'`. Without it, `memnet-mcp` exits 2 with one `@ERR: mcp_extra_missing|…` line naming that install.

```bash
export MEMNET_GATEWAY_CONFIG=/etc/memnet/gateway.json
memnet-mcp --transport gateway
```

Rotate by appending a new `{id, sha256, revoked: false}` and setting the old object's `revoked` to true. Restart is required for a config edit. The owner file remembers session → backend across restarts. It holds session ids. The admin counts endpoint does not.

To add a standby later, append another backend id to `backends` and to `endleaf.backends`, in failover order. Do not put another product's backend on Endleaf's list.

## Closed decisions

11. **Empty-paren edge delete.** On 0.19.18, `MATCH ()-[r {id}]->() DELETE r` did not delete an edge. On 0.19.20 it does (honoured; `tests/test_doc_gate_readiness.py`). The gateway still does not rewrite the statement. Closed for this pin.

## Open decisions

1. **Agent MCP tools.** stdio and streamable-http `pin_map` / `mutate` do not use the registry. Only `--transport gateway` does. Whether those tools should route by session is open.
2. **One gateway process.** The owner file is local. A second gateway does not share it. Multi-instance ownership is open.
3. **Admin counts reset** when the process stops. Durable counts are open.
4. **List `max`.** The filtered stat keeps the backend's `max`. Whether to hide `max` is open.
5. **Unknown and foreign sessions** share `gateway_forbidden_session` so the caller cannot tell them apart.
6. **Failover** is only for a new session with no `house` and no `backend`. There is no automatic return to a recovered preferred backend, and no SnapshotHandCarry (same sid, new owner). That relocate stays the #191 invent.
7. **Public bind** exists only behind `MEMNET_GATEWAY_ALLOW_PUBLIC=1`. Leave it unset on a public host.
8. **Bind host** must be an IP in loopback or tailnet, or the name `localhost`. MagicDNS names are not resolved.
9. **Tip keys.** Federating `mn_tip_` into this credential store is open. This cut does not.
10. **Version cache.** Default 15 seconds. The sample config sets `0`.
12. **`session list` on a shared backend** shows only sids this gateway recorded for that product. A session opened on the serve by a path other than this gateway is invisible here and is refused as unknown. Whether the gateway should adopt a sid the product already holds on its pinned backend is open.
