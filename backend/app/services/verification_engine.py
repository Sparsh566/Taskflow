import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.entities import Task
from app.models.enums import (
    VerificationDimensionState,
    VerificationStatus,
    VerificationType,
)
from app.services.ai_verification_service import AIVerificationService

_PLACEHOLDER_PATTERNS = [
    r"\bTODO\b",
    r"\bFIXME\b",
    r"\bXXX\b",
    r"\bpass\s*$",
    r"NotImplementedError",
]


class VerificationEngine:
    """
    Evidence-First Work Verification Engine.

    Evaluates 10 explicit verification dimensions using genuine artifacts only.
    Never fabricates CI test counts, durations, reviewer names, approval counts,
    or AI confidence percentages. Missing evidence never verifies.
    """

    @staticmethod
    def classify_change_advisory(
        commit_message: str,
        additions: int,
        deletions: int,
        files_changed: int,
        raw_diff_summary: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """
        Non-punitive advisory classifier recognizing meaningful small fixes,
        documentation changes, deletions, tests, config updates, and placeholders.
        """
        lower_msg = (commit_message or "").strip().lower()
        labels: List[str] = []
        total_delta = additions + deletions

        if total_delta == 0:
            labels.append("empty_change")
        elif total_delta <= 5:
            labels.append("small_targeted_change")

        if deletions > 0 and additions == 0:
            labels.append("deletion_or_cleanup")
        if re.match(r"^(docs?|documentation)\b", lower_msg):
            labels.append("documentation_change")
        if re.match(r"^test\b", lower_msg):
            labels.append("test_only_change")
        if re.match(r"^refactor\b", lower_msg):
            labels.append("refactoring")
        if re.match(r"^(chore|build|ci|deps)\b", lower_msg):
            labels.append("config_or_dependency_change")
        if re.match(r"^style\b", lower_msg):
            labels.append("formatting_change")
        if re.match(r"^fix\b", lower_msg) and total_delta <= 10:
            labels.append("meaningful_small_fix_candidate")

        has_placeholder = False
        if raw_diff_summary:
            for f in raw_diff_summary:
                patch = f.get("patch", "")
                for line in patch.split("\n"):
                    if line.startswith("+") and not line.startswith("+++"):
                        text = line[1:]
                        if any(re.search(pat, text) for pat in _PLACEHOLDER_PATTERNS):
                            has_placeholder = True
                            break
        if has_placeholder:
            labels.append("potential_placeholder")

        return {
            "advisory_only": True,
            "labels": labels or ["general_code_change"],
            "has_placeholder_markers": has_placeholder,
            "note": (
                "Small commits, deletions, and documentation changes are not "
                "inherently low-value; reviewers should assess functional impact."
            ),
        }

    @staticmethod
    def analyze_commit_diff(
        commit_message: str,
        additions: int,
        deletions: int,
        files_changed: int,
        raw_diff_summary: List[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Advisory heuristic diff analysis retained for backward compatibility.
        Must NOT be treated as an objective measure of employee productivity.
        """
        risk_flags: List[str] = []
        is_whitespace_only = False
        is_comment_only = False
        is_trivial_reformat = False
        score = 100.0
        breakdown: List[Dict[str, Any]] = [
            {
                "factor": "Baseline Commit Score",
                "delta": 100.0,
                "category": "base",
                "detail": "Advisory baseline prior to diff heuristic checks.",
            }
        ]

        lower_msg = commit_message.strip().lower()
        trivial_patterns = [
            r"^update$",
            r"^fix$",
            r"^wip$",
            r"^test$",
            r"^typo$",
            r"^\.$",
            r"^changes?$",
        ]
        for pat in trivial_patterns:
            if re.match(pat, lower_msg):
                risk_flags.append("trivial_commit_message")
                score -= 15.0
                breakdown.append({
                    "factor": "Low-Information Commit Message",
                    "delta": -15.0,
                    "category": "penalty",
                    "detail": f"Commit message '{commit_message}' lacks context.",
                })
                break

        total_delta = additions + deletions
        if total_delta == 0:
            risk_flags.append("empty_commit")
            score = 10.0
            is_trivial_reformat = True
            breakdown.append({
                "factor": "Zero Line Delta",
                "delta": -90.0,
                "category": "penalty",
                "detail": "Commit contains 0 additions and 0 deletions.",
            })
        elif total_delta <= 2:
            risk_flags.append("micro_change")
            score -= 10.0
            breakdown.append({
                "factor": "Micro-Change Delta",
                "delta": -10.0,
                "category": "penalty",
                "detail": f"Total line delta is {total_delta} lines (advisory flag only).",
            })

        total_whitespace_lines = 0
        total_comment_lines = 0
        total_code_lines = 0

        if raw_diff_summary:
            for f in raw_diff_summary:
                patch = f.get("patch", "")
                if not patch:
                    continue
                for line in patch.split("\n"):
                    if line.startswith("+") and not line.startswith("+++"):
                        stripped = line[1:].strip()
                        if not stripped:
                            total_whitespace_lines += 1
                        elif stripped.startswith(("//", "#", "/*", "*", "<!--")):
                            total_comment_lines += 1
                        else:
                            total_code_lines += 1

            total_added = total_whitespace_lines + total_comment_lines + total_code_lines
            if total_added > 0:
                ws_ratio = total_whitespace_lines / total_added
                comment_ratio = (total_whitespace_lines + total_comment_lines) / total_added
                if ws_ratio > 0.85:
                    is_whitespace_only = True
                    risk_flags.append("excessive_whitespace_churn")
                    score -= 40.0
                    breakdown.append({
                        "factor": "Excessive Whitespace Churn",
                        "delta": -40.0,
                        "category": "penalty",
                        "detail": f"{int(ws_ratio * 100)}% of added lines are whitespace.",
                    })
                elif comment_ratio > 0.85:
                    is_comment_only = True
                    risk_flags.append("predominantly_comment_changes")
                    score -= 25.0
                    breakdown.append({
                        "factor": "Predominantly Comment Churn",
                        "delta": -25.0,
                        "category": "penalty",
                        "detail": f"{int(comment_ratio * 100)}% of added lines are comments.",
                    })
                elif total_code_lines > 0:
                    breakdown.append({
                        "factor": "Functional Code Additions",
                        "delta": 0.0,
                        "category": "positive",
                        "detail": f"{total_code_lines} non-comment lines across {files_changed} file(s).",
                    })

        if additions > 50 and additions == deletions:
            is_trivial_reformat = True
            risk_flags.append("probable_autoformatter_churn")
            score -= 20.0
            breakdown.append({
                "factor": "Probable Autoformatter Run",
                "delta": -20.0,
                "category": "penalty",
                "detail": f"Equal adds and deletes ({additions} lines) may indicate formatting.",
            })

        final_score = max(5.0, min(100.0, score))
        penalties = [b for b in breakdown if b["category"] == "penalty"]
        if not penalties:
            explanation = (
                f"Advisory signal: commit (+{additions}/-{deletions}) has clear intent."
            )
        else:
            reasons = "; ".join([f"{p['factor']} ({p['delta']} pts)" for p in penalties])
            explanation = f"Advisory heuristic score {round(final_score, 1)}/100: {reasons}."

        advisory = VerificationEngine.classify_change_advisory(
            commit_message=commit_message,
            additions=additions,
            deletions=deletions,
            files_changed=files_changed,
            raw_diff_summary=raw_diff_summary,
        )

        return {
            "advisory_only": True,
            "is_whitespace_only": is_whitespace_only,
            "is_comment_only": is_comment_only,
            "is_trivial_reformat": is_trivial_reformat,
            "heuristic_significance_score": round(final_score, 2),
            "risk_flags": risk_flags,
            "score_breakdown": breakdown,
            "explanation": explanation,
            "change_classification": advisory,
        }

    @staticmethod
    def _evaluate_ci_signals(task: Task) -> Dict[str, Any]:
        """Reads genuine CICheckResult records from linked PRs; never fabricates counts."""
        prs = (
            getattr(task.github_link, "pull_requests", None)
            if getattr(task, "github_link", None)
            else None
        ) or []
        all_checks = []
        for pr in prs:
            checks = getattr(pr, "ci_checks", None)
            if isinstance(checks, (list, tuple)):
                all_checks.extend(checks)

        if not all_checks:
            return {
                "ci_status": VerificationDimensionState.UNKNOWN.value,
                "tests_status": VerificationDimensionState.UNKNOWN.value,
                "ci_summary": {
                    "provider": "GitHub Actions",
                    "checks_total": 0,
                    "checks_passed": 0,
                    "checks_failed": 0,
                    "checks_pending": 0,
                    "note": "No genuine CI check results have been ingested yet.",
                },
            }

        passed = sum(1 for c in all_checks if getattr(c, "conclusion", None) == "success")
        failed = sum(
            1
            for c in all_checks
            if getattr(c, "conclusion", None) in ("failure", "timed_out", "cancelled")
        )
        pending = sum(
            1
            for c in all_checks
            if getattr(c, "status", None) in ("queued", "in_progress")
            or getattr(c, "conclusion", None) is None
        )

        if failed > 0:
            ci_state = VerificationDimensionState.FAILED.value
        elif pending > 0:
            ci_state = VerificationDimensionState.PENDING.value
        elif passed > 0:
            ci_state = VerificationDimensionState.VERIFIED.value
        else:
            ci_state = VerificationDimensionState.UNKNOWN.value

        test_checks = [
            c
            for c in all_checks
            if "test" in (getattr(c, "check_name", "") or "").lower()
            or "pytest" in (getattr(c, "check_name", "") or "").lower()
        ]
        if not test_checks:
            tests_state = VerificationDimensionState.UNKNOWN.value
        elif any(getattr(c, "conclusion", None) in ("failure", "timed_out") for c in test_checks):
            tests_state = VerificationDimensionState.FAILED.value
        elif all(getattr(c, "conclusion", None) == "success" for c in test_checks):
            tests_state = VerificationDimensionState.VERIFIED.value
        else:
            tests_state = VerificationDimensionState.PENDING.value

        return {
            "ci_status": ci_state,
            "tests_status": tests_state,
            "ci_summary": {
                "provider": "GitHub Actions",
                "checks_total": len(all_checks),
                "checks_passed": passed,
                "checks_failed": failed,
                "checks_pending": pending,
            },
        }

    @staticmethod
    def evaluate_task_verification(db: Session, task: Task) -> Dict[str, Any]:
        """
        Evaluates a task across 10 explicit evidence-first dimensions.
        Missing evidence never yields a verified outcome.
        """
        technical_summary: Dict[str, Any] = {}
        non_technical_summary: Dict[str, Any] = {}
        flags: List[str] = []
        overall_score = 100.0
        score_breakdown: List[Dict[str, Any]] = [
            {
                "factor": "Starting Trust Baseline",
                "delta": 100.0,
                "category": "base",
                "detail": "Advisory baseline score (not a productivity rating).",
            }
        ]
        improvement_tips: List[str] = []

        # --- Technical evidence ---
        github_link = getattr(task, "github_link", None)
        commits = (getattr(github_link, "commits", None) or []) if github_link else []
        prs = (getattr(github_link, "pull_requests", None) or []) if github_link else []
        genuine_commits = [c for c in commits if not getattr(c, "is_simulated", False)]

        if github_link:
            total_commits = len(commits)
            total_additions = sum(c.additions for c in commits)
            total_deletions = sum(c.deletions for c in commits)
            total_files = sum(c.files_changed for c in commits)

            if total_commits == 0:
                flags.append("no_commits_recorded")
                overall_score -= 50.0
                avg_commit_score = 0.0
                score_breakdown.append({
                    "factor": "Missing GitHub Commits",
                    "delta": -50.0,
                    "category": "penalty",
                    "detail": f"No commits recorded on branch '{github_link.branch_name}'.",
                })
                improvement_tips.append("Push commits to the linked GitHub branch.")
            else:
                commit_scores = []
                for c in commits:
                    if c.analysis:
                        commit_scores.append(float(c.analysis.heuristic_significance_score))
                        flags.extend(c.analysis.risk_flags)
                avg_commit_score = (
                    sum(commit_scores) / len(commit_scores) if commit_scores else 70.0
                )
                commit_impact = round((avg_commit_score - 100.0) / 2.0, 1)
                overall_score = (overall_score + avg_commit_score) / 2.0
                if commit_impact < 0:
                    score_breakdown.append({
                        "factor": "Commit Quality Advisory Flags",
                        "delta": commit_impact,
                        "category": "penalty",
                        "detail": (
                            f"Advisory heuristic avg across {total_commits} commit(s) "
                            f"is {round(avg_commit_score, 1)}/100."
                        ),
                    })
                    improvement_tips.append("Add clear commit rationale and supporting tests.")
                else:
                    score_breakdown.append({
                        "factor": "High-Quality Git History",
                        "delta": 0.0,
                        "category": "positive",
                        "detail": f"{total_commits} commit(s) analyzed (avg {round(avg_commit_score, 1)}/100).",
                    })

            technical_summary = {
                "branch_name": github_link.branch_name,
                "total_commits": total_commits,
                "genuine_commits": len(genuine_commits),
                "simulated_commits": total_commits - len(genuine_commits),
                "total_additions": total_additions,
                "total_deletions": total_deletions,
                "total_files_changed": total_files,
                "pull_requests_count": len(prs),
                "prs_merged": len([p for p in prs if getattr(p, "state", None) == "merged"]),
                "avg_commit_significance_score": round(avg_commit_score, 2),
            }

        # --- Deliverable evidence ---
        submissions = getattr(task, "evidence_submissions", None) or []
        latest_evidence = submissions[-1] if submissions else None
        if latest_evidence:
            docs = getattr(latest_evidence, "documents", None) or []
            docs_count = len(docs)
            checklist_items = 0
            checklist_completed = 0
            for doc in docs:
                answers = getattr(doc, "checklist_answers", None)
                if answers:
                    for _, val in answers.items():
                        checklist_items += 1
                        if val is True:
                            checklist_completed += 1

            non_technical_summary = {
                "evidence_id": latest_evidence.id,
                "submission_notes": latest_evidence.submission_notes,
                "submitted_at": (
                    latest_evidence.created_at.isoformat()
                    if getattr(latest_evidence, "created_at", None)
                    else None
                ),
                "documents_count": docs_count,
                "checklist_completed": checklist_completed,
                "checklist_total": checklist_items,
            }
            score_breakdown.append({
                "factor": "Deliverable Evidence Attached",
                "delta": 0.0,
                "category": "positive",
                "detail": (
                    f"Attached {docs_count} document(s) and "
                    f"{checklist_completed}/{checklist_items} checklist item(s)."
                ),
            })
        else:
            if task.verification_type in [
                VerificationType.DOCUMENT_DELIVERABLE,
                VerificationType.CHECKLIST,
            ]:
                flags.append("missing_evidence_submission")
                overall_score -= 40.0
                score_breakdown.append({
                    "factor": "Missing Deliverable Evidence",
                    "delta": -40.0,
                    "category": "penalty",
                    "detail": "No documents or checklists were attached.",
                })
                improvement_tips.append("Upload deliverable evidence and complete the checklist.")

        # --- Acceptance Criteria ---
        criteria = task.acceptance_criteria or []
        completed_criteria = [
            c for c in criteria if isinstance(c, dict) and c.get("completed", False)
        ]
        criteria_completion_rate = (
            len(completed_criteria) / len(criteria) if criteria else 1.0
        )

        if criteria:
            if criteria_completion_rate < 1.0:
                pct = int(criteria_completion_rate * 100)
                flags.append(f"acceptance_criteria_incomplete_{pct}pct")
                criteria_penalty = round((1.0 - criteria_completion_rate) * 30.0, 1)
                overall_score -= criteria_penalty
                score_breakdown.append({
                    "factor": "Acceptance Criteria Incomplete",
                    "delta": -criteria_penalty,
                    "category": "penalty",
                    "detail": f"{len(completed_criteria)} of {len(criteria)} claimed complete ({pct}%).",
                })
                improvement_tips.append(
                    f"Complete the remaining {len(criteria) - len(completed_criteria)} criteria item(s)."
                )
            else:
                score_breakdown.append({
                    "factor": "All Acceptance Criteria Satisfied",
                    "delta": 0.0,
                    "category": "positive",
                    "detail": f"All {len(criteria)} acceptance criteria marked complete.",
                })

        final_score = max(0.0, min(100.0, round(overall_score, 2)))
        if final_score >= 80.0:
            tier_label = "Excellent"
        elif final_score >= 60.0:
            tier_label = "Satisfactory"
        else:
            tier_label = "Flagged Insignificant"

        recommended_verdict = (
            VerificationStatus.PASSED_PRECHECK
            if final_score >= 60.0
            else VerificationStatus.FLAGGED_INSIGNIFICANT
        )

        penalties = [b for b in score_breakdown if b["category"] == "penalty"]
        if not penalties:
            score_explanation = (
                f"Advisory score {final_score}/100. Criteria and attached evidence present; "
                "final approval requires human review."
            )
        else:
            penalty_summary = ", ".join(
                [f"{p['factor']} ({p['delta']} pts)" for p in penalties]
            )
            score_explanation = (
                f"Advisory score {final_score}/100 ({tier_label}) reflects deductions: "
                f"{penalty_summary}."
            )

        fairness_note = (
            "Fairness & Transparency Guarantee: Heuristics are strictly advisory and never "
            "measure employee productivity automatically. Managers retain full human-in-the-loop "
            "authority for final approval."
        )

        # --- Genuine Multi-Signal Verification (NO fabricated values) ---
        ci_info = VerificationEngine._evaluate_ci_signals(task)
        is_merged = any(getattr(p, "state", None) == "merged" for p in prs)

        reviews = getattr(task, "reviews", None)
        real_reviews = list(reviews) if isinstance(reviews, (list, tuple)) else []
        approvals = [
            r
            for r in real_reviews
            if getattr(r, "verdict", None) == VerificationStatus.MANAGER_APPROVED
        ]
        if approvals:
            review_state = VerificationDimensionState.VERIFIED.value
        elif real_reviews:
            review_state = VerificationDimensionState.REQUIRES_HUMAN_REVIEW.value
        else:
            review_state = VerificationDimensionState.PENDING.value

        reviewer_names = [
            r.reviewer.full_name
            for r in approvals
            if getattr(r, "reviewer", None) and getattr(r.reviewer, "full_name", None)
        ]

        multi_signals = {
            "ci_status": ci_info["ci_status"],
            "ci_summary": ci_info["ci_summary"],
            "pr_review_status": review_state,
            "pr_review_summary": {
                "approvals_count": len(approvals),
                "required_approvals": 1,
                "state": review_state,
                "reviewers": reviewer_names,
            },
            "pr_merge_status": "merged" if is_merged else ("open" if prs else "none"),
            "is_merged": is_merged,
        }

        # --- 10 Explicit Evidence-First Dimensions ---
        has_any_evidence = bool(latest_evidence or commits or prs)
        is_code_task = task.verification_type == VerificationType.GITHUB_CODE

        if not has_any_evidence:
            authenticity_state = VerificationDimensionState.UNKNOWN.value
        elif is_code_task and genuine_commits:
            authenticity_state = VerificationDimensionState.VERIFIED.value
        elif is_code_task and commits and not genuine_commits:
            authenticity_state = VerificationDimensionState.REQUIRES_HUMAN_REVIEW.value
        elif latest_evidence:
            authenticity_state = VerificationDimensionState.REQUIRES_HUMAN_REVIEW.value
        else:
            authenticity_state = VerificationDimensionState.UNKNOWN.value

        criteria_state = (
            VerificationDimensionState.REQUIRES_HUMAN_REVIEW.value
            if (criteria and criteria_completion_rate == 1.0 and has_any_evidence)
            else (
                VerificationDimensionState.FAILED.value
                if (criteria and criteria_completion_rate < 1.0)
                else VerificationDimensionState.UNKNOWN.value
            )
        )

        pr_relevance_state = (
            VerificationDimensionState.NOT_APPLICABLE.value
            if not is_code_task
            else (
                VerificationDimensionState.REQUIRES_HUMAN_REVIEW.value
                if prs
                else VerificationDimensionState.UNKNOWN.value
            )
        )

        completeness_state = (
            VerificationDimensionState.VERIFIED.value
            if (latest_evidence or (is_code_task and (genuine_commits or prs)))
            else VerificationDimensionState.FAILED.value
        )

        freshness_state = (
            VerificationDimensionState.VERIFIED.value
            if (latest_evidence and getattr(latest_evidence, "created_at", None))
            else VerificationDimensionState.UNKNOWN.value
        )

        missing_info_state = (
            VerificationDimensionState.VERIFIED.value
            if has_any_evidence and not flags
            else VerificationDimensionState.REQUIRES_HUMAN_REVIEW.value
        )

        dimensions = {
            "evidence_authenticity": authenticity_state,
            "acceptance_criteria_satisfaction": criteria_state,
            "pull_request_relevance": pr_relevance_state,
            "required_ci_check_status": (
                ci_info["ci_status"]
                if is_code_task
                else VerificationDimensionState.NOT_APPLICABLE.value
            ),
            "required_test_results": (
                ci_info["tests_status"]
                if is_code_task
                else VerificationDimensionState.NOT_APPLICABLE.value
            ),
            "reviewer_approvals": review_state,
            "deliverable_completeness": completeness_state,
            "evidence_freshness": freshness_state,
            "security_findings": VerificationDimensionState.UNKNOWN.value,
            "missing_or_inconclusive_info": missing_info_state,
        }

        # Missing evidence NEVER produces a verified outcome.
        if not has_any_evidence:
            overall_state = VerificationDimensionState.REQUIRES_HUMAN_REVIEW.value
        elif any(
            s == VerificationDimensionState.FAILED.value for s in dimensions.values()
        ):
            overall_state = VerificationDimensionState.FAILED.value
        elif review_state == VerificationDimensionState.VERIFIED.value and (
            not is_code_task
            or ci_info["ci_status"] == VerificationDimensionState.VERIFIED.value
        ):
            overall_state = VerificationDimensionState.VERIFIED.value
        else:
            overall_state = VerificationDimensionState.REQUIRES_HUMAN_REVIEW.value

        # --- AI-Assisted Advisory (NO fabricated confidence %) ---
        evidence_blobs: List[Dict[str, str]] = []
        if latest_evidence and getattr(latest_evidence, "submission_notes", None):
            evidence_blobs.append({
                "label": f"evidence:{latest_evidence.id}",
                "content": latest_evidence.submission_notes,
            })
        for c in commits[:10]:
            evidence_blobs.append({
                "label": f"commit:{getattr(c, 'commit_sha', 'unknown')}",
                "content": getattr(c, "commit_message", "") or "",
            })

        ai_advisory = AIVerificationService.evaluate_task(
            task_title=getattr(task, "title", ""),
            acceptance_criteria=criteria,
            evidence_blobs=evidence_blobs,
        )
        # Ensure cautions surface incomplete criteria / missing deliverables honestly
        if criteria and criteria_completion_rate < 1.0:
            ai_advisory["cautions"].append(
                f"{len(criteria) - len(completed_criteria)} of {len(criteria)} acceptance items remain unmarked."
            )
        if not is_code_task and not latest_evidence:
            ai_advisory["cautions"].append(
                "No deliverable document or evidence link was attached."
            )

        return {
            "task_id": task.id,
            "verification_type": task.verification_type.value,
            "overall_state": overall_state,
            "dimensions": dimensions,
            "recommended_verdict": recommended_verdict.value,
            "overall_significance_score": final_score,
            "score_tier": tier_label,
            "flags": list(set(flags)),
            "criteria_completion_rate": round(criteria_completion_rate * 100, 1),
            "technical_metrics": technical_summary,
            "deliverables_metrics": non_technical_summary,
            "score_breakdown": score_breakdown,
            "explanation": score_explanation,
            "fairness_note": fairness_note,
            "improvement_tips": improvement_tips,
            "multi_signals": multi_signals,
            "ai_advisory": ai_advisory,
            "evaluated_at": datetime.now(timezone.utc).isoformat(),
        }
