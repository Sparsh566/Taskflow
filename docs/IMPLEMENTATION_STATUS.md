# TaskFlow — Implementation Status Tracker

> **GitHub CLI Status:** `gh` is installed (`2.102.1`), but **not authenticated** (`GH_TOKEN` is invalid and no keyring login exists). Therefore, **no GitHub labels, milestones, issues, or pull requests have been created remotely yet.** Complete issue specs and PR bodies are staged locally in `docs/GITHUB_ISSUES.md` and `docs/PR_BODY_*.md` so they can be submitted immediately once `gh auth login` is completed.

| ID | Milestone | Priority | Labels | Local Branch | Remote Issue / PR | Status | Notes |
|---|---|---|---|---|---|---|---|
| TF-000 | Audit | P0 | `documentation`, `security` | `docs/000-repository-audit` | Not created (gh unauthenticated) | **Done** | Audit, security, architecture, roadmap, Supabase setup docs created |
| TF-001 | M1 (Phase 3.0) | P0 | `priority:P0`, `security`, `backend`, `authentication` | `security/001-phase3-security-foundation` (pending branch creation) | Pending `gh auth login` | **Implemented (Local)** | Fail-fast config, removed static keys/passwords, CORS allowlist, security headers, `.env.example` |
| TF-002 | M1 (Phase 3.0) | P0 | `priority:P0`, `security`, `authentication`, `backend` | `security/001-phase3-security-foundation` (pending branch creation) | Pending `gh auth login` | **Implemented (Local)** | Demo isolation, auth rate limiting, Supabase JWT verifier, `/logout` |
| TF-003 | M1 (Phase 3.0) | P0 | `priority:P0`, `security`, `backend` | `security/001-phase3-security-foundation` (pending branch creation) | Pending `gh auth login` | **Implemented (Local)** | Resource-level authz, anti-self-approval, WS JWT auth, protected `acceptance_criteria`, HMAC webhook verification |
| TF-004 | M1 (Phase 3.0) | P0 | `priority:P0`, `testing`, `security` | `security/001-phase3-security-foundation` (pending branch creation) | Pending `gh auth login` | **Implemented (Local)** | Full pytest suite + Ruff + oxlint + build in `.github/workflows/ci.yml`; security tests added |
| TF-005 | M2 (Phase 3.1) | P0 | `priority:P0`, `database`, `backend` | `security/001-phase3-security-foundation` (pending commit) | Pending `gh auth login` | **Implemented (Local)** | Alembic config + `0001_initial_multitenant` + multi-tenant ORM models + `supabase_rls_policies.sql` + `MIGRATION_AND_ROLLBACK.md` |
| TF-006 | M3 (Phase 3.2) | P1 | `priority:P1`, `backend`, `security`, `integration`, `frontend`, `testing` | `feat/2-private-supabase-evidence-storage` | Issue #2 | **Implemented (PR Pending)** | Private Supabase Storage, type/size validation, SHA-256 hashes, signed download URLs, `EvidenceVersion`, real upload UI |
| TF-007 | M4 (Phase 3.3) | P1 | `priority:P1`, `integration`, `security`, `backend` | — | Pending | **Queued** | GitHub App, HMAC webhook verification, delivery dedup, event handlers |
| TF-008 | M5 (Phase 3.4) | P1 | `priority:P1`, `verification-engine`, `backend` | — | Pending | **Queued** | Evidence-first 10-dimension engine, remove fabricated CI/PR/AI metrics |
| TF-009 | M5 (Phase 3.4) | P1 | `priority:P1`, `verification-engine`, `testing` | — | Pending | **Queued** | AI adapter with prompt-injection guard & labelled evaluation dataset |
| TF-010 | M6 (Phase 3.5) | P1 | `priority:P1`, `backend`, `enhancement` | — | Pending | **Queued** | Server-enforced task state machine, DAG dependencies, versioned criteria |
| TF-011 | M7 (Phase 3.6) | P2 | `priority:P2`, `frontend`, `enhancement` | — | Pending | **Queued** | React Router, TanStack Query, incremental TS, Verification Workbench |
| TF-012 | M8 (Phase 3.7) | P2 | `priority:P2`, `backend`, `frontend`, `enhancement` | — | Pending | **Queued** | Tenant-scoped Realtime & notifications with reconnect/dedup |
| TF-013 | M9 (Phase 3.8) | P2 | `priority:P2`, `backend`, `frontend`, `documentation` | — | Pending | **Queued** | Analytics, CSV/PDF exports, Render/Vercel hardening, README overhaul |
