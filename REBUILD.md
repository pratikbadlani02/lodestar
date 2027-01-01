# Rebuilding Lodestar after the database is lost

**Halt trading and strategies before rebuilding.** Keep the scheduler stopped during a manual restore.
Verify the current hosting plan's retention terms. The optional GitHub snapshot restores selected app settings,
not execution history. For a trading account, prefer a verified full PostgreSQL backup.

## Full database recovery

1. `bash scripts/backup_db.sh` dumps `DATABASE_URL_SYNC` to `BACKUP_DIR`. It publishes a private `.sql.gz` only after the dump and gzip integrity check succeed. The archive contains sensitive account data and password hashes. Compression is not encryption. Keep it encrypted off-host and out of Git.
2. Use an isolated **empty** target, never the running database. The SQL contains DROP statements. With `ARCHIVE` and `EMPTY_TARGET` explicitly set, run `gzip -t "$ARCHIVE"` and then `gzip -dc "$ARCHIVE" | psql -X --single-transaction -v ON_ERROR_STOP=1 -d "$EMPTY_TARGET" -f -` in a shell with `pipefail` enabled. Abort on any error. Check the Alembic revision and migrate to head before starting the API.
3. Check order IDs, unresolved dispatches, managed position links and audits against the source. Reconcile activity after the dump against the broker, including fills, cancellations, balances and holdings. Redis controls and simulation state are **not** in PostgreSQL. Verify both controls are off before reconnecting; full SQL recovery preserves saved strategy statuses and bypasses the selective restore halt.
4. Rehearse with `venv/bin/python -I scripts/check_order_persistence.py` using the [offline prerequisites](docs/webull-architecture.md#repeatable-offline-checks). The script uses only generated data. It does not verify your stored archive.

## Scheduled off-site backups

The [database backup workflow](.github/workflows/database-backup.yml) runs on the default
branch at 03:17 UTC daily or by manual dispatch. It is independent of the web service.
Schedules can be delayed or disabled; monitor job failures and the latest object age.

1. Create a private S3 bucket or Backblaze B2 bucket with versioning and a retention policy.
   Scope the upload identity to writing `lodestar/` only. Keep recovery read access separate.
2. Generate an `age` identity offline. Store redundant protected copies of the private key
   separately from GitHub and the bucket. Supply **only the public recipient** to the job.
3. Restrict the GitHub `database-backup` environment to the protected default branch. Set secrets
   `BACKUP_DATABASE_URL` (external TLS PostgreSQL URL for a dedicated dump reader with access to all
   needed tables and sequences), `BACKUP_ACCESS_KEY_ID` and `BACKUP_SECRET_ACCESS_KEY`. Set variables
   `BACKUP_AGE_RECIPIENT`, `BACKUP_BUCKET` (name only), `BACKUP_REGION` and, for B2, `BACKUP_S3_ENDPOINT`
   (the provider's HTTPS S3 endpoint). Leave the endpoint unset for AWS. Ensure runner access is allowed
   and `pg_dump` is at least as new as the server. Never disable TLS in the connection URL.
4. Set the **repository** variable `ENABLE_DATABASE_BACKUP=true` only when ready. Dispatch once and
   confirm a new `lodestar/lodestar-*.sql.gz.age` object. No unencrypted dump is uploaded as a CI artifact.
5. In a private recovery directory, set `umask 077` and decrypt a downloaded copy using
   `age -d -i "$AGE_IDENTITY_FILE" -o "$ARCHIVE" "$ENCRYPTED_ARCHIVE"` with a new `.sql.gz` output path.
   Follow the full database recovery steps above on a disposable target. Check freshness, row counts
   and controls. Remove the plaintext copy securely. Repeat after key or database changes.

## What is kept, and what is not

Kept (in `lodestar-state.enc` on the `state-backup` branch):

- users (name, email, role, active flag)
- strategies and parameters (newly imported active strategies become paused; disabled ones stay disabled; existing rows are skipped)
- watchlists with their notes, target prices and tags; price alerts
- the subsector taxonomy as the admin edited it (added and removed names)
- AI company snapshots (so they are not regenerated)
- the newest 50 backtests (results only, not the trade lists)

The selective snapshot excludes password hashes, API keys, tokens and `.env` values. Restored users get a random password nobody knows.

Not included: orders, position ownership, account history, audits, cached market data or Redis controls.
Do not infer a flat account from empty tables. Reconcile with the broker before re-enabling trading.

## Set up once (before you need it)

On Render, service `lodestar-api`, Environment:

| Variable | Value |
|---|---|
| `BACKUP_GITHUB_REPO` | `pratikbadlani02/lodestar` (already in `render.yaml`) |
| `BACKUP_GITHUB_TOKEN` | fine-grained token, this repo only, Contents read and write |
| `BACKUP_PASSPHRASE` | long random string. **Keep a copy outside Render.** The repo is public, so this is what protects the data, and without it a backup cannot be read |

Then, as admin, call `POST /api/admin/backup/run` and check `GET /api/admin/backup/status`
(`last_ok_at` set, `encrypted: true`, no `warning`). After that it runs about daily and uploads only when something changed.
The `state-backup` branch is created on the first upload. Render deploys only from `main`, so backups never trigger a deploy.

## Rebuilding

1. Create the new Postgres (Render dashboard) and point the service's `DATABASE_URL` at it. Keep `REDIS_URL`.
2. Make sure `BACKUP_GITHUB_REPO`, `BACKUP_GITHUB_TOKEN` and `BACKUP_PASSPHRASE` are still set (same passphrase as before).
3. Deploy or restart. The container runs `alembic upgrade head`; on boot the app sees an empty database and restores the
   latest backup before the scheduler starts. The log lines are `state_restore_start` and `state_restore_done`; if it could not
   restore, the reason is in `restore_error` on `GET /api/admin/backup/status`.
4. Sign in with the config admin (`ADMIN_USERNAME` / `ADMIN_PASSWORD`). Other users have no usable password: set one for each
   with `PATCH /api/users/{id}/password` (admin) or recreate the account.
5. Verify both controls are off. Reconcile working orders, holdings and all activity missing from the snapshot before re-enabling either control. Unlinked positions have no automated exit protection.

Configured automatic restore skips databases containing users, watchlists, price alerts, AI snapshots, strategies,
backtests, orders or positions. On an empty database it disables trading and strategies in Redis before downloading,
even if there is no snapshot. Failure to check the database or set the halt stops startup. A download failure leaves the halt in place.
`BACKUP_AUTORESTORE=false` disables this flow. Manual imports do not set the controls for you.

## If auto-restore did not run

From a machine with the repo, the right env vars and the new `DATABASE_URL`:

```bash
python scripts/restore_state.py --github          # latest backup from the branch
python scripts/restore_state.py --file backup.enc # or a downloaded file (.enc or plain JSON)
```

An admin can also download the current state as plain JSON from `GET /api/admin/backup/download` (no password hashes).

## Safety

- The scheduled backup refuses to upload an empty database, so a wiped DB cannot overwrite a good backup, and it refuses a copy
  with under half the previous row count. Only a manual `POST /api/admin/backup/run?force=true` skips those checks, so do not
  use `force` on a freshly created database before it has been restored.
- Paper-versus-live is not touched by a restore: live trading still needs both `ALPACA_BASE_URL` and `ALPACA_LIVE_CONFIRMED=true`.
- Rotate the token and passphrase if they are ever pasted somewhere they should not be.
