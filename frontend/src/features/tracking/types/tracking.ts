/**
 * RentHub — GPS Asset Tracking & Simulation Types
 *
 * Defines normalized data structures for:
 * - Tracking sessions
 * - Telemetry updates
 * - Movement states
 * - Demo scenarios
 * - Tracking provider interfaces
 */

export type MovementStatus =
  | "MOVING"
  | "STATIONARY"
  | "GPS_SIGNAL_LOST"
  | "PAUSED"
  | "TRACKING_INACTIVE"
  | "COMPLETED";

export type AssetCategory =
  | "vehicles"
  | "motorcycles"
  | "cameras"
  | "electronics"
  | "fashion"
  | "apartments"
  | "sports"
  | "general";

export interface LatLng {
  lat: number;
  lng: number;
  name?: string;
  time?: string;
}

export interface BreadcrumbPoint extends LatLng {
  timestamp: string; // ISO string
  speed_kmh: number;
  heading_deg: number;
  location_name?: string;
  status: MovementStatus;
}

export interface TimelineCheckpoint {
  id: string;
  time: string; // e.g. "09:00 AM"
  title: string; // e.g. "Tracking Started", "On the Move", "Currently Here"
  location_name: string;
  status: MovementStatus;
  lat: number;
  lng: number;
  is_current?: boolean;
}

export interface TrackingSessionItem {
  id: string; // session id
  device_code?: string;
  booking_id: string;
  product_id: string;
  product_title: string;
  product_image: string;
  category: AssetCategory;
  renter_name: string;
  rental_period: string; // e.g. "20 Sep – 23 Sep, 2026"

  // Starting Point (Start Marker)
  start_lat: number;
  start_lng: number;
  start_location_name: string;
  start_time: string;

  // Current State
  current_lat: number;
  current_lng: number;
  current_location_name: string;
  speed_kmh: number;
  heading_deg: number;
  heading_cardinal: string; // "N", "NE", "E", "SE", "S", "SW", "W", "NW"
  distance_travelled_km: number;
  movement_status: MovementStatus;
  stationary_duration_seconds: number;
  last_updated: string; // ISO string or relative e.g. "1 min ago"
  signal_status: "EXCELLENT" | "GOOD" | "WEAK" | "LOST";
  battery_pct: number;
  battery_label?: string; // "CR2032 Smart Tag", "12V Vehicle Hardwire", etc.

  // Internal Scenario ID
  scenario_id: string;

  // Travelled Route History (Only points already travelled!)
  travelled_path: LatLng[];
  breadcrumbs: BreadcrumbPoint[];
  timeline: TimelineCheckpoint[];
}

export interface SimulationScenario {
  id: string;
  name: string;
  description: string;
  category: AssetCategory;
  default_speed_kmh: number;
  stops_along_way?: { stop_index: number; duration_ticks: number }[];
  signal_loss_segment?: { start_index: number; end_index: number };
  waypoints: {
    lat: number;
    lng: number;
    name: string;
    speed_kmh?: number;
  }[];
}

export interface NormalizedTelemetryPayload {
  session_id: string;
  item_id: string;
  source: "SIMULATION" | "HARDWARE_GPS";
  latitude: number;
  longitude: number;
  location_label: string;
  speed_kmh: number;
  heading: number;
  distance_travelled_km: number;
  movement_status: MovementStatus;
  stationary_duration_seconds: number;
  last_updated: string;
  accuracy_meters?: number | null;
  battery_pct?: number;
  signal_status: "EXCELLENT" | "GOOD" | "WEAK" | "LOST";
  simulation: boolean;
}

export interface SimulationControlOptions {
  speed_multiplier?: 0.5 | 1 | 2 | 5 | 10;
  movement_mode?: "realistic" | "fast_demo";
  scenario_id?: string;
}

/**
 * Normalized Tracking Provider Interface
 * Supports both SimulationTrackingProvider and future RealGpsTrackingProvider.
 */
export interface ITrackingProvider {
  startSession(sessionId: string): Promise<void>;
  pauseSession(sessionId: string): Promise<void>;
  resumeSession(sessionId: string): Promise<void>;
  resetSession(sessionId: string): Promise<void>;
  stopSession(sessionId: string): Promise<void>;
  setSpeedMultiplier(sessionId: string, multiplier: 0.5 | 1 | 2 | 5 | 10): void;
  setMovementMode?(sessionId: string, mode: "realistic" | "fast_demo"): void;
  setScenario(sessionId: string, scenarioId: string): Promise<void>;
  getCurrentSession(sessionId: string): TrackingSessionItem | null;
  getAllSessions(): TrackingSessionItem[];
  registerSession?(item: TrackingSessionItem): void;
  subscribe(callback: (payload: NormalizedTelemetryPayload) => void): () => void;
  destroy(): void;
}
