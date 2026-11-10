/**
 * RentHub — Movement Status & Stationary Detection
 *
 * Implements logic specified in Section 13:
 * - Detects MOVING when speed > MOVEMENT_THRESHOLD
 * - Detects STATIONARY when updates are received but speed near 0
 * - Detects GPS_SIGNAL_LOST when updates exceed threshold
 * - Formats stationary duration and relative update times
 */

import { MovementStatus } from "../types/tracking";

export interface MovementDetectorConfig {
  movementSpeedThresholdKmh: number; // default: 3.0 km/h
  stationaryDetectionSeconds: number; // default: 30 seconds
  gpsSignalLostThresholdSeconds: number; // default: 45 seconds
}

export const DEFAULT_DETECTOR_CONFIG: MovementDetectorConfig = {
  movementSpeedThresholdKmh: 3.0,
  stationaryDetectionSeconds: 30,
  gpsSignalLostThresholdSeconds: 45,
};

export class MovementDetector {
  private config: MovementDetectorConfig;

  constructor(config: Partial<MovementDetectorConfig> = {}) {
    this.config = { ...DEFAULT_DETECTOR_CONFIG, ...config };
  }

  /**
   * Evaluates telemetry inputs to determine current movement state.
   */
  public evaluateStatus(params: {
    speedKmh: number;
    secondsSinceLastUpdate: number;
    isPaused: boolean;
    isCompleted: boolean;
    isSimulatedSignalLost?: boolean;
  }): MovementStatus {
    const { speedKmh, secondsSinceLastUpdate, isPaused, isCompleted, isSimulatedSignalLost } = params;

    if (isCompleted) {
      return "COMPLETED";
    }

    if (isPaused) {
      return "PAUSED";
    }

    if (
      isSimulatedSignalLost ||
      secondsSinceLastUpdate >= this.config.gpsSignalLostThresholdSeconds
    ) {
      return "GPS_SIGNAL_LOST";
    }

    if (speedKmh >= this.config.movementSpeedThresholdKmh) {
      return "MOVING";
    }

    return "STATIONARY";
  }

  /**
   * Formats duration in seconds into a friendly human-readable label.
   * e.g. "18 mins", "45 secs", "1 hr 20m"
   */
  public static formatDuration(seconds: number): string {
    if (seconds < 60) {
      return `${Math.floor(seconds)} secs`;
    }
    const minutes = Math.floor(seconds / 60);
    if (minutes < 60) {
      return `${minutes} min${minutes > 1 ? "s" : ""}`;
    }
    const hours = Math.floor(minutes / 60);
    const remMins = minutes % 60;
    return `${hours} hr${hours > 1 ? "s" : ""} ${remMins}m`;
  }

  /**
   * Formats relative time since last update.
   */
  public static formatLastUpdated(secondsAgo: number): string {
    if (secondsAgo < 5) return "Just now";
    if (secondsAgo < 60) return `${Math.floor(secondsAgo)} seconds ago`;
    const mins = Math.floor(secondsAgo / 60);
    if (mins < 60) return `${mins} min${mins > 1 ? "s" : ""} ago`;
    const hours = Math.floor(mins / 60);
    return `${hours} hour${hours > 1 ? "s" : ""} ago`;
  }
}
