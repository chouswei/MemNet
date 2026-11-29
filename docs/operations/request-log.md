# Per-request serve log

## Purpose

When two heavy requests overlapped, the serve engine left no trace, and clients hit the 30 s timeout without anyone seeing why. The per-request log records one line for each request, so overlap, queueing and slow commands can be found afterwards.

The log is off by default.

## Enable

```sh
memnet serve --request-log PATH
```

or set the environment variable:

```sh
MEMNET_REQUEST_LOG=PATH
```

On the Pi the journal is RAM-only, so the journal does not persist. Use a file under the user's state directory. Create the directory first:

```sh
mkdir -p "$HOME/.local/state/memnet"
MEMNET_REQUEST_LOG=$HOME/.local/state/memnet/request.jsonl
```

### Rotation

The file rotates by size.

- `MEMNET_REQUEST_LOG_MAX_BYTES`: rotate when the file reaches this size. Default `10485760` (10 MiB).
- `MEMNET_REQUEST_LOG_BACKUPS`: number of old files kept. Default `3` (minimum `1`), giving `PATH.1` to `PATH.3`.

## Fields

Each line is one JSON object.

| Field | Meaning |
|---|---|
| `received_ms` | Epoch milliseconds when the request frame was received. |
| `finished_ms` | Epoch milliseconds when the reply was sent. |
| `queue_wait_ms` | Time from the frame being fully read until the command starts. Includes drain-gate and session-lock waits (the work clock starts once the session lock is held). |
| `server_ms` | Time from the command start until the request is finished. Today the clock stops after the reply is sent, so `server_ms` also contains `send_ms`; subtract `send_ms` for the work time alone. |
| `op` | Command words only, for example `session open` or `mutate`; a leading `--version` probe is recorded as `--version`. Never arguments. |
| `session` | One-way label: `s_` plus 8 hex digits of the session id. The engine has no session names, and the real `mn_` id is never written. |
| `bytes_in` | Bytes received in the request. |
| `bytes_out` | Bytes sent in the reply. |
| `lines_in` | Lines on stdin for the request. |
| `lines_out` | Lines on stdout for the reply. |
| `nodes_touched` | Rows touched by the request (MN-REQ-06.21): on the write path each store upsert, each successful delete, each row of a snapshot bulk load and each row written by a save; on the read path each record in a `pin_map`, `find`, `read list`, `query walk`, `typed-walk` or `query follow` reply (records, not bytes). The value is the larger of writes and reads, so a record written and then shown is not counted twice. `null` when the command has no counting hook or failed before one ran; never a guessed zero. Counted with a per-request integer, never parsed from stdin or stdout. |
| `outcome` | `ok`, an `@ERR` code (`usage` for an unknown option or command, `internal` for a crash), `error`, `peer_gone`, `response_too_large` or `incomplete_frame`. |
| `conn_id` | Per-connection counter. |
| `seq` | Request number on that connection: `1` for a one-request connection, then `2`, `3`, ... for frames on a kept-alive connection (`keep_alive` in the request). |
| `recv_ms` | Time spent reading the request frame: from the start of the 4-byte length header read until the body is fully read. On a kept-alive connection the clock starts when the next frame's first bytes are available, so idle time between frames is not counted. On a fresh connection it starts when the handler starts reading, so a client that connects and waits before writing also shows here. `null` when no full frame was read (for example `frame_too_large` or `incomplete_frame`). |
| `send_ms` | Time spent in the reply `sendall`, summed if the handler sent more than one envelope. `sendall` returns once the kernel has accepted the bytes, not when the client has read them: for a reply larger than the socket send buffer this approximates the transfer time to a slow reader; for a small reply it is about `0`. `null` when no reply was sent. |

## Notes

- A line is written after the reply is sent.
- Sink errors are swallowed. One warning is logged.
- Bare connects, such as probes, are not logged.
- No payload text, tokens or ids are written.
- The log applies to TCP `serve` and to `serve --ipc`, which use the same handler.
- `memnet-mcp` over HTTP reaches the engine through this `serve` when it uses TCP, so those requests are logged. In-process MCP mode does not go through `serve` and is not logged.

## Sample line

```json
{"received_ms":1793000000123,"finished_ms":1793000031456,"queue_wait_ms":1204.0,"server_ms":30120.0,"op":"mutate","session":"s_3f9a1c2e","bytes_in":18342,"bytes_out":211,"lines_in":96,"lines_out":3,"nodes_touched":null,"outcome":"ok","conn_id":57,"seq":1,"recv_ms":412.3,"send_ms":0.0}
```

## Finding overlaps

Requests that waited more than a second in the queue:

```sh
jq -c 'select(.queue_wait_ms>1000)' request.jsonl
```

## Splitting network from engine

`recv_ms` and `send_ms` are wire time; `queue_wait_ms` and `server_ms - send_ms` are engine time. When a client sees a request take much longer than the sum of the four, the rest is outside the serve: connect, client-side encoding, or the network path before the first header byte arrived. Requests whose upload took longer than their work:

```sh
jq -c 'select(.recv_ms != null and .recv_ms > (.server_ms - (.send_ms // 0)))' request.jsonl
```
