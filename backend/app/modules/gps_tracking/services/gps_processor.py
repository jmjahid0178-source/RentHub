"""
RentHub — GPS Processor Service
Processes incoming GPS telemetry, maintains session movement states, calculates distances,
detects status transitions (stationary vs moving vs signal loss), and broadcasts live WebSocket updates.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.database.base import utcnow
from app.modules.gps_tracking.models.gps_reading import GPSReading
from app.modules.gps_tracking.models.tracking_event import TrackingEvent
from app.modules.gps_tracking.models.tracking_session import TrackingSession
from app.modules.gps_tracking.services.geo_utils import (
    calculate_bearing,
    get_heading_cardinal,
    haversine_distance,
    resolve_dhaka_landmark,
)
from app.websocket.manager import ws_manager

logger = logging.getLogger(__name__)


class GPSProcessor:
    @staticmethod
    async def process_reading(
        db: AsyncSession,
        session: TrackingSession,
        reading: GPSReading,
        device_code: Optional[str] = None,
    ) -> TrackingSession:
        """
        Process a new validated GPS reading for a tracking session.
        Applies calculations, detects transitions, updates session stats,
        and broadcasts live telemetry to the item owner.
        """
        now = reading.recorded_at or utcnow()

        # Resolve landmark if not present
        if not reading.location_name:
            reading.location_name = resolve_dhaka_landmark(
                float(reading.latitude), float(reading.longitude)
            )

        # Distance calculation
        last_lat = float(session.last_latitude)
        last_lng = float(session.last_longitude)
        curr_lat = float(reading.latitude)
        curr_lng = float(reading.longitude)

        distance_delta_km = haversine_distance(last_lat, last_lng, curr_lat, curr_lng)
        # Filter micro-jitter (< 3 meters) from distance accumulation
        if distance_delta_km >= 0.003:
            session.total_distance_km = float(session.total_distance_km) + distance_delta_km

        # Heading calculation fallback if device sends 0 bearing while moving
        curr_heading = float(reading.heading)
        if curr_heading == 0.0 and distance_delta_km >= 0.005:
            curr_heading = calculate_bearing(last_lat, last_lng, curr_lat, curr_lng)
            reading.heading = curr_heading

        cardinal = get_heading_cardinal(curr_heading)

        # Movement status determination
        # Speed threshold: < 2.5 km/h is STATIONARY
        prev_status = session.movement_status
        new_status: str

        if reading.signal_status == "NO_SIGNAL":
            new_status = "GPS_SIGNAL_LOST"
        elif float(reading.speed_kmh) < 2.5:
            new_status = "STATIONARY"
        else:
            new_status = "MOVING"

        # Check for state transitions and record TrackingEvents
        events_to_create = []

        if prev_status != new_status:
            if new_status == "STATIONARY":
                session.stationary_since = now
                events_to_create.append(
                    TrackingEvent(
                        tracking_session_id=session.id,
                        gps_device_id=reading.gps_device_id,
                        event_type="STATIONARY_DETECTED",
                        latitude=reading.latitude,
                        longitude=reading.longitude,
                        location_name=reading.location_name,
                        occurred_at=now,
                        event_details={
                            "reason": "Speed dropped below 2.5 km/h",
                            "speed_kmh": float(reading.speed_kmh),
                        },
                    )
                )
            elif new_status == "MOVING":
                event_type = "MOVEMENT_RESUMED" if prev_status == "STATIONARY" else "MOVEMENT_DETECTED"
                session.stationary_since = None
                session.stationary_duration_seconds = 0
                events_to_create.append(
                    TrackingEvent(
                        tracking_session_id=session.id,
                        gps_device_id=reading.gps_device_id,
                        event_type=event_type,
                        latitude=reading.latitude,
                        longitude=reading.longitude,
                        location_name=reading.location_name,
                        occurred_at=now,
                        event_details={
                            "speed_kmh": float(reading.speed_kmh),
                            "heading": curr_heading,
                        },
                    )
                )
            elif new_status == "GPS_SIGNAL_LOST":
                events_to_create.append(
                    TrackingEvent(
                        tracking_session_id=session.id,
                        gps_device_id=reading.gps_device_id,
                        event_type="GPS_SIGNAL_LOST",
                        latitude=reading.latitude,
                        longitude=reading.longitude,
                        location_name=reading.location_name,
                        occurred_at=now,
                        event_details={"reason": "Weak or blocked satellite signal"},
                    )
                )

            # Signal recovery check
            if prev_status == "GPS_SIGNAL_LOST" and new_status != "GPS_SIGNAL_LOST":
                events_to_create.append(
                    TrackingEvent(
                        tracking_session_id=session.id,
                        gps_device_id=reading.gps_device_id,
                        event_type="GPS_SIGNAL_RECOVERED",
                        latitude=reading.latitude,
                        longitude=reading.longitude,
                        location_name=reading.location_name,
                        occurred_at=now,
                        event_details={"signal_status": reading.signal_status},
                    )
                )
        else:
            # Maintained stationary state: update duration
            if new_status == "STATIONARY" and session.stationary_since:
                delta_sec = (now - session.stationary_since).total_seconds()
                session.stationary_duration_seconds = max(0, int(delta_sec))

        # Persist generated events
        for event in events_to_create:
            db.add(event)

        # Update session coordinates and latest telemetry
        session.last_latitude = reading.latitude
        session.last_longitude = reading.longitude
        session.last_location_name = reading.location_name
        session.last_location_updated_at = now
        session.current_speed_kmh = reading.speed_kmh
        session.current_heading = curr_heading
        session.heading_cardinal = cardinal
        session.movement_status = new_status
        session.battery_pct = reading.battery_pct
        session.signal_status = reading.signal_status

        await db.flush()

        # Broadcast real-time update to owner via WebSocket
        try:
            ws_payload = {
                "type": "gps_telemetry",
                "session_id": str(session.id),
                "device_code": device_code or "",
                "asset_id": str(session.asset_id),
                "latitude": float(session.last_latitude),
                "longitude": float(session.last_longitude),
                "location_name": session.last_location_name,
                "speed_kmh": float(session.current_speed_kmh),
                "heading": float(session.current_heading),
                "heading_cardinal": session.heading_cardinal,
                "movement_status": session.movement_status,
                "stationary_duration_seconds": session.stationary_duration_seconds,
                "total_distance_km": round(float(session.total_distance_km), 2),
                "battery_pct": session.battery_pct,
                "signal_status": session.signal_status,
                "recorded_at": now.isoformat(),
            }
            await ws_manager.broadcast_to_user(session.owner_id, ws_payload)
        except Exception as e:
            logger.warning(f"Failed to broadcast WebSocket telemetry to owner {session.owner_id}: {e}")

        return session


gps_processor = GPSProcessor()
