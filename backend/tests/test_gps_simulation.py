"""
Unit & Integration tests for RentHub GPS Asset Tracking & Simulation
"""

import pytest
from app.services.gps_locations import (
    haversine_km,
    bearing_deg,
    resolve_coordinates,
    build_simulated_route,
    BANGLADESH_COORDINATES,
)


def test_haversine_accuracy():
    # Banani to Mohakhali is roughly 1.8 - 2.5 km
    banani_lat, banani_lng = BANGLADESH_COORDINATES["banani"]
    mohakhali_lat, mohakhali_lng = BANGLADESH_COORDINATES["mohakhali"]

    dist = haversine_km(banani_lat, banani_lng, mohakhali_lat, mohakhali_lng)
    assert 1.5 < dist < 3.0, f"Unexpected distance: {dist}"


def test_bearing_calculation():
    # Banani to Mohakhali is roughly South-Southwest (170 - 210 degrees)
    banani_lat, banani_lng = BANGLADESH_COORDINATES["banani"]
    mohakhali_lat, mohakhali_lng = BANGLADESH_COORDINATES["mohakhali"]

    bearing = bearing_deg(banani_lat, banani_lng, mohakhali_lat, mohakhali_lng)
    assert 150 < bearing < 230, f"Unexpected bearing: {bearing}"


def test_stationary_simulation_route():
    lat, lng = 23.7937, 90.4066
    route = build_simulated_route(lat, lng, scenario="stationary")
    assert len(route) == 1
    assert route[0] == [round(lat, 6), round(lng, 6)]


def test_highway_simulation_route():
    lat, lng = 23.8433, 90.3978
    route = build_simulated_route(lat, lng, scenario="highway", geofence_radius_km=30.0)
    assert len(route) >= 4
    # All points must be valid coordinates
    for pt in route:
        assert 20.0 < pt[0] < 27.0
        assert 88.0 < pt[1] < 93.0
