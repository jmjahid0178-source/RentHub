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


def build_face_frames(count: int = 5) -> list[bytes]:
    if FACE_A_PATH.exists():
        base = Image.open(FACE_A_PATH).convert("RGB").resize((420, 420))
    else:
        base = Image.new("RGB", (420, 420), (210, 200, 195))
    frames: list[bytes] = []
    for idx in range(count):
        shifted = Image.new("RGB", (420, 420), (225, 225, 230))
        shifted.paste(base.crop((0, 0, 400, 400)), ((idx * 3) % 20, (idx * 2) % 20))
        buf = io.BytesIO()
        shifted.save(buf, format="JPEG", quality=85)
        frames.append(buf.getvalue())
    return frames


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

    # Step 2: Upload returns draft_id immediately (< 5s) without waiting on OCR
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

    # Step 4: Guided multi-pose face capture -> MANUAL_REVIEW + required confirmation message
    face_frames = build_face_frames(5)
    labels = ["LOOK_STRAIGHT", "TURN_LEFT", "TURN_RIGHT", "BLINK_EYES", "SMILE"]
    selfie_res = await client.post(
        "/api/v1/identity-verification/selfie",
        files=[("frames", (f"face_{i}.jpg", b, "image/jpeg")) for i, b in enumerate(face_frames)],
        data={"labels": json.dumps(labels)},
        headers=headers,
    )
    assert selfie_res.status_code == 200, selfie_res.text
    selfie_data = selfie_res.json()
    assert selfie_data["status"] == "MANUAL_REVIEW"
    assert selfie_data["frames_saved"] == 5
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

    # Admin inspects original OCR info + user corrections + images + face frames
    list_res = await client.get("/api/v1/admin/identity-verifications?status=MANUAL_REVIEW", headers=admin_headers)
    assert list_res.status_code == 200
    verif_id = list_res.json()[0]["id"]

    detail_res = await client.get(f"/api/v1/admin/identity-verifications/{verif_id}", headers=admin_headers)
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["original_extracted_info"]["nid_number"] == "0123456789"
    assert "Corrected Apt 4B" in detail["extracted_info"]["address"]
    assert "Corrected Apt 4B" not in detail["original_extracted_info"]["address"]
    assert len(detail["face_capture_frames"]) == 5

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
