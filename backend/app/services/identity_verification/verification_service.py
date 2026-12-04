"""
RentHub — Manual Admin Identity Verification Service with Background NID OCR

Workflow:
1. Consent (`record_consent`)
2. Fast Document Upload (`process_documents`): validates & stores both NID front/back
   privately (`PrivateStorageService` + DB backup for restart recovery), generates a
   `draft_id`, and dispatches independent background OCR jobs for front and back sides.
3. Recheck Draft (`get_draft`, `retry_draft_ocr`, `update_draft_fields`, `confirm_extracted_info`):
   - Frontend opens review page immediately once images are saved.
   - Polls draft OCR status; preserves concurrent manual edits; supports independent
     side rotation & retry without re-uploading.
   - Keeps `original_extracted_info_json` separate from user-confirmed `extracted_info_json`.
4. Guided Face Capture (`process_face_video_frames`) -> sets `MANUAL_REVIEW`.
5. Admin Dashboard Review (`admin_review`) -> APPROVE / REJECT / REQUEST_RETRY / REVOKE.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import secrets
import uuid
import weakref
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import settings
from app.core.exceptions import NotFoundException
from app.core.logging import get_logger
from app.database.session import AsyncSessionLocal
from app.models.identity_verification import IdentityVerification, VerificationStatus
from app.models.notification import Notification
from app.models.user import User
from app.repositories.identity_verification import IdentityVerificationRepository
from app.repositories.user import UserRepository
from app.services.email import EmailService
from app.services.identity_verification.face_detection import decode_image_bgr
from app.services.identity_verification.liveness import get_liveness_service
from app.services.identity_verification.nid_extractor import (
    NIDExtractionService,
    data_uri_to_bytes,
    encode_bgr_to_jpeg_bytes,
    get_nid_extraction_service,
    jpeg_bytes_to_data_uri,
    rotate_image_bytes,
)
from app.services.identity_verification.private_storage import (
    PrivateStorageService,
    get_private_storage,
)

logger = get_logger(__name__)

VERIFICATION_VERSION_MANUAL = "v3_manual_review"
VERIFICATION_METHOD_MANUAL = "MANUAL_ADMIN_REVIEW"

SUBMISSION_CONFIRMATION_MESSAGE = (
    "Your documents have been submitted. A RentHub administrator will review them. "
    "You can check your verification status here."
)

_ACTIVE_OCR_TASKS: dict[str, asyncio.Task[Any]] = {}
_OCR_SESSION_FACTORY_OVERRIDE: async_sessionmaker[AsyncSession] | None = None
_LOOP_SEMAPHORES: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore] = weakref.WeakKeyDictionary()


def _get_ocr_semaphore() -> asyncio.Semaphore:
    loop = asyncio.get_running_loop()
    sem = _LOOP_SEMAPHORES.get(loop)
    if sem is None:
        sem = asyncio.Semaphore(1)
        _LOOP_SEMAPHORES[loop] = sem
    return sem


def set_ocr_session_factory(factory: async_sessionmaker[AsyncSession] | None) -> None:
    """Allow isolated tests to bind background OCR workers to the test DB engine."""
    global _OCR_SESSION_FACTORY_OVERRIDE
    _OCR_SESSION_FACTORY_OVERRIDE = factory


def get_ocr_session_factory() -> async_sessionmaker[AsyncSession]:
    return _OCR_SESSION_FACTORY_OVERRIDE or AsyncSessionLocal


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _hash_email_otp(user_id: uuid.UUID, code: str) -> str:
    return hashlib.sha256(f"{user_id}:{code}".encode("utf-8")).hexdigest()


def _mask_email(email: str) -> str:
    local, _, domain = (email or "").partition("@")
    if not local or not domain:
        return email or ""
    if len(local) <= 2:
        return f"{local[0]}***@{domain}"
    return f"{local[:2]}***@{domain}"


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


async def _load_side_bytes(
    record: IdentityVerification,
    side: str,
    storage: PrivateStorageService,
) -> bytes | None:
    if record.draft_id:
        disk_bytes = await storage.load_draft_image(record.draft_id, side)
        if disk_bytes:
            return disk_bytes
    uri = record.nid_front_image_data if side == "front" else record.nid_back_image_data
    if uri:
        try:
            return data_uri_to_bytes(uri)
        except Exception:
            return None
    return None


async def run_ocr_job_for_draft(
    draft_id: str,
    sides: tuple[str, ...] = ("front", "back"),
    *,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    extractor: NIDExtractionService | None = None,
    storage: PrivateStorageService | None = None,
) -> None:
    """
    Execute independent front and/or back NID OCR in the background and persist results.
    Safe against concurrent user edits and server restarts.
    """
    factory = session_factory or get_ocr_session_factory()
    ext = extractor or get_nid_extraction_service()
    priv = storage or get_private_storage()

    # Load saved bytes & mark sides PROCESSING first
    front_bytes: bytes | None = None
    back_bytes: bytes | None = None

    async with factory() as db:
        stmt = select(IdentityVerification).where(
            IdentityVerification.draft_id == draft_id,
            IdentityVerification.deleted_at.is_(None),
        )
        res = await db.execute(stmt)
        record = res.scalar_one_or_none()
        if not record:
            return

        if "front" in sides:
            record.front_ocr_status = "PROCESSING"
            record.front_ocr_error = None
            front_bytes = await _load_side_bytes(record, "front", priv)
        if "back" in sides:
            record.back_ocr_status = "PROCESSING"
            record.back_ocr_error = None
            back_bytes = await _load_side_bytes(record, "back", priv)
        await db.commit()

    # Run requested OCR sides independently so one completing/failing never blocks the other
    async def process_one(side: str, raw_bytes: bytes | None) -> None:
        if raw_bytes is None:
            result_fields: dict[str, str] = {}
            side_status = "FAILED"
            side_err: str | None = f"Saved NID {side} photo could not be loaded."
            card_fmt = None
            metrics = {"decode_ms": 0, "ocr_ms": 0, "parse_ms": 0}
        else:
            async with _get_ocr_semaphore():
                side_res = (
                    await ext.extract_front(raw_bytes)
                    if side == "front"
                    else await ext.extract_back(raw_bytes)
                )
            result_fields = side_res.fields
            side_status = side_res.status
            side_err = side_res.error
            card_fmt = side_res.card_format
            metrics = {
                "decode_ms": side_res.decode_ms,
                "ocr_ms": side_res.ocr_ms,
                "parse_ms": side_res.parse_ms,
            }

        async with factory() as db:
            stmt = select(IdentityVerification).where(
                IdentityVerification.draft_id == draft_id,
                IdentityVerification.deleted_at.is_(None),
            )
            res = await db.execute(stmt)
            rec = res.scalar_one_or_none()
            if not rec:
                return

            orig = _parse_json_dict(rec.original_extracted_info_json)
            curr = _parse_json_dict(rec.extracted_info_json)
            all_metrics = _parse_json_dict(rec.ocr_metrics_json)
            edited_fields = set(curr.get("user_edited_fields") or [])

            for key, val in result_fields.items():
                if val:
                    orig[key] = str(val)
                    if key not in edited_fields and not curr.get(key):
                        curr[key] = str(val)
                else:
                    orig.setdefault(key, "")

            if side == "front":
                rec.front_ocr_status = side_status
                rec.front_ocr_error = side_err
                if card_fmt:
                    rec.card_format = card_fmt
                    orig["card_format"] = card_fmt
                    curr.setdefault("card_format", card_fmt)
                nid_val = curr.get("nid_number") or orig.get("nid_number")
                if nid_val:
                    rec.document_number_masked = _mask_nid(str(nid_val))
            else:
                rec.back_ocr_status = side_status
                rec.back_ocr_error = side_err

            all_metrics[side] = metrics
            rec.original_extracted_info_json = json.dumps(orig, ensure_ascii=False)
            rec.extracted_info_json = json.dumps(curr, ensure_ascii=False)
            rec.ocr_metrics_json = json.dumps(all_metrics, ensure_ascii=False)
            await db.commit()

    # Execute front then back sequentially inside the background worker so low-CPU / 512MB hosts
    # never run two Tesseract processes concurrently and fill Front fields as soon as Front finishes.
    if "front" in sides:
        await process_one("front", front_bytes)
    if "back" in sides:
        await process_one("back", back_bytes)


def schedule_draft_ocr(
    draft_id: str,
    sides: tuple[str, ...] = ("front", "back"),
    *,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    extractor: NIDExtractionService | None = None,
) -> asyncio.Task[Any]:
    """Dispatch OCR background task for a draft without blocking the upload HTTP response."""
    existing = _ACTIVE_OCR_TASKS.get(draft_id)
    if existing and not existing.done():
        existing.cancel()

    task = asyncio.create_task(
        run_ocr_job_for_draft(
            draft_id,
            sides=sides,
            session_factory=session_factory,
            extractor=extractor,
        )
    )
    _ACTIVE_OCR_TASKS[draft_id] = task
    task.add_done_callback(lambda t: _ACTIVE_OCR_TASKS.pop(draft_id, None) if _ACTIVE_OCR_TASKS.get(draft_id) is t else None)
    return task


async def wait_for_draft_ocr(draft_id: str, timeout: float = 15.0) -> None:
    """Await any active background OCR task for a draft (used in automated tests)."""
    task = _ACTIVE_OCR_TASKS.get(draft_id)
    if task and not task.done():
        await asyncio.wait_for(task, timeout=timeout)


async def recover_pending_ocr_drafts(
    *,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
) -> int:
    """Re-queue any PENDING/PROCESSING OCR drafts interrupted by a server restart."""
    factory = session_factory or get_ocr_session_factory()
    recovered = 0
    try:
        async with factory() as db:
            stmt = select(IdentityVerification).where(
                IdentityVerification.draft_id.is_not(None),
                IdentityVerification.deleted_at.is_(None),
                (
                    IdentityVerification.front_ocr_status.in_(["PENDING", "PROCESSING"])
                    | IdentityVerification.back_ocr_status.in_(["PENDING", "PROCESSING"])
                ),
            )
            res = await db.execute(stmt)
            rows = res.scalars().all()
            for row in rows:
                pending_sides: list[str] = []
                if row.front_ocr_status in ("PENDING", "PROCESSING"):
                    pending_sides.append("front")
                if row.back_ocr_status in ("PENDING", "PROCESSING"):
                    pending_sides.append("back")
                if pending_sides and row.draft_id:
                    schedule_draft_ocr(
                        row.draft_id,
                        sides=tuple(pending_sides),
                        session_factory=factory,
                    )
                    recovered += 1
        if recovered:
            logger.info("ocr_drafts_recovered_on_startup", count=recovered)
    except Exception as exc:
        logger.warning("ocr_draft_recovery_warning", error=str(exc))
    return recovered


class IdentityVerificationService:
    """Orchestrates manual NID verification with async background OCR drafts."""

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

    def _serialize_draft(self, record: IdentityVerification) -> dict[str, Any]:
        curr = _parse_json_dict(record.extracted_info_json)
        orig = _parse_json_dict(record.original_extracted_info_json)
        metrics = _parse_json_dict(record.ocr_metrics_json)
        return {
            "draft_id": record.draft_id,
            "status": record.status,
            "front_ocr_status": record.front_ocr_status,
            "back_ocr_status": record.back_ocr_status,
            "front_ocr_error": record.front_ocr_error,
            "back_ocr_error": record.back_ocr_error,
            "extracted_info": curr,
            "original_extracted_info": orig,
            "card_format": record.card_format,
            "document_number_masked": record.document_number_masked,
            "nid_front_image": record.nid_front_image_data,
            "nid_back_image": record.nid_back_image_data,
            "ocr_metrics": metrics,
        }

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
                "message": SUBMISSION_CONFIRMATION_MESSAGE,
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
        if record.status in (
            VerificationStatus.FAILED.value,
            VerificationStatus.REVOKED.value,
            VerificationStatus.INCONCLUSIVE.value,
        ):
            record.status = VerificationStatus.PENDING.value
            record.decision_reason = None
            record.review_notes = None
            await self._sync_user_status(user.id, VerificationStatus.PENDING)
        await self.db.flush()

        return {
            "consent_given": True,
            "consent_at": record.consent_at.isoformat() if record.consent_at else None,
        }

    async def send_email_verification_code(self, user: User) -> dict[str, Any]:
        """Step 2: Generate & email a 6-digit verification code (always required, including Google users)."""
        record = await self.get_or_create_record(user)

        if record.status == VerificationStatus.VERIFIED.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Identity is already verified.",
            )

        if not record.consent_given:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please accept Step 1 verification consent first.",
            )

        target_email = (user.email or "").strip()
        if not target_email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No account email address is available for verification.",
            )

        code = f"{secrets.randbelow(1_000_000):06d}"
        record.email_otp_hash = _hash_email_otp(user.id, code)
        record.email_otp_expires_at = _utcnow() + timedelta(minutes=10)
        record.email_otp_attempts = 0
        await self.db.flush()

        sent = await EmailService().send_identity_verification_otp_email(
            to_email=target_email,
            first_name=user.first_name or "User",
            code=code,
            expires_minutes=10,
        )
        if not sent and settings.is_production:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Could not deliver the verification email right now. Please try again later.",
            )

        is_dev_mail = (
            not settings.is_production
            and (
                settings.is_development
                or not settings.SMTP_HOST
                or settings.SMTP_PASSWORD == "your_smtp_password"
                or "yourdomain" in str(settings.SMTP_USER)
            )
        )
        resp: dict[str, Any] = {
            "sent": True,
            "email": target_email,
            "masked_email": _mask_email(target_email),
            "expires_in_seconds": 600,
            "message": f"We sent a 6-digit verification code to {_mask_email(target_email)}.",
        }
        if is_dev_mail:
            resp["dev_code"] = code
        return resp

    async def verify_email_verification_code(self, user: User, code: str) -> dict[str, Any]:
        """Step 2: Verify the 6-digit email OTP before unlocking NID upload."""
        record = await self.get_or_create_record(user)

        if record.status == VerificationStatus.VERIFIED.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Identity is already verified.",
            )

        if not record.consent_given:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please accept Step 1 verification consent first.",
            )

        clean_code = "".join(ch for ch in (code or "") if ch.isdigit())
        if len(clean_code) != 6:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please enter the 6-digit verification code sent to your email.",
            )

        if not record.email_otp_hash or not record.email_otp_expires_at:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No active verification code found. Please click Send Code first.",
            )

        expires_at = record.email_otp_expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)

        if _utcnow() > expires_at:
            record.email_otp_hash = None
            record.email_otp_expires_at = None
            await self.db.flush()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Verification code has expired. Please request a new code.",
            )

        if record.email_otp_attempts >= 5:
            record.email_otp_hash = None
            record.email_otp_expires_at = None
            await self.db.flush()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Too many incorrect attempts. Please request a new verification code.",
            )

        expected_hash = _hash_email_otp(user.id, clean_code)
        if not hmac.compare_digest(record.email_otp_hash, expected_hash):
            record.email_otp_attempts += 1
            await self.db.flush()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid verification code. Please check your email and try again.",
            )

        now = _utcnow()
        record.email_verified_for_identity = True
        record.email_verified_at = now
        record.email_otp_hash = None
        record.email_otp_expires_at = None
        record.email_otp_attempts = 0
        user_obj = await self.user_repo.get(user.id)
        if user_obj and not user_obj.is_email_verified:
            user_obj.is_email_verified = True
        await self.db.flush()

        return {
            "email_verified": True,
            "email_verified_at": now.isoformat(),
            "message": "Email verified. Please proceed to upload your Bangladesh NID.",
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
        schedule_background_ocr: bool = True,
    ) -> dict[str, Any]:
        """Validate & store NID front/back immediately, return draft_id, and start background OCR."""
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

        if not record.email_verified_for_identity:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please complete Step 2 (Email Verification) before uploading NID images.",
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

        loop = asyncio.get_running_loop()
        try:
            front_jpg, front_uri, front_dec_ms = await loop.run_in_executor(
                None, self.extractor.prepare_uploaded_image_sync, front_bytes
            )
            back_jpg, back_uri, back_dec_ms = await loop.run_in_executor(
                None, self.extractor.prepare_uploaded_image_sync, back_bytes
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

        draft_id = uuid.uuid4().hex
        await self.storage.save_draft_image(draft_id, "front", front_jpg)
        await self.storage.save_draft_image(draft_id, "back", back_jpg)

        empty_fields = {
            "name_en": "",
            "name_bn": "",
            "full_name": "",
            "nid_number": "",
            "date_of_birth": "",
            "father_name": "",
            "mother_name": "",
            "address": "",
            "blood_group": "",
            "user_confirmed": False,
        }

        record.draft_id = draft_id
        record.nid_front_image_data = front_uri
        record.nid_back_image_data = back_uri
        record.front_ocr_status = "PENDING"
        record.back_ocr_status = "PENDING"
        record.front_ocr_error = None
        record.back_ocr_error = None
        record.original_extracted_info_json = json.dumps(empty_fields, ensure_ascii=False)
        record.extracted_info_json = json.dumps(empty_fields, ensure_ascii=False)
        record.ocr_metrics_json = json.dumps(
            {
                "front_upload_decode_ms": front_dec_ms,
                "back_upload_decode_ms": back_dec_ms,
            }
        )
        record.document_type = "NID"
        record.document_screened = True
        record.status = VerificationStatus.PENDING.value
        record.verification_method = VERIFICATION_METHOD_MANUAL
        record.verification_version = VERIFICATION_VERSION_MANUAL
        record.decision_reason = None

        await self._sync_user_status(user.id, VerificationStatus.PENDING)
        await self.db.commit()

        if schedule_background_ocr:
            schedule_draft_ocr(draft_id, sides=("front", "back"), extractor=self.extractor)

        logger.info(
            "manual_nid_draft_saved",
            user_id=str(user.id),
            draft_id=draft_id,
            front_decode_ms=front_dec_ms,
            back_decode_ms=back_dec_ms,
        )

        return {
            "status": "DOCUMENTS_UPLOADED",
            "draft_id": draft_id,
            "front_ocr_status": "PENDING",
            "back_ocr_status": "PENDING",
            "extracted_info": empty_fields,
            "message": "Photos saved. Reading your NID details…",
        }

    async def get_draft(self, user: User, draft_id: str | None = None) -> dict[str, Any]:
        record = await self.get_or_create_record(user)
        if draft_id and record.draft_id and draft_id != record.draft_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Verification draft not found.",
            )
        if not record.nid_front_image_data or not record.nid_back_image_data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No uploaded NID photos found. Please upload both sides first.",
            )
        return self._serialize_draft(record)

    async def retry_draft_ocr(
        self,
        user: User,
        *,
        draft_id: str,
        side: str = "all",
        rotate_front_deg: int = 0,
        rotate_back_deg: int = 0,
        schedule_background_ocr: bool = True,
    ) -> dict[str, Any]:
        record = await self.get_or_create_record(user)
        if not record.draft_id or record.draft_id != draft_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Verification draft not found.",
            )

        target_sides: list[str] = []
        if side in ("front", "all"):
            target_sides.append("front")
        if side in ("back", "all"):
            target_sides.append("back")
        if not target_sides:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid side. Must be front, back, or all.",
            )

        # Rotate saved images in-place if requested (without requiring re-upload)
        if rotate_front_deg % 360 != 0:
            raw_f = await _load_side_bytes(record, "front", self.storage)
            if raw_f:
                rot_bytes, rot_uri = rotate_image_bytes(raw_f, rotate_front_deg)
                await self.storage.save_draft_image(draft_id, "front", rot_bytes)
                record.nid_front_image_data = rot_uri
                if "front" not in target_sides:
                    target_sides.append("front")

        if rotate_back_deg % 360 != 0:
            raw_b = await _load_side_bytes(record, "back", self.storage)
            if raw_b:
                rot_bytes, rot_uri = rotate_image_bytes(raw_b, rotate_back_deg)
                await self.storage.save_draft_image(draft_id, "back", rot_bytes)
                record.nid_back_image_data = rot_uri
                if "back" not in target_sides:
                    target_sides.append("back")

        if "front" in target_sides:
            record.front_ocr_status = "PENDING"
            record.front_ocr_error = None
        if "back" in target_sides:
            record.back_ocr_status = "PENDING"
            record.back_ocr_error = None

        await self.db.commit()

        if schedule_background_ocr:
            schedule_draft_ocr(
                draft_id,
                sides=tuple(target_sides),
                extractor=self.extractor,
            )

        return self._serialize_draft(record)

    async def save_draft_fields(
        self,
        user: User,
        payload: dict[str, Any],
        *,
        confirm: bool = False,
    ) -> dict[str, Any]:
        """Save user edits (during or after OCR) without clobbering original OCR output."""
        record = await self.get_or_create_record(user)

        if not record.nid_front_image_data or not record.nid_back_image_data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please upload both NID front and back images first.",
            )

        existing = _parse_json_dict(record.extracted_info_json)
        name_en = str(payload.get("name_en") or "").strip()
        name_bn = str(payload.get("name_bn") or "").strip()
        full_name = str(payload.get("full_name") or "").strip() or name_en or name_bn
        if not name_en and full_name and not name_bn:
            name_en = full_name

        # Keep NID strictly as string to preserve leading zeros
        nid_number = str(payload.get("nid_number") or "").strip()
        date_of_birth = str(payload.get("date_of_birth") or "").strip()
        father_name = str(payload.get("father_name") or "").strip()
        mother_name = str(payload.get("mother_name") or "").strip()
        address = str(payload.get("address") or "").strip()
        blood_group = str(payload.get("blood_group") or "").strip()
        edited_fields = list(
            set(existing.get("user_edited_fields") or [])
            | set(payload.get("user_edited_fields") or [])
        )

        if confirm:
            if not full_name or not nid_number or not date_of_birth:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Name, NID Number, and Date of Birth are required.",
                )

        updated = {
            "name_en": name_en,
            "name_bn": name_bn,
            "full_name": full_name,
            "nid_number": nid_number,
            "date_of_birth": date_of_birth,
            "father_name": father_name,
            "mother_name": mother_name,
            "address": address,
            "blood_group": blood_group,
            "card_format": existing.get("card_format") or record.card_format or "BD_NID",
            "user_edited_fields": edited_fields,
            "user_confirmed": bool(confirm),
        }

        record.extracted_info_json = json.dumps(updated, ensure_ascii=False)
        if nid_number:
            record.document_number_masked = _mask_nid(nid_number)
        await self.db.flush()

        return {
            "status": "INFO_CONFIRMED" if confirm else "DRAFT_SAVED",
            "extracted_info": updated,
            "message": (
                "NID details confirmed. Continue to guided face capture."
                if confirm
                else "Draft edits saved."
            ),
        }

    async def confirm_extracted_info(
        self,
        user: User,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        return await self.save_draft_fields(user, payload, confirm=True)

    async def issue_selfie_challenge(self, user: User) -> dict[str, Any]:
        """Issue a fresh randomized blink+turn challenge bound to the signed-in user & NID draft."""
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
                detail="Please recheck and confirm your NID information before starting video capture.",
            )

        liveness = get_liveness_service()
        challenge = liveness.generate_video_challenge(
            user_id=user.id,
            draft_id=record.draft_id,
        )
        record.liveness_challenge_nonce = challenge["nonce"]
        record.liveness_challenge_type = "+".join(challenge["actions"])
        record.selfie_challenge_json = json.dumps(challenge, ensure_ascii=False)
        await self.db.flush()

        return {
            "nonce": challenge["nonce"],
            "draft_id": challenge["draft_id"],
            "turn_direction": challenge["turn_direction"],
            "actions": challenge["actions"],
            "steps": challenge["steps"],
            "issued_at": challenge["issued_at"],
            "expires_at": challenge["expires_at"],
        }

    async def process_selfie_video(
        self,
        user: User,
        *,
        video_bytes: bytes,
        content_type: str,
        filename: str | None,
        challenge_nonce: str,
    ) -> dict[str, Any]:
        """
        Evaluate continuous selfie video on the backend using locally hosted landmarks,
        store private clip + timestamps on pass, or raise specific retry error preserving NID state.
        """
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
                detail="Please recheck and confirm your NID information before submitting selfie video.",
            )

        if not challenge_nonce or not record.selfie_challenge_json:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No active selfie challenge found. Please start a fresh recording.",
            )

        expected_challenge = _parse_json_dict(record.selfie_challenge_json)
        if expected_challenge.get("nonce") != challenge_nonce:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Selfie challenge token is stale or invalid. Please record a fresh video.",
            )

        ok_type, resolved_mime = self.storage.validate_video_content_type(
            content_type, video_bytes=video_bytes, filename=filename
        )
        if not ok_type:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unsupported selfie video format. Please record using the camera prompt.",
            )

        if not self.storage.validate_video_size(video_bytes):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Recorded selfie video is empty or too large (max 25 MB). Please retake.",
            )

        liveness = get_liveness_service()
        eval_res = await liveness.evaluate_selfie_video(
            video_bytes=video_bytes,
            mime_type=resolved_mime or content_type,
            expected_challenge=expected_challenge,
            user_id=user.id,
        )
        if not eval_res.passed:
            # Preserve NID uploads and confirmed OCR fields cleanly so retry works seamlessly
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=eval_res.error or "Selfie verification could not confirm both turn and blink. Please retry.",
            )

        # Clean up any prior video clip for this user
        if record.selfie_video_filename:
            await self.storage.delete_file(record.selfie_video_filename)

        video_key = await self.storage.save_selfie_video(
            str(user.id),
            challenge_nonce,
            video_bytes,
            resolved_mime or "video/mp4",
        )

        # Store representative keyframe thumbnails alongside playable private video
        encoded_frames: list[dict[str, str]] = []
        for lbl, jpg_bytes in eval_res.key_frames:
            encoded_frames.append(
                {
                    "label": lbl,
                    "image": jpeg_bytes_to_data_uri(jpg_bytes),
                }
            )

        challenge_record = {
            **expected_challenge,
            "completed_at": _utcnow().isoformat(),
            "evaluation": eval_res.metrics,
        }

        record.selfie_video_filename = video_key
        record.selfie_video_mime = resolved_mime or "video/mp4"
        record.selfie_challenge_json = json.dumps(challenge_record, ensure_ascii=False)
        record.selfie_frames_data = json.dumps(encoded_frames, ensure_ascii=False)
        record.liveness_score = eval_res.confidence
        record.liveness_challenge_nonce = None  # consume nonce (single-use)
        record.attempt_count += 1
        record.status = VerificationStatus.MANUAL_REVIEW.value
        record.id_photo_matched = False
        record.verification_outcome = "PENDING_ADMIN_REVIEW"
        record.verification_method = VERIFICATION_METHOD_MANUAL
        record.verification_version = VERIFICATION_VERSION_MANUAL
        record.decision_reason = SUBMISSION_CONFIRMATION_MESSAGE

        await self._sync_user_status(user.id, VerificationStatus.MANUAL_REVIEW)
        await self.db.flush()

        logger.info(
            "manual_selfie_video_submitted",
            user_id=str(user.id),
            duration_ms=eval_res.metrics.get("duration_ms"),
            frames_tracked=eval_res.metrics.get("frames_tracked"),
        )

        return {
            "status": VerificationStatus.MANUAL_REVIEW.value,
            "frames_saved": len(encoded_frames),
            "has_selfie_video": True,
            "verification_outcome": record.verification_outcome,
            "verification_version": record.verification_version,
            "message": SUBMISSION_CONFIRMATION_MESSAGE,
        }

    async def process_face_video_frames(
        self,
        user: User,
        frames: list[tuple[str, bytes]],
    ) -> dict[str, Any]:
        """Deprecated snapshot endpoint guard — requires continuous video capture with challenge nonce."""
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please complete the continuous video selfie challenge rather than static snapshots.",
        )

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
        orig = _parse_json_dict(record.original_extracted_info_json)
        frames = _parse_json_list(record.selfie_frames_data)
        return {
            "status": record.status,
            "draft_id": record.draft_id,
            "front_ocr_status": record.front_ocr_status,
            "back_ocr_status": record.back_ocr_status,
            "front_ocr_error": record.front_ocr_error,
            "back_ocr_error": record.back_ocr_error,
            "attempt_count": record.attempt_count,
            "card_format": record.card_format,
            "document_type": record.document_type,
            "document_number_masked": record.document_number_masked,
            "extracted_info": extracted,
            "original_extracted_info": orig,
            "has_nid_front": bool(record.nid_front_image_data),
            "has_nid_back": bool(record.nid_back_image_data),
            "face_frames_count": len(frames),
            "has_selfie_video": bool(record.selfie_video_filename),
            "id_photo_matched": bool(record.id_photo_matched),
            "verification_outcome": record.verification_outcome,
            "decision_reason": record.decision_reason,
            "review_notes": record.review_notes,
            "verification_method": record.verification_method,
            "verification_version": record.verification_version,
            "consent_given": record.consent_given,
            "consent_at": record.consent_at,
            "email_verified": bool(record.email_verified_for_identity),
            "email_verified_at": record.email_verified_at,
            "verification_email": user.email,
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

    async def _purge_submitted_identity_data(self, record: IdentityVerification) -> None:
        """Delete private files and clear all user-submitted NID/OCR/selfie data from DB."""
        if record.draft_id:
            await self.storage.cleanup_session_dir(f"draft_{record.draft_id}")
        if record.session_id:
            await self.storage.cleanup_session_dir(record.session_id)
        for key in (
            record.selfie_video_filename,
            record.document_image_filename,
            record.selfie_image_filename,
        ):
            if key:
                await self.storage.delete_file(key)

        record.nid_front_image_data = None
        record.nid_back_image_data = None
        record.selfie_frames_data = None
        record.selfie_video_filename = None
        record.selfie_video_mime = None
        record.selfie_challenge_json = None
        record.original_extracted_info_json = None
        record.extracted_info_json = None
        record.document_number_encrypted = None
        record.document_number_masked = None
        record.document_image_filename = None
        record.selfie_image_filename = None
        record.card_format = None
        record.draft_id = None
        record.front_ocr_status = "NOT_STARTED"
        record.back_ocr_status = "NOT_STARTED"
        record.front_ocr_error = None
        record.back_ocr_error = None
        record.ocr_metrics_json = None
        record.face_match_score = None
        record.liveness_score = None
        record.liveness_challenge_type = None
        record.liveness_challenge_nonce = None
        record.id_photo_matched = False
        record.document_screened = False
        record.consent_given = False
        record.consent_at = None
        record.email_verified_for_identity = False
        record.email_verified_at = None
        record.email_otp_hash = None
        record.email_otp_expires_at = None
        record.email_otp_attempts = 0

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
            self.db.add(
                Notification(
                    user_id=record.user_id,
                    type="identity_verification",
                    title="Identity Verification Approved",
                    body="Your identity verification has been approved. You now have full access to bookings and listing.",
                    reference_id=record.id,
                    reference_type="identity_verification",
                )
            )
        elif act == "REJECT":
            if not clean_notes or len(clean_notes) < 5:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Please provide a clear rejection reason (at least 5 characters) before rejecting.",
                )

            await self._purge_submitted_identity_data(record)
            record.status = VerificationStatus.FAILED.value
            record.verified_at = None
            record.verification_outcome = "REJECTED_BY_ADMIN"
            record.decision_reason = clean_notes
            await self._sync_user_status(record.user_id, VerificationStatus.FAILED)

            self.db.add(
                Notification(
                    user_id=record.user_id,
                    type="identity_verification",
                    title="Identity Verification Rejected — Try Again",
                    body=(
                        f"Your identity verification was rejected. Reason: {clean_notes}. "
                        "Your submitted information has been removed. Please verify again starting from Step 1 (Consent)."
                    ),
                    reference_id=record.id,
                    reference_type="identity_verification",
                )
            )

            target_user = await UserRepository(self.db).get(record.user_id)
            if target_user and target_user.email:
                try:
                    await EmailService().send_identity_verification_rejected_email(
                        to_email=target_user.email,
                        first_name=target_user.first_name or "User",
                        reason=clean_notes,
                    )
                except Exception as exc:
                    logger.warning(
                        "rejection_email_dispatch_failed",
                        user_id=str(record.user_id),
                        error=str(exc),
                    )
        elif act == "REQUEST_RETRY":
            await self._purge_submitted_identity_data(record)
            record.status = VerificationStatus.PENDING.value
            record.verified_at = None
            record.verification_outcome = "RETRY_REQUESTED"
            record.decision_reason = (
                clean_notes
                or "An admin requested a new verification capture. Please re-upload your NID front & back and live video."
            )
            await self._sync_user_status(record.user_id, VerificationStatus.PENDING)
            self.db.add(
                Notification(
                    user_id=record.user_id,
                    type="identity_verification",
                    title="Identity Verification Retry Requested",
                    body=record.decision_reason,
                    reference_id=record.id,
                    reference_type="identity_verification",
                )
            )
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
