"""
RentHub — GPS Asset Tracking & Simulation Endpoints
Full database-driven API for Owner Mode live tracking, historical breadcrumb playback,
event timelines, simulation control, and physical GPS hardware ingestion.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.auth.dependencies import get_current_user
from app.database.session import get_db
from app.models.booking import Booking
from app.models.product import Product
from app.models.user import User
from app.modules.gps_tracking.models.gps_device import GPSDevice
from app.modules.gps_tracking.models.gps_reading import GPSReading
from app.modules.gps_tracking.models.simulation_scenario import SimulationScenario
from app.modules.gps_tracking.models.simulation_state import SimulationState
from app.modules.gps_tracking.models.tracking_event import TrackingEvent
from app.modules.gps_tracking.models.tracking_session import TrackingSession
from app.modules.gps_tracking.schemas.gps_telemetry import GPSTelemetryIngest
from app.modules.gps_tracking.schemas.simulation import (
    SimulationControlRequest,
    SimulationScenarioResponse,
    SimulationStateResponse,
    SimulationSystemStatusResponse,
)
from app.modules.gps_tracking.schemas.tracking import (
    GPSReadingResponse,
    TrackingEventResponse,
    TrackingHistoryResponse,
    TrackingSessionResponse,
)
from app.modules.gps_tracking.services.gps_ingestion_service import gps_ingestion_service
from app.modules.gps_tracking.services.gps_simulator import gps_simulator

logger = logging.getLogger(__name__)

router = APIRouter()


def _is_admin(user: User) -> bool:
    return getattr(user, "primary_role", "") == "admin" or "admin" in (getattr(user, "role_names", []) or [])


def _serialize_session_response(session: TrackingSession) -> TrackingSessionResponse:
    product = session.asset
    img_url = None
    if product and getattr(product, "images", None):
        img_url = next((i.url for i in product.images if getattr(i, "is_primary", False)), None)
        if not img_url and len(product.images) > 0:
            img_url = product.images[0].url

    renter_name = None
    renter_email = None
    if session.renter:
        first = session.renter.first_name or ""
        last = session.renter.last_name or ""
        renter_name = f"{first} {last}".strip() or session.renter.email
        renter_email = session.renter.email

    booking = session.booking
    booking_status = booking.status if booking else "CONFIRMED"
    rental_start = getattr(booking, "start_date", None)
    rental_end = getattr(booking, "end_date", None)

    category_name = None
    if product and getattr(product, "category", None):
        category_name = product.category.name if hasattr(product.category, "name") else str(product.category)
    elif product and getattr(product, "category_id", None):
        category_name = str(product.category_id)

    return TrackingSessionResponse(
        id=session.id,
        booking_id=session.booking_id,
        asset_id=session.asset_id,
        gps_device_id=session.gps_device_id,
        owner_id=session.owner_id,
        renter_id=session.renter_id,
        session_status=session.session_status,
        tracking_source=session.tracking_source,
        started_at=session.started_at,
        ended_at=session.ended_at,
        starting_latitude=float(session.starting_latitude),
        starting_longitude=float(session.starting_longitude),
        start_location_name=session.start_location_name,
        last_latitude=float(session.last_latitude),
        last_longitude=float(session.last_longitude),
        last_location_name=session.last_location_name,
        last_location_updated_at=session.last_location_updated_at,
        total_distance_km=float(session.total_distance_km),
        current_speed_kmh=float(session.current_speed_kmh),
        current_heading=float(session.current_heading),
        heading_cardinal=session.heading_cardinal,
        movement_status=session.movement_status,
        stationary_since=session.stationary_since,
        stationary_duration_seconds=session.stationary_duration_seconds,
        signal_status=session.signal_status,
        battery_pct=session.battery_pct,
        device_code=session.device.device_code if session.device else None,
        device_type=session.device.device_type if session.device else None,
        asset_title=product.title if product else "Rented Asset",
        asset_category=category_name or "Vehicle",
        asset_image=img_url,
        renter_name=renter_name,
        renter_email=renter_email,
        booking_status=booking_status,
        rental_start_date=rental_start,
        rental_end_date=rental_end,
    )


# ─── 1. Tracking Sessions ──────────────────────────────────────────────────

@router.get("/sessions", response_model=List[TrackingSessionResponse])
async def list_owner_tracking_sessions(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    List all tracking sessions for the current owner.
    Platform admins see all active sessions.
    """
    query = (
        select(TrackingSession)
        .options(
            selectinload(TrackingSession.device),
            selectinload(TrackingSession.asset).selectinload(Product.images),
            selectinload(TrackingSession.asset).selectinload(Product.category),
            selectinload(TrackingSession.renter),
            selectinload(TrackingSession.booking),
        )
        .order_by(TrackingSession.created_at.desc())
    )

    if not _is_admin(current_user):
        query = query.where(TrackingSession.owner_id == current_user.id)

    res = await db.execute(query)
    sessions = res.scalars().all()

    return [_serialize_session_response(s) for s in sessions]


@router.get("/sessions/{session_id}", response_model=TrackingSessionResponse)
async def get_tracking_session_detail(
    session_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get single tracking session state with live telemetry."""
    stmt = (
        select(TrackingSession)
        .options(
            selectinload(TrackingSession.device),
            selectinload(TrackingSession.asset).selectinload(Product.images),
            selectinload(TrackingSession.asset).selectinload(Product.category),
            selectinload(TrackingSession.renter),
            selectinload(TrackingSession.booking),
        )
        .where(TrackingSession.id == session_id)
    )
    res = await db.execute(stmt)
    session = res.scalar_one_or_none()

    if not session:
        raise HTTPException(status_code=404, detail="Tracking session not found")

    if not _is_admin(current_user) and session.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Unauthorized to view this tracking session")

    return _serialize_session_response(session)


@router.get("/sessions/{session_id}/latest")
async def get_session_latest_location(
    session_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Fast polling endpoint for single latest coordinates and telemetry state."""
    stmt = (
        select(TrackingSession)
        .options(selectinload(TrackingSession.device))
        .where(TrackingSession.id == session_id)
    )
    res = await db.execute(stmt)
    session = res.scalar_one_or_none()

    if not session:
        raise HTTPException(status_code=404, detail="Tracking session not found")

    if not _is_admin(current_user) and session.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Unauthorized")

    return {
        "session_id": str(session.id),
        "device_code": session.device.device_code if session.device else None,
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
        "updated_at": session.last_location_updated_at.isoformat() if session.last_location_updated_at else None,
    }


# ─── 2. Historical Breadcrumb Trail ─────────────────────────────────────────

@router.get("/sessions/{session_id}/history", response_model=TrackingHistoryResponse)
async def get_session_breadcrumb_history(
    session_id: UUID,
    limit: int = Query(300, ge=1, le=1000),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Returns the real recorded breadcrumb trail (actual historical gps_readings).
    IMPORTANT PRIVACY CONSTRAINT: Never exposes future planned route or destination.
    Readings are sorted chronologically from start to latest.
    """
    s_stmt = select(TrackingSession).where(TrackingSession.id == session_id)
    s_res = await db.execute(s_stmt)
    session = s_res.scalar_one_or_none()

    if not session:
        raise HTTPException(status_code=404, detail="Tracking session not found")

    if not _is_admin(current_user) and session.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Unauthorized")

    readings_stmt = (
        select(GPSReading)
        .where(GPSReading.tracking_session_id == session_id)
        .order_by(GPSReading.recorded_at.asc())
        .limit(limit)
    )
    r_res = await db.execute(readings_stmt)
    readings = r_res.scalars().all()

    return TrackingHistoryResponse(
        session_id=session.id,
        total_points=len(readings),
        total_distance_km=round(float(session.total_distance_km), 2),
        readings=[GPSReadingResponse.model_validate(r) for r in readings],
    )


# ─── 3. Event Timeline ─────────────────────────────────────────────────────

@router.get("/sessions/{session_id}/events", response_model=List[TrackingEventResponse])
async def get_session_events_timeline(
    session_id: UUID,
    limit: int = Query(50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Returns detected status change events (movement started, stationary detected, signal loss, etc.)."""
    s_stmt = select(TrackingSession).where(TrackingSession.id == session_id)
    s_res = await db.execute(s_stmt)
    session = s_res.scalar_one_or_none()

    if not session:
        raise HTTPException(status_code=404, detail="Tracking session not found")

    if not _is_admin(current_user) and session.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Unauthorized")

    events_stmt = (
        select(TrackingEvent)
        .where(TrackingEvent.tracking_session_id == session_id)
        .order_by(desc(TrackingEvent.occurred_at))
        .limit(limit)
    )
    e_res = await db.execute(events_stmt)
    events = e_res.scalars().all()

    return [TrackingEventResponse.model_validate(e) for e in events]


# ─── 4. Simulation Engine Controls ──────────────────────────────────────────

@router.get("/simulation/scenarios", response_model=List[SimulationScenarioResponse])
async def list_simulation_scenarios(
    db: AsyncSession = Depends(get_db),
):
    """Returns verified route scenarios configured in PostgreSQL."""
    stmt = select(SimulationScenario).where(SimulationScenario.is_enabled.is_(True))
    res = await db.execute(stmt)
    scenarios = res.scalars().all()
    return [SimulationScenarioResponse.model_validate(s) for s in scenarios]


@router.get("/simulation/status", response_model=SimulationSystemStatusResponse)
async def get_simulation_status(
    db: AsyncSession = Depends(get_db),
):
    """Returns global status of simulation engine and active simulated devices."""
    state_stmt = select(SimulationState).where(SimulationState.is_running.is_(True))
    s_res = await db.execute(state_stmt)
    active_states = s_res.scalars().all()

    scen_stmt = select(SimulationScenario)
    sc_res = await db.execute(scen_stmt)
    total_scenarios = len(sc_res.scalars().all())

    return SimulationSystemStatusResponse(
        worker_running=True,
        active_simulated_devices=len(active_states),
        total_scenarios=total_scenarios,
        system_time=datetime.now(timezone.utc),
    )


@router.post("/simulation/devices/{device_code}/control", response_model=SimulationStateResponse)
async def control_device_simulation(
    device_code: str,
    payload: SimulationControlRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Control simulation progression for a device:
    Actions: 'start', 'pause', 'resume', 'reset', 'set_scenario', 'set_speed'
    """
    try:
        updated_state = await gps_simulator.control_device_simulation(
            db=db,
            device_code=device_code,
            action=payload.action,
            scenario_id=payload.scenario_id,
            speed_multiplier=payload.speed_multiplier,
            reset_to_start=payload.reset_to_start or False,
        )
        return SimulationStateResponse.model_validate(updated_state)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/simulation/tick")
async def trigger_simulation_tick(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Manual step trigger to immediately advance simulation tick."""
    ticked = await gps_simulator.tick_all_simulated_devices(db)
    return {"status": "ok", "ticked_devices": ticked}


# ─── 5. Physical Hardware Ingestion Webhook ────────────────────────────────

@router.post("/webhook/{device_code}", status_code=status.HTTP_201_CREATED)
async def hardware_gps_webhook(
    device_code: str,
    payload: GPSTelemetryIngest,
    db: AsyncSession = Depends(get_db),
):
    """
    Universal hardware ingestion endpoint.
    Physical GPS trackers submit their telemetry payloads here via HTTP POST.
    Payload is validated, saved to gps_readings, and updates tracking session state.
    """
    if payload.device_code != device_code:
        payload.device_code = device_code

    payload.data_source = "HARDWARE_WEBHOOK"
    reading, session = await gps_ingestion_service.ingest_telemetry(db, payload)
    await db.commit()

    return {
        "status": "success",
        "reading_id": str(reading.id),
        "session_id": str(session.id),
        "movement_status": session.movement_status,
        "recorded_at": reading.recorded_at.isoformat() if reading.recorded_at else None,
    }
