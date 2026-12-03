"""
RentHub — Self-Hosted Independent Front & Back Bangladesh NID OCR Service

Privacy & Runtime guarantees:
- 100% local Tesseract (`eng+ben`) + OpenCV + pillow-heif inside RentHub infrastructure.
- Decodes JPEG, PNG, WebP, and iPhone HEIC/HEIF cleanly with EXIF orientation support.
- Processes front and back sides independently so partial success works cleanly.
- Never guesses missing names or digits; preserves NID number as a string (keeps leading zeros).
- Records strictly non-PII timings (`decode_ms`, `ocr_ms`, `parse_ms`) — never logs personal data.
"""

from __future__ import annotations

import asyncio
import base64
import os
import re
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# Prevent OpenMP multi-thread spin-wait contention inside single-core / low-vCPU containers
os.environ.setdefault("OMP_THREAD_LIMIT", "1")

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
_SPACED_NID_RE = re.compile(r"(?<!\d)((?:\d[ \t\-]?){10,17})(?!\d)")
_DOB_RE = re.compile(
    r"(\b\d{1,2}\s*(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*[\s,]*\d{4}\b|\b\d{1,2}[/-]\d{1,2}[/-]\d{4}\b)",
    re.IGNORECASE,
)
_BN_MONTHS = {
    "জানু": "Jan",
    "জানুয়ারি": "Jan",
    "ফেব": "Feb",
    "ফেব্রু": "Feb",
    "মার্চ": "Mar",
    "এপ্রি": "Apr",
    "মে": "May",
    "জুন": "Jun",
    "জুল": "Jul",
    "আগ": "Aug",
    "সেপ্টে": "Sep",
    "অক্টো": "Oct",
    "নভে": "Nov",
    "ডিসে": "Dec",
}
_BLOOD_GROUP_RE = re.compile(
    r"(?:blood\s*group|রক্তের\s*গ্রুপ)\s*[/:\-\s]*\b(AB|A|B|O|0)\s*([+-])",
    re.IGNORECASE,
)
_STANDALONE_BG_RE = re.compile(r"\b(AB|A|B|O)\s*([+-])\b", re.IGNORECASE)


@dataclass
class SideOCRResult:
    side: str  # "front" | "back"
    status: str  # "COMPLETED" | "FAILED"
    fields: dict[str, str] = field(default_factory=dict)
    card_format: str | None = None
    error: str | None = None
    decode_ms: int = 0
    ocr_ms: int = 0
    parse_ms: int = 0


def resolve_tessdata_dir() -> Path:
    if settings.IDENTITY_TESSDATA_DIR:
        return Path(settings.IDENTITY_TESSDATA_DIR)
    return DEFAULT_TESSDATA_DIR


def check_ocr_runtime() -> dict[str, Any]:
    """Verify local HEIC decoder and Tesseract eng+ben language packs."""
    tess_dir = resolve_tessdata_dir()
    tesseract_bin = shutil.which("tesseract")
    eng_ok = (tess_dir / "eng.traineddata").exists()
    ben_ok = (tess_dir / "ben.traineddata").exists()
    try:
        import pillow_heif  # noqa: F401

        heic_ok = True
    except Exception:
        heic_ok = False
    return {
        "tesseract_bin": bool(tesseract_bin),
        "eng_traineddata": eng_ok,
        "ben_traineddata": ben_ok,
        "heic_decoder": heic_ok,
        "ready": bool(tesseract_bin and eng_ok and ben_ok),
    }


def encode_bgr_to_jpeg_bytes(bgr: np.ndarray, *, max_dim: int = 1600, quality: int = 86) -> bytes:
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
    return buf.tobytes()


def jpeg_bytes_to_data_uri(jpeg_bytes: bytes) -> str:
    return f"data:image/jpeg;base64,{base64.b64encode(jpeg_bytes).decode('ascii')}"


def data_uri_to_bytes(data_uri_or_b64: str) -> bytes:
    if "," in data_uri_or_b64:
        _, payload = data_uri_or_b64.split(",", 1)
    else:
        payload = data_uri_or_b64
    return base64.b64decode(payload)


def rotate_image_bytes(image_bytes: bytes, degrees: int = 90) -> tuple[bytes, str]:
    """Rotate image clockwise by 90/180/270 degrees and return compressed JPEG bytes + data URI."""
    bgr = decode_image_bgr(image_bytes)
    if bgr is None:
        raise ValueError("Unable to decode image for rotation.")
    deg = degrees % 360
    if deg == 90:
        bgr = cv2.rotate(bgr, cv2.ROTATE_90_CLOCKWISE)
    elif deg == 180:
        bgr = cv2.rotate(bgr, cv2.ROTATE_180)
    elif deg == 270:
        bgr = cv2.rotate(bgr, cv2.ROTATE_90_COUNTERCLOCKWISE)
    jpeg_bytes = encode_bgr_to_jpeg_bytes(bgr, max_dim=1600, quality=86)
    return jpeg_bytes, jpeg_bytes_to_data_uri(jpeg_bytes)


def _extract_card_roi_if_clear(bgr: np.ndarray) -> np.ndarray:
    """Detect and crop card contour when photographed against a larger desk/background."""
    h, w = bgr.shape[:2]
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blurred, 40, 140)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    edges = cv2.dilate(edges, kernel, iterations=2)

    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    img_area = float(h * w)
    best_roi: np.ndarray | None = None
    best_area = 0.0

    for cnt in sorted(contours, key=cv2.contourArea, reverse=True)[:8]:
        area = float(cv2.contourArea(cnt))
        if area < img_area * 0.18:
            continue
        peri = cv2.arcLength(cnt, True)
        approx = cv2.approxPolyDP(cnt, 0.03 * peri, True)
        if len(approx) == 4:
            x, y, cw, ch = cv2.boundingRect(approx)
            aspect = cw / max(ch, 1)
            if 1.15 <= aspect <= 2.15 and area > best_area:
                best_area = area
                best_roi = bgr[y : y + ch, x : x + cw]

    return best_roi if best_roi is not None else bgr


def _ocr_single_mat(
    mat: np.ndarray,
    *,
    tess_dir: Path,
    lang: str,
    timeout_s: int,
    psm: int = 6,
) -> tuple[str, str]:
    import pytesseract

    os.environ["OMP_THREAD_LIMIT"] = "1"
    h, w = mat.shape[:2]
    # Keep normalized width around ~1000px: ~45% faster LSTM inference on low-vCPU hosts with clear card text
    scale = 1020.0 / max(w, 1)
    target_w = max(800, min(1100, int(w * scale)))
    target_h = max(300, int(h * (target_w / max(w, 1))))
    resized = cv2.resize(
        mat,
        (target_w, target_h),
        interpolation=cv2.INTER_AREA if target_w < w else cv2.INTER_CUBIC,
    )
    # Use green channel so red NID ink (ID NO & Date of Birth) stays dark and legible
    green = resized[:, :, 1]
    enhanced = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8)).apply(green)

    cfg = f"--tessdata-dir {tess_dir} --oem 1 --psm {psm}"
    try:
        txt = pytesseract.image_to_string(enhanced, lang=lang, config=cfg, timeout=timeout_s) or ""
        return txt, "ok"
    except pytesseract.TesseractError as exc:
        logger.warning("tesseract_process_error", lang=lang, status_code=getattr(exc, "status", None))
        if lang != "eng":
            try:
                txt = pytesseract.image_to_string(enhanced, lang="eng", config=cfg, timeout=max(45, timeout_s // 2)) or ""
                return txt, "fallback_eng"
            except Exception:
                return "", "error"
        return "", "error"
    except RuntimeError:
        logger.warning("tesseract_ocr_timeout", lang=lang, timeout_s=timeout_s)
        if lang != "eng":
            try:
                txt = pytesseract.image_to_string(enhanced, lang="eng", config=cfg, timeout=max(45, timeout_s // 2)) or ""
                return txt, "timeout_fallback_eng"
            except Exception:
                return "", "timeout"
        return "", "timeout"


def _score_nid_ocr_text(raw: str, *, side: str) -> int:
    norm = raw.translate(_BN_DIGIT_MAP)
    low = norm.lower()
    score = 0

    if side == "front":
        if _NID_RE.search(norm) or any(
            len(re.sub(r"\D", "", m.group(1))) in (10, 13, 17)
            for m in _SPACED_NID_RE.finditer(norm)
        ):
            score += 50
        if _DOB_RE.search(norm):
            score += 30
        kws = (
            "bangladesh",
            "national id",
            "nid",
            "name",
            "father",
            "mother",
            "গণপ্রজাতন্ত্রী",
            "নাম",
            "পিতা",
            "মাতা",
            "জন্ম",
        )
    else:
        kws = (
            "ঠিকানা",
            "address",
            "blood",
            "রক্তের",
            "গ্রুপ",
            "জন্মস্থান",
            "প্রদানের",
            "নির্বাচন",
            "কমিশন",
            "card",
            "holding",
            "post",
            "dhaka",
        )

    for kw in kws:
        if kw in low or kw in norm:
            score += 15
    return score + min(15, len(re.findall(r"[A-Za-z0-9\u0980-\u09FF]{3,}", norm)))


def _run_side_ocr_with_candidate(
    bgr: np.ndarray, *, side: str
) -> tuple[str, str, np.ndarray | None, Path, str]:
    tess_dir = resolve_tessdata_dir()
    if not (tess_dir / "eng.traineddata").exists():
        return "", "unavailable", None, tess_dir, "eng"
    try:
        import pytesseract  # noqa: F401
    except Exception:
        return "", "unavailable", None, tess_dir, "eng"

    lang = "eng+ben" if (tess_dir / "ben.traineddata").exists() else "eng"
    roi = _extract_card_roi_if_clear(bgr)
    rh, rw = roi.shape[:2]

    if rh > int(rw * 1.05):
        candidates = (
            cv2.rotate(roi, cv2.ROTATE_90_COUNTERCLOCKWISE),
            cv2.rotate(roi, cv2.ROTATE_90_CLOCKWISE),
            roi,
        )
    else:
        candidates = (
            roi,
            cv2.rotate(roi, cv2.ROTATE_90_COUNTERCLOCKWISE),
            cv2.rotate(roi, cv2.ROTATE_90_CLOCKWISE),
        )

    best_txt, best_st = "", "error"
    best_candidate: np.ndarray | None = candidates[0]
    best_score = -1
    saw_timeout = False
    for idx, candidate in enumerate(candidates):
        pass_timeout = 90 if idx == 0 else 65
        txt, st = _ocr_single_mat(candidate, tess_dir=tess_dir, lang=lang, timeout_s=pass_timeout, psm=6)
        if st == "timeout" and not txt:
            saw_timeout = True
            continue
        sc = _score_nid_ocr_text(txt, side=side)
        if sc > best_score:
            best_txt, best_st, best_score, best_candidate = txt, st, sc, candidate
        if sc >= 55:
            break

    if not best_txt and saw_timeout:
        return "", "timeout", None, tess_dir, lang
    return best_txt, best_st, best_candidate, tess_dir, lang


def _run_side_ocr(bgr: np.ndarray, *, side: str) -> tuple[str, str]:
    txt, st, _, _, _ = _run_side_ocr_with_candidate(bgr, side=side)
    return txt, st


def _clean_line(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip(" :|-\t\r\n")


def _clean_bn_value(s: str) -> str:
    cleaned = _clean_line(s)
    # Remove isolated Latin OCR token artifacts before Bangla text (e.g. "cate ", "one ", "SVAN: ")
    cleaned = re.sub(r"^[A-Za-z0-9]{1,8}\s*[:ঃ\-]?\s+(?=[\u0980-\u09FF])", "", cleaned)
    # Remove trailing orphaned combining halant/virama artifacts without altering real words
    cleaned = re.sub(r"[\s\u09CD\u200C]+$", "", cleaned)
    return _clean_line(cleaned)


def _normalize_bangla_dob(norm_text: str) -> str:
    m = _DOB_RE.search(norm_text)
    if m:
        return _clean_line(m.group(1))
    for bn_mon, en_mon in _BN_MONTHS.items():
        pat = re.compile(rf"\b(\d{{1,2}})\s*{re.escape(bn_mon)}[^\s\d]*[\s,]*(\d{{4}})\b")
        mb = pat.search(norm_text)
        if mb:
            return f"{mb.group(1).zfill(2)} {en_mon} {mb.group(2)}"
    return ""


def _parse_front_fields(front_raw: str) -> tuple[dict[str, str], str]:
    norm = front_raw.translate(_BN_DIGIT_MAP)
    lines = [ln.strip() for ln in norm.splitlines() if ln.strip()]

    # 1. NID Number (string preserving leading zeros, handles Bangla digits & internal spaces)
    nid_number = ""
    for m in _NID_RE.finditer(norm):
        candidate = m.group(1)
        if len(set(candidate)) > 1:
            nid_number = candidate
            break
    if not nid_number:
        for m in _SPACED_NID_RE.finditer(norm):
            digits = re.sub(r"\D", "", m.group(1))
            if len(digits) in (10, 13, 17) and len(set(digits)) > 1:
                nid_number = digits
                break

    # 2. Date of Birth
    date_of_birth = _normalize_bangla_dob(norm)

    # 3. English Name
    name_en = ""
    name_en_idx = -1
    for i, line in enumerate(lines):
        low = line.lower()
        m_inline = re.search(r"\bname\b\s*[:\-]\s*([A-Za-z][A-Za-z.\s]{2,70})", line, re.IGNORECASE)
        if m_inline:
            name_en = _clean_line(m_inline.group(1))
            name_en_idx = i
            break
        if re.fullmatch(r"name\s*:?", low) and i + 1 < len(lines):
            nxt = _clean_line(lines[i + 1])
            if re.search(r"[A-Za-z]{2,}", nxt) and not re.search(
                r"^(date|nid|id|father|mother)", nxt, re.IGNORECASE
            ):
                name_en = nxt
                name_en_idx = i
                break

    if not name_en:
        skip_words = ("REPUBLIC", "BANGLADESH", "NATIONAL", "CARD", "GOVERNMENT", "ELECTION", "NID")
        for i, line in enumerate(lines):
            cleaned = _clean_line(line)
            if (
                re.fullmatch(r"[A-Z][A-Z.\s]{4,60}", cleaned)
                and " " in cleaned
                and not any(sw in cleaned for sw in skip_words)
            ):
                name_en = cleaned
                name_en_idx = i
                break

    # 4. Bangla Name (supports slight label OCR drift + adjacent row right above English Name)
    name_bn = ""
    _header_bn = ("গণপ্রজাতন্ত্রী", "বাংলাদেশ", "সরকার", "জাতীয়", "পরিচয়", "গ্রাম", "ঠিকানা")
    for i, line in enumerate(lines):
        m_bn_lbl = re.search(r"(?:নাম|নম|নান|নাষ|নামঃ)\s*[:ঃ\-]?\s*(.*)", line)
        if m_bn_lbl and "গ্রাম" not in line and not any(h in line for h in _header_bn):
            after = _clean_bn_value(m_bn_lbl.group(1))
            if re.search(r"[\u0980-\u09FF]{2,}", after):
                name_bn = after
                break
            if i + 1 < len(lines) and re.search(r"[\u0980-\u09FF]{2,}", lines[i + 1]):
                nxt = _clean_bn_value(lines[i + 1])
                if not any(lbl in nxt for lbl in ("পিতা", "মাতা", "জন্ম", "Name")):
                    name_bn = nxt
                    break

    if not name_bn and name_en_idx > 0:
        prev_line = lines[name_en_idx - 1]
        if not any(h in prev_line for h in _header_bn) and re.search(r"[\u0980-\u09FF]{2,}", prev_line):
            candidate = prev_line.split(":", 1)[-1].split("ঃ", 1)[-1]
            cleaned = _clean_bn_value(candidate)
            if re.search(r"[\u0980-\u09FF]{2,}", cleaned):
                name_bn = cleaned

    # 5. Father & Mother Names (Bangla or English)
    father_name = ""
    mother_name = ""
    for i, line in enumerate(lines):
        low = line.lower()
        if not father_name and (
            re.search(r"(?:পিতা|পিত|পতা)\s*[:ঃ\-]?", line) or "father" in low
        ):
            after = re.split(
                r"(?:পিতা|পিত|পতা)\s*[:ঃ\-]?|father(?:'s)?(?:\s*name)?",
                line,
                maxsplit=1,
                flags=re.IGNORECASE,
            )[-1]
            cleaned = _clean_bn_value(after)
            if len(cleaned) >= 2 and re.search(r"[A-Za-z\u0980-\u09FF]{2,}", cleaned):
                father_name = cleaned
            elif i + 1 < len(lines):
                nxt = _clean_bn_value(lines[i + 1])
                if len(nxt) >= 2 and re.search(r"[A-Za-z\u0980-\u09FF]{2,}", nxt) and not any(
                    lbl in nxt.lower() for lbl in ("মাতা", "mother", "date", "birth", "id no")
                ):
                    father_name = nxt
        if not mother_name and (
            re.search(r"(?:মাতা|মাত|মতা)\s*[:ঃ\-]?", line) or "mother" in low
        ):
            after = re.split(
                r"(?:মাতা|মাত|মতা)\s*[:ঃ\-]?|mother(?:'s)?(?:\s*name)?",
                line,
                maxsplit=1,
                flags=re.IGNORECASE,
            )[-1]
            cleaned = _clean_bn_value(after)
            if len(cleaned) >= 2 and re.search(r"[A-Za-z\u0980-\u09FF]{2,}", cleaned):
                mother_name = cleaned
            elif i + 1 < len(lines):
                nxt = _clean_bn_value(lines[i + 1])
                if len(nxt) >= 2 and re.search(r"[A-Za-z\u0980-\u09FF]{2,}", nxt) and not any(
                    lbl in nxt.lower() for lbl in ("date", "birth", "id no", "পিতা")
                ):
                    mother_name = nxt

    low_all = norm.lower()
    if "nid no" in low_all or "national id card" in low_all or len(nid_number) == 10:
        card_format = "BD_NID_SMART_CARD"
    elif "গণপ্রজাতন্ত্রী বাংলাদেশ" in norm or "id no" in low_all or nid_number:
        card_format = "BD_NID_CLASSIC"
    else:
        card_format = "BD_NID"

    return (
        {
            "name_en": name_en,
            "name_bn": name_bn,
            "full_name": name_en or name_bn,
            "nid_number": nid_number,
            "date_of_birth": date_of_birth,
            "father_name": father_name,
            "mother_name": mother_name,
        },
        card_format,
    )


def _parse_back_fields(back_raw: str) -> dict[str, str]:
    norm = back_raw.translate(_BN_DIGIT_MAP)
    lines = [ln.strip() for ln in norm.splitlines() if ln.strip()]

    address_parts: list[str] = []
    capture_addr = False
    for line in lines:
        low = line.lower()
        if not capture_addr and (
            "ঠিকানা" in line
            or "address" in low
            or "বাসা" in line
            or "গ্রাম" in line
            or "ডাকঘর" in line
        ):
            capture_addr = True
            after = re.split(r"ঠিকানা|address", line, maxsplit=1, flags=re.IGNORECASE)[-1]
            cleaned = _clean_bn_value(after)
            if len(cleaned) >= 3:
                address_parts.append(cleaned)
            continue
        if capture_addr:
            if any(
                stop in low or stop in line
                for stop in (
                    "blood",
                    "রক্তের",
                    "জন্মস্থান",
                    "birth place",
                    "issue",
                    "প্রদানের",
                    "মালিকানা",
                )
            ):
                break
            cleaned = _clean_bn_value(line)
            if cleaned and len(re.findall(r"[A-Za-z0-9\u0980-\u09FF]", cleaned)) >= 3:
                address_parts.append(cleaned)
            if len(address_parts) >= 4:
                break

    address = ", ".join(address_parts)

    blood_group = ""
    bg_match = _BLOOD_GROUP_RE.search(norm) or _STANDALONE_BG_RE.search(norm)
    if bg_match:
        grp = bg_match.group(1).upper()
        if grp == "0":
            grp = "O"
        blood_group = f"{grp}{bg_match.group(2)}"

    return {
        "address": address,
        "blood_group": blood_group,
    }


class NIDExtractionService:
    """Decodes NID photos cleanly and runs independent front/back Tesseract OCR."""

    def prepare_uploaded_image_sync(self, raw_bytes: bytes) -> tuple[bytes, str, int]:
        t0 = time.perf_counter()
        bgr = decode_image_bgr(raw_bytes)
        if bgr is None:
            raise ValueError(
                "Unable to read uploaded NID photo. Allowed formats: JPEG, PNG, WebP, HEIC."
            )
        jpeg_bytes = encode_bgr_to_jpeg_bytes(bgr, max_dim=1600, quality=86)
        decode_ms = int((time.perf_counter() - t0) * 1000)
        return jpeg_bytes, jpeg_bytes_to_data_uri(jpeg_bytes), decode_ms

    def extract_front_sync(self, image_bytes: bytes) -> SideOCRResult:
        t0 = time.perf_counter()
        bgr = decode_image_bgr(image_bytes)
        decode_ms = int((time.perf_counter() - t0) * 1000)
        if bgr is None:
            return SideOCRResult(
                side="front",
                status="FAILED",
                error="Could not decode front NID image.",
                decode_ms=decode_ms,
            )

        t_ocr = time.perf_counter()
        raw_text, engine_status, best_candidate, tess_dir, lang = _run_side_ocr_with_candidate(
            bgr, side="front"
        )
        t_parse = time.perf_counter()
        fields, card_format = _parse_front_fields(raw_text)

        # If PSM 6 skipped Bangla lines (e.g. পিতা, মাতা, or নাম next to portrait), backfill cleanly with PSM 11
        if (
            best_candidate is not None
            and engine_status == "ok"
            and (not fields.get("name_bn") or not fields.get("father_name") or not fields.get("mother_name"))
        ):
            sparse_txt, _ = _ocr_single_mat(
                best_candidate, tess_dir=tess_dir, lang=lang, timeout_s=45, psm=11
            )
            if sparse_txt:
                sparse_fields, _ = _parse_front_fields(sparse_txt)
                for k, v in sparse_fields.items():
                    if v and not fields.get(k):
                        fields[k] = v
                if fields.get("name_en") and not fields.get("full_name"):
                    fields["full_name"] = fields["name_en"]

        ocr_ms = int((t_parse - t_ocr) * 1000)
        parse_ms = int((time.perf_counter() - t_parse) * 1000)

        populated = sum(1 for v in fields.values() if v)
        if engine_status in ("unavailable", "timeout", "error"):
            return SideOCRResult(
                side="front",
                status="FAILED",
                fields=fields,
                card_format=card_format,
                error=(
                    "OCR engine is unavailable on server."
                    if engine_status == "unavailable"
                    else "Front-side OCR timed out or encountered an error. You can retry front side or enter details manually."
                ),
                decode_ms=decode_ms,
                ocr_ms=ocr_ms,
                parse_ms=parse_ms,
            )

        if populated == 0:
            return SideOCRResult(
                side="front",
                status="FAILED",
                fields=fields,
                card_format=card_format,
                error="No readable fields were detected on the NID front side. Try rotating the image or click Retry front side.",
                decode_ms=decode_ms,
                ocr_ms=ocr_ms,
                parse_ms=parse_ms,
            )

        logger.info(
            "nid_front_ocr_finished",
            status="COMPLETED",
            decode_ms=decode_ms,
            ocr_ms=ocr_ms,
            parse_ms=parse_ms,
            fields_count=populated,
        )
        return SideOCRResult(
            side="front",
            status="COMPLETED",
            fields=fields,
            card_format=card_format,
            decode_ms=decode_ms,
            ocr_ms=ocr_ms,
            parse_ms=parse_ms,
        )

    def extract_back_sync(self, image_bytes: bytes) -> SideOCRResult:
        t0 = time.perf_counter()
        bgr = decode_image_bgr(image_bytes)
        decode_ms = int((time.perf_counter() - t0) * 1000)
        if bgr is None:
            return SideOCRResult(
                side="back",
                status="FAILED",
                error="Could not decode back NID image.",
                decode_ms=decode_ms,
            )

        t_ocr = time.perf_counter()
        raw_text, engine_status, best_candidate, tess_dir, lang = _run_side_ocr_with_candidate(
            bgr, side="back"
        )
        t_parse = time.perf_counter()
        fields = _parse_back_fields(raw_text)

        if (
            best_candidate is not None
            and engine_status == "ok"
            and (not fields.get("address") or not fields.get("blood_group"))
        ):
            sparse_txt, _ = _ocr_single_mat(
                best_candidate, tess_dir=tess_dir, lang=lang, timeout_s=45, psm=11
            )
            if sparse_txt:
                sparse_fields = _parse_back_fields(sparse_txt)
                for k, v in sparse_fields.items():
                    if v and not fields.get(k):
                        fields[k] = v

        ocr_ms = int((t_parse - t_ocr) * 1000)
        parse_ms = int((time.perf_counter() - t_parse) * 1000)

        populated = sum(1 for v in fields.values() if v)
        if engine_status in ("unavailable", "timeout", "error"):
            return SideOCRResult(
                side="back",
                status="FAILED",
                fields=fields,
                error=(
                    "OCR engine is unavailable on server."
                    if engine_status == "unavailable"
                    else "Back-side OCR timed out. Click Retry back side or enter your address manually."
                ),
                decode_ms=decode_ms,
                ocr_ms=ocr_ms,
                parse_ms=parse_ms,
            )

        if populated == 0:
            return SideOCRResult(
                side="back",
                status="FAILED",
                fields=fields,
                error="Could not read address or blood group from the back image. Try rotating it or click Retry back side.",
                decode_ms=decode_ms,
                ocr_ms=ocr_ms,
                parse_ms=parse_ms,
            )

        logger.info(
            "nid_back_ocr_finished",
            status="COMPLETED",
            decode_ms=decode_ms,
            ocr_ms=ocr_ms,
            parse_ms=parse_ms,
            fields_count=populated,
        )
        return SideOCRResult(
            side="back",
            status="COMPLETED",
            fields=fields,
            decode_ms=decode_ms,
            ocr_ms=ocr_ms,
            parse_ms=parse_ms,
        )

    async def extract_front(self, image_bytes: bytes) -> SideOCRResult:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self.extract_front_sync, image_bytes)

    async def extract_back(self, image_bytes: bytes) -> SideOCRResult:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self.extract_back_sync, image_bytes)


def get_nid_extraction_service() -> NIDExtractionService:
    return NIDExtractionService()
