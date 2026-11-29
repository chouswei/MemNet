# Incremental live persist, stage 1 (design note, no code yet)

Status: **specified, not yet implemented.** SysML: MN-REQ-06.20 (new), amendments to MN-REQ-06.15, 06.16 and 06.17, part `PersistWorker` (deploy.sysml), planned module `PersistMod` (`memnet/persist.py`), state machine `SessionPersistState`, items `LivePersistManifest` and `LivePersistState`, and verifications MN-VER-06-S18 to S22 (all planned). Delivery: PR 1 added the copy-on-write view seam (`snapshot.capture_view` / `snapshot_text_from_view`, no behaviour change, nothing calls it yet), PR 3 the worker, PR 4 restart restore from the live dir. **Stage 2** (append-only delta log, compaction child, durable ack, lazy restore) is **planned and not approved**. Nothing in stage 1 depends on it.

## Why

Today a session lives only in RAM between persistence events (`session save`, expire save, evict save, `admin checkpoint`, `admin upgrade-prepare`). Each of those re-emits and re-verifies every row under the session lock. The production RPO is the hourly checkpoint cron, if it is deployed. Stage 1 adds a background worker that keeps a current full snapshot of each small session on disk, off the session lock, so the RPO becomes about one second, a graceful stop loses nothing acked, and a restart does not bring back closed sessions.

Stage 1 does **not** make load or save faster. It moves persistence off the request path; it does not shrink it.

## Config

Read once at serve start. An invalid value fails start with a `config_conflict`-style error, as `Caps()` does.

| Variable | Default | Meaning |
|---|---|---|
| `MEMNET_PERSIST` | `off` | `off` or `full`. Anything else (including `delta`) is refused at start. |
| `MEMNET_PERSIST_DIR` | `<R>/live` | `R` is `MEMNET_STATE_DIR`, else the default state dir. |
| `MEMNET_PERSIST_INTERVAL_MS` | `1000` | Scan tick. |
| `MEMNET_PERSIST_META_S` | `60` | Meta-only changes (`modified_at`, `expires_at`, `ttl`) are persisted at most this often. |
| `MEMNET_PERSIST_FULL_MAX_ROWS` | `20000` | Larger sessions are not persisted (oversize; checkpoint still covers them). |

**Off is zero change**: no thread, no files, no SIGTERM handler, and restart restore ignores the live dir.

## Live dir

Engine-owned state, not a user file. Dirs are mode 0700 and files 0600. Every write is tmp, fsync, rename, fsync(dir).

```
<live>/STATE.json          {"state_format":1,"serve_version":..,"started":<UTC Z>,"heartbeat":<UTC Z>,"complete":bool}
<live>/<sid>/MANIFEST.json {"manifest_format":1,"session_id":sid,"serve_version":..,"gen":G,
                            "base":{"file":"base.<G>.snap","sha256":..,"rows":R,"edges":E,"bytes":B},"updated":<UTC Z>}
<live>/<sid>/base.<G>.snap byte-identical to write_snapshot of the session at capture time
```

- The base is a normal format 2 snapshot (`#@ACL:` included, no new `#` lines). An old build can `session load` it. MN-REQ-01.9 is unchanged.
- The sid dir name follows the `expire_snap_filename` safety rule. An unsafe sid is not persisted and is counted. Sids are never logged.
- An oversize session gets a MANIFEST with `"skipped":"oversize"` and no base, so restore falls back to the checkpoint or upgrade set row for that sid instead of dropping it. `@WRN persist_oversize` is written once per session in the serve log.

**Save order** (each step recoverable from what the previous one left): write `base.<G>.snap.tmp`, fsync, rename, fsync dir; write MANIFEST tmp, fsync, rename, fsync dir; delete older `base.*` and `*.tmp`. Recovery reads MANIFEST, and deletes files that it does not name.

## Worker

One daemon thread, `memnet-persist`, started after start-up restore, in serve and in the local IPC gateway, only when `full`. A one-shot CLI process never starts it.

- **Tick** every `INTERVAL_MS`; it also wakes on stop.
- **Dirty rule**: `store.change_count` or the header fingerprint (ACL line, LIM line, IDHW line, relations, tag_map lines, `has_writes`) differs from the last persisted values. A meta-only change counts only once `META_S` has passed since the last persist. A session that was never persisted is dirty.
- **Capture under the session lock only**: a non-blocking try-acquire of `entry.lock` (as `_expire_drop_if_overdue` does); after 5 consecutive misses, one blocking acquire with a 2 s timeout. Under the lock: a copy-on-write `FrozenSessionView` (PR 1) and the fingerprints. Then release.
- **Off the lock**: emit, the unchanged full verify guard, the budget check, and the file writes. The session lock is never held during emit, verify or IO. The cost moves to the GIL: about 0.45 s of shallow copies at 351k rows on the dev box [measured], about 1.1 s on the Pi [estimate], which is why stage 1 has a row cap.
- **Ack is unchanged**: a reply means "applied in RAM". RPO is about `INTERVAL_MS` plus the save time.
- **Removal**: when a session leaves the registry (close, expire drop, evict) the worker deletes `<live>/<sid>`, only if the sid is still absent at delete time. The worker never blocks a removal.
- **Failure**: an `OSError` (ENOSPC, EIO, ...) or `snapshot_unsaveable` keeps the previous files, removes tmp, marks the session `persist_failed=<code>` and backs off exponentially from 1 s to 60 s. RAM stays authoritative and writes keep being accepted. Lag is now minus the first dirty time: over 10 s counts `persist_lag` (warn); over 60 s adds an alert line in status (still accepting).
- **Watchdog**: if the thread dies it is restarted and counted.
- **STATE.json**: written at worker start with `complete=false`; heartbeat each tick, at most every 5 s; `complete=true` after the first pass in which every registered session (except oversize or unsafe ones) has a current MANIFEST.

Per-session states (SysML `SessionPersistState`): clean, dirty, capturing (lock held), saving (off lock), failed, oversize, removed.

## Graceful stop (only when full)

A SIGTERM/SIGINT handler in the serve main process. A helper thread puts the drain gate into quiesce (new requests get `serve_draining|retry_after_s`, the same envelope as upgrade), waits for in-flight requests up to `MEMNET_UPGRADE_DRAIN_WAIT_S`, then calls `flush_all` (meta forced), writes the STATE heartbeat, and calls `server.shutdown()`; exit 0. A second signal exits at once. Clients pause through it by the MN-REQ-06.19 retry. Ops: systemd `TimeoutStopSec` should be at least the drain wait plus 10 s.

## serve_status (admin only, no sids)

```
@STAT: persist|mode|<off|full>|sessions|<n persisted>|dirty|<n>|lag_ms_max|<ms>|oversize|<n>
@STAT: persist_flush|count|<n>|last_ms|<ms>|last_bytes|<b>|fail|<n>|last_fail|<code|->
@STAT: persist_health|failed_sessions|<n>|lag_alert|<n>|thread_restarts|<n>|complete|<0|1>
```

## Restart restore (PR 4; MN-REQ-06.17 (13))

Only when `full`; with `off` restore is exactly today's.

- **Live is authoritative** when `STATE.json` parses, `complete=true`, and its heartbeat is at or after the newest valid checkpoint or upgrade set timestamp (the MN-REQ-06.17 timestamp rule). Then every `<sid>/` with a valid MANIFEST (sha256 matches; loads via `load_snapshot_text` with `keep_id` and `preserve_clocks`) is restored. Sessions absent from live are **not** restored: they were closed or expired after the last set. This closes the accepted risk in MN-REQ-06.17 (12). A sid whose MANIFEST says skipped (oversize) is restored from its row in the newest valid set, if any.
- **Invalid live dir**: renamed `<sid>.failed.<UTC stamp>` (never deleted); that sid falls back to its row in the newest valid set if any; `@WARN: restore_fallback|live|<code>` (no sid).
- **Not authoritative**: today's set-level restore, then a per-session override. A live dir whose MANIFEST `updated` is at or after the chosen set timestamp replaces that sid's set row (or adds a live-only sid). Older live dirs are renamed `<sid>.stale.<stamp>`. This keeps a roll-forward after a rollback from preferring stale live data.
- Report: `@STAT: restore_source|live|<timestamp>` when live is authoritative, the existing line otherwise, plus `@STAT: restore_live|ok|n|fallback|m|stale|k`.
- Restored sessions are then persisted by the worker as usual.

## What does not change in stage 1

- **Checkpoint** (MN-REQ-06.15): unchanged. The worker does not replace or source it; oversize sessions rely on it.
- **Snapshot format**: `SNAPSHOT_FORMAT` stays 2; the ACL line is in every base (MN-REQ-06.16); explicit save is still one blob (MN-REQ-01.4).
- **Agent wire, MCP tools, replies**: unchanged. New output appears only in admin `serve_status` and the serve log.
- **Rollback**: older builds never look in `R/live/`. Run `admin checkpoint` before stopping the new build; the old build restores from it.

## Proof plan (stage 1)

| Verification | PR | Proof |
|---|---|---|
| MN-VER-06-S18 frozen view byte-exact | 1 | T1 differential byte-exact (random scripts; s1k/s10k/s100k load+save sha256 unchanged); I1 capture order |
| MN-VER-06-S19 crash recovery | 3 | T4 crash injection at every save step; T2 idempotent recovery; T6 corruption; T10 0.20.8 loads `base.<G>.snap` |
| MN-VER-06-S20 drain on stop | 3 | T9 SIGTERM under load: no acked write lost, exit 0, `serve_draining` for new requests |
| MN-VER-06-S21 failure keeps RAM | 3 | T7 small tmpfs ENOSPC; T8 concurrency (no deadlock; the worker never holds two session locks) |
| MN-VER-06-S22 restore from live | 4 | authoritative vs per-session override, `.failed` / `.stale` renames, closed sessions stay closed |

## Stage 2 (planned, not approved)

For sessions above the stage 1 row cap: an append-only, CRC-framed JSON-lines delta log of row puts and deletes addressed by a persistent key, captured in O(dirty rows) under the lock; an out-of-process compaction child that replays base plus deltas from files and writes the next base through the unchanged verify guard; checkpoint sourced from the worker; optional durable ack; lazy restore. None of it is modelled as a requirement yet. If live sessions all stay near the default caps, stage 1 may be enough.
