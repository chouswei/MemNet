# Hourly checkpoint backup

A backup of snapshot files only sees sessions a product has already saved. Loaded sessions stay in RAM until something calls `session_save`, and not every product does. `memnet admin checkpoint` copies every loaded session to disk without draining the serve and without refusing new work (MN-REQ-06.15).

The command is admin-only. It is not an agent MCP tool. `MEMNET_ADMIN_TOKEN` is the serve credential (unset is `@ERR: admin_unconfigured`; a mismatch is `@ERR: admin_denied`). The caller presents that same string with `--token`. Do not log the token, and do not commit it.

Each loaded session is locked only while its graph is serialised. Other sessions keep serving. The copy uses the lossless snapshot path and is written atomically (temp file, fsync, rename) to:

```text
$MEMNET_STATE_DIR/checkpoint/<session>.snap
```

`checkpoint-manifest.json` in that directory records each saved session's row count, edge count, and checksum, plus the serve version, the snapshot format version, and a timestamp. The row shape matches the upgrade manifest. A session that cannot be saved is named on stderr (`snapshot_unsaveable` and the reason) and skipped. The command still writes the others. The exit code is non-zero when any session was skipped. Stdout is:

```text
@STAT: checkpoint|ok|<n>|skipped|<m>|bytes|<b>
```

A checkpoint does not slide TTL or expiry clocks, and it does not change session ids, ACL, or live state. It does not retire a manifest and it does not load a snapshot into the serve. Files for sessions that are no longer loaded are removed. A skipped session does not keep an older snap, so the directory matches the manifest.

A checkpoint is a restart restore candidate. Every start of `memnet serve` restores from the newest valid snapshot set, checkpoint included: whichever of this manifest and the upgrade-prepare manifest is newer and passes its checks. A newer set that fails its checks is skipped with `@WARN: restore_fallback|...`. See "Restart restore" in [safe-upgrade.md](safe-upgrade.md). A session closed after the last checkpoint comes back on restart until the next checkpoint, so checkpoint after closing sessions and before a planned restart. With `MEMNET_PERSIST=full` the live dir (`$MEMNET_STATE_DIR/live/`) is a third restore source and, when current, decides which sessions exist (closed sessions stay closed); oversize sessions and sessions whose live dir fails still come from this checkpoint. The live dir is engine state, not a backup: keep backing up `checkpoint/` (older builds restore only from it).

## Hourly: checkpoint, then restic to R2

Set the repository and the R2 credentials in the job environment. R2 speaks the S3 API. Do not write the key values into git or into this file.

```text
RESTIC_REPOSITORY=s3:https://<account>.r2.cloudflarestorage.com/<bucket>
AWS_ACCESS_KEY_ID
AWS_SECRET_ACCESS_KEY
MEMNET_STATE_DIR
MEMNET_ADMIN_TOKEN
```

```bash
memnet admin checkpoint \
  --token "$MEMNET_ADMIN_TOKEN" \
  --state-dir "$MEMNET_STATE_DIR"
restic backup "$MEMNET_STATE_DIR/checkpoint" "$MEMNET_STATE_DIR/oplog"
```

Leave `oplog` out of that command when the directory does not exist (persist off). The op log holds each session's revision history (MN-REQ-20.4); the manifest records the revision each checkpoint was taken at. Add `"$MEMNET_STATE_DIR/records"` when that directory exists (see "Records" below).

Run that once an hour. Restic the checkpoint, op log and records directories when the command exits 0 (`skipped|0`). A non-zero exit means a loaded session was skipped; leave the previous restic snapshot as the latest good copy and alert on the named session.

## Records (MN-REQ-21.1, 21.2)

A record keeps a session's history after the session is closed, expired or evicted. It lives in `$MEMNET_STATE_DIR/records/<sha256 of the record id>/`: `record.json` (owner, attached session, flags), the op log (`base.snap`, `base.json`, `ops.jsonl`) and `head.snap`, which is written when a session lets go of the record. **A detached record is in no checkpoint snapshot, so back up `records/` every time.**

`admin checkpoint` writes the `head.snap` of every attached record, and the manifest gains a `records` list (record id and revision) of every record that is not deleted. A record session's manifest row carries `record_rev` instead of `rev`, so 0.24.0 still verifies the set. A record that cannot be read or written is reported and counts as skipped.

`admin checkpoint-verify` replays the log of every record under `records/` next to the checkpoint directory, and fails when a listed record's log is missing or damaged. Keep the restored layout: `checkpoint/`, `oplog/` and `records/` side by side. A damaged record log is never set aside or re-seeded; commands on it are refused `record_corrupt`. Restore that record's directory from backup.

### Deleting a record

Only the operator can delete a record. There is no MCP tool, and the product gateway refuses `admin`.

```bash
memnet admin record-delete --record <id> --token "$MEMNET_ADMIN_TOKEN" [--detach] [--dry-run]
```

`--dry-run` prints what would go and changes nothing. A record with an attached session is refused `record_busy` unless `--detach` is given, which ends that session. The command removes the record's data and keeps `record.json` as a tombstone, so the id is refused `record_deleted` from then on. **It cannot be undone, and it does not reach copies made earlier**: checkpoints, backups, saved files and moved-aside state directories still hold the data until you remove or expire them. Restoring an old copy of `records/` brings the record back.

## Weekly: restore, then checkpoint-verify

Restore the latest restic snapshot onto a scratch directory (not the live state directory). Then check that copy with the throwaway loader:

```bash
restic restore latest --target "$RESTORE_DIR"
memnet admin checkpoint-verify \
  --token "$MEMNET_ADMIN_TOKEN" \
  "$RESTORE_DIR$MEMNET_STATE_DIR/checkpoint"
```

Stdout is `@STAT: checkpoint_verify|ok|<n>|failed|<m>`. The helper loads each snapshot into a throwaway in-process store and checks row counts, edge counts, and checksums against the manifest. A corrupt or missing file fails the check and leaves the files in place. It does not load those sessions into the live serve. A non-zero exit means the restored copy is not a good backup.
