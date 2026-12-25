# PR: security(phase-3.0): harden auth, RBAC, secrets, CORS, webhooks & CI

> **Branch:** `security/001-phase3-security-foundation`  
> **Related Issues (staged in `docs/GITHUB_ISSUES.md`):** Closes TF-001, TF-002, TF-003, TF-004  
> **GitHub CLI Status:** Not authenticated — submit manually after `gh auth login`.

## Summary of Changes

Completes the initial **Phase 3.0 P0 Security Foundation** pass without rewriting existing application features:

1. **Removed hardcoded secrets & fail-fast config (`backend/app/core/config.py`, `.env.example`):**
   - Added explicit `ENVIRONMENT` (`development`, `demo`, `staging`, `production`).
   - Removed hardcoded defaults for `SECRET_KEY`, `INITIAL_ADMIN_PASSWORD`, `ADMIN_ACCESS_KEY`, `ADMIN_SECRET_ROUTE`, and `INITIAL_ADMIN_EMAIL`.
   - Enforced startup validation in `staging`/`production` (strong `SECRET_KEY` >= 32 chars, no wildcard CORS, no demo persona switching).
   - Added `backend/.env.example` and `frontend/.env.example` with placeholders only.
2. **Hardened authentication & demo isolation (`auth.py`, `admin.py`, `security.py`, `main.py`):**
   - Disabled `/auth/switch-persona` outside `ENVIRONMENT=demo` + `ENABLE_DEMO_PERSONA_SWITCH=true`.
   - Disabled legacy email-only `/auth/google` outside `demo` (`410 Gone`).
   - Removed static key/plaintext password bypass in `/vault-gateway-k7v/auth` (DB bcrypt hash only).
   - Removed hardcoded default user passwords (`emp123`, `taskflow2026`); enforced 12+ char minimum passwords when supplied.
   - Added Supabase JWT validation support (`SUPABASE_JWT_SECRET`) in `decode_access_token`.
   - Added auth rate limiting (`429`), request size limit (`413`), security headers, strict CORS allowlist, safe exception handler, and `/ready` endpoint.
   - Removed destructive startup admin overwrite and gated `/admin/sandbox/reset` to `demo`.
3. **Resource-level authorization & anti-self-approval (`deps.py`, `tasks.py`, `verification.py`, `workspaces.py`, `users.py`, `chat.py`, `github.py`):**
   - Enforced workspace membership/ownership on workspace read, member management, and deletion.
   - Prevented contributors from marking tasks `completed` or mutating acceptance criteria text on submit.
   - Prevented assigned managers from self-approving/self-completing their own tasks.
   - Prevented managers from provisioning `manager`/`admin` accounts.
   - Required JWT auth on `WS /api/v1/chat/ws/{user_id}` and filtered admin accounts from `GET /chat/conversations`.
   - Enforced HMAC SHA-256 signature + `X-GitHub-Delivery` check on `/github/webhook` and gated client-submitted commit sync to dev/demo.
4. **Expanded CI (`.github/workflows/ci.yml`):**
   - Runs full `pytest -v tests/`, `ruff check --select E,F app tests`, `npm run lint`, and `npm run build`.
5. **Documentation & Tests:**
   - Added `docs/TECHNICAL_AUDIT.md`, `docs/SECURITY_AUDIT.md`, `docs/ARCHITECTURE.md`, `docs/IMPLEMENTATION_ROADMAP.md`, `docs/IMPLEMENTATION_STATUS.md`, `docs/SUPABASE_SETUP.md`, `docs/GITHUB_ISSUES.md`.
   - Added `backend/tests/test_security_foundation.py` and updated `backend/tests/test_stealth_admin_security.py`.

## Before-and-After Behavior

- **Before:** Any unauthenticated caller could impersonate any non-admin user via `/auth/switch-persona` or `/auth/google`; any employee could mark any task `completed` or delete any workspace; WebSocket DMs had no auth; secrets had hardcoded defaults; CORS allowed `*` with credentials.
- **After:** All demo/legacy flows return `404`/`410` outside isolated demo mode; protected endpoints enforce role + ownership/membership checks; self-approval is blocked; WS requires matching JWT; CORS and config fail closed in production.

## Testing Results

- `python -m py_compile ...`: **Verified** (see final response for exact result).
- `npm --prefix frontend run build`: **PASS** (baseline, unchanged frontend code).
- `npm --prefix frontend run lint`: **PASS** (0 errors, 129 pre-existing warnings).
- `backend\venv\Scripts\pytest.exe`: **BLOCKED locally** — Windows Application Control policy blocked SQLAlchemy Cython DLLs (`_processors_cy`, `_row_cy`). Full pytest suite is configured to run in GitHub Actions on Ubuntu.

## Security Implications & Rollback

- **Credential rotation required:** Previously committed secrets/passwords must be rotated in Render, Supabase, and admin accounts.
- **Breaking changes:** `staging`/`production` deployments must now define `SECRET_KEY` (>= 32 chars) and explicit `BACKEND_CORS_ORIGINS`. Existing legacy `/auth/google` callers must migrate to Supabase Auth OAuth.
- **Rollback:** Revert the commit on the feature branch / restore previous Render env deployment.
