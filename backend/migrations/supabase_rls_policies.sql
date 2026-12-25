-- TaskFlow — Supabase Row Level Security (RLS) Defense-in-Depth Policies
-- Run in Supabase SQL Editor AFTER `alembic upgrade head`.
--
-- IMPORTANT:
-- Backend connections using the `postgres` superuser or `SUPABASE_SERVICE_ROLE_KEY`
-- BYPASS RLS. FastAPI backend authorization checks remain the primary security boundary.
-- These policies protect against accidental direct anon/authenticated PostgREST access.

-- Enable RLS on tenant-owned tables
ALTER TABLE organizations ENABLE ROW LEVEL SECURITY;
ALTER TABLE organization_members ENABLE ROW LEVEL SECURITY;
ALTER TABLE workspaces ENABLE ROW LEVEL SECURITY;
ALTER TABLE workspace_members ENABLE ROW LEVEL SECURITY;
ALTER TABLE projects ENABLE ROW LEVEL SECURITY;
ALTER TABLE departments ENABLE ROW LEVEL SECURITY;
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE tasks ENABLE ROW LEVEL SECURITY;
ALTER TABLE task_assignees ENABLE ROW LEVEL SECURITY;
ALTER TABLE task_dependencies ENABLE ROW LEVEL SECURITY;
ALTER TABLE task_blockers ENABLE ROW LEVEL SECURITY;
ALTER TABLE task_evidence ENABLE ROW LEVEL SECURITY;
ALTER TABLE evidence_documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE evidence_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE verification_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE verification_results ENABLE ROW LEVEL SECURITY;
ALTER TABLE verification_reviews ENABLE ROW LEVEL SECURITY;
ALTER TABLE disputes ENABLE ROW LEVEL SECURITY;
ALTER TABLE notifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE activity_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE github_installations ENABLE ROW LEVEL SECURITY;
ALTER TABLE github_integrations ENABLE ROW LEVEL SECURITY;
ALTER TABLE integration_events ENABLE ROW LEVEL SECURITY;

-- Helper: resolve current TaskFlow user id from Supabase Auth JWT `sub`
CREATE OR REPLACE FUNCTION public.taskflow_current_user_id()
RETURNS VARCHAR AS $$
  SELECT id FROM public.users
  WHERE supabase_auth_id = auth.uid()::text
  LIMIT 1;
$$ LANGUAGE sql STABLE SECURITY DEFINER;

-- Users can read their own profile and notifications
CREATE POLICY users_self_select ON users
  FOR SELECT USING (supabase_auth_id = auth.uid()::text);

CREATE POLICY user_profiles_self_all ON user_profiles
  FOR ALL USING (user_id = public.taskflow_current_user_id());

CREATE POLICY notifications_self_select ON notifications
  FOR SELECT USING (user_id = public.taskflow_current_user_id());

CREATE POLICY notifications_self_update ON notifications
  FOR UPDATE USING (user_id = public.taskflow_current_user_id());

-- Organization-scoped read access for active members
CREATE POLICY org_members_read_own_orgs ON organizations
  FOR SELECT USING (
    id IN (
      SELECT organization_id FROM organization_members
      WHERE user_id = public.taskflow_current_user_id()
    )
  );

CREATE POLICY org_member_records_read ON organization_members
  FOR SELECT USING (
    organization_id IN (
      SELECT organization_id FROM organization_members
      WHERE user_id = public.taskflow_current_user_id()
    )
  );

CREATE POLICY workspaces_org_member_read ON workspaces
  FOR SELECT USING (
    organization_id IN (
      SELECT organization_id FROM organization_members
      WHERE user_id = public.taskflow_current_user_id()
    )
  );

CREATE POLICY tasks_org_member_read ON tasks
  FOR SELECT USING (
    organization_id IN (
      SELECT organization_id FROM organization_members
      WHERE user_id = public.taskflow_current_user_id()
    )
  );

-- Note: Deny-by-default applies to all tables without permissive policies for
-- `anon` / `authenticated` roles (including integration_events, activity_logs, etc.).
