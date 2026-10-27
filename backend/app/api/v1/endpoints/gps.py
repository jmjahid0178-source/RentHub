"""
RentHub API — GPS Tracking & Simulation Endpoints

Provides:
- Owner Fleet Overview: active/tracked rental items and status metrics
- Booking Live Tracking: current session telemetry + route breadcrumb history
- Simulation Sandbox Controls: start, pause, resume, step, reset, switch scenarios
- Hardware Webhook Endpoint: future physical GPS tracker ingestion
"""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.auth.dependencies import get_current_user, get_current_user_optional
from app.core.config import settings
from app.database.session import get_db
from app.models.booking import Booking
from app.models.gps import GpsTelemetryLog, GpsTrackingSession
from app.models.product import Product
from app.models.user import User
from app.schemas.gps import (
    GpsSessionDetailOut,
    GpsSimulationControlRequest,
    GpsTelemetryIngestRequest,
    GpsTelemetryLogOut,
    GpsTrackingSessionOut,
)
from app.services.gps_locations import build_simulated_route
from app.services.gps_service import ensure_session_for_booking, record_telemetry_point
from app.services.gps_simulator import step_session_once

router = APIRouter()


@router.get("/demo/scenarios")
async def get_demo_scenarios():
    """Returns available simulation scenarios for frontend testing and demo presentation."""
    return {
        "scenarios": [
            {
                "id": "city_transit",
                "name": "Banani → Mohakhali Expressway Cruise",
                "category": "vehicles",
                "description": "Cruising along Kemal Ataturk Avenue & Mohakhali flyover corridor",
            },
            {
                "id": "highway",
                "name": "Uttara Airport Expressway",
                "category": "vehicles",
                "description": "High-speed highway transit along Airport Expressway",
            },
            {
                "id": "stationary",
                "name": "Stationary Studio / Venue",
                "category": "cameras",
                "description": "Stationary inside safe geofence zone",
            },
            {
                "id": "dhanmondi_event",
                "name": "Dhanmondi Event Stop & Resume",
                "category": "fashion",
                "description": "Transit to event hall, stationary reception halt, then resumption",
            },
            {
                "id": "geofence_breach",
                "name": "Corridor Exit & Alert",
                "category": "vehicles",
                "description": "Simulates asset exiting authorized zone",
            },
        ]
    }


def _is_admin(user: User) -> bool:
    return user.primary_role == "admin" or "admin" in (user.role_names or [])


def _authorize_booking_access(booking: Booking, current_user: User) -> None:
    if _is_admin(current_user):
        return
    if booking.owner_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the item owner or platform admin can view GPS telemetry.",
        )


def _serialize_session(
    session: GpsTrackingSession,
    booking: Booking | None = None,
    product: Product | None = None,
    renter: User | None = None,
) -> GpsTrackingSessionOut:
    img_url = None
    if product and getattr(product, "images", None):
        img_url = next((i.url for i in product.images if i.is_primary), None)
        if not img_url and len(product.images) > 0:
            img_url = product.images[0].url

    renter_name = f"{renter.first_name} {renter.last_name}".strip() if renter else None

    return GpsTrackingSessionOut(
        id=session.id,
        booking_id=session.booking_id,
        product_id=session.product_id,
        owner_id=session.owner_id,
        tracker_id=session.tracker_id,
        status=session.status,
        simulation_scenario=session.simulation_scenario,
        simulation_speed=int(session.simulation_speed or 1),
        origin_lat=float(session.origin_lat),
        origin_lng=float(session.origin_lng),
        geofence_radius_km=float(session.geofence_radius_km),
        current_lat=float(session.current_lat),
        current_lng=float(session.current_lng),
        speed_kmh=float(session.speed_kmh),
        heading_deg=float(session.heading_deg),
        battery_pct=int(session.battery_pct),
        signal_strength=session.signal_strength,
        is_outside_geofence=bool(session.is_outside_geofence),
        total_distance_km=float(session.total_distance_km),
        waypoint_index=int(session.waypoint_index or 0),
        route_waypoints=list(session.route_waypoints or []),
        started_at=session.started_at,
        ended_at=session.ended_at,
        last_ping_at=session.last_ping_at,
        product_title=product.title if product else None,
        product_image=img_url,
        product_city=product.city if product else None,
        renter_name=renter_name,
        booking_status=booking.status if booking else None,
        gps_fee_rate=float(booking.gps_fee_rate) if booking else 0.0,
        gps_fee_amount=float(booking.gps_fee_amount) if booking else 0.0,
    )


@router.get("/owner/active")
async def get_owner_active_fleet(
    owner_id: UUID | None = Query(None),
    include_completed: bool = Query(False),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List all GPS-tracked bookings and active simulation sessions for an owner."""
    target_owner_id = owner_id if (owner_id and _is_admin(current_user)) else current_user.id

    # Auto-ensure tracking sessions exist for any active/approved GPS bookings of this owner
    booking_stmt = (
        select(Booking)
        .options(
            selectinload(Booking.product).selectinload(Product.images),
            selectinload(Booking.renter),
        )
        .where(
            Booking.owner_id == target_owner_id,
            Booking.gps_tracking_enabled == True,  # noqa: E712
        )
        .order_by(Booking.created_at.desc())
    )
    if not include_completed:
        booking_stmt = booking_stmt.where(Booking.status.in_(["approved", "active", "confirmed", "disputed"]))

    bookings = (await db.scalars(booking_stmt)).all()
    items: list[GpsTrackingSessionOut] = []

    for b in bookings:
        session = await ensure_session_for_booking(
            db=db,
            booking=b,
            auto_start=b.status.lower() in ("approved", "active", "confirmed"),
        )
        if session:
            items.append(
                _serialize_session(
                    session=session,
                    booking=b,
                    product=b.product,
                    renter=b.renter,
                )
            )

    await db.commit()

    moving_count = sum(1 for s in items if s.status == "active" and s.speed_kmh > 0)
    alert_count = sum(1 for s in items if s.is_outside_geofence)
    parked_count = sum(1 for s in items if s.speed_kmh == 0)

    return {
        "items": [item.model_dump() for item in items],
        "summary": {
            "total_tracked": len(items),
            "moving": moving_count,
            "parked": parked_count,
            "geofence_alerts": alert_count,
        },
    }


@router.get("/bookings/{booking_id}", response_model=GpsSessionDetailOut)
async def get_booking_gps_tracking(
    booking_id: UUID,
    logs_limit: int = Query(100, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Fetch current GPS telemetry state and breadcrumb trail for a specific booking."""
    stmt = (
        select(Booking)
        .options(
            selectinload(Booking.product).selectinload(Product.images),
            selectinload(Booking.renter),
        )
        .where(Booking.id == booking_id)
    )
    booking = (await db.execute(stmt)).scalars().first()
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")

    _authorize_booking_access(booking, current_user)

    if not booking.gps_tracking_enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="GPS tracking is not enabled for this booking.",
        )

    is_live_status = booking.status.lower() in ("approved", "active", "confirmed", "disputed")
    session = await ensure_session_for_booking(db=db, booking=booking, auto_start=is_live_status)
    if not session:
        raise HTTPException(status_code=404, detail="GPS tracking session unavailable")

    await db.commit()

    logs_stmt = (
        select(GpsTelemetryLog)
        .where(GpsTelemetryLog.session_id == session.id)
        .order_by(GpsTelemetryLog.recorded_at.desc())
        .limit(logs_limit)
    )
    logs = (await db.scalars(logs_stmt)).all()

    return GpsSessionDetailOut(
        session=_serialize_session(
            session=session,
            booking=booking,
            product=booking.product,
            renter=booking.renter,
        ),
        logs=[GpsTelemetryLogOut.model_validate(log) for log in reversed(logs)],
    )


@router.post("/bookings/{booking_id}/simulate")
async def control_gps_simulation(
    booking_id: UUID,
    payload: GpsSimulationControlRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Control simulated GPS tracking (start, pause, resume, step, reset, switch scenario)."""
    stmt = (
        select(Booking)
        .options(
            selectinload(Booking.product).selectinload(Product.images),
            selectinload(Booking.renter),
        )
        .where(Booking.id == booking_id)
    )
    booking = (await db.execute(stmt)).scalars().first()
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")

    _authorize_booking_access(booking, current_user)

    if not booking.gps_tracking_enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="GPS tracking is not enabled on this booking.",
        )

    session = await ensure_session_for_booking(db=db, booking=booking, auto_start=False)
    if not session:
        raise HTTPException(status_code=404, detail="GPS session could not be initialized")

    now = datetime.now(timezone.utc)

    if payload.speed_multiplier is not None:
        session.simulation_speed = payload.speed_multiplier

    if payload.scenario is not None and payload.scenario != session.simulation_scenario:
        session.simulation_scenario = payload.scenario
        session.route_waypoints = build_simulated_route(
            origin_lat=float(session.origin_lat),
            origin_lng=float(session.origin_lng),
            scenario=payload.scenario,
            geofence_radius_km=float(session.geofence_radius_km or 25.0),
        )
        session.waypoint_index = 0

    if payload.action == "reset":
        session.current_lat = session.origin_lat
        session.current_lng = session.origin_lng
        session.waypoint_index = 0
        session.speed_kmh = 0.0
        session.heading_deg = 0.0
        session.battery_pct = 100
        session.is_outside_geofence = False
        session.total_distance_km = 0.0
        session.status = "active"
        session.started_at = now
        session.ended_at = None
        await record_telemetry_point(
            db=db,
            session=session,
            lat=float(session.origin_lat),
            lng=float(session.origin_lng),
            speed_kmh=0.0,
            heading_deg=0.0,
            battery_pct=100,
            event_type="ping",
            force_log=True,
        )
    elif payload.action == "pause":
        session.status = "paused"
        session.speed_kmh = 0.0
    elif payload.action in ("start", "resume"):
        session.status = "active"
        session.started_at = session.started_at or now
        session.ended_at = None
        await step_session_once(db, session, force_log=True)
    elif payload.action == "step":
        session.status = "active"
        session.started_at = session.started_at or now
        await step_session_once(db, session, force_log=True)

    await db.commit()
    await db.refresh(session)

    return {
        "message": f"GPS simulation '{payload.action}' applied successfully.",
        "session": _serialize_session(
            session=session,
            booking=booking,
            product=booking.product,
            renter=booking.renter,
        ).model_dump(),
    }


@router.post("/webhook/{tracker_id}")
async def ingest_hardware_telemetry(
    tracker_id: str,
    payload: GpsTelemetryIngestRequest,
    x_gps_device_secret: str | None = Header(default=None),
    current_user: User | None = Depends(get_current_user_optional),
    db: AsyncSession = Depends(get_db),
):
    """
    Hardware-ready GPS webhook endpoint.

    Allows a physical GPS device (authenticated via `X-GPS-Device-Secret`) or
    the item owner/admin to push real coordinates into an active tracking session.
    """
    session = await db.scalar(
        select(GpsTrackingSession)
        .where(GpsTrackingSession.tracker_id == tracker_id, GpsTrackingSession.status == "active")
        .order_by(GpsTrackingSession.created_at.desc())
    )
    if not session:
        raise HTTPException(status_code=404, detail="No active tracking session found for this tracker ID.")

    secret_ok = bool(settings.GPS_WEBHOOK_SECRET and x_gps_device_secret == settings.GPS_WEBHOOK_SECRET)
    user_ok = bool(current_user and (_is_admin(current_user) or session.owner_id == current_user.id))
    if not secret_ok and not user_ok:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Valid device secret or owner/admin authorization is required.",
        )

    telemetry = await record_telemetry_point(
        db=db,
        session=session,
        lat=payload.latitude,
        lng=payload.longitude,
        speed_kmh=payload.speed_kmh,
        heading_deg=payload.heading_deg,
        battery_pct=payload.battery_pct,
        event_type=payload.event_type,
        force_log=True,
    )
    await db.commit()
    return {"status": "ingested", "telemetry": telemetry}
