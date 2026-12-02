"""
RentHub — Real Self-Hosted Face Recognition Service (OpenCV SFace)

Uses bundled OpenCV SFace ONNX (`face_recognition_sface_2021dec.onnx`, Apache-2.0)
together with YuNet 5-point landmark alignment (`alignCrop`) and cosine similarity.

Fail-closed: if OpenCV or either required ONNX model fails to load, raises
`VerificationUnavailableException("Verification temporarily unavailable.")`.
No grayscale brightness or mock fallback exists.
"""

from __future__ import annotations

import abc
import asyncio
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from app.core.config import settings
from app.core.exceptions import VerificationUnavailableException
from app.core.logging import get_logger
from app.services.identity_verification.face_detection import (
    FaceLocation,
    YuNetFaceDetectionProvider,
    decode_image_bgr,
    get_face_detection_service,
)

logger = get_logger(__name__)

_BACKEND_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_SFACE_MODEL_PATH = (
    _BACKEND_ROOT / "assets" / "identity_verification" / "models" / "face_recognition_sface_2021dec.onnx"
)


@dataclass
class FaceEmbedding:
    """128-dimensional L2-normalized SFace embedding vector."""

    vector: list[float]

    def __len__(self) -> int:
        return len(self.vector)


@dataclass
class FaceComparisonResult:
    similarity_score: float
    passed: bool
    error: str | None = None


class FaceRecognitionService(abc.ABC):
    """Abstract interface for face recognition."""

    @abc.abstractmethod
    async def generate_embedding(
        self,
        image_bytes: bytes,
        face_location: FaceLocation | None = None,
    ) -> FaceEmbedding | None:
        ...

    @abc.abstractmethod
    def compare_embeddings(
        self,
        embedding1: FaceEmbedding,
        embedding2: FaceEmbedding,
    ) -> FaceComparisonResult:
        ...


def resolve_sface_model_path() -> Path:
    if settings.IDENTITY_MODELS_DIR:
        return Path(settings.IDENTITY_MODELS_DIR) / "face_recognition_sface_2021dec.onnx"
    return DEFAULT_SFACE_MODEL_PATH


class SFaceRecognitionProvider(FaceRecognitionService):
    """OpenCV SFace ONNX provider with strict fail-closed model loading."""

    _lock = threading.Lock()

    def __init__(
        self,
        model_path: Path | None = None,
        detector: YuNetFaceDetectionProvider | None = None,
    ) -> None:
        self.model_path = model_path or resolve_sface_model_path()
        self.detector = detector or get_face_detection_service()
        self._recognizer: Any = None

    def _ensure_recognizer(self) -> Any:
        try:
            import cv2
        except Exception as exc:
            logger.error("opencv_unavailable", error=str(exc))
            raise VerificationUnavailableException() from exc

        if not self.model_path.exists() or self.model_path.stat().st_size == 0:
            logger.error("sface_model_missing", path=str(self.model_path))
            raise VerificationUnavailableException()

        with self._lock:
            if self._recognizer is None:
                try:
                    self._recognizer = cv2.FaceRecognizerSF.create(str(self.model_path), "")
                except Exception as exc:
                    logger.error("sface_model_load_failed", error=str(exc))
                    raise VerificationUnavailableException() from exc
            return self._recognizer

    def ensure_ready(self) -> None:
        """Verify both YuNet and SFace models load cleanly."""
        self.detector._ensure_detector(320, 320)
        self._ensure_recognizer()

    async def generate_embedding(
        self,
        image_bytes: bytes,
        face_location: FaceLocation | None = None,
    ) -> FaceEmbedding | None:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self._encode_sync, image_bytes, face_location)

    def _encode_sync(
        self,
        image_bytes: bytes,
        face_location: FaceLocation | None = None,
    ) -> FaceEmbedding | None:
        recognizer = self._ensure_recognizer()
        bgr = decode_image_bgr(image_bytes)
        if bgr is None:
            return None

        raw_row = face_location.raw_row if face_location is not None else None
        if raw_row is None:
            det_res = self.detector.detect_bgr_sync(bgr, min_face_pixels=36)
            if not det_res.passed or not det_res.face_locations:
                return None
            raw_row = det_res.face_locations[0].raw_row

        if raw_row is None:
            return None

        try:
            with self._lock:
                aligned = recognizer.alignCrop(bgr, raw_row)
                feat = recognizer.feature(aligned)
        except Exception as exc:
            logger.error("sface_inference_failed", error=str(exc))
            raise VerificationUnavailableException() from exc

        arr = np.asarray(feat, dtype=np.float32).flatten()
        if arr.size == 0:
            return None
        norm = float(np.linalg.norm(arr))
        if norm > 0.0:
            arr = arr / norm
        return FaceEmbedding(vector=arr.tolist())

    def compare_embeddings(
        self,
        embedding1: FaceEmbedding,
        embedding2: FaceEmbedding,
    ) -> FaceComparisonResult:
        """Compute SFace cosine similarity (OpenCV SFace official threshold is 0.363)."""
        recognizer = self._ensure_recognizer()
        try:
            import cv2

            v1 = np.asarray(embedding1.vector, dtype=np.float32).reshape(1, -1)
            v2 = np.asarray(embedding2.vector, dtype=np.float32).reshape(1, -1)
            if v1.shape != v2.shape or v1.size == 0:
                return FaceComparisonResult(
                    similarity_score=0.0,
                    passed=False,
                    error="Incompatible face embedding shapes.",
                )
            with self._lock:
                score = float(recognizer.match(v1, v2, cv2.FaceRecognizerSF_FR_COSINE))
            score = max(-1.0, min(1.0, score))
            return FaceComparisonResult(
                similarity_score=score,
                passed=score >= settings.IDENTITY_SFACE_COSINE_THRESHOLD,
            )
        except VerificationUnavailableException:
            raise
        except Exception as exc:
            logger.error("face_comparison_error", error=str(exc))
            return FaceComparisonResult(
                similarity_score=0.0,
                passed=False,
                error="Failed to compare facial embeddings.",
            )


_recognition_instance: SFaceRecognitionProvider | None = None


def get_face_recognition_service() -> SFaceRecognitionProvider:
    global _recognition_instance
    if _recognition_instance is None:
        _recognition_instance = SFaceRecognitionProvider()
    return _recognition_instance


def reset_face_recognition_provider() -> None:
    """Reset singleton cache (used in tests)."""
    global _recognition_instance
    _recognition_instance = None
