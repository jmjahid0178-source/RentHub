"""
RentHub — Tracking Session Model
Records active and historical tracking authorization & real-time telemetry state.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class TrackingSession(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "tracking_sessions"

    booking_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bookings.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    asset_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    gps_device_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("gps_devices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    owner_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    renter_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    session_status: Mapped[str] = mapped_column(
        String(30), default="ACTIVE", nullable=False, index=True
    )  # "ACTIVE", "PAUSED", "COMPLETED", "INACTIVE"
    tracking_source: Mapped[str] = mapped_column(
        String(30), default="SIMULATED_GPS", nullable=False
    )  # "SIMULATED_GPS", "REAL_GPS"

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Starting coordinates (Starting Marker)
    starting_latitude: Mapped[float] = mapped_column(Numeric(9, 6), nullable=False)
    starting_longitude: Mapped[float] = mapped_column(Numeric(9, 6), nullable=False)
    start_location_name: Mapped[str] = mapped_column(String(255), default="Starting Point", nullable=False)

    # Latest coordinates (Current Position)
    last_latitude: Mapped[float] = mapped_column(Numeric(9, 6), nullable=False)
    last_longitude: Mapped[float] = mapped_column(Numeric(9, 6), nullable=False)
    last_location_name: Mapped[str] = mapped_column(String(255), default="Current Location", nullable=False)
    last_location_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Telemetry metrics
    total_distance_km: Mapped[float] = mapped_column(Numeric(8, 2), default=0.0, nullable=False)
    current_speed_kmh: Mapped[float] = mapped_column(Numeric(6, 2), default=0.0, nullable=False)
    current_heading: Mapped[float] = mapped_column(Numeric(6, 2), default=0.0, nullable=False)
    heading_cardinal: Mapped[str] = mapped_column(String(10), default="N", nullable=False)

    # Movement status: MOVING, STATIONARY, GPS_SIGNAL_LOST, DEVICE_OFFLINE, PAUSED, TRACKING_INACTIVE, COMPLETED
    movement_status: Mapped[str] = mapped_column(
        String(30), default="STATIONARY", nullable=False, index=True
    )
    stationary_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    stationary_duration_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    signal_status: Mapped[str] = mapped_column(String(20), default="EXCELLENT", nullable=False)
    battery_pct: Mapped[int] = mapped_column(Integer, default=100, nullable=False)

    # Relationships
    device: Mapped["GPSDevice"] = relationship("GPSDevice", back_populates="tracking_sessions")  # type: ignore # noqa: F821
    asset: Mapped["Product"] = relationship("Product")  # type: ignore # noqa: F821
    booking: Mapped["Booking | None"] = relationship("Booking")  # type: ignore # noqa: F821
    owner: Mapped["User"] = relationship("User", foreign_keys=[owner_id])  # type: ignore # noqa: F821
    renter: Mapped["User | None"] = relationship("User", foreign_keys=[renter_id])  # type: ignore # noqa: F821

    readings: Mapped[list["GPSReading"]] = relationship(  # type: ignore # noqa: F821
        "GPSReading",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="GPSReading.recorded_at.desc()",
    )
    events: Mapped[list["TrackingEvent"]] = relationship(  # type: ignore # noqa: F821
        "TrackingEvent",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="TrackingEvent.occurred_at.desc()",
    )
    alerts: Mapped[list["TrackingAlert"]] = relationship(  # type: ignore # noqa: F821
        "TrackingAlert",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="TrackingAlert.created_at.desc()",
    )

    def __repr__(self) -> str:
        return f"<TrackingSession {self.id} Device={self.gps_device_id} Status={self.session_status} Movement={self.movement_status}>"
