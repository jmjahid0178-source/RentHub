"""add_manual_nid_review_columns

Revision ID: 7c2e4a1b9d8f
Revises: 3f9a1c8e7b2d
Create Date: 2026-12-02 21:35:00.000000+00:00
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "7c2e4a1b9d8f"
down_revision: Union[str, None] = "3f9a1c8e7b2d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("identity_verifications", sa.Column("nid_front_image_data", sa.Text(), nullable=True))
    op.add_column("identity_verifications", sa.Column("nid_back_image_data", sa.Text(), nullable=True))
    op.add_column("identity_verifications", sa.Column("selfie_frames_data", sa.Text(), nullable=True))
    op.add_column("identity_verifications", sa.Column("extracted_info_json", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("identity_verifications", "extracted_info_json")
    op.drop_column("identity_verifications", "selfie_frames_data")
    op.drop_column("identity_verifications", "nid_back_image_data")
    op.drop_column("identity_verifications", "nid_front_image_data")
