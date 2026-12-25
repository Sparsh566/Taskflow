from datetime import datetime, timezone
from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.models.entities import (
    Task, TaskEvidence, EvidenceDocument, EvidenceVersion,
    VerificationReview, User, Notification, ActivityLog
)
from app.models.enums import TaskStatus, VerificationStatus, UserRole, NotificationType
from app.schemas.api_schemas import (
    SubmitEvidenceRequest, TaskEvidenceRead, EvidenceDocumentRead,
    VerificationReviewCreate, VerificationReviewRead, TaskDisputeRequest
)
from app.api.deps import get_current_user, require_manager_or_admin, ensure_task_access, is_task_assignee
from app.services.verification_engine import VerificationEngine
from app.services.notification_service import NotificationService
from app.services.storage_service import (
    StorageService,
    StorageValidationError,
    StorageUnavailableError,
    StorageUploadError,
)

router = APIRouter(prefix="/tasks/{task_id}", tags=["Work Verification"])

@router.post("/submit-evidence", response_model=TaskEvidenceRead, status_code=status.HTTP_201_CREATED)
def submit_evidence(
    task_id: str,
    evidence_in: SubmitEvidenceRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    ensure_task_access(task, current_user, db)

    # Preserve original acceptance criteria text; contributors may only update completion claims.
    if evidence_in.criteria_updates is not None:
        existing_criteria = task.acceptance_criteria or []
        claim_map = {c.id: bool(c.completed) for c in evidence_in.criteria_updates}
        task.acceptance_criteria = [
            {**item, "completed": claim_map.get(item.get("id"), item.get("completed", False))}
            if isinstance(item, dict) else item
            for item in existing_criteria
        ]

    evidence = TaskEvidence(
        task_id=task.id,
        submitter_id=current_user.id,
        submission_notes=evidence_in.submission_notes,
        verification_status=VerificationStatus.UNVERIFIED
    )
    db.add(evidence)
    db.flush()

    for doc in evidence_in.documents:
        ev_doc = EvidenceDocument(
            evidence_id=evidence.id,
            title=doc.title,
            file_type=doc.file_type,
            file_url=doc.file_url,
            file_size_bytes=doc.file_size_bytes,
            checklist_answers=doc.checklist_answers
        )
        db.add(ev_doc)

    task.status = TaskStatus.UNDER_REVIEW
    task.submitted_at = datetime.now(timezone.utc)
    task.updated_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(evidence)

    NotificationService.notify_review_ready(db, task, current_user)
    return evidence

@router.post("/evidence/upload", response_model=EvidenceDocumentRead, status_code=status.HTTP_201_CREATED)
async def upload_evidence_file(
    task_id: str,
    file: UploadFile = File(...),
    title: Optional[str] = Form(None),
    evidence_id: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Uploads a deliverable file to private Supabase Storage with type/size validation,
    SHA-256 integrity hashing, and version history tracking.
    """
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    ensure_task_access(task, current_user, db)

    file_bytes = await file.read()

    if evidence_id:
        evidence = db.query(TaskEvidence).filter(
            TaskEvidence.id == evidence_id,
            TaskEvidence.task_id == task.id,
        ).first()
        if not evidence:
            raise HTTPException(status_code=404, detail="Evidence submission not found")
    else:
        evidence = TaskEvidence(
            task_id=task.id,
            submitter_id=current_user.id,
            submission_notes=f"Uploaded file: {title or file.filename}",
            verification_status=VerificationStatus.UNVERIFIED,
        )
        db.add(evidence)
        db.flush()

    try:
        uploaded = await StorageService.upload_private_file(
            file_bytes=file_bytes,
            filename=file.filename or "evidence",
            content_type=file.content_type or "application/octet-stream",
            organization_id=task.organization_id,
            task_id=task.id,
            evidence_id=evidence.id,
        )
    except StorageValidationError as exc:
        db.rollback()
        raise HTTPException(status_code=exc.status_code, detail=str(exc))
    except StorageUnavailableError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except StorageUploadError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))

    ev_doc = EvidenceDocument(
        evidence_id=evidence.id,
        title=(title or uploaded["filename"]).strip()[:255],
        file_type=uploaded["file_type"],
        file_url=f"/api/v1/tasks/{task.id}/evidence/{evidence.id}/download-url",
        storage_path=uploaded["storage_path"],
        sha256_hash=uploaded["sha256_hash"],
        file_size_bytes=uploaded["file_size_bytes"],
    )
    db.add(ev_doc)
    db.flush()

    # Point canonical file_url to the document-scoped authorized download URL endpoint
    ev_doc.file_url = f"/api/v1/tasks/{task.id}/evidence/{ev_doc.id}/download-url"

    db.add(EvidenceVersion(
        evidence_document_id=ev_doc.id,
        version_number=1,
        storage_path=uploaded["storage_path"],
        sha256_hash=uploaded["sha256_hash"],
        file_size_bytes=uploaded["file_size_bytes"],
        uploaded_by_id=current_user.id,
    ))

    db.add(ActivityLog(
        organization_id=task.organization_id,
        user_id=current_user.id,
        action="evidence_file_uploaded",
        entity_type="evidence_document",
        entity_id=ev_doc.id,
        action_metadata={
            "task_id": task.id,
            "file_type": uploaded["file_type"],
            "file_size_bytes": uploaded["file_size_bytes"],
            "sha256_hash": uploaded["sha256_hash"],
        },
    ))

    db.commit()
    db.refresh(ev_doc)
    return ev_doc

@router.get("/evidence/{document_id}/download-url")
async def get_evidence_download_url(
    task_id: str,
    document_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Issues a short-lived expiring signed download URL after verifying task access.
    """
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    ensure_task_access(task, current_user, db, allow_workspace_members=True)

    doc = (
        db.query(EvidenceDocument)
        .join(TaskEvidence, EvidenceDocument.evidence_id == TaskEvidence.id)
        .filter(EvidenceDocument.id == document_id, TaskEvidence.task_id == task.id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Evidence document not found")

    if not doc.storage_path:
        return {"signed_url": doc.file_url, "expires_in_seconds": None, "storage_provider": "external_link"}

    try:
        signed = await StorageService.create_signed_download_url(doc.storage_path)
    except StorageUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except StorageUploadError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))

    return {**signed, "storage_provider": "supabase_private", "sha256_hash": doc.sha256_hash}

@router.delete("/evidence/{document_id}")
async def delete_evidence_document(
    task_id: str,
    document_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    doc = (
        db.query(EvidenceDocument)
        .join(TaskEvidence, EvidenceDocument.evidence_id == TaskEvidence.id)
        .filter(EvidenceDocument.id == document_id, TaskEvidence.task_id == task.id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Evidence document not found")

    evidence = doc.evidence
    if current_user.role not in (UserRole.ADMIN, UserRole.MANAGER) and evidence.submitter_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not permitted to delete this evidence.")

    if doc.storage_path:
        try:
            await StorageService.delete_file(doc.storage_path)
        except StorageUnavailableError as exc:
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
        except StorageUploadError as exc:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))

    db.delete(doc)
    db.commit()
    return {"status": "deleted", "document_id": document_id}

@router.get("/verification-summary")
def get_verification_summary(
    task_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    ensure_task_access(task, current_user, db, allow_workspace_members=True)

    summary = VerificationEngine.evaluate_task_verification(db, task)
    return summary

@router.post("/review", response_model=VerificationReviewRead, status_code=status.HTTP_201_CREATED)
def review_task_submission(
    task_id: str,
    review_in: VerificationReviewCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager_or_admin)
):
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    # Prohibit self-approval of tasks assigned to the reviewer.
    if is_task_assignee(task, current_user) and current_user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Reviewers cannot approve or reject a task assigned to themselves.",
        )

    summary = VerificationEngine.evaluate_task_verification(db, task)

    review = VerificationReview(
        task_id=task.id,
        evidence_id=review_in.evidence_id,
        reviewer_id=current_user.id,
        verdict=review_in.verdict,
        feedback_notes=review_in.feedback_notes,
        evaluated_github_metrics=summary,
        override_score=review_in.override_score,
        override_reason=review_in.override_reason
    )
    db.add(review)

    now = datetime.now(timezone.utc)
    if review_in.verdict == VerificationStatus.MANAGER_APPROVED:
        task.status = TaskStatus.COMPLETED
        task.completed_at = now
    else:
        task.status = TaskStatus.REJECTED

    task.updated_at = now

    # Log activity
    log = ActivityLog(
        user_id=current_user.id,
        action="review_submitted",
        entity_type="task",
        entity_id=task.id,
        action_metadata={
            "verdict": review_in.verdict.value,
            "has_override": bool(review_in.override_score is not None),
            "override_score": review_in.override_score
        }
    )
    db.add(log)

    db.commit()
    db.refresh(review)

    is_approved = (review_in.verdict == VerificationStatus.MANAGER_APPROVED)
    NotificationService.notify_review_result(db, task, current_user, is_approved, review_in.feedback_notes)
    return review

@router.post("/dispute", response_model=Dict[str, Any])
def dispute_task_score(
    task_id: str,
    dispute_in: TaskDisputeRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    ensure_task_access(task, current_user, db)

    latest_review = db.query(VerificationReview).filter(
        VerificationReview.task_id == task_id
    ).order_by(VerificationReview.reviewed_at.desc()).first()

    now = datetime.now(timezone.utc)
    if latest_review:
        latest_review.is_disputed = True
        latest_review.dispute_reason = dispute_in.dispute_reason
        latest_review.disputed_at = now

    task.status = TaskStatus.UNDER_REVIEW
    task.updated_at = now

    # Create notification for managers / task creator
    target_reviewer_id = latest_review.reviewer_id if latest_review else task.creator_id
    notif = Notification(
        user_id=target_reviewer_id,
        task_id=task.id,
        type=NotificationType.TASK_DISPUTED,
        title="Task Score Disputed",
        message=f"{current_user.full_name} submitted a dispute for '{task.title}': \"{dispute_in.dispute_reason[:120]}\""
    )
    db.add(notif)

    # Activity log
    log = ActivityLog(
        user_id=current_user.id,
        action="score_disputed",
        entity_type="task",
        entity_id=task.id,
        action_metadata={
            "dispute_reason": dispute_in.dispute_reason,
            "evidence_url": dispute_in.additional_evidence_url
        }
    )
    db.add(log)

    db.commit()
    return {
        "success": True,
        "message": "Dispute recorded successfully. Task status moved to Under Review for managerial reassessment.",
        "task_id": task.id
    }
