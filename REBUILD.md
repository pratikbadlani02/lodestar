# Rebuilding Lodestar after the database is lost

Render's free Postgres expires after about 30 days and has no backups. Lodestar keeps its own encrypted copy of
its state on a branch of this GitHub repo and restores it by itself when it boots against an empty database.

## What is kept, and what is not

Kept (in `lodestar-state.enc` on the `state-backup` branch):

- users (name, email, role, active flag)
- strategies and their parameters (they come back as saved, so check they are still PAUSED before enabling)
- watchlists with their notes, target prices and tags; price alerts
- the subsector taxonomy as the admin edited it (added and removed names)
- AI company snapshots (so they are not regenerated)
- the newest 50 backtests (results only, not the trade lists)

Never stored: password hashes, API keys, tokens, `.env` values. Restored users get a random password nobody knows.

Lost on purpose or because it is rebuilt: orders, positions and account history (the broker is the source of truth),
cached prices and fundamentals (reloaded on demand), the kill-switch state (it starts off).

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
5. Check the strategies are PAUSED, the kill switch and `TRADING_ENABLED` are what you expect, then re-enable deliberately.

It restores only into an empty database (no users, watchlists, price alerts or AI snapshots), so a normal restart never
overwrites anything. Set `BACKUP_AUTORESTORE=false` to turn that off.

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
