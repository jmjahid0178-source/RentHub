"""add selfie video and challenge metadata columns

Revision ID: c4e7f91a2d8b
Revises: 9a4d2c1e6b3f
Create Date: 2026-12-03 13:15:00.000000+00:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "c4e7f91a2d8b"
down_revision = "9a4d2c1e6b3f"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("identity_verifications", sa.Column("selfie_video_filename", sa.String(length=255), nullable=True))
    op.add_column("identity_verifications", sa.Column("selfie_video_mime", sa.String(length=80), nullable=True))
    op.add_column("identity_verifications", sa.Column("selfie_challenge_json", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("identity_verifications", "selfie_challenge_json")
    op.drop_column("identity_verifications", "selfie_video_mime")
    op.drop_column("identity_verifications", "selfie_video_filename")
