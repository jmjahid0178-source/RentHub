"""
RentHub — Simulation State Model
Persists runtime progression state so simulation resumes seamlessly after worker restart.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class SimulationState(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "simulation_states"

    device_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("gps_devices.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    scenario_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("simulation_scenarios.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    current_waypoint_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    sub_step_fraction: Mapped[float] = mapped_column(Numeric(6, 4), default=0.0, nullable=False)
    speed_multiplier: Mapped[float] = mapped_column(Numeric(4, 2), default=1.0, nullable=False)
    movement_mode: Mapped[str] = mapped_column(String(20), default="realistic", nullable=False)
    is_running: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    cycle_tick: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    stop_hold_ticks: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    stationary_duration_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_tick_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    device: Mapped["GPSDevice"] = relationship("GPSDevice", back_populates="simulation_state")  # type: ignore # noqa: F821
    scenario: Mapped["SimulationScenario"] = relationship("SimulationScenario")  # type: ignore # noqa: F821

    def __repr__(self) -> str:
        return f"<SimulationState Device={self.device_id} Scenario={self.scenario_id} Running={self.is_running}>"
