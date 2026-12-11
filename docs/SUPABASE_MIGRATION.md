# Migrating the database to Supabase

Render's free Postgres tier is suspended 2026-12-12. This moves PolicyLens's
database to Supabase. Render itself (the web services) is unaffected — only
`policylens-db` is being replaced.

Production row counts at the time of planning this (2026-12-11), for
reference when checking the restore:

| table | rows |
|---|---|
| policy_clause_embedding | 1,052 |
| policy_coverage_item | 320 |
| policy_field | 27 |
| treatment_category | 18 |
| chat_message | 16 |
| otp_challenge | 13 |
| claim_simulation | 8 |
| policy_document | 4 |
| chat_session | 3 |
| users | 1 |
| policy_comparison | 0 |
| alembic_version | 1 |

**Do not touch anything on Render until step 7 (end-to-end check) passes on Supabase.**

## 1. Create the Supabase project

Via the Supabase dashboard (not scriptable from here): new project, same
region as the Render web service if possible (lower latency). Enable the
`vector` extension: Database → Extensions → `vector`. Alembic's first
migration also runs `CREATE EXTENSION IF NOT EXISTS vector`, so this is a
convenience, not a strict requirement.

## 2. Get both connection strings

Supabase gives you two, under Project Settings → Database:

- **Direct connection** (port 5432) — session-level, for Alembic DDL.
- **Pooler / Transaction mode** (port 6543, pgbouncer) — for the running app.
  Render's network is IPv4-only; Supabase's direct connection is IPv6, so the
  deployed app *must* use the pooler, not the direct URL.

Both need `sslmode=require` appended (Supabase enforces TLS). Example:

```
postgresql://postgres.xxxx:PASSWORD@aws-0-region.pooler.supabase.com:6543/postgres?sslmode=require
postgresql://postgres.xxxx:PASSWORD@db.xxxx.supabase.co:5432/postgres?sslmode=require
```

**Never commit these.** Keep them only in your local shell/`.env` and in
Render's env var UI.

## 3. Run migrations against Supabase (creates the schema)

The app now reads an optional `DIRECT_DATABASE_URL` (see
`backend/app/core/config.py` and `backend/alembic/env.py`) — when set,
Alembic uses it instead of `DATABASE_URL`, so migrations run over the direct
connection while the app keeps using the pooler.

```bash
cd backend
export DIRECT_DATABASE_URL="<direct connection string>?sslmode=require"
alembic upgrade head
unset DIRECT_DATABASE_URL
```

## 4. Move the data (only if step 3's empty tables aren't good enough)

Given the row counts above, a real restore is worth it — this isn't a
seed-only database. From a machine with network access to both databases:

```bash
pg_dump "postgresql://<render-user>:<render-pass>@<render-host>/<render-db>" \
  --data-only --no-owner --no-privileges \
  --exclude-table=alembic_version \
  -f policylens_data.sql

psql "<direct connection string>?sslmode=require" -f policylens_data.sql
```

`alembic_version` is excluded because step 3 already created it (and
stamped it at `head`) via the actual migrations — restoring Render's row
would just be redundant, not more correct. `otp_challenge` rows will mostly
be expired by the time you do this; that's fine, nothing reads them past
expiry.

Verify row counts afterward: rerun the same row-count query from the
investigation phase against the Supabase direct URL and diff it against the
table above (`policy_comparison` and `alembic_version` aside).

## 5. Point Render's app at Supabase

In Render's dashboard, on `policylens-api`: set `DATABASE_URL` to the
**pooler** connection string (with `?sslmode=require`). Leave
`DIRECT_DATABASE_URL` unset on the deployed app — only Alembic needs it, and
running migrations is a one-off step you do locally (step 3), not something
the running web service does on every boot.

This is the one step that touches Render, and it's reversible: Render keeps
the env var's previous value in its history, and `policylens-db` itself is
untouched until you explicitly delete it later.

## 6. Redeploy

Trigger a deploy (or it picks up the env var change automatically, depending
on Render's settings) and watch the logs for a clean startup.

## 7. End-to-end check

Repeat the same check from this session's earlier production smoke test:
sign in (OTP), upload a policy document, run the explain/chat flow, confirm
a cited answer comes back. `backend/scripts/smoke_test.py` already does
this against a base URL — point it at the production API:

```bash
python backend/scripts/smoke_test.py --base-url https://policylens-api-anqb.onrender.com
```

## 8. Rollback

If step 7 fails: in Render, set `DATABASE_URL` back to the Render Postgres
connection string (Render still has it, since `policylens-db` hasn't been
touched) and redeploy. Nothing on Render was changed before this point, so
rollback is just reverting one env var.

## 9. Decommission Render's database (later, separate step)

Only after Supabase has been running cleanly for a while — don't bundle this
with the migration itself. Delete `policylens-db` in Render and remove it
from `render.yaml`'s `databases:` section.
