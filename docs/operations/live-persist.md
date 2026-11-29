# Live persist (MN-REQ-06.20, stage 1): operations

Opt-in. **Default `MEMNET_PERSIST=off` changes nothing**: no thread, no files, no signal handler, the same `serve_status` output. Nothing here is applied to a live service; switching it on is the owner's call.

Design: [`../design/incremental-persist.md`](../design/incremental-persist.md). With `full`, restart restore reads the live dir before the worker starts (MN-REQ-06.17 (13)): see [Restart](#restart) below and "Restart restore" in [safe-upgrade.md](safe-upgrade.md).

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
| `STATE.json` | `started`, `heartbeat` (the start of the last finished pass, written at most every 5 s), `complete` (after the last pass every registered session has a current MANIFEST and no failing save). |
| `<sid>/MANIFEST.json` | The commit point: `gen` and the base's file name, sha256, rows, edges, bytes, the session `product`, and `updated` (the capture time); or `"skipped":"oversize"`. |
| `<sid>/base.<G>.snap` | A normal snapshot, byte-identical to `session save` at the capture. Any build (0.20.8 included) can `session load` it. |
| `<sid>.stale.<UTC stamp>/` | A live dir older than the set restore used (persist was off for a while, or a rollback), or a dir found by the worker for a session that is not registered. Renamed, never deleted. |
| `<sid>.failed.<UTC stamp>/` | A live dir restart restore could not use (bad MANIFEST, sha mismatch, missing or unloadable base). That session came from its checkpoint or upgrade row, if any. Renamed, never deleted. |

`.stale` and `.failed` dirs are never cleaned up by the engine: they are evidence. They accumulate (one per affected session per restart at most); check them after a `restore_fallback|live` warning and remove them by hand (`rm -r <live>/*.stale.* <live>/*.failed.*`) once you no longer need them.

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

## Restart

With `full`, start-up restore reads the live dir first:

- **Live authoritative** (`STATE.json` has `complete: true` and a heartbeat at or after the newest valid checkpoint or upgrade set): every session with a valid live dir is restored from it, with its id, ACL, limits, clocks and product. A session with no live dir is not restored (it was closed or expired after the last set), so closed sessions stay closed. Oversize sessions come from their set row.
- **Otherwise** (persist was off for a while, a rollback, or a crash before the first complete pass): the newest valid set is restored as with `off`, then each session whose live dir is at least as new as that set is taken from live instead; older live dirs are renamed `.stale`.
- A live dir that fails (bad MANIFEST, checksum, missing or unloadable base) is renamed `.failed` and that session falls back to its set row, with `@WARN: restore_fallback|live|<code>` (no session id).
- Start-up prints `@STAT: restore_source|live|<heartbeat>` (or the set's line) and `@STAT: restore_live|ok|<n>|fallback|<m>|stale|<k>`. Sessions restored from their own base are not rewritten by the worker.

After `kill -9` the restart state is the last persisted base of each session: writes from the last `MEMNET_PERSIST_INTERVAL_MS` plus save time may be lost, and clock-only changes (a TTL slide on a read) from the last `MEMNET_PERSIST_META_S`.

## Roll back

Run `admin checkpoint` **before** stopping the new build, then set `MEMNET_PERSIST=off` or start the older build. The checkpoint is a normal set and holds the latest state; 0.20.8 and other older builds never look in `R/live/` and restore from it. The live dir stays on disk untouched. When you roll forward again with `full`, the live dirs are older than any checkpoint the old build wrote, so restore uses the checkpoint and renames them `.stale`.
