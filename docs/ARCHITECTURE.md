# TaskFlow — Target Architecture

**Architecture Style:** Modular Monolith (FastAPI + React/TypeScript SPA + Supabase)

---

## 1. System Architecture Diagram

```mermaid
flowchart TB
    subgraph Client ["Frontend SPA (Vercel)"]
        Web["React 19 + TypeScript (incremental) + Vite 8 + Tailwind 4"]
        Router["React Router (URL-based routing)"]
        Query["TanStack Query (caching & invalidation)"]
        AuthClient["Supabase Auth JS Client"]
    end

    subgraph Backend ["Backend API (Render — FastAPI Modular Monolith)"]
        MW["CORS Allowlist + Rate Limiting + Security Headers + Request Size Limit"]
        AuthN["AuthN Middleware (Supabase JWT / JWKS validation)"]
        AuthZ["AuthZ Guard (Org/Workspace RBAC + Resource Ownership)"]
        TaskSM["Task Workflow & State Machine Service"]
        Verify["Evidence-First Verification Engine"]
        AI["AI Verification Adapter (Structured Output, Prompt-Injection Guard)"]
        GH["GitHub App & Webhook Ingestion Service"]
        Storage["Private Evidence Storage Service (Signed URLs + SHA-256)"]
        RT["Realtime Event Broadcaster (Auth WS / Supabase Realtime)"]
        Audit["Immutable Audit Log Service"]
    end

    subgraph Data ["Supabase Cloud Platform"]
        PG[("PostgreSQL 16 (Alembic-managed + RLS defense-in-depth)")]
        SBAuth["Supabase Auth (OAuth, Email/Pass, MFA, Recovery)"]
        SBBucket["Supabase Storage (Private Org-Scoped Buckets)"]
        SBRT["Supabase Realtime"]
    end

    subgraph External ["External Integrations"]
        GitHubApp["GitHub App API & HMAC Webhooks"]
        LLM["LLM Provider (Gemini / OpenAI / Anthropic)"]
    end

    Web --> Router --> Query --> MW
    AuthClient <--> SBAuth
    MW --> AuthN --> AuthZ
    AuthZ --> TaskSM & Verify & GH & Storage & RT & Audit
    TaskSM & Verify & GH & Audit --> PG
    Storage --> SBBucket
    Verify --> AI --> LLM
    GH <--> GitHubApp
    RT --> SBRT
```

---

## 2. Multi-Tenant Data Model (Target Entities)

Every tenant-owned record is scoped by `organization_id` and, where applicable, `workspace_id`:

- **Identity & Tenancy:** `organizations`, `organization_members`, `users`, `user_profiles`, `invitations`
- **Structure:** `workspaces`, `workspace_members`, `departments`, `task_categories`, `projects`, `milestones`
- **Work Items:** `tasks`, `task_assignments`, `task_dependencies` (DAG), `task_blockers`, `acceptance_criteria` (versioned separately from contributor claims)
- **Evidence:** `evidence_submissions`, `evidence_documents`, `evidence_versions` (SHA-256 hash, storage path, retention metadata)
- **GitHub Integration:** `github_installations`, `repository_integrations`, `github_commits`, `github_pull_requests`, `ci_check_results`, `integration_events` (webhook delivery deduplication)
- **Verification & Governance:** `verification_runs`, `verification_results` (10 dimensions), `verification_reviews`, `disputes`, `audit_logs`, `notifications`

### RBAC Hierarchy (7 Roles)

| Role | Scope | Key Capabilities |
|---|---|---|
| `platform_admin` | Platform | System health, org lifecycle, security diagnostics |
| `org_owner` | Organization | Billing, org deletion, ownership transfer, full org control |
| `org_admin` | Organization | Members, invitations, workspaces, GitHub App installations, audit logs |
| `workspace_admin` | Workspace | Workspace settings, repos, verification policies, member management |
| `manager_reviewer` | Workspace | Create/assign tasks, review evidence, approve/request changes, resolve disputes (never self-approve) |
| `contributor` | Workspace | View assigned tasks, update allowed statuses, report blockers, submit evidence, raise disputes |
| `client_observer` | Workspace | Read-only access to permitted tasks, evidence summaries, and reports |

> **Important:** Backend authorization checks are mandatory on every protected endpoint. Supabase Row Level Security (RLS) provides defense-in-depth, but service-role/superuser DB connections bypass RLS and must never be relied on as the sole boundary.

---

## 3. Environment Separation

| Environment | Purpose | Demo Persona Switch | Seeding | DB |
|---|---|---|---|---|
| `development` | Local dev & debugging | Opt-in (`ENABLE_DEMO_PERSONA_SWITCH=false` default) | Optional | SQLite or dev Postgres |
| `demo` | Isolated public portfolio sandbox | Enabled (`ENVIRONMENT=demo` + `ENABLE_DEMO_PERSONA_SWITCH=true`) | Synthetic only | Isolated sandbox DB |
| `staging` | Pre-production verification | Disabled | None | Staging Supabase PG |
| `production` | Live customer SaaS | **Strictly Disabled** | None | Production Supabase PG |

---

## 4. Evidence-First Verification Architecture

Replaces the legacy score-first heuristic model with 10 explicit dimensions, each reporting one of `verified`, `failed`, `pending`, `unknown`, `not_applicable`, or `requires_human_review`:

1. Evidence authenticity
2. Acceptance criteria satisfaction
3. Pull request relevance
4. Required CI check status
5. Required test results
6. Reviewer approvals
7. Deliverable completeness
8. Evidence freshness
9. Security findings
10. Missing or inconclusive information

- **Missing evidence never passes.**
- **Heuristics are advisory only** and do not penalize legitimate small fixes, deletions, or docs solely for line count.
- **AI verification** uses a pluggable provider abstraction with validated structured outputs, prompt-injection boundaries (untrusted diff/doc delimiters), and zero fabricated confidence percentages.
- **Human-in-the-loop** remains mandatory for final approval and rejection.
