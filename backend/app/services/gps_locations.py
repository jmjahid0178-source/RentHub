"""
RentHub Backend — GPS Location & Simulated Route Utilities

Provides Bangladesh city/neighborhood coordinates, Haversine distance,
bearing calculation, and realistic waypoint route generation for simulation.
"""

from __future__ import annotations

import math
import random

# Bangladesh city & neighborhood coordinates (mirrors frontend AREA_COORDINATES + extended hubs)
BANGLADESH_COORDINATES: dict[str, tuple[float, float]] = {
    "gulshan": (23.7925, 90.4078),
    "banani": (23.7937, 90.4043),
    "dhanmondi": (23.7461, 90.3742),
    "uttara": (23.8759, 90.3795),
    "bashundhara": (23.8191, 90.4526),
    "mirpur": (23.8223, 90.3654),
    "mohakhali": (23.7777, 90.4056),
    "badda": (23.7684, 90.4258),
    "motijheel": (23.7330, 90.4172),
    "farmgate": (23.7561, 90.3872),
    "baridhara": (23.8054, 90.4219),
    "khilkhet": (23.8315, 90.4241),
    "dhaka": (23.7808, 90.4006),
    "chittagong": (22.3569, 91.7832),
    "chattogram": (22.3569, 91.7832),
    "sylhet": (24.8949, 91.8687),
    "rajshahi": (24.3745, 88.6042),
    "khulna": (22.8456, 89.5403),
    "gazipur": (23.9999, 90.4203),
    "savar": (23.8583, 90.2667),
}


def resolve_coordinates(city: str | None = None, area: str | None = None) -> tuple[float, float]:
    """Resolve city/area text to a realistic (lat, lng) coordinate pair."""
    haystack = f"{area or ''} {city or ''}".lower()
    for key, coords in BANGLADESH_COORDINATES.items():
        if key in haystack:
            return coords
    return BANGLADESH_COORDINATES["gulshan"]


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance between two coordinates in kilometers."""
    r = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lng = math.radians(lng2 - lng1)
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(d_lng / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return round(r * c, 3)


def bearing_deg(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Compute forward azimuth (heading) in degrees [0, 360) from point 1 to point 2."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_lambda = math.radians(lng2 - lng1)
    y = math.sin(d_lambda) * math.cos(phi2)
    x = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(d_lambda)
    angle = (math.degrees(math.atan2(y, x)) + 360.0) % 360.0
    return round(angle, 1)


def _interpolate_waypoints(anchors: list[tuple[float, float]], steps_per_leg: int = 4) -> list[list[float]]:
    """Interpolate smooth sub-steps between anchor waypoints."""
    if len(anchors) < 2:
        return [[round(anchors[0][0], 6), round(anchors[0][1], 6)]] if anchors else []

    points: list[list[float]] = []
    for i in range(len(anchors) - 1):
        lat1, lng1 = anchors[i]
        lat2, lng2 = anchors[i + 1]
        for s in range(steps_per_leg):
            t = s / steps_per_leg
            jitter_lat = random.uniform(-0.00015, 0.00015) if s > 0 else 0.0
            jitter_lng = random.uniform(-0.00015, 0.00015) if s > 0 else 0.0
            points.append([
                round(lat1 + (lat2 - lat1) * t + jitter_lat, 6),
                round(lng1 + (lng2 - lng1) * t + jitter_lng, 6),
            ])
    points.append([round(anchors[-1][0], 6), round(anchors[-1][1], 6)])
    return points


def build_simulated_route(
    origin_lat: float,
    origin_lng: float,
    scenario: str = "city_transit",
    geofence_radius_km: float = 25.0,
) -> list[list[float]]:
    """
    Generate a list of [lat, lng] waypoints for the given simulation scenario.

    - city_transit: realistic closed metro loop within geofence
    - highway: longer round-trip corridor near the outer geofence edge
    - stationary: stays at origin with single point
    - geofence_breach: departs origin and crosses beyond geofence_radius_km * 1.25
    """
    if scenario == "stationary":
        return [[round(origin_lat, 6), round(origin_lng, 6)]]

    if scenario == "geofence_breach":
        # ~111 km per degree latitude; go 1.3x geofence radius northeast
        breach_km = max(float(geofence_radius_km) * 1.3, 6.0)
        delta_deg = breach_km / 111.0
        anchors = [
            (origin_lat, origin_lng),
            (origin_lat + delta_deg * 0.35, origin_lng + delta_deg * 0.25),
            (origin_lat + delta_deg * 0.70, origin_lng + delta_deg * 0.50),
            (origin_lat + delta_deg * 1.05, origin_lng + delta_deg * 0.75),
            (origin_lat + delta_deg * 1.20, origin_lng + delta_deg * 0.85),
        ]
        return _interpolate_waypoints(anchors, steps_per_leg=4)

    if scenario == "highway":
        # ~60% of geofence radius out-and-back
        trip_km = min(max(float(geofence_radius_km) * 0.65, 5.0), 30.0)
        delta_deg = trip_km / 111.0
        anchors = [
            (origin_lat, origin_lng),
            (origin_lat + delta_deg * 0.4, origin_lng - delta_deg * 0.1),
            (origin_lat + delta_deg * 0.9, origin_lng - delta_deg * 0.2),
            (origin_lat + delta_deg * 0.5, origin_lng + delta_deg * 0.1),
            (origin_lat, origin_lng),
        ]
        return _interpolate_waypoints(anchors, steps_per_leg=5)

    # Default: city_transit — realistic urban loop inside geofence (~2–4 km loop)
    loop_deg = min(max(float(geofence_radius_km) * 0.15, 0.8), 4.0) / 111.0
    anchors = [
        (origin_lat, origin_lng),
        (origin_lat + loop_deg * 0.6, origin_lng + loop_deg * 0.5),
        (origin_lat + loop_deg * 0.9, origin_lng - loop_deg * 0.3),
        (origin_lat - loop_deg * 0.4, origin_lng - loop_deg * 0.7),
        (origin_lat - loop_deg * 0.6, origin_lng + loop_deg * 0.4),
        (origin_lat, origin_lng),
    ]
    return _interpolate_waypoints(anchors, steps_per_leg=4)
