"""
RentHub — GPS Tracking Schemas
"""

from app.modules.gps_tracking.schemas.gps_telemetry import GPSTelemetryIngest
from app.modules.gps_tracking.schemas.simulation import (
    SimulationControlRequest,
    SimulationScenarioResponse,
    SimulationStateResponse,
    SimulationSystemStatusResponse,
)
from app.modules.gps_tracking.schemas.tracking import (
    GeofenceConfigUpdate,
    GPSReadingResponse,
    TrackingAlertResponse,
    TrackingEventResponse,
    TrackingHistoryResponse,
    TrackingSessionResponse,
)

__all__ = [
    "GPSTelemetryIngest",
    "GPSReadingResponse",
    "TrackingEventResponse",
    "TrackingAlertResponse",
    "TrackingSessionResponse",
    "TrackingHistoryResponse",
    "GeofenceConfigUpdate",
    "SimulationScenarioResponse",
    "SimulationStateResponse",
    "SimulationControlRequest",
    "SimulationSystemStatusResponse",
]
