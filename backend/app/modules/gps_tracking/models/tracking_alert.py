"""
RentHub — Tracking Alert Model
Security, geofence, and anomaly alerts for owners.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class TrackingAlert(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "tracking_alerts"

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
    owner_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    alert_type: Mapped[str] = mapped_column(
        String(40), nullable=False
    )  # "LONG_STATIONARY", "DEVICE_OFFLINE", "GPS_SIGNAL_LOST", "ABNORMAL_MOVEMENT", "SIGNAL_RECOVERED"
    severity: Mapped[str] = mapped_column(
        String(20), default="INFO", nullable=False
    )  # "INFO", "WARNING", "CRITICAL"
    message: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), default="ACTIVE", nullable=False
    )  # "ACTIVE", "ACKNOWLEDGED", "RESOLVED"
    acknowledged_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Relationships
    session: Mapped["TrackingSession"] = relationship("TrackingSession", back_populates="alerts")  # type: ignore # noqa: F821

    def __repr__(self) -> str:
        return f"<TrackingAlert {self.alert_type} [{self.severity}]: {self.message}>"
