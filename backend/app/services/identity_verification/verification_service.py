"""
RentHub — Manual Admin Identity Verification Service

Steps:
1. Consent (`record_consent`)
2. Bangladesh NID Front & Back Upload + Local OCR Extraction (`process_documents`)
3. Customer Recheck & Confirmation of Extracted Info (`confirm_extracted_info`)
4. Guided 2–3s Multi-Expression Camera Capture (`process_face_video_frames`:
   Look Straight / Turn Right / Turn Left / Blink Eyes / Smile) -> submits as `MANUAL_REVIEW`
5. Admin Dashboard Review (`admin_review`: APPROVE / REJECT / REQUEST_RETRY / REVOKE)
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import NotFoundException
from app.core.logging import get_logger
from app.models.identity_verification import IdentityVerification, VerificationStatus
from app.models.user import User
from app.repositories.identity_verification import IdentityVerificationRepository
from app.repositories.user import UserRepository
from app.services.identity_verification.face_detection import decode_image_bgr
from app.services.identity_verification.nid_extractor import (
    NIDExtractionService,
    encode_bgr_to_jpeg_data_uri,
    get_nid_extraction_service,
)
from app.services.identity_verification.private_storage import (
    PrivateStorageService,
    get_private_storage,
)

logger = get_logger(__name__)

VERIFICATION_VERSION_MANUAL = "v3_manual_review"
VERIFICATION_METHOD_MANUAL = "MANUAL_ADMIN_REVIEW"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _mask_nid(nid: str | None) -> str | None:
    cleaned = (nid or "").strip()
    if not cleaned:
        return None
    if len(cleaned) <= 4:
        return "****"
    return f"{'*' * (len(cleaned) - 4)}{cleaned[-4:]}"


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


class IdentityVerificationService:
    """Orchestrates the 6-step manual NID + guided face verification workflow."""

    def __init__(
        self,
        db: AsyncSession,
        storage: PrivateStorageService | None = None,
        extractor: NIDExtractionService | None = None,
    ) -> None:
        self.db = db
        self.repo = IdentityVerificationRepository(db)
        self.user_repo = UserRepository(db)
        self.storage = storage or get_private_storage()
        self.extractor = extractor or get_nid_extraction_service()

    async def get_or_create_record(self, user: User) -> IdentityVerification:
        record = await self.repo.get_by_user_id(user.id)
        if not record:
            record = IdentityVerification(
                user_id=user.id,
                status=user.identity_verification_status or VerificationStatus.NOT_STARTED.value,
                verification_method=VERIFICATION_METHOD_MANUAL,
                verification_version=VERIFICATION_VERSION_MANUAL,
            )
            self.db.add(record)
            await self.db.flush()
            await self.db.refresh(record)
        return record

    async def _sync_user_status(self, user_id: uuid.UUID, new_status: VerificationStatus) -> None:
        user_obj = await self.user_repo.get(user_id)
        if user_obj:
            user_obj.identity_verification_status = new_status.value
            await self.db.flush()

    async def start_verification(self, user: User) -> dict[str, Any]:
        record = await self.get_or_create_record(user)

        if record.status == VerificationStatus.VERIFIED.value:
            return {
                "status": VerificationStatus.VERIFIED.value,
                "already_verified": True,
                "message": "Your identity is already verified.",
            }

        if record.status == VerificationStatus.MANUAL_REVIEW.value:
            return {
                "status": VerificationStatus.MANUAL_REVIEW.value,
                "already_verified": False,
                "message": "Your verification submission is currently under admin review.",
            }

        record.status = VerificationStatus.PENDING.value
        record.verification_method = VERIFICATION_METHOD_MANUAL
        record.verification_version = VERIFICATION_VERSION_MANUAL
        record.decision_reason = None
        await self._sync_user_status(user.id, VerificationStatus.PENDING)
        await self.db.flush()

        return {
            "status": record.status,
            "already_verified": False,
            "message": "Manual verification session initialized.",
        }

    async def record_consent(self, user: User, consent_given: bool) -> dict[str, Any]:
        if not consent_given:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Consent is required before uploading identity documents.",
            )

        record = await self.get_or_create_record(user)
        record.consent_given = True
        record.consent_at = _utcnow()
        await self.db.flush()

        return {
            "consent_given": True,
            "consent_at": record.consent_at.isoformat() if record.consent_at else None,
        }

    async def process_documents(
        self,
        user: User,
        *,
        front_bytes: bytes,
        front_content_type: str,
        front_filename: str | None,
        back_bytes: bytes,
        back_content_type: str,
        back_filename: str | None,
    ) -> dict[str, Any]:
        record = await self.get_or_create_record(user)

        if record.status == VerificationStatus.VERIFIED.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Identity is already verified.",
            )

        if not record.consent_given:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please accept verification consent before uploading NID images.",
            )

        for label, raw, ctype, fname in (
            ("NID Front", front_bytes, front_content_type, front_filename),
            ("NID Back", back_bytes, back_content_type, back_filename),
        ):
            if not self.storage.validate_content_type(ctype, file_bytes=raw, filename=fname):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid {label} file format. Allowed formats: JPEG, PNG, WebP, HEIC.",
                )
            if not self.storage.validate_file_size(raw):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"{label} image exceeds maximum size of {settings.IDENTITY_DOCUMENT_MAX_SIZE_MB}MB.",
                )

        try:
            bundle = await self.extractor.process_nid_pair(front_bytes, back_bytes)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

        extracted = bundle.extracted_info
        record.nid_front_image_data = bundle.front_data_uri
        record.nid_back_image_data = bundle.back_data_uri
        record.extracted_info_json = json.dumps(extracted, ensure_ascii=False)
        record.document_type = "NID"
        record.card_format = extracted.get("card_format") or "BD_NID"
        record.document_number_masked = _mask_nid(extracted.get("nid_number"))
        record.document_screened = True
        record.status = VerificationStatus.PENDING.value
        record.verification_method = VERIFICATION_METHOD_MANUAL
        record.verification_version = VERIFICATION_VERSION_MANUAL
        record.decision_reason = None

        await self._sync_user_status(user.id, VerificationStatus.PENDING)
        await self.db.flush()

        logger.info("manual_nid_documents_stored", user_id=str(user.id), card_format=record.card_format)

        return {
            "status": "DOCUMENTS_UPLOADED",
            "extracted_info": extracted,
            "card_format": record.card_format,
            "document_number_masked": record.document_number_masked,
            "message": "NID front and back photos uploaded. Please carefully recheck the extracted information before continuing.",
        }

    async def confirm_extracted_info(
        self,
        user: User,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        record = await self.get_or_create_record(user)

        if not record.nid_front_image_data or not record.nid_back_image_data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please upload both NID front and back images before confirming your details.",
            )

        existing = _parse_json_dict(record.extracted_info_json)
        full_name = str(payload.get("full_name") or "").strip()
        nid_number = str(payload.get("nid_number") or "").strip()
        date_of_birth = str(payload.get("date_of_birth") or "").strip()
        father_name = str(payload.get("father_name") or "").strip()
        mother_name = str(payload.get("mother_name") or "").strip()
        address = str(payload.get("address") or "").strip()
        blood_group = str(payload.get("blood_group") or "").strip()

        if not full_name or not nid_number or not date_of_birth:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Full Name, NID Number, and Date of Birth are required.",
            )

        confirmed = {
            "full_name": full_name,
            "nid_number": nid_number,
            "date_of_birth": date_of_birth,
            "father_name": father_name,
            "mother_name": mother_name,
            "address": address,
            "blood_group": blood_group,
            "card_format": existing.get("card_format") or record.card_format or "BD_NID",
            "user_confirmed": True,
        }

        record.extracted_info_json = json.dumps(confirmed, ensure_ascii=False)
        record.document_number_masked = _mask_nid(nid_number)
        await self.db.flush()

        return {
            "status": "INFO_CONFIRMED",
            "extracted_info": confirmed,
            "message": "NID details confirmed. Continue to guided face capture.",
        }

    async def process_face_video_frames(
        self,
        user: User,
        frames: list[tuple[str, bytes]],
    ) -> dict[str, Any]:
        record = await self.get_or_create_record(user)

        if record.status == VerificationStatus.VERIFIED.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Identity is already verified.",
            )

        if not record.nid_front_image_data or not record.nid_back_image_data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please upload both NID front and back images first.",
            )

        extracted = _parse_json_dict(record.extracted_info_json)
        if not extracted.get("user_confirmed"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please recheck and confirm your extracted NID information first.",
            )

        if len(frames) < 2:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please complete the guided camera capture (at least 2 expression frames required).",
            )

        encoded_frames: list[dict[str, str]] = []
        for idx, (label, raw) in enumerate(frames[:8]):
            if not self.storage.validate_file_size(raw):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Captured camera frame exceeds size limit.",
                )
            bgr = decode_image_bgr(raw)
            if bgr is None:
                continue
            data_uri = encode_bgr_to_jpeg_data_uri(bgr, max_dim=640, quality=78)
            encoded_frames.append(
                {
                    "label": (label or f"Step {idx + 1}").strip()[:60],
                    "image": data_uri,
                }
            )

        if not encoded_frames:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Could not decode captured face images. Please retake using your camera.",
            )

        record.selfie_frames_data = json.dumps(encoded_frames, ensure_ascii=False)
        record.attempt_count += 1
        record.status = VerificationStatus.MANUAL_REVIEW.value
        record.id_photo_matched = False
        record.verification_outcome = "PENDING_ADMIN_REVIEW"
        record.verification_method = VERIFICATION_METHOD_MANUAL
        record.verification_version = VERIFICATION_VERSION_MANUAL
        record.decision_reason = (
            "Your NID images, confirmed details, and live face capture sequence have been submitted. "
            "An administrator is reviewing your verification and will approve your account shortly."
        )

        await self._sync_user_status(user.id, VerificationStatus.MANUAL_REVIEW)
        await self.db.flush()

        logger.info(
            "manual_verification_submitted",
            user_id=str(user.id),
            frames_count=len(encoded_frames),
        )

        return {
            "status": VerificationStatus.MANUAL_REVIEW.value,
            "frames_saved": len(encoded_frames),
            "verification_outcome": record.verification_outcome,
            "verification_version": record.verification_version,
            "message": record.decision_reason,
        }

    async def complete_verification(self, user: User) -> dict[str, Any]:
        record = await self.get_or_create_record(user)
        return {
            "status": record.status,
            "verification_outcome": record.verification_outcome,
            "verification_version": record.verification_version,
            "message": record.decision_reason or "Verification status retrieved.",
        }

    async def get_status(self, user: User) -> dict[str, Any]:
        record = await self.get_or_create_record(user)
        extracted = _parse_json_dict(record.extracted_info_json)
        frames = _parse_json_list(record.selfie_frames_data)
        return {
            "status": record.status,
            "attempt_count": record.attempt_count,
            "card_format": record.card_format,
            "document_type": record.document_type,
            "document_number_masked": record.document_number_masked,
            "extracted_info": extracted,
            "has_nid_front": bool(record.nid_front_image_data),
            "has_nid_back": bool(record.nid_back_image_data),
            "face_frames_count": len(frames),
            "id_photo_matched": bool(record.id_photo_matched),
            "verification_outcome": record.verification_outcome,
            "decision_reason": record.decision_reason,
            "review_notes": record.review_notes,
            "verification_method": record.verification_method,
            "verification_version": record.verification_version,
            "consent_given": record.consent_given,
            "consent_at": record.consent_at,
            "verified_at": record.verified_at,
            "reviewed_at": record.reviewed_at,
            "can_retry": record.status in (
                VerificationStatus.NOT_STARTED.value,
                VerificationStatus.PENDING.value,
                VerificationStatus.FAILED.value,
                VerificationStatus.INCONCLUSIVE.value,
                VerificationStatus.REVOKED.value,
            ),
        }

    async def admin_review(
        self,
        verification_id: uuid.UUID,
        action: str,
        reviewer: User,
        notes: str | None = None,
    ) -> IdentityVerification:
        record = await self.repo.get(verification_id)
        if not record:
            raise NotFoundException("IdentityVerification", verification_id)

        act = (action or "").strip().upper()
        now = _utcnow()
        clean_notes = (notes or "").strip() or None

        if act == "APPROVE":
            record.status = VerificationStatus.VERIFIED.value
            record.verified_at = now
            record.verification_outcome = "APPROVED_BY_ADMIN"
            record.decision_reason = (
                clean_notes
                or "Your identity has been verified and approved by our team. You can now submit bookings."
            )
            await self._sync_user_status(record.user_id, VerificationStatus.VERIFIED)
        elif act == "REJECT":
            record.status = VerificationStatus.FAILED.value
            record.verified_at = None
            record.verification_outcome = "REJECTED_BY_ADMIN"
            record.decision_reason = (
                clean_notes
                or "Your submission could not be approved. Please re-upload clear NID front/back photos and complete face capture."
            )
            await self._sync_user_status(record.user_id, VerificationStatus.FAILED)
        elif act == "REQUEST_RETRY":
            record.status = VerificationStatus.PENDING.value
            record.verified_at = None
            record.verification_outcome = "RETRY_REQUESTED"
            record.document_screened = False
            record.nid_front_image_data = None
            record.nid_back_image_data = None
            record.selfie_frames_data = None
            record.decision_reason = (
                clean_notes
                or "An admin requested a new verification capture. Please re-upload your NID front & back and live face sequence."
            )
            await self._sync_user_status(record.user_id, VerificationStatus.PENDING)
        elif act == "REVOKE":
            record.status = VerificationStatus.REVOKED.value
            record.verified_at = None
            record.verification_outcome = "REVOKED_BY_ADMIN"
            record.decision_reason = clean_notes or "Identity verification status has been revoked by an administrator."
            await self._sync_user_status(record.user_id, VerificationStatus.REVOKED)
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid review action. Allowed: APPROVE, REJECT, REQUEST_RETRY, REVOKE.",
            )

        record.reviewed_by = reviewer.id
        record.reviewed_at = now
        record.review_notes = clean_notes
        await self.db.flush()

        logger.info(
            "admin_identity_review_completed",
            verification_id=str(record.id),
            action=act,
            reviewer_id=str(reviewer.id),
        )
        return record
