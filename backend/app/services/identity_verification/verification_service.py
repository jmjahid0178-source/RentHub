"""
RentHub — Self-Hosted Automated Identity Verification Orchestrator

Pipeline (all local, no external KYC/OCR/face APIs, no admin review):
1. `start_verification` / `record_consent`: initializes an expiring attempt session.
2. `process_document`: screens the upload BEFORE the camera opens using local Tesseract OCR
   (`eng+ben`) + Bangladesh NID layout cues + YuNet designated left-side portrait check.
   Stores ONLY the cropped portrait transiently in session-scoped private storage.
3. `get_liveness_challenge`: issues a single-use challenge nonce bound to the active session.
4. `process_selfie`: evaluates multiple server-side frames via OpenCV YuNet landmarks &
   motion/blink checks (never trusts any client boolean).
5. `complete_verification`: compares the transient NID portrait and selfie frame using
   OpenCV SFace cosine similarity, enforces `IDENTITY_AUTO_APPROVAL_ENABLED`, and always
   deletes transient evidence in a `finally` block.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import VerificationUnavailableException
from app.core.logging import get_logger
from app.models.identity_verification import IdentityVerification, VerificationStatus
from app.models.user import User
from app.repositories.identity_verification import IdentityVerificationRepository
from app.repositories.user import UserRepository
from app.services.identity_verification.face_recognition_service import (
    FaceRecognitionService,
    get_face_recognition_service,
)
from app.services.identity_verification.liveness import (
    LivenessService,
    get_liveness_service,
)
from app.services.identity_verification.nid_screening import (
    SUPPORTED_NID_FORMATS,
    BangladeshNIDScreeningService,
    get_nid_screening_service,
)
from app.services.identity_verification.private_storage import (
    PrivateStorageService,
    get_private_storage,
)

logger = get_logger(__name__)

VERIFICATION_VERSION_V2 = "v2_self_hosted"
VERIFICATION_METHOD_V2 = "SELF_HOSTED_BD_NID_TESSERACT_YUNET_SFACE"
SUPPORTED_DOCUMENT_FORMATS = list(SUPPORTED_NID_FORMATS)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class IdentityVerificationService:
    """Orchestrates the automated self-hosted Bangladesh NID + face pipeline."""

    def __init__(
        self,
        db: AsyncSession,
        storage: PrivateStorageService | None = None,
        nid_screening: BangladeshNIDScreeningService | None = None,
        face_recognition: FaceRecognitionService | None = None,
        liveness: LivenessService | None = None,
    ) -> None:
        self.db = db
        self.repo = IdentityVerificationRepository(db)
        self.user_repo = UserRepository(db)
        self.storage = storage or get_private_storage()
        self.nid_screening = nid_screening or get_nid_screening_service()
        self.face_recognition = face_recognition or get_face_recognition_service()
        self.liveness = liveness or get_liveness_service()

    async def get_or_create_record(self, user: User) -> IdentityVerification:
        self.storage.cleanup_expired_sessions()
        record = await self.repo.get_by_user_id(user.id)
        if not record:
            record = IdentityVerification(
                user_id=user.id,
                status=user.identity_verification_status or VerificationStatus.NOT_STARTED.value,
                verification_method=VERIFICATION_METHOD_V2,
                verification_version=VERIFICATION_VERSION_V2,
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

    def _clear_transient_fields(self, record: IdentityVerification) -> None:
        record.session_id = None
        record.session_expires_at = None
        record.document_screened = False
        record.document_image_filename = None
        record.selfie_image_filename = None
        record.liveness_challenge_nonce = None

    async def _wipe_session(self, record: IdentityVerification) -> None:
        active_session = record.session_id
        self._clear_transient_fields(record)
        if active_session:
            await self.storage.cleanup_session_dir(active_session)

    async def start_verification(self, user: User) -> dict[str, Any]:
        record = await self.get_or_create_record(user)

        if record.status == VerificationStatus.VERIFIED.value:
            return {
                "status": VerificationStatus.VERIFIED.value,
                "already_verified": True,
                "session_id": None,
                "expires_at": None,
                "supported_formats": SUPPORTED_DOCUMENT_FORMATS,
                "auto_approval_enabled": settings.IDENTITY_AUTO_APPROVAL_ENABLED,
                "verification_version": record.verification_version,
                "message": "Identity is already verified.",
            }

        await self._wipe_session(record)
        new_session_id = uuid.uuid4().hex
        expires_at = _utcnow() + timedelta(minutes=settings.IDENTITY_SESSION_TTL_MINUTES)

        record.status = VerificationStatus.PENDING.value
        record.session_id = new_session_id
        record.session_expires_at = expires_at
        record.document_screened = False
        record.card_format = None
        record.face_match_score = None
        record.liveness_score = None
        record.liveness_challenge_type = None
        record.liveness_challenge_nonce = None
        record.id_photo_matched = False
        record.verification_outcome = None
        record.decision_reason = None
        record.verification_method = VERIFICATION_METHOD_V2
        record.verification_version = VERIFICATION_VERSION_V2

        await self._sync_user_status(user.id, VerificationStatus.PENDING)
        await self.db.flush()

        return {
            "status": record.status,
            "already_verified": False,
            "session_id": new_session_id,
            "expires_at": expires_at.isoformat(),
            "supported_formats": SUPPORTED_DOCUMENT_FORMATS,
            "auto_approval_enabled": settings.IDENTITY_AUTO_APPROVAL_ENABLED,
            "verification_version": record.verification_version,
            "message": "Verification session initialized.",
        }

    async def record_consent(self, user: User, consent_given: bool) -> dict[str, Any]:
        if not consent_given:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Biometric consent is required to proceed.",
            )

        record = await self.get_or_create_record(user)
        record.consent_given = True
        record.consent_at = _utcnow()
        await self.db.flush()

        return {
            "consent_given": True,
            "consent_at": record.consent_at.isoformat() if record.consent_at else None,
        }

    async def process_document(
        self,
        user: User,
        file_bytes: bytes,
        content_type: str,
        document_type: str = "NID",
        session_id: str | None = None,
        filename: str | None = None,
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
                detail="Biometric consent must be recorded before uploading an NID document.",
            )

        if not self.storage.validate_content_type(
            content_type, file_bytes=file_bytes, filename=filename
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid file type. Allowed formats: JPEG, PNG, WebP, HEIC.",
            )

        if not self.storage.validate_file_size(file_bytes):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"File exceeds maximum size of {settings.IDENTITY_DOCUMENT_MAX_SIZE_MB}MB.",
            )

        # Clean up any previous attempt's transient evidence first
        await self._wipe_session(record)

        active_session_id = uuid.uuid4().hex
        expires_at = _utcnow() + timedelta(minutes=settings.IDENTITY_SESSION_TTL_MINUTES)

        try:
            screening = await self.nid_screening.screen_document(file_bytes)
        except VerificationUnavailableException:
            record.attempt_count += 1
            record.status = VerificationStatus.FAILED.value
            record.id_photo_matched = False
            record.verification_outcome = "SYSTEM_UNAVAILABLE"
            record.decision_reason = "Verification temporarily unavailable."
            record.verification_method = VERIFICATION_METHOD_V2
            record.verification_version = VERIFICATION_VERSION_V2
            self._clear_transient_fields(record)
            await self.db.flush()
            raise

        if not screening.passed or screening.portrait_crop_bytes is None:
            record.attempt_count += 1
            record.status = VerificationStatus.FAILED.value
            record.document_type = document_type
            record.card_format = screening.card_format
            record.document_number_masked = screening.document_number_masked
            record.document_screened = False
            record.id_photo_matched = False
            record.face_match_score = None
            record.liveness_score = None
            record.verification_outcome = "DOCUMENT_REJECTED"
            record.decision_reason = (
                screening.error
                or "This image could not be verified as a readable Bangladesh NID front card. Please capture a clear photo of your card."
            )
            record.verification_method = VERIFICATION_METHOD_V2
            record.verification_version = VERIFICATION_VERSION_V2
            self._clear_transient_fields(record)
            await self.storage.cleanup_session_dir(active_session_id)
            await self._sync_user_status(user.id, VerificationStatus.FAILED)
            await self.db.flush()

            logger.info(
                "identity_document_rejected",
                user_id=str(user.id),
                card_format=screening.card_format,
            )
            return {
                "status": "DOCUMENT_REJECTED",
                "passed": False,
                "card_format": screening.card_format,
                "face_detected": False,
                "document_number_masked": screening.document_number_masked,
                "session_id": None,
                "expires_at": None,
                "supported_formats": SUPPORTED_DOCUMENT_FORMATS,
                "message": record.decision_reason,
            }

        # Store ONLY the cropped designated NID portrait transiently for the active session
        portrait_key = await self.storage.save_document_image(
            screening.portrait_crop_bytes,
            "image/png",
            session_id=active_session_id,
        )

        record.status = VerificationStatus.PENDING.value
        record.session_id = active_session_id
        record.session_expires_at = expires_at
        record.document_screened = True
        record.card_format = screening.card_format
        record.document_type = document_type
        record.document_number_masked = screening.document_number_masked
        record.document_image_filename = portrait_key
        record.selfie_image_filename = None
        record.liveness_challenge_type = None
        record.liveness_challenge_nonce = None
        record.liveness_score = None
        record.face_match_score = None
        record.id_photo_matched = False
        record.verification_outcome = None
        record.decision_reason = None
        record.verification_method = VERIFICATION_METHOD_V2
        record.verification_version = VERIFICATION_VERSION_V2

        await self._sync_user_status(user.id, VerificationStatus.PENDING)
        await self.db.flush()

        logger.info(
            "identity_document_accepted",
            user_id=str(user.id),
            card_format=screening.card_format,
        )
        return {
            "status": "DOCUMENT_ACCEPTED",
            "passed": True,
            "card_format": screening.card_format,
            "face_detected": True,
            "document_number_masked": screening.document_number_masked,
            "session_id": active_session_id,
            "expires_at": expires_at.isoformat(),
            "supported_formats": SUPPORTED_DOCUMENT_FORMATS,
            "message": "Bangladesh NID screened successfully. Continue to live selfie capture.",
        }

    async def get_liveness_challenge(
        self,
        user: User,
        session_id: str | None = None,
    ) -> dict[str, Any]:
        record = await self.get_or_create_record(user)

        if not record.consent_given:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Biometric consent is required first.",
            )

        if (
            not record.document_screened
            or not record.session_id
            or not record.document_image_filename
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Document screening must pass before opening the liveness check.",
            )

        if session_id and session_id != record.session_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Verification session mismatch. Please capture your NID again.",
            )

        expires_at = _ensure_utc(record.session_expires_at)
        if expires_at is None or _utcnow() > expires_at:
            await self._wipe_session(record)
            record.status = VerificationStatus.INCONCLUSIVE.value
            record.verification_outcome = "SESSION_EXPIRED"
            record.decision_reason = "Verification session expired. Please restart with a fresh NID capture."
            await self._sync_user_status(user.id, VerificationStatus.INCONCLUSIVE)
            await self.db.flush()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=record.decision_reason,
            )

        challenge = self.liveness.generate_challenge()
        # Keep session valid at least through the short challenge window
        fresh_expiry = _utcnow() + timedelta(minutes=settings.IDENTITY_SESSION_TTL_MINUTES)
        record.session_expires_at = fresh_expiry
        record.liveness_challenge_type = challenge.challenge_type
        record.liveness_challenge_nonce = challenge.challenge_nonce
        await self.db.flush()

        return {
            "session_id": record.session_id,
            "challenge_type": challenge.challenge_type,
            "challenge_nonce": challenge.challenge_nonce,
            "instruction": challenge.instruction,
            "expires_at": fresh_expiry.isoformat(),
            "min_frames": settings.IDENTITY_LIVENESS_MIN_FRAMES,
            "max_frames": settings.IDENTITY_LIVENESS_MAX_FRAMES,
        }

    async def process_selfie(
        self,
        user: User,
        frames_bytes: list[bytes],
        challenge_type: str,
        challenge_nonce: str,
        session_id: str,
    ) -> dict[str, Any]:
        record = await self.get_or_create_record(user)

        if record.status == VerificationStatus.VERIFIED.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Identity is already verified.",
            )

        if not record.document_screened or not record.session_id or not record.document_image_filename:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please complete Bangladesh NID screening before submitting a selfie.",
            )

        expires_at = _ensure_utc(record.session_expires_at)
        if (
            session_id != record.session_id
            or not record.liveness_challenge_nonce
            or challenge_nonce != record.liveness_challenge_nonce
            or expires_at is None
            or _utcnow() > expires_at
        ):
            await self._wipe_session(record)
            record.attempt_count += 1
            record.status = VerificationStatus.INCONCLUSIVE.value
            record.id_photo_matched = False
            record.verification_outcome = "SESSION_EXPIRED"
            record.decision_reason = "Liveness session expired or invalid. Please start a fresh attempt."
            record.verification_method = VERIFICATION_METHOD_V2
            record.verification_version = VERIFICATION_VERSION_V2
            await self._sync_user_status(user.id, VerificationStatus.INCONCLUSIVE)
            await self.db.flush()
            return {
                "status": "INCONCLUSIVE",
                "passed": False,
                "liveness_score": 0.0,
                "can_retry": True,
                "id_photo_matched": False,
                "session_id": None,
                "message": record.decision_reason,
            }

        # Single-use nonce: consume immediately so it cannot be replayed
        expected_challenge = record.liveness_challenge_type
        record.liveness_challenge_nonce = None

        if not frames_bytes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Camera frame sequence is required.",
            )

        for frame in frames_bytes:
            if not self.storage.validate_file_size(frame):
                await self._wipe_session(record)
                await self.db.flush()
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Selfie frame exceeds maximum size of {settings.IDENTITY_DOCUMENT_MAX_SIZE_MB}MB.",
                )

        try:
            liveness_res = await self.liveness.verify_frames(
                frames_bytes=frames_bytes,
                challenge_type=challenge_type,
                expected_challenge_type=expected_challenge,
                session_expires_at=expires_at,
            )
        except VerificationUnavailableException:
            await self._wipe_session(record)
            record.attempt_count += 1
            record.status = VerificationStatus.FAILED.value
            record.id_photo_matched = False
            record.verification_outcome = "SYSTEM_UNAVAILABLE"
            record.decision_reason = "Verification temporarily unavailable."
            await self.db.flush()
            raise

        liveness_score = round(float(liveness_res.confidence), 4)
        record.liveness_score = liveness_score
        record.liveness_challenge_type = challenge_type

        if not liveness_res.passed or liveness_res.selected_frame_bytes is None:
            await self._wipe_session(record)
            record.attempt_count += 1
            record.status = VerificationStatus.INCONCLUSIVE.value
            record.face_match_score = None
            record.id_photo_matched = False
            record.verification_outcome = "LIVENESS_INCONCLUSIVE"
            record.decision_reason = (
                liveness_res.error
                or "Liveness check was inconclusive. Please try again in even lighting."
            )
            record.verification_method = VERIFICATION_METHOD_V2
            record.verification_version = VERIFICATION_VERSION_V2
            await self._sync_user_status(user.id, VerificationStatus.INCONCLUSIVE)
            await self.db.flush()

            logger.info(
                "identity_liveness_inconclusive",
                user_id=str(user.id),
                liveness_score=liveness_score,
            )
            return {
                "status": "INCONCLUSIVE",
                "passed": False,
                "liveness_score": liveness_score,
                "can_retry": True,
                "id_photo_matched": False,
                "session_id": None,
                "message": record.decision_reason,
            }

        selfie_key = await self.storage.save_selfie_image(
            liveness_res.selected_frame_bytes,
            "image/jpeg",
            session_id=record.session_id,
        )
        record.selfie_image_filename = selfie_key
        record.status = VerificationStatus.PROCESSING.value
        record.id_photo_matched = False
        await self.db.flush()

        logger.info(
            "identity_selfie_accepted",
            user_id=str(user.id),
            liveness_score=liveness_score,
        )
        return {
            "status": "SELFIE_ACCEPTED",
            "passed": True,
            "liveness_score": liveness_score,
            "can_retry": False,
            "id_photo_matched": False,
            "session_id": record.session_id,
            "message": "Live selfie frames accepted. Completing face verification.",
        }

    async def complete_verification(
        self,
        user: User,
        session_id: str | None = None,
    ) -> dict[str, Any]:
        record = await self.get_or_create_record(user)

        if record.status == VerificationStatus.VERIFIED.value:
            return {
                "status": VerificationStatus.VERIFIED.value,
                "face_match_score": float(record.face_match_score) if record.face_match_score is not None else None,
                "liveness_score": float(record.liveness_score) if record.liveness_score is not None else None,
                "id_photo_matched": bool(record.id_photo_matched),
                "verification_outcome": record.verification_outcome or "ALREADY_VERIFIED",
                "verification_version": record.verification_version,
                "auto_approval_enabled": settings.IDENTITY_AUTO_APPROVAL_ENABLED,
                "can_retry": False,
                "message": "Your identity is verified.",
            }

        active_session = record.session_id
        try:
            expires_at = _ensure_utc(record.session_expires_at)
            if (
                not active_session
                or (session_id is not None and session_id != active_session)
                or expires_at is None
                or _utcnow() > expires_at
                or not record.document_screened
                or not record.document_image_filename
                or not record.selfie_image_filename
                or record.liveness_score is None
                or float(record.liveness_score) < settings.IDENTITY_LIVENESS_MIN_SCORE
            ):
                record.attempt_count += 1
                record.status = VerificationStatus.INCONCLUSIVE.value
                record.id_photo_matched = False
                record.verification_outcome = "INCONCLUSIVE"
                record.decision_reason = (
                    "Document screening and live selfie checks were incomplete or expired for this attempt. Please try again."
                )
                record.verification_method = VERIFICATION_METHOD_V2
                record.verification_version = VERIFICATION_VERSION_V2
                await self._sync_user_status(user.id, VerificationStatus.INCONCLUSIVE)
                await self.db.flush()
                return {
                    "status": record.status,
                    "face_match_score": None,
                    "liveness_score": float(record.liveness_score) if record.liveness_score is not None else None,
                    "id_photo_matched": False,
                    "verification_outcome": record.verification_outcome,
                    "verification_version": record.verification_version,
                    "auto_approval_enabled": settings.IDENTITY_AUTO_APPROVAL_ENABLED,
                    "can_retry": True,
                    "message": record.decision_reason,
                }

            portrait_bytes = await self.storage.load_file(record.document_image_filename)
            selfie_bytes = await self.storage.load_file(record.selfie_image_filename)
            if not portrait_bytes or not selfie_bytes:
                record.attempt_count += 1
                record.status = VerificationStatus.INCONCLUSIVE.value
                record.id_photo_matched = False
                record.verification_outcome = "EVIDENCE_EXPIRED"
                record.decision_reason = "Transient verification files expired. Please start a fresh attempt."
                await self._sync_user_status(user.id, VerificationStatus.INCONCLUSIVE)
                await self.db.flush()
                return {
                    "status": record.status,
                    "face_match_score": None,
                    "liveness_score": float(record.liveness_score) if record.liveness_score is not None else None,
                    "id_photo_matched": False,
                    "verification_outcome": record.verification_outcome,
                    "verification_version": VERIFICATION_VERSION_V2,
                    "auto_approval_enabled": settings.IDENTITY_AUTO_APPROVAL_ENABLED,
                    "can_retry": True,
                    "message": record.decision_reason,
                }

            portrait_embedding = await self.face_recognition.generate_embedding(portrait_bytes)
            selfie_embedding = await self.face_recognition.generate_embedding(selfie_bytes)

            if portrait_embedding is None or selfie_embedding is None:
                record.attempt_count += 1
                record.status = VerificationStatus.INCONCLUSIVE.value
                record.id_photo_matched = False
                record.face_match_score = None
                record.verification_outcome = "FACE_EXTRACTION_INCONCLUSIVE"
                record.decision_reason = "Could not extract a clear facial template from both captures. Please try again."
                record.verification_method = VERIFICATION_METHOD_V2
                record.verification_version = VERIFICATION_VERSION_V2
                await self._sync_user_status(user.id, VerificationStatus.INCONCLUSIVE)
                await self.db.flush()
                return {
                    "status": record.status,
                    "face_match_score": None,
                    "liveness_score": float(record.liveness_score),
                    "id_photo_matched": False,
                    "verification_outcome": record.verification_outcome,
                    "verification_version": record.verification_version,
                    "auto_approval_enabled": settings.IDENTITY_AUTO_APPROVAL_ENABLED,
                    "can_retry": True,
                    "message": record.decision_reason,
                }

            comparison = self.face_recognition.compare_embeddings(portrait_embedding, selfie_embedding)
            score = round(float(comparison.similarity_score), 4)
            record.face_match_score = score
            record.attempt_count += 1
            record.verification_method = VERIFICATION_METHOD_V2
            record.verification_version = VERIFICATION_VERSION_V2

            if comparison.passed:
                record.id_photo_matched = True
                record.verification_outcome = "ID_PHOTO_MATCHED"
                if settings.IDENTITY_AUTO_APPROVAL_ENABLED:
                    final_status = VerificationStatus.VERIFIED
                    record.verified_at = _utcnow()
                    record.retention_expires_at = _utcnow()
                    record.decision_reason = "ID photo matched"
                else:
                    # Auto-approval remains disabled until liveness & threshold benchmarks pass
                    final_status = VerificationStatus.INCONCLUSIVE
                    record.verified_at = None
                    record.decision_reason = (
                        "ID photo matched on automated screening, but automatic booking approval is "
                        "currently disabled until liveness and face-match thresholds are evaluated on representative captures."
                    )
            elif score >= settings.IDENTITY_SFACE_INCONCLUSIVE_THRESHOLD:
                final_status = VerificationStatus.INCONCLUSIVE
                record.id_photo_matched = False
                record.verified_at = None
                record.verification_outcome = "INCONCLUSIVE"
                record.decision_reason = (
                    "Face match score was inconclusive. Please retry in bright, even lighting without glare."
                )
            else:
                final_status = VerificationStatus.FAILED
                record.id_photo_matched = False
                record.verified_at = None
                record.verification_outcome = "FACE_MISMATCH"
                record.decision_reason = "Selfie face did not match the NID card portrait."

            record.status = final_status.value
            await self._sync_user_status(user.id, final_status)
            await self.db.flush()

            logger.info(
                "identity_verification_completed",
                user_id=str(user.id),
                status=final_status.value,
                id_photo_matched=record.id_photo_matched,
                face_match_score=score,
                auto_approval_enabled=settings.IDENTITY_AUTO_APPROVAL_ENABLED,
            )

            return {
                "status": final_status.value,
                "face_match_score": score,
                "liveness_score": float(record.liveness_score),
                "id_photo_matched": record.id_photo_matched,
                "verification_outcome": record.verification_outcome,
                "verification_version": record.verification_version,
                "auto_approval_enabled": settings.IDENTITY_AUTO_APPROVAL_ENABLED,
                "can_retry": final_status != VerificationStatus.VERIFIED,
                "message": record.decision_reason,
            }
        except VerificationUnavailableException:
            record.attempt_count += 1
            record.status = VerificationStatus.FAILED.value
            record.id_photo_matched = False
            record.verification_outcome = "SYSTEM_UNAVAILABLE"
            record.decision_reason = "Verification temporarily unavailable."
            await self._sync_user_status(user.id, VerificationStatus.FAILED)
            await self.db.flush()
            raise
        finally:
            self._clear_transient_fields(record)
            if active_session:
                await self.storage.cleanup_session_dir(active_session)
            await self.db.flush()

    async def get_status(self, user: User) -> dict[str, Any]:
        record = await self.get_or_create_record(user)
        return {
            "status": record.status,
            "attempt_count": record.attempt_count,
            "card_format": record.card_format,
            "document_type": record.document_type,
            "document_number_masked": record.document_number_masked,
            "face_match_score": float(record.face_match_score) if record.face_match_score is not None else None,
            "liveness_score": float(record.liveness_score) if record.liveness_score is not None else None,
            "id_photo_matched": bool(record.id_photo_matched),
            "verification_outcome": record.verification_outcome,
            "decision_reason": record.decision_reason,
            "verification_method": record.verification_method,
            "verification_version": record.verification_version,
            "auto_approval_enabled": settings.IDENTITY_AUTO_APPROVAL_ENABLED,
            "consent_given": record.consent_given,
            "consent_at": record.consent_at,
            "verified_at": record.verified_at,
            "supported_formats": SUPPORTED_DOCUMENT_FORMATS,
            "can_retry": record.status != VerificationStatus.VERIFIED.value,
        }
