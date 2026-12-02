"""
RentHub — Manual Identity Verification API Endpoints
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, File, Form, UploadFile
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.services.identity_verification.verification_service import (
    IdentityVerificationService,
)

router = APIRouter()


class ConsentRequest(BaseModel):
    consent_given: bool


class ExtractedInfoConfirmRequest(BaseModel):
    full_name: str
    nid_number: str
    date_of_birth: str
    father_name: str = ""
    mother_name: str = ""
    address: str = ""
    blood_group: str = ""


class VerificationStartResponse(BaseModel):
    status: str
    already_verified: bool
    message: str


class DocumentsUploadResponse(BaseModel):
    status: str
    extracted_info: dict[str, Any]
    card_format: str | None = None
    document_number_masked: str | None = None
    message: str


class InfoConfirmResponse(BaseModel):
    status: str
    extracted_info: dict[str, Any]
    message: str


class SelfieFramesResponse(BaseModel):
    status: str
    frames_saved: int
    verification_outcome: str | None = None
    verification_version: str | None = None
    message: str


class VerificationStatusResponse(BaseModel):
    status: str
    attempt_count: int
    card_format: str | None = None
    document_type: str | None = None
    document_number_masked: str | None = None
    extracted_info: dict[str, Any] = {}
    has_nid_front: bool = False
    has_nid_back: bool = False
    face_frames_count: int = 0
    id_photo_matched: bool = False
    verification_outcome: str | None = None
    decision_reason: str | None = None
    review_notes: str | None = None
    verification_method: str | None = None
    verification_version: str | None = None
    consent_given: bool
    consent_at: datetime | None = None
    verified_at: datetime | None = None
    reviewed_at: datetime | None = None
    can_retry: bool = True


@router.post("/start", response_model=VerificationStartResponse)
async def start_verification(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Initialize manual identity verification workflow."""
    service = IdentityVerificationService(db)
    result = await service.start_verification(current_user)
    await db.commit()
    return result


@router.post("/consent")
async def submit_consent(
    body: ConsentRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Step 1: Record explicit user consent for manual NID & face review."""
    service = IdentityVerificationService(db)
    result = await service.record_consent(current_user, body.consent_given)
    await db.commit()
    return result


@router.post("/documents", response_model=DocumentsUploadResponse)
async def upload_nid_documents(
    front_file: UploadFile = File(...),
    back_file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Step 2: Upload NID front and back photos, extract OCR fields, and store for admin review."""
    service = IdentityVerificationService(db)
    front_bytes = await front_file.read()
    back_bytes = await back_file.read()
    result = await service.process_documents(
        current_user,
        front_bytes=front_bytes,
        front_content_type=front_file.content_type or "",
        front_filename=front_file.filename,
        back_bytes=back_bytes,
        back_content_type=back_file.content_type or "",
        back_filename=back_file.filename,
    )
    await db.commit()
    return result


@router.put("/review-info", response_model=InfoConfirmResponse)
async def confirm_nid_info(
    body: ExtractedInfoConfirmRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Step 3: Save user-rechecked and corrected NID details."""
    service = IdentityVerificationService(db)
    result = await service.confirm_extracted_info(current_user, body.model_dump())
    await db.commit()
    return result


@router.post("/selfie", response_model=SelfieFramesResponse)
async def upload_face_sequence(
    frames: list[UploadFile] = File(...),
    labels: str = Form("[]"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Step 4: Store guided multi-expression camera captures and submit for admin approval."""
    try:
        parsed_labels = json.loads(labels)
        if not isinstance(parsed_labels, list):
            parsed_labels = []
    except Exception:
        parsed_labels = []

    frame_pairs: list[tuple[str, bytes]] = []
    for idx, upload in enumerate(frames):
        raw = await upload.read()
        lbl = str(parsed_labels[idx]) if idx < len(parsed_labels) else f"Frame {idx + 1}"
        frame_pairs.append((lbl, raw))

    service = IdentityVerificationService(db)
    result = await service.process_face_video_frames(current_user, frame_pairs)
    await db.commit()
    return result


@router.post("/complete")
async def complete_verification(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Return current verification completion state."""
    service = IdentityVerificationService(db)
    return await service.complete_verification(current_user)


@router.get("/status", response_model=VerificationStatusResponse)
async def get_verification_status(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Return user's current verification status and confirmed NID metadata."""
    service = IdentityVerificationService(db)
    return await service.get_status(current_user)
