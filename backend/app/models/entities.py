import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Column, String, Text, Boolean, Integer, BigInteger, Numeric, DateTime,
    ForeignKey, Enum as SQLEnum, JSON, UniqueConstraint
)
from sqlalchemy.orm import relationship
from app.core.database import Base
from app.models.enums import (
    UserRole, OrgRole, DepartmentType, TaskPriority, TaskStatus,
    VerificationType, VerificationStatus, NotificationType,
    VerificationDimensionState, DisputeStatus
)

def utcnow():
    return datetime.now(timezone.utc)

def generate_uuid():
    return str(uuid.uuid4())

# --- Multi-Tenancy & Identity ---

class Organization(Base):
    __tablename__ = "organizations"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    name = Column(String(150), nullable=False)
    slug = Column(String(120), unique=True, nullable=False, index=True)
    plan = Column(String(40), default="free", nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
    deleted_at = Column(DateTime(timezone=True), nullable=True)

    members = relationship("OrganizationMember", back_populates="organization", cascade="all, delete-orphan")
    workspaces = relationship("Workspace", back_populates="organization")
    departments = relationship("Department", back_populates="organization")
    projects = relationship("Project", back_populates="organization", cascade="all, delete-orphan")

class OrganizationMember(Base):
    __tablename__ = "organization_members"
    __table_args__ = (
        UniqueConstraint("organization_id", "user_id", name="uq_org_member_org_user"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(SQLEnum(OrgRole), default=OrgRole.CONTRIBUTOR, nullable=False, index=True)
    joined_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    organization = relationship("Organization", back_populates="members")
    user = relationship("User", back_populates="organization_memberships")

class Department(Base):
    __tablename__ = "departments"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True, index=True)
    name = Column(String(100), unique=True, nullable=False)
    code = Column(String(20), unique=True, nullable=False)
    type = Column(SQLEnum(DepartmentType), default=DepartmentType.TECHNICAL, nullable=False)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    organization = relationship("Organization", back_populates="departments")
    users = relationship("User", back_populates="department")
    categories = relationship("TaskCategory", back_populates="department", cascade="all, delete-orphan")

class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True)
    supabase_auth_id = Column(String(64), unique=True, nullable=True, index=True)
    department_id = Column(String(36), ForeignKey("departments.id", ondelete="SET NULL"), nullable=True)
    role = Column(SQLEnum(UserRole), default=UserRole.EMPLOYEE, nullable=False, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(150), nullable=False)
    avatar_url = Column(String(500), nullable=True)
    github_username = Column(String(100), nullable=True, index=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    department = relationship("Department", back_populates="users")
    profile = relationship("UserProfile", uselist=False, back_populates="user", cascade="all, delete-orphan")
    organization_memberships = relationship("OrganizationMember", back_populates="user", cascade="all, delete-orphan")
    created_tasks = relationship("Task", foreign_keys="Task.creator_id", back_populates="creator")
    assigned_tasks = relationship("TaskAssignee", back_populates="user", cascade="all, delete-orphan")
    notifications = relationship("Notification", back_populates="user", cascade="all, delete-orphan")

class UserProfile(Base):
    __tablename__ = "user_profiles"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    job_title = Column(String(120), nullable=True)
    bio = Column(Text, nullable=True)
    timezone = Column(String(64), default="UTC", nullable=False)
    notification_preferences = Column(JSON, default=dict, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user = relationship("User", back_populates="profile")

# --- Workspaces, Projects & Categories ---

class Workspace(Base):
    __tablename__ = "workspaces"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True, index=True)
    name = Column(String(100), nullable=False)
    slug = Column(String(100), unique=True, nullable=False, index=True)
    description = Column(Text, nullable=True)
    icon = Column(String(20), default="🚀", nullable=False)
    repository_url = Column(String(255), nullable=True)
    owner_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
    deleted_at = Column(DateTime(timezone=True), nullable=True)

    organization = relationship("Organization", back_populates="workspaces")
    owner = relationship("User", foreign_keys=[owner_id])
    members = relationship("WorkspaceMember", back_populates="workspace", cascade="all, delete-orphan")
    projects = relationship("Project", back_populates="workspace", cascade="all, delete-orphan")
    tasks = relationship("Task", back_populates="workspace")

class WorkspaceMember(Base):
    __tablename__ = "workspace_members"
    __table_args__ = (
        UniqueConstraint("workspace_id", "user_id", name="uq_workspace_member_ws_user"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(50), default="member", nullable=False)
    joined_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    workspace = relationship("Workspace", back_populates="members")
    user = relationship("User")

class Project(Base):
    __tablename__ = "projects"
    __table_args__ = (
        UniqueConstraint("workspace_id", "slug", name="uq_project_workspace_slug"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(150), nullable=False)
    slug = Column(String(120), nullable=False, index=True)
    description = Column(Text, nullable=True)
    is_archived = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    organization = relationship("Organization", back_populates="projects")
    workspace = relationship("Workspace", back_populates="projects")
    tasks = relationship("Task", back_populates="project")

class TaskCategory(Base):
    __tablename__ = "task_categories"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    department_id = Column(String(36), ForeignKey("departments.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(100), nullable=False)
    default_verification_type = Column(SQLEnum(VerificationType), default=VerificationType.DOCUMENT_DELIVERABLE, nullable=False)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    department = relationship("Department", back_populates="categories")
    tasks = relationship("Task", back_populates="category")

# --- Tasks & Workflow ---

class Task(Base):
    __tablename__ = "tasks"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True, index=True)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True, index=True)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True)
    category_id = Column(String(36), ForeignKey("task_categories.id", ondelete="SET NULL"), nullable=True)
    creator_id = Column(String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)
    priority = Column(SQLEnum(TaskPriority), default=TaskPriority.MEDIUM, nullable=False)
    status = Column(SQLEnum(TaskStatus), default=TaskStatus.PENDING, nullable=False, index=True)
    verification_type = Column(SQLEnum(VerificationType), default=VerificationType.DOCUMENT_DELIVERABLE, nullable=False)
    acceptance_criteria = Column(JSON, default=list, nullable=False)
    criteria_version = Column(Integer, default=1, nullable=False)
    row_version = Column(Integer, default=1, nullable=False)
    deadline = Column(DateTime(timezone=True), nullable=False, index=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    submitted_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
    deleted_at = Column(DateTime(timezone=True), nullable=True)

    creator = relationship("User", foreign_keys=[creator_id], back_populates="created_tasks")
    category = relationship("TaskCategory", back_populates="tasks")
    workspace = relationship("Workspace", back_populates="tasks")
    project = relationship("Project", back_populates="tasks")
    assignees = relationship("TaskAssignee", back_populates="task", cascade="all, delete-orphan")
    blockers = relationship("TaskBlocker", back_populates="task", cascade="all, delete-orphan")
    github_link = relationship("GitHubTaskLink", uselist=False, back_populates="task", cascade="all, delete-orphan")
    evidence_submissions = relationship("TaskEvidence", back_populates="task", cascade="all, delete-orphan")
    reviews = relationship("VerificationReview", back_populates="task", cascade="all, delete-orphan")
    verification_runs = relationship("VerificationRun", back_populates="task", cascade="all, delete-orphan")
    disputes = relationship("Dispute", back_populates="task", cascade="all, delete-orphan")

class TaskAssignee(Base):
    __tablename__ = "task_assignees"
    __table_args__ = (
        UniqueConstraint("task_id", "user_id", name="uq_task_assignee_task_user"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    task_id = Column(String(36), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    assigned_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    task = relationship("Task", back_populates="assignees")
    user = relationship("User", back_populates="assigned_tasks")

class TaskDependency(Base):
    __tablename__ = "task_dependencies"
    __table_args__ = (
        UniqueConstraint("blocking_task_id", "dependent_task_id", name="uq_task_dependency_pair"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    blocking_task_id = Column(String(36), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    dependent_task_id = Column(String(36), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    dependency_type = Column(String(40), default="blocks", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

class TaskBlocker(Base):
    __tablename__ = "task_blockers"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    task_id = Column(String(36), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    reporter_id = Column(String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    reason = Column(Text, nullable=False)
    is_resolved = Column(Boolean, default=False, nullable=False)
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    resolver_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    task = relationship("Task", back_populates="blockers")
    reporter = relationship("User", foreign_keys=[reporter_id])
    resolver = relationship("User", foreign_keys=[resolver_id])

# --- GitHub App & CI Integrations ---

class GitHubInstallation(Base):
    __tablename__ = "github_installations"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    installation_id = Column(BigInteger, unique=True, nullable=False, index=True)
    account_login = Column(String(120), nullable=False)
    account_type = Column(String(40), default="Organization", nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

class GitHubIntegration(Base):
    __tablename__ = "github_integrations"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True, index=True)
    installation_ref_id = Column(String(36), ForeignKey("github_installations.id", ondelete="SET NULL"), nullable=True)
    repo_name = Column(String(200), nullable=False, index=True)
    repo_url = Column(String(500), nullable=False)
    access_token_encrypted = Column(Text, nullable=True)
    webhook_secret = Column(String(255), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    task_links = relationship("GitHubTaskLink", back_populates="integration", cascade="all, delete-orphan")

class GitHubTaskLink(Base):
    __tablename__ = "github_task_links"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    task_id = Column(String(36), ForeignKey("tasks.id", ondelete="CASCADE"), unique=True, nullable=False)
    integration_id = Column(String(36), ForeignKey("github_integrations.id", ondelete="CASCADE"), nullable=False)
    branch_name = Column(String(255), nullable=True)
    expected_pr_number = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    task = relationship("Task", back_populates="github_link")
    integration = relationship("GitHubIntegration", back_populates="task_links")
    commits = relationship("GitHubCommit", back_populates="task_link", cascade="all, delete-orphan")
    pull_requests = relationship("GitHubPullRequest", back_populates="task_link", cascade="all, delete-orphan")

class GitHubCommit(Base):
    __tablename__ = "github_commits"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    task_link_id = Column(String(36), ForeignKey("github_task_links.id", ondelete="CASCADE"), nullable=False, index=True)
    commit_sha = Column(String(40), unique=True, nullable=False)
    commit_message = Column(Text, nullable=False)
    author_github_login = Column(String(100), nullable=True)
    commit_timestamp = Column(DateTime(timezone=True), nullable=False)
    additions = Column(Integer, default=0, nullable=False)
    deletions = Column(Integer, default=0, nullable=False)
    files_changed = Column(Integer, default=0, nullable=False)
    is_simulated = Column(Boolean, default=False, nullable=False)
    raw_diff_summary = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    task_link = relationship("GitHubTaskLink", back_populates="commits")
    analysis = relationship("CommitAnalysis", uselist=False, back_populates="commit", cascade="all, delete-orphan")

class GitHubPullRequest(Base):
    __tablename__ = "github_pull_requests"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    task_link_id = Column(String(36), ForeignKey("github_task_links.id", ondelete="CASCADE"), nullable=False, index=True)
    pr_number = Column(Integer, nullable=False)
    title = Column(String(255), nullable=False)
    state = Column(String(30), nullable=False)
    pr_url = Column(String(500), nullable=False)
    merged_at = Column(DateTime(timezone=True), nullable=True)
    additions = Column(Integer, default=0, nullable=False)
    deletions = Column(Integer, default=0, nullable=False)
    changed_files = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    task_link = relationship("GitHubTaskLink", back_populates="pull_requests")
    ci_checks = relationship("CICheckResult", back_populates="pull_request", cascade="all, delete-orphan")

class CICheckResult(Base):
    __tablename__ = "ci_check_results"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    pull_request_id = Column(String(36), ForeignKey("github_pull_requests.id", ondelete="CASCADE"), nullable=False, index=True)
    check_name = Column(String(200), nullable=False)
    status = Column(String(40), nullable=False)
    conclusion = Column(String(40), nullable=True)
    details_url = Column(String(500), nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    pull_request = relationship("GitHubPullRequest", back_populates="ci_checks")

class IntegrationEvent(Base):
    __tablename__ = "integration_events"
    __table_args__ = (
        UniqueConstraint("provider", "delivery_id", name="uq_integration_event_provider_delivery"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True)
    provider = Column(String(40), nullable=False)
    delivery_id = Column(String(128), nullable=False)
    event_type = Column(String(80), nullable=False)
    payload_hash = Column(String(64), nullable=False)
    status = Column(String(40), default="received", nullable=False)
    error_message = Column(Text, nullable=True)
    processed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

class CommitAnalysis(Base):
    __tablename__ = "commit_analysis"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    commit_id = Column(String(36), ForeignKey("github_commits.id", ondelete="CASCADE"), unique=True, nullable=False)
    is_whitespace_only = Column(Boolean, default=False, nullable=False)
    is_comment_only = Column(Boolean, default=False, nullable=False)
    is_trivial_reformat = Column(Boolean, default=False, nullable=False)
    heuristic_significance_score = Column(Numeric(5, 2), default=100.00, nullable=False)
    risk_flags = Column(JSON, default=list, nullable=False)
    explanation = Column(Text, nullable=True)
    score_breakdown = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    commit = relationship("GitHubCommit", back_populates="analysis")

# --- Evidence, Versioning & Verification Engine ---

class TaskEvidence(Base):
    __tablename__ = "task_evidence"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    task_id = Column(String(36), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    submitter_id = Column(String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    submission_notes = Column(Text, nullable=True)
    verification_status = Column(SQLEnum(VerificationStatus), default=VerificationStatus.UNVERIFIED, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    task = relationship("Task", back_populates="evidence_submissions")
    submitter = relationship("User", foreign_keys=[submitter_id])
    documents = relationship("EvidenceDocument", back_populates="evidence", cascade="all, delete-orphan")
    reviews = relationship("VerificationReview", back_populates="evidence")

class EvidenceDocument(Base):
    __tablename__ = "evidence_documents"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    evidence_id = Column(String(36), ForeignKey("task_evidence.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    file_type = Column(String(50), nullable=False)
    file_url = Column(String(1000), nullable=False)
    storage_path = Column(String(500), nullable=True)
    sha256_hash = Column(String(64), nullable=True)
    file_size_bytes = Column(BigInteger, nullable=True)
    checklist_answers = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    evidence = relationship("TaskEvidence", back_populates="documents")
    versions = relationship("EvidenceVersion", back_populates="document", cascade="all, delete-orphan")

class EvidenceVersion(Base):
    __tablename__ = "evidence_versions"
    __table_args__ = (
        UniqueConstraint("evidence_document_id", "version_number", name="uq_evidence_doc_version"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    evidence_document_id = Column(String(36), ForeignKey("evidence_documents.id", ondelete="CASCADE"), nullable=False, index=True)
    version_number = Column(Integer, nullable=False)
    storage_path = Column(String(500), nullable=False)
    sha256_hash = Column(String(64), nullable=False)
    file_size_bytes = Column(BigInteger, nullable=False)
    uploaded_by_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    document = relationship("EvidenceDocument", back_populates="versions")

class VerificationRun(Base):
    __tablename__ = "verification_runs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True, index=True)
    task_id = Column(String(36), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    triggered_by_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    criteria_version = Column(Integer, default=1, nullable=False)
    overall_state = Column(SQLEnum(VerificationDimensionState), default=VerificationDimensionState.PENDING, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    task = relationship("Task", back_populates="verification_runs")
    results = relationship("VerificationResult", back_populates="run", cascade="all, delete-orphan")

class VerificationResult(Base):
    __tablename__ = "verification_results"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    run_id = Column(String(36), ForeignKey("verification_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    dimension = Column(String(80), nullable=False)
    state = Column(SQLEnum(VerificationDimensionState), default=VerificationDimensionState.UNKNOWN, nullable=False)
    summary = Column(Text, nullable=True)
    evidence_refs = Column(JSON, default=list, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    run = relationship("VerificationRun", back_populates="results")

class VerificationReview(Base):
    __tablename__ = "verification_reviews"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    task_id = Column(String(36), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    evidence_id = Column(String(36), ForeignKey("task_evidence.id", ondelete="SET NULL"), nullable=True)
    reviewer_id = Column(String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    verdict = Column(SQLEnum(VerificationStatus), nullable=False)
    feedback_notes = Column(Text, nullable=True)
    evaluated_github_metrics = Column(JSON, nullable=True)
    override_score = Column(Numeric(5, 2), nullable=True)
    override_reason = Column(Text, nullable=True)
    is_disputed = Column(Boolean, default=False, nullable=False)
    dispute_reason = Column(Text, nullable=True)
    disputed_at = Column(DateTime(timezone=True), nullable=True)
    reviewed_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    task = relationship("Task", back_populates="reviews")
    evidence = relationship("TaskEvidence", back_populates="reviews")
    reviewer = relationship("User", foreign_keys=[reviewer_id])

class Dispute(Base):
    __tablename__ = "disputes"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True, index=True)
    task_id = Column(String(36), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    review_id = Column(String(36), ForeignKey("verification_reviews.id", ondelete="SET NULL"), nullable=True)
    raised_by_id = Column(String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    reason = Column(Text, nullable=False)
    status = Column(SQLEnum(DisputeStatus), default=DisputeStatus.OPEN, nullable=False, index=True)
    resolved_by_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    resolution_notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    resolved_at = Column(DateTime(timezone=True), nullable=True)

    task = relationship("Task", back_populates="disputes")

# --- Notifications, Audit Logs & Messaging ---

class Notification(Base):
    __tablename__ = "notifications"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    task_id = Column(String(36), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=True)
    type = Column(SQLEnum(NotificationType), nullable=False)
    title = Column(String(255), nullable=False)
    message = Column(Text, nullable=False)
    is_read = Column(Boolean, default=False, nullable=False, index=True)
    read_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="notifications")
    task = relationship("Task")

class ActivityLog(Base):
    __tablename__ = "activity_logs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    action = Column(String(100), nullable=False)
    entity_type = Column(String(50), nullable=False, index=True)
    entity_id = Column(String(36), nullable=True, index=True)
    action_metadata = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", foreign_keys=[user_id])

class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    sender_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    receiver_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    channel = Column(String(50), default="direct", nullable=False, index=True)
    message = Column(Text, nullable=False)
    attachment_url = Column(String(500), nullable=True)
    is_read = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    sender = relationship("User", foreign_keys=[sender_id])
    receiver = relationship("User", foreign_keys=[receiver_id])
