"""
RentHub — Identity Verification Model
"""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin


class VerificationStatus(str, Enum):
    NOT_STARTED = "NOT_STARTED"
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    INCONCLUSIVE = "INCONCLUSIVE"
    VERIFIED = "VERIFIED"
    FAILED = "FAILED"
    MANUAL_REVIEW = "MANUAL_REVIEW"  # Legacy historical value only; unused by automated v2 flow
    REVOKED = "REVOKED"


class IdentityVerification(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "identity_verifications"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )

    # ── Status lifecycle
    status: Mapped[str] = mapped_column(
        String(30), default=VerificationStatus.NOT_STARTED.value, nullable=False, index=True
    )
    attempt_count: Mapped[int] = mapped_column(default=0, nullable=False)

    # ── Expiring per-attempt verification session
    session_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    session_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    document_screened: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    card_format: Mapped[str | None] = mapped_column(String(40), nullable=True)

    # ── Document info (masked only; never store full NID or raw OCR dump)
    document_type: Mapped[str | None] = mapped_column(String(40), default="NID")
    document_number_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    document_number_masked: Mapped[str | None] = mapped_column(String(20), nullable=True)

    # ── Transient private storage keys
    document_image_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    selfie_image_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # ── Manual Admin Review Evidence & Extracted NID Fields (admin-only access)
    nid_front_image_data: Mapped[str | None] = mapped_column(Text, nullable=True)
    nid_back_image_data: Mapped[str | None] = mapped_column(Text, nullable=True)
    selfie_frames_data: Mapped[str | None] = mapped_column(Text, nullable=True)
    selfie_video_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    selfie_video_mime: Mapped[str | None] = mapped_column(String(80), nullable=True)
    selfie_challenge_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    original_extracted_info_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    extracted_info_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    # ── Background OCR Draft Job Tracking & Non-PII Timings
    draft_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    front_ocr_status: Mapped[str] = mapped_column(String(20), default="NOT_STARTED", nullable=False)
    back_ocr_status: Mapped[str] = mapped_column(String(20), default="NOT_STARTED", nullable=False)
    front_ocr_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    back_ocr_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    ocr_metrics_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    # ── Automated verification results
    face_match_score: Mapped[float | None] = mapped_column(Numeric(5, 4), nullable=True)
    liveness_score: Mapped[float | None] = mapped_column(Numeric(5, 4), nullable=True)
    liveness_challenge_type: Mapped[str | None] = mapped_column(String(30), nullable=True)
    liveness_challenge_nonce: Mapped[str | None] = mapped_column(String(128), nullable=True)
    id_photo_matched: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    verification_outcome: Mapped[str | None] = mapped_column(String(40), nullable=True)
    decision_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    # ── Verification metadata (distinguishes v1/legacy vs v2_self_hosted)
    verification_method: Mapped[str | None] = mapped_column(
        String(60), default="SELF_HOSTED_BD_NID_TESSERACT_YUNET_SFACE"
    )
    verification_version: Mapped[str | None] = mapped_column(String(20), default="v2_self_hosted")

    # ── Consent & Step 2 Email OTP Verification ──────────────────────────────
    consent_given: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    email_verified_for_identity: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    email_otp_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    email_otp_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    email_otp_attempts: Mapped[int] = mapped_column(default=0, nullable=False)

    # ── Timestamps (legacy reviewer columns preserved read-only for prior records)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    retention_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # ── Relationships
    user: Mapped["User"] = relationship(  # type: ignore[name-defined] # noqa: F821
        back_populates="identity_verification",
        foreign_keys=[user_id],
    )
    reviewer: Mapped["User"] = relationship(  # type: ignore[name-defined] # noqa: F821
        foreign_keys=[reviewed_by]
    )

    def __repr__(self) -> str:
        return f"<IdentityVerification user_id={self.user_id} status={self.status} version={self.verification_version}>"
