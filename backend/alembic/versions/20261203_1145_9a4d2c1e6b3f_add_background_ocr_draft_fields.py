"""add_background_ocr_draft_fields

Revision ID: 9a4d2c1e6b3f
Revises: 7c2e4a1b9d8f
Create Date: 2026-12-03 11:45:00.000000+00:00
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "9a4d2c1e6b3f"
down_revision: Union[str, None] = "7c2e4a1b9d8f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("identity_verifications", sa.Column("original_extracted_info_json", sa.Text(), nullable=True))
    op.add_column("identity_verifications", sa.Column("draft_id", sa.String(length=64), nullable=True))
    op.add_column("identity_verifications", sa.Column("front_ocr_status", sa.String(length=20), nullable=False, server_default="NOT_STARTED"))
    op.add_column("identity_verifications", sa.Column("back_ocr_status", sa.String(length=20), nullable=False, server_default="NOT_STARTED"))
    op.add_column("identity_verifications", sa.Column("front_ocr_error", sa.Text(), nullable=True))
    op.add_column("identity_verifications", sa.Column("back_ocr_error", sa.Text(), nullable=True))
    op.add_column("identity_verifications", sa.Column("ocr_metrics_json", sa.Text(), nullable=True))
    op.create_index("ix_identity_verifications_draft_id", "identity_verifications", ["draft_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_identity_verifications_draft_id", table_name="identity_verifications")
    op.drop_column("identity_verifications", "ocr_metrics_json")
    op.drop_column("identity_verifications", "back_ocr_error")
    op.drop_column("identity_verifications", "front_ocr_error")
    op.drop_column("identity_verifications", "back_ocr_status")
    op.drop_column("identity_verifications", "front_ocr_status")
    op.drop_column("identity_verifications", "draft_id")
    op.drop_column("identity_verifications", "original_extracted_info_json")
