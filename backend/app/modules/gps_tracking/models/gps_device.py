"""
RentHub — GPS Device Model
Represents a physical or simulated tracking device associated with an asset.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class GPSDevice(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "gps_devices"

    device_code: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, index=True
    )  # e.g. "GPS-DEVICE-001"
    serial_number: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, index=True
    )  # e.g. "SN-RH-GPS-001"
    device_type: Mapped[str] = mapped_column(
        String(30), default="SIMULATED", nullable=False
    )  # "SIMULATED", "PHYSICAL_GPS"
    asset_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    owner_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    device_status: Mapped[str] = mapped_column(
        String(30), default="ONLINE", nullable=False
    )  # "ONLINE", "OFFLINE", "INACTIVE", "DISCONNECTED"
    tracking_enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )
    data_source: Mapped[str] = mapped_column(
        String(30), default="SIMULATED_GPS", nullable=False
    )  # "SIMULATED_GPS", "REAL_GPS"
    last_communication_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Relationships
    asset: Mapped["Product"] = relationship("Product")  # type: ignore # noqa: F821
    owner: Mapped["User"] = relationship("User")  # type: ignore # noqa: F821
    tracking_sessions: Mapped[list["TrackingSession"]] = relationship(  # type: ignore # noqa: F821
        "TrackingSession",
        back_populates="device",
        cascade="all, delete-orphan",
        order_by="TrackingSession.created_at.desc()",
    )
    readings: Mapped[list["GPSReading"]] = relationship(  # type: ignore # noqa: F821
        "GPSReading",
        back_populates="device",
        cascade="all, delete-orphan",
        order_by="GPSReading.recorded_at.desc()",
    )
    simulation_state: Mapped["SimulationState | None"] = relationship(  # type: ignore # noqa: F821
        "SimulationState",
        back_populates="device",
        uselist=False,
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<GPSDevice {self.device_code} Asset={self.asset_id} Status={self.device_status}>"
