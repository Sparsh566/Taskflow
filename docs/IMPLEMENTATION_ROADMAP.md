# TaskFlow — Production SaaS Implementation Roadmap

**Generated:** 2026-12-25  
**Execution Principle:** Dependency-ordered phases. **Phase 3.0 (Security Foundation) is mandatory before any feature expansion.**

---

## Milestone Overview

| Milestone | Phase | Priority | Goal | Key Exit Criteria |
|---|---|---|---|---|
| **M1** | Phase 3.0 — Security Foundation | **P0** | Eliminate critical auth/authz vulnerabilities, secret defaults, CORS `*`, WS auth gap, and enforce demo isolation | Zero hardcoded secrets; fail-fast config; strict CORS; WS auth; task/workspace/verification authz + anti-self-approval; rate limiting & security headers; Supabase Auth verification backend |
| **M2** | Phase 3.1 — Supabase PostgreSQL & Alembic | **P0/P1** | Replace startup `ALTER TABLE` with Alembic migrations and multi-tenant schema | `alembic upgrade head` works on SQLite & Postgres; `Organization` + tenant FKs/indexes; `.env.example`; RLS migration scripts; backup/rollback docs |
| **M3** | Phase 3.2 — Private Evidence Storage | **P1** | Genuine private Supabase Storage uploads with integrity hashes and signed URLs | File type/size validation; SHA-256 hash; org-scoped paths; expiring signed URLs; no silent fake fallback URLs; upload endpoint wired to frontend |
| **M4** | Phase 3.3 — Production GitHub App | **P1** | Real GitHub App + HMAC-verified webhook ingestion & CI sync | Signature verification + replay protection; event deduplication; `push`, `pull_request`, `pull_request_review`, `check_run`, `workflow_run` handlers; clear demo vs live separation |
| **M5** | Phase 3.4 — Evidence-First Verification Engine | **P1** | Remove fabricated CI/PR/AI metrics; 10-dimension framework + AI adapter + benchmark | No fake test counts/reviewers/confidence %; small fixes & docs not unfairly penalized; pluggable AI adapter with prompt-injection guard; labelled evaluation dataset |
| **M6** | Phase 3.5 — Task Workflow & State Machine | **P1** | Server-enforced task lifecycle, versioned criteria, DAG dependencies | Explicit state transition matrix & actor rules; immutable criteria history; optimistic concurrency; disputes & override justification |
| **M7** | Phase 3.6 — Frontend Redesign & TypeScript | **P2** | URL routing, TanStack Query, incremental TS, Verification Workbench, UX polish | React Router; Query cache; ErrorBoundary & toasts; dedicated Workbench page; dark mode & responsive layouts; lint warnings eliminated |
| **M8** | Phase 3.7 — Realtime & Notifications | **P2** | Tenant-scoped live Kanban, review/blocker notifications, reconnect recovery | Authenticated WS / Supabase Realtime; unread badges; event deduplication; no cross-tenant broadcasts |
| **M9** | Phase 3.8 — Reporting, CI/CD & Launch | **P2** | Workspace analytics, CSV/PDF evidence exports, full CI suite, deployment hardening | Full pytest suite + Ruff + frontend lint/typecheck/build + security scan in GitHub Actions; health/readiness endpoints; updated README & deployment guides |

---

## Dependency Graph

```mermaid
flowchart LR
    M1["M1: Phase 3.0 Security Foundation (P0)"] --> M2["M2: Phase 3.1 PostgreSQL & Alembic"]
    M1 --> M3["M3: Phase 3.2 Private Storage"]
    M1 --> M4["M4: Phase 3.3 GitHub App"]
    M2 --> M5["M5: Phase 3.4 Verification Engine"]
    M4 --> M5
    M2 --> M6["M6: Phase 3.5 State Machine"]
    M5 --> M7["M7: Phase 3.6 Frontend Redesign"]
    M6 --> M7
    M2 --> M8["M8: Phase 3.7 Realtime"]
    M7 --> M9["M9: Phase 3.8 Reporting & CI/CD"]
    M8 --> M9
```

---

## Immediate Execution Wave (Phase 3.0 — P0 Security Foundation)

1. **TF-001 (P0):** Remove hardcoded secrets/admin passwords/static vault bypass; add fail-fast production config, environment separation (`development` / `demo` / `staging` / `production`), and `.env.example`.
2. **TF-002 (P0):** Isolate demo-only endpoints (`/auth/switch-persona`, `/auth/google` legacy, `/admin/sandbox/reset`, `/github/sync-commits` simulation) behind `ENVIRONMENT=demo` and add Supabase JWT verification support (`SUPABASE_JWT_SECRET` / JWKS) + rate limiting + security headers + CORS allowlist.
3. **TF-003 (P0):** Implement centralized RBAC & resource-level authorization across `tasks.py`, `verification.py`, `workspaces.py`, `users.py`, and `chat.py` (including authenticated WebSocket handshake, anti-self-approval, and protected `acceptance_criteria`).
4. **TF-004 (P0):** Update CI workflow (`.github/workflows/ci.yml`) to run the entire backend test suite, backend lint (`ruff`), frontend lint (`oxlint`), and production build.
5. **TF-005 (P1):** Remove fabricated CI/PR metrics and fake AI confidence percentages from `verification_engine.py` and replace fake URL fallback in `storage_service.py` with explicit errors (carried in M3/M5).
