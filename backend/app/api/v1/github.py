import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import ensure_task_access, get_current_user, require_admin
from app.core.config import settings
from app.core.database import get_db
from app.models.entities import (
    CommitAnalysis,
    GitHubCommit,
    GitHubInstallation,
    GitHubIntegration,
    GitHubTaskLink,
    IntegrationEvent,
    Task,
    User,
)
from app.schemas.api_schemas import GitHubIntegrationCreate, GitHubIntegrationRead
from app.services.github_service import GitHubService
from app.services.verification_engine import VerificationEngine

router = APIRouter(prefix="/github", tags=["GitHub Integration"])


@router.get("/integrations", response_model=List[GitHubIntegrationRead])
def list_integrations(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return (
        db.query(GitHubIntegration)
        .filter(GitHubIntegration.is_active == True)
        .all()
    )


@router.post(
    "/integrations",
    response_model=GitHubIntegrationRead,
    status_code=status.HTTP_201_CREATED,
)
def create_integration(
    integ_in: GitHubIntegrationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    existing = (
        db.query(GitHubIntegration)
        .filter(GitHubIntegration.repo_name == integ_in.repo_name)
        .first()
    )
    if existing:
        return existing

    integ = GitHubIntegration(
        repo_name=integ_in.repo_name,
        repo_url=integ_in.repo_url,
        webhook_secret=integ_in.webhook_secret,
    )
    db.add(integ)
    db.commit()
    db.refresh(integ)
    return integ


@router.get("/installations")
def list_installations(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    installations = (
        db.query(GitHubInstallation)
        .order_by(GitHubInstallation.created_at.desc())
        .all()
    )
    return [
        {
            "id": inst.id,
            "organization_id": inst.organization_id,
            "installation_id": inst.installation_id,
            "account_login": inst.account_login,
            "account_type": inst.account_type,
            "is_active": inst.is_active,
            "created_at": inst.created_at.isoformat() if inst.created_at else None,
        }
        for inst in installations
    ]


@router.get("/events")
def list_webhook_events(
    limit: int = 50,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    safe_limit = max(1, min(limit, 200))
    events = (
        db.query(IntegrationEvent)
        .filter(IntegrationEvent.provider == "github")
        .order_by(IntegrationEvent.created_at.desc())
        .limit(safe_limit)
        .all()
    )
    return [
        {
            "id": ev.id,
            "delivery_id": ev.delivery_id,
            "event_type": ev.event_type,
            "status": ev.status,
            "payload_hash": ev.payload_hash,
            "error_message": ev.error_message,
            "processed_at": ev.processed_at.isoformat() if ev.processed_at else None,
            "created_at": ev.created_at.isoformat() if ev.created_at else None,
        }
        for ev in events
    ]


@router.post("/sync-commits/{task_id}")
def sync_task_commits(
    task_id: str,
    commits_data: List[Dict[str, Any]],
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Ingests simulated commits for a task (DEMO/DEV ONLY).
    All records are explicitly flagged is_simulated=True.
    """
    if not (settings.is_demo or settings.ENVIRONMENT == "development"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Simulated commit sync is disabled in this environment.",
        )

    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    ensure_task_access(task, current_user, db)

    if not task.github_link:
        integration = db.query(GitHubIntegration).first()
        if not integration:
            integration = GitHubIntegration(
                repo_name="taskflow-org/demo-sandbox",
                repo_url="https://github.com/taskflow-org/demo-sandbox",
            )
            db.add(integration)
            db.flush()
        task_link = GitHubTaskLink(
            task_id=task.id,
            integration_id=integration.id,
            branch_name=f"feat/task-{task.id[:6]}",
        )
        db.add(task_link)
        db.flush()
    else:
        task_link = task.github_link

    saved_commits = []
    for c_data in commits_data:
        sha = c_data.get("commit_sha") or f"sim-{uuid.uuid4().hex[:12]}"
        msg = c_data.get("commit_message", "simulated commit")
        additions = int(c_data.get("additions", 10))
        deletions = int(c_data.get("deletions", 2))
        files_changed = int(c_data.get("files_changed", 1))
        diff_summary = c_data.get("raw_diff_summary")

        analysis_result = VerificationEngine.analyze_commit_diff(
            commit_message=msg,
            additions=additions,
            deletions=deletions,
            files_changed=files_changed,
            raw_diff_summary=diff_summary,
        )

        commit = GitHubCommit(
            task_link_id=task_link.id,
            commit_sha=sha[:40],
            commit_message=msg,
            author_github_login=c_data.get(
                "author_github_login", current_user.github_username or "demo-user"
            ),
            commit_timestamp=datetime.now(timezone.utc),
            additions=additions,
            deletions=deletions,
            files_changed=files_changed,
            is_simulated=True,
            raw_diff_summary=diff_summary,
        )
        db.add(commit)
        db.flush()

        db.add(
            CommitAnalysis(
                commit_id=commit.id,
                is_whitespace_only=analysis_result["is_whitespace_only"],
                is_comment_only=analysis_result["is_comment_only"],
                is_trivial_reformat=analysis_result["is_trivial_reformat"],
                heuristic_significance_score=analysis_result[
                    "heuristic_significance_score"
                ],
                risk_flags=analysis_result["risk_flags"],
                explanation=analysis_result.get("explanation"),
                score_breakdown=analysis_result.get("score_breakdown"),
            )
        )
        saved_commits.append(commit.id)

    db.commit()
    return {
        "status": "success",
        "is_simulated": True,
        "commits_processed": len(saved_commits),
    }


@router.post("/webhook")
async def github_webhook(request: Request, db: Session = Depends(get_db)):
    """
    Production GitHub App webhook handler with HMAC SHA-256 verification
    and delivery-ID replay protection.
    """
    secret = settings.GITHUB_WEBHOOK_SECRET
    if not secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GitHub webhook secret is not configured.",
        )

    raw_body = await request.body()
    signature_header = request.headers.get("X-Hub-Signature-256", "")
    if not GitHubService.verify_webhook_signature(raw_body, signature_header, secret):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid webhook signature.",
        )

    event_type = request.headers.get("X-GitHub-Event", "unknown")
    delivery_id = request.headers.get("X-GitHub-Delivery")
    if not delivery_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing X-GitHub-Delivery header.",
        )

    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid JSON webhook payload.",
        )

    return GitHubService.process_webhook_event(
        db=db,
        event_type=event_type,
        delivery_id=delivery_id,
        raw_body=raw_body,
        payload=payload,
    )
