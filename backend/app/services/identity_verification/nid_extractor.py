"""
RentHub — Manual NID OCR Field Extraction & Image Normalization Service

Extracts structured Bangladesh NID fields (front + back) locally via bundled
Tesseract (`eng+ben`) as pre-filled values for Step 3 (user recheck & edit),
and encodes compressed JPEG data URIs for durable admin review storage.
"""

from __future__ import annotations

import asyncio
import base64
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from app.core.config import settings
from app.core.logging import get_logger
from app.services.identity_verification.face_detection import decode_image_bgr

logger = get_logger(__name__)

_BACKEND_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_TESSDATA_DIR = _BACKEND_ROOT / "assets" / "identity_verification" / "tessdata"
_BN_DIGIT_MAP = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")

_NID_RE = re.compile(r"(?<!\d)(\d{17}|\d{13}|\d{10})(?!\d)")
_SPACED_SMART_NID_RE = re.compile(r"(?<!\d)(\d{3}\s+\d{3}\s+\d{4})(?!\d)")
_DOB_RE = re.compile(
    r"(\b\d{1,2}\s*(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*[\s,]*\d{4}\b|\b\d{1,2}[/-]\d{1,2}[/-]\d{4}\b)",
    re.IGNORECASE,
)
_BLOOD_GROUP_RE = re.compile(r"(?:blood\s*group\s*[:\-]?\s*)\b(AB|A|B|O|0)\s*([+-])", re.IGNORECASE)


@dataclass
class ExtractedNIDBundle:
    front_data_uri: str
    back_data_uri: str
    extracted_info: dict[str, Any]


def resolve_tessdata_dir() -> Path:
    if settings.IDENTITY_TESSDATA_DIR:
        return Path(settings.IDENTITY_TESSDATA_DIR)
    return DEFAULT_TESSDATA_DIR


def encode_bgr_to_jpeg_data_uri(bgr: np.ndarray, *, max_dim: int = 1280, quality: int = 82) -> str:
    h, w = bgr.shape[:2]
    longest = max(h, w)
    if longest > max_dim:
        scale = max_dim / float(longest)
        bgr = cv2.resize(
            bgr,
            (max(1, int(w * scale)), max(1, int(h * scale))),
            interpolation=cv2.INTER_AREA,
        )
    ok, buf = cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise ValueError("Failed to compress image to JPEG.")
    b64 = base64.b64encode(buf.tobytes()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


def _run_ocr_best_effort(bgr: np.ndarray) -> str:
    tess_dir = resolve_tessdata_dir()
    if not (tess_dir / "eng.traineddata").exists():
        return ""
    try:
        import pytesseract

        h, w = bgr.shape[:2]
        scale = 960.0 / max(w, 1)
        target_w = max(720, min(960, int(w * scale)))
        target_h = max(320, int(h * (target_w / max(w, 1))))
        resized = cv2.resize(
            bgr,
            (target_w, target_h),
            interpolation=cv2.INTER_AREA if target_w < w else cv2.INTER_CUBIC,
        )
        gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
        enhanced = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)

        lang = "eng+ben" if (tess_dir / "ben.traineddata").exists() else "eng"
        cfg = f"--tessdata-dir {tess_dir} --oem 1 --psm 6"
        try:
            return pytesseract.image_to_string(enhanced, lang=lang, config=cfg, timeout=20) or ""
        except RuntimeError:
            # Fallback to fast English-only pass if bilingual LSTM hits CPU timeout on low-CPU tiers
            if lang != "eng":
                return pytesseract.image_to_string(enhanced, lang="eng", config=cfg, timeout=10) or ""
            return ""
    except Exception as exc:
        logger.warning("manual_nid_ocr_skipped", error=str(exc))
        return ""


def _clean_line(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip(" :|-\t\r\n")


def _parse_nid_fields(front_raw: str, back_raw: str) -> dict[str, Any]:
    front_norm = front_raw.translate(_BN_DIGIT_MAP)
    back_norm = back_raw.translate(_BN_DIGIT_MAP)
    combined = f"{front_norm}\n{back_norm}"

    front_lines = [ln.strip() for ln in front_norm.splitlines() if ln.strip()]
    back_lines = [ln.strip() for ln in back_norm.splitlines() if ln.strip()]

    # 1. NID Number (supports 10-digit Smart NID with spaces like "555 123 4567" or 10/13/17 digits)
    nid_number = ""
    spaced = _SPACED_SMART_NID_RE.search(combined)
    if spaced:
        nid_number = re.sub(r"\s+", "", spaced.group(1))
    else:
        for m in _NID_RE.finditer(combined):
            candidate = m.group(1)
            if len(set(candidate)) > 1:
                nid_number = candidate
                break

    # 2. Date of Birth
    date_of_birth = ""
    dob_match = _DOB_RE.search(combined)
    if dob_match:
        date_of_birth = _clean_line(dob_match.group(1))

    # 3. Full Name (English "Name" label or inline "Name: ...")
    full_name = ""
    for i, line in enumerate(front_lines):
        low = line.lower()
        m_inline = re.search(r"\bname\b\s*[:\-]\s*([A-Za-z][A-Za-z.\s]{2,70})", line, re.IGNORECASE)
        if m_inline:
            full_name = _clean_line(m_inline.group(1))
            break
        if re.fullmatch(r"name\s*:?", low) and i + 1 < len(front_lines):
            nxt = _clean_line(front_lines[i + 1])
            if len(nxt) >= 3 and not re.search(r"^(date|nid|id|father|mother)", nxt, re.IGNORECASE):
                full_name = nxt
                break
    if not full_name:
        for i, line in enumerate(front_lines):
            if "নাম" in line:
                after = _clean_line(line.split("নাম", 1)[-1])
                if len(after) >= 2:
                    full_name = after
                    break
                if i + 1 < len(front_lines):
                    full_name = _clean_line(front_lines[i + 1])
                    break

    # 4. Father & Mother names
    father_name = ""
    mother_name = ""
    for i, line in enumerate(front_lines):
        low = line.lower()
        if not father_name and ("পিতা" in line or "father" in low):
            after = re.split(r"পিতা|father(?:'s)?(?:\s*name)?", line, maxsplit=1, flags=re.IGNORECASE)[-1]
            cleaned = _clean_line(after)
            if len(cleaned) >= 2:
                father_name = cleaned
            elif i + 1 < len(front_lines):
                father_name = _clean_line(front_lines[i + 1])
        if not mother_name and ("মাতা" in line or "mother" in low):
            after = re.split(r"মাতা|mother(?:'s)?(?:\s*name)?", line, maxsplit=1, flags=re.IGNORECASE)[-1]
            cleaned = _clean_line(after)
            if len(cleaned) >= 2:
                mother_name = cleaned
            elif i + 1 < len(front_lines):
                mother_name = _clean_line(front_lines[i + 1])

    # 5. Address (primarily on NID back)
    address_parts: list[str] = []
    capture_addr = False
    for line in back_lines + front_lines:
        low = line.lower()
        if not capture_addr and ("ঠিকানা" in line or "address" in low):
            capture_addr = True
            after = re.split(r"ঠিকানা|address", line, maxsplit=1, flags=re.IGNORECASE)[-1]
            cleaned = _clean_line(after)
            if len(cleaned) >= 3:
                address_parts.append(cleaned)
            continue
        if capture_addr:
            if any(stop in low or stop in line for stop in ("blood", "রক্তের", "issue", "প্রদানের", "id no", "nid")):
                break
            cleaned = _clean_line(line)
            if cleaned:
                address_parts.append(cleaned)
            if len(address_parts) >= 3:
                break
    address = ", ".join(address_parts)

    # 6. Blood group (optional on back; handle OCR reading 'O' as '0')
    blood_group = ""
    bg_match = _BLOOD_GROUP_RE.search(back_norm) or _BLOOD_GROUP_RE.search(combined)
    if bg_match:
        grp = bg_match.group(1).upper()
        if grp == "0":
            grp = "O"
        blood_group = f"{grp}{bg_match.group(2)}"

    # Card format hint
    combined_low = combined.lower()
    if "nid no" in combined_low or "national id card" in combined_low:
        card_format = "BD_NID_SMART_CARD"
    elif "গণপ্রজাতন্ত্রী বাংলাদেশ" in combined or "id no" in combined_low or nid_number:
        card_format = "BD_NID_CLASSIC"
    else:
        card_format = "BD_NID"

    return {
        "full_name": full_name,
        "nid_number": nid_number,
        "date_of_birth": date_of_birth,
        "father_name": father_name,
        "mother_name": mother_name,
        "address": address,
        "blood_group": blood_group,
        "card_format": card_format,
        "user_confirmed": False,
    }


class NIDExtractionService:
    """Normalizes front/back NID photos and pre-extracts structured NID fields."""

    async def process_nid_pair(
        self,
        front_bytes: bytes,
        back_bytes: bytes,
    ) -> ExtractedNIDBundle:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self._process_sync, front_bytes, back_bytes)

    def _process_sync(self, front_bytes: bytes, back_bytes: bytes) -> ExtractedNIDBundle:
        front_bgr = decode_image_bgr(front_bytes)
        if front_bgr is None:
            raise ValueError("Unable to read the NID front image. Please upload a valid JPEG, PNG, WebP, or HEIC photo.")

        back_bgr = decode_image_bgr(back_bytes)
        if back_bgr is None:
            raise ValueError("Unable to read the NID back image. Please upload a valid JPEG, PNG, WebP, or HEIC photo.")

        front_uri = encode_bgr_to_jpeg_data_uri(front_bgr, max_dim=1280, quality=82)
        back_uri = encode_bgr_to_jpeg_data_uri(back_bgr, max_dim=1280, quality=82)

        front_text = _run_ocr_best_effort(front_bgr)
        back_text = _run_ocr_best_effort(back_bgr)
        extracted = _parse_nid_fields(front_text, back_text)

        return ExtractedNIDBundle(
            front_data_uri=front_uri,
            back_data_uri=back_uri,
            extracted_info=extracted,
        )


def get_nid_extraction_service() -> NIDExtractionService:
    return NIDExtractionService()
