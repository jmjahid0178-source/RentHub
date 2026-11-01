"""
RentHub — GPS Asset Tracking Database Seeder

Seeds realistic demo GPS devices, scenarios, tracking sessions, historical
telemetry readings, and tracking events into PostgreSQL.

Usage:
    python -m app.modules.gps_tracking.seeds.gps_tracking_seed
    python -m app.modules.gps_tracking.seeds.gps_tracking_seed --reset
    python -m app.modules.gps_tracking.seeds.gps_tracking_seed --historical-only
    python -m app.modules.gps_tracking.seeds.gps_tracking_seed --no-history
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logging import get_logger
from app.database.session import AsyncSessionLocal
from app.models.booking import Booking
from app.models.product import Product
from app.models.user import User
from app.modules.gps_tracking.models.gps_device import GPSDevice
from app.modules.gps_tracking.models.gps_reading import GPSReading
from app.modules.gps_tracking.models.simulation_scenario import SimulationScenario
from app.modules.gps_tracking.models.simulation_state import SimulationState
from app.modules.gps_tracking.models.tracking_alert import TrackingAlert
from app.modules.gps_tracking.models.tracking_event import TrackingEvent
from app.modules.gps_tracking.models.tracking_session import TrackingSession

logger = get_logger(__name__)

SCENARIOS_DIR = Path(__file__).parent / "scenarios"

DEMO_DEVICE_CODES = [
    "GPS-DEVICE-001",
    "GPS-DEVICE-002",
    "GPS-DEVICE-003",
    "GPS-DEVICE-004",
    "GPS-DEVICE-005",
    "GPS-DEVICE-006",
]


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    if lat1 == lat2 and lng1 == lng2:
        return 0.0
    rad = math.pi / 180.0
    dlat = (lat2 - lat1) * rad
    dlng = (lng2 - lng1) * rad
    a = math.sin(dlat / 2.0) ** 2 + math.cos(lat1 * rad) * math.cos(lat2 * rad) * math.sin(dlng / 2.0) ** 2
    return 6371.0 * 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def calculate_bearing(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    if lat1 == lat2 and lng1 == lng2:
        return 0.0
    rad = math.pi / 180.0
    r_lat1, r_lat2 = lat1 * rad, lat2 * rad
    r_dlng = (lng2 - lng1) * rad
    y = math.sin(r_dlng) * math.cos(r_lat2)
    x = math.cos(r_lat1) * math.sin(r_lat2) - math.sin(r_lat1) * math.cos(r_lat2) * math.cos(r_dlng)
    return (math.atan2(y, x) * 180.0 / math.pi + 360.0) % 360.0


def get_cardinal(deg: float) -> str:
    dirs = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
    return dirs[int(round(deg / 45.0)) % 8]


async def seed_scenarios(db: AsyncSession) -> dict[str, SimulationScenario]:
    """Load JSON scenario definitions into the database."""
    scenarios: dict[str, SimulationScenario] = {}
    if not SCENARIOS_DIR.exists():
        logger.warning("Scenarios directory not found", path=str(SCENARIOS_DIR))
        return scenarios

    for file_path in SCENARIOS_DIR.glob("*.json"):
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        s_id = data["id"]
        scenario = await db.get(SimulationScenario, s_id)
        if not scenario:
            scenario = SimulationScenario(
                id=s_id,
                name=data["name"],
                description=data.get("description"),
                category=data.get("category", "vehicles"),
                default_speed_kmh=data.get("default_speed_kmh", 40.0),
                waypoints=data.get("waypoints", []),
                stops_along_way=data.get("stops_along_way"),
                signal_loss_segment=data.get("signal_loss_segment"),
                is_enabled=data.get("is_enabled", True),
            )
            db.add(scenario)
        else:
            scenario.name = data["name"]
            scenario.description = data.get("description")
            scenario.category = data.get("category", "vehicles")
            scenario.default_speed_kmh = data.get("default_speed_kmh", 40.0)
            scenario.waypoints = data.get("waypoints", [])
            scenario.stops_along_way = data.get("stops_along_way")
            scenario.signal_loss_segment = data.get("signal_loss_segment")
            scenario.is_enabled = data.get("is_enabled", True)

        scenarios[s_id] = scenario

    await db.flush()
    logger.info("Seeded simulation scenarios", count=len(scenarios))
    return scenarios


async def find_or_create_owner(db: AsyncSession) -> User:
    """Find the default owner Mahfuz Emon or create an authorized test owner."""
    user = await db.scalar(
        select(User).where(User.email.in_(["mahfuzowner@gmail.com", "owner@renthub.com", "admin@renthub.com"]))
    )
    if user:
        return user

    user = await db.scalar(select(User).order_by(User.created_at.asc()))
    if user:
        return user

    raise RuntimeError("No owner or user found in database. Please run core seeders first.")


async def map_assets_to_devices(db: AsyncSession, owner_id: UUID) -> list[dict]:
    """Map realistic owner products and approved bookings to demo devices."""
    products = (await db.scalars(
        select(Product).where(Product.owner_id == owner_id).order_by(Product.created_at.desc())
    )).all()

    if not products:
        products = (await db.scalars(select(Product).limit(6))).all()

    # Fallback product if none
    if not products:
        raise RuntimeError("No products found in database. Please seed products first.")

    # Find active bookings for these products
    bookings = (await db.scalars(
        select(Booking)
        .where(Booking.owner_id == owner_id)
        .order_by(Booking.created_at.desc())
    )).all()

    config = [
        {"code": "GPS-DEVICE-001", "sn": "SN-RH-GPS-001", "scenario": "CITY_MOVEMENT", "cat": "vehicles"},
        {"code": "GPS-DEVICE-002", "sn": "SN-RH-GPS-002", "scenario": "MOVEMENT_WITH_STOP", "cat": "fashion"},
        {"code": "GPS-DEVICE-003", "sn": "SN-RH-GPS-003", "scenario": "STATIONARY_ASSET", "cat": "cameras"},
        {"code": "GPS-DEVICE-004", "sn": "SN-RH-GPS-004", "scenario": "SIGNAL_LOSS_RECOVERY", "cat": "motorcycles"},
        {"code": "GPS-DEVICE-005", "sn": "SN-RH-GPS-005", "scenario": "VARIABLE_SPEED", "cat": "electronics"},
        {"code": "GPS-DEVICE-006", "sn": "SN-RH-GPS-006", "scenario": "COMPLETED_HISTORICAL_SESSION", "cat": "vehicles"},
    ]

    mapped = []
    for idx, cfg in enumerate(config):
        product = products[idx % len(products)]
        # Match booking by product or fallback
        b = next((bk for bk in bookings if bk.product_id == product.id), bookings[0] if bookings else None)
        mapped.append({
            **cfg,
            "product": product,
            "booking": b,
        })
    return mapped


async def reset_demo_gps(db: AsyncSession) -> None:
    """Safely reset ONLY demo GPS data without touching real user accounts or unrelated listings."""
    logger.info("Resetting demo GPS data...")
    devices = (await db.scalars(
        select(GPSDevice).where(GPSDevice.device_code.in_(DEMO_DEVICE_CODES))
    )).all()

    device_ids = [d.id for d in devices]
    if device_ids:
        # Cascade deletes will clean up tracking_sessions, gps_readings, tracking_events, tracking_alerts, simulation_states
        for d in devices:
            await db.delete(d)
        await db.commit()
        logger.info("Deleted demo GPS devices and cascaded telemetry", count=len(devices))
    else:
        logger.info("No existing demo GPS devices to reset.")


async def seed_historical_telemetry(
    db: AsyncSession,
    session: TrackingSession,
    device: GPSDevice,
    scenario: SimulationScenario,
    duration_minutes: int = 30,
    interval_seconds: int = 30,
) -> None:
    """Generate realistic historical breadcrumbs and lifecycle events for the session."""
    waypoints = scenario.waypoints or []
    if not waypoints:
        return

    now = datetime.now(timezone.utc)
    start_time = now - timedelta(minutes=duration_minutes)

    # 1. Event: Tracking Started
    start_wp = waypoints[0]
    db.add(TrackingEvent(
        tracking_session_id=session.id,
        gps_device_id=device.id,
        event_type="TRACKING_STARTED",
        latitude=start_wp["lat"],
        longitude=start_wp["lng"],
        location_name=start_wp["name"],
        event_details={"message": "GPS Asset Tracking initialized and active."},
        occurred_at=start_time,
    ))

    # Generate sequential readings along waypoints
    num_points = min(len(waypoints), max(5, int((duration_minutes * 60) / (interval_seconds * 3))))
    total_dist = 0.0
    prev_lat, prev_lng = start_wp["lat"], start_wp["lng"]
    has_stopped = False

    for i in range(num_points):
        wp = waypoints[i % len(waypoints)]
        point_time = start_time + timedelta(seconds=i * interval_seconds * 3)
        dist_delta = haversine_km(prev_lat, prev_lng, wp["lat"], wp["lng"])
        total_dist += dist_delta
        bearing = calculate_bearing(prev_lat, prev_lng, wp["lat"], wp["lng"]) if dist_delta > 0 else 0.0

        is_stop = wp.get("speed_kmh", 40.0) == 0.0 or i == 3

        reading = GPSReading(
            gps_device_id=device.id,
            tracking_session_id=session.id,
            asset_id=session.asset_id,
            latitude=wp["lat"],
            longitude=wp["lng"],
            location_name=wp["name"],
            speed_kmh=0.0 if is_stop else wp.get("speed_kmh", 40.0),
            heading=bearing,
            accuracy_meters=5.0,
            signal_status="EXCELLENT",
            battery_pct=max(80, 100 - i),
            recorded_at=point_time,
            received_at=point_time + timedelta(seconds=1),
            data_source="SIMULATED_GPS",
        )
        db.add(reading)

        # Trigger events on movement transitions
        if is_stop and not has_stopped:
            has_stopped = True
            db.add(TrackingEvent(
                tracking_session_id=session.id,
                gps_device_id=device.id,
                event_type="STATIONARY_DETECTED",
                latitude=wp["lat"],
                longitude=wp["lng"],
                location_name=wp["name"],
                event_details={"speed": 0.0, "stationary_since": point_time.isoformat()},
                occurred_at=point_time,
            ))
        elif not is_stop and has_stopped:
            has_stopped = False
            db.add(TrackingEvent(
                tracking_session_id=session.id,
                gps_device_id=device.id,
                event_type="MOVEMENT_RESUMED",
                latitude=wp["lat"],
                longitude=wp["lng"],
                location_name=wp["name"],
                event_details={"speed": wp.get("speed_kmh", 40.0)},
                occurred_at=point_time,
            ))

        prev_lat, prev_lng = wp["lat"], wp["lng"]

    # Update session latest metrics based on the final historical point
    last_wp = waypoints[min(num_points - 1, len(waypoints) - 1)]
    session.last_latitude = last_wp["lat"]
    session.last_longitude = last_wp["lng"]
    session.last_location_name = last_wp["name"]
    session.last_location_updated_at = now - timedelta(seconds=5)
    session.total_distance_km = round(total_dist, 2)
    session.current_speed_kmh = 0.0 if has_stopped else float(last_wp.get("speed_kmh", 35.0))
    session.movement_status = "STATIONARY" if session.current_speed_kmh == 0 else "MOVING"
    session.started_at = start_time

    await db.flush()


async def run_seeder(
    reset: bool = False,
    historical_only: bool = False,
    no_history: bool = False,
) -> None:
    """Main seeder entrypoint."""
    # Environment safety check
    env = getattr(settings, "APP_ENV", "development").lower()
    if env == "production":
        raise RuntimeError("GPS Seeder is blocked in production environment.")

    async with AsyncSessionLocal() as db:
        try:
            if reset:
                await reset_demo_gps(db)

            # 1. Seed Scenarios
            scenarios = await seed_scenarios(db)

            # 2. Owner & Assets
            owner = await find_or_create_owner(db)
            mappings = await map_assets_to_devices(db, owner.id)

            # 3. Seed Devices, Sessions, and Simulation States
            for m in mappings:
                scenario = scenarios.get(m["scenario"]) or next(iter(scenarios.values()))
                start_wp = scenario.waypoints[0]

                # Device
                device = await db.scalar(
                    select(GPSDevice).where(GPSDevice.device_code == m["code"])
                )
                if not device:
                    device = GPSDevice(
                        device_code=m["code"],
                        serial_number=m["sn"],
                        device_type="SIMULATED",
                        asset_id=m["product"].id,
                        owner_id=owner.id,
                        device_status="ONLINE",
                        tracking_enabled=True,
                        data_source="SIMULATED_GPS",
                        last_communication_at=datetime.now(timezone.utc),
                    )
                    db.add(device)
                    await db.flush()

                # Session
                session = await db.scalar(
                    select(TrackingSession).where(TrackingSession.gps_device_id == device.id)
                )
                if not session:
                    session = TrackingSession(
                        booking_id=m["booking"].id if m["booking"] else None,
                        asset_id=m["product"].id,
                        gps_device_id=device.id,
                        owner_id=owner.id,
                        renter_id=m["booking"].renter_id if m["booking"] else None,
                        session_status="COMPLETED" if m["scenario"] == "COMPLETED_HISTORICAL_SESSION" else "ACTIVE",
                        tracking_source="SIMULATED_GPS",
                        started_at=datetime.now(timezone.utc) - timedelta(minutes=45),
                        starting_latitude=start_wp["lat"],
                        starting_longitude=start_wp["lng"],
                        start_location_name=start_wp["name"],
                        last_latitude=start_wp["lat"],
                        last_longitude=start_wp["lng"],
                        last_location_name=start_wp["name"],
                        last_location_updated_at=datetime.now(timezone.utc),
                        total_distance_km=0.0,
                        current_speed_kmh=0.0,
                        current_heading=0.0,
                        heading_cardinal="N",
                        movement_status="STATIONARY",
                        battery_pct=96,
                        signal_status="EXCELLENT",
                    )
                    db.add(session)
                    await db.flush()

                # Simulation State
                sim_state = await db.scalar(
                    select(SimulationState).where(SimulationState.device_id == device.id)
                )
                if not sim_state:
                    sim_state = SimulationState(
                        device_id=device.id,
                        scenario_id=scenario.id,
                        current_waypoint_index=0,
                        sub_step_fraction=0.0,
                        speed_multiplier=1.0,
                        movement_mode="realistic",
                        is_running=session.session_status == "ACTIVE",
                        cycle_tick=0,
                        stop_hold_ticks=0,
                        stationary_duration_seconds=0,
                        last_tick_at=datetime.now(timezone.utc),
                    )
                    db.add(sim_state)
                    await db.flush()

                # 4. Seed Historical Telemetry
                if not no_history:
                    existing_readings = await db.scalar(
                        select(GPSReading.id).where(GPSReading.tracking_session_id == session.id).limit(1)
                    )
                    if not existing_readings or historical_only or reset:
                        await seed_historical_telemetry(db, session, device, scenario)

            await db.commit()
            logger.info("GPS Tracking Seeder completed successfully!")
            print("Successfully seeded GPS Tracking devices, scenarios, sessions, and telemetry!")
        except Exception as exc:
            await db.rollback()
            logger.error("GPS Seeder error", error=str(exc))
            raise


def main():
    parser = argparse.ArgumentParser(description="RentHub GPS Tracking Database Seeder")
    parser.add_argument("--reset", action="store_true", help="Reset and re-seed demo GPS tracking data")
    parser.add_argument("--historical-only", action="store_true", help="Re-seed historical telemetry only")
    parser.add_argument("--no-history", action="store_true", help="Seed devices and sessions without historical points")
    args = parser.parse_args()

    asyncio.run(run_seeder(
        reset=args.reset,
        historical_only=args.historical_only,
        no_history=args.no_history,
    ))


if __name__ == "__main__":
    main()
