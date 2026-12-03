"""
RentHub — Admin Identity Verification Endpoints (Manual Review)

Routes (admin only):
  GET   /api/v1/admin/identity-verifications            → list with filters
  GET   /api/v1/admin/identity-verifications/{id}       → full details + NID & face images
  PATCH /api/v1/admin/identity-verifications/{id}/review → APPROVE / REJECT / REQUEST_RETRY / REVOKE
"""

from __future__ import annotations

import json
import uuid
from typing import Any

from fastapi import APIRouter, Depends, Header, Query, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_role
from app.core.exceptions import NotFoundException
from app.database.session import get_db
from app.models.identity_verification import IdentityVerification
from app.models.user import User
from app.services.identity_verification.private_storage import get_private_storage
from app.services.identity_verification.verification_service import (
    IdentityVerificationService,
)

router = APIRouter(tags=["Admin — Identity Verification"])


class AdminReviewRequest(BaseModel):
    action: str  # APPROVE | REJECT | REQUEST_RETRY | REVOKE
    notes: str | None = None


def _parse_json_dict(raw: str | None) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def _parse_json_list(raw: str | None) -> list[Any]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, list) else []
    except Exception:
        return []


@router.get("", status_code=200)
async def list_verifications(
    status_filter: str | None = Query(None, alias="status"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, le=100),
    _: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
):
    """List identity verification records (newest first, metadata without heavy blobs)."""
    stmt = (
        select(IdentityVerification, User)
        .join(User, User.id == IdentityVerification.user_id)
        .where(IdentityVerification.deleted_at.is_(None))
    )

    if status_filter:
        stmt = stmt.where(IdentityVerification.status == status_filter.upper())

    stmt = stmt.order_by(IdentityVerification.updated_at.desc()).offset(skip).limit(limit)
    result = await db.execute(stmt)
    rows = result.all()

    items: list[dict[str, Any]] = []
    for r, u in rows:
        info = _parse_json_dict(r.extracted_info_json)
        frames = _parse_json_list(r.selfie_frames_data)
        items.append(
            {
                "id": str(r.id),
                "user_id": str(r.user_id),
                "user_email": u.email,
                "user_name": f"{u.first_name} {u.last_name}".strip(),
                "nid_full_name": info.get("full_name") or None,
                "document_number_masked": r.document_number_masked,
                "status": r.status,
                "attempt_count": r.attempt_count,
                "card_format": r.card_format,
                "has_nid_front": bool(r.nid_front_image_data),
                "has_nid_back": bool(r.nid_back_image_data),
                "face_frames_count": len(frames),
                "has_selfie_video": bool(r.selfie_video_filename),
                "verification_outcome": r.verification_outcome,
                "verification_version": r.verification_version,
                "consent_given": r.consent_given,
                "verified_at": r.verified_at.isoformat() if r.verified_at else None,
                "reviewed_at": r.reviewed_at.isoformat() if r.reviewed_at else None,
                "created_at": r.created_at.isoformat(),
                "updated_at": r.updated_at.isoformat(),
            }
        )
    return items


@router.get("/{verification_id}", status_code=200)
async def get_verification_detail(
    verification_id: uuid.UUID,
    _: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
):
    """Return full extracted NID details, NID front/back images, and captured face frames."""
    stmt = (
        select(IdentityVerification, User)
        .join(User, User.id == IdentityVerification.user_id)
        .where(IdentityVerification.id == verification_id)
    )
    result = await db.execute(stmt)
    row = result.first()

    if not row:
        raise NotFoundException("IdentityVerification", verification_id)

    record, user_obj = row
    info = _parse_json_dict(record.extracted_info_json)
    orig_info = _parse_json_dict(record.original_extracted_info_json)
    ocr_metrics = _parse_json_dict(record.ocr_metrics_json)
    selfie_challenge = _parse_json_dict(record.selfie_challenge_json)
    frames = _parse_json_list(record.selfie_frames_data)

    return {
        "id": str(record.id),
        "user_id": str(record.user_id),
        "user_email": user_obj.email,
        "user_name": f"{user_obj.first_name} {user_obj.last_name}".strip(),
        "status": record.status,
        "attempt_count": record.attempt_count,
        "card_format": record.card_format,
        "document_type": record.document_type,
        "document_number_masked": record.document_number_masked,
        "original_extracted_info": orig_info,
        "extracted_info": info,
        "front_ocr_status": record.front_ocr_status,
        "back_ocr_status": record.back_ocr_status,
        "ocr_metrics": ocr_metrics,
        "nid_front_image": record.nid_front_image_data,
        "nid_back_image": record.nid_back_image_data,
        "face_capture_frames": frames,
        "has_selfie_video": bool(record.selfie_video_filename),
        "selfie_video_mime": record.selfie_video_mime,
        "selfie_challenge": selfie_challenge,
        "verification_outcome": record.verification_outcome,
        "decision_reason": record.decision_reason,
        "verification_method": record.verification_method,
        "verification_version": record.verification_version,
        "consent_given": record.consent_given,
        "consent_at": record.consent_at.isoformat() if record.consent_at else None,
        "verified_at": record.verified_at.isoformat() if record.verified_at else None,
        "reviewed_by": str(record.reviewed_by) if record.reviewed_by else None,
        "reviewed_at": record.reviewed_at.isoformat() if record.reviewed_at else None,
        "review_notes": record.review_notes,
        "created_at": record.created_at.isoformat(),
        "updated_at": record.updated_at.isoformat(),
    }


@router.get("/{verification_id}/selfie-video", status_code=200)
async def stream_selfie_video(
    verification_id: uuid.UUID,
    range_header: str | None = Header(None, alias="Range"),
    _: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
):
    """Stream the privately stored verification selfie video (supports HTTP Range for Safari/iOS)."""
    stmt = select(IdentityVerification).where(IdentityVerification.id == verification_id)
    result = await db.execute(stmt)
    record = result.scalar_one_or_none()
    if not record or not record.selfie_video_filename:
        raise NotFoundException("SelfieVideo", verification_id)

    storage = get_private_storage()
    file_path = storage.resolve_private_file_path(record.selfie_video_filename)
    if file_path is None:
        raise NotFoundException("SelfieVideo", verification_id)

    data = file_path.read_bytes()
    total = len(data)
    media_type = record.selfie_video_mime or "video/mp4"
    common_headers = {
        "Accept-Ranges": "bytes",
        "Cache-Control": "private, no-store",
    }

    if range_header and range_header.lower().startswith("bytes="):
        spec = range_header.split("=", 1)[1].strip()
        start_str, _, end_str = spec.partition("-")
        try:
            start = int(start_str) if start_str else 0
            end = int(end_str) if end_str else total - 1
        except ValueError:
            start, end = 0, total - 1
        start = max(0, min(start, total - 1))
        end = max(start, min(end, total - 1))
        chunk = data[start : end + 1]
        return Response(
            content=chunk,
            status_code=206,
            media_type=media_type,
            headers={
                **common_headers,
                "Content-Range": f"bytes {start}-{end}/{total}",
                "Content-Length": str(len(chunk)),
            },
        )

    return FileResponse(
        path=str(file_path),
        media_type=media_type,
        headers=common_headers,
    )


@router.patch("/{verification_id}/review", status_code=200)
async def review_verification(
    verification_id: uuid.UUID,
    payload: AdminReviewRequest,
    current_user: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
):
    """Admin manual review action (APPROVE | REJECT | REQUEST_RETRY | REVOKE)."""
    service = IdentityVerificationService(db)
    record = await service.admin_review(
        verification_id=verification_id,
        action=payload.action,
        reviewer=current_user,
        notes=payload.notes,
    )
    await db.commit()

    return {
        "id": str(record.id),
        "status": record.status,
        "action_taken": payload.action.upper(),
        "reviewed_at": record.reviewed_at.isoformat() if record.reviewed_at else None,
        "review_notes": record.review_notes,
        "message": f"Verification {payload.action.upper()} completed successfully.",
    }
