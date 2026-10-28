"""
RentHub — GPS Tracking Schemas
Pydantic response and request models for Owner Mode GPS tracking endpoints.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class GPSReadingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    latitude: float
    longitude: float
    location_name: Optional[str] = None
    speed_kmh: float
    heading: float
    accuracy_meters: float
    altitude_meters: Optional[float] = None
    ignition_status: Optional[bool] = None
    signal_status: str
    battery_pct: int
    recorded_at: datetime
    created_at: datetime


class TrackingEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    event_type: str
    latitude: float
    longitude: float
    location_name: Optional[str] = None
    event_details: Optional[dict[str, Any]] = None
    occurred_at: datetime
    created_at: datetime


class TrackingAlertResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    alert_type: str
    severity: str
    message: str
    latitude: float
    longitude: float
    location_name: Optional[str] = None
    is_resolved: bool
    resolved_at: Optional[datetime] = None
    created_at: datetime


class TrackingSessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    booking_id: Optional[UUID] = None
    asset_id: UUID
    gps_device_id: UUID
    owner_id: UUID
    renter_id: Optional[UUID] = None

    session_status: str  # ACTIVE, PAUSED, COMPLETED, INACTIVE
    tracking_source: str  # SIMULATED_GPS, REAL_GPS
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None

    # Start location
    starting_latitude: float
    starting_longitude: float
    start_location_name: str

    # Latest location & telemetry
    last_latitude: float
    last_longitude: float
    last_location_name: str
    last_location_updated_at: Optional[datetime] = None

    total_distance_km: float
    current_speed_kmh: float
    current_heading: float
    heading_cardinal: str

    # Movement status: MOVING, STATIONARY, GPS_SIGNAL_LOST, DEVICE_OFFLINE, etc.
    movement_status: str
    stationary_since: Optional[datetime] = None
    stationary_duration_seconds: int
    signal_status: str
    battery_pct: int

    # Enriched presentation fields
    device_code: Optional[str] = None
    device_type: Optional[str] = None
    asset_title: Optional[str] = None
    asset_category: Optional[str] = None
    asset_image: Optional[str] = None
    renter_name: Optional[str] = None
    renter_email: Optional[str] = None
    booking_status: Optional[str] = None
    rental_start_date: Optional[datetime] = None
    rental_end_date: Optional[datetime] = None


class TrackingHistoryResponse(BaseModel):
    session_id: UUID
    total_points: int
    total_distance_km: float
    readings: List[GPSReadingResponse]


class GeofenceConfigUpdate(BaseModel):
    geofence_center_lat: float = Field(..., ge=-90.0, le=90.0)
    geofence_center_lng: float = Field(..., ge=-180.0, le=180.0)
    geofence_radius_km: float = Field(..., gt=0.1, le=500.0)
