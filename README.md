# TaskFlow — Evidence-Driven Work Verification Platform

[![CI Workflow](https://github.com/Sparsh566/Taskflow/actions/workflows/ci.yml/badge.svg)](https://github.com/Sparsh566/Taskflow/actions)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react)
![Vite](https://img.shields.io/badge/Vite-8-646CFF?logo=vite)
![Tailwind](https://img.shields.io/badge/Tailwind%20CSS-4-38B2AC?logo=tailwindcss)
![PostgreSQL](https://img.shields.io/badge/Supabase-PostgreSQL%2016-3ECF8E?logo=supabase)

> **"Task tools track status, not whether work actually happened."**

TaskFlow is a multi-tenant, evidence-driven work verification platform that pairs daily task tracking with authentic deliverable verification, acceptance criteria validation, real GitHub/CI evidence ingestion, private file storage, and auditable human approval.

---

## Core Architecture

```mermaid
flowchart TB
    Web["React 19 + Vite 8 + Tailwind 4 (Vercel)"]
    SBAuth["Supabase Auth (Email, Google OAuth, TOTP MFA)"]
    API["FastAPI Modular Monolith (Render)"]
    PG[("Supabase PostgreSQL 16 (Alembic + RLS)")]
    Storage["Supabase Private Storage (Signed URLs + SHA-256)"]
    GH["GitHub App & HMAC Webhooks"]

    Web --> SBAuth
    Web --> API
    API --> PG
    API --> Storage
    GH --> API
```

### Actual Technology Stack
- **Frontend:** React 19, Vite 8, Tailwind CSS 4, `@supabase/supabase-js`, `oxlint`
- **Backend:** FastAPI, Python, SQLAlchemy 2.0, Pydantic v2, Alembic, `PyJWT[crypto]`, `httpx`
- **Cloud & Data:** Supabase PostgreSQL (Session pooler `:5432`, Alembic migrations, RLS defense-in-depth), Supabase Auth (JWKS `ES256` / ECC P-256 + `aal2` MFA), Supabase Private Storage
- **Hosting:** Vercel (frontend SPA) + Render (FastAPI web service)
- **CI:** GitHub Actions (full `pytest` suite, Ruff runtime checks, frontend `oxlint`, production build)

---

## Implemented Capabilities (Phases 3.0–3.8)

- **Security Foundation (Phase 3.0):** Fail-fast environment config (`development`/`demo`/`staging`/`production`), zero hardcoded secret defaults, strict CORS allowlist, auth rate limiting (`429`), request size limits (`413`), security headers, resource-level authorization, anti-self-approval, authenticated WebSockets, and isolated demo flags.
- **Multi-Tenant PostgreSQL & Alembic (Phase 3.1):** `Organization`, `OrganizationMember`, `Project`, `TaskDependency`, `EvidenceVersion`, `GitHubInstallation`, `CICheckResult`, `IntegrationEvent`, `VerificationRun`, `VerificationResult`, `Dispute`, `criteria_version`, `row_version`, soft deletion, and Supabase RLS defense-in-depth SQL policies.
- **Private Evidence Storage (Phase 3.2):** Multipart upload to private Supabase bucket with extension/MIME/size validation, filename sanitization, SHA-256 integrity hashes, `EvidenceVersion` tracking, short-lived signed download URLs, and explicit error propagation.
- **Production GitHub App & Webhooks (Phase 3.3):** Constant-time HMAC SHA-256 verification, replay protection / delivery-ID deduplication (`integration_events`), live handlers for `push`, `pull_request`, `pull_request_review`, `check_run`/`check_suite`, `workflow_run`, and `installation`, plus `is_simulated` separation.
- **Admin Auth & MFA (Issue #6 & #8):** JWKS-verified Supabase Auth (`ES256`), enforced `aal2` MFA for production admins, disabled hidden-URL vault in `staging`/`production`, frontend Email/Password + Google OAuth + Recovery + TOTP MFA UI.
- **Evidence-First Verification Engine (Phase 3.4):** 10 explicit verification dimensions (`verified`, `failed`, `pending`, `unknown`, `not_applicable`, `requires_human_review`), zero fabricated CI/PR/AI metrics, non-punitive advisory heuristics, pluggable AI adapter with prompt-injection delimiters, and labelled evaluation benchmark (`backend/tests/eval_benchmark.json`).
- **Task State Machine & DAG (Phase 3.5):** Explicit server-enforced transition matrix, optimistic concurrency (`expected_row_version`), `criteria_version` bumping, transition audit logs, and cycle-safe DAG dependency endpoints.
- **Verification Workbench & ErrorBoundary (Phase 3.6):** Dedicated full-page workbench showing all 10 verification dimensions, genuine CI counters, signed evidence downloads, informational AI advisory, and human review actions.
- **Tenant-Scoped Realtime & Notifications (Phase 3.7):** Authenticated workspace-scoped WebSocket broadcaster (`WS /api/v1/realtime/ws`) with membership verification, unique `event_id` for deduplication, dead-socket pruning, and unread count endpoint.
- **Reporting & Audit Exports (Phase 3.8):** Workspace-scoped CSV audit export (`GET /api/v1/analytics/workspaces/{id}/export.csv`) with timestamps, `criteria_version`, evidence counts, and review verdicts (no individual productivity rankings).

---

## Local Development

### Backend
```bash
cd backend
cp .env.example .env
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload
```

### Frontend
```bash
cd frontend
cp .env.example .env
npm install
npm run dev
```

---

## Documentation Index

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- [docs/TECHNICAL_AUDIT.md](docs/TECHNICAL_AUDIT.md)
- [docs/SECURITY_AUDIT.md](docs/SECURITY_AUDIT.md)
- [docs/SUPABASE_SETUP.md](docs/SUPABASE_SETUP.md)
- [docs/MIGRATION_AND_ROLLBACK.md](docs/MIGRATION_AND_ROLLBACK.md)
- [docs/IMPLEMENTATION_ROADMAP.md](docs/IMPLEMENTATION_ROADMAP.md)
- [docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md)

---

## Security Model & Known Limitations

- **Primary authorization boundary:** FastAPI enforces authentication, role checks, ownership/membership, anti-self-approval, and MFA (`aal2`) on every protected endpoint. Supabase RLS provides defense-in-depth (backend `postgres`/`service_role` connections bypass RLS).
- **Secrets:** Never commit `.env` files, `DATABASE_URL`, `SECRET_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, or `GITHUB_WEBHOOK_SECRET`. Never expose `service_role` keys to the frontend (`VITE_*`).
- **Known limitations:**
  - Live LLM provider SDK execution inside `AIVerificationService` fails closed to `requires_human_review` until a provider SDK call is wired with your chosen API key.
  - Malware scanning (e.g. ClamAV) on uploaded evidence files and incremental TypeScript/React Router migration are planned future enhancements.
  - Single-process auth rate limiting should be backed by Redis when scaling beyond 1 Render instance.

---

## License
MIT © 2026 TaskFlow Authors.
