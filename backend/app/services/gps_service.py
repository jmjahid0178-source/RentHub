"""
RentHub Backend — GPS Tracking Service (Hardware-Agnostic Ingestion & Lifecycle)

Handles:
- Initializing and completing GpsTrackingSession records for GPS-enabled bookings
- Ingesting telemetry coordinates (from simulator today, real GPS webhooks later)
- Evaluating geofence boundaries and firing real-time alerts + DB notifications
- Broadcasting live coordinates over RentHub's WebSocket + Redis Pub/Sub manager
"""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.models.booking import Booking
from app.models.gps import GpsTelemetryLog, GpsTrackingSession
from app.models.notification import Notification
from app.models.product import Product
from app.services.gps_locations import (
    build_simulated_route,
    haversine_km,
    resolve_coordinates,
)
from app.websocket.manager import ws_manager

logger = get_logger(__name__)

_LOG_INTERVAL_SECONDS = 10


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


async def ensure_session_for_booking(
    db: AsyncSession,
    booking: Booking,
    auto_start: bool = True,
    scenario: str = "city_transit",
) -> GpsTrackingSession | None:
    """Create or activate a GPS tracking session for a GPS-enabled booking."""
    if not getattr(booking, "gps_tracking_enabled", False):
        return None

    existing = await db.scalar(
        select(GpsTrackingSession).where(GpsTrackingSession.booking_id == booking.id)
    )
    now = datetime.now(timezone.utc)

    if existing:
        if auto_start and existing.status in ("idle", "paused"):
            existing.status = "active"
            existing.started_at = existing.started_at or now
            existing.ended_at = None
        return existing

    product = await db.get(Product, booking.product_id)
    if product and product.gps_home_lat is not None and product.gps_home_lng is not None:
        origin_lat = float(product.gps_home_lat)
        origin_lng = float(product.gps_home_lng)
    else:
        origin_lat, origin_lng = resolve_coordinates(
            city=product.city if product else None,
            area=product.area if product else None,
        )

    radius_km = float(product.gps_geofence_radius_km) if (product and product.gps_geofence_radius_km) else 25.0
    tracker_id = (
        product.gps_tracker_id
        if (product and product.gps_tracker_id)
        else f"RH-SIM-{str(booking.product_id)[:6].upper()}"
    )
    waypoints = build_simulated_route(
        origin_lat=origin_lat,
        origin_lng=origin_lng,
        scenario=scenario,
        geofence_radius_km=radius_km,
    )

    session = GpsTrackingSession(
        booking_id=booking.id,
        product_id=booking.product_id,
        owner_id=booking.owner_id,
        tracker_id=tracker_id,
        status="active" if auto_start else "idle",
        simulation_scenario=scenario,
        simulation_speed=1,
        origin_lat=origin_lat,
        origin_lng=origin_lng,
        geofence_radius_km=radius_km,
        current_lat=origin_lat,
        current_lng=origin_lng,
        speed_kmh=0.0,
        heading_deg=0.0,
        battery_pct=98,
        signal_strength="excellent",
        is_outside_geofence=False,
        total_distance_km=0.0,
        route_waypoints=waypoints,
        waypoint_index=0,
        started_at=now if auto_start else None,
        last_ping_at=now,
        last_log_at=now,
    )
    db.add(session)
    await db.flush()

    initial_log = GpsTelemetryLog(
        session_id=session.id,
        booking_id=booking.id,
        latitude=origin_lat,
        longitude=origin_lng,
        speed_kmh=0.0,
        heading_deg=0.0,
        battery_pct=98,
        event_type="ping",
        is_outside_geofence=False,
        recorded_at=now,
    )
    db.add(initial_log)
    await db.flush()
    return session


async def complete_session_for_booking(db: AsyncSession, booking_id: UUID) -> None:
    """Stop active tracking when a booking finishes or is cancelled."""
    session = await db.scalar(
        select(GpsTrackingSession).where(GpsTrackingSession.booking_id == booking_id)
    )
    if session and session.status != "completed":
        session.status = "completed"
        session.speed_kmh = 0.0
        session.ended_at = datetime.now(timezone.utc)


async def record_telemetry_point(
    db: AsyncSession,
    session: GpsTrackingSession,
    lat: float,
    lng: float,
    speed_kmh: float = 0.0,
    heading_deg: float = 0.0,
    battery_pct: int | None = None,
    event_type: str = "ping",
    force_log: bool = False,
) -> dict:
    """
    Shared telemetry ingestion pipeline.

    Updates session position, checks geofence breach, records breadcrumb logs,
    creates owner alerts on geofence state transitions, and emits WebSocket events.
    """
    now = datetime.now(timezone.utc)
    prev_lat = float(session.current_lat)
    prev_lng = float(session.current_lng)
    origin_lat = float(session.origin_lat)
    origin_lng = float(session.origin_lng)
    radius_km = float(session.geofence_radius_km or 25.0)

    step_dist = haversine_km(prev_lat, prev_lng, lat, lng)
    dist_from_origin = haversine_km(origin_lat, origin_lng, lat, lng)
    outside = dist_from_origin > radius_km

    was_outside = bool(session.is_outside_geofence)
    actual_event = event_type
    alert_notif: Notification | None = None

    if outside and not was_outside:
        actual_event = "geofence_exit"
        prod = await db.get(Product, session.product_id)
        prod_title = prod.title if prod else "Rental Item"
        alert_notif = Notification(
            user_id=session.owner_id,
            type="gps_geofence_alert",
            title="GPS Geofence Alert: Item Left Safe Zone",
            body=(
                f"'{prod_title}' ({session.tracker_id}) moved {dist_from_origin:.1f} km from its "
                f"pickup zone (limit: {radius_km:.0f} km)."
            ),
            reference_id=session.booking_id,
            reference_type="booking",
        )
        db.add(alert_notif)
    elif not outside and was_outside:
        actual_event = "geofence_enter"
        prod = await db.get(Product, session.product_id)
        prod_title = prod.title if prod else "Rental Item"
        alert_notif = Notification(
            user_id=session.owner_id,
            type="gps_geofence_recovered",
            title="GPS Update: Item Returned Inside Safe Zone",
            body=f"'{prod_title}' ({session.tracker_id}) is back within the {radius_km:.0f} km safe zone.",
            reference_id=session.booking_id,
            reference_type="booking",
        )
        db.add(alert_notif)

    session.current_lat = round(lat, 6)
    session.current_lng = round(lng, 6)
    session.speed_kmh = round(float(speed_kmh), 2)
    session.heading_deg = round(float(heading_deg), 1)
    if battery_pct is not None:
        session.battery_pct = max(0, min(100, int(battery_pct)))
    session.is_outside_geofence = outside
    session.total_distance_km = round(float(session.total_distance_km or 0.0) + step_dist, 2)
    session.signal_strength = "weak" if outside and dist_from_origin > radius_km * 1.5 else "excellent"
    session.last_ping_at = now

    last_log_utc = _ensure_utc(session.last_log_at)
    should_log = (
        force_log
        or actual_event != "ping"
        or last_log_utc is None
        or (now - last_log_utc).total_seconds() >= _LOG_INTERVAL_SECONDS
    )

    if should_log:
        session.last_log_at = now
        log_entry = GpsTelemetryLog(
            session_id=session.id,
            booking_id=session.booking_id,
            latitude=round(lat, 6),
            longitude=round(lng, 6),
            speed_kmh=round(float(speed_kmh), 2),
            heading_deg=round(float(heading_deg), 1),
            battery_pct=session.battery_pct,
            event_type=actual_event,
            is_outside_geofence=outside,
            recorded_at=now,
        )
        db.add(log_entry)

    await db.flush()

    ws_payload = {
        "session_id": str(session.id),
        "booking_id": str(session.booking_id),
        "product_id": str(session.product_id),
        "tracker_id": session.tracker_id,
        "status": session.status,
        "simulation_scenario": session.simulation_scenario,
        "latitude": float(session.current_lat),
        "longitude": float(session.current_lng),
        "speed_kmh": float(session.speed_kmh),
        "heading_deg": float(session.heading_deg),
        "battery_pct": session.battery_pct,
        "signal_strength": session.signal_strength,
        "is_outside_geofence": session.is_outside_geofence,
        "distance_from_origin_km": round(dist_from_origin, 2),
        "total_distance_km": float(session.total_distance_km),
        "event_type": actual_event,
        "last_ping_at": now.isoformat(),
    }

    try:
        await ws_manager.broadcast_to_user(
            session.owner_id,
            {"type": "GPS_LOCATION_UPDATE", "data": ws_payload},
        )
        if alert_notif is not None:
            await ws_manager.broadcast_to_user(
                session.owner_id,
                {
                    "type": "GPS_ALERT",
                    "alert": {
                        "id": str(alert_notif.id),
                        "title": alert_notif.title,
                        "body": alert_notif.body,
                        "event_type": actual_event,
                        "booking_id": str(session.booking_id),
                    },
                },
            )
            await ws_manager.broadcast_to_user(
                session.owner_id,
                {
                    "type": "NEW_NOTIFICATION",
                    "notification": {
                        "id": str(alert_notif.id),
                        "type": alert_notif.type,
                        "title": alert_notif.title,
                        "body": alert_notif.body,
                        "is_read": False,
                        "reference_id": str(session.booking_id),
                        "reference_type": "booking",
                    },
                },
            )
    except Exception as exc:  # noqa: BLE001
        logger.warning("gps_ws_broadcast_skipped", error=str(exc))

    return ws_payload
