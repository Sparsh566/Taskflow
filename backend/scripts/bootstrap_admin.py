"""
One-time administrator bootstrap script for TaskFlow.

Creates or promotes the initial Platform Admin user using environment variables
only (never hardcoded emails or passwords). Safe to re-run (idempotent).

Usage:
    ADMIN_EMAIL="you@company.com" \
    SUPABASE_AUTH_ID="<uuid-from-supabase-auth-users>" \
    ADMIN_FULL_NAME="Platform Administrator" \
    python -m scripts.bootstrap_admin
"""
import os
import sys

from app.core.database import SessionLocal
from app.core.security import generate_random_password, get_password_hash
from app.models.entities import Organization, OrganizationMember, User
from app.models.enums import OrgRole, UserRole


def bootstrap_admin() -> None:
    admin_email = (os.getenv("ADMIN_EMAIL") or "").strip().lower()
    supabase_auth_id = (os.getenv("SUPABASE_AUTH_ID") or "").strip() or None
    full_name = (os.getenv("ADMIN_FULL_NAME") or "Platform Administrator").strip()
    org_name = (os.getenv("DEFAULT_ORG_NAME") or "TaskFlow").strip()
    org_slug = (os.getenv("DEFAULT_ORG_SLUG") or "taskflow").strip().lower()

    if not admin_email:
        print("ERROR: ADMIN_EMAIL environment variable is required.", file=sys.stderr)
        sys.exit(1)

    db = SessionLocal()
    try:
        org = db.query(Organization).filter(Organization.slug == org_slug).first()
        if not org:
            org = Organization(name=org_name, slug=org_slug, plan="enterprise")
            db.add(org)
            db.flush()

        user = db.query(User).filter(User.email.ilike(admin_email)).first()
        if user:
            user.role = UserRole.ADMIN
            user.is_active = True
            if supabase_auth_id:
                user.supabase_auth_id = supabase_auth_id
            if not user.organization_id:
                user.organization_id = org.id
            print(f"Promoted existing user '{admin_email}' to ADMIN.")
        else:
            user = User(
                email=admin_email,
                full_name=full_name,
                hashed_password=get_password_hash(generate_random_password()),
                role=UserRole.ADMIN,
                organization_id=org.id,
                supabase_auth_id=supabase_auth_id,
                is_active=True,
            )
            db.add(user)
            db.flush()
            print(f"Created new ADMIN user '{admin_email}' (id={user.id}).")

        existing_member = (
            db.query(OrganizationMember)
            .filter(
                OrganizationMember.organization_id == org.id,
                OrganizationMember.user_id == user.id,
            )
            .first()
        )
        if not existing_member:
            db.add(
                OrganizationMember(
                    organization_id=org.id,
                    user_id=user.id,
                    role=OrgRole.PLATFORM_ADMIN,
                )
            )

        db.commit()
        print("Admin bootstrap complete. Ensure MFA (TOTP) is enabled in Supabase Auth.")
    finally:
        db.close()


if __name__ == "__main__":
    bootstrap_admin()
