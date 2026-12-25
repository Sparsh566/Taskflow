import hashlib
import hmac
import logging
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import httpx
import jwt
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import (
    ActivityLog,
    CICheckResult,
    CommitAnalysis,
    GitHubCommit,
    GitHubInstallation,
    GitHubIntegration,
    GitHubPullRequest,
    GitHubTaskLink,
    IntegrationEvent,
)
from app.services.verification_engine import VerificationEngine

logger = logging.getLogger("taskflow.github")


class GitHubAppConfigError(Exception):
    """Raised when GitHub App credentials are not configured."""


def _parse_iso_ts(value: Optional[str]) -> datetime:
    if not value:
        return datetime.now(timezone.utc)
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return datetime.now(timezone.utc)


class GitHubService:
    """
    Production GitHub App integration and HMAC-verified webhook ingestion service.
    Uses constant-time signature validation, delivery-ID deduplication, and
    strict separation between genuine GitHub events and simulated demo commits.
    """

    @staticmethod
    def verify_webhook_signature(raw_body: bytes, signature_header: str, secret: str) -> bool:
        if not secret or not signature_header:
            return False
        expected = "sha256=" + hmac.new(
            secret.encode("utf-8"), raw_body, hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(signature_header, expected)

    @staticmethod
    def compute_payload_hash(raw_body: bytes) -> str:
        return hashlib.sha256(raw_body).hexdigest()

    @classmethod
    def create_app_jwt(cls) -> str:
        if not settings.GITHUB_APP_ID or not settings.GITHUB_APP_PRIVATE_KEY:
            raise GitHubAppConfigError(
                "GitHub App credentials (GITHUB_APP_ID, GITHUB_APP_PRIVATE_KEY) are not configured."
            )
        now = int(time.time())
        private_key = settings.GITHUB_APP_PRIVATE_KEY.replace("\\n", "\n")
        payload = {
            "iat": now - 60,
            "exp": now + 540,  # 9 minutes (GitHub max is 10m)
            "iss": str(settings.GITHUB_APP_ID),
        }
        return jwt.encode(payload, private_key, algorithm="RS256")

    @classmethod
    async def get_installation_token(cls, installation_id: int) -> str:
        app_jwt = cls.create_app_jwt()
        url = (
            f"{settings.GITHUB_API_BASE_URL.rstrip('/')}"
            f"/app/installations/{installation_id}/access_tokens"
        )
        headers = {
            "Authorization": f"Bearer {app_jwt}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(url, headers=headers)
            resp.raise_for_status()
            token = resp.json().get("token")
            if not token:
                raise RuntimeError("GitHub did not return an installation access token.")
            return token

    @classmethod
    def process_webhook_event(
        cls,
        db: Session,
        event_type: str,
        delivery_id: str,
        raw_body: bytes,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        # Replay protection / delivery deduplication
        existing = (
            db.query(IntegrationEvent)
            .filter(
                IntegrationEvent.provider == "github",
                IntegrationEvent.delivery_id == delivery_id,
            )
            .first()
        )
        if existing:
            return {
                "status": "duplicate",
                "event": event_type,
                "delivery_id": delivery_id,
            }

        event_record = IntegrationEvent(
            provider="github",
            delivery_id=delivery_id,
            event_type=event_type,
            payload_hash=cls.compute_payload_hash(raw_body),
            status="processing",
        )
        db.add(event_record)
        db.flush()

        try:
            if event_type == "push":
                result = cls._handle_push(db, payload)
            elif event_type == "pull_request":
                result = cls._handle_pull_request(db, payload)
            elif event_type == "pull_request_review":
                result = cls._handle_pull_request_review(db, payload)
            elif event_type in ("check_run", "check_suite"):
                result = cls._handle_check_run(db, payload)
            elif event_type == "workflow_run":
                result = cls._handle_workflow_run(db, payload)
            elif event_type in ("installation", "installation_repositories"):
                result = cls._handle_installation(db, event_type, payload)
            else:
                result = {"handled": False, "reason": f"Ignored event '{event_type}'"}

            event_record.status = "processed"
            event_record.processed_at = datetime.now(timezone.utc)
            db.commit()
            return {
                "status": "processed",
                "event": event_type,
                "delivery_id": delivery_id,
                **result,
            }
        except Exception as exc:
            logger.exception("GitHub webhook processing error for %s (%s)", event_type, delivery_id)
            event_record.status = "failed"
            event_record.error_message = str(exc)[:500]
            event_record.processed_at = datetime.now(timezone.utc)
            db.commit()
            raise

    @classmethod
    def _find_matching_task_links(
        cls, db: Session, repo_full_name: str, branch_name: Optional[str] = None
    ) -> List[GitHubTaskLink]:
        query = (
            db.query(GitHubTaskLink)
            .join(GitHubIntegration, GitHubTaskLink.integration_id == GitHubIntegration.id)
            .filter(GitHubIntegration.repo_name == repo_full_name)
        )
        if branch_name:
            query = query.filter(GitHubTaskLink.branch_name == branch_name)
        return query.all()

    @classmethod
    def _handle_push(cls, db: Session, payload: Dict[str, Any]) -> Dict[str, Any]:
        repo_name = (payload.get("repository") or {}).get("full_name", "")
        ref = payload.get("ref", "")
        branch = ref.removeprefix("refs/heads/") if ref.startswith("refs/heads/") else ref
        commits = payload.get("commits") or []

        links = cls._find_matching_task_links(db, repo_name, branch)
        if not links:
            return {"commits_ingested": 0, "matched_tasks": 0}

        ingested = 0
        for link in links:
            for c in commits:
                sha = c.get("id")
                if not sha:
                    continue
                if db.query(GitHubCommit).filter(GitHubCommit.commit_sha == sha).first():
                    continue
                added_files = c.get("added") or []
                modified_files = c.get("modified") or []
                removed_files = c.get("removed") or []
                files_changed = len(set(added_files + modified_files + removed_files))
                msg = c.get("message") or ""
                author_login = (c.get("author") or {}).get("username") or (
                    c.get("author") or {}
                ).get("name")

                commit = GitHubCommit(
                    task_link_id=link.id,
                    commit_sha=sha[:40],
                    commit_message=msg,
                    author_github_login=author_login,
                    commit_timestamp=_parse_iso_ts(c.get("timestamp")),
                    additions=0,
                    deletions=0,
                    files_changed=files_changed,
                    is_simulated=False,
                )
                db.add(commit)
                db.flush()

                analysis_result = VerificationEngine.analyze_commit_diff(
                    commit_message=msg,
                    additions=0,
                    deletions=0,
                    files_changed=files_changed,
                )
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
                ingested += 1

        return {"commits_ingested": ingested, "matched_tasks": len(links)}

    @classmethod
    def _handle_pull_request(cls, db: Session, payload: Dict[str, Any]) -> Dict[str, Any]:
        repo_name = (payload.get("repository") or {}).get("full_name", "")
        pr = payload.get("pull_request") or {}
        pr_number = pr.get("number")
        head_branch = (pr.get("head") or {}).get("ref")
        if not pr_number:
            return {"updated_prs": 0}

        links = cls._find_matching_task_links(db, repo_name, head_branch)
        if not links:
            links = (
                db.query(GitHubTaskLink)
                .join(GitHubIntegration, GitHubTaskLink.integration_id == GitHubIntegration.id)
                .filter(
                    GitHubIntegration.repo_name == repo_name,
                    GitHubTaskLink.expected_pr_number == pr_number,
                )
                .all()
            )

        state = "merged" if pr.get("merged") else (pr.get("state") or "open")
        merged_at = _parse_iso_ts(pr.get("merged_at")) if pr.get("merged_at") else None
        updated = 0

        for link in links:
            existing_pr = (
                db.query(GitHubPullRequest)
                .filter(
                    GitHubPullRequest.task_link_id == link.id,
                    GitHubPullRequest.pr_number == pr_number,
                )
                .first()
            )
            if existing_pr:
                existing_pr.title = (pr.get("title") or existing_pr.title)[:255]
                existing_pr.state = state
                existing_pr.pr_url = (pr.get("html_url") or existing_pr.pr_url)[:500]
                existing_pr.merged_at = merged_at
                existing_pr.additions = int(pr.get("additions") or 0)
                existing_pr.deletions = int(pr.get("deletions") or 0)
                existing_pr.changed_files = int(pr.get("changed_files") or 0)
            else:
                db.add(
                    GitHubPullRequest(
                        task_link_id=link.id,
                        pr_number=pr_number,
                        title=(pr.get("title") or f"PR #{pr_number}")[:255],
                        state=state,
                        pr_url=(pr.get("html_url") or "")[:500],
                        merged_at=merged_at,
                        additions=int(pr.get("additions") or 0),
                        deletions=int(pr.get("deletions") or 0),
                        changed_files=int(pr.get("changed_files") or 0),
                    )
                )
            updated += 1

        return {"updated_prs": updated, "pr_number": pr_number, "pr_state": state}

    @classmethod
    def _handle_pull_request_review(
        cls, db: Session, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        repo_name = (payload.get("repository") or {}).get("full_name", "")
        pr_number = (payload.get("pull_request") or {}).get("number")
        review = payload.get("review") or {}
        reviewer_login = (review.get("user") or {}).get("login")
        review_state = review.get("state")

        db.add(
            ActivityLog(
                action="github_pr_review",
                entity_type="github_pull_request",
                action_metadata={
                    "repo": repo_name,
                    "pr_number": pr_number,
                    "reviewer": reviewer_login,
                    "state": review_state,
                },
            )
        )
        return {"review_state": review_state, "pr_number": pr_number}

    @classmethod
    def _handle_check_run(cls, db: Session, payload: Dict[str, Any]) -> Dict[str, Any]:
        check = payload.get("check_run") or payload.get("check_suite") or {}
        prs = check.get("pull_requests") or []
        repo_name = (payload.get("repository") or {}).get("full_name", "")
        check_name = (check.get("name") or "GitHub Check")[:200]
        check_status = (check.get("status") or "queued")[:40]
        conclusion = check.get("conclusion")
        details_url = check.get("details_url") or check.get("html_url")

        recorded = 0
        for pr_ref in prs:
            pr_number = pr_ref.get("number")
            if not pr_number:
                continue
            matching_prs = (
                db.query(GitHubPullRequest)
                .join(GitHubTaskLink, GitHubPullRequest.task_link_id == GitHubTaskLink.id)
                .join(GitHubIntegration, GitHubTaskLink.integration_id == GitHubIntegration.id)
                .filter(
                    GitHubIntegration.repo_name == repo_name,
                    GitHubPullRequest.pr_number == pr_number,
                )
                .all()
            )
            for db_pr in matching_prs:
                db.add(
                    CICheckResult(
                        pull_request_id=db_pr.id,
                        check_name=check_name,
                        status=check_status,
                        conclusion=conclusion,
                        details_url=details_url,
                        started_at=_parse_iso_ts(check.get("started_at"))
                        if check.get("started_at")
                        else None,
                        completed_at=_parse_iso_ts(check.get("completed_at"))
                        if check.get("completed_at")
                        else None,
                    )
                )
                recorded += 1

        return {"checks_recorded": recorded}

    @classmethod
    def _handle_workflow_run(cls, db: Session, payload: Dict[str, Any]) -> Dict[str, Any]:
        wf = payload.get("workflow_run") or {}
        repo_name = (payload.get("repository") or {}).get("full_name", "")
        prs = wf.get("pull_requests") or []
        name = (wf.get("name") or "GitHub Actions Workflow")[:200]
        wf_status = (wf.get("status") or "queued")[:40]
        conclusion = wf.get("conclusion")
        html_url = wf.get("html_url")

        recorded = 0
        for pr_ref in prs:
            pr_number = pr_ref.get("number")
            if not pr_number:
                continue
            matching_prs = (
                db.query(GitHubPullRequest)
                .join(GitHubTaskLink, GitHubPullRequest.task_link_id == GitHubTaskLink.id)
                .join(GitHubIntegration, GitHubTaskLink.integration_id == GitHubIntegration.id)
                .filter(
                    GitHubIntegration.repo_name == repo_name,
                    GitHubPullRequest.pr_number == pr_number,
                )
                .all()
            )
            for db_pr in matching_prs:
                db.add(
                    CICheckResult(
                        pull_request_id=db_pr.id,
                        check_name=name,
                        status=wf_status,
                        conclusion=conclusion,
                        details_url=html_url,
                    )
                )
                recorded += 1

        return {"workflow_checks_recorded": recorded}

    @classmethod
    def _handle_installation(
        cls, db: Session, event_type: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        action = payload.get("action")
        inst = payload.get("installation") or {}
        inst_id = inst.get("id")
        if not inst_id:
            return {"installation_updated": False}

        account = inst.get("account") or {}
        account_login = account.get("login") or "unknown"
        account_type = account.get("type") or "Organization"

        db_inst = (
            db.query(GitHubInstallation)
            .filter(GitHubInstallation.installation_id == int(inst_id))
            .first()
        )
        if db_inst:
            db_inst.is_active = action not in ("deleted", "suspend")
            db_inst.account_login = account_login
            db_inst.updated_at = datetime.now(timezone.utc)
        else:
            # Note: org association is completed via admin onboarding flow when unassigned.
            logger.info(
                "Received GitHub App %s (%s) for installation_id=%s (%s)",
                event_type,
                action,
                inst_id,
                account_login,
            )

        return {"installation_id": inst_id, "action": action}
