# TaskFlow — Security Audit

**Audit Date:** 2026-12-25  
**Classification:** Internal / Sensitive (secret values intentionally redacted)

> **Action Required — Credential Rotation:**  
> Multiple hardcoded credentials, static access keys, and default JWT secrets were committed to Git history (`backend/app/core/config.py`, `backend/app/seed.py`, `backend/app/api/v1/admin.py`, `backend/app/api/v1/users.py`). Removing defaults from source code **does not invalidate** previously exposed credentials. You must rotate every secret and password in all deployed environments (Render, Supabase, Google OAuth, admin accounts) immediately.

---

## 1. Vulnerability Summary

| ID | Severity | Category | Location | Status |
|---|---|---|---|---|
| SEC-01 | **Critical** | Unauthenticated account impersonation | `backend/app/api/v1/auth.py:86-105` | Open |
| SEC-02 | **Critical** | Fake Google login trusts client-provided email | `backend/app/api/v1/auth.py:46-84` | Open |
| SEC-03 | **Critical** | Hardcoded default JWT secret, admin password, and static vault key | `backend/app/core/config.py:8,33-36` | Open |
| SEC-04 | **Critical** | Static master key bypasses DB password verification | `backend/app/api/v1/admin.py:40-45` | Open |
| SEC-05 | **Critical** | Missing object-level authorization & self-approval bypass | `tasks.py`, `verification.py`, `workspaces.py` | Open |
| SEC-06 | **Critical** | Unauthenticated WebSocket message interception | `backend/app/api/v1/chat.py:210-220` | Open |
| SEC-07 | **High** | Wildcard CORS with `allow_credentials=True` | `backend/app/main.py:71-77` | Open |
| SEC-08 | **High** | Unverified GitHub webhook & untrusted commit ingestion | `backend/app/api/v1/github.py:47-139` | Open |
| SEC-09 | **High** | Hardcoded default passwords on user creation & seed | `users.py:55`, `admin.py:88`, `api_schemas.py:63`, `seed.py` | Open |
| SEC-10 | **High** | Missing multi-tenant isolation across all endpoints | All `backend/app/api/v1/*.py` | Open |
| SEC-11 | **High** | Destructive `sandbox/reset` exposed without environment guard | `backend/app/api/v1/admin.py:270-299` | Open |
| SEC-12 | **Medium** | Security through obscurity (hardcoded stealth route/email) | `config.py:35`, `admin.py:22`, `App.jsx:50`, `MasterVaultGate.jsx` | Open |
| SEC-13 | **Medium** | Privilege escalation in `POST /api/v1/users` (manager creates managers) | `backend/app/api/v1/users.py:36-80` | Open |
| SEC-14 | **Medium** | Public Supabase Storage URLs & silent mock fallback | `backend/app/services/storage_service.py` | Open |
| SEC-15 | **Medium** | No rate limiting, request size limits, security headers, or session revocation | Global (`main.py`, `security.py`) | Open |
| SEC-16 | **Low** | User enumeration via error messages & `GET /chat/conversations` exposes admin | `auth.py:93-96`, `chat.py:65-68` | Open |
| SEC-17 | **Low** | Startup forcefully overwrites admin account credentials | `backend/app/main.py:47-53` | Open |
| SEC-18 | **Low** | Unauthenticated client-side password fallbacks in frontend | `App.jsx:144-147`, `LoginPage.jsx:78` | Open |

---

## 2. Detailed Findings & Remediation Plan

### SEC-01 — Unauthenticated Persona Switching (`Critical`)
- **Finding:** `POST /api/v1/auth/switch-persona` issues a valid signed JWT for any non-admin email with zero authentication or environment restriction.
- **Impact:** Complete account takeover of every manager and employee in production.
- **Remediation:** Gate behind `settings.ENVIRONMENT == "demo"` and `settings.ENABLE_DEMO_PERSONA_SWITCH is True` (both default `False` in production). Return `404` when disabled.

### SEC-02 — Fake Google OAuth (`Critical`)
- **Finding:** `POST /api/v1/auth/google` ignores `payload.credential`, trusts `payload.email` directly, and auto-provisions accounts.
- **Impact:** Anyone can impersonate any non-admin user by posting their email.
- **Remediation:** Replace with genuine Supabase Auth Google OAuth (token validated server-side). Disable legacy `/auth/google` in non-demo environments or require cryptographic ID token verification.

### SEC-03 & SEC-04 — Hardcoded Secrets & Static Key Bypass (`Critical`)
- **Finding:** `config.py` ships default values for `SECRET_KEY`, `INITIAL_ADMIN_PASSWORD`, `ADMIN_ACCESS_KEY`, `ADMIN_SECRET_ROUTE`, and `INITIAL_ADMIN_EMAIL`. `admin.py:41-43` compares submitted plaintext against `INITIAL_ADMIN_PASSWORD` and `ADMIN_ACCESS_KEY` using non-constant-time `==`, bypassing the database password hash.
- **Impact:** Anyone with repo access can forge arbitrary JWTs and authenticate as master admin.
- **Remediation:**
  1. Remove all hardcoded secret defaults from `config.py` (fail fast in production when `SECRET_KEY` is missing or weak).
  2. Remove static `ADMIN_ACCESS_KEY` and plaintext password fallback in `admin.py`; use `hmac.compare_digest` if any secret comparison is ever needed.
  3. **User action:** Rotate `SECRET_KEY`, admin password, and any Supabase/Google keys immediately.

### SEC-05 — Missing Resource Authorization & Self-Approval (`Critical`)
- **Finding:**
  - `PATCH /api/v1/tasks/{task_id}/status` has no role/assignee/transition check — any employee can mark any task `completed`.
  - `POST /api/v1/tasks/{task_id}/submit-evidence` lets any user overwrite `task.acceptance_criteria` and marks evidence `PASSED_PRECHECK` unconditionally.
  - `POST /api/v1/tasks/{task_id}/review` allows a manager assigned to a task to self-approve it.
  - `GET /api/v1/tasks/{task_id}`, `POST /blocker`, `PATCH /blocker/{id}/resolve`, and `POST /dispute` lack membership/assignee checks.
  - `DELETE /api/v1/workspaces/{id}` and `POST /api/v1/workspaces/{id}/members` allow any authenticated user to add members or delete any workspace.
- **Remediation:** Implement centralized authorization helpers enforcing org/workspace membership, task assignee/creator ownership, strict state machine transitions, and prohibition of self-approval.

### SEC-06 — Unauthenticated WebSocket Endpoint (`Critical`)
- **Finding:** `WS /api/v1/chat/ws/{user_id}` accepts any connection without validating a JWT or verifying that the caller owns `user_id`.
- **Impact:** Real-time interception of any user's private direct messages.
- **Remediation:** Require a valid JWT on WebSocket handshake, derive `user_id` strictly from the verified token claims, and close with code `1008` on failure.

### SEC-07 — Wildcard CORS with Credentials (`High`)
- **Finding:** `main.py:71-77` configures `allow_origins=["*"]` with `allow_credentials=True` despite `BACKEND_CORS_ORIGINS` existing in `config.py`.
- **Remediation:** Use `settings.BACKEND_CORS_ORIGINS` (configurable via env var), restrict allowed methods/headers, and forbid `*` in production.

### SEC-08 — Unverified GitHub Webhooks & Untrusted Commit Sync (`High`)
- **Finding:** `POST /api/v1/github/webhook` does not verify `X-Hub-Signature-256` or deduplicate delivery IDs. `POST /api/v1/github/sync-commits/{task_id}` lets any authenticated user inject arbitrary commit counts and messages.
- **Remediation:** Enforce HMAC SHA-256 verification via `hmac.compare_digest` with `GITHUB_WEBHOOK_SECRET`, store `X-GitHub-Delivery` for replay protection, and restrict simulated commit sync to isolated demo mode.

### SEC-09 — Weak Default Passwords (`High`)
- **Finding:** `UserCreate.password` defaults to `"emp123"`, `admin.py:create_user_admin` defaults to `"taskflow2026"`, and `seed.py` seeds shared weak passwords.
- **Remediation:** Require explicit strong passwords (min 12 chars) or invitation-based onboarding without default passwords; restrict seeding to dev/demo environments.

### SEC-10 — Missing Multi-Tenant Isolation (`High`)
- **Finding:** No `Organization` scoping exists on any table or endpoint.
- **Remediation:** Add `organization_id` to tenant-owned resources via Alembic migration, scope every query by caller's organization membership, and add Supabase RLS as defense-in-depth.

### SEC-11 — Unprotected Destructive Sandbox Reset (`High`)
- **Finding:** `POST /api/v1/admin/sandbox/reset` wipes `ActivityLog`, `Notification`, `ChatMessage`, `TaskBlocker`, and `VerificationReview` with no environment check.
- **Remediation:** Gate strictly to `settings.ENVIRONMENT == "demo"`.

### SEC-12 — Security Through Obscurity (`Medium`)
- **Finding:** Hardcoded vault route (`nexus-90210-k7v`) and master admin email appear in source code, frontend bundle, and git history.
- **Remediation:** Remove reliance on hidden URLs; authenticate admins through standard Supabase Auth with MFA and RBAC.

### SEC-14 — Storage Security (`Medium`)
- **Finding:** `storage_service.py` uses public bucket URLs, lacks MIME/extension/size/hash validation, and silently returns fake URLs on error.
- **Remediation:** Switch to private Supabase Storage buckets with org-prefixed paths, SHA-256 integrity hashes, expiring signed download URLs, and explicit error propagation.

---

## 3. Secrets Requiring Immediate Rotation (User Checklist)

- [ ] `SECRET_KEY` on Render (generate 64-byte cryptographic random hex)
- [ ] Master administrator account password & email MFA setup
- [ ] Any previously configured `SUPABASE_KEY` / service-role key (never expose service-role key to frontend)
- [ ] `GOOGLE_CLIENT_ID` / OAuth client secret if previously configured
- [ ] `GITHUB_WEBHOOK_SECRET` & GitHub App private key once configured
