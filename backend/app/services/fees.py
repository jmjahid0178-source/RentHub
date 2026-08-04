"""
RentHub Backend — Centralized Fee & Commission Service

Single source of truth for:
- Standard platform commission rate (default 10.0%)
- Customer service fee rate (default 6.0%)
- Extra GPS tracking owner surcharge rate (default +7.0%)
- Net owner payout calculations across bookings, analytics, and payouts
"""

from __future__ import annotations

import json
from typing import Any, Iterable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.system_setting import SystemSetting

DEFAULT_COMMISSION_RATE = 10.0
DEFAULT_CUSTOMER_SERVICE_FEE_RATE = 6.0
DEFAULT_GPS_TRACKING_FEE_RATE = 7.0
DEFAULT_GPS_TRACKING_ENABLED = True
DEFAULT_GPS_GEOFENCE_RADIUS_KM = 25.0


async def get_platform_fee_rates(db: AsyncSession) -> dict[str, Any]:
    """Fetch platform commission, customer service fee, and GPS surcharge rates from DB."""
    keys = [
        "platform_commission_rate",
        "customer_service_fee_rate",
        "gps_tracking_fee_rate",
        "gps_tracking_enabled_globally",
        "gps_default_geofence_radius_km",
    ]
    rows = (await db.scalars(select(SystemSetting).where(SystemSetting.key.in_(keys)))).all()
    parsed: dict[str, Any] = {}
    for row in rows:
        try:
            parsed[row.key] = json.loads(row.value)
        except Exception:
            parsed[row.key] = row.value

    return {
        "platform_commission_rate": float(parsed.get("platform_commission_rate", DEFAULT_COMMISSION_RATE)),
        "customer_service_fee_rate": float(parsed.get("customer_service_fee_rate", DEFAULT_CUSTOMER_SERVICE_FEE_RATE)),
        "gps_tracking_fee_rate": float(parsed.get("gps_tracking_fee_rate", DEFAULT_GPS_TRACKING_FEE_RATE)),
        "gps_tracking_enabled_globally": bool(parsed.get("gps_tracking_enabled_globally", DEFAULT_GPS_TRACKING_ENABLED)),
        "gps_default_geofence_radius_km": float(parsed.get("gps_default_geofence_radius_km", DEFAULT_GPS_GEOFENCE_RADIUS_KM)),
    }


def compute_booking_gps_fee(
    subtotal: float,
    product_gps_enabled: bool,
    gps_globally_enabled: bool = True,
    gps_fee_rate: float = DEFAULT_GPS_TRACKING_FEE_RATE,
) -> tuple[bool, float, float]:
    """Return (gps_enabled, fee_rate_pct, fee_amount) for a new booking."""
    if product_gps_enabled and gps_globally_enabled and gps_fee_rate > 0:
        rate = round(float(gps_fee_rate), 2)
        amount = round(float(subtotal) * (rate / 100.0), 2)
        return True, rate, amount
    return False, 0.0, 0.0


def compute_booking_owner_net(
    subtotal: float,
    base_commission_rate: float = DEFAULT_COMMISSION_RATE,
    gps_fee_rate: float = 0.0,
    gps_fee_amount: float | None = None,
) -> dict[str, float]:
    """Compute commission breakdown and net owner earnings for a single booking."""
    gross = float(subtotal or 0.0)
    base_comm = round(gross * (float(base_commission_rate) / 100.0), 2)
    if gps_fee_amount is not None and float(gps_fee_amount) > 0:
        gps_comm = round(float(gps_fee_amount), 2)
    else:
        gps_comm = round(gross * (float(gps_fee_rate or 0.0) / 100.0), 2)

    total_comm = round(base_comm + gps_comm, 2)
    net = round(max(0.0, gross - total_comm), 2)
    return {
        "gross_subtotal": round(gross, 2),
        "base_commission": base_comm,
        "gps_fee": gps_comm,
        "total_commission": total_comm,
        "net_earnings": net,
    }


def aggregate_owner_bookings_financials(
    rows: Iterable[tuple[float, float, float]],
    base_commission_rate: float = DEFAULT_COMMISSION_RATE,
) -> dict[str, float]:
    """
    Aggregate (subtotal, gps_fee_rate, gps_fee_amount) tuples across bookings.

    Returns gross_subtotal, base_commission, gps_fees, total_commission,
    net_earnings, and effective_commission_rate.
    """
    total_gross = 0.0
    total_base_comm = 0.0
    total_gps_fees = 0.0
    total_net = 0.0

    for subtotal, gps_rate, gps_amt in rows:
        breakdown = compute_booking_owner_net(
            subtotal=float(subtotal or 0.0),
            base_commission_rate=base_commission_rate,
            gps_fee_rate=float(gps_rate or 0.0),
            gps_fee_amount=float(gps_amt or 0.0) if gps_amt else None,
        )
        total_gross += breakdown["gross_subtotal"]
        total_base_comm += breakdown["base_commission"]
        total_gps_fees += breakdown["gps_fee"]
        total_net += breakdown["net_earnings"]

    total_commission = round(total_base_comm + total_gps_fees, 2)
    effective_rate = (
        round((total_commission / total_gross) * 100.0, 2)
        if total_gross > 0
        else round(float(base_commission_rate), 2)
    )

    return {
        "gross_subtotal": round(total_gross, 2),
        "base_commission": round(total_base_comm, 2),
        "gps_fees": round(total_gps_fees, 2),
        "total_commission": total_commission,
        "net_earnings": round(total_net, 2),
        "effective_commission_rate": effective_rate,
    }
