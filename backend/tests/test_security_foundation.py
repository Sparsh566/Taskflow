import hashlib
import hmac
import unittest
from unittest.mock import MagicMock, patch
from fastapi import HTTPException
from pydantic import ValidationError

from app.core.config import Settings, settings
from app.models.entities import User, Task, TaskAssignee
from app.models.enums import UserRole, TaskStatus, VerificationStatus
from app.api.v1.auth import login, switch_persona, google_login
from app.api.v1.admin import master_vault_authenticate, reset_sandbox
from app.api.v1.tasks import update_task_status
from app.api.v1.verification import review_task_submission
from app.schemas.api_schemas import (
    LoginRequest,
    GoogleLoginRequest,
    MasterVaultLoginRequest,
    PersonaSwitchRequest,
    TaskStatusUpdate,
    VerificationReviewCreate,
)


class TestSecurityFoundation(unittest.TestCase):
    def setUp(self):
        self.db = MagicMock()

    def test_production_requires_strong_secret_key(self):
        with self.assertRaises(ValidationError):
            Settings(ENVIRONMENT="production", SECRET_KEY="short")

    def test_production_forbids_demo_persona_switch(self):
        with self.assertRaises(ValidationError):
            Settings(
                ENVIRONMENT="production",
                SECRET_KEY="a" * 48,
                ENABLE_DEMO_PERSONA_SWITCH=True,
            )

    def test_production_forbids_wildcard_cors(self):
        with self.assertRaises(ValidationError):
            Settings(
                ENVIRONMENT="production",
                SECRET_KEY="a" * 48,
                BACKEND_CORS_ORIGINS=["*"],
            )

    def test_switch_persona_disabled_outside_demo(self):
        with patch.object(settings, "ENVIRONMENT", "production"), patch.object(
            settings, "ENABLE_DEMO_PERSONA_SWITCH", False
        ):
            with self.assertRaises(HTTPException) as ctx:
                switch_persona(PersonaSwitchRequest(email="user@example.com"), self.db)
            self.assertEqual(ctx.exception.status_code, 404)

    def test_legacy_google_login_disabled_outside_demo(self):
        with patch.object(settings, "ENVIRONMENT", "production"):
            req = GoogleLoginRequest(email="user@example.com", full_name="Test User")
            with self.assertRaises(HTTPException) as ctx:
                google_login(req, self.db)
            self.assertEqual(ctx.exception.status_code, 410)

    def test_sandbox_reset_disabled_outside_demo(self):
        admin_user = MagicMock(spec=User)
        admin_user.role = UserRole.ADMIN
        with patch.object(settings, "ENVIRONMENT", "production"):
            with self.assertRaises(HTTPException) as ctx:
                reset_sandbox(self.db, admin_user)
            self.assertEqual(ctx.exception.status_code, 404)

    def test_vault_auth_rejects_static_key_when_db_password_fails(self):
        admin_user = MagicMock(spec=User)
        admin_user.email = "admin@example.com"
        admin_user.role = UserRole.ADMIN
        admin_user.is_active = True
        admin_user.hashed_password = "bcrypt_hash_value"
        self.db.query().filter().first.return_value = admin_user

        with patch("app.api.v1.admin.verify_password", return_value=False):
            req = MasterVaultLoginRequest(
                admin_id="admin@example.com",
                master_key="wrong_or_static_key",
                access_passcode="any_static_passcode",
            )
            with self.assertRaises(HTTPException) as ctx:
                master_vault_authenticate(req, self.db)
            self.assertEqual(ctx.exception.status_code, 401)

    def test_employee_cannot_mark_task_completed(self):
        emp = MagicMock(spec=User)
        emp.id = "emp-1"
        emp.role = UserRole.EMPLOYEE

        assignee = MagicMock(spec=TaskAssignee)
        assignee.user_id = "emp-1"

        task = MagicMock(spec=Task)
        task.id = "task-1"
        task.creator_id = "mgr-1"
        task.assignees = [assignee]
        self.db.query().filter().first.return_value = task

        with self.assertRaises(HTTPException) as ctx:
            update_task_status(
                "task-1",
                TaskStatusUpdate(status=TaskStatus.COMPLETED),
                self.db,
                emp,
            )
        self.assertEqual(ctx.exception.status_code, 403)

    def test_manager_cannot_self_approve_assigned_task(self):
        mgr = MagicMock(spec=User)
        mgr.id = "mgr-1"
        mgr.role = UserRole.MANAGER

        assignee = MagicMock(spec=TaskAssignee)
        assignee.user_id = "mgr-1"

        task = MagicMock(spec=Task)
        task.id = "task-1"
        task.assignees = [assignee]
        self.db.query().filter().first.return_value = task

        with self.assertRaises(HTTPException) as ctx:
            review_task_submission(
                "task-1",
                VerificationReviewCreate(verdict=VerificationStatus.MANAGER_APPROVED),
                self.db,
                mgr,
            )
        self.assertEqual(ctx.exception.status_code, 403)

    def test_supabase_jwks_url_derived_from_supabase_url(self):
        cfg = Settings(
            ENVIRONMENT="development",
            SUPABASE_URL="https://vzzhmoghrokphdzcjpyt.supabase.co/",
        )
        self.assertEqual(
            cfg.supabase_jwks_url,
            "https://vzzhmoghrokphdzcjpyt.supabase.co/auth/v1/.well-known/jwks.json",
        )
        self.assertEqual(
            cfg.supabase_jwt_issuer,
            "https://vzzhmoghrokphdzcjpyt.supabase.co/auth/v1",
        )

    def test_decode_access_token_verifies_supabase_jwks(self):
        from app.core import security

        mock_signing_key = MagicMock()
        mock_signing_key.key = "fake-public-ec-key"
        mock_client = MagicMock()
        mock_client.get_signing_key_from_jwt.return_value = mock_signing_key

        with patch.object(
            settings, "SUPABASE_URL", "https://vzzhmoghrokphdzcjpyt.supabase.co"
        ), patch.object(
            security.jwt, "get_unverified_header", return_value={"alg": "ES256", "kid": "k1"}
        ), patch.object(
            security, "_get_jwk_client", return_value=mock_client
        ), patch.object(
            security.jwt, "decode", return_value={"sub": "user-123", "email": "u@example.com"}
        ):
            payload = security.decode_access_token("fake.es256.jwt")
            self.assertIsNotNone(payload)
            self.assertEqual(payload["sub"], "user-123")
            self.assertEqual(payload["_auth_source"], "supabase")

    def test_login_returns_generic_401_for_invalid_credentials(self):
        self.db.query().filter().first.return_value = None
        with self.assertRaises(HTTPException) as ctx:
            login(LoginRequest(email="nobody@example.com", password="wrong"), self.db)
        self.assertEqual(ctx.exception.status_code, 401)
        self.assertEqual(ctx.exception.detail, "Incorrect email or password")


if __name__ == "__main__":
    unittest.main()
