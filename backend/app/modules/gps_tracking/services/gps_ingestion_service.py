"""
RentHub — GPS Ingestion Service
Unified ingestion gateway for simulated telemetry and physical GPS hardware webhooks.
Validates credentials/device state, records append-only readings to database,
and invokes the processor.
"""

from __future__ import annotations

import logging
from typing import Tuple
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database.base import utcnow
from app.modules.gps_tracking.models.gps_device import GPSDevice
from app.modules.gps_tracking.models.gps_reading import GPSReading
from app.modules.gps_tracking.models.tracking_session import TrackingSession
from app.modules.gps_tracking.schemas.gps_telemetry import GPSTelemetryIngest
from app.modules.gps_tracking.services.gps_processor import gps_processor

logger = logging.getLogger(__name__)


class GPSIngestionService:
    @staticmethod
    async def ingest_telemetry(
        db: AsyncSession,
        telemetry: GPSTelemetryIngest,
    ) -> Tuple[GPSReading, TrackingSession]:
        """
        Ingest telemetry point from device (simulated or real).
        Appends to gps_readings table and updates tracking session state.
        """
        # 1. Device lookup
        stmt = (
            select(GPSDevice)
            .where(GPSDevice.device_code == telemetry.device_code)
            .options(selectinload(GPSDevice.tracking_sessions))
        )
        res = await db.execute(stmt)
        device = res.scalar_one_or_none()

        if not device:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"GPS device '{telemetry.device_code}' not recognized.",
            )

        if not device.tracking_enabled:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Tracking is disabled for device '{device.device_code}'.",
            )

        # 2. Find active tracking session for this device
        session_stmt = (
            select(TrackingSession)
            .where(
                TrackingSession.gps_device_id == device.id,
                TrackingSession.session_status == "ACTIVE",
            )
            .order_by(TrackingSession.created_at.desc())
        )
        session_res = await db.execute(session_stmt)
        session = session_res.scalar_one_or_none()

        if not session:
            # Check if any session exists (e.g. paused)
            fallback_stmt = (
                select(TrackingSession)
                .where(TrackingSession.gps_device_id == device.id)
                .order_by(TrackingSession.created_at.desc())
            )
            fallback_res = await db.execute(fallback_stmt)
            session = fallback_res.scalar_one_or_none()

            if not session:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"No tracking session found for device '{device.device_code}'.",
                )

        # 3. Create append-only GPSReading record in DB
        recorded_at = telemetry.recorded_at or utcnow()
        reading = GPSReading(
            gps_device_id=device.id,
            tracking_session_id=session.id,
            asset_id=device.asset_id,
            latitude=telemetry.latitude,
            longitude=telemetry.longitude,
            location_name=telemetry.location_name,
            speed_kmh=telemetry.speed_kmh,
            heading=telemetry.heading,
            accuracy_meters=telemetry.accuracy_meters,
            altitude_meters=telemetry.altitude_meters,
            ignition_status=telemetry.ignition_status,
            signal_status=telemetry.signal_status,
            battery_pct=telemetry.battery_pct,
            recorded_at=recorded_at,
        )
        db.add(reading)

        # 4. Update device last seen
        device.last_communication_at = recorded_at
        device.device_status = "ONLINE"

        await db.flush()

        # 5. Process state updates, distance, and live socket dispatch
        session = await gps_processor.process_reading(
            db=db,
            session=session,
            reading=reading,
            device_code=device.device_code,
        )

        return reading, session


gps_ingestion_service = GPSIngestionService()
