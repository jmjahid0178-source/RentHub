"""
RentHub — Self-Hosted Automated Identity Verification API Endpoints
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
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


class CompleteRequest(BaseModel):
    session_id: str | None = None


class VerificationStartResponse(BaseModel):
    status: str
    already_verified: bool
    session_id: str | None = None
    expires_at: str | None = None
    supported_formats: list[str]
    auto_approval_enabled: bool
    verification_version: str | None = None
    message: str


class ChallengeResponse(BaseModel):
    session_id: str
    challenge_type: str
    challenge_nonce: str
    instruction: str
    expires_at: str
    min_frames: int
    max_frames: int


class DocumentUploadResponse(BaseModel):
    status: str
    passed: bool
    card_format: str | None = None
    face_detected: bool
    document_number_masked: str | None = None
    session_id: str | None = None
    expires_at: str | None = None
    supported_formats: list[str]
    message: str


class SelfieUploadResponse(BaseModel):
    status: str
    passed: bool
    liveness_score: float
    can_retry: bool
    id_photo_matched: bool = False
    session_id: str | None = None
    message: str


class CompleteResponse(BaseModel):
    status: str
    face_match_score: float | None = None
    liveness_score: float | None = None
    id_photo_matched: bool
    verification_outcome: str | None = None
    verification_version: str | None = None
    auto_approval_enabled: bool
    can_retry: bool
    message: str


class VerificationStatusResponse(BaseModel):
    status: str
    attempt_count: int
    card_format: str | None = None
    document_type: str | None = None
    document_number_masked: str | None = None
    face_match_score: float | None = None
    liveness_score: float | None = None
    id_photo_matched: bool = False
    verification_outcome: str | None = None
    decision_reason: str | None = None
    verification_method: str | None = None
    verification_version: str | None = None
    auto_approval_enabled: bool = False
    consent_given: bool
    consent_at: datetime | None = None
    verified_at: datetime | None = None
    supported_formats: list[str] = []
    can_retry: bool = True


@router.post("/start", response_model=VerificationStartResponse)
async def start_verification(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Initialize a fresh expiring identity verification session."""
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
    """Record explicit biometric & NID processing consent."""
    service = IdentityVerificationService(db)
    result = await service.record_consent(current_user, body.consent_given)
    await db.commit()
    return result


@router.get("/challenge", response_model=ChallengeResponse)
async def get_liveness_challenge(
    session_id: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Issue a fresh single-use liveness challenge nonce after NID screening passes."""
    service = IdentityVerificationService(db)
    result = await service.get_liveness_challenge(current_user, session_id=session_id)
    await db.commit()
    return result


@router.post("/document", response_model=DocumentUploadResponse)
async def upload_document(
    file: UploadFile = File(...),
    document_type: str = Form("NID"),
    session_id: str | None = Form(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Screen a Bangladesh NID image locally before opening the camera."""
    service = IdentityVerificationService(db)
    file_bytes = await file.read()
    content_type = file.content_type or "image/jpeg"
    result = await service.process_document(
        current_user,
        file_bytes=file_bytes,
        content_type=content_type,
        document_type=document_type,
        session_id=session_id,
        filename=file.filename,
    )
    await db.commit()
    return result


@router.post("/selfie", response_model=SelfieUploadResponse)
async def upload_selfie(
    frames: list[UploadFile] = File(...),
    session_id: str = Form(...),
    challenge_type: str = Form(...),
    challenge_nonce: str = Form(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Evaluate a multi-frame selfie sequence on the server against the issued challenge."""
    service = IdentityVerificationService(db)
    frames_bytes = [await frame.read() for frame in frames]
    result = await service.process_selfie(
        current_user,
        frames_bytes=frames_bytes,
        challenge_type=challenge_type,
        challenge_nonce=challenge_nonce,
        session_id=session_id,
    )
    await db.commit()
    return result


@router.post("/complete", response_model=CompleteResponse)
async def complete_verification(
    body: CompleteRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Run local SFace matching and finalize decision on FastAPI only."""
    service = IdentityVerificationService(db)
    result = await service.complete_verification(
        current_user,
        session_id=body.session_id if body else None,
    )
    await db.commit()
    return result


@router.get("/status", response_model=VerificationStatusResponse)
async def get_verification_status(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Return authoritative verification status and method metadata."""
    service = IdentityVerificationService(db)
    return await service.get_status(current_user)
