"""
RentHub — GPS Tracking & Simulation ORM Models

Hardware-agnostic telemetry models:
- GpsTrackingSession: active/historical tracking state per GPS-enabled booking
- GpsTelemetryLog: breadcrumb coordinate & event log for route replay and alerts
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, Numeric, String
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class GpsTrackingSession(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "gps_tracking_sessions"

    booking_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bookings.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    product_id: Mapped[UUID] = mapped_column(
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

    tracker_id: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), default="idle", nullable=False, index=True
    )  # "idle", "active", "paused", "completed"
    simulation_scenario: Mapped[str] = mapped_column(
        String(30), default="city_transit", nullable=False
    )  # "city_transit", "highway", "stationary", "geofence_breach"
    simulation_speed: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    origin_lat: Mapped[float] = mapped_column(Numeric(9, 6), nullable=False)
    origin_lng: Mapped[float] = mapped_column(Numeric(9, 6), nullable=False)
    geofence_radius_km: Mapped[float] = mapped_column(Numeric(6, 2), default=25.0, nullable=False)

    current_lat: Mapped[float] = mapped_column(Numeric(9, 6), nullable=False)
    current_lng: Mapped[float] = mapped_column(Numeric(9, 6), nullable=False)
    speed_kmh: Mapped[float] = mapped_column(Numeric(6, 2), default=0.0, nullable=False)
    heading_deg: Mapped[float] = mapped_column(Numeric(6, 2), default=0.0, nullable=False)
    battery_pct: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    signal_strength: Mapped[str] = mapped_column(String(20), default="excellent", nullable=False)

    is_outside_geofence: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    total_distance_km: Mapped[float] = mapped_column(Numeric(8, 2), default=0.0, nullable=False)

    # Portable JSON route array [[lat, lng], ...]
    route_waypoints: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    waypoint_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_ping_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_log_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    booking: Mapped["Booking"] = relationship("Booking")  # type: ignore
    product: Mapped["Product"] = relationship("Product")  # type: ignore
    owner: Mapped["User"] = relationship("User")  # type: ignore
    telemetry_logs: Mapped[list["GpsTelemetryLog"]] = relationship(
        "GpsTelemetryLog",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="GpsTelemetryLog.recorded_at.desc()",
    )

    def __repr__(self) -> str:
        return f"<GpsTrackingSession {self.tracker_id} Booking={self.booking_id} Status={self.status}>"


class GpsTelemetryLog(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "gps_telemetry_logs"

    session_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("gps_tracking_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    booking_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bookings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    latitude: Mapped[float] = mapped_column(Numeric(9, 6), nullable=False)
    longitude: Mapped[float] = mapped_column(Numeric(9, 6), nullable=False)
    speed_kmh: Mapped[float] = mapped_column(Numeric(6, 2), default=0.0, nullable=False)
    heading_deg: Mapped[float] = mapped_column(Numeric(6, 2), default=0.0, nullable=False)
    battery_pct: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    event_type: Mapped[str] = mapped_column(
        String(30), default="ping", nullable=False
    )  # "ping", "geofence_exit", "geofence_enter", "overspeed", "low_battery"
    is_outside_geofence: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )

    session: Mapped["GpsTrackingSession"] = relationship("GpsTrackingSession", back_populates="telemetry_logs")

    def __repr__(self) -> str:
        return f"<GpsTelemetryLog {self.event_type} ({self.latitude}, {self.longitude})>"
