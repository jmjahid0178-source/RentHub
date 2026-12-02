"""
RentHub — Real Self-Hosted Face Detection Service (OpenCV YuNet)

Uses bundled OpenCV YuNet ONNX (`face_detection_yunet_2023mar.onnx`, MIT License).
Fail-closed: if OpenCV or the bundled YuNet ONNX model cannot load, raises
`VerificationUnavailableException("Verification temporarily unavailable.")`.
No fabricated/placeholder fallback detector exists.
"""

from __future__ import annotations

import abc
import asyncio
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from app.core.config import settings
from app.core.exceptions import VerificationUnavailableException
from app.core.logging import get_logger

logger = get_logger(__name__)

_BACKEND_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_YUNET_MODEL_PATH = (
    _BACKEND_ROOT / "assets" / "identity_verification" / "models" / "face_detection_yunet_2023mar.onnx"
)


@dataclass
class FaceLocation:
    """Bounding box in CSS order: (top, right, bottom, left) + YuNet metadata."""

    top: int
    right: int
    bottom: int
    left: int
    confidence: float = 0.0
    landmarks_5pt: tuple[tuple[float, float], ...] = ()
    raw_row: Any = None

    @property
    def width(self) -> int:
        return max(0, self.right - self.left)

    @property
    def height(self) -> int:
        return max(0, self.bottom - self.top)

    @property
    def center(self) -> tuple[float, float]:
        return ((self.left + self.right) / 2.0, (self.top + self.bottom) / 2.0)


@dataclass
class FaceDetectionResult:
    faces_found: int
    face_locations: list[FaceLocation] = field(default_factory=list)
    passed: bool = False
    error: str | None = None
    image_width: int = 0
    image_height: int = 0


class FaceDetectionService(abc.ABC):
    """Abstract interface for face detection."""

    @abc.abstractmethod
    async def detect_faces(
        self,
        image_bytes: bytes,
        min_face_pixels: int = 48,
    ) -> FaceDetectionResult:
        ...

    def _validate_result(
        self,
        result: FaceDetectionResult,
        min_face_pixels: int = 48,
    ) -> FaceDetectionResult:
        if result.faces_found == 0:
            result.passed = False
            result.error = (
                "No real face was detected. Please upload or capture a clear photo where one face is visible."
            )
            return result

        if result.faces_found > 1:
            result.passed = False
            result.error = "Multiple faces were detected. Please ensure only one person is visible."
            return result

        face = result.face_locations[0]
        if face.width < min_face_pixels or face.height < min_face_pixels:
            result.passed = False
            result.error = "The detected face is too small or blurry. Please move closer and capture again."
            return result

        result.passed = True
        return result


def resolve_yunet_model_path() -> Path:
    if settings.IDENTITY_MODELS_DIR:
        return Path(settings.IDENTITY_MODELS_DIR) / "face_detection_yunet_2023mar.onnx"
    return DEFAULT_YUNET_MODEL_PATH


def _cap_resolution(bgr: np.ndarray, max_dim: int = 1600) -> np.ndarray:
    """Downscale huge phone photos early to prevent memory spikes during OCR/YuNet."""
    import cv2

    h, w = bgr.shape[:2]
    longest = max(h, w)
    if longest <= max_dim:
        return bgr
    scale = max_dim / float(longest)
    return cv2.resize(
        bgr,
        (max(1, int(w * scale)), max(1, int(h * scale))),
        interpolation=cv2.INTER_AREA,
    )


def _decode_heif_with_pillow(image_bytes: bytes) -> np.ndarray | None:
    """Decode iPhone HEIC/HEIF bytes locally via pillow-heif with EXIF rotation applied."""
    try:
        import io
        import cv2
        from PIL import Image, ImageOps
        from pillow_heif import register_heif_opener

        register_heif_opener()
        with Image.open(io.BytesIO(image_bytes)) as pil_img:
            pil_img = ImageOps.exif_transpose(pil_img)
            pil_img.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
            rgb = np.asarray(pil_img.convert("RGB"), dtype=np.uint8)
            return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    except Exception:
        return None


def decode_image_bgr(image_bytes: bytes) -> np.ndarray | None:
    """Decode raw bytes (JPEG/PNG/WebP/HEIC) to BGR uint8 ndarray."""
    try:
        import cv2
    except Exception as exc:
        logger.error("opencv_import_failed", error=str(exc))
        raise VerificationUnavailableException() from exc

    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    if arr.size == 0:
        return None
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is not None:
        return _cap_resolution(img)
    return _decode_heif_with_pillow(image_bytes)


class YuNetFaceDetectionProvider(FaceDetectionService):
    """OpenCV YuNet ONNX face detector with strict fail-closed loading."""

    _lock = threading.Lock()

    def __init__(self, model_path: Path | None = None) -> None:
        self.model_path = model_path or resolve_yunet_model_path()
        self._detector: Any = None

    def _ensure_detector(self, width: int, height: int) -> Any:
        try:
            import cv2
        except Exception as exc:
            logger.error("opencv_unavailable", error=str(exc))
            raise VerificationUnavailableException() from exc

        if not self.model_path.exists() or self.model_path.stat().st_size == 0:
            logger.error("yunet_model_missing", path=str(self.model_path))
            raise VerificationUnavailableException()

        with self._lock:
            if self._detector is None:
                try:
                    self._detector = cv2.FaceDetectorYN.create(
                        str(self.model_path),
                        "",
                        (max(width, 1), max(height, 1)),
                        settings.IDENTITY_YUNET_SCORE_THRESHOLD,
                        0.3,
                        5000,
                    )
                except Exception as exc:
                    logger.error("yunet_model_load_failed", error=str(exc))
                    raise VerificationUnavailableException() from exc
            self._detector.setInputSize((max(width, 1), max(height, 1)))
            return self._detector

    def detect_bgr_sync(
        self,
        bgr_image: np.ndarray,
        min_face_pixels: int = 48,
    ) -> FaceDetectionResult:
        if bgr_image is None or bgr_image.size == 0:
            return FaceDetectionResult(
                faces_found=0,
                passed=False,
                error="Could not decode image.",
            )

        h, w = bgr_image.shape[:2]
        detector = self._ensure_detector(w, h)

        with self._lock:
            detector.setInputSize((w, h))
            try:
                _, raw_faces = detector.detect(bgr_image)
            except Exception as exc:
                logger.error("yunet_inference_failed", error=str(exc))
                raise VerificationUnavailableException() from exc

        locations: list[FaceLocation] = []
        if raw_faces is not None:
            for row in raw_faces:
                x, y, bw, bh = int(row[0]), int(row[1]), int(row[2]), int(row[3])
                score = float(row[14])
                if score < settings.IDENTITY_YUNET_SCORE_THRESHOLD:
                    continue
                left = max(0, x)
                top = max(0, y)
                right = min(w, x + max(0, bw))
                bottom = min(h, y + max(0, bh))
                if right <= left or bottom <= top:
                    continue
                landmarks = (
                    (float(row[4]), float(row[5])),
                    (float(row[6]), float(row[7])),
                    (float(row[8]), float(row[9])),
                    (float(row[10]), float(row[11])),
                    (float(row[12]), float(row[13])),
                )
                locations.append(
                    FaceLocation(
                        top=top,
                        right=right,
                        bottom=bottom,
                        left=left,
                        confidence=score,
                        landmarks_5pt=landmarks,
                        raw_row=row.copy(),
                    )
                )

        # Sort highest-confidence first
        locations.sort(key=lambda loc: loc.confidence * loc.width * loc.height, reverse=True)
        result = FaceDetectionResult(
            faces_found=len(locations),
            face_locations=locations,
            image_width=w,
            image_height=h,
        )
        return self._validate_result(result, min_face_pixels=min_face_pixels)

    async def detect_faces(
        self,
        image_bytes: bytes,
        min_face_pixels: int = 48,
    ) -> FaceDetectionResult:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self._detect_sync, image_bytes, min_face_pixels)

    def _detect_sync(
        self,
        image_bytes: bytes,
        min_face_pixels: int = 48,
    ) -> FaceDetectionResult:
        bgr = decode_image_bgr(image_bytes)
        if bgr is None:
            return FaceDetectionResult(
                faces_found=0,
                passed=False,
                error="Unable to decode image file.",
            )
        return self.detect_bgr_sync(bgr, min_face_pixels=min_face_pixels)


_provider_instance: YuNetFaceDetectionProvider | None = None


def get_face_detection_service() -> YuNetFaceDetectionProvider:
    global _provider_instance
    if _provider_instance is None:
        _provider_instance = YuNetFaceDetectionProvider()
    return _provider_instance


def reset_face_detection_provider() -> None:
    """Reset singleton cache (used in tests)."""
    global _provider_instance
    _provider_instance = None
