"""
RentHub — Admin Identity Verification Endpoints (Read-Only)

Manual admin review has been removed. Verification decisions are produced solely
by the automated self-hosted FastAPI pipeline (`v2_self_hosted`).

Routes (admin only):
  GET   /api/v1/admin/identity-verifications            → read-only list with filters
  GET   /api/v1/admin/identity-verifications/{id}       → read-only metadata view
  PATCH /api/v1/admin/identity-verifications/{id}/review → 410 Gone (disabled)
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_role
from app.core.exceptions import NotFoundException
from app.database.session import get_db
from app.models.identity_verification import IdentityVerification
from app.models.user import User

router = APIRouter(tags=["Admin — Identity Verification"])


class AdminReviewRequest(BaseModel):
    action: str | None = None
    notes: str | None = None


@router.get("", status_code=200)
async def list_verifications(
    status_filter: str | None = Query(None, alias="status"),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, le=100),
    _: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
):
    """List identity verification metadata records (no images or raw NID numbers)."""
    stmt = select(IdentityVerification).where(
        IdentityVerification.deleted_at.is_(None)
    )

    if status_filter:
        stmt = stmt.where(IdentityVerification.status == status_filter.upper())

    stmt = stmt.order_by(IdentityVerification.updated_at.desc()).offset(skip).limit(limit)
    result = await db.execute(stmt)
    records = result.scalars().all()

    return [
        {
            "id": str(r.id),
            "user_id": str(r.user_id),
            "status": r.status,
            "attempt_count": r.attempt_count,
            "card_format": r.card_format,
            "document_type": r.document_type,
            "face_match_score": float(r.face_match_score) if r.face_match_score is not None else None,
            "liveness_score": float(r.liveness_score) if r.liveness_score is not None else None,
            "liveness_challenge_type": r.liveness_challenge_type,
            "id_photo_matched": bool(r.id_photo_matched),
            "verification_outcome": r.verification_outcome,
            "decision_reason": r.decision_reason,
            "verification_method": r.verification_method,
            "verification_version": r.verification_version,
            "consent_given": r.consent_given,
            "verified_at": r.verified_at.isoformat() if r.verified_at else None,
            "created_at": r.created_at.isoformat(),
            "updated_at": r.updated_at.isoformat(),
        }
        for r in records
    ]


@router.get("/{verification_id}", status_code=200)
async def get_verification_detail(
    verification_id: uuid.UUID,
    _: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
):
    """Get read-only metadata view of a single identity verification record."""
    stmt = select(IdentityVerification).where(IdentityVerification.id == verification_id)
    result = await db.execute(stmt)
    record = result.scalar_one_or_none()

    if not record:
        raise NotFoundException("IdentityVerification", verification_id)

    return {
        "id": str(record.id),
        "user_id": str(record.user_id),
        "status": record.status,
        "attempt_count": record.attempt_count,
        "card_format": record.card_format,
        "document_type": record.document_type,
        "document_number_masked": record.document_number_masked,
        "face_match_score": float(record.face_match_score) if record.face_match_score is not None else None,
        "liveness_score": float(record.liveness_score) if record.liveness_score is not None else None,
        "liveness_challenge_type": record.liveness_challenge_type,
        "id_photo_matched": bool(record.id_photo_matched),
        "verification_outcome": record.verification_outcome,
        "decision_reason": record.decision_reason,
        "verification_method": record.verification_method,
        "verification_version": record.verification_version,
        "consent_given": record.consent_given,
        "consent_at": record.consent_at.isoformat() if record.consent_at else None,
        "verified_at": record.verified_at.isoformat() if record.verified_at else None,
        "created_at": record.created_at.isoformat(),
        "updated_at": record.updated_at.isoformat(),
    }


@router.patch("/{verification_id}/review", status_code=410)
async def review_verification(
    verification_id: uuid.UUID,
    payload: AdminReviewRequest | None = None,
    _: User = Depends(require_role("admin")),
):
    """Disabled: RentHub uses automated self-hosted verification with no admin review."""
    raise HTTPException(
        status_code=status.HTTP_410_GONE,
        detail="Manual admin review is disabled; identity verification is fully automated and self-hosted.",
    )
