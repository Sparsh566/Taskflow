import unittest
from unittest.mock import MagicMock

from app.models.entities import GitHubPullRequest, GitHubTaskLink, Task
from app.models.enums import VerificationType
from app.services.verification_engine import VerificationEngine


class TestPhase2VerificationEnhancements(unittest.TestCase):
    def test_multi_signals_present_in_evaluation(self):
        task = MagicMock(spec=Task)
        task.id = "task-multi-signal-1"
        task.title = "Implement Secure Session Gate"
        task.verification_type = VerificationType.GITHUB_CODE
        task.acceptance_criteria = [
            {"id": "1", "text": "Tokens validated via JWKS", "completed": True},
            {"id": "2", "text": "Auth gate redirects on 401", "completed": True},
        ]
        task.evidence_submissions = []
        task.reviews = []

        pr = MagicMock(spec=GitHubPullRequest)
        pr.state = "merged"
        pr.ci_checks = []
        task_link = MagicMock(spec=GitHubTaskLink)
        task_link.branch_name = "feat/auth"
        task_link.commits = []
        task_link.pull_requests = [pr]
        task.github_link = task_link

        db = MagicMock()
        summary = VerificationEngine.evaluate_task_verification(db, task)

        self.assertIn("multi_signals", summary)
        self.assertIn("ci_status", summary["multi_signals"])
        self.assertIn("pr_review_status", summary["multi_signals"])
        self.assertIn("pr_merge_status", summary["multi_signals"])
        self.assertTrue(summary["multi_signals"]["is_merged"])
        self.assertEqual(summary["multi_signals"]["pr_merge_status"], "merged")
        self.assertEqual(summary["multi_signals"]["ci_status"], "unknown")

    def test_ai_advisory_generation(self):
        task = MagicMock(spec=Task)
        task.id = "task-ai-1"
        task.title = "Refactor Telemetry Service"
        task.verification_type = VerificationType.GITHUB_CODE
        task.acceptance_criteria = [
            {"id": "1", "text": "Migrate queries", "completed": True}
        ]
        task.evidence_submissions = []
        task.github_link = None
        task.reviews = []

        db = MagicMock()
        summary = VerificationEngine.evaluate_task_verification(db, task)

        self.assertIn("ai_advisory", summary)
        ai = summary["ai_advisory"]
        self.assertIsNone(ai["confidence"])
        self.assertIn("recommended_state", ai)
        self.assertIn("summary", ai)
        self.assertIn("disclaimer", ai)

    def test_ai_advisory_cautions_for_unverified_items(self):
        task = MagicMock(spec=Task)
        task.id = "task-ai-incomplete"
        task.title = "Draft Marketing Strategy"
        task.verification_type = VerificationType.DOCUMENT_DELIVERABLE
        task.acceptance_criteria = [
            {"id": "1", "text": "Slide deck attached", "completed": False}
        ]
        task.evidence_submissions = []
        task.github_link = None
        task.reviews = []

        db = MagicMock()
        summary = VerificationEngine.evaluate_task_verification(db, task)

        ai = summary["ai_advisory"]
        self.assertTrue(len(ai["cautions"]) > 0)
        self.assertTrue(any("document" in c or "unmarked" in c for c in ai["cautions"]))
