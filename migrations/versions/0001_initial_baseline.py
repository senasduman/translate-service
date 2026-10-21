"""Establish the Alembic baseline.

Revision ID: 0001
Revises:
Create Date: 2026-10-21

This revision intentionally creates no tables. It proves that migrations run
against the configured PostgreSQL database and gives Milestone 1 a stable parent
revision for the first user and refresh-session tables.
"""

from collections.abc import Sequence

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the version table without adding application tables."""


def downgrade() -> None:
    """Return to an empty schema."""
