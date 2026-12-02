"""
RentHub — Self-Hosted Bangladesh NID Document Screening Service

Runs BEFORE the camera opens. Uses:
1. Card framing & aspect ratio validation
2. Local Tesseract OCR (`eng+ben`) from bundled `tessdata_fast` language packs
3. Multi-signal Bangladesh NID structure verification (authority/title + multiple
   required field labels + valid 10/13/17-digit NID number + date of birth pattern)
4. OpenCV YuNet face detection strictly inside the card's designated left portrait region

Supported document formats (front side only):
- BD_NID_SMART_CARD_FRONT: Bangladesh Smart National ID Card (front)
- BD_NID_CLASSIC_FRONT:    Bangladesh Classic / Laminated National ID Card (front)

Fail-closed: raises `VerificationUnavailableException("Verification temporarily unavailable.")`
if Tesseract, bundled `eng.traineddata`/`ben.traineddata`, or YuNet ONNX cannot load.
"""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass, field
from pathlib import Path

import cv2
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
DEFAULT_TESSDATA_DIR = _BACKEND_ROOT / "assets" / "identity_verification" / "tessdata"

SUPPORTED_NID_FORMATS = (
    "BD_NID_SMART_CARD_FRONT",
    "BD_NID_CLASSIC_FRONT",
)

# Normalized mapping for Bengali digits -> ASCII digits for regex screening
_BN_DIGIT_MAP = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")

_NID_NUMBER_RE = re.compile(r"(?<!\d)(\d{17}|\d{13}|\d{10})(?!\d)")
_DOB_VALUE_RE = re.compile(
    r"(\b\d{1,2}\s*(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s*\d{4}\b|\b\d{1,2}[/-]\d{1,2}[/-]\d{4}\b)",
    re.IGNORECASE,
)


@dataclass
class NIDScreeningResult:
    passed: bool
    status: str  # "DOCUMENT_ACCEPTED" | "DOCUMENT_REJECTED"
    card_format: str | None = None
    document_number_masked: str | None = None
    face_detected: bool = False
    portrait_crop_bytes: bytes | None = None
    portrait_location: FaceLocation | None = None
    matched_signals: list[str] = field(default_factory=list)
    error: str | None = None


def resolve_tessdata_dir() -> Path:
    if settings.IDENTITY_TESSDATA_DIR:
        return Path(settings.IDENTITY_TESSDATA_DIR)
    return DEFAULT_TESSDATA_DIR


def _normalize_digits(text: str) -> str:
    return text.translate(_BN_DIGIT_MAP)


def _mask_nid_number(nid: str) -> str:
    if len(nid) <= 4:
        return "****"
    return f"{'*' * (len(nid) - 4)}{nid[-4:]}"


class BangladeshNIDScreeningService:
    """
    Screens uploaded images locally to verify they are a supported, readable
    Bangladesh NID front card with a real face inside the designated portrait zone.
    """

    def __init__(
        self,
        tessdata_dir: Path | None = None,
        face_detector: YuNetFaceDetectionProvider | None = None,
    ) -> None:
        self.tessdata_dir = tessdata_dir or resolve_tessdata_dir()
        self.face_detector = face_detector or get_face_detection_service()

    def ensure_models_available(self) -> None:
        """Fail closed if Tesseract binary, bundled eng/ben packs, or YuNet ONNX are unavailable."""
        try:
            import pytesseract
        except Exception as exc:
            logger.error("pytesseract_import_failed", error=str(exc))
            raise VerificationUnavailableException() from exc

        eng_pack = self.tessdata_dir / "eng.traineddata"
        ben_pack = self.tessdata_dir / "ben.traineddata"
        if not eng_pack.exists() or not ben_pack.exists():
            logger.error(
                "tessdata_missing",
                eng_exists=eng_pack.exists(),
                ben_exists=ben_pack.exists(),
            )
            raise VerificationUnavailableException()

        try:
            _ = pytesseract.get_tesseract_version()
        except Exception as exc:
            logger.error("tesseract_binary_unavailable", error=str(exc))
            raise VerificationUnavailableException() from exc

        # Also validate YuNet loads cleanly
        self.face_detector._ensure_detector(320, 320)

    def _extract_card_roi(self, bgr: np.ndarray) -> tuple[np.ndarray, bool]:
        """
        Attempt to isolate a rectangular landscape card contour inside a photo.
        Falls back to full image when it already matches CR80/landscape card framing.
        """
        h, w = bgr.shape[:2]
        full_aspect = w / max(h, 1)

        # Look for clear card boundary in camera captures
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        blurred = cv2.GaussianBlur(gray, (5, 5), 0)
        edges = cv2.Canny(blurred, 50, 150)
        contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        img_area = float(w * h)
        best_roi = None
        best_area = 0.0

        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area < img_area * 0.22:
                continue
            peri = cv2.arcLength(cnt, True)
            approx = cv2.approxPolyDP(cnt, 0.03 * peri, True)
            if len(approx) == 4:
                x, y, cw, ch = cv2.boundingRect(approx)
                aspect = cw / max(ch, 1)
                if 1.25 <= aspect <= 1.95 and area > best_area:
                    best_area = area
                    best_roi = bgr[y : y + ch, x : x + cw]

        if best_roi is not None:
            return best_roi, True

        # Reject upright portrait phone screenshots or narrow vertical strips
        if not (1.20 <= full_aspect <= 2.10):
            return bgr, False

        return bgr, True

    def _run_local_ocr_and_evaluate(
        self, card_bgr: np.ndarray
    ) -> tuple[bool, str | None, str | None, list[str]]:
        import pytesseract

        h, w = card_bgr.shape[:2]
        # Scale moderately for crisp Tesseract OCR without excessive CPU cost
        scale = 1200.0 / max(w, 1)
        target_w = max(800, min(1600, int(w * scale)))
        target_h = max(400, int(h * (target_w / max(w, 1))))
        resized = cv2.resize(card_bgr, (target_w, target_h), interpolation=cv2.INTER_CUBIC)

        gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        enhanced = clahe.apply(gray)

        cfg = f"--tessdata-dir {self.tessdata_dir} --oem 1 --psm 6"
        try:
            text_enh = pytesseract.image_to_string(enhanced, lang="eng+ben", config=cfg)
        except Exception as exc:
            logger.error("tesseract_ocr_failed", error=str(exc))
            raise VerificationUnavailableException() from exc

        text_ok, card_format, nid_masked, signals = self._evaluate_nid_text(text_enh)
        if text_ok:
            return text_ok, card_format, nid_masked, signals

        # Fallback pass on RGB image only if enhanced grayscale lacked all signals
        try:
            text_rgb = pytesseract.image_to_string(resized, lang="eng+ben", config=cfg)
        except Exception as exc:
            logger.error("tesseract_ocr_failed", error=str(exc))
            raise VerificationUnavailableException() from exc

        return self._evaluate_nid_text(f"{text_rgb}\n{text_enh}")

    def _evaluate_nid_text(self, raw_text: str) -> tuple[bool, str | None, str | None, list[str]]:
        """
        Require multiple independent Bangladesh NID structural cues + valid NID format.
        Never pass on isolated random words or missing NID number.
        """
        norm = _normalize_digits(raw_text)
        lower = norm.lower()
        signals: list[str] = []

        # 1. Authority / Document Title cues
        has_bd_gov_en = (
            "people's republic of bangladesh" in lower
            or "peoples republic of bangladesh" in lower
            or ("government" in lower and "bangladesh" in lower)
            or "election commission" in lower
        )
        has_nid_title_en = "national id card" in lower or "national identity card" in lower
        has_bd_gov_bn = (
            "গণপ্রজাতন্ত্রী বাংলাদেশ" in norm
            or "বাংলাদেশ সরকার" in norm
            or "জাতীয় পরিচয়" in norm
            or "জাতীয় পরিচয়" in norm
            or "পরিচয়পত্র" in norm
            or "পরিচয়পত্র" in norm
        )

        if has_bd_gov_en or has_nid_title_en or has_bd_gov_bn:
            signals.append("BD_NID_AUTHORITY_OR_TITLE")

        # 2. Structured Card Field cues (need >= 2 independent field categories)
        field_hits = 0
        if "name" in lower or "নাম" in norm:
            field_hits += 1
            signals.append("FIELD_NAME")
        if "পিতা" in norm or "মাতা" in norm or "স্বামী" in norm or "father" in lower or "mother" in lower:
            field_hits += 1
            signals.append("FIELD_PARENT")
        if "date of birth" in lower or "জন্ম তারিখ" in norm or _DOB_VALUE_RE.search(lower):
            field_hits += 1
            signals.append("FIELD_DOB")
        if "nid no" in lower or "id no" in lower or "nid number" in lower:
            field_hits += 1
            signals.append("FIELD_ID_LABEL")

        # 3. Valid BD NID numeric identifier (10, 13, or 17 digits)
        nid_matches = [
            m.group(1)
            for m in _NID_NUMBER_RE.finditer(norm)
            if len(set(m.group(1))) > 1  # Reject trivial repeated digit strings like 0000000000
        ]
        nid_masked = _mask_nid_number(nid_matches[0]) if nid_matches else None
        if nid_masked:
            signals.append(f"NID_NUMBER_{len(nid_matches[0])}D")

        has_authority = "BD_NID_AUTHORITY_OR_TITLE" in signals
        has_fields = field_hits >= 2
        has_nid_num = nid_masked is not None

        if not (has_authority and has_fields and has_nid_num):
            return False, None, None, signals

        # Classify explicit card format
        if nid_matches and len(nid_matches[0]) in (13, 17) and ("id no" in lower or "পিতা" in norm or "মাতা" in norm):
            card_format = "BD_NID_CLASSIC_FRONT"
        else:
            card_format = "BD_NID_SMART_CARD_FRONT"

        return True, card_format, nid_masked, signals

    def _screen_designated_portrait(
        self, card_bgr: np.ndarray
    ) -> tuple[bool, FaceLocation | None, bytes | None, str | None]:
        """
        Verify YuNet detects a real human face strictly inside the designated left-side
        portrait zone of a Bangladesh NID front card, NOT just anywhere in the image.
        """
        ch, cw = card_bgr.shape[:2]

        # Normalize card size if very small or huge for reliable YuNet detection
        if cw < 640:
            scale = 800.0 / max(cw, 1)
            card_bgr = cv2.resize(
                card_bgr,
                (int(cw * scale), int(ch * scale)),
                interpolation=cv2.INTER_CUBIC,
            )
            ch, cw = card_bgr.shape[:2]

        det = self.face_detector.detect_bgr_sync(card_bgr, min_face_pixels=36)

        if det.faces_found == 0 or not det.face_locations:
            return (
                False,
                None,
                None,
                "Could not detect a portrait photo on the NID card. Upload a clear front-side Bangladesh NID photo.",
            )

        # In Smart NID / Classic NID front cards, portrait sits on the left half of the card.
        # Filter detections inside the designated left portrait zone:
        # center_x within 4%..45% of width, center_y within 16%..88% of height.
        designated_faces: list[FaceLocation] = []
        for loc in det.face_locations:
            cx, cy = loc.center
            cx_ratio = cx / max(cw, 1)
            cy_ratio = cy / max(ch, 1)
            w_ratio = loc.width / max(cw, 1)
            if 0.04 <= cx_ratio <= 0.45 and 0.16 <= cy_ratio <= 0.88 and 0.055 <= w_ratio <= 0.44:
                designated_faces.append(loc)

        if not designated_faces:
            return (
                False,
                None,
                None,
                "No valid ID portrait found in the designated left card region. Ensure the full front of your Bangladesh NID is visible.",
            )

        # Pick largest face in the designated portrait zone (ignore secondary ghost/hologram micro-faces if smaller)
        primary = max(designated_faces, key=lambda l: l.width * l.height)
        if primary.width < 36 or primary.height < 36:
            return (
                False,
                None,
                None,
                "The NID card portrait is too small or blurry. Please take a closer, sharper photo.",
            )

        # Extract padded designated portrait crop (avoids persisting unnecessary card text)
        pad_x = int(primary.width * 0.6)
        pad_y = int(primary.height * 0.6)
        x1 = max(0, primary.left - pad_x)
        y1 = max(0, primary.top - pad_y)
        x2 = min(cw, primary.right + pad_x)
        y2 = min(ch, primary.bottom + pad_y)
        portrait_crop = card_bgr[y1:y2, x1:x2]

        # Re-run YuNet on portrait crop to ensure SFace can reliably localize & align it later
        crop_det = self.face_detector.detect_bgr_sync(portrait_crop, min_face_pixels=36)
        if not crop_det.passed:
            return (
                False,
                None,
                None,
                "Could not cleanly isolate the NID portrait face. Please capture the card flat with even lighting.",
            )

        ok, encoded = cv2.imencode(".png", portrait_crop)
        if not ok:
            return False, None, None, "Failed to process NID portrait image."

        return True, crop_det.face_locations[0], encoded.tobytes(), None

    async def screen_document(self, image_bytes: bytes) -> NIDScreeningResult:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self._screen_sync, image_bytes)

    def _screen_sync(self, image_bytes: bytes) -> NIDScreeningResult:
        # 1. Fail closed if OCR or YuNet models cannot load
        self.ensure_models_available()

        bgr = decode_image_bgr(image_bytes)
        if bgr is None:
            return NIDScreeningResult(
                passed=False,
                status="DOCUMENT_REJECTED",
                error="Unable to read the uploaded file. Please capture a valid JPG, PNG, or WEBP photo of your Bangladesh NID.",
            )

        # 2. Validate card geometry/framing
        card_roi, framing_ok = self._extract_card_roi(bgr)
        if not framing_ok:
            return NIDScreeningResult(
                passed=False,
                status="DOCUMENT_REJECTED",
                error="This image does not match a landscape Bangladesh NID card layout. Please capture the front of your physical NID card.",
            )

        # 3. Screen OCR signals (Bangla + English) BEFORE trusting any face
        text_ok, card_format, nid_masked, signals = self._run_local_ocr_and_evaluate(card_roi)
        if not text_ok:
            logger.info(
                "nid_document_rejected_ocr",
                signal_count=len(signals),
                signals=signals,
            )
            return NIDScreeningResult(
                passed=False,
                status="DOCUMENT_REJECTED",
                matched_signals=signals,
                error=(
                    "We could not recognize a supported Bangladesh NID card (Smart NID or Classic NID front side). "
                    "Please capture a clear, full-card photo of your Bangladesh NID without glare."
                ),
            )

        # 4. Screen designated left-side portrait photo with real YuNet
        portrait_ok, portrait_loc, portrait_bytes, portrait_err = self._screen_designated_portrait(card_roi)
        if not portrait_ok or portrait_bytes is None:
            logger.info("nid_document_rejected_portrait", card_format=card_format)
            return NIDScreeningResult(
                passed=False,
                status="DOCUMENT_REJECTED",
                card_format=card_format,
                document_number_masked=nid_masked,
                matched_signals=signals,
                error=portrait_err,
            )

        logger.info(
            "nid_document_screened",
            card_format=card_format,
            signal_count=len(signals),
        )
        return NIDScreeningResult(
            passed=True,
            status="DOCUMENT_ACCEPTED",
            card_format=card_format,
            document_number_masked=nid_masked,
            face_detected=True,
            portrait_crop_bytes=portrait_bytes,
            portrait_location=portrait_loc,
            matched_signals=signals,
        )


def get_nid_screening_service() -> BangladeshNIDScreeningService:
    return BangladeshNIDScreeningService()
