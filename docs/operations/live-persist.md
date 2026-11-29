# Live persist (MN-REQ-06.20, stage 1): operations

Opt-in. **Default `MEMNET_PERSIST=off` changes nothing**: no thread, no files, no signal handler, the same `serve_status` output. Nothing here is applied to a live service; switching it on is the owner's call.

Design: [`../design/incremental-persist.md`](../design/incremental-persist.md). Restart restore from the live dir is **not** built yet (PR 4): today a restart still restores from the newest checkpoint or upgrade set (MN-REQ-06.17), and the live dir is only written.

## Enable

Set on the `memnet serve` (TCP or `--ipc`) process, then restart it:

```
MEMNET_PERSIST=full
# optional
MEMNET_PERSIST_DIR=/var/lib/memnet/live      # default <MEMNET_STATE_DIR>/live
MEMNET_PERSIST_INTERVAL_MS=1000              # scan tick
MEMNET_PERSIST_META_S=60                     # clock-only changes at most this often
MEMNET_PERSIST_FULL_MAX_ROWS=20000           # larger sessions are skipped (checkpoint covers them)
```

A value other than `off` or `full` (including `delta`), or a non-positive number, stops the serve at start with `@ERR: config_conflict|...` and exit 2.

## Files

All under the live dir; dirs 0700, files 0600, every write tmp + fsync + rename + fsync(dir).

| File | What |
|---|---|
| `STATE.json` | `started`, `heartbeat` (at most every 5 s), `complete` (every registered session has a current MANIFEST). |
| `<sid>/MANIFEST.json` | The commit point: `gen` and the base's file name, sha256, rows, edges, bytes; or `"skipped":"oversize"`. |
| `<sid>/base.<G>.snap` | A normal snapshot, byte-identical to `session save` at the capture. Any build (0.20.8 included) can `session load` it. |
| `<sid>.stale.<UTC stamp>/` | A dir found at start for a session that is not registered (for example after a crash, because restore does not read live yet). Renamed, never deleted; remove it by hand once you no longer need it. |

To recover one session by hand, `session load --file <live>/<sid>/base.<G>.snap --keep-id` the file the MANIFEST names. Never trust a base the MANIFEST does not name.

## Metrics (`session expire-status` on the serve; MCP `serve_status` key `persist`)

Printed only when the worker runs. Counts only, never a session id.

```
@STAT: persist|mode|full|sessions|<n with a base>|dirty|<n>|lag_ms_max|<ms>|oversize|<n>|unsafe|<n>
@STAT: persist_flush|count|<saves>|last_ms|<ms>|last_bytes|<b>|fail|<n>|last_fail|<code|->
@STAT: persist_health|failed_sessions|<n>|lag_alert|<n>|thread_restarts|<n>|complete|<0|1>|schema_drop|<n>
```

Watch `persist_health|failed_sessions` and `lag_alert` (sessions dirty for over 60 s). Serve log lines (stderr): `@WRN: persist_failed|<errno or code>|backoff_s=<s>`, `@WRN: persist_lag|<ms>`, `@WRN: persist_oversize|<rows>/<cap>`, `@WRN: persist_thread_restart|watchdog`, `@WRN: persist_schema_drop|<n>`.

A failing disk (ENOSPC, EIO, EFBIG, ...) never refuses a write: RAM stays authoritative, the previous files stay, and the worker retries with backoff 1 s to 60 s. Free the space and the next try catches up.

## Stop

With `full`, SIGTERM or SIGINT drains: new requests get `serve_draining|retry_after_s=<MEMNET_UPGRADE_RETRY_AFTER_S>` (clients pause, MN-REQ-06.19), in-flight requests get up to `MEMNET_UPGRADE_DRAIN_WAIT_S` (default 20 s), then every dirty session is saved, `STATE.json` is written, and the process exits 0. A second signal exits at once (status 128 + signal).

**systemd**: set `TimeoutStopSec` to at least `MEMNET_UPGRADE_DRAIN_WAIT_S` + the save time of the largest persisted session + 10 s (for the defaults, 20 s + about 1 s + 10 s: `TimeoutStopSec=35`). Otherwise systemd's SIGKILL cuts the final flush; the previous base files stay valid, and the last up to `INTERVAL_MS` plus save time of writes are lost.

With `off`, SIGTERM kills the process as before.

## Cost

The session lock is held only to copy the session (about 3 ms at 3.5k rows and 25 ms at 35k on the dev box). The save itself runs off the lock but in the same process, so it competes for the Python GIL with requests: while a large session is being saved, other requests run slower (measured numbers in the design note). Keep `MEMNET_PERSIST_FULL_MAX_ROWS` near the default, or raise `MEMNET_PERSIST_INTERVAL_MS` if many sessions churn.

## Roll back

Set `MEMNET_PERSIST=off` (or run an older build) and restart. Run `admin checkpoint` before stopping if you need the latest state in the set that restore reads. The live dir is left on disk untouched; delete it by hand if you no longer want it.
