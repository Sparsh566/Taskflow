# TaskFlow — Technical Audit

**Audit Date:** 2026-12-25  
**Repository:** `Sparsh566/Taskflow` (`main` @ `a7c78d4`)  
**Auditor:** Engineering Architecture & DevSecOps Review

---

## 1. Executive Summary

TaskFlow is a working full-stack prototype built with **FastAPI + SQLAlchemy 2.0** (backend) and **React 19 + Vite 8 + Tailwind CSS 4** (frontend). While the UI and basic task CRUD flows are functional as a single-tenant sandbox demo, several features advertised in `README.md` and `plan.md` are **simulated or unimplemented**, and critical security, multi-tenancy, and data-integrity gaps prevent production use.

### Baseline Verification Results (Observed 2026-12-25)

| Check | Command | Result | Notes |
|---|---|---|---|
| Frontend production build | `npm --prefix frontend run build` | **PASS** | `dist/assets/index-CXgMV8tO.js` (433.52 kB raw / 111.89 kB gzip), `dist/assets/index-yEDRQV2o.css` (77.04 kB raw / 12.66 kB gzip) |
| Frontend linter | `npm --prefix frontend run lint` | **PASS (with warnings)** | `oxlint`: 0 errors, 129 warnings across 24 files |
| Backend test suite (venv) | `backend\venv\Scripts\pytest.exe -v backend\tests` | **BLOCKED (env)** | Windows Application Control policy blocked SQLAlchemy Cython DLLs (`_processors_cy`, `_row_cy`) |
| Backend test suite (system Python) | `python -m pytest -v backend/tests` | **FAIL (missing dep)** | System Python (`3.14.6`) missing `PyJWT` (`ModuleNotFoundError: No module named 'jwt'`) |
| GitHub CLI auth | `gh auth status` | **NOT AUTHENTICATED** | `GH_TOKEN` is invalid; no logged-in host session |
| Tracked SQLite DB | `git ls-files backend/taskflow.db` | **CLEAN** | `backend/taskflow.db` exists locally and is properly gitignored |

### Working Tree State (Pre-Existing Unstaged Changes)

The following pre-existing local modifications were found on `main` and preserved untouched:
- Modified: `backend/app/api/v1/chat.py`
- Modified: `backend/app/schemas/chat.py`
- Modified: `frontend/src/App.jsx`
- Modified: `frontend/src/components/DemoSandboxBanner.jsx`
- Modified: `frontend/src/components/LoginPage.jsx`
- Untracked: `frontend/src/components/QuickChatWidget.jsx`

---

## 2. Stack Discrepancies (Docs vs. Actual Code)

| Component | `README.md` / `plan.md` Claim | Actual Repository State |
|---|---|---|
| React | React 18 | React `^19.2.8` (`frontend/package.json`) |
| Vite | Vite 6.0+ | Vite `^8.3.0` (`frontend/package.json`) |
| Tailwind CSS | Tailwind CSS (unspecified) | Tailwind CSS `^4.3.3` with `@tailwindcss/vite` |
| TypeScript | Incremental TS planned | Plain JSX/JS only (no `tsconfig.json`, no `.ts`/`.tsx`) |
| Routing | URL-based routing | Tab state in `App.jsx` (`activeTab`), no `react-router-dom` |
| Data Fetching | TanStack Query planned | Raw `fetch` wrapper in `frontend/src/services/api.js` |
| DB Migrations | "Zero downtime schema migration" | `Base.metadata.create_all()` + swallowed `try/except ALTER TABLE` in `backend/app/main.py` |
| CI Backend Tests | "All tests run" | `.github/workflows/ci.yml` only runs `tests/test_verification_engine.py`, skipping `test_phase2_features.py` and `test_stealth_admin_security.py` |
| CI Frontend | Named "Frontend Build & Type Validation" | Only runs `npm run build`; no lint or typecheck step |

---

## 3. Genuine Implementations vs. Mock / Simulated Functionality

| Feature | Status | Location | Reality Check |
|---|---|---|---|
| Task CRUD & filtering | **Genuine (incomplete authz)** | `backend/app/api/v1/tasks.py` | Works with SQLAlchemy; missing tenant isolation, assignee checks, and state machine |
| Departments & Categories | **Genuine** | `backend/app/api/v1/departments.py` | Basic CRUD; not org-scoped |
| Workspaces & Members | **Genuine (incomplete authz)** | `backend/app/api/v1/workspaces.py` | Missing org scoping and ownership checks; any user can delete any workspace |
| Heuristic diff analyzer | **Genuine (naive)** | `backend/app/services/verification_engine.py` | Deterministic penalties on message/whitespace/comments/line count; penalizes valid 1-line fixes and docs |
| Multi-signal CI / PR verification | **FABRICATED** | `backend/app/services/verification_engine.py:349-368` | Hardcodes `tests_passed` (38/12), `tests_failed` (0/4), `duration_seconds` (64), `approvals_count`, and reviewer names based on heuristic score |
| AI Advisory summary | **FABRICATED** | `backend/app/services/verification_engine.py:391-445` | Template strings with hardcoded confidence percentages (`94%`, `78%`, `45%`); no LLM integration |
| GitHub Webhook handler | **STUB** | `backend/app/api/v1/github.py:130-139` | Reads JSON payload and returns `{"message": "Webhook received"}` without signature validation or processing |
| GitHub Commit Sync | **Simulated / Untrusted** | `backend/app/api/v1/github.py:47-128` | Accepts arbitrary client-submitted commit stats from any authenticated user |
| Evidence File Storage | **Mock fallback** | `backend/app/services/storage_service.py` | Posts to public Supabase bucket if configured, otherwise silently returns fake `https://storage.taskflow.dev/deliverables/...` URL; not wired to an upload endpoint |
| Google Sign-In | **FAKE / INSECURE** | `backend/app/api/v1/auth.py:46-84`, `LoginPage.jsx` | Accepts client-supplied email without verifying any Google ID token or OAuth flow |
| Direct Chat & WebSocket | **Partial / Insecure** | `backend/app/api/v1/chat.py` | REST works with N+1 queries; WebSocket `/ws/{user_id}` has no auth; frontend polls every 3.5–5s |
| Analytics Dashboard | **Partial** | `backend/app/api/v1/analytics.py` | Real task counts, but global (not org/workspace-scoped) and uses N+1 queries |
| Admin Portal | **Genuine (insecure auth)** | `backend/app/api/v1/admin.py` | Protected by `require_admin`, but vault login accepts static keys and `sandbox/reset` deletes records unconditionally |

---

## 4. Architectural & Technical Debt Findings

1. **No multi-tenancy model**: There is no `Organization` entity. `Department`, `User`, `Task`, `Workspace`, `GitHubIntegration`, `Notification`, and `ActivityLog` lack `organization_id`.
2. **Startup schema mutations**: `backend/app/main.py:12-38` runs `Base.metadata.create_all` and raw `ALTER TABLE` statements (SQLite-typed `DATETIME`, `DEFAULT 0`) with `except Exception: pass`, which silently hides migration failures on PostgreSQL.
3. **Startup admin overwrite**: `backend/app/main.py:47-53` forcibly rewrites the first admin user's email and password whenever it differs from `settings.INITIAL_ADMIN_EMAIL`.
4. **No Alembic setup**: There is no `alembic.ini` or `migrations/` directory despite `plan.md` referencing Alembic.
5. **No server-side task state machine**: `PATCH /api/v1/tasks/{task_id}/status` accepts any status from any authenticated user.
6. **Acceptance criteria mutation on submit**: `POST /api/v1/tasks/{task_id}/submit-evidence` overwrites `task.acceptance_criteria` directly, destroying the original manager-authored criteria.
7. **Severe N+1 queries**: `workspaces.py` (`list_workspaces`), `admin.py` (`get_all_users_admin`), `analytics.py` (`get_manager_dashboard`), and `chat.py` (`get_conversations`) issue per-row DB queries inside loops.
8. **Missing pagination & soft deletion**: All list endpoints return unbounded result sets and hard-delete records.
9. **Missing `render.yaml` production config**: Lacks `healthCheckPath`, `DATABASE_URL`, `ENVIRONMENT`, `BACKEND_CORS_ORIGINS`, and `SUPABASE_*` env declarations.
10. **Frontend monolith state**: `App.jsx` (524 lines) manages all auth, routing, workspace, task, notification, chat, and modal state without URL routing, TanStack Query, error boundaries, or toast notifications.
11. **Duplicate/hardcoded evidence placeholder**: `SubmitEvidenceModal.jsx:7-9` pre-populates a fake deliverable URL (`https://storage.taskflow.dev/deliverables/spec_final.pdf`).
12. **Dead/unused code and hook warnings**: `oxlint` reports 129 warnings, including unused imports, unused parameters, and React Hook `exhaustive-deps` / immutability warnings in `QuickChatWidget.jsx` and `VerificationModal.jsx`.

---

## 5. Migration & Breaking Change Risks

- **Authentication break**: Replacing custom HS256 JWT + `/auth/google` + `/auth/switch-persona` with Supabase Auth (or strict token validation) breaks existing `localStorage` tokens and requires updating frontend auth clients and tests.
- **Role enum expansion**: Expanding `UserRole` from 3 roles (`admin`, `manager`, `employee`) to 7 org/workspace-aware roles requires an Alembic data migration and careful mapping of existing records.
- **Verification response shape**: Removing fabricated `ci_summary`, `pr_review_summary`, and `ai_advisory.confidence` fields requires updating `VerificationModal.jsx` and `test_phase2_features.py` / `test_verification_engine.py`.
- **SQLite vs. PostgreSQL types**: Existing `ALTER TABLE` uses SQLite-specific `DATETIME` and boolean integer `0`, which fail on PostgreSQL. Moving to Alembic with SQLAlchemy dialect-aware types resolves this.
