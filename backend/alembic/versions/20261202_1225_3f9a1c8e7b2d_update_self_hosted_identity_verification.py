"""update_self_hosted_identity_verification

Revision ID: 3f9a1c8e7b2d
Revises: 1c7d7c15e3e3
Create Date: 2026-12-02 12:25:00.000000+00:00
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "3f9a1c8e7b2d"
down_revision: Union[str, None] = "1c7d7c15e3e3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("identity_verifications", sa.Column("session_id", sa.String(length=64), nullable=True))
    op.add_column("identity_verifications", sa.Column("session_expires_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("identity_verifications", sa.Column("document_screened", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column("identity_verifications", sa.Column("card_format", sa.String(length=40), nullable=True))
    op.add_column("identity_verifications", sa.Column("liveness_challenge_nonce", sa.String(length=128), nullable=True))
    op.add_column("identity_verifications", sa.Column("id_photo_matched", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column("identity_verifications", sa.Column("verification_outcome", sa.String(length=40), nullable=True))
    op.add_column("identity_verifications", sa.Column("decision_reason", sa.Text(), nullable=True))
    op.alter_column("identity_verifications", "document_type", type_=sa.String(length=40), existing_type=sa.String(length=20))
    op.alter_column("identity_verifications", "verification_method", type_=sa.String(length=60), existing_type=sa.String(length=50))
    op.alter_column("identity_verifications", "verification_version", type_=sa.String(length=20), existing_type=sa.String(length=10))
    op.create_index("ix_identity_verifications_session_id", "identity_verifications", ["session_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_identity_verifications_session_id", table_name="identity_verifications")
    op.alter_column("identity_verifications", "verification_version", type_=sa.String(length=10), existing_type=sa.String(length=20))
    op.alter_column("identity_verifications", "verification_method", type_=sa.String(length=50), existing_type=sa.String(length=60))
    op.alter_column("identity_verifications", "document_type", type_=sa.String(length=20), existing_type=sa.String(length=40))
    op.drop_column("identity_verifications", "decision_reason")
    op.drop_column("identity_verifications", "verification_outcome")
    op.drop_column("identity_verifications", "id_photo_matched")
    op.drop_column("identity_verifications", "liveness_challenge_nonce")
    op.drop_column("identity_verifications", "card_format")
    op.drop_column("identity_verifications", "document_screened")
    op.drop_column("identity_verifications", "session_expires_at")
    op.drop_column("identity_verifications", "session_id")
