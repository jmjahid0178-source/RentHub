"""
RentHub — GPS Ingestion Telemetry Schema
Hardware-agnostic schema for simulated and physical GPS hardware ingestion.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


class GPSTelemetryIngest(BaseModel):
    """
    Standard GPS telemetry payload submitted by devices or simulation engine.
    Physical GPS devices will post to /api/v1/gps/webhook/{device_code} with this schema.
    """
    device_code: str = Field(..., description="Unique hardware identifier or simulated device code")
    device_secret: Optional[str] = Field(None, description="Shared secret or token for device authentication")

    latitude: float = Field(..., ge=-90.0, le=90.0, description="WGS84 latitude coordinate")
    longitude: float = Field(..., ge=-180.0, le=180.0, description="WGS84 longitude coordinate")
    altitude_meters: Optional[float] = Field(None, description="Altitude in meters above sea level")

    speed_kmh: float = Field(0.0, ge=0.0, le=500.0, description="Instantaneous ground speed in km/h")
    heading: float = Field(0.0, ge=0.0, le=360.0, description="Compass bearing (0-360 degrees)")
    accuracy_meters: float = Field(5.0, ge=0.1, le=1000.0, description="Horizontal GPS accuracy in meters")

    battery_pct: int = Field(100, ge=0, le=100, description="Remaining battery percentage (0-100)")
    ignition_status: Optional[bool] = Field(None, description="Vehicle ignition state (True=ON, False=OFF, None=N/A)")
    signal_status: str = Field("EXCELLENT", description="Signal quality: EXCELLENT, GOOD, POOR, NO_SIGNAL")
    satellites: Optional[int] = Field(None, description="Number of locked satellites")

    recorded_at: Optional[datetime] = Field(None, description="Timestamp of telemetry reading on device")
    location_name: Optional[str] = Field(None, description="Human-readable landmark or address")
    data_source: str = Field("SIMULATED_GPS", description="Source: SIMULATED_GPS or REAL_GPS")
