import pytest
from app.services.gps_locations import (
    haversine_km,
    bearing_deg,
    resolve_coordinates,
    build_simulated_route,
    BANGLADESH_COORDINATES,
)
from app.services.fees import (
    compute_booking_gps_fee,
    compute_booking_owner_net,
    aggregate_owner_bookings_financials,
)


def test_haversine_and_bearing():
    dhaka_lat, dhaka_lng = BANGLADESH_COORDINATES["dhaka"]
    ctg_lat, ctg_lng = BANGLADESH_COORDINATES["chittagong"]

    # Dhaka to Chittagong approx distance ~210-250 km
    dist = haversine_km(dhaka_lat, dhaka_lng, ctg_lat, ctg_lng)
    assert 180 < dist < 260

    # Distance to self is 0
    assert haversine_km(dhaka_lat, dhaka_lng, dhaka_lat, dhaka_lng) == 0.0

    # Bearing from Dhaka to Chittagong (south-east: approx 120-160 deg)
    bearing = bearing_deg(dhaka_lat, dhaka_lng, ctg_lat, ctg_lng)
    assert 100 < bearing < 170


def test_simulated_routes():
    dhaka_lat, dhaka_lng = BANGLADESH_COORDINATES["dhaka"]

    # City transit loop
    route = build_simulated_route(dhaka_lat, dhaka_lng, scenario="city_transit", geofence_radius_km=15.0)
    assert len(route) > 5
    # Origin and end should be the same (closed loop)
    assert abs(route[0][0] - dhaka_lat) < 0.001
    assert abs(route[-1][0] - dhaka_lat) < 0.001

    # Stationary
    stationary = build_simulated_route(dhaka_lat, dhaka_lng, scenario="stationary")
    assert len(stationary) == 1
    assert stationary[0] == [round(dhaka_lat, 6), round(dhaka_lng, 6)]

    # Geofence breach route should exceed radius at the end
    breach = build_simulated_route(dhaka_lat, dhaka_lng, scenario="geofence_breach", geofence_radius_km=10.0)
    end_pt = breach[-1]
    dist_from_origin = haversine_km(dhaka_lat, dhaka_lng, end_pt[0], end_pt[1])
    assert dist_from_origin > 10.0  # Successfully breached geofence!


def test_resolve_coordinates():
    lat, lng = resolve_coordinates(city="Dhaka", area="Gulshan")
    assert BANGLADESH_COORDINATES["gulshan"] == (lat, lng)

    # Unknown city defaults to Gulshan
    lat2, lng2 = resolve_coordinates(city="UnknownCity123", area="UnknownAreaXYZ")
    assert BANGLADESH_COORDINATES["gulshan"] == (lat2, lng2)


def test_compute_booking_gps_fee():
    # 7% GPS fee on 10,000 subtotal = 700
    fee_enabled, rate, amount = compute_booking_gps_fee(
        subtotal=10000.0,
        product_gps_enabled=True,
        gps_globally_enabled=True,
        gps_fee_rate=7.0,
    )
    assert fee_enabled is True
    assert rate == 7.0
    assert amount == 700.0

    # GPS disabled on product = 0 fee
    fee_disabled, rate_d, amount_d = compute_booking_gps_fee(
        subtotal=10000.0,
        product_gps_enabled=False,
        gps_globally_enabled=True,
        gps_fee_rate=7.0,
    )
    assert fee_disabled is False
    assert rate_d == 0.0
    assert amount_d == 0.0

    # GPS disabled globally = 0 fee
    fee_glob_disabled, rate_gd, amount_gd = compute_booking_gps_fee(
        subtotal=10000.0,
        product_gps_enabled=True,
        gps_globally_enabled=False,
        gps_fee_rate=7.0,
    )
    assert fee_glob_disabled is False
    assert rate_gd == 0.0
    assert amount_gd == 0.0


def test_compute_booking_owner_net():
    # 10,000 subtotal, 10% base commission, 7% GPS fee
    # Total deductions = 1000 (base) + 700 (gps) = 1700
    # Net owner payout = 8300
    res = compute_booking_owner_net(
        subtotal=10000.0,
        base_commission_rate=10.0,
        gps_fee_rate=7.0,
        gps_fee_amount=700.0,
    )
    assert res["gross_subtotal"] == 10000.0
    assert res["base_commission"] == 1000.0
    assert res["gps_fee"] == 700.0
    assert res["total_commission"] == 1700.0
    assert res["net_earnings"] == 8300.0

    # Without GPS fee
    res_no_gps = compute_booking_owner_net(
        subtotal=10000.0,
        base_commission_rate=10.0,
        gps_fee_rate=0.0,
        gps_fee_amount=0.0,
    )
    assert res_no_gps["base_commission"] == 1000.0
    assert res_no_gps["gps_fee"] == 0.0
    assert res_no_gps["total_commission"] == 1000.0
    assert res_no_gps["net_earnings"] == 9000.0


def test_aggregate_owner_bookings_financials():
    # 1 booking with GPS (10,000 BDT, 7% rate, 700 GPS fee) + 1 booking without GPS (10,000 BDT, 0%, 0 GPS fee)
    # Total subtotal = 20,000
    # Base commission (10%) = 2000
    # GPS fee (7%) = 700
    # Total platform commission = 2700
    # Total owner net = 17300
    # Effective commission rate = (2700 / 20000) * 100 = 13.5%
    rows = [
        (10000.0, 7.0, 700.0),
        (10000.0, 0.0, 0.0),
    ]

    fin = aggregate_owner_bookings_financials(rows, base_commission_rate=10.0)
    assert fin["gross_subtotal"] == 20000.0
    assert fin["base_commission"] == 2000.0
    assert fin["gps_fees"] == 700.0
    assert fin["total_commission"] == 2700.0
    assert fin["net_earnings"] == 17300.0
    assert fin["effective_commission_rate"] == 13.5
