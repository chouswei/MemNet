# Incremental live persist, stage 1 (design note)

Status: **worker implemented (PR 3) and restart restore from the live dir implemented (PR 4); on by default since MN-REQ-20.1, with an op log and revisions (MN-REQ-20.4, see the operations page).** SysML: MN-REQ-06.20, amendments to MN-REQ-06.15, 06.16 and 06.17, part `PersistWorker` (deploy.sysml, `implemented=true`), module `PersistMod` (`parts/common/memnet/memnet/persist.py`, allocated as `persistWorkerToMod`), state machine `SessionPersistState`, items `LivePersistManifest` and `LivePersistState`, verifications MN-VER-06-S18 to S22 (implemented, with runtime tests). PR 1 added the copy-on-write view seam (`snapshot.capture_view` / `snapshot_text_from_view`); PR 3 the worker; PR 4 adds restart restore from the live dir. Of **stage 2**, the append-only op log and the durable acknowledgement are implemented (`parts/common/memnet/memnet/oplog.py`); the compaction child and lazy restore are **planned and not approved**. Nothing in stage 1 depends on it. Operations: [`../operations/live-persist.md`](../operations/live-persist.md).

## Why

Today a session lives only in RAM between persistence events (`session save`, expire save, evict save, `admin checkpoint`, `admin upgrade-prepare`). Each of those re-emits and re-verifies every row under the session lock. The production RPO is the hourly checkpoint cron, if it is deployed. Stage 1 adds a background worker that keeps a current full snapshot of each small session on disk, off the session lock, so the RPO becomes about one second, a graceful stop loses nothing acked, and a restart does not bring back closed sessions.

Stage 1 does **not** make load or save faster. It moves persistence off the request path; it does not shrink it.

## Config

Read once at serve start. An invalid value fails start with a `config_conflict`-style error, as `Caps()` does.

| Variable | Default | Meaning |
|---|---|---|
| `MEMNET_PERSIST` | `full` | `off` or `full`. Anything else (including `delta`) is refused at start. |
| `MEMNET_PERSIST_DIR` | `<R>/live` | `R` is `MEMNET_STATE_DIR`, else the default state dir. |
| `MEMNET_PERSIST_INTERVAL_MS` | `1000` | Scan tick. |
| `MEMNET_PERSIST_META_S` | `60` | Meta-only changes (`modified_at`, `expires_at`, `ttl`) are persisted at most this often. |
| `MEMNET_PERSIST_SAVE_GAP_FACTOR` | `99` | After a successful save, the session waits k x that save's duration before the next save (busy share about 1/(1+k)); `0` = every tick; drain ignores it. |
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

One daemon thread, `memnet-persist`, started after start-up restore, in serve, only when `full`. A one-shot CLI process never starts it.

- **Tick** every `INTERVAL_MS`; it also wakes on stop.
- **Dirty rule**: `store.change_count` or the header fingerprint (ACL line, LIM line, IDHW line, relations, tag_map lines, `has_writes`) differs from the last persisted values. A meta-only change counts only once `META_S` has passed since the last persist. A session that was never persisted is dirty.
- **Capture under the session lock only**: a non-blocking try-acquire of `entry.lock` (as `_expire_drop_if_overdue` does); after 5 consecutive misses, one blocking acquire with a 2 s timeout. Under the lock: a copy-on-write `FrozenSessionView` (PR 1) and the fingerprints. Then release.
- **Off the lock**: emit, the unchanged full verify guard, the budget check, and the file writes. The session lock is never held during emit, verify or IO. The cost moves to the GIL: about 0.45 s of shallow copies at 351k rows on the dev box [measured], about 1.1 s on the Pi [estimate], which is why stage 1 has a row cap.
- **Ack is unchanged**: a reply means "applied in RAM". RPO is about `INTERVAL_MS` plus the save time, plus up to k x the last save for a session that keeps changing (save spacing).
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

## As built (PR 3)

Code: `memnet/persist.py`. Hooks: `serve.run_serve` calls `persist.start_from_env()` right after `startup_restore_or_exit()` and `persist.install_stop_handler(server, worker)` before `serve_forever()`; `session expire-status` prints `persist.status_lines()`; MCP `serve_status` copies those lines into a `persist` key. With `off`, `start_from_env()` returns `None` after reading the env, and nothing else runs.

- **IO seam**: every file step goes through `PersistIO` (`base_write`, `base_fsync`, `base_rename`, `base_dirsync`, `manifest_*`, `state_*`, `cleanup`, `remove`, `set_aside`). Tests raise `OSError` or call `os._exit` at a named step.
- **Generations**: `G` is per session and never reused while a file of that number exists; the worker starts at one past the highest number it sees on disk. The MANIFEST is the commit point: `inspect_dir` trusts a dir only when the MANIFEST parses, names `base.<G>.snap` for its own `gen` and sid, and the file's sha256 matches. An untrusted dir is never read; the next save writes a fresh generation and its cleanup removes the rest.
- **Start-up** (`prepare`): stray files in the live root are removed; a trusted dir of a registered session loses the files its MANIFEST does not name; a dir of a session that is **not** registered is renamed `<sid>.stale.<UTC stamp>` when it holds a MANIFEST (never deleted; since PR 4 restart restore has already read the live dir by then, so such a dir is one restore did not use) and deleted otherwise. A second start is a no-op.
- **Removal** is detected by the worker: on each pass, a tracked sid that is absent from the registry loses its dir (the MANIFEST is deleted first, so a half-removed dir is never trusted); a session closed while its off-lock save ran is removed right after that save. No hook in close, expire or evict, so the worker can never block them. A re-load of the same sid (`--keep-id`) is a new entry and is persisted again.
- **Failures**: `OSError` and `MemNetError` (`snapshot_unsaveable`, `limit_exceeded`) from emit or IO keep the previous files, remove the tmp file and any base no MANIFEST names, and set `persist_failed=<errno name or code>` with backoff 1, 2, 4 ... 60 s. A failed directory fsync after the MANIFEST rename counts as a failed save (as in `atomic_file`). Any other exception for one session is `persist_internal` with the same backoff, so one session never stops the others; the watchdog restarts the loop if it dies.
- **Status extras**: the persist line ends with `|unsafe|<n>` and persist_health with `|schema_drop|<n>`. The lines appear only while the worker runs, so `off` output is unchanged.
- **Drain**: the signal handler only starts a helper thread (quiesce, `wait_idle`, `flush_all`, STATE, `server.shutdown()`); it never calls `shutdown()` itself. `flush_all` stops the loop first, so there is only ever one writer. A second signal is `os._exit(128 + signum)`.

**Lock order.** The worker holds at most one session lock at a time, taken by try-acquire (or one 2 s timed acquire after 5 misses), and only for `capture_view` plus the fingerprints. Under it the worker only reads the registry (`get_entry`, as `SessionStore.lock` already does). It never takes the cap lock or a second session lock. Its own locks (`_pass_lock`, `_stats_lock`) are leaves that request threads never hold together with a session lock (`status_lines` takes only `_stats_lock`). Request threads never wait for emit or IO: a mutate or `pin_map` on the session being saved proceeds while the worker emits (tested, and measured below). Close waits at most one capture; eviction skips a session whose lock is busy, as before.

### Measured (dev box, x86-64)

Lock hold per capture vs the save, fresh process per run, `taskset -c 0,1`, n=7, median (min-max):

| rows | lock held to capture | worker save pass | `pin_map` on the same session during the worker save | same, with the lock held for the whole save (checkpoint style) |
|---|---|---|---|---|
| 3,510 | 2.6 ms (2.4-3.3) | 63 ms | 0.9 ms | 52 ms |
| 35,100 | 26 ms (25-27) | 0.63 s | 1.2 ms | 0.60 s |
| 351,000 | 0.48 s (0.46-0.49) | 8.1 s | 1.2 ms | 7.1 s |

Latency of a small `pin_map` on session A while session B receives continuous 10-line mutates, fresh serve per configuration, `taskset -c 0,1`, 2 rounds x 5 batches x 300 requests (B is persisted on every 1 s tick because it is always dirty; the 35k-row case raises `MEMNET_PERSIST_FULL_MAX_ROWS`):

| B rows | persist | p50 | p99 (median of 10 batches) | p99 range | B mutate throughput |
|---|---|---|---|---|---|
| 3.5k | off | 1.98 ms | 4.1 ms | 3.4-15.4 | 5,622 batches |
| 3.5k | full | 2.00 ms | 21.6 ms | 3.6-33.3 | 5,364 (-5 %) |
| 35k | off | 2.03 ms | 3.8 ms | 3.4-4.9 | 5,365 |
| 35k | full | 2.05 ms | 29.1 ms | 3.6-45.7 | 4,375 (-18 %) |

**The GIL cost is real.** The save runs in the serve process and holds the GIL in pure-Python emit and verify for its whole duration (about 60 ms at 3.5k rows, about 0.6 s at 35k), handing it back every 5 ms switch interval. Requests that arrive during a save therefore wait for the GIL several times; the median does not move, but p99 rises by about 18 ms at 3.5k rows and 25 ms at 35k, and a writer on the saved session loses up to about 18 % throughput while it is saved every second. Under two cores with a concurrent writer the save itself also takes longer (0.36 s at 3.5k, 1.1 s at 35k, against 63 ms and 0.63 s alone). The session lock, which is what stage 1 promised to keep short, is held only for the copy. Mitigations, not built: raise `MEMNET_PERSIST_INTERVAL_MS` for busy large sessions; a minimum gap between saves of one session proportional to its last save time; or moving the emit out of process (stage 2 territory). Pi numbers: `pi_bench.sh` in the job dir (not run from here).

## Restart restore (PR 4; MN-REQ-06.17 (13))

Only when `full`; with `off` restore is exactly today's.

- **Live is authoritative** when `STATE.json` parses, `complete=true`, and its heartbeat is at or after the newest valid checkpoint or upgrade set timestamp (the MN-REQ-06.17 timestamp rule). Then every `<sid>/` with a valid MANIFEST (sha256 matches; loads via `load_snapshot_text` with `keep_id` and `preserve_clocks`) is restored. Sessions absent from live are **not** restored: they were closed or expired after the last set. This closes the accepted risk in MN-REQ-06.17 (12). A sid whose MANIFEST says skipped (oversize) is restored from its row in the newest valid set, if any.
- **Invalid live dir**: renamed `<sid>.failed.<UTC stamp>` (never deleted); that sid falls back to its row in the newest valid set if any; `@WARN: restore_fallback|live|<code>` (no sid).
- **Not authoritative**: today's set-level restore, then a per-session override. A live dir whose MANIFEST `updated` is at or after the chosen set timestamp replaces that sid's set row (or adds a live-only sid). Older live dirs are renamed `<sid>.stale.<stamp>`. This keeps a roll-forward after a rollback from preferring stale live data.
- Report: `@STAT: restore_source|live|<timestamp>` when live is authoritative, the existing line otherwise, plus `@STAT: restore_live|ok|n|fallback|m|stale|k`.
- Restored sessions are then persisted by the worker as usual.

Implementation (PR 4, `upgrade.py` `_restore_with_live`; MN-REQ-06.17 (14)):

- Runs inside `startup_restore_or_exit`, before `persist.start_from_env`, so the worker's start-up `prepare` sees the restored registry. The live candidate is used only when the live dir holds `STATE.json` or a sid dir; otherwise (and with `off` or an invalid persist config) the code path is the old one, and a golden run against the previous master gives byte-identical output and files.
- **Stamps.** The heartbeat names the *start* of the last finished pass (or, while a session is still dirty after that pass, for example waiting for its save gap, the older start of the pass that last saved it) and MANIFEST `updated` the capture time, both UTC with microseconds (the set stamps' format). So "heartbeat at or after the set" means every session dirty at that instant was captured after the set, and a whole-second stamp cannot sort before a set written later in the same second.
- **No set on disk**: the live dir is the source. **Sets present, none valid**: live only when complete; else exit 3 as before.
- **Product**: the MANIFEST now carries `product`; a PR 3 MANIFEST without it takes the set row's.
- **No needless rewrite**: restore notes `(entry, gen, sha256)` of each base it loaded; `prepare` adopts such a sid as current (fingerprints from the restored entry), so the first pass writes nothing for it. The restored session's `session save` equals the base byte for byte (MN-REQ-01.9), which the tests check.
- **Idempotent**: loads change no file; each rename is a single `os.rename` plus a dir fsync and never overwrites (the next free second is used; PR 3's set-aside used to delete the dir in that corner). A start that died after renaming `<sid>.failed.<stamp>` leaves no live dir for that sid; the next start treats a `.failed` dir stamped at or after the heartbeat second as "this sid failed" and still restores its set row (`persist_failed_dir`), instead of reading the sid as closed.
- Codes: `persist_manifest`, `persist_checksum`, `snapshot_not_found`, `persist_counts`, `persist_session_id`, `persist_load` or the loader's own (`bad_snapshot`, ...); `persist_oversize` for an oversize sid that no set holds (lost, said loudly).
- `.stale` and `.failed` dirs are never deleted by the engine; they accumulate and are removed by hand (live-persist.md).
- `complete` tracks the last pass: true only when every registered session (except oversize or unsafe) has a current MANIFEST and no failing save, false again as soon as one fails (for example `persist_failed=ENOSPC`). So a session whose saves fail never comes back from its older live base when a newer checkpoint exists: restore takes the set-level path with the per-session newer-wins override.

## What does not change in stage 1

- **Checkpoint** (MN-REQ-06.15): unchanged. The worker does not replace or source it; oversize sessions rely on it.
- **Snapshot format**: `SNAPSHOT_FORMAT` stays 2; the ACL line is in every base (MN-REQ-06.16); explicit save is still one blob (MN-REQ-01.4).
- **Agent wire, MCP tools, replies**: unchanged. New output appears only in admin `serve_status` and the serve log.
- **Rollback**: older builds never look in `R/live/`. Run `admin checkpoint` before stopping the new build; the old build restores from it.

## Proof plan (stage 1)

| Verification | PR | Proof |
|---|---|---|
| MN-VER-06-S18 frozen view byte-exact | 1 | T1 differential byte-exact (random scripts; s1k/s10k/s100k load+save sha256 unchanged); I1 capture order |
| MN-VER-06-S19 crash recovery | 3 | built: `tests/test_persist.py` (crash in a child process at every save step, torn base, garbage MANIFEST, sha mismatch, idempotent start-up); T10: the 0.20.8 wheel loads a live base and re-saves it byte-identically (PROXY-free corpus; 0.20.8 refuses PROXY rows in any 0.20.9 save) |
| MN-VER-06-S20 drain on stop | 3 | built: `tests/test_persist_drain.py` (real `memnet serve`: in-flight mutate finishes, new requests get `serve_draining`, final base equals `session save`, exit 0; second signal; off unchanged) |
| MN-VER-06-S21 failure keeps RAM | 3 | built: ENOSPC and EIO at every write step, backoff to 60 s, `snapshot_unsaveable`, real EFBIG under `RLIMIT_FSIZE` (no tmpfs without root), removal on close / expire / evict / close during a save; T8 3-minute soak on the box |
| MN-VER-06-S22 restore from live | 4 | authoritative vs per-session override, `.failed` / `.stale` renames, closed sessions stay closed |

## Stage 2 (planned, not approved)

For sessions above the stage 1 row cap: an append-only, CRC-framed JSON-lines delta log of row puts and deletes addressed by a persistent key, captured in O(dirty rows) under the lock; an out-of-process compaction child that replays base plus deltas from files and writes the next base through the unchanged verify guard; checkpoint sourced from the worker; optional durable ack; lazy restore. None of it is modelled as a requirement yet. If live sessions all stay near the default caps, stage 1 may be enough.
