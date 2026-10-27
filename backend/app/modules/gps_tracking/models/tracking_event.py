"""
RentHub — Tracking Event Model
Lifecycle and telemetry state transitions (e.g. movement started, stationary detected, signal lost).
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, JSON, Numeric, String
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class TrackingEvent(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "tracking_events"

    tracking_session_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("tracking_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    gps_device_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("gps_devices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    event_type: Mapped[str] = mapped_column(
        String(40), nullable=False, index=True
    )  # "TRACKING_STARTED", "MOVEMENT_DETECTED", "STATIONARY_DETECTED", "MOVEMENT_RESUMED", "GPS_SIGNAL_LOST", "GPS_SIGNAL_RECOVERED", "DEVICE_OFFLINE", "DEVICE_ONLINE", "TRACKING_PAUSED", "TRACKING_RESUMED", "TRACKING_COMPLETED"

    latitude: Mapped[float] = mapped_column(Numeric(9, 6), nullable=False)
    longitude: Mapped[float] = mapped_column(Numeric(9, 6), nullable=False)
    location_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    event_details: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )

    # Relationships
    session: Mapped["TrackingSession"] = relationship("TrackingSession", back_populates="events")  # type: ignore # noqa: F821

    def __repr__(self) -> str:
        return f"<TrackingEvent {self.event_type} at {self.location_name} ({self.occurred_at})>"
