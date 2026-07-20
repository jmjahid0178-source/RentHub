from __future__ import annotations

from datetime import date
from sqlalchemy import Boolean, Date, ForeignKey, Numeric, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Booking(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "bookings"

    product_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True)
    renter_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    owner_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    total_days: Mapped[int] = mapped_column(Numeric(10, 0), nullable=False)
    
    daily_rate: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    subtotal: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    security_deposit: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    delivery_fee: Mapped[float] = mapped_column(Numeric(10, 2), default=0.0, nullable=False)
    total_amount: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    delivery_option: Mapped[str] = mapped_column(String(20), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # ── Rental Price Bargain / Negotiation Fields ─────────────────────────
    is_bargain: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    original_daily_rate: Mapped[float | None] = mapped_column(Numeric(10, 2), nullable=True)
    offered_daily_rate: Mapped[float | None] = mapped_column(Numeric(10, 2), nullable=True)
    bargain_status: Mapped[str | None] = mapped_column(String(20), nullable=True)  # PENDING, ACCEPTED, DECLINED
    bargain_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # ── GPS Tracking Protection Snapshot ──────────────────────────────────
    gps_tracking_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    gps_fee_rate: Mapped[float] = mapped_column(Numeric(5, 2), default=0.0, server_default="0.0", nullable=False)
    gps_fee_amount: Mapped[float] = mapped_column(Numeric(10, 2), default=0.0, server_default="0.0", nullable=False)

    product: Mapped["Product"] = relationship("Product")  # type: ignore
    renter: Mapped["User"] = relationship("User", foreign_keys=[renter_id])  # type: ignore
    owner: Mapped["User"] = relationship("User", foreign_keys=[owner_id])  # type: ignore

    def __repr__(self) -> str:
        return f"<Booking {self.id} - {self.status}>"


class Review(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "reviews"

    booking_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False, index=True)
    reviewer_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    reviewee_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    
    rating: Mapped[float] = mapped_column(Numeric(3, 2), nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    type: Mapped[str] = mapped_column(String(20), nullable=False)  # "product", "owner", "customer"
    status: Mapped[str] = mapped_column(String(20), default="published", nullable=False)  # "published", "reported", "hidden"
    reported_by: Mapped[UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    report_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    action_taken: Mapped[str | None] = mapped_column(String(50), nullable=True)
    action_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    booking: Mapped["Booking"] = relationship("Booking")
    reviewer: Mapped["User"] = relationship("User", foreign_keys=[reviewer_id])  # type: ignore
    reviewee: Mapped["User"] = relationship("User", foreign_keys=[reviewee_id])  # type: ignore
    product: Mapped["Product"] = relationship("Product")  # type: ignore

    def __repr__(self) -> str:
        return f"<Review {self.rating} by {self.reviewer_id} status={self.status}>"


class Dispute(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "disputes"

    booking_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False, index=True)
    raised_by: Mapped[UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    resolution: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_at: Mapped[date | None] = mapped_column(Date, nullable=True)

    booking: Mapped["Booking"] = relationship("Booking")
    raiser: Mapped["User"] = relationship("User")  # type: ignore

    def __repr__(self) -> str:
        return f"<Dispute {self.id} - {self.status}>"
