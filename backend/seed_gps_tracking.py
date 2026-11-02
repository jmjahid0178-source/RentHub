#!/usr/bin/env python3
"""
RentHub — GPS Tracking Seeder Runner
Usage:
    python seed_gps_tracking.py [--reset] [--historical-only] [--no-history]
"""

import sys
from pathlib import Path

# Add backend directory to path
backend_dir = Path(__file__).parent.resolve()
sys.path.insert(0, str(backend_dir))

from app.modules.gps_tracking.seeds.gps_tracking_seed import main

if __name__ == "__main__":
    main()
