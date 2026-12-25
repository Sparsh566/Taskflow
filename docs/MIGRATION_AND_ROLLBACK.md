# TaskFlow — Database Migration & Rollback Guide (Phase 3.1)

## 1. Pre-Migration Backup

Before running any migration against staging or production Supabase PostgreSQL:
1. Open **Supabase → Database → Backups** and verify a recent snapshot exists (or create a manual backup).
2. Optional local dump:
   ```bash
   pg_dump "$DATABASE_URL" --format=custom --file=taskflow_backup_$(date +%Y%m%d).dump
   ```

## 2. Run Migrations Against Supabase

Ensure `DATABASE_URL` in your shell uses `postgresql+psycopg2://` and `?sslmode=require` (with any special characters in the password percent-encoded):

```powershell
cd backend
$env:DATABASE_URL="postgresql+psycopg2://postgres.<ref>:<ENCODED_PW>@aws-0-us-west-2.pooler.supabase.com:6543/postgres?sslmode=require"
alembic upgrade head
```

## 3. Apply Supabase RLS Policies (Defense-in-Depth)

After `alembic upgrade head` succeeds:
1. Open **Supabase → SQL Editor**.
2. Paste and run `backend/migrations/supabase_rls_policies.sql`.
3. Remember: backend connections using `postgres` or `SUPABASE_SERVICE_ROLE_KEY` **bypass RLS**. FastAPI backend authorization checks remain mandatory.

## 4. Verification

```powershell
alembic current
```
Expected output: `0001_initial_multitenant (head)`

## 5. Rollback Procedure

To reverse the initial migration on a **development/staging** database:
```powershell
alembic downgrade base
```
> **Warning:** `downgrade base` drops all tables. Never run on production without a verified backup and explicit approval.
