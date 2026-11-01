"""
RentHub — GPS Simulation Continuous Background Worker
Continuously ticks all active simulated devices, advancing coordinates along real Dhaka road networks,
triggering ingestion pipelines, and broadcasting live updates to owners.
"""

from __future__ import annotations

import asyncio
import logging
import signal
import sys
from typing import Optional

import app.models  # noqa: F401 ensures all SQLAlchemy models (Product, Booking, User) are registered
from app.core.logging import get_logger
from app.database.session import AsyncSessionLocal
from app.modules.gps_tracking.services.gps_simulator import gps_simulator

logger = get_logger("gps_simulation_worker")

# Flag for cooperative cancellation
_stop_requested = False


def _signal_handler(sig, frame):
    global _stop_requested
    logger.info("GPS Simulation Worker received shutdown signal.")
    _stop_requested = True


async def run_simulation_loop(tick_interval_seconds: float = 3.0, run_once: bool = False):
    """
    Main loop that periodically advances simulated GPS devices.
    """
    global _stop_requested
    logger.info(f"Starting GPS Simulation Worker (interval: {tick_interval_seconds}s, run_once={run_once})...")

    while not _stop_requested:
        try:
            async with AsyncSessionLocal() as db:
                ticked = await gps_simulator.tick_all_simulated_devices(db)
                if ticked > 0:
                    logger.debug(f"GPS Simulation Worker: advanced {ticked} devices.")
        except Exception as e:
            logger.error(f"GPS Simulation Worker iteration error: {e}", exc_info=True)

        if run_once or _stop_requested:
            break

        try:
            await asyncio.sleep(tick_interval_seconds)
        except asyncio.CancelledError:
            logger.info("GPS Simulation Worker sleep cancelled.")
            break

    logger.info("GPS Simulation Worker stopped cleanly.")


if __name__ == "__main__":
    signal.signal(signal.SIGINT, _signal_handler)
    signal.signal(signal.SIGTERM, _signal_handler)

    try:
        asyncio.run(run_simulation_loop(tick_interval_seconds=3.0))
    except (KeyboardInterrupt, SystemExit):
        logger.info("Worker interrupted by user.")
        sys.exit(0)
