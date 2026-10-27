"""
RentHub — GPS Reading Model
Append-only historical GPS telemetry records.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, Numeric, String
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class GPSReading(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "gps_readings"

    gps_device_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("gps_devices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    tracking_session_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("tracking_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    asset_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    latitude: Mapped[float] = mapped_column(Numeric(9, 6), nullable=False)
    longitude: Mapped[float] = mapped_column(Numeric(9, 6), nullable=False)
    location_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    speed_kmh: Mapped[float] = mapped_column(Numeric(6, 2), default=0.0, nullable=False)
    heading: Mapped[float] = mapped_column(Numeric(6, 2), default=0.0, nullable=False)
    accuracy_meters: Mapped[float] = mapped_column(Numeric(6, 2), default=5.0, nullable=False)
    altitude_meters: Mapped[float | None] = mapped_column(Numeric(7, 2), nullable=True)
    ignition_status: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    signal_status: Mapped[str] = mapped_column(String(20), default="EXCELLENT", nullable=False)
    battery_pct: Mapped[int] = mapped_column(default=100, nullable=False)

    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    data_source: Mapped[str] = mapped_column(
        String(30), default="SIMULATED_GPS", nullable=False
    )

    # Relationships
    device: Mapped["GPSDevice"] = relationship("GPSDevice", back_populates="readings")  # type: ignore # noqa: F821
    session: Mapped["TrackingSession"] = relationship("TrackingSession", back_populates="readings")  # type: ignore # noqa: F821

    def __repr__(self) -> str:
        return f"<GPSReading ({self.latitude}, {self.longitude}) speed={self.speed_kmh} time={self.recorded_at}>"
