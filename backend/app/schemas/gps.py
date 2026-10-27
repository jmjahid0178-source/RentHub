from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class GpsTelemetryLogOut(BaseModel):
    id: UUID
    session_id: UUID
    booking_id: UUID
    latitude: float
    longitude: float
    speed_kmh: float
    heading_deg: float
    battery_pct: int
    event_type: str
    is_outside_geofence: bool
    recorded_at: datetime

    class Config:
        from_attributes = True


class GpsTrackingSessionOut(BaseModel):
    id: UUID
    booking_id: UUID
    product_id: UUID
    owner_id: UUID
    tracker_id: str
    status: str
    simulation_scenario: str
    simulation_speed: int
    origin_lat: float
    origin_lng: float
    geofence_radius_km: float
    current_lat: float
    current_lng: float
    speed_kmh: float
    heading_deg: float
    battery_pct: int
    signal_strength: str
    is_outside_geofence: bool
    total_distance_km: float
    waypoint_index: int
    route_waypoints: list[list[float]] = []
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    last_ping_at: Optional[datetime] = None

    # Enriched context for fleet cards / maps
    product_title: Optional[str] = None
    product_image: Optional[str] = None
    product_city: Optional[str] = None
    renter_name: Optional[str] = None
    booking_status: Optional[str] = None
    gps_fee_rate: float = 0.0
    gps_fee_amount: float = 0.0

    class Config:
        from_attributes = True


class GpsSessionDetailOut(BaseModel):
    session: GpsTrackingSessionOut
    logs: list[GpsTelemetryLogOut] = []


class GpsSimulationControlRequest(BaseModel):
    action: Literal["start", "pause", "resume", "reset", "step"] = "start"
    scenario: Optional[Literal["city_transit", "highway", "stationary", "geofence_breach"]] = None
    speed_multiplier: Optional[int] = Field(default=None, ge=1, le=10)


class GpsTelemetryIngestRequest(BaseModel):
    """Hardware-ready telemetry ingestion payload for real GPS tracker webhooks."""
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    speed_kmh: float = Field(default=0.0, ge=0.0, le=300.0)
    heading_deg: float = Field(default=0.0, ge=0.0, le=360.0)
    battery_pct: int = Field(default=100, ge=0, le=100)
    event_type: str = "ping"
