"""
RentHub — End-to-End Local Bangladesh NID OCR & Manual Verification Tests

Tests:
1. Local OCR runtime check (`tesseract`, `eng` & `ben` traineddata, `pillow-heif` HEIC decode).
2. Real-Tesseract E2E autofill on synthetic Bangla + English front & back NID cards
   (including leading-zero NID numbers, Bangla digits, and multiline back addresses),
   plus manual correction preservation, face capture submission confirmation message,
   and admin review + booking gate.
3. Sideways 90°-rotated iPhone HEIC front & back decode + background OCR + retry rotation endpoint.
4. One unreadable side (front succeeds while back fails) with per-side status & selective retry.
5. Simulated >120s slow OCR returning draft_id immediately (<2s), preserving concurrent user edits,
   separating original OCR output from user corrections, and startup recovery after server restart.
"""

from __future__ import annotations

import asyncio
import io
import json
import time
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import AsyncMock

import cv2
import numpy as np
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from PIL import Image, ImageDraw, ImageFont
from pillow_heif import from_pillow as heif_from_pillow
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.auth.jwt import create_access_token
from app.auth.password import hash_password
from app.core.config import settings
from app.database.base import Base
from app.database.redis import get_redis
from app.database.session import get_db
from app.main import create_application
from app.models.category import Category
from app.models.identity_verification import IdentityVerification
from app.models.product import Product
from app.models.user import Role, User
from app.services.identity_verification import nid_extractor, verification_service
from app.services.identity_verification.private_storage import get_private_storage

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
FACE_A_PATH = FIXTURES_DIR / "synthetic_face_a.jpg"
FONT_EN = "/System/Library/Fonts/Supplemental/Arial.ttf"
FONT_EN_BOLD = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"
FONT_BN = "/System/Library/Fonts/KohinoorBangla.ttc"


def _load_font(path: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        try:
            return ImageFont.truetype(FONT_EN_BOLD, size)
        except OSError:
            return ImageFont.load_default()


def build_synthetic_bn_en_nid_front(nid_text: str = "0123456789") -> bytes:
    """Render a crisp synthetic Bangladesh NID front image with known Bangla + English fields."""
    w, h = 920, 580
    img = Image.new("RGB", (w, h), (242, 245, 248))
    draw = ImageDraw.Draw(img)
    f_hdr = _load_font(FONT_EN_BOLD, 24)
    f_en = _load_font(FONT_EN_BOLD, 24)
    f_bn = _load_font(FONT_BN, 28)

    draw.text((160, 18), "Government of the People's Republic of Bangladesh", fill=(20, 40, 80), font=f_hdr)
    draw.text((250, 52), "National ID Card", fill=(165, 25, 35), font=f_hdr)

    if FACE_A_PATH.exists():
        portrait = Image.open(FACE_A_PATH).convert("RGB").resize((190, 210))
        img.paste(portrait, (40, 130))

    draw.text((260, 120), "নাম: করিম হাসান", fill=(15, 20, 30), font=f_bn)
    draw.text((260, 170), "Name: MD KARIM HASAN", fill=(15, 20, 30), font=f_en)
    draw.text((260, 220), "পিতা: কামাল হাসান", fill=(15, 20, 30), font=f_bn)
    draw.text((260, 270), "মাতা: আমিনা বেগম", fill=(15, 20, 30), font=f_bn)
    draw.text((260, 325), "Date of Birth: 05 Mar 1992", fill=(180, 30, 30), font=f_en)
    draw.text((260, 375), f"ID NO: {nid_text}", fill=(180, 30, 30), font=f_en)

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=95)
    return buf.getvalue()


def build_synthetic_bn_en_nid_back() -> bytes:
    """Render a synthetic Bangladesh NID back image with multiline Bangla address + Blood Group."""
    w, h = 920, 580
    img = Image.new("RGB", (w, h), (242, 245, 248))
    draw = ImageDraw.Draw(img)
    f_bn = _load_font(FONT_BN, 28)
    f_en = _load_font(FONT_EN_BOLD, 24)

    draw.text((60, 70), "ঠিকানা: বাসা ৪২, রোড ৩", fill=(20, 25, 35), font=f_bn)
    draw.text((60, 120), "ধানমন্ডি, ঢাকা ১২০৫", fill=(20, 25, 35), font=f_bn)
    draw.text((60, 195), "Blood Group: B+", fill=(165, 25, 35), font=f_en)

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=95)
    return buf.getvalue()


def build_blank_unreadable_card() -> bytes:
    """Render an unreadable noisy gray card with zero text."""
    rng = np.random.default_rng(42)
    noise = rng.integers(195, 215, size=(400, 640, 3), dtype=np.uint8)
    ok, buf = cv2.imencode(".jpg", noise, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
    assert ok
    return buf.tobytes()


def encode_heic(jpeg_bytes: bytes, *, rotate_cw_deg: int = 0) -> bytes:
    with Image.open(io.BytesIO(jpeg_bytes)) as pil_img:
        img = pil_img.convert("RGB")
        if rotate_cw_deg:
            img = img.rotate(-rotate_cw_deg, expand=True)
        heif_file = heif_from_pillow(img)
        heic_buf = io.BytesIO()
        heif_file.save(heic_buf, quality=90)
        return heic_buf.getvalue()


def build_selfie_challenge_video(
    *,
    mode: str = "valid",
    turn_direction: str = "LEFT",
    actions: list[str] | None = None,
) -> bytes:
    """
    Build a continuous MP4 video clip using synthetic_face_a.jpg + YuNet landmarks.
    Modes: valid, static, sideways_translate, blink_only, wrong_turn, wrong_order.
    """
    import math
    import tempfile

    from app.services.identity_verification.face_detection import get_face_detection_service

    det = get_face_detection_service()
    raw_face = cv2.imread(str(FACE_A_PATH))
    assert raw_face is not None
    # Embed portrait into a slightly wider 520x420 studio frame so sideways translations keep face inside view
    canvas_w, canvas_h = 520, 420
    face_box = cv2.resize(raw_face, (420, 420))
    base = np.full((canvas_h, canvas_w, 3), 232, dtype=np.uint8)
    base[0:420, 50:470] = face_box

    res0 = det.detect_bgr_sync(base)
    assert res0.faces_found == 1
    loc0 = res0.face_locations[0]
    re0, le0, _, _, _ = loc0.landmarks_5pt
    iod0 = math.hypot(le0[0] - re0[0], le0[1] - re0[1])

    def render_blink(bgr: np.ndarray) -> np.ndarray:
        out = bgr.copy()
        for ex, ey in (re0, le0):
            cx, cy = int(ex), int(ey)
            hw, hh = max(6, int(iod0 * 0.20)), max(4, int(iod0 * 0.11))
            skin = np.median(out[max(0, cy - hh - 6) : max(1, cy - hh), max(0, cx - hw) : cx + hw], axis=(0, 1))
            cv2.rectangle(out, (cx - hw, cy - hh), (cx + hw, cy + hh), skin.tolist(), -1)
            cv2.line(out, (cx - int(hw * 0.7), cy), (cx + int(hw * 0.7), cy), (skin * 0.72).tolist(), 2)
            y1, y2 = max(0, cy - hh - 2), min(canvas_h, cy + hh + 2)
            x1, x2 = max(0, cx - hw - 2), min(canvas_w, cx + hw + 2)
            out[y1:y2, x1:x2] = cv2.GaussianBlur(out[y1:y2, x1:x2], (5, 5), 0)
        return out

    def render_yaw(bgr: np.ndarray, shift_px: float) -> np.ndarray:
        if abs(shift_px) < 0.5:
            return bgr.copy()
        mx, my = np.meshgrid(np.arange(canvas_w, dtype=np.float32), np.arange(canvas_h, dtype=np.float32))
        fcx, fcy = (loc0.left + loc0.right) / 2.0, (loc0.top + loc0.bottom) / 2.0
        rx, ry = loc0.width * 0.42, loc0.height * 0.45
        weight = np.exp(-1.8 * (((mx - fcx) / max(rx, 1.0)) ** 2 + ((my - fcy) / max(ry, 1.0)) ** 2))
        mx = np.clip(mx - shift_px * weight, 0, canvas_w - 1).astype(np.float32)
        return cv2.remap(bgr, mx, my, cv2.INTER_LINEAR)

    def render_translate(dx_px: int) -> np.ndarray:
        out = np.full((canvas_h, canvas_w, 3), 232, dtype=np.uint8)
        small = cv2.resize(raw_face, (340, 340))
        x0 = max(0, min(canvas_w - 340, 90 + dx_px))
        out[40:380, x0 : x0 + 340] = small
        return out

    def blink_seq() -> list[np.ndarray]:
        closed = render_blink(base)
        return [base.copy(), base.copy(), closed, closed, closed, base.copy(), base.copy()]

    def turn_seq(dir_name: str) -> list[np.ndarray]:
        peak = +19.0 if dir_name == "LEFT" else -19.0
        return [
            base.copy(),
            render_yaw(base, peak * 0.55),
            render_yaw(base, peak),
            render_yaw(base, peak),
            render_yaw(base, peak * 0.55),
            base.copy(),
        ]

    seq: list[np.ndarray] = []
    act_list = actions or ["BLINK", f"TURN_{turn_direction}"]
    opp_dir = "RIGHT" if turn_direction == "LEFT" else "LEFT"

    if mode == "static":
        seq = [base.copy() for _ in range(18)]
    elif mode == "sideways_translate":
        offsets = [0, 0, -35, -60, -35, 0, 35, 60, 35, 0, 0, 0, -25, 0]
        seq = [render_translate(dx) for dx in offsets]
    elif mode == "blink_only":
        seq = [base.copy() for _ in range(4)] + blink_seq() + [base.copy() for _ in range(5)]
    elif mode == "wrong_turn":
        seq = [base.copy(), base.copy()]
        for act in act_list:
            seq.extend(blink_seq() if act == "BLINK" else turn_seq(opp_dir))
        seq.extend([base.copy(), base.copy()])
    elif mode == "wrong_order":
        seq = [base.copy(), base.copy()]
        for act in reversed(act_list):
            if act == "BLINK":
                seq.extend(blink_seq())
            else:
                seq.extend(turn_seq(turn_direction))
        seq.extend([base.copy(), base.copy()])
    else:
        # "valid": straight baseline -> actions in exact issued order -> final center
        seq = [base.copy(), base.copy(), base.copy()]
        for act in act_list:
            if act == "BLINK":
                seq.extend(blink_seq())
            else:
                seq.extend(turn_seq(turn_direction))
        seq.extend([base.copy(), base.copy()])

    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=True) as tf:
        vw = cv2.VideoWriter(tf.name, cv2.VideoWriter_fourcc(*"mp4v"), 12.0, (canvas_w, canvas_h))
        assert vw.isOpened()
        for frame in seq:
            vw.write(frame)
        vw.release()
        return Path(tf.name).read_bytes()


@pytest_asyncio.fixture(scope="function")
async def iso_db_env():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    table_names = [
        "users",
        "roles",
        "permissions",
        "user_roles",
        "role_permissions",
        "refresh_tokens",
        "identity_verifications",
        "lister_applications",
        "categories",
        "cities",
        "products",
        "product_images",
        "bookings",
        "notifications",
        "disputes",
        "gps_tracking_sessions",
        "system_settings",
    ]
    tables = [Base.metadata.tables[n] for n in table_names if n in Base.metadata.tables]
    async with engine.begin() as conn:
        await conn.run_sync(lambda c: Base.metadata.create_all(c, tables=tables))

    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    verification_service.set_ocr_session_factory(factory)
    async with factory() as session:
        yield session, factory

    verification_service.set_ocr_session_factory(None)
    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def api_env(iso_db_env, tmp_path: Path, monkeypatch):
    iso_db_session, factory = iso_db_env
    private_dir = tmp_path / "private_identity_test"
    uploads_dir = tmp_path / "public_uploads_test"
    private_dir.mkdir(parents=True, exist_ok=True)
    uploads_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(settings, "IDENTITY_PRIVATE_STORAGE_PATH", str(private_dir))
    monkeypatch.setattr(settings, "LOCAL_STORAGE_PATH", str(uploads_dir))
    monkeypatch.setattr(settings, "IDENTITY_VERIFICATION_REQUIRED", True)
    monkeypatch.setattr(settings, "IDENTITY_TESSDATA_DIR", "")

    customer_role = Role(name="customer", description="Customer")
    owner_role = Role(name="owner", description="Owner")
    admin_role = Role(name="admin", description="Admin")
    iso_db_session.add_all([customer_role, owner_role, admin_role])
    await iso_db_session.flush()

    customer = User(
        email="renter@example.test",
        password_hash=hash_password("StrongPass123!"),
        first_name="Test",
        last_name="Renter",
        is_email_verified=True,
        identity_verification_status="NOT_STARTED",
        roles=[customer_role],
    )
    owner = User(
        email="owner@example.test",
        password_hash=hash_password("StrongPass123!"),
        first_name="Test",
        last_name="Owner",
        is_email_verified=True,
        identity_verification_status="VERIFIED",
        roles=[owner_role],
    )
    admin = User(
        email="admin@example.test",
        password_hash=hash_password("StrongPass123!"),
        first_name="Test",
        last_name="Admin",
        is_email_verified=True,
        identity_verification_status="VERIFIED",
        roles=[admin_role],
    )
    iso_db_session.add_all([customer, owner, admin])
    await iso_db_session.flush()

    category = Category(name="Cameras", slug="cameras-test")
    iso_db_session.add(category)
    await iso_db_session.flush()

    product = Product(
        owner_id=owner.id,
        category_id=category.id,
        title="Studio Mirror Camera",
        slug="studio-mirror-camera",
        price_per_day=1500.0,
        security_deposit=500.0,
        condition="Excellent",
        delivery_option="Pick-up",
        status="APPROVED",
        is_active=True,
        city="Dhaka",
    )
    iso_db_session.add(product)
    await iso_db_session.commit()

    app = create_application()
    mock_redis = AsyncMock()
    mock_redis.ping.return_value = True

    async def override_db():
        yield iso_db_session

    async def override_redis():
        return mock_redis

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_redis] = override_redis

    customer_token = create_access_token(customer.id, customer.email, ["customer"])
    admin_token = create_access_token(admin.id, admin.email, ["admin"])

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield {
            "client": client,
            "db": iso_db_session,
            "factory": factory,
            "customer": customer,
            "product": product,
            "uploads_dir": uploads_dir,
            "private_dir": private_dir,
            "headers": {"Authorization": f"Bearer {customer_token}"},
            "admin_headers": {"Authorization": f"Bearer {admin_token}"},
        }

    app.dependency_overrides.clear()


def test_ocr_runtime_ready():
    rt = nid_extractor.check_ocr_runtime()
    assert rt["tesseract_bin"] is True
    assert rt["eng_traineddata"] is True
    assert rt["ben_traineddata"] is True
    assert rt["heic_decoder"] is True
    assert rt["ready"] is True


async def _complete_step2_email_otp(client: AsyncClient, headers: dict[str, str]) -> None:
    send_res = await client.post("/api/v1/identity-verification/email/send-code", headers=headers)
    assert send_res.status_code == 200, send_res.text
    code = send_res.json().get("dev_code")
    assert code and len(code) == 6
    ver_res = await client.post(
        "/api/v1/identity-verification/email/verify-code",
        json={"code": code},
        headers=headers,
    )
    assert ver_res.status_code == 200, ver_res.text
    assert ver_res.json()["email_verified"] is True


@pytest.mark.asyncio
async def test_e2e_real_ocr_bangla_english_autofill_and_manual_review(api_env):
    client: AsyncClient = api_env["client"]
    headers = api_env["headers"]
    admin_headers = api_env["admin_headers"]
    product: Product = api_env["product"]

    front_bytes = build_synthetic_bn_en_nid_front(nid_text="0123456789")
    back_bytes = build_synthetic_bn_en_nid_back()

    # Step 1: Must reject upload before consent
    no_consent = await client.post(
        "/api/v1/identity-verification/documents",
        files={
            "front_file": ("front.jpg", front_bytes, "image/jpeg"),
            "back_file": ("back.jpg", back_bytes, "image/jpeg"),
        },
        headers=headers,
    )
    assert no_consent.status_code == 400

    await client.post("/api/v1/identity-verification/start", headers=headers)
    consent_res = await client.post(
        "/api/v1/identity-verification/consent",
        json={"consent_given": True},
        headers=headers,
    )
    assert consent_res.status_code == 200
    await _complete_step2_email_otp(client, headers)

    # Step 3: Upload returns draft_id immediately (< 5s) without waiting on OCR
    t0 = time.perf_counter()
    doc_res = await client.post(
        "/api/v1/identity-verification/documents",
        files={
            "front_file": ("front.jpg", front_bytes, "image/jpeg"),
            "back_file": ("back.jpg", back_bytes, "image/jpeg"),
        },
        headers=headers,
    )
    upload_elapsed_s = time.perf_counter() - t0
    assert doc_res.status_code == 200, doc_res.text
    doc_data = doc_res.json()
    draft_id = doc_data["draft_id"]
    assert draft_id
    assert doc_data["status"] == "DOCUMENTS_UPLOADED"
    assert doc_data["message"] == "Photos saved. Reading your NID details…"
    assert upload_elapsed_s < 5.0

    # Wait cleanly for background OCR job to finish on the saved private images
    await verification_service.wait_for_draft_ocr(draft_id, timeout=20.0)

    draft_res = await client.get(
        f"/api/v1/identity-verification/drafts/{draft_id}",
        headers=headers,
    )
    assert draft_res.status_code == 200, draft_res.text
    draft = draft_res.json()

    assert draft["front_ocr_status"] == "COMPLETED"
    assert draft["back_ocr_status"] == "COMPLETED"
    assert draft["nid_front_image"] and draft["nid_front_image"].startswith("data:image/jpeg;base64,")
    assert draft["nid_back_image"] and draft["nid_back_image"].startswith("data:image/jpeg;base64,")

    # Record non-PII timings from draft metrics
    metrics = draft["ocr_metrics"]
    print(f"\n[TIMINGS E2E BANGLA+ENGLISH] front={metrics.get('front')} back={metrics.get('back')}")
    assert metrics["front"]["ocr_ms"] >= 0
    assert metrics["back"]["ocr_ms"] >= 0

    # Assert expected fields autofilled before user types anything (including leading zero!)
    extracted = draft["extracted_info"]
    assert extracted["name_en"] == "MD KARIM HASAN"
    assert extracted["full_name"] == "MD KARIM HASAN"
    assert extracted["name_bn"] == "করিম হাসান"
    assert extracted["nid_number"] == "0123456789"
    assert extracted["date_of_birth"] == "05 Mar 1992"
    assert extracted["father_name"] == "কামাল হাসান"
    assert extracted["mother_name"] == "আমিনা বেগম"
    assert "বাসা" in extracted["address"] and "1205" in extracted["address"]
    assert extracted["blood_group"] == "B+"

    # Step 3: User corrects address & confirms, while original OCR output stays separate
    confirmed_payload = {
        "full_name": extracted["full_name"],
        "name_en": extracted["name_en"],
        "name_bn": extracted["name_bn"],
        "nid_number": extracted["nid_number"],
        "date_of_birth": extracted["date_of_birth"],
        "father_name": extracted["father_name"],
        "mother_name": extracted["mother_name"],
        "address": "বাসা ৪২, রোড ৩, ধানমন্ডি, ঢাকা ১২০৫ (Corrected Apt 4B)",
        "blood_group": "B+",
        "user_edited_fields": ["address"],
    }
    review_res = await client.put(
        "/api/v1/identity-verification/review-info",
        json=confirmed_payload,
        headers=headers,
    )
    assert review_res.status_code == 200
    assert review_res.json()["status"] == "INFO_CONFIRMED"

    # Step 4: Issue randomized expiring video challenge & submit continuous selfie video
    ch_res = await client.post("/api/v1/identity-verification/selfie/challenge", headers=headers)
    assert ch_res.status_code == 200, ch_res.text
    challenge = ch_res.json()
    assert challenge["turn_direction"] in ("LEFT", "RIGHT")
    assert set(challenge["actions"]) == {"BLINK", f"TURN_{challenge['turn_direction']}"}
    assert challenge["steps"][0]["instruction"] == "Look straight at the camera."

    valid_video_bytes = build_selfie_challenge_video(
        mode="valid",
        turn_direction=challenge["turn_direction"],
        actions=challenge["actions"],
    )
    selfie_res = await client.post(
        "/api/v1/identity-verification/selfie",
        files={"video": ("selfie_challenge.mp4", valid_video_bytes, "video/mp4")},
        data={"challenge_nonce": challenge["nonce"]},
        headers=headers,
    )
    assert selfie_res.status_code == 200, selfie_res.text
    selfie_data = selfie_res.json()
    assert selfie_data["status"] == "MANUAL_REVIEW"
    assert selfie_data["has_selfie_video"] is True
    assert selfie_data["frames_saved"] == 4
    assert selfie_data["message"] == (
        "Your documents have been submitted. A RentHub administrator will review them. "
        "You can check your verification status here."
    )

    # Booking blocked while in MANUAL_REVIEW
    booking_payload = {
        "product_id": str(product.id),
        "start_date": (date.today() + timedelta(days=2)).isoformat(),
        "end_date": (date.today() + timedelta(days=4)).isoformat(),
    }
    blocked = await client.post("/api/v1/bookings", json=booking_payload, headers=headers)
    assert blocked.status_code == 403

    # Non-admin denied admin endpoints
    non_admin = await client.get("/api/v1/admin/identity-verifications", headers=headers)
    assert non_admin.status_code == 403
    non_admin_vid = await client.get(
        f"/api/v1/admin/identity-verifications/{product.id}/selfie-video", headers=headers
    )
    assert non_admin_vid.status_code == 403

    # Admin inspects original OCR info + user corrections + images + video challenge playback
    list_res = await client.get("/api/v1/admin/identity-verifications?status=MANUAL_REVIEW", headers=admin_headers)
    assert list_res.status_code == 200
    verif_id = list_res.json()[0]["id"]

    detail_res = await client.get(f"/api/v1/admin/identity-verifications/{verif_id}", headers=admin_headers)
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["original_extracted_info"]["nid_number"] == "0123456789"
    assert "Corrected Apt 4B" in detail["extracted_info"]["address"]
    assert "Corrected Apt 4B" not in detail["original_extracted_info"]["address"]
    assert detail["has_selfie_video"] is True
    assert detail["selfie_challenge"]["evaluation"]["blink_at_ms"] >= 0
    assert detail["selfie_challenge"]["evaluation"]["turn_at_ms"] >= 0
    assert len(detail["face_capture_frames"]) == 4

    # Admin plays video stream (full 200 + Safari iOS Range 206 support)
    vid_res = await client.get(
        f"/api/v1/admin/identity-verifications/{verif_id}/selfie-video", headers=admin_headers
    )
    assert vid_res.status_code == 200
    assert len(vid_res.content) == len(valid_video_bytes)

    range_res = await client.get(
        f"/api/v1/admin/identity-verifications/{verif_id}/selfie-video",
        headers={**admin_headers, "Range": "bytes=0-255"},
    )
    assert range_res.status_code == 206
    assert range_res.headers["content-range"].startswith("bytes 0-255/")

    # Admin APPROVE unlocks booking
    approve_res = await client.patch(
        f"/api/v1/admin/identity-verifications/{verif_id}/review",
        json={"action": "APPROVE", "notes": "NID details and selfie verified"},
        headers=admin_headers,
    )
    assert approve_res.status_code == 200
    assert approve_res.json()["status"] == "VERIFIED"

    ok_booking = await client.post("/api/v1/bookings", json=booking_payload, headers=headers)
    assert ok_booking.status_code in (200, 201), ok_booking.text


@pytest.mark.asyncio
async def test_sideways_heic_rotation_and_retry_endpoint(api_env):
    client: AsyncClient = api_env["client"]
    headers = api_env["headers"]

    front_heic_sideways = encode_heic(
        build_synthetic_bn_en_nid_front(nid_text="0098 765 432"),
        rotate_cw_deg=90,
    )
    back_heic_sideways = encode_heic(build_synthetic_bn_en_nid_back(), rotate_cw_deg=270)

    await client.post("/api/v1/identity-verification/start", headers=headers)
    await client.post(
        "/api/v1/identity-verification/consent",
        json={"consent_given": True},
        headers=headers,
    )
    await _complete_step2_email_otp(client, headers)

    doc_res = await client.post(
        "/api/v1/identity-verification/documents",
        files={
            "front_file": ("IMG_SIDEWAYS_FRONT.HEIC", front_heic_sideways, "image/heic"),
            "back_file": ("IMG_SIDEWAYS_BACK.HEIC", back_heic_sideways, "image/heic"),
        },
        headers=headers,
    )
    assert doc_res.status_code == 200, doc_res.text
    draft_id = doc_res.json()["draft_id"]

    await verification_service.wait_for_draft_ocr(draft_id, timeout=25.0)
    draft_res = await client.get(
        f"/api/v1/identity-verification/drafts/{draft_id}",
        headers=headers,
    )
    assert draft_res.status_code == 200
    draft = draft_res.json()

    print(f"\n[TIMINGS SIDEWAYS HEIC] {draft['ocr_metrics']}")
    assert draft["front_ocr_status"] == "COMPLETED"
    assert draft["back_ocr_status"] == "COMPLETED"
    assert draft["extracted_info"]["nid_number"] == "0098765432"
    assert draft["extracted_info"]["name_en"] == "MD KARIM HASAN"
    assert draft["extracted_info"]["date_of_birth"] == "05 Mar 1992"
    assert draft["extracted_info"]["blood_group"] == "B+"

    # Explicitly test user Rotate 90° + Retry endpoint reuses private stored draft photos
    retry_res = await client.post(
        f"/api/v1/identity-verification/drafts/{draft_id}/retry-ocr",
        json={"side": "back", "rotate_front_deg": 0, "rotate_back_deg": 90},
        headers=headers,
    )
    assert retry_res.status_code == 200
    await verification_service.wait_for_draft_ocr(draft_id, timeout=20.0)
    after_retry = (
        await client.get(f"/api/v1/identity-verification/drafts/{draft_id}", headers=headers)
    ).json()
    assert after_retry["back_ocr_status"] == "COMPLETED"


@pytest.mark.asyncio
async def test_one_unreadable_side_and_selective_retry(api_env):
    client: AsyncClient = api_env["client"]
    headers = api_env["headers"]

    front_bytes = build_synthetic_bn_en_nid_front(nid_text="0199887766")
    unreadable_back = build_blank_unreadable_card()

    await client.post("/api/v1/identity-verification/start", headers=headers)
    await client.post(
        "/api/v1/identity-verification/consent",
        json={"consent_given": True},
        headers=headers,
    )
    await _complete_step2_email_otp(client, headers)

    doc_res = await client.post(
        "/api/v1/identity-verification/documents",
        files={
            "front_file": ("front.jpg", front_bytes, "image/jpeg"),
            "back_file": ("blank_back.jpg", unreadable_back, "image/jpeg"),
        },
        headers=headers,
    )
    assert doc_res.status_code == 200
    draft_id = doc_res.json()["draft_id"]

    await verification_service.wait_for_draft_ocr(draft_id, timeout=20.0)
    draft = (
        await client.get(f"/api/v1/identity-verification/drafts/{draft_id}", headers=headers)
    ).json()

    # Front succeeds independently even though back side fails!
    assert draft["front_ocr_status"] == "COMPLETED"
    assert draft["back_ocr_status"] == "FAILED"
    assert draft["back_ocr_error"]
    assert draft["extracted_info"]["nid_number"] == "0199887766"
    assert draft["extracted_info"]["name_en"] == "MD KARIM HASAN"

    # Replace private back image on disk and trigger selective Retry back side
    await get_private_storage().save_draft_image(draft_id, "back", build_synthetic_bn_en_nid_back())
    retry_res = await client.post(
        f"/api/v1/identity-verification/drafts/{draft_id}/retry-ocr",
        json={"side": "back", "rotate_front_deg": 0, "rotate_back_deg": 0},
        headers=headers,
    )
    assert retry_res.status_code == 200
    await verification_service.wait_for_draft_ocr(draft_id, timeout=20.0)

    fixed = (
        await client.get(f"/api/v1/identity-verification/drafts/{draft_id}", headers=headers)
    ).json()
    assert fixed["back_ocr_status"] == "COMPLETED"
    assert fixed["extracted_info"]["blood_group"] == "B+"
    assert "ধানমন্ডি" in fixed["extracted_info"]["address"]


@pytest.mark.asyncio
async def test_slow_ocr_over_120s_edit_preservation_and_restart_recovery(api_env, monkeypatch):
    client: AsyncClient = api_env["client"]
    headers = api_env["headers"]
    db: AsyncSession = api_env["db"]

    front_bytes = build_synthetic_bn_en_nid_front(nid_text="0555666777")
    back_bytes = build_synthetic_bn_en_nid_back()

    await client.post("/api/v1/identity-verification/start", headers=headers)
    await client.post(
        "/api/v1/identity-verification/consent",
        json={"consent_given": True},
        headers=headers,
    )
    await _complete_step2_email_otp(client, headers)

    # Simulate OCR front job stalling (>120s scenario) behind a deterministic gate
    started_event = asyncio.Event()
    release_event = asyncio.Event()
    orig_extract_front = nid_extractor.NIDExtractionService.extract_front

    async def slow_extract_front(self, image_bytes: bytes):
        started_event.set()
        await release_event.wait()
        return await orig_extract_front(self, image_bytes)

    with monkeypatch.context() as mp:
        mp.setattr(nid_extractor.NIDExtractionService, "extract_front", slow_extract_front)

        t0 = time.perf_counter()
        doc_res = await client.post(
            "/api/v1/identity-verification/documents",
            files={
                "front_file": ("front.jpg", front_bytes, "image/jpeg"),
                "back_file": ("back.jpg", back_bytes, "image/jpeg"),
            },
            headers=headers,
        )
        elapsed = time.perf_counter() - t0
        assert doc_res.status_code == 200
        assert elapsed < 2.0
        draft_id = doc_res.json()["draft_id"]

        # Wait until background OCR task enters front OCR
        await asyncio.wait_for(started_event.wait(), timeout=5.0)

        # While OCR is running, user edits Full Name & NID Number manually
        save_res = await client.put(
            f"/api/v1/identity-verification/drafts/{draft_id}/fields",
            json={
                "full_name": "USER TYPED NAME",
                "name_en": "USER TYPED NAME",
                "name_bn": "",
                "nid_number": "9999999999",
                "date_of_birth": "",
                "father_name": "",
                "mother_name": "",
                "address": "",
                "blood_group": "",
                "user_edited_fields": ["name_en", "full_name", "nid_number"],
            },
            headers=headers,
        )
        assert save_res.status_code == 200

        # Let background OCR complete
        release_event.set()
        await verification_service.wait_for_draft_ocr(draft_id, timeout=20.0)

    draft = (
        await client.get(f"/api/v1/identity-verification/drafts/{draft_id}", headers=headers)
    ).json()
    assert draft["front_ocr_status"] == "COMPLETED"
    assert draft["back_ocr_status"] == "COMPLETED"

    # Edited fields MUST NOT be overwritten by late OCR completion!
    assert draft["extracted_info"]["name_en"] == "USER TYPED NAME"
    assert draft["extracted_info"]["nid_number"] == "9999999999"
    # Untouched fields MUST be populated from OCR!
    assert draft["extracted_info"]["date_of_birth"] == "05 Mar 1992"
    assert draft["extracted_info"]["father_name"] == "কামাল হাসান"
    assert draft["extracted_info"]["blood_group"] == "B+"
    # Original OCR values preserved separately for admin inspection
    assert draft["original_extracted_info"]["name_en"] == "MD KARIM HASAN"
    assert draft["original_extracted_info"]["nid_number"] == "0555666777"

    # Simulate server restart interrupting a PROCESSING draft and verify recovery
    row_result = await db.execute(
        select(IdentityVerification).where(IdentityVerification.draft_id == draft_id)
    )
    record = row_result.scalar_one()
    record.back_ocr_status = "PROCESSING"
    await db.commit()

    rec_count = await verification_service.recover_pending_ocr_drafts()
    assert rec_count >= 1
    await verification_service.wait_for_draft_ocr(draft_id, timeout=20.0)
    await db.commit()
    db.expire_all()

    recovered = (
        await client.get(f"/api/v1/identity-verification/drafts/{draft_id}", headers=headers)
    ).json()
    assert recovered["back_ocr_status"] == "COMPLETED"


@pytest.mark.asyncio
async def test_selfie_video_liveness_rejections_and_nid_preservation(api_env):
    """
    Verify all incomplete/spoof video submissions are rejected with specific retry prompts,
    never move to MANUAL_REVIEW, preserve NID uploads & confirmed OCR details, and pass on valid retry:
    1. Static portrait
    2. Flat portrait moved sideways
    3. Blink without a head turn
    4. Wrong turn direction
    5. Wrong action order
    6. Expired challenge
    7. Valid turn-and-blink retry -> MANUAL_REVIEW
    """
    client: AsyncClient = api_env["client"]
    headers = api_env["headers"]
    db: AsyncSession = api_env["db"]

    await client.post("/api/v1/identity-verification/start", headers=headers)
    await client.post(
        "/api/v1/identity-verification/consent",
        json={"consent_given": True},
        headers=headers,
    )
    await _complete_step2_email_otp(client, headers)
    doc_res = await client.post(
        "/api/v1/identity-verification/documents",
        files={
            "front_file": ("front.jpg", build_synthetic_bn_en_nid_front("0123456789"), "image/jpeg"),
            "back_file": ("back.jpg", build_synthetic_bn_en_nid_back(), "image/jpeg"),
        },
        headers=headers,
    )
    assert doc_res.status_code == 200
    draft_id = doc_res.json()["draft_id"]
    await verification_service.wait_for_draft_ocr(draft_id, timeout=20.0)

    confirm_res = await client.put(
        "/api/v1/identity-verification/review-info",
        json={
            "full_name": "MD KARIM HASAN",
            "name_en": "MD KARIM HASAN",
            "name_bn": "করিম হাসান",
            "nid_number": "0123456789",
            "date_of_birth": "05 Mar 1992",
            "father_name": "কামাল হাসান",
            "mother_name": "আমিনা বেগম",
            "address": "ধানমন্ডি, ঢাকা ১২০৫",
            "blood_group": "B+",
            "user_edited_fields": [],
        },
        headers=headers,
    )
    assert confirm_res.status_code == 200

    ch_res = await client.post("/api/v1/identity-verification/selfie/challenge", headers=headers)
    assert ch_res.status_code == 200
    ch = ch_res.json()
    req_dir = ch["turn_direction"]
    req_actions = ch["actions"]
    nonce = ch["nonce"]

    def _err_msg(resp) -> str:
        body = resp.json()
        return str((body.get("error") or {}).get("message") or body.get("detail") or "").lower()

    # 1. Static portrait -> must fail & NOT submit to MANUAL_REVIEW
    static_vid = build_selfie_challenge_video(mode="static", turn_direction=req_dir, actions=req_actions)
    r_static = await client.post(
        "/api/v1/identity-verification/selfie",
        files={"video": ("static.mp4", static_vid, "video/mp4")},
        data={"challenge_nonce": nonce},
        headers=headers,
    )
    assert r_static.status_code == 400
    assert (await client.get("/api/v1/identity-verification/status", headers=headers)).json()["status"] != "MANUAL_REVIEW"

    # 2. Portrait moved sideways (no landmark yaw / blink) -> must fail
    sideways_vid = build_selfie_challenge_video(mode="sideways_translate", turn_direction=req_dir, actions=req_actions)
    r_sideways = await client.post(
        "/api/v1/identity-verification/selfie",
        files={"video": ("sideways.mp4", sideways_vid, "video/mp4")},
        data={"challenge_nonce": nonce},
        headers=headers,
    )
    assert r_sideways.status_code == 400
    assert (await client.get("/api/v1/identity-verification/status", headers=headers)).json()["status"] != "MANUAL_REVIEW"

    # 3. Blink without a head turn -> must fail with head turn message
    blink_only_vid = build_selfie_challenge_video(mode="blink_only", turn_direction=req_dir, actions=req_actions)
    r_blink_only = await client.post(
        "/api/v1/identity-verification/selfie",
        files={"video": ("blink_only.mp4", blink_only_vid, "video/mp4")},
        data={"challenge_nonce": nonce},
        headers=headers,
    )
    assert r_blink_only.status_code == 400
    assert "turn" in _err_msg(r_blink_only)

    # 4. Wrong turn direction -> must fail with wrong turn direction error
    wrong_dir_vid = build_selfie_challenge_video(mode="wrong_turn", turn_direction=req_dir, actions=req_actions)
    r_wrong_dir = await client.post(
        "/api/v1/identity-verification/selfie",
        files={"video": ("wrong_dir.mp4", wrong_dir_vid, "video/mp4")},
        data={"challenge_nonce": nonce},
        headers=headers,
    )
    assert r_wrong_dir.status_code == 400
    assert "wrong turn direction" in _err_msg(r_wrong_dir)

    # 5. Actions performed in wrong order -> must fail with order error
    wrong_ord_vid = build_selfie_challenge_video(mode="wrong_order", turn_direction=req_dir, actions=req_actions)
    r_wrong_ord = await client.post(
        "/api/v1/identity-verification/selfie",
        files={"video": ("wrong_order.mp4", wrong_ord_vid, "video/mp4")},
        data={"challenge_nonce": nonce},
        headers=headers,
    )
    assert r_wrong_ord.status_code == 400
    assert "order" in _err_msg(r_wrong_ord)

    # 6. Verify NID uploads & confirmed OCR info remain preserved across all retries
    st_after = (await client.get("/api/v1/identity-verification/status", headers=headers)).json()
    assert st_after["has_nid_front"] is True
    assert st_after["has_nid_back"] is True
    assert st_after["extracted_info"]["user_confirmed"] is True
    assert st_after["extracted_info"]["nid_number"] == "0123456789"
    assert st_after["status"] != "MANUAL_REVIEW"

    # 7. Expired challenge -> must fail with expired error
    row_res = await db.execute(select(IdentityVerification).where(IdentityVerification.draft_id == draft_id))
    rec = row_res.scalar_one()
    ch_meta = json.loads(rec.selfie_challenge_json)
    ch_meta["expires_at"] = "2020-01-01T00:00:00+00:00"
    rec.selfie_challenge_json = json.dumps(ch_meta)
    await db.commit()

    valid_old_vid = build_selfie_challenge_video(mode="valid", turn_direction=req_dir, actions=req_actions)
    r_expired = await client.post(
        "/api/v1/identity-verification/selfie",
        files={"video": ("expired.mp4", valid_old_vid, "video/mp4")},
        data={"challenge_nonce": nonce},
        headers=headers,
    )
    assert r_expired.status_code == 400
    assert "expired" in _err_msg(r_expired)

    # 8. Issue fresh challenge & submit valid matching video -> MANUAL_REVIEW
    fresh_ch = (await client.post("/api/v1/identity-verification/selfie/challenge", headers=headers)).json()
    fresh_valid_vid = build_selfie_challenge_video(
        mode="valid",
        turn_direction=fresh_ch["turn_direction"],
        actions=fresh_ch["actions"],
    )
    r_ok = await client.post(
        "/api/v1/identity-verification/selfie",
        files={"video": ("valid.mp4", fresh_valid_vid, "video/mp4")},
        data={"challenge_nonce": fresh_ch["nonce"]},
        headers=headers,
    )
    assert r_ok.status_code == 200, r_ok.text
    assert r_ok.json()["status"] == "MANUAL_REVIEW"
    assert r_ok.json()["has_selfie_video"] is True


@pytest.mark.asyncio
async def test_admin_reject_wipes_user_info_sends_email_notification_and_restarts_from_consent(api_env, monkeypatch):
    from app.models.notification import Notification
    from app.services.email import EmailService

    client: AsyncClient = api_env["client"]
    headers = api_env["headers"]
    admin_headers = api_env["admin_headers"]
    db: AsyncSession = api_env["db"]
    customer: User = api_env["customer"]
    customer_id = customer.id
    customer_email = customer.email

    sent_emails: list[dict[str, str]] = []

    async def spy_send_reject(self, *, to_email: str, first_name: str, reason: str) -> bool:
        sent_emails.append({"to_email": to_email, "first_name": first_name, "reason": reason})
        return True

    monkeypatch.setattr(EmailService, "send_identity_verification_rejected_email", spy_send_reject)

    # Complete steps 1-5 into MANUAL_REVIEW
    await client.post("/api/v1/identity-verification/start", headers=headers)
    await client.post("/api/v1/identity-verification/consent", json={"consent_given": True}, headers=headers)
    await _complete_step2_email_otp(client, headers)
    doc_res = await client.post(
        "/api/v1/identity-verification/documents",
        files={
            "front_file": ("front.jpg", build_synthetic_bn_en_nid_front("0123456789"), "image/jpeg"),
            "back_file": ("back.jpg", build_synthetic_bn_en_nid_back(), "image/jpeg"),
        },
        headers=headers,
    )
    assert doc_res.status_code == 200
    draft_id = doc_res.json()["draft_id"]
    await verification_service.wait_for_draft_ocr(draft_id, timeout=20.0)

    await client.put(
        "/api/v1/identity-verification/review-info",
        json={
            "full_name": "MD KARIM HASAN",
            "name_en": "MD KARIM HASAN",
            "name_bn": "করিম হাসান",
            "nid_number": "0123456789",
            "date_of_birth": "05 Mar 1992",
            "father_name": "কামাল হাসান",
            "mother_name": "আমিনা বেগম",
            "address": "ধানমন্ডি, ঢাকা ১২০৫",
            "blood_group": "B+",
            "user_edited_fields": [],
        },
        headers=headers,
    )

    ch = (await client.post("/api/v1/identity-verification/selfie/challenge", headers=headers)).json()
    valid_vid = build_selfie_challenge_video(
        mode="valid", turn_direction=ch["turn_direction"], actions=ch["actions"]
    )
    selfie_res = await client.post(
        "/api/v1/identity-verification/selfie",
        files={"video": ("selfie.mp4", valid_vid, "video/mp4")},
        data={"challenge_nonce": ch["nonce"]},
        headers=headers,
    )
    assert selfie_res.status_code == 200

    verif_id = (
        await client.get("/api/v1/admin/identity-verifications?status=MANUAL_REVIEW", headers=admin_headers)
    ).json()[0]["id"]

    # Reject without reason must be denied (400)
    empty_rej = await client.patch(
        f"/api/v1/admin/identity-verifications/{verif_id}/review",
        json={"action": "REJECT", "notes": "no"},
        headers=admin_headers,
    )
    assert empty_rej.status_code == 400

    # Reject with proper reason
    reject_reason = "NID back address photo was glared and unreadable; please re-verify clearly."
    rej_res = await client.patch(
        f"/api/v1/admin/identity-verifications/{verif_id}/review",
        json={"action": "REJECT", "notes": reject_reason},
        headers=admin_headers,
    )
    assert rej_res.status_code == 200
    assert rej_res.json()["status"] == "FAILED"

    # 1. Verify email sent with exact reason
    assert len(sent_emails) == 1
    assert sent_emails[0]["to_email"] == customer_email
    assert sent_emails[0]["reason"] == reject_reason

    # 2. Verify in-app notification stored for dashboard popup/bell
    notif_rows = (
        await db.execute(select(Notification).where(Notification.user_id == customer_id))
    ).scalars().all()
    assert any(
        n.type == "identity_verification" and reject_reason in n.body
        for n in notif_rows
    )

    # 3. Verify all user submitted personal details, images, and video were wiped from DB & storage
    await db.commit()
    db.expire_all()
    rec = (
        await db.execute(
            select(IdentityVerification).where(IdentityVerification.user_id == customer_id)
        )
    ).scalar_one()
    assert rec.nid_front_image_data is None
    assert rec.nid_back_image_data is None
    assert rec.selfie_frames_data is None
    assert rec.selfie_video_filename is None
    assert rec.selfie_challenge_json is None
    assert rec.extracted_info_json is None
    assert rec.original_extracted_info_json is None
    assert rec.document_number_masked is None
    assert rec.draft_id is None
    assert rec.consent_given is False
    assert rec.consent_at is None
    assert rec.email_verified_for_identity is False
    assert rec.email_verified_at is None
    assert rec.decision_reason == reject_reason

    # 4. Verify customer status triggers Step 1 (consent_given=False) + cannot upload docs until re-consenting & re-verifying email
    st_res = (await client.get("/api/v1/identity-verification/status", headers=headers)).json()
    assert st_res["status"] == "FAILED"
    assert st_res["consent_given"] is False
    assert st_res["email_verified"] is False
    assert st_res["has_nid_front"] is False
    assert st_res["has_nid_back"] is False
    assert st_res["has_selfie_video"] is False
    assert st_res["decision_reason"] == reject_reason
    assert st_res["can_retry"] is True

    must_reconsent = await client.post(
        "/api/v1/identity-verification/documents",
        files={
            "front_file": ("front.jpg", build_synthetic_bn_en_nid_front("0123456789"), "image/jpeg"),
            "back_file": ("back.jpg", build_synthetic_bn_en_nid_back(), "image/jpeg"),
        },
        headers=headers,
    )
    assert must_reconsent.status_code == 400

    # Re-consenting starts fresh clean flow
    reconsent = await client.post(
        "/api/v1/identity-verification/consent",
        json={"consent_given": True},
        headers=headers,
    )
    assert reconsent.status_code == 200
    assert reconsent.json()["consent_given"] is True


@pytest.mark.asyncio
async def test_google_auth_user_must_verify_email_otp_and_manual_identity(api_env, monkeypatch):
    """
    Users created via Google OAuth must still complete Step 1 (Consent) -> Step 2 (Email OTP)
    -> Step 3 (NID Upload) -> Manual Admin Review; they must never get automated identity verification.
    """
    client: AsyncClient = api_env["client"]
    from app.services.email import EmailService

    class _FakeResp:
        def __init__(self, payload: dict):
            self.status_code = 200
            self._payload = payload

        def json(self):
            return self._payload

    class _FakeHttpx:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url: str, params=None, headers=None):
            if "tokeninfo" in url:
                return _FakeResp(
                    {
                        "aud": settings.GOOGLE_CLIENT_ID or "test-client",
                        "email": "new.google.user@gmail.com",
                        "email_verified": "true",
                    }
                )
            return _FakeResp(
                {
                    "sub": "google-uid-999",
                    "email": "new.google.user@gmail.com",
                    "email_verified": True,
                    "given_name": "Google",
                    "family_name": "User",
                }
            )

    monkeypatch.setattr("httpx.AsyncClient", _FakeHttpx)
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "")

    dispatched_otps: list[dict[str, str]] = []

    async def spy_otp(self, *, to_email: str, first_name: str, code: str, expires_minutes: int = 10) -> bool:
        dispatched_otps.append({"to_email": to_email, "code": code})
        return True

    monkeypatch.setattr(EmailService, "send_identity_verification_otp_email", spy_otp)

    # 1. Create account via Google OAuth
    g_res = await client.post(
        "/api/v1/auth/google",
        json={"access_token": "google-token-999", "role": "customer"},
    )
    assert g_res.status_code == 200, g_res.text
    g_data = g_res.json()["data"]
    assert g_data["user"]["identity_verification_status"] == "NOT_STARTED"
    assert g_data["user"]["is_identity_verified"] is False
    g_headers = {"Authorization": f"Bearer {g_data['token']['access_token']}"}

    # 2. Consent alone does NOT unlock Step 3 NID upload — Step 2 Email OTP is mandatory
    await client.post("/api/v1/identity-verification/start", headers=g_headers)
    await client.post(
        "/api/v1/identity-verification/consent",
        json={"consent_given": True},
        headers=g_headers,
    )
    blocked_doc = await client.post(
        "/api/v1/identity-verification/documents",
        files={
            "front_file": ("front.jpg", build_synthetic_bn_en_nid_front("0123456789"), "image/jpeg"),
            "back_file": ("back.jpg", build_synthetic_bn_en_nid_back(), "image/jpeg"),
        },
        headers=g_headers,
    )
    assert blocked_doc.status_code == 400
    assert "Step 2" in blocked_doc.text

    # 3. Wrong OTP fails; valid OTP unlocks Step 3
    send_res = await client.post("/api/v1/identity-verification/email/send-code", headers=g_headers)
    assert send_res.status_code == 200
    assert len(dispatched_otps) == 1
    assert dispatched_otps[0]["to_email"] == "new.google.user@gmail.com"
    real_code = dispatched_otps[0]["code"]

    bad_otp = await client.post(
        "/api/v1/identity-verification/email/verify-code",
        json={"code": "000000" if real_code != "000000" else "111111"},
        headers=g_headers,
    )
    assert bad_otp.status_code == 400

    ok_otp = await client.post(
        "/api/v1/identity-verification/email/verify-code",
        json={"code": real_code},
        headers=g_headers,
    )
    assert ok_otp.status_code == 200
    assert ok_otp.json()["email_verified"] is True

    st = (await client.get("/api/v1/identity-verification/status", headers=g_headers)).json()
    assert st["email_verified"] is True
    assert st["status"] == "PENDING"
    assert st["status"] != "VERIFIED"

    ok_doc = await client.post(
        "/api/v1/identity-verification/documents",
        files={
            "front_file": ("front.jpg", build_synthetic_bn_en_nid_front("0123456789"), "image/jpeg"),
            "back_file": ("back.jpg", build_synthetic_bn_en_nid_back(), "image/jpeg"),
        },
        headers=g_headers,
    )
    assert ok_doc.status_code == 200
    await verification_service.wait_for_draft_ocr(ok_doc.json()["draft_id"], timeout=20.0)


@pytest.mark.asyncio
async def test_email_webhook_bridge_delivers_in_production_and_fails_safely(api_env, monkeypatch):
    """
    Verify HTTPS Email Webhook (e.g. Google Apps Script for Render Free Tier) delivers OTP
    without exposing `dev_code` in production, and surfaces 502 if delivery fails.
    """
    client: AsyncClient = api_env["client"]
    headers = api_env["headers"]

    monkeypatch.setattr(settings, "APP_ENV", "production")
    monkeypatch.setattr(settings, "EMAIL_WEBHOOK_URL", "https://script.google.com/macros/s/test/exec")
    monkeypatch.setattr(settings, "EMAIL_WEBHOOK_SECRET", "top-secret-bridge")

    captured: list[dict] = []

    class _WebhookResp:
        def __init__(self, status_code: int, body: dict, url: str = "https://script.googleusercontent.com/echo"):
            self.status_code = status_code
            self._body = body
            self.url = url

        def json(self):
            return self._body

    webhook_ok = True

    class _FakeHttpx:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url: str, json=None):
            captured.append({"url": url, "json": json})
            if not webhook_ok:
                return _WebhookResp(200, {"ok": False, "error": "Unauthorized"})
            return _WebhookResp(200, {"ok": True})

    monkeypatch.setattr("httpx.AsyncClient", _FakeHttpx)

    await client.post("/api/v1/identity-verification/start", headers=headers)
    await client.post(
        "/api/v1/identity-verification/consent",
        json={"consent_given": True},
        headers=headers,
    )

    res = await client.post("/api/v1/identity-verification/email/send-code", headers=headers)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["sent"] is True
    assert "dev_code" not in body
    assert len(captured) == 1
    assert captured[0]["url"] == "https://script.google.com/macros/s/test/exec"
    assert captured[0]["json"]["secret"] == "top-secret-bridge"
    assert captured[0]["json"]["to_email"] == "renter@example.test"

    webhook_ok = False
    fail_res = await client.post("/api/v1/identity-verification/email/send-code", headers=headers)
    assert fail_res.status_code == 502
