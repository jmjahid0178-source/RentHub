"""
RentHub Backend — GPS Tracking Simulation Engine

Background worker loop that advances active simulated GPS sessions every few
seconds, coordinates across multiple Uvicorn workers via a Redis leader lock,
and feeds coordinates through the shared `record_telemetry_point` pipeline.
"""

from __future__ import annotations

import asyncio
import random
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.database.redis import get_redis_pool
from app.database.session import AsyncSessionLocal
from app.models.booking import Booking
from app.models.gps import GpsTrackingSession
from app.services.gps_locations import bearing_deg, build_simulated_route
from app.services.gps_service import complete_session_for_booking, record_telemetry_point

logger = get_logger(__name__)

_SIM_TICK_SECONDS = 4
_LEADER_LOCK_KEY = "renthub:gps_sim_leader"
_LEADER_LOCK_TTL = 12
_WORKER_ID = str(uuid.uuid4())

_sim_task: asyncio.Task | None = None


async def step_session_once(
    db: AsyncSession,
    session: GpsTrackingSession,
    force_log: bool = False,
) -> dict | None:
    """Advance a single simulated tracking session by one tick."""
    if session.status != "active":
        return None

    scenario = session.simulation_scenario or "city_transit"
    waypoints = list(session.route_waypoints or [])
    if not waypoints:
        waypoints = build_simulated_route(
            origin_lat=float(session.origin_lat),
            origin_lng=float(session.origin_lng),
            scenario=scenario,
            geofence_radius_km=float(session.geofence_radius_km or 25.0),
        )
        session.route_waypoints = waypoints
        session.waypoint_index = 0

    cur_lat = float(session.current_lat)
    cur_lng = float(session.current_lng)

    if scenario == "stationary" or len(waypoints) <= 1:
        next_lat = round(cur_lat + random.uniform(-0.00002, 0.00002), 6)
        next_lng = round(cur_lng + random.uniform(-0.00002, 0.00002), 6)
        speed = 0.0
        heading = float(session.heading_deg or 0.0)
        battery = max(15, int(session.battery_pct))
    else:
        step = max(1, int(session.simulation_speed or 1))
        raw_next_idx = int(session.waypoint_index or 0) + step

        if scenario == "geofence_breach":
            # Travel outward and stay at outer edge once reached so breach remains visible
            next_idx = min(raw_next_idx, len(waypoints) - 1)
            at_end = next_idx >= len(waypoints) - 1
        else:
            next_idx = raw_next_idx % len(waypoints)
            at_end = False

        session.waypoint_index = next_idx
        target_lat, target_lng = waypoints[next_idx]

        # Add tiny GPS sensor noise
        next_lat = round(float(target_lat) + random.uniform(-0.00006, 0.00006), 6)
        next_lng = round(float(target_lng) + random.uniform(-0.00006, 0.00006), 6)
        heading = bearing_deg(cur_lat, cur_lng, next_lat, next_lng)

        if at_end:
            speed = round(random.uniform(0.0, 4.0), 1)
        elif scenario == "highway":
            speed = round(random.uniform(46.0, 76.0), 1)
        elif scenario == "geofence_breach":
            speed = round(random.uniform(52.0, 84.0), 1)
        else:
            # City transit occasionally pauses at signals
            speed = 0.0 if random.random() < 0.12 else round(random.uniform(14.0, 42.0), 1)

        # Gentle battery drain during active movement
        drain = 1 if random.random() < 0.15 else 0
        battery = max(18, int(session.battery_pct) - drain)

    return await record_telemetry_point(
        db=db,
        session=session,
        lat=next_lat,
        lng=next_lng,
        speed_kmh=speed,
        heading_deg=heading,
        battery_pct=battery,
        event_type="ping",
        force_log=force_log,
    )


async def _acquire_or_renew_leader_lock() -> bool:
    """Coordinate across multiple Uvicorn workers via Redis so only one ticks simulations."""
    try:
        redis = await get_redis_pool()
        acquired = await redis.set(_LEADER_LOCK_KEY, _WORKER_ID, nx=True, ex=_LEADER_LOCK_TTL)
        if acquired:
            return True
        current_holder = await redis.get(_LEADER_LOCK_KEY)
        if current_holder == _WORKER_ID:
            await redis.expire(_LEADER_LOCK_KEY, _LEADER_LOCK_TTL)
            return True
        return False
    except Exception:
        # If Redis is unreachable in local/dev, still allow ticking
        return True


async def _tick_all_active_sessions() -> None:
    if not await _acquire_or_renew_leader_lock():
        return

    async with AsyncSessionLocal() as db:
        try:
            # 1. Advance database-driven GPS simulation engine for all active simulated devices
            try:
                from app.modules.gps_tracking.services.gps_simulator import gps_simulator
                await gps_simulator.tick_all_simulated_devices(db)
            except Exception as sim_exc:
                logger.warning("gps_tracking_module_simulation_tick_error", error=str(sim_exc))

            # 2. Advance legacy sessions if any remain
            stmt = select(GpsTrackingSession).where(GpsTrackingSession.status == "active")
            sessions = (await db.scalars(stmt)).all()
            if sessions:
                for session in sessions:
                    booking = await db.get(Booking, session.booking_id)
                    if not booking or booking.status.lower() in ("completed", "cancelled", "rejected", "declined"):
                        await complete_session_for_booking(db, session.booking_id)
                        continue
                    await step_session_once(db, session)

            await db.commit()
        except Exception as exc:  # noqa: BLE001
            await db.rollback()
            logger.warning("gps_simulator_tick_error", error=str(exc))


async def _simulation_loop() -> None:
    logger.info("gps_simulator_started", interval_seconds=_SIM_TICK_SECONDS, worker=_WORKER_ID)
    while True:
        await asyncio.sleep(_SIM_TICK_SECONDS)
        await _tick_all_active_sessions()


def start_gps_simulator() -> None:
    """Schedule the background GPS simulation loop on FastAPI startup."""
    global _sim_task
    if _sim_task is None or _sim_task.done():
        _sim_task = asyncio.create_task(_simulation_loop(), name="gps_simulator")


async def stop_gps_simulator() -> None:
    """Stop the background GPS simulation loop cleanly on shutdown."""
    global _sim_task
    if _sim_task and not _sim_task.done():
        _sim_task.cancel()
        try:
            await _sim_task
        except asyncio.CancelledError:
            pass
    _sim_task = None
    try:
        redis = await get_redis_pool()
        holder = await redis.get(_LEADER_LOCK_KEY)
        if holder == _WORKER_ID:
            await redis.delete(_LEADER_LOCK_KEY)
    except Exception:
        pass
    logger.info("gps_simulator_stopped")
