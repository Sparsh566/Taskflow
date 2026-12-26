import csv
import io
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.models.entities import (
    Task, TaskAssignee, User, Department, VerificationReview, Workspace
)
from app.models.enums import TaskStatus, VerificationStatus, UserRole
from app.schemas.api_schemas import ManagerDashboardMetrics
from app.api.deps import require_manager_or_admin, ensure_workspace_access

router = APIRouter(prefix="/analytics", tags=["Analytics & Reporting"])

@router.get("/dashboard", response_model=ManagerDashboardMetrics)
def get_manager_dashboard(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager_or_admin)
):
    now = datetime.now(timezone.utc)
    tasks = db.query(Task).all()

    total_tasks = len(tasks)
    pending_tasks = sum(1 for t in tasks if t.status == TaskStatus.PENDING)
    in_progress_tasks = sum(1 for t in tasks if t.status == TaskStatus.IN_PROGRESS)
    blocked_tasks = sum(1 for t in tasks if t.status == TaskStatus.BLOCKED)
    under_review_tasks = sum(1 for t in tasks if t.status == TaskStatus.UNDER_REVIEW)
    completed_tasks = sum(1 for t in tasks if t.status == TaskStatus.COMPLETED)
    def check_overdue(t):
        if not t.deadline:
            return False
        dl = t.deadline if t.deadline.tzinfo else t.deadline.replace(tzinfo=timezone.utc)
        return dl < now and t.status not in [TaskStatus.COMPLETED, TaskStatus.UNDER_REVIEW]

    overdue_tasks = sum(1 for t in tasks if check_overdue(t))

    # Verification reviews approval rate
    total_reviews = db.query(VerificationReview).count()
    approved_reviews = db.query(VerificationReview).filter(
        VerificationReview.verdict == VerificationStatus.MANAGER_APPROVED
    ).count()
    approval_rate = (approved_reviews / total_reviews * 100.0) if total_reviews > 0 else 100.0

    # Employee workload
    employees = db.query(User).filter(User.role == UserRole.EMPLOYEE).all()
    workload_data = []
    for emp in employees:
        assigned_count = db.query(TaskAssignee).filter(TaskAssignee.user_id == emp.id).count()
        in_prog = (
            db.query(TaskAssignee)
            .join(Task)
            .filter(TaskAssignee.user_id == emp.id, Task.status == TaskStatus.IN_PROGRESS)
            .count()
        )
        completed = (
            db.query(TaskAssignee)
            .join(Task)
            .filter(TaskAssignee.user_id == emp.id, Task.status == TaskStatus.COMPLETED)
            .count()
        )
        workload_data.append({
            "user_id": emp.id,
            "full_name": emp.full_name,
            "email": emp.email,
            "department": emp.department.name if emp.department else "Unassigned",
            "assigned_tasks": assigned_count,
            "in_progress_tasks": in_prog,
            "completed_tasks": completed
        })

    # Department distribution
    departments = db.query(Department).all()
    dept_distribution = []
    for d in departments:
        # count tasks in this department
        d_tasks = (
            db.query(Task)
            .join(User, Task.creator_id == User.id)
            .filter(User.department_id == d.id)
            .count()
        )
        dept_distribution.append({
            "department_id": d.id,
            "department_name": d.name,
            "code": d.code,
            "task_count": d_tasks
        })

    # Recent activities
    recent_activity = [
        {
            "id": t.id,
            "title": t.title,
            "status": t.status.value,
            "priority": t.priority.value,
            "updated_at": t.updated_at.isoformat() if t.updated_at else t.created_at.isoformat(),
        }
        for t in sorted(tasks, key=lambda x: x.updated_at or x.created_at, reverse=True)[:6]
    ]

    return ManagerDashboardMetrics(
        total_tasks=total_tasks,
        pending_tasks=pending_tasks,
        in_progress_tasks=in_progress_tasks,
        blocked_tasks=blocked_tasks,
        under_review_tasks=under_review_tasks,
        completed_tasks=completed_tasks,
        overdue_tasks=overdue_tasks,
        verification_approval_rate=round(approval_rate, 1),
        workload_by_employee=workload_data,
        department_distribution=dept_distribution,
        recent_activity=recent_activity
    )


@router.get("/workspaces/{workspace_id}/export.csv")
def export_workspace_audit_csv(
    workspace_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager_or_admin),
):
    """
    Exports an auditable workspace CSV report with timestamps, criteria versions,
    evidence counts, and latest human review verdicts (no individual rankings).
    """
    ws = db.query(Workspace).filter(Workspace.id == workspace_id).first()
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found")
    ensure_workspace_access(ws, current_user, db)

    tasks = (
        db.query(Task)
        .filter(Task.workspace_id == workspace_id)
        .order_by(Task.created_at.asc())
        .all()
    )

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow([
        "task_id",
        "title",
        "status",
        "priority",
        "verification_type",
        "criteria_version",
        "evidence_submissions_count",
        "latest_review_verdict",
        "latest_reviewed_at_utc",
        "deadline_utc",
        "completed_at_utc",
        "exported_at_utc",
    ])

    exported_at = datetime.now(timezone.utc).isoformat()
    for t in tasks:
        reviews = sorted(
            t.reviews or [],
            key=lambda r: r.reviewed_at or datetime.min.replace(tzinfo=timezone.utc),
        )
        latest_review = reviews[-1] if reviews else None
        writer.writerow([
            t.id,
            t.title,
            t.status.value if hasattr(t.status, "value") else str(t.status),
            t.priority.value if hasattr(t.priority, "value") else str(t.priority),
            t.verification_type.value
            if hasattr(t.verification_type, "value")
            else str(t.verification_type),
            getattr(t, "criteria_version", 1),
            len(t.evidence_submissions or []),
            latest_review.verdict.value if latest_review else "",
            latest_review.reviewed_at.isoformat()
            if latest_review and latest_review.reviewed_at
            else "",
            t.deadline.isoformat() if t.deadline else "",
            t.completed_at.isoformat() if t.completed_at else "",
            exported_at,
        ])

    buffer.seek(0)
    filename = f"taskflow_audit_{ws.slug}.csv"
    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
