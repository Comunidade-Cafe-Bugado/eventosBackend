"""Troca o papel padrao de moderador para participante

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-30
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0008"
down_revision: str | Sequence[str] | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE public.user_roles ALTER COLUMN role SET DEFAULT 'participante'::public.app_role")


def downgrade() -> None:
    op.execute("ALTER TABLE public.user_roles ALTER COLUMN role SET DEFAULT 'moderador'::public.app_role")
