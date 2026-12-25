import unittest
from unittest.mock import MagicMock, patch
from fastapi import HTTPException
from app.core.config import settings
from app.models.entities import User
from app.models.enums import UserRole
from app.api.v1.auth import login, switch_persona, google_login
from app.api.v1.admin import master_vault_authenticate
from app.schemas.api_schemas import LoginRequest, GoogleLoginRequest, MasterVaultLoginRequest, PersonaSwitchRequest


class TestAdminAndAuthSecurity(unittest.TestCase):
    def setUp(self):
        self.db = MagicMock()

    def test_login_returns_generic_401_for_invalid_password(self):
        admin_user = MagicMock(spec=User)
        admin_user.email = "admin@example.com"
        admin_user.role = UserRole.ADMIN
        admin_user.hashed_password = "hashed_password"
        self.db.query().filter().first.return_value = admin_user

        with patch("app.api.v1.auth.verify_password", return_value=False):
            with self.assertRaises(HTTPException) as ctx:
                login(LoginRequest(email="admin@example.com", password="wrong"), self.db)

        self.assertEqual(ctx.exception.status_code, 401)
        self.assertEqual(ctx.exception.detail, "Incorrect email or password")

    def test_switch_persona_blocks_admin_even_in_demo_mode(self):
        admin_user = MagicMock(spec=User)
        admin_user.email = "admin@example.com"
        admin_user.role = UserRole.ADMIN
        self.db.query().filter().first.return_value = admin_user

        with patch.object(settings, "ENVIRONMENT", "demo"), patch.object(
            settings, "ENABLE_DEMO_PERSONA_SWITCH", True
        ):
            with self.assertRaises(HTTPException) as ctx:
                switch_persona(PersonaSwitchRequest(email="admin@example.com"), self.db)
        self.assertEqual(ctx.exception.status_code, 404)

    def test_google_login_rejects_admin_in_demo_mode(self):
        admin_user = MagicMock(spec=User)
        admin_user.email = "admin@example.com"
        admin_user.role = UserRole.ADMIN
        self.db.query().filter().first.return_value = admin_user

        with patch.object(settings, "ENVIRONMENT", "demo"):
            req = GoogleLoginRequest(
                credential="dummy_token",
                email="admin@example.com",
                full_name="Admin User",
            )
            with self.assertRaises(HTTPException) as ctx:
                google_login(req, self.db)
        self.assertEqual(ctx.exception.status_code, 401)

    def test_vault_authenticate_fails_with_unknown_admin(self):
        self.db.query().filter().first.return_value = None
        req = MasterVaultLoginRequest(
            admin_id="intruder@example.com",
            master_key="any_key",
        )
        with self.assertRaises(HTTPException) as ctx:
            master_vault_authenticate(req, self.db)
        self.assertEqual(ctx.exception.status_code, 401)

    def test_vault_authenticate_fails_with_invalid_password(self):
        admin_user = MagicMock(spec=User)
        admin_user.email = "admin@example.com"
        admin_user.role = UserRole.ADMIN
        admin_user.is_active = True
        admin_user.hashed_password = "hashed_pass"
        self.db.query().filter().first.return_value = admin_user

        with patch("app.api.v1.admin.verify_password", return_value=False):
            req = MasterVaultLoginRequest(
                admin_id="admin@example.com",
                master_key="WRONG_KEY",
            )
            with self.assertRaises(HTTPException) as ctx:
                master_vault_authenticate(req, self.db)
            self.assertEqual(ctx.exception.status_code, 401)

    def test_vault_authenticate_succeeds_with_valid_db_password(self):
        admin_user = MagicMock(spec=User)
        admin_user.id = "admin-uuid"
        admin_user.email = "admin@example.com"
        admin_user.role = UserRole.ADMIN
        admin_user.is_active = True
        admin_user.hashed_password = "hashed_pass"
        self.db.query().filter().first.return_value = admin_user

        with patch("app.api.v1.admin.verify_password", return_value=True):
            req = MasterVaultLoginRequest(
                admin_id="admin@example.com",
                master_key="valid_db_password",
            )
            res = master_vault_authenticate(req, self.db)
            self.assertIn("access_token", res)
            self.assertEqual(res["user"].email, "admin@example.com")
            self.assertEqual(res["user"].role, UserRole.ADMIN)
