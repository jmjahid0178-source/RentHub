"""
RentHub — Self-Hosted Bangladesh NID & Face Verification Regression Tests

All fixtures are synthetic / AI-generated non-human specimens (no real IDs in Git).
Runs completely offline with real Tesseract (eng+ben), OpenCV YuNet, and OpenCV SFace.
"""

from __future__ import annotations

import io
import socket
import uuid
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import AsyncMock

import cv2
import numpy as np
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.auth.jwt import create_access_token
from app.auth.password import hash_password
from app.core.config import settings
from app.database.base import Base
from app.database.redis import get_redis
from app.database.session import get_db
from app.main import create_application
from app.models.category import Category
from app.models.identity_verification import IdentityVerification, VerificationStatus
from app.models.product import Product
from app.models.user import Role, User
from app.services.identity_verification.face_detection import reset_face_detection_provider
from app.services.identity_verification.face_recognition_service import (
    reset_face_recognition_provider,
)
from app.services.identity_verification.liveness import ChallengeType, reset_liveness_service
from app.services.identity_verification.private_storage import PrivateStorageService
from scripts.migrate_private_identity_files import migrate_legacy_identity_files

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
FACE_A_PATH = FIXTURES_DIR / "synthetic_face_a.jpg"
FACE_B_PATH = FIXTURES_DIR / "synthetic_face_b.jpg"

FONT_EN = "/System/Library/Fonts/Supplemental/Arial.ttf"
FONT_EN_BOLD = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"
FONT_BN = "/System/Library/Fonts/Supplemental/Bangla MN.ttc"


def _load_font(path: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()


def build_synthetic_smart_nid(
    portrait_path: Path,
    *,
    nid_number: str = "1234567890",
    place_portrait_left: bool = True,
    include_portrait: bool = True,
) -> bytes:
    """Render a synthetic Bangladesh Smart NID front-side specimen."""
    w, h = 856, 540
    img = Image.new("RGB", (w, h), (236, 241, 245))
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, w, 92], fill=(244, 248, 252))

    f_hdr = _load_font(FONT_EN_BOLD, 24)
    f_lbl = _load_font(FONT_EN, 20)
    f_val = _load_font(FONT_EN_BOLD, 24)

    draw.text((130, 14), "People's Republic of Bangladesh", fill=(20, 40, 80), font=f_hdr)
    draw.text((225, 48), "NATIONAL ID CARD", fill=(165, 25, 35), font=f_hdr)

    if include_portrait:
        portrait = Image.open(portrait_path).convert("RGB").resize((210, 210))
        px = 46 if place_portrait_left else 600
        img.paste(portrait, (px, 145))

    tx = 285 if place_portrait_left else 48
    draw.text((tx, 125), "Name", fill=(85, 95, 110), font=f_lbl)
    draw.text((tx, 152), "TEST SPECIMEN USER", fill=(15, 20, 30), font=f_val)
    draw.text((tx, 210), "Date of Birth", fill=(85, 95, 110), font=f_lbl)
    draw.text((tx, 237), "15 Jan 1995", fill=(180, 30, 30), font=f_val)
    draw.text((tx, 295), "NID No", fill=(85, 95, 110), font=f_lbl)
    draw.text((tx, 322), nid_number, fill=(15, 20, 30), font=f_val)

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def build_synthetic_classic_nid(portrait_path: Path, nid_number: str = "1995123456789") -> bytes:
    """Render a synthetic Bangladesh Classic Laminated NID front-side specimen."""
    w, h = 856, 540
    img = Image.new("RGB", (w, h), (235, 243, 238))
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, w, 98], fill=(224, 238, 228))

    f_bn = _load_font(FONT_BN, 24)
    f_hdr = _load_font(FONT_EN_BOLD, 22)
    f_lbl = _load_font(FONT_EN, 19)
    f_val = _load_font(FONT_EN_BOLD, 22)

    draw.text((135, 12), "গণপ্রজাতন্ত্রী বাংলাদেশ সরকার", fill=(15, 90, 45), font=f_bn)
    draw.text((220, 46), "National ID Card", fill=(175, 30, 30), font=f_hdr)

    portrait = Image.open(portrait_path).convert("RGB").resize((210, 210))
    img.paste(portrait, (44, 145))

    draw.text((275, 128), "Name: SPECIMEN DEMO", fill=(15, 20, 30), font=f_val)
    draw.text((275, 180), "Father: SAMPLE FATHER", fill=(30, 35, 45), font=f_lbl)
    draw.text((275, 225), "Mother: SAMPLE MOTHER", fill=(30, 35, 45), font=f_lbl)
    draw.text((275, 275), "Date of Birth: 15/01/1995", fill=(170, 25, 25), font=f_val)
    draw.text((275, 328), f"ID NO: {nid_number}", fill=(15, 20, 30), font=f_val)

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def build_campus_buddy_screenshot() -> bytes:
    """Render a non-NID web app screenshot modeled on Campus Buddy."""
    w, h = 1024, 553
    img = Image.new("RGB", (w, h), (190, 224, 248))
    draw = ImageDraw.Draw(img)
    f_title = _load_font(FONT_EN_BOLD, 38)
    f_body = _load_font(FONT_EN, 18)

    draw.rectangle([0, 0, w, 52], fill=(255, 255, 255))
    draw.text((24, 15), "Campus Buddy", fill=(20, 35, 60), font=f_body)
    draw.rounded_rectangle([180, 140, 520, 400], radius=16, fill=(232, 244, 255))
    draw.text((210, 190), "Welcome to", fill=(25, 35, 55), font=f_title)
    draw.text((210, 236), "Campus Buddy", fill=(80, 140, 245), font=f_title)
    draw.text((210, 295), "Your AI-based companion for", fill=(60, 75, 95), font=f_body)
    draw.text((210, 320), "daily university life.", fill=(60, 75, 95), font=f_body)

    # Stylized mascot graphic (not a human face)
    draw.ellipse([600, 160, 760, 320], fill=(80, 160, 255))
    draw.rectangle([635, 210, 725, 255], fill=(15, 20, 35))
    draw.ellipse([650, 220, 675, 245], fill=(255, 255, 255))
    draw.ellipse([685, 220, 710, 245], fill=(255, 255, 255))

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def build_motion_frames(portrait_path: Path, challenge_type: str) -> list[bytes]:
    """
    Generate a 4-frame sequence from a frontal portrait containing controlled
    smooth local landmark shifts or blink contrast variation so ALL server
    challenge types execute realistically while keeping frame 0 unaltered for SFace.
    """
    from app.services.identity_verification.face_detection import get_face_detection_service

    bgr0 = cv2.imread(str(portrait_path))
    assert bgr0 is not None
    bgr0 = cv2.resize(bgr0, (360, 360))
    det = get_face_detection_service().detect_bgr_sync(bgr0, min_face_pixels=56)
    assert det.passed and det.face_locations
    re_pt, le_pt, nt_pt, _, _ = det.face_locations[0].landmarks_5pt
    cx, cy = nt_pt
    iod = max(12.0, float(np.hypot(le_pt[0] - re_pt[0], le_pt[1] - re_pt[1])))
    h, w = bgr0.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)

    def encode(mat: np.ndarray) -> bytes:
        ok, enc = cv2.imencode(".jpg", mat, [cv2.IMWRITE_JPEG_QUALITY, 92])
        assert ok
        return enc.tobytes()

    frames: list[bytes] = [encode(bgr0)]

    if challenge_type in (ChallengeType.TURN_LEFT.value, ChallengeType.TURN_RIGHT.value):
        sigma_x, sigma_y = iod * 0.65, iod * 0.70
        bump = np.exp(-(((xx - cx) ** 2) / (2 * sigma_x**2) + ((yy - cy) ** 2) / (2 * sigma_y**2)))
        sign = -1.0 if challenge_type == ChallengeType.TURN_LEFT.value else 1.0
        for mag in (0.28, 0.45, 0.14):
            map_x = (xx - sign * (mag * iod) * bump).astype(np.float32)
            warped = cv2.remap(bgr0, map_x, yy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            frames.append(encode(warped))
    elif challenge_type == ChallengeType.LOOK_UP.value:
        sigma_x, sigma_y = iod * 0.45, iod * 0.40
        bump = np.exp(-(((xx - cx) ** 2) / (2 * sigma_x**2) + ((yy - cy) ** 2) / (2 * sigma_y**2)))
        for mag in (0.14, 0.26, 0.08):
            map_y = (yy + (mag * iod) * bump).astype(np.float32)
            warped = cv2.remap(bgr0, xx, map_y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            frames.append(encode(warped))
    else:
        rx, ry = int(re_pt[0]), int(re_pt[1])
        lx, ly = int(le_pt[0]), int(le_pt[1])
        forehead_color = bgr0[max(0, min(ry, ly) - int(iod * 0.35)), int((rx + lx) / 2)].tolist()
        half_w = max(8, int(iod * 0.22))
        half_h = max(4, int(iod * 0.13))
        frames.append(encode(np.clip(bgr0.astype(np.int16) + 8, 0, 255).astype(np.uint8)))
        f2 = bgr0.copy()
        for ex, ey in ((rx, ry), (lx, ly)):
            cv2.rectangle(f2, (ex - half_w, ey - half_h), (ex + half_w, ey + half_h), forehead_color, -1)
        frames.append(encode(f2))
        frames.append(encode(np.clip(bgr0.astype(np.int16) - 6, 0, 255).astype(np.uint8)))

    return frames


@pytest_asyncio.fixture(scope="function")
async def iso_db_session():
    """Isolated in-memory SQLite database containing verification + booking tables."""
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
    """Configured test client with isolated private storage outside uploads."""
    private_dir = tmp_path / "private_identity_test"
    uploads_dir = tmp_path / "public_uploads_test"
    uploads_dir.mkdir(parents=True, exist_ok=True)
    private_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(settings, "IDENTITY_PRIVATE_STORAGE_PATH", str(private_dir))
    monkeypatch.setattr(settings, "LOCAL_STORAGE_PATH", str(uploads_dir))
    monkeypatch.setattr(settings, "IDENTITY_AUTO_APPROVAL_ENABLED", False)
    monkeypatch.setattr(settings, "IDENTITY_VERIFICATION_REQUIRED", True)
    monkeypatch.setattr(settings, "IDENTITY_MODELS_DIR", "")
    monkeypatch.setattr(settings, "IDENTITY_TESSDATA_DIR", "")

    reset_face_detection_provider()
    reset_face_recognition_provider()
    reset_liveness_service()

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
            "customer": customer,
            "admin": admin,
            "product": product,
            "private_dir": private_dir,
            "uploads_dir": uploads_dir,
            "headers": {"Authorization": f"Bearer {customer_token}"},
            "admin_headers": {"Authorization": f"Bearer {admin_token}"},
        }

    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_campus_buddy_rejected_before_camera_and_no_evidence_persisted(api_env):
    client: AsyncClient = api_env["client"]
    headers = api_env["headers"]
    private_dir: Path = api_env["private_dir"]

    await client.post("/api/v1/identity-verification/start", headers=headers)
    await client.post(
        "/api/v1/identity-verification/consent",
        json={"consent_given": True},
        headers=headers,
    )

    cb_bytes = build_campus_buddy_screenshot()
    resp = await client.post(
        "/api/v1/identity-verification/document",
        files={"file": ("campus_buddy.jpg", cb_bytes, "image/jpeg")},
        data={"document_type": "NID"},
        headers=headers,
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "DOCUMENT_REJECTED"
    assert body["passed"] is False
    assert body["face_detected"] is False
    assert body["session_id"] is None

    # Privacy header + cache-control checks
    assert "no-store" in resp.headers.get("cache-control", "")
    assert "noindex" in resp.headers.get("x-robots-tag", "")

    # No evidence saved inside private storage or uploads
    assert list(private_dir.rglob("*")) == []

    # Camera challenge MUST stay locked until valid NID screening passes
    challenge_resp = await client.get("/api/v1/identity-verification/challenge", headers=headers)
    assert challenge_resp.status_code == 400


@pytest.mark.asyncio
async def test_document_rejects_missing_face_and_wrong_side_portrait(api_env):
    client: AsyncClient = api_env["client"]
    headers = api_env["headers"]

    await client.post("/api/v1/identity-verification/start", headers=headers)
    await client.post(
        "/api/v1/identity-verification/consent",
        json={"consent_given": True},
        headers=headers,
    )

    no_face_nid = build_synthetic_smart_nid(FACE_A_PATH, include_portrait=False)
    res_no_face = await client.post(
        "/api/v1/identity-verification/document",
        files={"file": ("no_face.jpg", no_face_nid, "image/jpeg")},
        data={"document_type": "NID"},
        headers=headers,
    )
    assert res_no_face.json()["status"] == "DOCUMENT_REJECTED"

    right_side_nid = build_synthetic_smart_nid(FACE_A_PATH, place_portrait_left=False)
    res_right = await client.post(
        "/api/v1/identity-verification/document",
        files={"file": ("wrong_side.jpg", right_side_nid, "image/jpeg")},
        data={"document_type": "NID"},
        headers=headers,
    )
    assert res_right.json()["status"] == "DOCUMENT_REJECTED"


@pytest.mark.asyncio
async def test_face_mismatch_fails_and_blocks_booking_gate(api_env):
    client: AsyncClient = api_env["client"]
    headers = api_env["headers"]
    product: Product = api_env["product"]
    private_dir: Path = api_env["private_dir"]

    await client.post("/api/v1/identity-verification/start", headers=headers)
    await client.post(
        "/api/v1/identity-verification/consent",
        json={"consent_given": True},
        headers=headers,
    )

    smart_nid_a = build_synthetic_smart_nid(FACE_A_PATH)
    doc_resp = await client.post(
        "/api/v1/identity-verification/document",
        files={"file": ("nid_a.jpg", smart_nid_a, "image/jpeg")},
        data={"document_type": "NID"},
        headers=headers,
    )
    doc_data = doc_resp.json()
    assert doc_data["status"] == "DOCUMENT_ACCEPTED"
    assert doc_data["card_format"] == "BD_NID_SMART_CARD_FRONT"
    session_id = doc_data["session_id"]

    ch_resp = await client.get(
        "/api/v1/identity-verification/challenge",
        params={"session_id": session_id},
        headers=headers,
    )
    assert ch_resp.status_code == 200
    ch = ch_resp.json()

    # Submit Face B (different synthetic person) performing the requested movement
    frames_b = build_motion_frames(FACE_B_PATH, ch["challenge_type"])
    selfie_resp = await client.post(
        "/api/v1/identity-verification/selfie",
        files=[("frames", (f"f{i}.jpg", fb, "image/jpeg")) for i, fb in enumerate(frames_b)],
        data={
            "session_id": session_id,
            "challenge_type": ch["challenge_type"],
            "challenge_nonce": ch["challenge_nonce"],
        },
        headers=headers,
    )
    assert selfie_resp.status_code == 200
    assert selfie_resp.json()["status"] == "SELFIE_ACCEPTED"

    complete_resp = await client.post(
        "/api/v1/identity-verification/complete",
        json={"session_id": session_id},
        headers=headers,
    )
    assert complete_resp.status_code == 200
    comp = complete_resp.json()
    assert comp["status"] == "FAILED"
    assert comp["id_photo_matched"] is False
    assert comp["verification_outcome"] == "FACE_MISMATCH"
    assert comp["face_match_score"] < settings.IDENTITY_SFACE_COSINE_THRESHOLD

    # Transient private evidence must be wiped immediately after completion/failure
    assert list(private_dir.rglob("*")) == []

    # Booking gate MUST reject unverified customer with 403
    booking_resp = await client.post(
        "/api/v1/bookings",
        json={
            "product_id": str(product.id),
            "start_date": (date.today() + timedelta(days=2)).isoformat(),
            "end_date": (date.today() + timedelta(days=4)).isoformat(),
        },
        headers=headers,
    )
    assert booking_resp.status_code == 403


@pytest.mark.asyncio
async def test_inconclusive_liveness_static_frames_offers_retry_without_booking_access(api_env):
    client: AsyncClient = api_env["client"]
    headers = api_env["headers"]
    product: Product = api_env["product"]
    private_dir: Path = api_env["private_dir"]

    await client.post("/api/v1/identity-verification/start", headers=headers)
    await client.post(
        "/api/v1/identity-verification/consent",
        json={"consent_given": True},
        headers=headers,
    )

    classic_nid_a = build_synthetic_classic_nid(FACE_A_PATH)
    doc_data = (
        await client.post(
            "/api/v1/identity-verification/document",
            files={"file": ("classic_nid.jpg", classic_nid_a, "image/jpeg")},
            data={"document_type": "NID"},
            headers=headers,
        )
    ).json()
    assert doc_data["status"] == "DOCUMENT_ACCEPTED"
    assert doc_data["card_format"] == "BD_NID_CLASSIC_FRONT"
    session_id = doc_data["session_id"]

    ch = (
        await client.get(
            "/api/v1/identity-verification/challenge",
            params={"session_id": session_id},
            headers=headers,
        )
    ).json()

    # Replay 4 identical static frames (zero live motion)
    static_frame = FACE_A_PATH.read_bytes()
    selfie_resp = await client.post(
        "/api/v1/identity-verification/selfie",
        files=[("frames", (f"s{i}.jpg", static_frame, "image/jpeg")) for i in range(4)],
        data={
            "session_id": session_id,
            "challenge_type": ch["challenge_type"],
            "challenge_nonce": ch["challenge_nonce"],
        },
        headers=headers,
    )
    assert selfie_resp.status_code == 200
    selfie_data = selfie_resp.json()
    assert selfie_data["status"] == "INCONCLUSIVE"
    assert selfie_data["passed"] is False
    assert selfie_data["can_retry"] is True
    assert selfie_data["id_photo_matched"] is False

    # Transient evidence cleaned on inconclusive failure
    assert list(private_dir.rglob("*")) == []

    # Replaying the consumed nonce cannot verify
    replay_resp = await client.post(
        "/api/v1/identity-verification/selfie",
        files=[("frames", (f"s{i}.jpg", static_frame, "image/jpeg")) for i in range(4)],
        data={
            "session_id": session_id,
            "challenge_type": ch["challenge_type"],
            "challenge_nonce": ch["challenge_nonce"],
        },
        headers=headers,
    )
    assert replay_resp.status_code == 400

    # Booking gate still blocks with 403
    booking_resp = await client.post(
        "/api/v1/bookings",
        json={
            "product_id": str(product.id),
            "start_date": (date.today() + timedelta(days=2)).isoformat(),
            "end_date": (date.today() + timedelta(days=4)).isoformat(),
        },
        headers=headers,
    )
    assert booking_resp.status_code == 403


@pytest.mark.asyncio
async def test_missing_models_returns_503_unavailable(api_env, tmp_path: Path, monkeypatch):
    client: AsyncClient = api_env["client"]
    headers = api_env["headers"]

    await client.post("/api/v1/identity-verification/start", headers=headers)
    await client.post(
        "/api/v1/identity-verification/consent",
        json={"consent_given": True},
        headers=headers,
    )

    empty_models = tmp_path / "empty_models"
    empty_models.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "IDENTITY_MODELS_DIR", str(empty_models))
    reset_face_detection_provider()
    reset_face_recognition_provider()
    reset_liveness_service()

    smart_nid_a = build_synthetic_smart_nid(FACE_A_PATH)
    resp = await client.post(
        "/api/v1/identity-verification/document",
        files={"file": ("nid_a.jpg", smart_nid_a, "image/jpeg")},
        data={"document_type": "NID"},
        headers=headers,
    )
    assert resp.status_code == 503
    payload = resp.json()
    msg = payload.get("message") or payload.get("error", {}).get("message")
    assert msg == "Verification temporarily unavailable."


@pytest.mark.asyncio
async def test_full_match_offline_auto_approval_off_and_on_and_legacy_distinction(api_env, monkeypatch):
    client: AsyncClient = api_env["client"]
    headers = api_env["headers"]
    admin_headers = api_env["admin_headers"]
    db: AsyncSession = api_env["db"]
    customer: User = api_env["customer"]
    product: Product = api_env["product"]
    private_dir: Path = api_env["private_dir"]

    # Block any non-loopback / AF_INET outbound network calls during verification flow
    orig_connect = socket.socket.connect

    def blocked_connect(self, address):
        raise RuntimeError(f"Outbound network blocked during offline verification test: {address}")

    monkeypatch.setattr(socket.socket, "connect", blocked_connect)

    try:
        # 1. Default behavior: IDENTITY_AUTO_APPROVAL_ENABLED = False
        await client.post("/api/v1/identity-verification/start", headers=headers)
        await client.post(
            "/api/v1/identity-verification/consent",
            json={"consent_given": True},
            headers=headers,
        )

        smart_nid_a = build_synthetic_smart_nid(FACE_A_PATH)
        doc_data = (
            await client.post(
                "/api/v1/identity-verification/document",
                files={"file": ("nid_a.jpg", smart_nid_a, "image/jpeg")},
                data={"document_type": "NID"},
                headers=headers,
            )
        ).json()
        assert doc_data["status"] == "DOCUMENT_ACCEPTED"
        session_id = doc_data["session_id"]

        ch = (
            await client.get(
                "/api/v1/identity-verification/challenge",
                params={"session_id": session_id},
                headers=headers,
            )
        ).json()
        frames_a = build_motion_frames(FACE_A_PATH, ch["challenge_type"])

        selfie_data = (
            await client.post(
                "/api/v1/identity-verification/selfie",
                files=[("frames", (f"a{i}.jpg", fa, "image/jpeg")) for i, fa in enumerate(frames_a)],
                data={
                    "session_id": session_id,
                    "challenge_type": ch["challenge_type"],
                    "challenge_nonce": ch["challenge_nonce"],
                },
                headers=headers,
            )
        ).json()
        assert selfie_data["status"] == "SELFIE_ACCEPTED"

        comp_off = (
            await client.post(
                "/api/v1/identity-verification/complete",
                json={"session_id": session_id},
                headers=headers,
            )
        ).json()
        assert comp_off["id_photo_matched"] is True
        assert comp_off["verification_outcome"] == "ID_PHOTO_MATCHED"
        assert comp_off["verification_version"] == "v2_self_hosted"
        assert comp_off["auto_approval_enabled"] is False
        assert comp_off["status"] == "INCONCLUSIVE"
        assert list(private_dir.rglob("*")) == []

        # Booking gate stays closed while auto-approval is disabled
        blocked_booking = await client.post(
            "/api/v1/bookings",
            json={
                "product_id": str(product.id),
                "start_date": (date.today() + timedelta(days=3)).isoformat(),
                "end_date": (date.today() + timedelta(days=5)).isoformat(),
            },
            headers=headers,
        )
        assert blocked_booking.status_code == 403

        # 2. Explicitly enable auto-approval after benchmarking -> same attempt grants VERIFIED & booking unlocks
        monkeypatch.setattr(settings, "IDENTITY_AUTO_APPROVAL_ENABLED", True)
        doc2 = (
            await client.post(
                "/api/v1/identity-verification/document",
                files={"file": ("nid_a2.jpg", smart_nid_a, "image/jpeg")},
                data={"document_type": "NID"},
                headers=headers,
            )
        ).json()
        ch2 = (
            await client.get(
                "/api/v1/identity-verification/challenge",
                params={"session_id": doc2["session_id"]},
                headers=headers,
            )
        ).json()
        frames_a2 = build_motion_frames(FACE_A_PATH, ch2["challenge_type"])
        await client.post(
            "/api/v1/identity-verification/selfie",
            files=[("frames", (f"b{i}.jpg", fa, "image/jpeg")) for i, fa in enumerate(frames_a2)],
            data={
                "session_id": doc2["session_id"],
                "challenge_type": ch2["challenge_type"],
                "challenge_nonce": ch2["challenge_nonce"],
            },
            headers=headers,
        )
        comp_on = (
            await client.post(
                "/api/v1/identity-verification/complete",
                json={"session_id": doc2["session_id"]},
                headers=headers,
            )
        ).json()
        assert comp_on["status"] == "VERIFIED"
        assert comp_on["id_photo_matched"] is True
        assert comp_on["verification_version"] == "v2_self_hosted"
        assert comp_on["message"] == "ID photo matched"
        assert list(private_dir.rglob("*")) == []

        # Booking gate now unlocks cleanly
        allowed_booking = await client.post(
            "/api/v1/bookings",
            json={
                "product_id": str(product.id),
                "start_date": (date.today() + timedelta(days=6)).isoformat(),
                "end_date": (date.today() + timedelta(days=8)).isoformat(),
            },
            headers=headers,
        )
        assert allowed_booking.status_code in (200, 201)
    finally:
        monkeypatch.setattr(socket.socket, "connect", orig_connect)

    # Admin manual review must remain retired (410 Gone)
    record_id = (
        await client.get("/api/v1/admin/identity-verifications", headers=admin_headers)
    ).json()[0]["id"]
    review_resp = await client.patch(
        f"/api/v1/admin/identity-verifications/{record_id}/review",
        json={"action": "APPROVE"},
        headers=admin_headers,
    )
    assert review_resp.status_code == 410

    # Prior v1 approval record remains distinct from v2_self_hosted
    legacy_role = Role(name="legacy_test", description="Legacy")
    db.add(legacy_role)
    await db.flush()
    legacy_user = User(
        email="legacy@example.test",
        password_hash=hash_password("StrongPass123!"),
        first_name="Legacy",
        last_name="User",
        is_email_verified=True,
        identity_verification_status=VerificationStatus.VERIFIED.value,
        roles=[legacy_role],
    )
    db.add(legacy_user)
    await db.flush()
    db.add(
        IdentityVerification(
            user_id=legacy_user.id,
            status=VerificationStatus.VERIFIED.value,
            verification_version="v1",
            verification_method="LOCAL_SELF_HOSTED",
            id_photo_matched=False,
            consent_given=True,
        )
    )
    await db.commit()

    legacy_token = create_access_token(legacy_user.id, legacy_user.email, ["customer"])
    legacy_status = (
        await client.get(
            "/api/v1/identity-verification/status",
            headers={"Authorization": f"Bearer {legacy_token}"},
        )
    ).json()
    assert legacy_status["status"] == "VERIFIED"
    assert legacy_status["verification_version"] == "v1"
    assert legacy_status["id_photo_matched"] is False
    assert customer.identity_verification_status == "VERIFIED"


def test_private_storage_outside_uploads_and_migration_dry_run(tmp_path: Path, monkeypatch):
    public_uploads = tmp_path / "uploads"
    legacy_identity = public_uploads / "private" / "identity-verification"
    product_images = public_uploads / "products"
    private_target = tmp_path / "private_storage" / "identity_verification"

    legacy_identity.mkdir(parents=True)
    product_images.mkdir(parents=True)
    (legacy_identity / "doc_old123.jpg").write_bytes(b"legacy-doc")
    (product_images / "cam.jpg").write_bytes(b"public-product")

    monkeypatch.setattr(settings, "LOCAL_STORAGE_PATH", str(public_uploads))

    # Rejects pointing private storage inside public uploads mount
    with pytest.raises(RuntimeError):
        PrivateStorageService(base_path=public_uploads / "nested_identity")

    # Dry-run migration finds legacy file without modifying files or touching public product image
    stats = migrate_legacy_identity_files(
        public_storage_path=public_uploads,
        private_storage_path=private_target,
        execute=False,
    )
    assert stats["mode"] == "dry_run"
    assert stats["legacy_files_found"] == 1
    assert stats["preserved_public_files_count"] == 1
    assert stats["actions"][0]["action"] == "would_move"
    assert (legacy_identity / "doc_old123.jpg").exists()
    assert (product_images / "cam.jpg").exists()


@pytest.mark.asyncio
async def test_heic_nid_accepted_with_mime_and_octet_stream(api_env):
    from pillow_heif import from_pillow as heif_from_pillow

    client: AsyncClient = api_env["client"]
    headers = api_env["headers"]
    private_dir: Path = api_env["private_dir"]

    await client.post("/api/v1/identity-verification/start", headers=headers)
    await client.post(
        "/api/v1/identity-verification/consent",
        json={"consent_given": True},
        headers=headers,
    )

    jpeg_bytes = build_synthetic_smart_nid(FACE_A_PATH)
    with Image.open(io.BytesIO(jpeg_bytes)) as pil_img:
        heif_file = heif_from_pillow(pil_img)
        heic_buf = io.BytesIO()
        heif_file.save(heic_buf, quality=90)
        heic_bytes = heic_buf.getvalue()

    for fname, ctype in (
        ("iphone_nid.heic", "image/heic"),
        ("iphone_nid.heic", "application/octet-stream"),
    ):
        resp = await client.post(
            "/api/v1/identity-verification/document",
            files={"file": (fname, heic_bytes, ctype)},
            data={"document_type": "NID"},
            headers=headers,
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "DOCUMENT_ACCEPTED"
        assert body["card_format"] == "BD_NID_SMART_CARD_FRONT"
        assert body["face_detected"] is True
        # Ensure raw HEIC is never persisted, only PNG portrait crop transiently
        stored_files = [p.name for p in private_dir.rglob("*") if p.is_file()]
        assert len(stored_files) == 1
        assert stored_files[0].endswith(".png")

