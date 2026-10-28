"""
RentHub — GPS Simulation Schemas
Models for simulation control, scenario listings, and runtime status.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class SimulationScenarioResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: Optional[str] = None
    category: str
    default_speed_kmh: float
    is_enabled: bool


class SimulationStateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    device_id: UUID
    scenario_id: str
    current_waypoint_index: int
    sub_step_fraction: float
    speed_multiplier: float
    movement_mode: str
    is_running: bool
    cycle_tick: int
    stop_hold_ticks: int
    stationary_duration_seconds: int
    last_tick_at: Optional[datetime] = None


class SimulationControlRequest(BaseModel):
    action: str = Field(
        ...,
        description="Action to perform: 'start', 'pause', 'resume', 'reset', 'set_scenario', 'set_speed'",
    )
    scenario_id: Optional[str] = Field(None, description="Scenario ID or code to switch to")
    speed_multiplier: Optional[float] = Field(None, ge=0.25, le=10.0, description="Simulation speed multiplier")
    reset_to_start: Optional[bool] = Field(False, description="Whether to reset waypoints to start point")


class SimulationSystemStatusResponse(BaseModel):
    worker_running: bool
    active_simulated_devices: int
    total_scenarios: int
    system_time: datetime
