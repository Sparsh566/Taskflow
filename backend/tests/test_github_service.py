import hashlib
import hmac
import unittest
from unittest.mock import MagicMock, patch

from app.core.config import settings
from app.models.entities import GitHubInstallation, IntegrationEvent
from app.services.github_service import GitHubAppConfigError, GitHubService


class TestGitHubService(unittest.TestCase):
    def test_verify_webhook_signature_valid(self):
        secret = "test-webhook-secret"
        body = b'{"action":"opened"}'
        sig = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        self.assertTrue(GitHubService.verify_webhook_signature(body, sig, secret))

    def test_verify_webhook_signature_invalid(self):
        self.assertFalse(
            GitHubService.verify_webhook_signature(b"{}", "sha256=bad", "secret")
        )
        self.assertFalse(GitHubService.verify_webhook_signature(b"{}", "", "secret"))
        self.assertFalse(GitHubService.verify_webhook_signature(b"{}", "sha256=x", ""))

    def test_compute_payload_hash_matches_sha256(self):
        raw = b'{"ref":"refs/heads/main"}'
        self.assertEqual(
            GitHubService.compute_payload_hash(raw), hashlib.sha256(raw).hexdigest()
        )

    def test_create_app_jwt_raises_when_unconfigured(self):
        with patch.object(settings, "GITHUB_APP_ID", None), patch.object(
            settings, "GITHUB_APP_PRIVATE_KEY", None
        ):
            with self.assertRaises(GitHubAppConfigError):
                GitHubService.create_app_jwt()

    def test_process_webhook_deduplicates_replay(self):
        db = MagicMock()
        db.query().filter().first.return_value = MagicMock(spec=IntegrationEvent)

        result = GitHubService.process_webhook_event(
            db=db,
            event_type="push",
            delivery_id="dup-delivery-123",
            raw_body=b"{}",
            payload={},
        )
        self.assertEqual(result["status"], "duplicate")
        self.assertEqual(result["delivery_id"], "dup-delivery-123")

    def test_process_webhook_ignores_unknown_event(self):
        db = MagicMock()
        db.query().filter().first.return_value = None

        result = GitHubService.process_webhook_event(
            db=db,
            event_type="star",
            delivery_id="new-delivery-456",
            raw_body=b'{"action":"created"}',
            payload={"action": "created"},
        )
        self.assertEqual(result["status"], "processed")
        self.assertFalse(result["handled"])

    def test_handle_installation_deactivates_on_delete(self):
        db = MagicMock()
        inst = MagicMock(spec=GitHubInstallation)
        inst.is_active = True
        db.query().filter().first.return_value = inst

        result = GitHubService._handle_installation(
            db,
            "installation",
            {
                "action": "deleted",
                "installation": {
                    "id": 999,
                    "account": {"login": "acme-org", "type": "Organization"},
                },
            },
        )
        self.assertFalse(inst.is_active)
        self.assertEqual(result["installation_id"], 999)

    def test_handle_push_no_matching_links(self):
        db = MagicMock()
        with patch.object(GitHubService, "_find_matching_task_links", return_value=[]):
            result = GitHubService._handle_push(
                db,
                {
                    "repository": {"full_name": "acme/repo"},
                    "ref": "refs/heads/feat/abc",
                    "commits": [{"id": "abc123", "message": "feat: test"}],
                },
            )
        self.assertEqual(result["commits_ingested"], 0)
        self.assertEqual(result["matched_tasks"], 0)


if __name__ == "__main__":
    unittest.main()
