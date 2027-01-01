# MemNet

MemNet is **graph memory for LLMs**: an external knowledge graph that gives a model long-lived memory, read piece by piece. The model does not hold the whole job in its context window. It writes what matters into a graph of nodes and edges, then reads back one small bounded piece at a time, only when a turn needs it. A model drifts even within one session, so a short read from a stable store beats a long chat history.

- **High speed.** Measured on synthetic 100k-row sessions, a node write took 0.14 ms and an id-less edge write 0.20 ms, down from 4.9 ms and 45.5 ms in 0.20.7 ([`CHANGELOG.md`](CHANGELOG.md), 0.20.8).
- **Lightweight.** A Python package (`py3-none-any` wheel, 318670 bytes for 0.24.0) with a command-line tool and no database to install. The graph lives in memory.
- **Extendable.** You define your own node kinds and fields in a session map (`SCHEMA` lines). `PROXY` nodes link one session to a node in another. Agents connect through MCP over stdio or streamable HTTP, and the gateway front desk puts several products, each with its own token, in front of several `memnet serve` backends.
- **You run it yourself.** On your own machine, or across your own machines over Tailscale. There is no hosted service.
- **Sessions expire from RAM but can stay on disk.** A session has a time to live (TTL, 60 minutes by default). Save-on-expire and live persist are on by default on `memnet serve`, so the data outlives the TTL and the server. See [Durability](#durability).

MemNet is not a vector store, not RAG and not a notepad inside the chat. Your host keeps the documents and runs its own search. MemNet holds the working set for one job: tasks, decisions, and locators that point into your documents. The design reasoning is in [`docs/SHAPE.md`](docs/SHAPE.md).

## Features

### Working-memory slice loop (the core loop)

An agent works with memory one bounded slice at a time:

1. **Read a bounded slice.** `pin_map` (`memnet query pin-map --session "$SID" --kind TSK --depth 2`) returns the neighbourhood of a cue, clipped by depth and row caps. With no cue it returns the session outline, worth asking for once at the start of a job.
2. **Carry a slice out as shaped GQL.** `export_pin_map` (`memnet export pin-map --session "$SID" --kind TSK`) writes the slice out in the same GQL you write with, so it can be handed to another agent or session as a file.
3. **Commit only the delta back.** `mutate` (`memnet mutate --session "$SID" --stdin`) writes just what changed.
4. **Split the haystack into sessions.** Keep each sub-unit in its own session (session strata, `memnet session list` lists the live ones). `session_copy` (`memnet session copy --from "$SID"`) starts a new session from a copy of a live one.
5. **Link slices across sessions.** A `PROXY` node points at a node in another session, and `follow_proxy` (`memnet query follow --session "$SID" --id P_spec`) follows it one hop.

The model names the slice `LivePinMap`, carried on the `LivePinMapOutPort` and `LivePinMapInPort` ports (`sysml-models/models/connections.sysml`); there is no import verb for a slice, so a carried slice goes back in with `mutate`. More: [`docs/extras/memnet-session-strata.md`](docs/extras/memnet-session-strata.md), [`docs/operations/cluster-route-vs-slice-hand-carry.md`](docs/operations/cluster-route-vs-slice-hand-carry.md), [`docs/LLM-GUIDE.md`](docs/LLM-GUIDE.md).

### Sessions

A session is one graph with a TTL, a row cap and a byte cap. Open it with a map that declares the node kinds and their fields, and you get an opaque id. Whoever holds the id can read and write the session, so treat it like a key.

- **Open:** `memnet session open --map-file map.txt`. The id goes to stderr as `MEMNET_SESSION=...`.
- **Write, `mutate`:** send only what changed, as gated `CREATE`, `MERGE`, `SET` and `DELETE` statements in openCypher-shaped GQL: `memnet mutate --session "$SID" --stdin`. See the [wire profile](docs/grammar/gql-wire-profile.md).
- **Read, `pin_map`:** give a cue (a kind, a field value or a keyword) and get a bounded neighbourhood around the matches: `memnet query pin-map --session "$SID" --kind TSK --depth 2`. `--depth 0` gives the seeds alone, and `--paged` pages a long reply.
- **Other reads (0.22.8).** `pin_map` is still the memory read; these sit beside it or narrow it, all opt-in:
  - Bounded lookup, `gql_read` (#449, MN-REQ-14.14): `memnet query gql-read --session "$SID" --query "MATCH (t:TSK) RETURN t.goal LIMIT 20"`. `LIMIT` is required, 1..500.
  - Shortest path (#447, MN-REQ-04.14): name the other end with `--to`, `--to-kind`, `--to-locator` or `--to-keyword`, e.g. `memnet query pin-map --session "$SID" --kind TSK --locator goal=A --to-locator goal=B`.
  - Walk filters (#445, MN-REQ-04.13): `--relation` (repeatable) keeps only those edge types, `--dir out|in|both` sets the direction, e.g. `memnet query pin-map --session "$SID" --kind TSK --relation dependsOn --dir out`.
  - Neighbourhood paging (#446, MN-REQ-14.13): `--paged` returns `max_rows` rows and a `pin_map_cursor` token while rows remain, e.g. `memnet query pin-map --session "$SID" --kind TSK --depth 2 --paged`.
- **Session outline:** `pin_map` with no cue returns the session outline, worth asking for once at the start of a job:

  ```text
  ## outline LIMIT=3 kinds=NPC,TSK
  (:NPC {name: 'Ana', status: 'active'})
  (:TSK {goal: 'Write the test report', status: 'in_progress'})
  ```

Playbook: [`docs/LLM-GUIDE.md`](docs/LLM-GUIDE.md).

### Caps

Hard limits on rows, bytes, depth and fan-out keep every reply small. `memnet session limits --session "$SID"` shows a session's TTL and caps with current use, and `memnet session set-limits` changes them. When a cap clips a reply, the reply says so. See [`docs/cap-contract.md`](docs/cap-contract.md).

### PROXY nodes and cross-session follow

A `PROXY` node points at one node in a session, possibly another session. `pin_map` never follows it and shows it as a plain node; `memnet query follow --session "$SID" --id P_spec` follows it one hop:

```text
@STAT: follow|ok
(:TSK {goal: 'Write the spec', status: 'todo'})
```

Write one with `CREATE (:PROXY {id: 'P_spec', target_session: '<session id>', target: '<node nickname>'})`. See "PROXY nodes" in [`docs/LLM-GUIDE.md`](docs/LLM-GUIDE.md).

### Session copy

`memnet session copy --from "$SID"` copies a live session in memory under a new id, with the same graph and a fresh TTL. No file is written.

### Snapshots

`memnet session save --session "$SID" --file snap.snap` writes a snapshot file, and `memnet session load --file snap.snap` reads it back as a session. Backups: [`docs/operations/backup.md`](docs/operations/backup.md).

### Save on expire

On `memnet serve`, a session is written to disk when its TTL ends. With `MEMNET_RELOAD_EXPIRED=1` it comes back under the same id when it is next used (the reply carries `@WRN: session_reloaded|expire_snap`). `MEMNET_EXPIRE_SNAPSHOT_DIR` sets where the snapshots go.

### Live persist

By default on `memnet serve` (`MEMNET_PERSIST=full`), the server writes each changed session to disk and restores the sessions on restart, and every committed write is acknowledged only once it is on disk. `MEMNET_PERSIST=off` turns this off. See [`docs/operations/live-persist.md`](docs/operations/live-persist.md).

### Shared sessions for several agents

One `memnet serve` owns the sessions, so several agents or processes that hold the same session id read and write the same graph. The server binds `127.0.0.1:18765` by default; on Tailscale, bind a tailnet address and firewall the rest. An optional per-session access control (CapsPolicy ACL) is off until you turn it on with `memnet session acl-enable` and grant callers with `memnet session acl-grant`. See [`docs/operations/multi-agent-sessions.md`](docs/operations/multi-agent-sessions.md).

### MCP tools over stdio and streamable HTTP

`memnet-mcp` gives agents the same operations as MCP tools (`session_open`, `mutate`, `pin_map`, `follow_proxy`, `session_copy`, `serve_status` and others; install the `mcp` extra).

- **stdio:** `memnet-mcp`. One agent on one machine; the engine runs inside the MCP process.
- **Streamable HTTP:** `memnet-mcp --transport streamable-http`. Binds `127.0.0.1:18766`, path `/mcp`, by default.

See [`parts/memnet-mcp/README.md`](parts/memnet-mcp/README.md).

### Gateway front desk

`memnet-mcp --transport gateway` with `MEMNET_GATEWAY_CONFIG=<file>` is one authenticated HTTP front for several products and several `memnet serve` backends. The JSON config lists the backends and, per product, its backends, a pinned version and its credentials as SHA-256 digests; callers send `Authorization: Bearer <product token>`. A new session is placed on one of the product's backends, and an optional `memory_budget_bytes` on a backend weighs that placement. `serve_status` on the gateway transport lists every backend of the product:

```json
{"transport": "gateway", "running": true, "host": null, "port": null, "verbs": null, "sessions_evicted": null, "sessions_unsaveable_held": null, "last_evicted_product": null, "backends": [{"backend": "a", "running": true, "save_on_expire": false, "expire_snapshot_dir_set": false, "expire_snapshot_failed": 0}, {"backend": "b", "running": true, "save_on_expire": false, "expire_snapshot_dir_set": false, "expire_snapshot_failed": 0}], "save_on_expire": false, "expire_snapshot_dir_set": false, "expire_snapshot_failed": 0}
```

See [`docs/operations/one-front-desk.md`](docs/operations/one-front-desk.md) and [`docs/operations/product-gateway-contract.md`](docs/operations/product-gateway-contract.md).

### Usage counters and reports

`memnet session verb-usage` prints the per-verb usage counters of the serve process as one JSON line (calls, errors, rows touched, server time buckets). `memnet session load-report` prints session, row and byte counts against the caps. Both are counts only and carry no session ids. `serve_status` includes the verb counters outside the gateway transport.

### Working memory for SysML modelling

MemNet keeps no SysML reader: a SysML tool maps its model to nodes and edges itself, opens a session with its own map and writes with `mutate`. This repo's own model lives in `sysml-models/`; see [Model working copy](#model-working-copy).

## Install

MemNet needs Python 3.11 or later. The PyPI package is `memnet-llm`. It installs the `memnet` command-line tool and the `memnet-mcp` MCP server.

```bash
pip install memnet-llm
# or pin this release
pip install memnet-llm==0.25.0
```

Add the `mcp` extra on any host that runs `memnet-mcp`:

```bash
pip install 'memnet-llm[mcp]'
```

The `pyproject` version is the version of record. Release notes are in [`CHANGELOG.md`](CHANGELOG.md), and the meaning of each part of the version number is in [`docs/ROADMAP.md`](docs/ROADMAP.md).

## Quickstart

This walk-through starts a local server, opens a session, writes two nodes and an edge, and reads them back. Apart from `serve`, `version`, `guide` and `examples`, every `memnet` command talks to a running server.

1. In terminal 1, start the server. It listens on `127.0.0.1:18765` by default:

   ```bash
   memnet serve
   ```

2. In terminal 2, write a session map. It declares the node kinds and their fields:

   ```bash
   cat > map.txt <<'EOF'
   SCHEMA TSK ; fields=id goal status
   SCHEMA NPC ; fields=id name status
   EOF
   ```

3. Open a session. The session id goes to stderr as `MEMNET_SESSION=...`:

   ```bash
   memnet session open --map-file map.txt 2> open.err
   SID=$(sed -n 's/^MEMNET_SESSION=//p' open.err)
   ```

   stdout prints one line, `@SESSION: <id>|<expiry time>|<ttl minutes>`, for example `@SESSION: mn_xxxxxxxx|2026-01-01T00:00:00.000000Z|60` (a made-up id).

   The server receives your arguments, not your shell environment, so pass `--session "$SID"` on every later command. The server reads `--map-file` itself, so give it an absolute path if the server's working directory differs from yours.

4. Write two nodes and an edge:

   ```bash
   memnet mutate --session "$SID" --stdin <<'EOF'
   CREATE (:TSK {id: 'TSK_report', goal: 'Write the test report', status: 'in_progress'})
   CREATE (:NPC {id: 'NPC_ana', name: 'Ana', status: 'active'})
   MATCH (n:NPC {id: 'NPC_ana'}), (t:TSK {id: 'TSK_report'}) CREATE (n)-[:helps]->(t)
   EOF
   ```

   The written rows echo on stdout, and stderr reports `ok=3 fail=0`. You do not mint ids. The `id` property is an optional nickname.

5. Find the task, then read its neighbourhood:

   ```bash
   memnet query pin-map --session "$SID" --kind TSK --depth 0 --max-rows 8
   memnet query pin-map --session "$SID" --kind TSK --depth 2
   ```

   The first call prints only the seed:

   ```text
   (:TSK {goal: 'Write the test report', status: 'in_progress'})
   ```

   The second prints the seed and everything within two hops:

   ```text
   (:NPC {name: 'Ana', status: 'active'})
   (:TSK {goal: 'Write the test report', status: 'in_progress'})
   (:NPC {name: 'Ana', status: 'active'})-[:helps]->(:TSK {goal: 'Write the test report', status: 'in_progress'})
   ```

   The reply is shaped GQL: nodes and edges written the way you would write them in a `CREATE`.

The server keeps running until you stop it (Ctrl+C in terminal 1). Run `memnet guide` for a short overview. It needs no server.

A single agent can skip the server: `memnet-mcp` on stdio runs the engine inside its own process. Use `memnet serve` when more than one process must see the same graph.

## The ways to reach MemNet

| Face | Command | Use it when |
|------|---------|-------------|
| CLI | `memnet ...` | Scripts and humans. Talks to a running `memnet serve`. |
| Server | `memnet serve` | One long-running process that owns the sessions. Binds `127.0.0.1:18765` by default. |
| MCP over stdio | `memnet-mcp` | One agent on one machine. The engine runs inside the MCP process. |
| MCP over streamable HTTP | `memnet-mcp --transport streamable-http` | A remote MCP client. Binds `127.0.0.1:18766`, path `/mcp`, by default. |
| Gateway (front desk) | `memnet-mcp --transport gateway` | Several products or several servers behind one authenticated HTTP front. Needs `MEMNET_GATEWAY_CONFIG`. |

`memnet --help` and `memnet <command> --help` list the flags, but they need a reachable server and otherwise exit 2 with `@ERR: serve_required|...`. `memnet serve --help`, `memnet version`, `memnet guide` and `memnet-mcp --help` work without one.

`memnet serve` and the streamable-HTTP server refuse a non-loopback bind unless you opt in (`MEMNET_SERVE_ALLOW_REMOTE=1`, `MEMNET_MCP_ALLOW_REMOTE=1`). The gateway allows loopback and Tailscale addresses, and refuses other addresses unless `MEMNET_GATEWAY_ALLOW_PUBLIC=1`. `memnet serve` has no login of its own: bind a loopback or tailnet address and firewall the rest.

More:
- MCP tools, transports and HTTP settings: [`parts/memnet-mcp/README.md`](parts/memnet-mcp/README.md)
- The front desk and the gateway config: [`docs/operations/one-front-desk.md`](docs/operations/one-front-desk.md), [`docs/operations/product-gateway-contract.md`](docs/operations/product-gateway-contract.md)
- Several agents on one session: [`docs/operations/multi-agent-sessions.md`](docs/operations/multi-agent-sessions.md)

## Configuration

Settings come from environment variables. Set server variables on the `memnet serve` process. [`.env.example`](.env.example) lists them with comments.

| Variable | Default | Purpose |
|----------|---------|---------|
| `MEMNET_SERVE_HOST`, `MEMNET_SERVE_PORT` | `127.0.0.1`, `18765` | Where `memnet serve` binds, and where the CLI connects |
| `MEMNET_SERVE_ALLOW_REMOTE` | unset | `1` allows a non-loopback bind |
| `MEMNET_SESSION_TTL_MINUTES` | `60` | Session TTL when `--ttl` is not given |
| `MEMNET_STATE_DIR` | `~/.local/state/memnet` | Root for checkpoint, upgrade and live persist files |
| `MEMNET_SAVE_ON_EXPIRE` | on | Save a session when its TTL ends; `0` turns it off |
| `MEMNET_EXPIRE_SNAPSHOT_DIR` | unset | Directory for those snapshots (with save-on-expire on and this unset: `<MEMNET_STATE_DIR>/expire-snapshots`) |
| `MEMNET_EXPIRE_STORE_NODE` | unset | `1` on the one node that holds the shared expired-session store (needs `MEMNET_EXPIRE_SNAPSHOT_DIR` and `MEMNET_EXPIRE_STORE_TOKEN`); see [shared-expire-store](docs/operations/shared-expire-store.md) |
| `MEMNET_EXPIRE_STORE_REMOTE` | unset | `host:port` of the store node's serve, on every other cluster node (over the tailnet, not a mount) |
| `MEMNET_EXPIRE_STORE_TOKEN` | unset | Shared token for the store requests (store node and every node using `MEMNET_EXPIRE_STORE_REMOTE`) |
| `MEMNET_EXPIRE_STORE_CLUSTER` | unset | `1` marks a cluster node: it must declare the shared store or refuse to start |
| `MEMNET_RELOAD_EXPIRED` | off | `1` reloads an expired session's snapshot, under the same id, when it is next used |
| `MEMNET_PERSIST` | `full` | Live persist on `memnet serve`: a write is acknowledged once it is on disk; `off` turns it off |
| `MEMNET_REQUEST_LOG` | unset | Write one JSON line per server request to this file (also `memnet serve --request-log`) |
| `MEMNET_MAX_ROWS`, `MEMNET_MAX_SESSIONS` | `5000`, `1024` | Row cap per session, and concurrent sessions per server |
| `MEMNET_MAX_ROWS_RAISED` | `10000` | Row cap of a session that opts in (`session set-limits --raise-rows`); `0` allows no opt-in |
| `MEMNET_MCP_TRANSPORT` | in-process | `tcp` makes `memnet-mcp` use a running `memnet serve`; `gateway` routes it through the front desk |
| `MEMNET_MCP_HTTP_HOST`, `MEMNET_MCP_HTTP_PORT`, `MEMNET_MCP_HTTP_PATH` | `127.0.0.1`, `18766`, `/mcp` | Streamable-HTTP bind (also `--host`, `--port`, `--path`) |
| `MEMNET_GATEWAY_CONFIG` | unset | Path to the gateway's JSON config |

An invalid persist value stops the server at start with `@ERR: config_conflict|...`. The remaining caps, persist and snapshot variables are in [`.env.example`](.env.example), [`docs/operations/live-persist.md`](docs/operations/live-persist.md) and [`parts/memnet-mcp/README.md`](parts/memnet-mcp/README.md).

## Durability

The graph lives in memory. On `memnet serve`, save-on-expire and live persist are on by default, so a session outlives its TTL and a server restart; with `MEMNET_SAVE_ON_EXPIRE=0` and `MEMNET_PERSIST=off` it is gone when its TTL ends or the server stops. Three things keep it:

- **Snapshots.** `memnet session save` and `memnet session load` write and read a snapshot file.
- **Save on expire.** On by default (`MEMNET_SAVE_ON_EXPIRE=0` turns it off): a session is written to disk when its TTL ends. With `MEMNET_RELOAD_EXPIRED=1` it comes back under the same id when it is next used.
- **Live persist.** On by default (`MEMNET_PERSIST=full`; `off` turns it off): the server writes each changed session to disk and restores them on restart, and acknowledges every committed write only once it is on disk.

Details and trade-offs: [`docs/operations/live-persist.md`](docs/operations/live-persist.md). Backups and upgrades: [`docs/operations/backup.md`](docs/operations/backup.md), [`docs/operations/safe-upgrade.md`](docs/operations/safe-upgrade.md).

## Known limits

- One session lives on one server. Linking several servers is open work ([#47](https://github.com/sysci-labs/MemNet/issues/47)). The gateway places each new session on one backend and does not move it afterwards.
- `pin_map` output can be written out as GQL (`memnet export pin-map`), but reading edited pin maps back in is not built. SysML v2 text export and round-trip belong to SysMLEdge, not MemNet ([#66](https://github.com/sysci-labs/MemNet/issues/66)).
- MemNet has no search or RAG tool. The host runs its own search and commits locators with `mutate`.
- Access control per session (CapsPolicy ACL) is off until you enable it with `memnet session acl-enable`.
- The package is alpha (`Development Status :: 3 - Alpha`).

## Model working copy

The model of MemNet itself is SysML v2 text. The source of truth is the SysMLEdge desk `memnet` ([sysmledge.inkmirage.xyz](https://sysmledge.inkmirage.xyz/), MCP `sysmledge`). Git `sysml-models/` is a desk export only (stamp `.desk-rev`); never hand-edit it.

- Changes are staged and checked on the desk. A desk Save happens only on the owner's own yes.
- After a desk Save, an export PR backs it up and touches only `sysml-models/models/`.

See rule 6 ("Model host") in [`AGENTS.md`](AGENTS.md).

## Contributing

Work on a feature branch and open a pull request against `master`. Pull requests run the tests on Python 3.11. Pushes to `master` and version tags (`v*`) run 3.11 and 3.12 ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)).

```bash
git clone https://github.com/sysci-labs/MemNet.git
cd MemNet
pip install -e ".[dev,mcp]"
pytest
ruff check parts/common/memnet parts/memnet-mcp/software ops/tip_access_portal tests
ruff format --check parts/common/memnet parts/memnet-mcp/software ops/tip_access_portal tests
```

- Run the tests as a normal user, not as root, and one copy at a time on a machine (runs clash over local ports).
- Keep the full git history: the cross-version upgrade test skips on a shallow clone.
- Add a line under `Unreleased` in [`CHANGELOG.md`](CHANGELOG.md). Write docs in British English.
- Layout and contributor rules: [`LAYOUT.md`](LAYOUT.md) and [`AGENTS.md`](AGENTS.md). Full documentation index: [`docs/README.md`](docs/README.md).

## Licence

MIT. See [`LICENSE`](LICENSE).
