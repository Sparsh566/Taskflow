# TaskFlow — Supabase Manual Setup Guide

This document lists the manual configuration steps you need to complete in your Supabase project before deploying TaskFlow to staging or production. **Never commit real keys to Git.**

---

## 1. Create Separate Projects per Environment

Create separate Supabase projects for:
- `taskflow-dev` (optional local cloud DB)
- `taskflow-staging`
- `taskflow-prod`

(Keep `demo` completely isolated from customer data.)

---

## 2. Database Connection (PostgreSQL)

1. Open **Project Settings → Database → Connection string**.
2. Copy the **Transaction pooler** (port `6543`) or **Session pooler** URI for Render (`DATABASE_URL`).
3. Ensure SSL is enforced (`?sslmode=require`).
4. Run migrations from your terminal/CI (do not rely on startup `create_all`):
   ```bash
   cd backend
   alembic upgrade head
   ```

---

## 3. Supabase Auth Configuration

1. Open **Authentication → Providers**:
   - Enable **Email** (turn ON "Confirm email" and password recovery).
   - Enable **Google** OAuth:
     - Configure Authorized Redirect URLs in Google Cloud Console:
       `https://<your-project-ref>.supabase.co/auth/v1/callback`
     - Add your frontend production URL under **Authentication → URL Configuration → Redirect URLs**.
2. Enable **MFA (TOTP)** for administrator accounts.
3. Copy **Project URL** (`SUPABASE_URL`) and **Anon Key** (`VITE_SUPABASE_ANON_KEY` for frontend only). JWT verification automatically uses Supabase's public JWKS endpoint (`<SUPABASE_URL>/auth/v1/.well-known/jwks.json`) for ECC (P-256 / `ES256`) and handles key rotation with no secret to copy. *(Optional legacy fallback: `SUPABASE_JWT_SECRET`.)*
4. **Never** put `SUPABASE_SERVICE_ROLE_KEY` in any frontend env var (`VITE_*`).

---

## 4. Private Evidence Storage Bucket

1. Open **Storage → New bucket**.
2. Name: `taskflow-evidence`.
3. **Public bucket:** **OFF** (must be private).
4. Configure allowed MIME types (PDF, DOCX, XLSX, CSV, PNG, JPG, WEBP) and max file size limit (e.g. `25 MB`).
5. Access files exclusively via backend-generated short-lived signed URLs scoped to `<organization_id>/<task_id>/<evidence_id>/...`.

---

## 5. Row Level Security (RLS)

1. Enable RLS on all tenant-owned tables once Alembic migrations are applied.
2. Remember: connections using the `postgres` superuser or `SUPABASE_SERVICE_ROLE_KEY` **bypass RLS**. FastAPI backend authorization checks remain the primary enforcement boundary.

---

## 6. Environment Variables Summary

### Backend (Render)
- `ENVIRONMENT=production` (or `staging`, `demo`, `development`)
- `SECRET_KEY=<64-byte random hex>`
- `DATABASE_URL=<supabase postgresql://...>`
- `BACKEND_CORS_ORIGINS=["https://your-vercel-app.vercel.app"]`
- `ENABLE_DEMO_PERSONA_SWITCH=false`
- `SUPABASE_URL=https://<ref>.supabase.co`
- `SUPABASE_SERVICE_ROLE_KEY=<backend-only service role key>`
- `SUPABASE_JWT_SECRET=<jwt secret>`
- `SUPABASE_STORAGE_BUCKET=taskflow-evidence`
- `GITHUB_WEBHOOK_SECRET=<random secret>`

### Frontend (Vercel)
- `VITE_API_URL=https://<your-render-service>.onrender.com`
- `VITE_SUPABASE_URL=https://<ref>.supabase.co`
- `VITE_SUPABASE_ANON_KEY=<public anon key>`
- `VITE_DEMO_MODE=false`

---

## 7. Create Your First Production Admin Account (With MFA)

The legacy hidden-URL vault (`/vault-gateway-k7v/auth`) is **disabled (`404`) in staging/production**. Production admins authenticate exclusively through **Supabase Auth + MFA (`aal2`)**:

1. Create your admin account in **Supabase → Authentication → Users → Add user** (use a brand-new strong password). Copy the user's **UUID** (`SUPABASE_AUTH_ID`).
2. Enroll **MFA (TOTP)** on that account so Supabase issues `aal2` tokens.
3. Link the account in TaskFlow's `users` table (either run `backend/scripts/bootstrap_admin.py` with `ADMIN_EMAIL` and `SUPABASE_AUTH_ID`, or insert/update the row in Supabase **SQL Editor** with `role = 'ADMIN'` and `supabase_auth_id = '<UUID>'`).
