"""
RentHub — Manual Admin Identity Verification Regression Tests

Tests the full 6-step flow:
1. Consent
2. Bangladesh NID Front & Back upload (JPEG & iPhone HEIC) + OCR field extraction
3. Customer recheck & confirmation of extracted NID details (`PUT /review-info`)
4. Guided multi-expression face capture sequence (`POST /selfie`) -> `MANUAL_REVIEW`
5. Admin dashboard list + detail retrieval (NID images, info, and face frames) + booking gate
6. Admin APPROVE unlocks booking; REJECT/REQUEST_RETRY blocks booking; non-admin denied
"""

from __future__ import annotations

import io
import json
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
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.auth.jwt import create_access_token
from app.auth.password import hash_password
from app.core.config import settings
from app.database.base import Base
from app.database.redis import get_redis
from app.database.session import get_db
from app.main import create_application
from app.models.category import Category
from app.models.product import Product
from app.models.user import Role, User

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
FACE_A_PATH = FIXTURES_DIR / "synthetic_face_a.jpg"
FONT_EN = "/System/Library/Fonts/Supplemental/Arial.ttf"
FONT_EN_BOLD = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"


def _load_font(path: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()


def build_synthetic_nid_front() -> bytes:
    w, h = 856, 540
    img = Image.new("RGB", (w, h), (236, 241, 245))
    draw = ImageDraw.Draw(img)
    f_hdr = _load_font(FONT_EN_BOLD, 24)
    f_lbl = _load_font(FONT_EN, 20)
    f_val = _load_font(FONT_EN_BOLD, 24)

    draw.text((130, 14), "People's Republic of Bangladesh", fill=(20, 40, 80), font=f_hdr)
    draw.text((225, 48), "NATIONAL ID CARD", fill=(165, 25, 35), font=f_hdr)

    portrait = Image.open(FACE_A_PATH).convert("RGB").resize((210, 210))
    img.paste(portrait, (46, 145))

    draw.text((285, 125), "Name", fill=(85, 95, 110), font=f_lbl)
    draw.text((285, 152), "TEST SPECIMEN USER", fill=(15, 20, 30), font=f_val)
    draw.text((285, 210), "Date of Birth", fill=(85, 95, 110), font=f_lbl)
    draw.text((285, 237), "15 Jan 1995", fill=(180, 30, 30), font=f_val)
    draw.text((285, 295), "NID No", fill=(85, 95, 110), font=f_lbl)
    draw.text((285, 322), "1234567890", fill=(15, 20, 30), font=f_val)

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def build_synthetic_nid_back() -> bytes:
    w, h = 856, 540
    img = Image.new("RGB", (w, h), (240, 244, 248))
    draw = ImageDraw.Draw(img)
    f_lbl = _load_font(FONT_EN_BOLD, 22)
    f_val = _load_font(FONT_EN, 22)

    draw.text((50, 70), "Address: House 12, Dhanmondi, Dhaka 1205", fill=(20, 25, 35), font=f_val)
    draw.text((50, 150), "Blood Group: O+", fill=(165, 25, 35), font=f_lbl)

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


@pytest_asyncio.fixture(scope="function")
async def iso_db_session():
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
    async with factory() as session:
        yield session

    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def api_env(iso_db_session: AsyncSession, tmp_path: Path, monkeypatch):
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
            "customer": customer,
            "product": product,
            "uploads_dir": uploads_dir,
            "headers": {"Authorization": f"Bearer {customer_token}"},
            "admin_headers": {"Authorization": f"Bearer {admin_token}"},
        }

    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_manual_verification_full_pipeline_and_admin_approval(api_env):
    client: AsyncClient = api_env["client"]
    headers = api_env["headers"]
    admin_headers = api_env["admin_headers"]
    product: Product = api_env["product"]
    uploads_dir: Path = api_env["uploads_dir"]

    # Step 1: Cannot upload before consent
    front_bytes = build_synthetic_nid_front()
    back_bytes = build_synthetic_nid_back()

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

    # Step 2: Upload NID Front (HEIC) & NID Back (JPEG), check extracted fields
    with Image.open(io.BytesIO(front_bytes)) as pil_img:
        heif_file = heif_from_pillow(pil_img)
        heic_buf = io.BytesIO()
        heif_file.save(heic_buf, quality=88)
        front_heic_bytes = heic_buf.getvalue()

    doc_res = await client.post(
        "/api/v1/identity-verification/documents",
        files={
            "front_file": ("nid_front.heic", front_heic_bytes, "application/octet-stream"),
            "back_file": ("nid_back.jpg", back_bytes, "image/jpeg"),
        },
        headers=headers,
    )
    assert doc_res.status_code == 200
    doc_data = doc_res.json()
    assert doc_data["status"] == "DOCUMENTS_UPLOADED"
    info = doc_data["extracted_info"]
    assert info["nid_number"] == "1234567890"
    assert "TEST SPECIMEN" in info["full_name"]
    assert "1995" in info["date_of_birth"]
    assert "Dhanmondi" in info["address"]
    assert info["blood_group"] == "O+"

    # Nothing stored in public uploads directory
    assert list(uploads_dir.rglob("*")) == []

    # Step 4 cannot run before Step 3 info confirmation
    premature_selfie = await client.post(
        "/api/v1/identity-verification/selfie",
        files=[("frames", ("f0.jpg", FACE_A_PATH.read_bytes(), "image/jpeg"))] * 3,
        data={"labels": json.dumps(["Look Straight", "Turn Right", "Smile"])},
        headers=headers,
    )
    assert premature_selfie.status_code == 400

    # Step 3: User rechecks & confirms details
    confirm_res = await client.put(
        "/api/v1/identity-verification/review-info",
        json={
            "full_name": "TEST SPECIMEN USER",
            "nid_number": "1234567890",
            "date_of_birth": "15 Jan 1995",
            "father_name": "SAMPLE FATHER",
            "mother_name": "SAMPLE MOTHER",
            "address": "House 12, Dhanmondi, Dhaka 1205",
            "blood_group": "O+",
        },
        headers=headers,
    )
    assert confirm_res.status_code == 200
    assert confirm_res.json()["extracted_info"]["user_confirmed"] is True

    # Step 4: Guided 5-pose camera capture
    labels = ["Look Straight", "Turn Right", "Turn Left", "Blink Eyes", "Smile"]
    face_bytes = FACE_A_PATH.read_bytes()
    selfie_res = await client.post(
        "/api/v1/identity-verification/selfie",
        files=[("frames", (f"p{i}.jpg", face_bytes, "image/jpeg")) for i in range(5)],
        data={"labels": json.dumps(labels)},
        headers=headers,
    )
    assert selfie_res.status_code == 200
    selfie_data = selfie_res.json()
    assert selfie_data["status"] == "MANUAL_REVIEW"
    assert selfie_data["frames_saved"] == 5

    # Step 6 status reflects MANUAL_REVIEW, booking gate stays closed until admin approves
    status_res = (await client.get("/api/v1/identity-verification/status", headers=headers)).json()
    assert status_res["status"] == "MANUAL_REVIEW"
    assert status_res["has_nid_front"] is True
    assert status_res["has_nid_back"] is True
    assert status_res["face_frames_count"] == 5

    blocked_booking = await client.post(
        "/api/v1/bookings",
        json={
            "product_id": str(product.id),
            "start_date": (date.today() + timedelta(days=2)).isoformat(),
            "end_date": (date.today() + timedelta(days=4)).isoformat(),
        },
        headers=headers,
    )
    assert blocked_booking.status_code == 403

    # Non-admin user cannot access admin verification dashboard API
    forbidden = await client.get("/api/v1/admin/identity-verifications", headers=headers)
    assert forbidden.status_code == 403

    # Step 5: Admin sees submission, all confirmed details, NID images, and all 5 face frames
    admin_list = (
        await client.get(
            "/api/v1/admin/identity-verifications",
            params={"status": "MANUAL_REVIEW"},
            headers=admin_headers,
        )
    ).json()
    assert len(admin_list) == 1
    vid = admin_list[0]["id"]
    assert admin_list[0]["nid_full_name"] == "TEST SPECIMEN USER"
    assert admin_list[0]["face_frames_count"] == 5

    detail = (
        await client.get(f"/api/v1/admin/identity-verifications/{vid}", headers=admin_headers)
    ).json()
    assert detail["extracted_info"]["father_name"] == "SAMPLE FATHER"
    assert detail["nid_front_image"].startswith("data:image/jpeg;base64,")
    assert detail["nid_back_image"].startswith("data:image/jpeg;base64,")
    assert len(detail["face_capture_frames"]) == 5
    assert [f["label"] for f in detail["face_capture_frames"]] == labels

    # Admin REJECT keeps booking blocked
    rej_res = await client.patch(
        f"/api/v1/admin/identity-verifications/{vid}/review",
        json={"action": "REJECT", "notes": "Glare on card"},
        headers=admin_headers,
    )
    assert rej_res.status_code == 200
    assert rej_res.json()["status"] == "FAILED"

    still_blocked = await client.post(
        "/api/v1/bookings",
        json={
            "product_id": str(product.id),
            "start_date": (date.today() + timedelta(days=2)).isoformat(),
            "end_date": (date.today() + timedelta(days=4)).isoformat(),
        },
        headers=headers,
    )
    assert still_blocked.status_code == 403

    # Admin APPROVE unlocks booking immediately
    app_res = await client.patch(
        f"/api/v1/admin/identity-verifications/{vid}/review",
        json={"action": "APPROVE", "notes": "Verified cleanly"},
        headers=admin_headers,
    )
    assert app_res.status_code == 200
    assert app_res.json()["status"] == "VERIFIED"

    unlocked_booking = await client.post(
        "/api/v1/bookings",
        json={
            "product_id": str(product.id),
            "start_date": (date.today() + timedelta(days=3)).isoformat(),
            "end_date": (date.today() + timedelta(days=5)).isoformat(),
        },
        headers=headers,
    )
    assert unlocked_booking.status_code in (200, 201)


@pytest.mark.asyncio
async def test_sideways_rotated_nid_still_extracts_fields(api_env):
    from app.services.identity_verification.nid_extractor import get_nid_extraction_service

    front_bytes = build_synthetic_nid_front()
    back_bytes = build_synthetic_nid_back()
    arr = np.frombuffer(front_bytes, dtype=np.uint8)
    rotated = cv2.rotate(cv2.imdecode(arr, cv2.IMREAD_COLOR), cv2.ROTATE_90_CLOCKWISE)
    ok, rot_buf = cv2.imencode(".jpg", rotated)
    assert ok

    bundle = await get_nid_extraction_service().process_nid_pair(rot_buf.tobytes(), back_bytes)
    assert bundle.extracted_info["nid_number"] == "1234567890"
    assert "TEST SPECIMEN" in bundle.extracted_info["full_name"]
    assert bundle.extracted_info["ocr_status"] in ("ok", "partial")
