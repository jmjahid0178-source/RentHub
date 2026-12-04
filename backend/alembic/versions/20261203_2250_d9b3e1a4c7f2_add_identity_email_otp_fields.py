"""add email OTP verification step columns to identity_verifications

Revision ID: d9b3e1a4c7f2
Revises: c4e7f91a2d8b
Create Date: 2026-12-03 22:50:00.000000+00:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "d9b3e1a4c7f2"
down_revision = "c4e7f91a2d8b"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "identity_verifications",
        sa.Column("email_verified_for_identity", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "identity_verifications",
        sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "identity_verifications",
        sa.Column("email_otp_hash", sa.String(length=128), nullable=True),
    )
    op.add_column(
        "identity_verifications",
        sa.Column("email_otp_expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "identity_verifications",
        sa.Column("email_otp_attempts", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("identity_verifications", "email_otp_attempts")
    op.drop_column("identity_verifications", "email_otp_expires_at")
    op.drop_column("identity_verifications", "email_otp_hash")
    op.drop_column("identity_verifications", "email_verified_at")
    op.drop_column("identity_verifications", "email_verified_for_identity")
