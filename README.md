# MemNet

MemNet is an external knowledge graph that gives an LLM long-lived memory. The model does not hold the whole job in its context window. It writes what matters into a graph of nodes and edges, then reads back one small piece at a time, only when a turn needs it. A model drifts even within one session, so a short, bounded read from a stable store beats a long chat history.

- **Lightweight.** A Python package with a command-line tool. No database to install.
- **You run it yourself.** On your own machine, or across your own machines over Tailscale. There is no hosted service.
- **Sessions expire from RAM but can stay on disk.** The live graph is in memory. A session has a time to live (TTL, 60 minutes by default). With snapshots or live persist switched on, the data outlives the TTL and the server. See [Durability](#durability).

MemNet is not a vector store, not RAG and not a notepad inside the chat. Your host keeps the documents and runs its own search. MemNet holds the working set for one job: tasks, decisions, and locators that point into your documents. The design reasoning is in [`docs/SHAPE.md`](docs/SHAPE.md).

## Install

MemNet needs Python 3.11 or later. The PyPI package is `memnet-llm`. It installs the `memnet` command-line tool and the `memnet-mcp` MCP server.

```bash
pip install memnet-llm
# or pin this release
pip install memnet-llm==0.22.5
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

## Core concepts

- **Session.** One graph with a TTL, a row cap and a byte cap. You open it with a map and get an opaque id. Whoever holds the id can read and write the session, so treat it like a key. To hand work to another agent, pass the id, not the graph.
- **Map.** The node kinds and fields a session allows (`SCHEMA ...` lines).
- **`mutate`.** The one write: gated `CREATE`, `MERGE`, `SET` and `DELETE` statements in openCypher-shaped GQL ([wire profile](docs/grammar/gql-wire-profile.md)). Send only what changed.
- **`pin_map`.** The one read: a cue (a kind, a field value, or a keyword) and a bounded neighbourhood around the matches. Call it only when a turn needs memory, give it a real cue, and drop earlier maps from the prompt first. An empty cue returns the session outline, which is worth asking for once at the start of a job.
- **Caps.** Hard limits on rows, bytes, depth and fan-out. When a cap clips a reply, the reply says so. See [`docs/cap-contract.md`](docs/cap-contract.md).
- **`PROXY` nodes.** A node that points at a node in another session. `pin_map` never follows it; `memnet query follow` follows it one hop. See [`docs/LLM-GUIDE.md`](docs/LLM-GUIDE.md).

The full agent playbook (the read-write loop, the error table, the MCP tools) is [`docs/LLM-GUIDE.md`](docs/LLM-GUIDE.md).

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
| `MEMNET_SAVE_ON_EXPIRE` | off | Save a session when its TTL ends |
| `MEMNET_EXPIRE_SNAPSHOT_DIR` | unset | Directory for those snapshots (with save-on-expire on and this unset: `<MEMNET_STATE_DIR>/expire-snapshots`) |
| `MEMNET_RELOAD_EXPIRED` | off | `1` reloads an expired session's snapshot, under the same id, when it is next used |
| `MEMNET_PERSIST` | `off` | `full` turns on live persist |
| `MEMNET_REQUEST_LOG` | unset | Write one JSON line per server request to this file (also `memnet serve --request-log`) |
| `MEMNET_MAX_ROWS`, `MEMNET_MAX_SESSIONS` | `5000`, `1024` | Row cap per session, and concurrent sessions per server |
| `MEMNET_MCP_TRANSPORT` | in-process | `tcp` makes `memnet-mcp` use a running `memnet serve`; `gateway` routes it through the front desk |
| `MEMNET_MCP_HTTP_HOST`, `MEMNET_MCP_HTTP_PORT`, `MEMNET_MCP_HTTP_PATH` | `127.0.0.1`, `18766`, `/mcp` | Streamable-HTTP bind (also `--host`, `--port`, `--path`) |
| `MEMNET_GATEWAY_CONFIG` | unset | Path to the gateway's JSON config |

An invalid persist value stops the server at start with `@ERR: config_conflict|...`. The remaining caps, persist and snapshot variables are in [`.env.example`](.env.example), [`docs/operations/live-persist.md`](docs/operations/live-persist.md) and [`parts/memnet-mcp/README.md`](parts/memnet-mcp/README.md).

## Durability

The graph lives in memory, so by default a session is gone when its TTL ends or the server stops. Three things keep it:

- **Snapshots.** `memnet session save` and `memnet session load` write and read a snapshot file.
- **Save on expire.** With `MEMNET_SAVE_ON_EXPIRE` set, a session is written to disk when its TTL ends. With `MEMNET_RELOAD_EXPIRED=1` it comes back under the same id when it is next used.
- **Live persist.** With `MEMNET_PERSIST=full`, the server writes each changed session to disk and restores them on restart. `memnet mutate --durable` then replies only once the write is on disk.

Details and trade-offs: [`docs/operations/live-persist.md`](docs/operations/live-persist.md). Backups and upgrades: [`docs/operations/backup.md`](docs/operations/backup.md), [`docs/operations/safe-upgrade.md`](docs/operations/safe-upgrade.md).

## Known limits

- One session lives on one server. Linking several servers is open work ([#47](https://github.com/chouswei/MemNet/issues/47)). The gateway places each new session on one backend and does not move it afterwards.
- `pin_map` output can be written out as GQL (`memnet export pin-map`), but reading edited pin maps back in is not built. SysML v2 text export and round-trip belong to SysMLEdge, not MemNet ([#66](https://github.com/chouswei/MemNet/issues/66)).
- MemNet has no search or RAG tool. The host runs its own search and commits locators with `mutate`.
- Access control per session (CapsPolicy ACL) is off until you enable it with `memnet session acl-enable`.
- The package is alpha (`Development Status :: 3 - Alpha`).

## Model working copy

The model of MemNet itself is SysML v2 text. Git `sysml-models/` is the source of truth. The working copy is the SysMLEdge desk `memnet` ([sysmledge.inkmirage.xyz](https://sysmledge.inkmirage.xyz/), MCP `sysmledge`), in Repo-SSOT mode.

- Changes are staged and checked on the desk. A desk Save happens only on the owner's own yes.
- After a desk Save, an export PR backs it up and touches only `sysml-models/models/`.

See rule 6 ("Model host") in [`AGENTS.md`](AGENTS.md).

## Contributing

Work on a feature branch and open a pull request against `master`. Pull requests run the tests on Python 3.11. Pushes to `master` and version tags (`v*`) run 3.11 and 3.12 ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)).

```bash
git clone https://github.com/chouswei/MemNet.git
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
