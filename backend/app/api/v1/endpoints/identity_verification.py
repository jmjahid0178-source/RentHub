"""
RentHub — Manual Identity Verification API Endpoints (Draft + Background OCR)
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


class EmailVerifyRequest(BaseModel):
    code: str


class ExtractedInfoConfirmRequest(BaseModel):
    full_name: str = ""
    name_en: str = ""
    name_bn: str = ""
    nid_number: str = ""
    date_of_birth: str = ""
    father_name: str = ""
    mother_name: str = ""
    address: str = ""
    blood_group: str = ""
    user_edited_fields: list[str] = []


class RetryOCRRequest(BaseModel):
    side: str = "all"  # front | back | all
    rotate_front_deg: int = 0
    rotate_back_deg: int = 0


class VerificationStartResponse(BaseModel):
    status: str
    already_verified: bool
    message: str


class DocumentsUploadResponse(BaseModel):
    status: str
    draft_id: str
    front_ocr_status: str
    back_ocr_status: str
    extracted_info: dict[str, Any]
    message: str


class DraftStatusResponse(BaseModel):
    draft_id: str | None = None
    status: str
    front_ocr_status: str
    back_ocr_status: str
    front_ocr_error: str | None = None
    back_ocr_error: str | None = None
    extracted_info: dict[str, Any] = {}
    original_extracted_info: dict[str, Any] = {}
    card_format: str | None = None
    document_number_masked: str | None = None
    nid_front_image: str | None = None
    nid_back_image: str | None = None
    ocr_metrics: dict[str, Any] = {}


class InfoConfirmResponse(BaseModel):
    status: str
    extracted_info: dict[str, Any]
    message: str


class SelfieChallengeResponse(BaseModel):
    nonce: str
    draft_id: str | None = None
    turn_direction: str
    actions: list[str]
    steps: list[dict[str, Any]]
    issued_at: str
    expires_at: str


class SelfieFramesResponse(BaseModel):
    status: str
    frames_saved: int = 0
    has_selfie_video: bool = True
    verification_outcome: str | None = None
    verification_version: str | None = None
    message: str


class VerificationStatusResponse(BaseModel):
    status: str
    draft_id: str | None = None
    front_ocr_status: str = "NOT_STARTED"
    back_ocr_status: str = "NOT_STARTED"
    front_ocr_error: str | None = None
    back_ocr_error: str | None = None
    attempt_count: int
    card_format: str | None = None
    document_type: str | None = None
    document_number_masked: str | None = None
    extracted_info: dict[str, Any] = {}
    original_extracted_info: dict[str, Any] = {}
    has_nid_front: bool = False
    has_nid_back: bool = False
    face_frames_count: int = 0
    has_selfie_video: bool = False
    id_photo_matched: bool = False
    verification_outcome: str | None = None
    decision_reason: str | None = None
    review_notes: str | None = None
    verification_method: str | None = None
    verification_version: str | None = None
    consent_given: bool
    consent_at: datetime | None = None
    email_verified: bool = False
    email_verified_at: datetime | None = None
    verification_email: str | None = None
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


@router.post("/email/send-code")
async def send_identity_email_code(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Step 2: Send a 6-digit verification code to the user's email address."""
    service = IdentityVerificationService(db)
    result = await service.send_email_verification_code(current_user)
    await db.commit()
    return result


@router.post("/email/verify-code")
async def verify_identity_email_code(
    body: EmailVerifyRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Step 2: Confirm the 6-digit email verification code before NID upload."""
    service = IdentityVerificationService(db)
    result = await service.verify_email_verification_code(current_user, body.code)
    await db.commit()
    return result


@router.post("/documents", response_model=DocumentsUploadResponse)
async def upload_nid_documents(
    front_file: UploadFile = File(...),
    back_file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Step 2: Save both NID photos privately, return draft_id, and run OCR in background."""
    service = IdentityVerificationService(db)
    front_bytes = await front_file.read()
    back_bytes = await back_file.read()
    return await service.process_documents(
        current_user,
        front_bytes=front_bytes,
        front_content_type=front_file.content_type or "",
        front_filename=front_file.filename,
        back_bytes=back_bytes,
        back_content_type=back_file.content_type or "",
        back_filename=back_file.filename,
    )


@router.get("/drafts/{draft_id}", response_model=DraftStatusResponse)
async def get_draft_status(
    draft_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Poll background OCR progress, extracted fields, and saved NID preview images."""
    service = IdentityVerificationService(db)
    return await service.get_draft(current_user, draft_id=draft_id)


@router.post("/drafts/{draft_id}/retry-ocr", response_model=DraftStatusResponse)
async def retry_draft_ocr(
    draft_id: str,
    body: RetryOCRRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Rotate saved photo(s) if requested and retry front/back OCR using saved draft photos."""
    service = IdentityVerificationService(db)
    return await service.retry_draft_ocr(
        current_user,
        draft_id=draft_id,
        side=body.side,
        rotate_front_deg=body.rotate_front_deg,
        rotate_back_deg=body.rotate_back_deg,
    )


@router.put("/drafts/{draft_id}/fields", response_model=InfoConfirmResponse)
async def save_draft_edits(
    draft_id: str,
    body: ExtractedInfoConfirmRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Persist live manual edits while OCR is running without overwriting original OCR snapshot."""
    service = IdentityVerificationService(db)
    result = await service.save_draft_fields(current_user, body.model_dump(), confirm=False)
    await db.commit()
    return result


@router.put("/review-info", response_model=InfoConfirmResponse)
async def confirm_nid_info(
    body: ExtractedInfoConfirmRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Step 3: Save & confirm user-rechecked NID details (preserving original OCR separately)."""
    service = IdentityVerificationService(db)
    result = await service.confirm_extracted_info(current_user, body.model_dump())
    await db.commit()
    return result


@router.post("/selfie/challenge", response_model=SelfieChallengeResponse)
async def create_selfie_challenge(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Issue a fresh, expiring randomized blink + head-turn challenge for the user's selfie video."""
    service = IdentityVerificationService(db)
    result = await service.issue_selfie_challenge(current_user)
    await db.commit()
    return result


@router.post("/selfie", response_model=SelfieFramesResponse)
async def upload_selfie_video(
    video: UploadFile = File(...),
    challenge_nonce: str = Form(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Step 4: Evaluate continuous selfie video on server landmarks and submit for admin approval."""
    video_bytes = await video.read()
    service = IdentityVerificationService(db)
    result = await service.process_selfie_video(
        current_user,
        video_bytes=video_bytes,
        content_type=video.content_type or "",
        filename=video.filename,
        challenge_nonce=challenge_nonce,
    )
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
