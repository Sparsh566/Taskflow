# TaskFlow — Staged GitHub Labels, Milestones & Issues

> **Note:** GitHub CLI (`gh`) is currently unauthenticated in this environment (`GH_TOKEN` invalid, no keyring session). These labels, milestones, and issues have **not** been created on GitHub yet. Authenticate with `gh auth login` to create them remotely.  
> **Security Rule:** No exploitable credentials or secret values are included below. Sensitive details remain in local `docs/SECURITY_AUDIT.md`.

---

## Labels to Create

- `priority:P0`
- `priority:P1`
- `priority:P2`
- `security`
- `backend`
- `frontend`
- `database`
- `authentication`
- `verification-engine`
- `integration`
- `testing`
- `documentation`
- `performance`
- `technical-debt`
- `enhancement`
- `bug`

## Milestones to Create

1. **M1 — Phase 3.0: Security Foundation** (P0)
2. **M2 — Phase 3.1: Supabase PostgreSQL & Alembic** (P0/P1)
3. **M3 — Phase 3.2: Private Evidence Storage** (P1)
4. **M4 — Phase 3.3: Production GitHub App** (P1)
5. **M5 — Phase 3.4: Evidence-First Verification Engine** (P1)
6. **M6 — Phase 3.5: Task Workflow & State Machine** (P1)
7. **M7 — Phase 3.6: Frontend Redesign & TypeScript** (P2)
8. **M8 — Phase 3.7: Realtime & Notifications** (P2)
9. **M9 — Phase 3.8: Reporting, CI/CD & Launch** (P2)

---

## TF-001: Remove hardcoded secrets, add fail-fast config & strict CORS

- **Milestone:** M1 — Phase 3.0: Security Foundation
- **Priority:** `priority:P0`
- **Labels:** `priority:P0`, `security`, `backend`, `authentication`
- **Complexity:** Medium
- **Dependencies:** None
- **Problem description:** Default secrets, static admin bypass keys, weak default user passwords, and wildcard CORS with credentials exist in backend configuration and startup code.
- **Current implementation:** `backend/app/core/config.py` ships default secret/password values; `backend/app/main.py` sets `allow_origins=["*"]` with `allow_credentials=True` and overwrites admin email/password on startup.
- **Proposed solution:** Introduce explicit `ENVIRONMENT` setting (`development`, `demo`, `staging`, `production`), remove hardcoded secret defaults, fail fast when required secrets are missing in production/staging, enforce `BACKEND_CORS_ORIGINS` allowlist, add security headers middleware, and provide `.env.example` templates.
- **Technical requirements:** Constant-time comparisons (`hmac.compare_digest`), no plaintext secret fallbacks, request size limit middleware, structured safe error responses.
- **Acceptance criteria:**
  - App refuses to start in `production`/`staging` without strong `SECRET_KEY`.
  - No hardcoded passwords or static vault bypass keys remain in `config.py`, `admin.py`, `users.py`, or `api_schemas.py`.
  - CORS uses configured allowlist rather than `*`.
  - `.env.example` exists for backend and frontend with placeholder values only.
- **Testing requirements:** Unit tests for production config fail-fast, removed static key bypass, CORS allowlist, and security headers.
- **Security considerations:** Previously committed credentials must be rotated externally by the repository owner.

---

## TF-002: Isolate demo endpoints, add Supabase Auth JWT verification & rate limiting

- **Milestone:** M1 — Phase 3.0: Security Foundation
- **Priority:** `priority:P0`
- **Labels:** `priority:P0`, `security`, `authentication`, `backend`
- **Complexity:** High
- **Dependencies:** TF-001
- **Problem description:** Unauthenticated persona switching, fake email-only Google login, and destructive sandbox reset are reachable outside an isolated demo environment, and no rate limiting or Supabase JWT verification exists.
- **Current implementation:** `/api/v1/auth/switch-persona`, `/api/v1/auth/google`, `/api/v1/admin/sandbox/reset`, and `/api/v1/github/sync-commits/{task_id}` are unconditionally enabled.
- **Proposed solution:** Gate demo-only endpoints strictly behind `ENVIRONMENT == "demo"` (and `ENABLE_DEMO_PERSONA_SWITCH=true`). Add server-side Supabase JWT validation helper supporting `SUPABASE_JWT_SECRET` (and ready for JWKS). Add in-memory/pluggable auth rate limiter middleware.
- **Technical requirements:** Never trust client-supplied email as proof of identity; return generic auth errors to prevent user enumeration.
- **Acceptance criteria:**
  - `/auth/switch-persona`, `/auth/google` (legacy mock), `/admin/sandbox/reset` return `404` outside demo mode.
  - Auth endpoints enforce rate limits with `429 Too Many Requests`.
  - Backend accepts and validates Supabase-issued JWTs when configured.
- **Testing requirements:** Tests verifying demo endpoints disabled in production, rate limit triggering, and invalid/expired JWT rejection.
- **Security considerations:** Disable demo flags by default in all non-demo environments.

---

## TF-003: Enforce resource-level authorization, anti-self-approval & WebSocket auth

- **Milestone:** M1 — Phase 3.0: Security Foundation
- **Priority:** `priority:P0`
- **Labels:** `priority:P0`, `security`, `backend`
- **Complexity:** High
- **Dependencies:** TF-001, TF-002
- **Problem description:** Multiple protected endpoints lack ownership/membership checks, allowing employees to self-complete tasks, mutate acceptance criteria, delete arbitrary workspaces, create manager accounts, and intercept WebSocket DMs.
- **Current implementation:** `tasks.py`, `verification.py`, `workspaces.py`, `users.py`, and `chat.py` rely only on `get_current_user` (or nothing for WS).
- **Proposed solution:** Add centralized authorization helpers in `backend/app/api/deps.py`; validate workspace membership/ownership; prevent task assignees from self-approving/self-completing; protect manager-authored acceptance criteria; require JWT authentication on `/api/v1/chat/ws`; restrict manager user creation to contributor/employee role.
- **Technical requirements:** Backend must enforce all checks regardless of frontend route guards.
- **Acceptance criteria:**
  - Employee calling `PATCH /tasks/{id}/status` with `completed` receives `403`.
  - Assigned manager calling `POST /tasks/{id}/review` on own task receives `403`.
  - Non-owner cannot delete a workspace or manage its members (`403`).
  - Unauthenticated WS connection is rejected (`1008`).
  - Non-admin cannot see admin users in `GET /chat/conversations`.
- **Testing requirements:** Security regression tests covering each unauthorized access scenario.
- **Security considerations:** Fail closed when membership or ownership cannot be verified.

---

## TF-004: Expand CI pipeline to full test suite, linting & security checks

- **Milestone:** M1 — Phase 3.0: Security Foundation
- **Priority:** `priority:P0`
- **Labels:** `priority:P0`, `testing`, `security`
- **Complexity:** Low
- **Dependencies:** TF-001, TF-002, TF-003
- **Problem description:** GitHub Actions only executes `tests/test_verification_engine.py` and skips frontend linting and security checks.
- **Current implementation:** `.github/workflows/ci.yml` omits 2 of 3 backend test files and runs no linter or security scanner.
- **Proposed solution:** Run full `pytest -v`, `ruff check`, `pip-audit` (or safety check), `npm run lint`, and `npm run build` on every push and PR.
- **Acceptance criteria:** All checks run on push/PR to `main`/`master`; failures block green status.
- **Testing requirements:** Verify workflow YAML syntax and local execution of lint/build commands.
- **Security considerations:** No secrets logged in CI output.

---

## TF-005 through TF-013 (Planned Next Phases)

- **TF-005 (`M2`, P0):** Alembic migrations, multi-tenant `Organization` schema, proper FKs/unique constraints/indexes, UTC timestamps, soft deletion, RLS policies.
- **TF-006 (`M3`, P1):** Private Supabase Storage buckets, file validation (type/size), SHA-256 integrity hashes, org-scoped paths, expiring signed download URLs, remove silent mock fallback URLs.
- **TF-007 (`M4`, P1):** GitHub App installation auth, HMAC SHA-256 webhook signature verification, delivery ID deduplication, `push`/`pull_request`/`pull_request_review`/`check_run`/`workflow_run` handlers.
- **TF-008 (`M5`, P1):** Evidence-first 10-dimension verification engine; remove fabricated CI test counts, reviewer names, approval counts, and confidence percentages.
- **TF-009 (`M5`, P1):** Pluggable AI verification adapter with structured output validation, prompt-injection boundaries, and labelled evaluation benchmark dataset.
- **TF-010 (`M6`, P1):** Server-enforced task state machine (`draft` → `assigned` → `in_progress` → `blocked` → `evidence_submitted` → `verification_pending` → `under_review` → `changes_requested` → `approved` → `completed` / `cancelled`), DAG dependencies, immutable criteria history, optimistic concurrency.
- **TF-011 (`M7`, P2):** React Router URL routing, TanStack Query, incremental TypeScript, dedicated Verification Workbench page, ErrorBoundary, toasts, dark mode, accessibility, lint cleanup.
- **TF-012 (`M8`, P2):** Tenant-scoped Supabase Realtime / authenticated WebSockets, live Kanban sync, notification dedup and reconnect recovery.
- **TF-013 (`M9`, P2):** Workspace analytics, CSV/PDF evidence reports, Render/Vercel multi-environment hardening, health/readiness endpoints, README overhaul.
