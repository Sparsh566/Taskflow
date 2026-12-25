"""Initial multi-tenant TaskFlow schema

Revision ID: 0001_initial_multitenant
Revises: None
Create Date: 2026-12-25
"""
from typing import Sequence, Union
from alembic import op
from app.core.database import Base
from app.models import entities  # noqa: F401

revision: str = "0001_initial_multitenant"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """
    Creates the complete multi-tenant TaskFlow schema using dialect-aware
    SQLAlchemy metadata (compatible with both PostgreSQL/Supabase and SQLite).
    """
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    """
    Reverses the initial schema migration cleanly.
    """
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
