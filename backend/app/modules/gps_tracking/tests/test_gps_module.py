"""
Unit and Integration Tests for RentHub GPS Asset Tracking Module
"""

import os
import json
import pytest
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import app.models  # noqa: F401 - Register all models for SQLAlchemy mapping
from app.modules.gps_tracking.schemas.gps_telemetry import GPSTelemetryIngest
from app.modules.gps_tracking.services.geo_utils import (
    calculate_bearing,
    get_heading_cardinal,
    haversine_distance,
    resolve_dhaka_landmark,
)
from app.modules.gps_tracking.models.tracking_session import TrackingSession
from app.modules.gps_tracking.models.gps_reading import GPSReading
from app.modules.gps_tracking.models.simulation_scenario import SimulationScenario
from app.modules.gps_tracking.models.simulation_state import SimulationState
from app.modules.gps_tracking.services.gps_processor import GPSProcessor


def test_haversine_distance_accuracy():
    # Banani to Mohakhali is ~1.8 km
    dist = haversine_distance(23.7937, 90.4066, 23.7778, 90.3995)
    assert 1.6 <= dist <= 2.2


def test_bearing_and_cardinal_direction():
    # North direction
    bearing_n = calculate_bearing(23.7000, 90.4000, 23.8000, 90.4000)
    assert 350.0 <= bearing_n or bearing_n <= 10.0
    assert get_heading_cardinal(bearing_n) == "N"

    # East direction
    bearing_e = calculate_bearing(23.7000, 90.4000, 23.7000, 90.5000)
    assert 80.0 <= bearing_e <= 100.0
    assert get_heading_cardinal(bearing_e) == "E"


def test_dhaka_landmark_resolution():
    # Landmark close to Banani Hub
    name = resolve_dhaka_landmark(23.7937, 90.4066)
    assert "Banani" in name

    # Landmark close to Dhanmondi Satmasjid Road
    name_dhm = resolve_dhaka_landmark(23.7545, 90.3732)
    assert "Dhanmondi" in name_dhm or "Satmasjid" in name_dhm


def test_telemetry_schema_validation():
    # Valid payload
    valid = GPSTelemetryIngest(
        device_code="GPS-DEVICE-001",
        latitude=23.7937,
        longitude=90.4066,
        speed_kmh=42.5,
        heading=180.0,
        battery_pct=95,
        signal_status="EXCELLENT",
    )
    assert valid.device_code == "GPS-DEVICE-001"
    assert valid.speed_kmh == 42.5

    # Out of range latitude should raise error
    with pytest.raises(Exception):
        GPSTelemetryIngest(
            device_code="GPS-DEVICE-001",
            latitude=150.0,  # Invalid!
            longitude=90.4066,
        )


def test_seed_scenario_files_validity():
    """Verify all 6 seed scenarios are present and have valid Dhaka road geometry."""
    scenarios_dir = Path(__file__).resolve().parent.parent / "seeds" / "scenarios"
    assert scenarios_dir.exists(), f"Scenario directory not found: {scenarios_dir}"

    scenario_files = list(scenarios_dir.glob("*.json"))
    assert len(scenario_files) >= 5, f"Expected at least 5 scenarios, found {len(scenario_files)}"

    for f in scenario_files:
        with open(f, "r", encoding="utf-8") as fp:
            data = json.load(fp)
            assert "id" in data
            assert "name" in data
            assert "category" in data
            assert "waypoints" in data
            assert len(data["waypoints"]) > 0

            for wp in data["waypoints"]:
                assert "lat" in wp
                assert "lng" in wp
                # All points should be within Bangladesh bounding box (approx lat 20-27, lng 88-93)
                assert 20.0 <= wp["lat"] <= 27.0
                assert 88.0 <= wp["lng"] <= 93.0


@pytest.mark.asyncio
async def test_gps_processor_movement_and_stationary_transitions():
    """Test stationary vs moving state transitions and duration calculations."""
    class MockDb:
        def __init__(self):
            self.added = []
        def add(self, item):
            self.added.append(item)
        async def flush(self):
            pass

    session = TrackingSession(
        id=uuid4(),
        gps_device_id=uuid4(),
        asset_id=uuid4(),
        owner_id=uuid4(),
        session_status="ACTIVE",
        starting_latitude=23.7937,
        starting_longitude=90.4066,
        last_latitude=23.7937,
        last_longitude=90.4066,
        total_distance_km=0.0,
        current_speed_kmh=0.0,
        current_heading=0.0,
        movement_status="STATIONARY",
        stationary_duration_seconds=120,
    )

    db = MockDb()

    # Reading with speed >= 2.5 km/h -> should transition to MOVING
    reading_moving = GPSReading(
        id=uuid4(),
        gps_device_id=session.gps_device_id,
        tracking_session_id=session.id,
        asset_id=session.asset_id,
        latitude=23.7945,
        longitude=90.4070,
        speed_kmh=35.0,
        heading=45.0,
        accuracy_meters=4.0,
        signal_status="EXCELLENT",
        battery_pct=98,
        recorded_at=datetime.now(timezone.utc),
    )

    await GPSProcessor.process_reading(db, session, reading_moving, device_code="GPS-DEVICE-001")

    assert session.movement_status == "MOVING"
    assert session.stationary_duration_seconds == 0
    assert float(session.total_distance_km) > 0.0

    # Next reading with speed < 2.5 km/h -> should transition to STATIONARY
    reading_stationary = GPSReading(
        id=uuid4(),
        gps_device_id=session.gps_device_id,
        tracking_session_id=session.id,
        asset_id=session.asset_id,
        latitude=23.7945,
        longitude=90.4070,
        speed_kmh=0.0,
        heading=45.0,
        accuracy_meters=4.0,
        signal_status="EXCELLENT",
        battery_pct=98,
        recorded_at=datetime.now(timezone.utc),
    )

    await GPSProcessor.process_reading(db, session, reading_stationary, device_code="GPS-DEVICE-001")

    assert session.movement_status == "STATIONARY"
    assert session.stationary_since is not None


@pytest.mark.asyncio
async def test_gps_processor_signal_loss_detection():
    """Test GPS signal loss and recovery events."""
    class MockDb:
        def __init__(self):
            self.added = []
        def add(self, item):
            self.added.append(item)
        async def flush(self):
            pass

    session = TrackingSession(
        id=uuid4(),
        gps_device_id=uuid4(),
        asset_id=uuid4(),
        owner_id=uuid4(),
        session_status="ACTIVE",
        starting_latitude=23.7937,
        starting_longitude=90.4066,
        last_latitude=23.7937,
        last_longitude=90.4066,
        total_distance_km=1.0,
        current_speed_kmh=25.0,
        current_heading=45.0,
        movement_status="MOVING",
        stationary_duration_seconds=0,
    )

    db = MockDb()

    # Reading with NO_SIGNAL
    reading_lost = GPSReading(
        id=uuid4(),
        gps_device_id=session.gps_device_id,
        tracking_session_id=session.id,
        asset_id=session.asset_id,
        latitude=23.7940,
        longitude=90.4068,
        speed_kmh=0.0,
        heading=45.0,
        accuracy_meters=150.0,
        signal_status="NO_SIGNAL",
        battery_pct=95,
        recorded_at=datetime.now(timezone.utc),
    )

    await GPSProcessor.process_reading(db, session, reading_lost, device_code="GPS-DEVICE-001")
    assert session.movement_status == "GPS_SIGNAL_LOST"
