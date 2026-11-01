"""
RentHub — GPS Geo Utilities
Haversine distance, bearing, compass directions, and landmark resolution for Bangladesh / Dhaka coordinates.
"""

from __future__ import annotations

import math
from typing import Optional, Tuple

DHAKA_LANDMARKS = [
    # Banani / Gulshan / Mohakhali corridor
    (23.7937, 90.4066, "Banani Road 11 Hub, Dhaka"),
    (23.7925, 90.4042, "Kemal Ataturk Ave near Banani Club, Dhaka"),
    (23.7865, 90.4012, "Banani South Gate / Kakoli, Dhaka"),
    (23.7778, 90.3995, "Mohakhali Flyover / Bir Uttam AK Khandakar Rd, Dhaka"),
    (23.7785, 90.4068, "Wireless Gate, Mohakhali, Dhaka"),
    (23.7801, 90.4173, "Gulshan-1 Circle, Dhaka"),
    (23.7925, 90.4168, "Gulshan-2 Circle, Dhaka"),
    (23.7725, 90.4255, "Niketan Gate 1 / Hatirjheel Promenade, Dhaka"),
    (23.7685, 90.4082, "Tejgaon Industrial Area / Shaheen Bag, Dhaka"),

    # Dhanmondi / Mirpur Road
    (23.7545, 90.3732, "Satmasjid Road near Abahani Field, Dhanmondi, Dhaka"),
    (23.7482, 90.3715, "Dhanmondi Lake Walkway / Road 8A, Dhaka"),
    (23.7428, 90.3825, "Mirpur Road near LabAid Hospital, Dhanmondi, Dhaka"),
    (23.7495, 90.3862, "Science Lab Intersection, Dhaka"),
    (23.7620, 90.3720, "Dhanmondi 27 / Shankar Bus Stand, Dhaka"),

    # Mirpur / Agargaon / Begum Rokeya Sarani
    (23.8071, 90.3686, "Mirpur 10 Roundabout & Metro Terminal, Dhaka"),
    (23.7985, 90.3712, "Kazipara Metro Station, Begum Rokeya Sarani, Dhaka"),
    (23.7885, 90.3745, "Shewrapara Metro Station, Dhaka"),
    (23.7770, 90.3780, "Agargaon Biman Bhaban & Passport Office, Dhaka"),
    (23.7820, 90.3620, "Mirpur 1 Golchottor, Dhaka"),

    # Airport / Uttara / Expressway
    (23.8510, 90.4080, "Airport Elevated Expressway Terminal, Dhaka"),
    (23.8580, 90.4005, "Hazrat Shahjalal Int'l Airport Gate, Dhaka"),
    (23.8685, 90.3970, "Uttara Sector 3 / Jashimuddin Ave, Dhaka"),
    (23.8732, 90.3955, "Uttara Rajlaxmi Complex, Dhaka"),
    (23.8810, 90.3930, "Uttara House Building, Sector 7, Dhaka"),
]


def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Calculate great-circle distance between two GPS coordinates in kilometers.
    """
    R = 6371.0  # Earth's radius in km

    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)

    a = (
        math.sin(d_lat / 2.0) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(d_lon / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return round(R * c, 4)


def calculate_bearing(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Calculate initial compass bearing (0-360 degrees) from coordinate 1 to 2.
    """
    lat1_r = math.radians(lat1)
    lat2_r = math.radians(lat2)
    d_lon_r = math.radians(lon2 - lon1)

    x = math.sin(d_lon_r) * math.cos(lat2_r)
    y = math.cos(lat1_r) * math.sin(lat2_r) - math.sin(lat1_r) * math.cos(lat2_r) * math.cos(d_lon_r)

    initial_bearing = math.atan2(x, y)
    initial_bearing = math.degrees(initial_bearing)
    compass_bearing = (initial_bearing + 360.0) % 360.0
    return round(compass_bearing, 1)


def get_heading_cardinal(bearing_deg: float) -> str:
    """
    Convert 0-360 bearing degrees into 8-wind cardinal directions.
    """
    cardinals = ["N", "NE", "E", "SE", "S", "SW", "W", "NW", "N"]
    normalized = bearing_deg % 360.0
    idx = int(round(normalized / 45.0))
    return cardinals[idx]


def resolve_dhaka_landmark(lat: float, lon: float, default: Optional[str] = None) -> str:
    """
    Find nearest landmark if within 700 meters; otherwise return neighborhood or formatted coords.
    """
    closest_name = None
    min_dist_km = float("inf")

    for l_lat, l_lon, name in DHAKA_LANDMARKS:
        d = haversine_distance(lat, lon, l_lat, l_lon)
        if d < min_dist_km:
            min_dist_km = d
            closest_name = name

    # If within 750 meters of known landmark
    if min_dist_km <= 0.75 and closest_name:
        return closest_name

    if default:
        return default

    # General Dhaka fallback
    if 23.77 <= lat <= 23.82 and 90.39 <= lon <= 90.43:
        return f"Gulshan-Banani Area ({lat:.4f}°N, {lon:.4f}°E)"
    elif 23.73 <= lat <= 23.76 and 90.36 <= lon <= 90.39:
        return f"Dhanmondi Area ({lat:.4f}°N, {lon:.4f}°E)"
    elif 23.78 <= lat <= 23.83 and 90.34 <= lon <= 90.38:
        return f"Mirpur Area ({lat:.4f}°N, {lon:.4f}°E)"
    elif 23.84 <= lat <= 23.90 and 90.38 <= lon <= 90.43:
        return f"Airport / Uttara Sector ({lat:.4f}°N, {lon:.4f}°E)"

    return f"Dhaka ({lat:.4f}°N, {lon:.4f}°E)"
