"""
RentHub — Simulation Scenario Model
Stores verified road geometry, stops, and behavior configurations in database.
"""

from __future__ import annotations

from sqlalchemy import Boolean, JSON, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin


class SimulationScenario(Base, TimestampMixin):
    __tablename__ = "simulation_scenarios"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)  # e.g. "CITY_MOVEMENT", "SCENARIO_1_BANANI_CRUISE"
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(String(50), default="vehicles", nullable=False)
    default_speed_kmh: Mapped[float] = mapped_column(Numeric(6, 2), default=40.0, nullable=False)

    # Route waypoints: list of dicts with lat, lng, name, speed_kmh
    waypoints: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    stops_along_way: Mapped[list | None] = mapped_column(JSON, nullable=True)
    signal_loss_segment: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    def __repr__(self) -> str:
        return f"<SimulationScenario {self.id}: {self.name}>"
