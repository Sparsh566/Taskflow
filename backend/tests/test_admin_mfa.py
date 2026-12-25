import unittest
from unittest.mock import MagicMock, patch
from fastapi import HTTPException

from app.api.deps import get_current_user, require_admin
from app.api.v1.admin import master_vault_authenticate
from app.core.config import settings
from app.models.entities import User
from app.models.enums import UserRole
from app.schemas.api_schemas import MasterVaultLoginRequest


class TestAdminAuthAndMFA(unittest.TestCase):
    def setUp(self):
        self.db = MagicMock()

    def test_vault_router_disabled_in_production(self):
        req = MasterVaultLoginRequest(admin_id="admin@example.com", master_key="secret")
        with patch.object(settings, "ENVIRONMENT", "production"):
            with self.assertRaises(HTTPException) as ctx:
                master_vault_authenticate(req, self.db)
            self.assertEqual(ctx.exception.status_code, 404)

    def test_require_admin_rejects_supabase_aal1_in_production(self):
        admin_user = MagicMock(spec=User)
        admin_user.role = UserRole.ADMIN
        admin_user._auth_claims = {"auth_source": "supabase", "aal": "aal1"}

        with patch.object(settings, "ENVIRONMENT", "production"), patch.object(
            settings, "REQUIRE_ADMIN_MFA", True
        ):
            with self.assertRaises(HTTPException) as ctx:
                require_admin(admin_user)
            self.assertEqual(ctx.exception.status_code, 403)
            self.assertIn("MFA", ctx.exception.detail)

    def test_require_admin_allows_supabase_aal2_in_production(self):
        admin_user = MagicMock(spec=User)
        admin_user.role = UserRole.ADMIN
        admin_user._auth_claims = {"auth_source": "supabase", "aal": "aal2"}

        with patch.object(settings, "ENVIRONMENT", "production"), patch.object(
            settings, "REQUIRE_ADMIN_MFA", True
        ):
            result = require_admin(admin_user)
            self.assertIs(result, admin_user)

    def test_get_current_user_matches_supabase_auth_id(self):
        user = MagicMock(spec=User)
        user.id = "taskflow-user-1"
        user.is_active = True
        self.db.query().filter().first.return_value = user

        with patch(
            "app.api.deps.decode_access_token",
            return_value={
                "sub": "sb-uuid-123",
                "email": "admin@example.com",
                "aal": "aal2",
                "_auth_source": "supabase",
            },
        ):
            resolved = get_current_user(db=self.db, token="valid-sb-token")
            self.assertIs(resolved, user)
            self.assertEqual(resolved._auth_claims["aal"], "aal2")
            self.assertEqual(resolved._auth_claims["auth_source"], "supabase")


if __name__ == "__main__":
    unittest.main()
