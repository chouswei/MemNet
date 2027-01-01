# Live persist (MN-REQ-06.20, stage 1): operations

On by default on `memnet serve` (MN-REQ-20.1). **`MEMNET_PERSIST=off` turns it off**: no thread, no files, no signal handler, and a write reply then means "applied in RAM". The default in-process engine (no serve) has no persist worker.

Design: [`../design/incremental-persist.md`](../design/incremental-persist.md). With `full`, restart restore reads the live dir before the worker starts (MN-REQ-06.17 (13)): see [Restart](#restart) below and "Restart restore" in [safe-upgrade.md](safe-upgrade.md).

## Enable

Set on the `memnet serve` (TCP) process, then restart it:

```
MEMNET_PERSIST=full
# optional
MEMNET_PERSIST_DIR=/var/lib/memnet/live      # default <MEMNET_STATE_DIR>/live
MEMNET_PERSIST_INTERVAL_MS=1000              # scan tick
MEMNET_PERSIST_META_S=60                     # clock-only changes at most this often
MEMNET_PERSIST_FULL_MAX_ROWS=20000           # larger sessions are skipped (checkpoint covers them); a session opted in to the raised row cap (MN-REQ-14.5) is judged by its own cap instead, so it is never skipped
MEMNET_PERSIST_SAVE_GAP_FACTOR=99            # after a save, wait k x that save before the next (0 = every tick)
```

A value other than `off` or `full` (including `delta`), a non-positive number, or a negative or non-integer `MEMNET_PERSIST_SAVE_GAP_FACTOR`, stops the serve at start with `@ERR: config_conflict|...` and exit 2.

## Files

All under the live dir; dirs 0700, files 0600, every write tmp + fsync + rename + fsync(dir).

| File | What |
|---|---|
| `STATE.json` | `started`, `heartbeat` (the start of the last finished pass, or of the pass that last saved a session that is still dirty, whichever is older; written at most every 5 s), `complete` (after the last pass every registered session has a current MANIFEST and no failing save). |
| `<sid>/MANIFEST.json` | The commit point: `gen` and the base's file name, sha256, rows, edges, bytes, the session `product`, and `updated` (the capture time); or `"skipped":"oversize"`. |
| `<sid>/base.<G>.snap` | A normal snapshot, byte-identical to `session save` at the capture. Any build (0.20.8 included) can `session load` it. |
| `<sid>.stale.<UTC stamp>/` | A live dir older than the set restore used (persist was off for a while, or a rollback), or a dir found by the worker for a session that is not registered. Renamed, never deleted. |
| `<sid>.failed.<UTC stamp>/` | A live dir restart restore could not use (bad MANIFEST, sha mismatch, missing or unloadable base). That session came from its checkpoint or upgrade row, if any. Renamed, never deleted. |

`.stale` and `.failed` dirs are never cleaned up by the engine: they are evidence. They accumulate (one per affected session per restart at most); check them after a `restore_fallback|live` warning and remove them by hand (`rm -r <live>/*.stale.* <live>/*.failed.*`) once you no longer need them.

To recover one session by hand, `session load --file <live>/<sid>/base.<G>.snap --keep-id` the file the MANIFEST names. Never trust a base the MANIFEST does not name.

## Expire snapshots beside the live dir (issues #314, #318, #322)

The state dir can hold a second folder, `<MEMNET_STATE_DIR>/expire-snapshots`. It is not part of live persist: it is the snapshot dir that save-on-expire falls back to when `MEMNET_SAVE_ON_EXPIRE` is on and neither `MEMNET_EXPIRE_SNAPSHOT_DIR` nor `MEMNET_SNAPSHOT_DIR` is set. It works with persist `off` or `full`.

- **Expiry.** A session whose TTL ends is saved to `<sid>.snap` there and dropped from RAM. `session load --session <sid>` (or the next use, with `MEMNET_RELOAD_EXPIRED=1`) brings it back.
- **Session cap.** Any snapshot dir also turns on eviction at `MEMNET_MAX_SESSIONS`, and this default dir does too. When the cap is full, the next `session open` or `session load` saves the least-recently-touched saveable session there and drops it, instead of refusing `limit_exceeded` as such a serve did before #314. Turn save-on-expire off to keep the refusal.
- **Size (issue #322).** The folder holds one file per expired or evicted session id (a later save of the same id overwrites that file), each at most about the session byte budget (`MEMNET_MAX_SESSION_BYTES`). After each expire-save and evict-save the engine deletes the oldest `<sid>.snap` files, by modification time, until the folder holds at most `MEMNET_EXPIRE_SNAPSHOT_MAX_FILES` files and `MEMNET_EXPIRE_SNAPSHOT_MAX_BYTES` bytes. This fallback folder defaults to **100000 files and 10 GiB**; set either to `0` for no bound. Each prune warns `@WRN: expire_snap_pruned|<n> files <bytes> bytes`, with no session id or path. A deleted snapshot is gone: that session can no longer be loaded by id.
- **What is never deleted.** The file just written, a snapshot that a reload or `session load --session` is reading at that moment, and any entry that is not a regular file named `<sid>.snap` (another name, a symlink or a folder). So the folder can stay above its bound for a moment when nothing else may go.
- **Loads in other processes (issue #326).** A load holds a shared `flock` on the snapshot it reads, and the prune skips any file it cannot lock for itself. So a separate `memnet session load --session` is safe from a serve's prune, and the other way round. The lock is advisory and POSIX only: on Windows only a load in the same process is protected, and on a network filesystem it holds only where `flock` works across hosts.
- **A folder you set.** With `MEMNET_EXPIRE_SNAPSHOT_DIR` (or `MEMNET_SNAPSHOT_DIR`) set, nothing is deleted unless you set `MEMNET_EXPIRE_SNAPSHOT_MAX_FILES` or `MEMNET_EXPIRE_SNAPSHOT_MAX_BYTES`, so snapshots you already keep there are safe on upgrade. Set one of them to bound it the same way. The engine also removes a file on `session close` with `MEMNET_RELOAD_EXPIRED` on.

## Metrics (`session expire-status` on the serve; MCP `serve_status` key `persist`)

Printed only when the worker runs. Counts only, never a session id.

```
@STAT: persist|mode|full|sessions|<n with a base>|dirty|<n>|lag_ms_max|<ms>|oversize|<n>|unsafe|<n>
@STAT: persist_flush|count|<saves>|last_ms|<ms>|last_bytes|<b>|fail|<n>|last_fail|<code|->
@STAT: persist_health|failed_sessions|<n>|lag_alert|<n>|thread_restarts|<n>|complete|<0|1>|schema_drop|<n>
```

Watch `persist_health|failed_sessions` and `lag_alert` (sessions dirty for over 60 s). Serve log lines (stderr): `@WRN: persist_failed|<errno or code>|backoff_s=<s>`, `@WRN: persist_lag|<ms>`, `@WRN: persist_oversize|<rows>/<cap>`, `@WRN: persist_thread_restart|watchdog`, `@WRN: persist_schema_drop|<n>`.

On a failing disk (ENOSPC, EIO, EFBIG, ...) the previous files stay and the worker retries with backoff 1 s to 60 s. Free the space and the next try catches up. A write made meanwhile is not confirmed (below).

## Durable acknowledgement (MN-REQ-20.1)

With persist on, every committed write is acknowledged only once it is on disk. `--durable` (MCP `durable=true`) is still accepted and changes nothing, except that it refuses on a serve with persist off.

The serve appends the batch to the session's op log (below), releases the session lock, then saves the session's live base at once (tmp + fsync + rename + fsync(dir), then the MANIFEST) and replies only after that MANIFEST is committed. The save gap and the failure backoff do not apply to it. A base committed after a batch holds that batch, so after a `kill -9` or a power cut every durably confirmed write comes back on restart (see [Restart](#restart)).

- **Group commit.** Durable writes to one session that wait together share one save: a waiter whose write is already in a base saved since is confirmed without another save. Saves to all sessions run one at a time (the worker's pass lock), so a durable write may wait for a background pass or another session's save to finish.
- **Cost.** Each write reply pays one save of the whole session (about 80 ms for a 3.3k-row session on the dev box, see Save spacing; more on a slow disk) plus one op log entry.
- **Persist off.** `--durable` refuses `@ERR: durable_unavailable|persist_off` (exit 2) and nothing is written; a write without it is applied in RAM only. The default in-process `memnet-mcp` has no worker, so durable writes need a serve (TCP, or MCP over `tcp`).
- **Not confirmed.** `@ERR: durable_failed|<code>` and `ok=0 fail=1`, after the ack lines: the batch **is applied in RAM** but is not known to be on disk. Codes: `oversize` (the session is above `MEMNET_PERSIST_FULL_MAX_ROWS`; raise the cap or use `admin checkpoint`), an errno such as `ENOSPC`, `timeout` (no save slot within 30 s), `session_gone` (closed meanwhile), `lock_busy`, `unsafe_sid`. The worker keeps trying in the background as for any write. Do not resend a `CREATE` batch to retry, since it is already applied; send a `MERGE`, or any later durable write, which confirms everything before it.
- `--dry-run` and refused writes write nothing. Only `mutate` takes `--durable`; other writes are durable by default all the same.

## Revisions and the op log (MN-REQ-20.4)

With persist on, each session has an integer revision: `0` when its log starts, plus one for each committed write. Write replies carry `@STAT: rev|<n>` on stderr, and `session set-limits` prints `@STAT: rev|<n>|-`. Refused writes and dry runs do not advance it.

| File | What |
|---|---|
| `<MEMNET_STATE_DIR>/oplog/<sid>/base.snap` | Format-2 snapshot at revision 0. A session that predates the log gets its current state as the base. |
| `<MEMNET_STATE_DIR>/oplog/<sid>/base.json` | What revision 0 records: `ts`, `kind`, `writer`, `key`, `agent`, `reason`. |
| `<MEMNET_STATE_DIR>/oplog/<sid>/ops.jsonl` | One JSON line per revision, fsynced: `rev`, `ts`, `sha` (of the snapshot body at that revision), `ops` (line-range replacements of the previous revision's snapshot lines), and the metadata below. |

**Who and why (MN-REQ-21.3).** Each entry also has `kind` (`open`, `copy`, `load`, `mutate`, `add`, `prune`, `set-limits`, `acl-enable`, `acl-grant`, `acl-bind`, or `recover` for state the engine logs on its own), `writer` (`local`, `local:<caller>`, `engine`, or the gateway's principal), `key` (the credential id of an account writer), `agent`, `reason` and `changed` (`created`, `updated`, `deleted`, `revived`: `n:<id>` and `e:<id>` keys). `unlogged_before` marks the first entry after a failed append. The metadata is not covered by `sha`. Entries from 0.24.0 have none and read as `unknown`. `reason` is kept as long as the log: put no secrets or personal data in it.

**Reading it (MN-REQ-21.4, 21.11, 21.10).** `query history` lists the entries without `ops` (`--from-rev`, `--to-rev`, `--writer`, `--agent`, `--kind`, `--item`, `--limit`, `--offset`). `query changes --from-rev A [--to-rev B]` returns the net difference between two revisions. `read list --as-of N` lists rows at revision `N`. All three need persist on and `pin_map` permission. `--expect-rev N` on a write command commits only at revision `N`: else `rev_conflict|expected=N current=M`, `rev_unavailable` with persist off or no log, and `durable_failed|unsettled` after a failed append until one succeeds. `session load` takes it only with `--file --keep-id` into a live session.

Base plus entries `1..N` give the snapshot text at revision `N`. On restart the log is resumed, and replayed if it is ahead of the restored snapshot. A torn or bad tail is copied aside as `ops.jsonl.bad.<stamp>`. `session close` removes the log, and so does expiry unless a local expire snapshot is kept. The log is not compacted. Snapshot format stays 2.

The log also serves reads of the past. `--as-of <rev>` on `query pin-map`, `query walk` and `query gql-read` reads the session as it stood at that revision, in a detached view that leaves the live session alone (MN-REQ-20.3). A page cursor names its revision, so later pages survive writes, restart and restore (MN-REQ-20.5). `session close` and an expiry that drops the log end both.

## Save spacing

After a successful save, a session is not saved again until `MEMNET_PERSIST_SAVE_GAP_FACTOR` (k, default 99) times the duration of that save has passed (emit plus file steps, measured as a float, so a 0.4 ms save still waits 40 ms). A session that stays dirty therefore costs the worker at most about 1/(1+k) of its time (1% at 99) instead of one save per tick. The first save of a session is not delayed. `k=0` gives the old cadence (every tick). Failure backoff (1 s to 60 s) is separate and unchanged. SIGTERM / SIGINT drain and `flush_all` save every dirty session at once, inside the gap or not.

The trade is durability. A session that keeps changing waits up to k x its last save before its live base catches up: about 8 s for a 3.3k-row session that saves in 80 ms, about 6 to 15 minutes for a 119k-row session (raised caps) that saves in 3.5 to 9 s. A session that waits longer than 10 s counts in `persist_lag` and one waiting over 60 s raises `lag_alert`; with large sessions these are expected under this spacing, and the thresholds are not changed. A lower k shortens the wait and raises the worker's share of the GIL.

## Stop

With `full`, SIGTERM or SIGINT drains: new requests get `serve_draining|retry_after_s=<MEMNET_UPGRADE_RETRY_AFTER_S>` (clients pause, MN-REQ-06.19), in-flight requests get up to `MEMNET_UPGRADE_DRAIN_WAIT_S` (default 20 s), then every dirty session is saved, `STATE.json` is written, and the process exits 0. A second signal exits at once (status 128 + signal).

**systemd**: set `TimeoutStopSec` to at least `MEMNET_UPGRADE_DRAIN_WAIT_S` + the save time of the largest persisted session + 10 s (for the defaults, 20 s + about 1 s + 10 s: `TimeoutStopSec=35`). Otherwise systemd's SIGKILL cuts the final flush; the previous base files stay valid, and writes since each session's last save (up to `INTERVAL_MS` plus k x its last save, see Save spacing) are lost.

With `off`, SIGTERM kills the process as before.

## Cost

The session lock is held only to copy the session (about 3 ms at 3.5k rows and 25 ms at 35k on the dev box). The save itself runs off the lock but in the same process, so it competes for the Python GIL with requests: while a large session is being saved, other requests run slower (measured numbers in the design note). Save spacing (above) bounds that share to about 1/(1+k) per continuously dirty session. Keep `MEMNET_PERSIST_FULL_MAX_ROWS` near the default, or raise `MEMNET_PERSIST_INTERVAL_MS` if many sessions churn.

## Restart

With `full`, start-up restore reads the live dir first:

- **Live authoritative** (`STATE.json` has `complete: true` and a heartbeat at or after the newest valid checkpoint or upgrade set): every session with a valid live dir is restored from it, with its id, ACL, limits, clocks and product. A session with no live dir is not restored (it was closed or expired after the last set), so closed sessions stay closed. Oversize sessions come from their set row.
- **Otherwise** (persist was off for a while, a rollback, or a crash before the first complete pass): the newest valid set is restored as with `off`, then each session whose live dir is at least as new as that set is taken from live instead; older live dirs are renamed `.stale`.
- A live dir that fails (bad MANIFEST, checksum, missing or unloadable base) is renamed `.failed` and that session falls back to its set row, with `@WARN: restore_fallback|live|<code>` (no session id).
- Start-up prints `@STAT: restore_source|live|<heartbeat>` (or the set's line) and `@STAT: restore_live|ok|<n>|fallback|<m>|stale|<k>`. Sessions restored from their own base are not rewritten by the worker.

After `kill -9` the restart state is the last persisted base of each session: writes since each session's last save may be lost (up to `MEMNET_PERSIST_INTERVAL_MS` plus k x its last save, see Save spacing), and clock-only changes (a TTL slide on a read) from the last `MEMNET_PERSIST_META_S`. A write confirmed by `mutate --durable` is never among them (see [Durable acknowledgement](#durable-acknowledgement-issue-314)).

## Roll back

Run `admin checkpoint` **before** stopping the new build, then set `MEMNET_PERSIST=off` or start the older build. The checkpoint is a normal set and holds the latest state; 0.20.8 and other older builds never look in `R/live/` and restore from it. The live dir stays on disk untouched. When you roll forward again with `full`, the live dirs are older than any checkpoint the old build wrote, so restore uses the checkpoint and renames them `.stale`.
