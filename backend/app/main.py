"""
RentHub Backend — FastAPI Application Entry Point (Updated Rate Limits)

Lifespan:
- Startup: initialise DB engine, Redis pool, logging
- Shutdown: dispose DB engine, close Redis pool

Middleware (order matters — applied bottom-up):
1. CORS
2. RequestIDMiddleware (outermost — traces all requests)
3. RateLimitMiddleware

Routers:
- /api/v1/health
- (more added per module)
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.v1 import auth, health, users, categories
from app.core.config import settings
from app.core.constants import API_DESCRIPTION, API_TITLE, API_V1_PREFIX
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.database.redis import close_redis_pool, get_redis_pool
from app.database.session import dispose_db
from app.middleware.rate_limit import RateLimitMiddleware
from app.middleware.request_id import RequestIDMiddleware
from app.websocket.manager import ws_manager
from app.services.keep_alive import start_keep_alive, stop_keep_alive
from app.services.gps_simulator import start_gps_simulator, stop_gps_simulator

# Configure structured logging before anything else
configure_logging()
logger = get_logger(__name__)


# ─── Lifespan ─────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application startup and shutdown lifecycle."""

    # ── Startup ────────────────────────────────────────────────────────────
    logger.info(
        "renthub_starting",
        app_name=settings.APP_NAME,
        version=settings.APP_VERSION,
        environment=settings.APP_ENV,
    )

    # Warm up Redis connection pool
    await get_redis_pool()
    logger.info("redis_connected")
    
    # Start WebSocket Manager
    await ws_manager.startup()

    # Start keep-alive ping loop (prevents Render free-tier sleep)
    start_keep_alive()

    # Ensure database schema is up-to-date (auto-creates any new models/tables safely)
    try:
        from sqlalchemy import text
        from app.database.session import engine
        from app.database.base import Base
        import app.models  # ensure all models are registered
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            if conn.dialect.name == "postgresql":
                for ddl in (
                    "ALTER TABLE products ADD COLUMN IF NOT EXISTS gps_tracking_enabled BOOLEAN NOT NULL DEFAULT false",
                    "ALTER TABLE products ADD COLUMN IF NOT EXISTS gps_tracker_id VARCHAR(64)",
                    "ALTER TABLE products ADD COLUMN IF NOT EXISTS gps_home_lat NUMERIC(9, 6)",
                    "ALTER TABLE products ADD COLUMN IF NOT EXISTS gps_home_lng NUMERIC(9, 6)",
                    "ALTER TABLE products ADD COLUMN IF NOT EXISTS gps_geofence_radius_km NUMERIC(6, 2) NOT NULL DEFAULT 25.0",
                    "ALTER TABLE bookings ADD COLUMN IF NOT EXISTS gps_tracking_enabled BOOLEAN NOT NULL DEFAULT false",
                    "ALTER TABLE bookings ADD COLUMN IF NOT EXISTS gps_fee_rate NUMERIC(5, 2) NOT NULL DEFAULT 0.0",
                    "ALTER TABLE bookings ADD COLUMN IF NOT EXISTS gps_fee_amount NUMERIC(10, 2) NOT NULL DEFAULT 0.0",
                    "ALTER TABLE identity_verifications ADD COLUMN IF NOT EXISTS session_id VARCHAR(64)",
                    "ALTER TABLE identity_verifications ADD COLUMN IF NOT EXISTS session_expires_at TIMESTAMPTZ",
                    "ALTER TABLE identity_verifications ADD COLUMN IF NOT EXISTS document_screened BOOLEAN NOT NULL DEFAULT false",
                    "ALTER TABLE identity_verifications ADD COLUMN IF NOT EXISTS card_format VARCHAR(40)",
                    "ALTER TABLE identity_verifications ADD COLUMN IF NOT EXISTS liveness_challenge_nonce VARCHAR(128)",
                    "ALTER TABLE identity_verifications ADD COLUMN IF NOT EXISTS id_photo_matched BOOLEAN NOT NULL DEFAULT false",
                    "ALTER TABLE identity_verifications ADD COLUMN IF NOT EXISTS verification_outcome VARCHAR(40)",
                    "ALTER TABLE identity_verifications ADD COLUMN IF NOT EXISTS decision_reason TEXT",
                    "ALTER TABLE identity_verifications ADD COLUMN IF NOT EXISTS nid_front_image_data TEXT",
                    "ALTER TABLE identity_verifications ADD COLUMN IF NOT EXISTS nid_back_image_data TEXT",
                    "ALTER TABLE identity_verifications ADD COLUMN IF NOT EXISTS selfie_frames_data TEXT",
                    "ALTER TABLE identity_verifications ADD COLUMN IF NOT EXISTS selfie_video_filename VARCHAR(255)",
                    "ALTER TABLE identity_verifications ADD COLUMN IF NOT EXISTS selfie_video_mime VARCHAR(80)",
                    "ALTER TABLE identity_verifications ADD COLUMN IF NOT EXISTS selfie_challenge_json TEXT",
                    "ALTER TABLE identity_verifications ADD COLUMN IF NOT EXISTS original_extracted_info_json TEXT",
                    "ALTER TABLE identity_verifications ADD COLUMN IF NOT EXISTS extracted_info_json TEXT",
                    "ALTER TABLE identity_verifications ADD COLUMN IF NOT EXISTS draft_id VARCHAR(64)",
                    "ALTER TABLE identity_verifications ADD COLUMN IF NOT EXISTS front_ocr_status VARCHAR(20) NOT NULL DEFAULT 'NOT_STARTED'",
                    "ALTER TABLE identity_verifications ADD COLUMN IF NOT EXISTS back_ocr_status VARCHAR(20) NOT NULL DEFAULT 'NOT_STARTED'",
                    "ALTER TABLE identity_verifications ADD COLUMN IF NOT EXISTS front_ocr_error TEXT",
                    "ALTER TABLE identity_verifications ADD COLUMN IF NOT EXISTS back_ocr_error TEXT",
                    "ALTER TABLE identity_verifications ADD COLUMN IF NOT EXISTS ocr_metrics_json TEXT",
                    "ALTER TABLE identity_verifications ADD COLUMN IF NOT EXISTS email_verified_for_identity BOOLEAN NOT NULL DEFAULT false",
                    "ALTER TABLE identity_verifications ADD COLUMN IF NOT EXISTS email_verified_at TIMESTAMPTZ",
                    "ALTER TABLE identity_verifications ADD COLUMN IF NOT EXISTS email_otp_hash VARCHAR(128)",
                    "ALTER TABLE identity_verifications ADD COLUMN IF NOT EXISTS email_otp_expires_at TIMESTAMPTZ",
                    "ALTER TABLE identity_verifications ADD COLUMN IF NOT EXISTS email_otp_attempts INTEGER NOT NULL DEFAULT 0",
                    "ALTER TABLE identity_verifications ALTER COLUMN document_type TYPE VARCHAR(40)",
                    "ALTER TABLE identity_verifications ALTER COLUMN verification_method TYPE VARCHAR(60)",
                    "ALTER TABLE identity_verifications ALTER COLUMN verification_version TYPE VARCHAR(20)",
                ):
                    await conn.execute(text(ddl))
        logger.info("database_schema_synced")
        from app.services.identity_verification.verification_service import (
            recover_pending_ocr_drafts,
        )

        await recover_pending_ocr_drafts()
    except Exception as exc:
        logger.warning("database_schema_sync_warning", error=str(exc))

    # Start background GPS simulation worker (after schema sync)
    start_gps_simulator()

    logger.info("renthub_ready", port=settings.APP_PORT)

    yield  # Application runs here

    # ── Shutdown ───────────────────────────────────────────────────────────
    logger.info("renthub_shutting_down")
    await stop_gps_simulator()
    await stop_keep_alive()
    await ws_manager.shutdown()
    await dispose_db()
    await close_redis_pool()
    logger.info("renthub_stopped")


# ─── App Factory ──────────────────────────────────────────────────────────────

def create_application() -> FastAPI:
    """
    Application factory.

    Separating creation from the module-level `app` variable makes the app
    easily testable (create a fresh instance per test).
    """

    _app = FastAPI(
        title=API_TITLE,
        description=API_DESCRIPTION,
        version=settings.APP_VERSION,
        lifespan=lifespan,
        # Disable Swagger/ReDoc in production
        docs_url="/docs" if settings.openapi_enabled else None,
        redoc_url="/redoc" if settings.openapi_enabled else None,
        openapi_url="/openapi.json" if settings.openapi_enabled else None,
    )

    # ── Custom Middleware ──────────────────────────────────────────────────
    _app.add_middleware(RateLimitMiddleware)
    _app.add_middleware(RequestIDMiddleware)

    # ── CORS (added last so it is the outermost layer wrapping all responses) ─
    _app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins_list,
        allow_origin_regex=r"https://.*\.vercel\.app",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── Exception Handlers ────────────────────────────────────────────────
    register_exception_handlers(_app)

    # ── Static Files ──────────────────────────────────────────────────────
    uploads_dir = Path(settings.LOCAL_STORAGE_PATH)
    uploads_dir.mkdir(parents=True, exist_ok=True)
    _app.mount("/uploads", StaticFiles(directory=settings.LOCAL_STORAGE_PATH), name="uploads")

    # ── Routers ───────────────────────────────────────────────────────────
    from app.api.v1.endpoints import cms, products, bookings, analytics, upload, payments, websockets, messages, notifications, reviews, payouts, lister_applications
    from app.api.v1.endpoints import identity_verification, admin_identity_verification, offer_studio, gps

    _app.include_router(health.router, prefix=API_V1_PREFIX)
    _app.include_router(auth.router, prefix=API_V1_PREFIX)
    _app.include_router(users.router, prefix=API_V1_PREFIX)
    _app.include_router(categories.router, prefix=API_V1_PREFIX)
    _app.include_router(cms.router, prefix=f"{API_V1_PREFIX}/cms")
    _app.include_router(offer_studio.router, prefix=f"{API_V1_PREFIX}/offer-studio")
    _app.include_router(products.router, prefix=f"{API_V1_PREFIX}/products")
    _app.include_router(bookings.router, prefix=f"{API_V1_PREFIX}/bookings")
    _app.include_router(payments.router, prefix=f"{API_V1_PREFIX}/payments")
    _app.include_router(payouts.router, prefix=f"{API_V1_PREFIX}/payouts")
    _app.include_router(lister_applications.router, prefix=f"{API_V1_PREFIX}/lister-applications")
    _app.include_router(analytics.router, prefix=f"{API_V1_PREFIX}/analytics")
    _app.include_router(upload.router, prefix=f"{API_V1_PREFIX}/upload")
    _app.include_router(websockets.router, prefix=API_V1_PREFIX)
    _app.include_router(messages.router, prefix=f"{API_V1_PREFIX}/messages")
    _app.include_router(notifications.router, prefix=f"{API_V1_PREFIX}/notifications")
    _app.include_router(reviews.router, prefix=f"{API_V1_PREFIX}/reviews")
    # Identity Verification — customer flow
    _app.include_router(identity_verification.router, prefix=f"{API_V1_PREFIX}/identity-verification")
    # Identity Verification — admin management
    _app.include_router(admin_identity_verification.router, prefix=f"{API_V1_PREFIX}/admin/identity-verifications")
    # GPS Tracking & Simulation (Database-driven & Hardware Ready)
    from app.modules.gps_tracking.routes import tracking_router
    _app.include_router(tracking_router, prefix=f"{API_V1_PREFIX}/tracking", tags=["tracking"])
    _app.include_router(gps.router, prefix=f"{API_V1_PREFIX}/gps", tags=["gps"])

    return _app


# Module-level app instance used by uvicorn
app = create_application()
