"""
RentHub — GPS Simulation Engine
Drives realistic telemetry progression from database-backed scenarios and states.
Respects 80/20 movement duty cycles (vehicles vs non-vehicles), smooth route interpolation,
simulated stops, and signal loss recovery.
"""

from __future__ import annotations

import logging
import random
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database.base import utcnow
from app.modules.gps_tracking.models.gps_device import GPSDevice
from app.modules.gps_tracking.models.simulation_scenario import SimulationScenario
from app.modules.gps_tracking.models.simulation_state import SimulationState
from app.modules.gps_tracking.models.tracking_session import TrackingSession
from app.modules.gps_tracking.schemas.gps_telemetry import GPSTelemetryIngest
from app.modules.gps_tracking.services.geo_utils import calculate_bearing, resolve_dhaka_landmark
from app.modules.gps_tracking.services.gps_ingestion_service import gps_ingestion_service

logger = logging.getLogger(__name__)


class GPSSimulator:
    """
    Simulation engine responsible for executing discrete movement ticks for all active simulated devices.
    """

    @staticmethod
    async def tick_device(
        db: AsyncSession,
        state: SimulationState,
    ) -> Optional[GPSTelemetryIngest]:
        """
        Calculates next coordinate step for one simulated device, ingests telemetry,
        and saves updated state to DB.
        """
        if not state.is_running:
            return None

        device: GPSDevice = state.device
        scenario: SimulationScenario = state.scenario

        if not device or not device.tracking_enabled or not scenario or not scenario.waypoints:
            return None

        waypoints: List[Dict[str, Any]] = scenario.waypoints
        num_waypoints = len(waypoints)
        if num_waypoints == 0:
            return None

        # Determine category type: vehicle vs non-vehicle duty cycle
        cat = (scenario.category or "").lower()
        is_vehicle = cat in ("vehicles", "cars", "motorcycles", "bike")

        # 10-tick cycle:
        # Vehicles: 80% moving (ticks 0-7), 20% stopped (ticks 8-9)
        # Non-vehicles: 80% stopped (ticks 0-7), 20% moving/transit (ticks 8-9)
        cycle_tick = state.cycle_tick % 10
        is_stopped_tick = False

        if "STATIONARY" in (scenario.id or "").upper():
            is_stopped_tick = True
        elif is_vehicle:
            # Vehicles stop during ticks 8-9
            if cycle_tick in (8, 9):
                is_stopped_tick = True
        else:
            # Non-vehicles are stationary during ticks 0-7, in transit on 8-9
            if cycle_tick < 8:
                is_stopped_tick = True

        # Check explicit scenario stops (e.g. White Hall convention stop)
        stops = scenario.stops_along_way or []
        for stop in stops:
            if stop.get("waypoint_index") == state.current_waypoint_index:
                stop_duration = stop.get("duration_ticks", 5)
                if state.stop_hold_ticks < stop_duration:
                    is_stopped_tick = True
                    state.stop_hold_ticks += 1
                else:
                    # Released from explicit stop
                    pass

        # Check signal loss segment
        signal_status = "EXCELLENT"
        loss_seg = scenario.signal_loss_segment
        if loss_seg:
            start_loss = loss_seg.get("start_waypoint_index", -1)
            end_loss = loss_seg.get("end_waypoint_index", -1)
            if start_loss <= state.current_waypoint_index <= end_loss:
                signal_status = "NO_SIGNAL"

        # Current waypoint pair
        idx_a = state.current_waypoint_index % num_waypoints
        idx_b = (idx_a + 1) % num_waypoints

        wp_a = waypoints[idx_a]
        wp_b = waypoints[idx_b]

        fraction = float(state.sub_step_fraction)

        if is_stopped_tick or num_waypoints <= 1:
            # Stationary state: coordinates stay at current position
            curr_lat = float(wp_a["lat"]) + ((float(wp_b["lat"]) - float(wp_a["lat"])) * fraction)
            curr_lng = float(wp_a["lng"]) + ((float(wp_b["lng"]) - float(wp_a["lng"])) * fraction)
            curr_speed = 0.0
            heading = calculate_bearing(float(wp_a["lat"]), float(wp_a["lng"]), float(wp_b["lat"]), float(wp_b["lng"]))
            location_name = wp_a.get("name") or resolve_dhaka_landmark(curr_lat, curr_lng)
        else:
            # Moving state: advance sub_step_fraction smoothly
            step_size = 0.12 * float(state.speed_multiplier)  # smooth slow advancement
            fraction += step_size

            if fraction >= 1.0:
                fraction = 0.0
                state.current_waypoint_index = (state.current_waypoint_index + 1) % num_waypoints
                state.stop_hold_ticks = 0  # reset any stop hold for next node
                idx_a = state.current_waypoint_index
                idx_b = (idx_a + 1) % num_waypoints
                wp_a = waypoints[idx_a]
                wp_b = waypoints[idx_b]

            curr_lat = float(wp_a["lat"]) + ((float(wp_b["lat"]) - float(wp_a["lat"])) * fraction)
            curr_lng = float(wp_a["lng"]) + ((float(wp_b["lng"]) - float(wp_a["lng"])) * fraction)

            base_speed = float(wp_a.get("speed_kmh", scenario.default_speed_kmh or 35.0))
            if base_speed <= 0:
                base_speed = float(scenario.default_speed_kmh or 35.0)

            # Realistic speed jitter (+- 3 km/h)
            speed_jitter = random.uniform(-2.5, 2.5)
            curr_speed = max(5.0, round(base_speed * float(state.speed_multiplier) + speed_jitter, 1))
            heading = calculate_bearing(float(wp_a["lat"]), float(wp_a["lng"]), float(wp_b["lat"]), float(wp_b["lng"]))
            location_name = wp_a.get("name") or resolve_dhaka_landmark(curr_lat, curr_lng)

        state.sub_step_fraction = round(fraction, 4)
        state.cycle_tick = (state.cycle_tick + 1) % 1000000
        now = utcnow()
        state.last_tick_at = now

        # Compute battery slow drain (98% down to 85%)
        battery_pct = max(20, 100 - (state.cycle_tick // 40))

        # Build telemetry payload
        telemetry = GPSTelemetryIngest(
            device_code=device.device_code,
            latitude=round(curr_lat, 6),
            longitude=round(curr_lng, 6),
            speed_kmh=curr_speed,
            heading=heading,
            accuracy_meters=4.5 if signal_status != "NO_SIGNAL" else 150.0,
            battery_pct=battery_pct,
            signal_status=signal_status,
            recorded_at=now,
            location_name=location_name,
            data_source="SIMULATED_GPS",
        )

        # Ingest telemetry into database and processor
        await gps_ingestion_service.ingest_telemetry(db, telemetry)

        return telemetry

    @staticmethod
    async def tick_all_simulated_devices(db: AsyncSession) -> int:
        """
        Advances one step for every active simulated device with an active session.
        """
        stmt = (
            select(SimulationState)
            .join(SimulationState.device)
            .options(
                selectinload(SimulationState.device),
                selectinload(SimulationState.scenario),
            )
            .where(
                SimulationState.is_running.is_(True),
                GPSDevice.tracking_enabled.is_(True),
            )
        )
        res = await db.execute(stmt)
        states = res.scalars().all()

        ticked_count = 0
        for state in states:
            try:
                result = await GPSSimulator.tick_device(db, state)
                if result:
                    ticked_count += 1
            except Exception as e:
                logger.error(f"Error ticking simulation for device {state.device_id}: {e}", exc_info=True)

        await db.commit()
        return ticked_count

    @staticmethod
    async def control_device_simulation(
        db: AsyncSession,
        device_code: str,
        action: str,
        scenario_id: Optional[str] = None,
        speed_multiplier: Optional[float] = None,
        reset_to_start: bool = False,
    ) -> SimulationState:
        """
        Controls simulation state for a specific device: pause, resume, reset, set speed or scenario.
        """
        stmt = (
            select(SimulationState)
            .join(SimulationState.device)
            .options(
                selectinload(SimulationState.device),
                selectinload(SimulationState.scenario),
            )
            .where(GPSDevice.device_code == device_code)
        )
        res = await db.execute(stmt)
        state = res.scalar_one_or_none()

        if not state:
            # Create a default simulation state if device exists
            dev_stmt = select(GPSDevice).where(GPSDevice.device_code == device_code)
            dev_res = await db.execute(dev_stmt)
            device = dev_res.scalar_one_or_none()
            if not device:
                raise ValueError(f"Device {device_code} not found")

            # Default scenario
            scen_stmt = select(SimulationScenario).limit(1)
            scen_res = await db.execute(scen_stmt)
            default_scen = scen_res.scalar_one_or_none()
            if not default_scen:
                raise ValueError("No simulation scenarios exist in database")

            state = SimulationState(
                device_id=device.id,
                scenario_id=default_scen.id,
                is_running=True,
                current_waypoint_index=0,
                sub_step_fraction=0.0,
                speed_multiplier=1.0,
            )
            db.add(state)
            await db.flush()

        action = action.lower()
        if action in ("pause", "stop"):
            state.is_running = False
        elif action in ("resume", "start"):
            state.is_running = True
        elif action == "reset":
            state.current_waypoint_index = 0
            state.sub_step_fraction = 0.0
            state.cycle_tick = 0
            state.stop_hold_ticks = 0
            state.stationary_duration_seconds = 0
            state.is_running = True

            # Also reset session latest coords to start coords if reset_to_start is True
            session_stmt = (
                select(TrackingSession)
                .where(
                    TrackingSession.gps_device_id == state.device_id,
                    TrackingSession.session_status == "ACTIVE",
                )
            )
            s_res = await db.execute(session_stmt)
            session = s_res.scalar_one_or_none()
            if session:
                session.last_latitude = session.starting_latitude
                session.last_longitude = session.starting_longitude
                session.last_location_name = session.start_location_name
                session.current_speed_kmh = 0.0
                session.movement_status = "STATIONARY"
                session.stationary_duration_seconds = 0

        elif action == "set_scenario" and scenario_id:
            # Verify scenario exists
            sc_stmt = select(SimulationScenario).where(
                (SimulationScenario.id == scenario_id) | (SimulationScenario.name.ilike(f"%{scenario_id}%"))
            )
            sc_res = await db.execute(sc_stmt)
            new_scenario = sc_res.scalar_one_or_none()
            if new_scenario:
                state.scenario_id = new_scenario.id
                state.current_waypoint_index = 0
                state.sub_step_fraction = 0.0
                state.stop_hold_ticks = 0

        elif action == "set_speed" and speed_multiplier is not None:
            state.speed_multiplier = float(speed_multiplier)

        if speed_multiplier is not None and action != "set_speed":
            state.speed_multiplier = float(speed_multiplier)

        await db.commit()
        return state


gps_simulator = GPSSimulator()
