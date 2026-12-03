"""
RentHub — Private Transient Storage for Identity Verification

Stores identity verification evidence OUTSIDE all publicly served directories
(e.g. outside `LOCAL_STORAGE_PATH` / `/uploads`).

Directory layout:
  private_storage/
  └── identity_verification/      <- NEVER statically mounted
      └── <session_id>/         <- Transient attempt folder (wiped on finish/fail/expiry)
          ├── doc_portrait_<uuid>.png
          └── selfie_<uuid>.jpg
"""

from __future__ import annotations

import os
import shutil
import time
import uuid
from pathlib import Path

import aiofiles

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

ALLOWED_CONTENT_TYPES = {
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/webp",
    "image/heic",
    "image/heif",
    "image/heic-sequence",
    "image/heif-sequence",
    "image/x-heic",
    "image/x-heif",
}

EXTENSION_MAP = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/heic": ".heic",
    "image/heif": ".heif",
    "image/heic-sequence": ".heic",
    "image/heif-sequence": ".heif",
    "image/x-heic": ".heic",
    "image/x-heif": ".heif",
}

_HEIF_BRANDS = (b"heic", b"heix", b"hevc", b"hevx", b"heim", b"heis", b"mif1", b"msf1")


class PrivateStorageService:
    """
    Handles transient, non-public filesystem storage for identity verification.

    Security invariants:
    - Root MUST NOT reside inside `LOCAL_STORAGE_PATH` (which is served via `/uploads`).
    - All paths are sanitized against path traversal.
    - Evidence is scoped to a short-lived `session_id` and deleted on completion,
      failure, restart, or TTL expiry.
    """

    def __init__(self, base_path: str | Path | None = None) -> None:
        raw_private = Path(base_path or settings.IDENTITY_PRIVATE_STORAGE_PATH)
        public_root = Path(settings.LOCAL_STORAGE_PATH).resolve()
        resolved_private = raw_private.resolve()

        if resolved_private == public_root or public_root in resolved_private.parents:
            raise RuntimeError(
                f"Unsafe IDENTITY_PRIVATE_STORAGE_PATH ({resolved_private}): "
                f"must reside strictly outside public static path ({public_root})."
            )

        self.base_path = resolved_private
        self.base_path.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self.base_path, 0o700)
        except OSError:
            pass

    def _safe_resolve(self, relative_key: str) -> Path:
        candidate = (self.base_path / relative_key).resolve()
        if candidate != self.base_path and self.base_path not in candidate.parents:
            raise ValueError("Invalid private storage path traversal attempt.")
        return candidate

    def _session_dir(self, session_id: str | None) -> Path:
        if not session_id:
            return self.base_path
        safe_session = Path(session_id).name
        if not safe_session or safe_session in (".", ".."):
            raise ValueError("Invalid session_id for private storage.")
        target = self._safe_resolve(safe_session)
        target.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(target, 0o700)
        except OSError:
            pass
        return target

    async def save_document_image(
        self,
        file_bytes: bytes,
        content_type: str,
        session_id: str | None = None,
    ) -> str:
        """Save transient NID document / cropped portrait inside session folder."""
        return await self._save(file_bytes, content_type, prefix="doc", session_id=session_id)

    async def save_selfie_image(
        self,
        file_bytes: bytes,
        content_type: str = "image/jpeg",
        session_id: str | None = None,
    ) -> str:
        """Save transient selfie frame inside session folder."""
        return await self._save(file_bytes, content_type, prefix="selfie", session_id=session_id)

    async def save_draft_image(
        self,
        draft_id: str,
        side: str,
        jpeg_bytes: bytes,
    ) -> str:
        """Save normalized draft NID image strictly inside private_storage/draft_<id>/."""
        safe_side = "front" if side == "front" else "back"
        folder = f"draft_{Path(draft_id).name}"
        target_dir = self._session_dir(folder)
        file_path = target_dir / f"{safe_side}.jpg"
        async with aiofiles.open(file_path, "wb") as f:
            await f.write(jpeg_bytes)
        try:
            os.chmod(file_path, 0o600)
        except OSError:
            pass
        return f"{folder}/{safe_side}.jpg"

    async def load_draft_image(self, draft_id: str, side: str) -> bytes | None:
        safe_side = "front" if side == "front" else "back"
        folder = f"draft_{Path(draft_id).name}"
        return await self.load_file(f"{folder}/{safe_side}.jpg")

    async def load_file(self, relative_key: str) -> bytes | None:
        """Load transient evidence bytes by relative storage key."""
        try:
            file_path = self._safe_resolve(relative_key)
        except ValueError:
            return None
        if not file_path.exists() or not file_path.is_file():
            return None
        async with aiofiles.open(file_path, "rb") as f:
            return await f.read()

    async def delete_file(self, relative_key: str) -> None:
        """Delete a stored transient file. Silent if missing."""
        try:
            file_path = self._safe_resolve(relative_key)
            file_path.unlink(missing_ok=True)
            logger.info("private_evidence_deleted", session_scoped=True)
        except (OSError, ValueError) as exc:
            logger.error("private_evidence_delete_error", error=str(exc))

    async def cleanup_session_dir(self, session_id: str | None) -> None:
        """Remove an entire transient verification session directory."""
        if not session_id:
            return
        try:
            safe_session = Path(session_id).name
            target = self._safe_resolve(safe_session)
            if target.exists() and target.is_dir():
                shutil.rmtree(target, ignore_errors=True)
                logger.info("private_session_cleaned", session_id=safe_session)
        except (OSError, ValueError) as exc:
            logger.error("private_session_cleanup_error", error=str(exc))

    def cleanup_expired_sessions(self, max_age_seconds: int | None = None) -> int:
        """Delete transient session directories/files older than TTL. Returns count removed."""
        ttl = (
            max_age_seconds
            if max_age_seconds is not None
            else settings.IDENTITY_SESSION_TTL_MINUTES * 60
        )
        now = time.time()
        removed = 0
        if not self.base_path.exists():
            return 0
        for entry in self.base_path.iterdir():
            try:
                age = now - entry.stat().st_mtime
                if age > ttl:
                    if entry.is_dir():
                        shutil.rmtree(entry, ignore_errors=True)
                    else:
                        entry.unlink(missing_ok=True)
                    removed += 1
            except OSError:
                continue
        if removed:
            logger.info("private_expired_sessions_cleaned", removed_count=removed)
        return removed

    def _is_heif_magic(self, file_bytes: bytes | None) -> bool:
        if not file_bytes or len(file_bytes) < 12:
            return False
        if file_bytes[4:8] != b"ftyp":
            return False
        return any(brand in file_bytes[8:24] for brand in _HEIF_BRANDS)

    def validate_content_type(
        self,
        content_type: str,
        file_bytes: bytes | None = None,
        filename: str | None = None,
    ) -> bool:
        normalized = (content_type or "").split(";")[0].strip().lower()
        if normalized in ALLOWED_CONTENT_TYPES:
            return True
        if normalized in ("", "application/octet-stream"):
            if self._is_heif_magic(file_bytes):
                return True
            if filename and filename.lower().endswith((".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif")):
                return True
        return self._is_heif_magic(file_bytes)

    def validate_file_size(self, file_bytes: bytes) -> bool:
        max_bytes = settings.IDENTITY_DOCUMENT_MAX_SIZE_MB * 1024 * 1024
        return len(file_bytes) <= max_bytes

    async def _save(
        self,
        file_bytes: bytes,
        content_type: str,
        prefix: str,
        session_id: str | None = None,
    ) -> str:
        extension = EXTENSION_MAP.get(content_type, ".jpg")
        filename = f"{prefix}_{uuid.uuid4().hex}{extension}"
        target_dir = self._session_dir(session_id)
        file_path = target_dir / filename

        async with aiofiles.open(file_path, "wb") as f:
            await f.write(file_bytes)
        try:
            os.chmod(file_path, 0o600)
        except OSError:
            pass

        relative_key = f"{Path(session_id).name}/{filename}" if session_id else filename
        logger.info("private_evidence_saved", prefix=prefix, size=len(file_bytes))
        return relative_key


def get_private_storage() -> PrivateStorageService:
    return PrivateStorageService()
