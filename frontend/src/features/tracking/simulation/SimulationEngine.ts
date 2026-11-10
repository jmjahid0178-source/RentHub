/**
 * RentHub — Independent GPS Simulation Engine
 *
 * Implements realistic asset movement, interpolation, stationary timers,
 * GPS signal loss simulation, and multi-session state preservation.
 */

import {
  NormalizedTelemetryPayload,
  SimulationScenario,
  TrackingSessionItem,
  MovementStatus,
  TimelineCheckpoint,
} from "../types/tracking";
import { DEMO_SCENARIOS, INITIAL_DEMO_FLEET } from "./demoRoutes";
import {
  calculateBearing,
  getCardinalDirection,
  haversineKm,
  interpolateLatLng,
} from "./DistanceCalculator";
import { resolveDynamicMapLocation } from "./demoLocations";
import { MovementDetector } from "./MovementDetector";

type ListenerCallback = (payload: NormalizedTelemetryPayload) => void;

export class SimulationEngine {
  private sessions: Map<string, TrackingSessionItem> = new Map();
  private isRunning: Map<string, boolean> = new Map();
  private waypointIndices: Map<string, number> = new Map();
  private subStepFractions: Map<string, number> = new Map();
  private speedMultipliers: Map<string, number> = new Map();
  private movementModes: Map<string, "realistic" | "fast_demo"> = new Map();
  private stopHoldTicks: Map<string, number> = new Map();
  private stationaryDurations: Map<string, number> = new Map();
  private cycleTicks: Map<string, number> = new Map();
  private listeners: Set<ListenerCallback> = new Set();
  private timer: NodeJS.Timeout | null = null;
  private detector: MovementDetector;
  private tickIntervalMs: number = 1000;

  constructor(initialFleet: TrackingSessionItem[] = INITIAL_DEMO_FLEET) {
    this.detector = new MovementDetector();

    // Initialize all sessions in fleet
    initialFleet.forEach((item) => {
      this.sessions.set(item.id, { ...item });
      // All sessions participate in the simulation duty cycle by default
      this.isRunning.set(item.id, true);
      this.waypointIndices.set(item.id, 0);
      this.subStepFractions.set(item.id, 0);
      this.speedMultipliers.set(item.id, 1);
      this.movementModes.set(item.id, "realistic");
      this.stopHoldTicks.set(item.id, 0);
      this.stationaryDurations.set(item.id, item.stationary_duration_seconds || 0);
      this.cycleTicks.set(item.id, 0);
    });

    this.startGlobalTimer();
  }

  private startGlobalTimer() {
    if (this.timer) clearInterval(this.timer);
    this.timer = setInterval(() => {
      this.tick();
    }, this.tickIntervalMs);
  }

  /**
   * Primary simulation tick: advances all active sessions.
   */
  public tick() {
    this.sessions.forEach((session, sessionId) => {
      const running = this.isRunning.get(sessionId);
      if (!running) return;

      const scenario = DEMO_SCENARIOS[session.scenario_id] || DEMO_SCENARIOS.SCENARIO_1_BANANI_CRUISE;
      const waypoints = scenario.waypoints;
      if (!waypoints || waypoints.length === 0) return;

      const multiplier = this.speedMultipliers.get(sessionId) || 1;
      const currentIdx = this.waypointIndices.get(sessionId) || 0;
      const nextIdx = (currentIdx + 1) % waypoints.length;

      const curWp = waypoints[currentIdx];
      const nextWp = waypoints[nextIdx];

      // Category Duty Cycle:
      // - Vehicles & Motorcycles: 80% time MOVE, 20% time STOP (traffic halt / parking)
      // - Non-vehicles (Fashion, Cameras, Electronics): 80% time STOP (venue / studio / desk), 20% time MOVE (courier / transit)
      const isVehicle = session.category === "vehicles" || session.category === "motorcycles";
      const cycleLength = 50;
      const tickCount = (this.cycleTicks.get(sessionId) || 0) + 1;
      this.cycleTicks.set(sessionId, tickCount);

      // Phase offset based on session id to stagger items naturally
      const hashOffset = session.id.split("").reduce((acc, c) => acc + c.charCodeAt(0), 0) % cycleLength;
      const cycleTick = (tickCount + hashOffset) % cycleLength;

      // Vehicles: ticks 0..39 (80%) MOVE, ticks 40..49 (20%) STOP
      // Non-vehicles: ticks 0..9 (20%) MOVE in transit, ticks 10..49 (80%) STOP stationary
      const isStopPhase = isVehicle ? cycleTick >= 40 : cycleTick >= 10;

      // Check if current waypoint is an intentional stop/halt from scenario
      const stopRule = scenario.stops_along_way?.find((s) => s.stop_index === currentIdx);
      const curStopHold = this.stopHoldTicks.get(sessionId) || 0;
      const isExplicitStop = Boolean(stopRule && curStopHold < stopRule.duration_ticks);

      if (isExplicitStop) {
        this.stopHoldTicks.set(sessionId, curStopHold + 1 * multiplier);
      }

      if (isStopPhase || isExplicitStop) {
        // Increment stationary duration
        const curStat = this.stationaryDurations.get(sessionId) || 0;
        const newStat = curStat + 1 * multiplier;
        this.stationaryDurations.set(sessionId, newStat);

        session.speed_kmh = 0;
        session.movement_status = "STATIONARY";
        session.stationary_duration_seconds = newStat;
        session.last_updated = "Just now";

        this.notifySubscribers(session);
        return;
      }

      // Check if current segment enters simulated signal loss
      const lossRule = scenario.signal_loss_segment;
      const isSignalLost =
        lossRule && currentIdx >= lossRule.start_index && currentIdx <= lossRule.end_index;

      if (isSignalLost) {
        session.movement_status = "GPS_SIGNAL_LOST";
        session.signal_status = "LOST";
        session.last_updated = "3 mins ago";
      } else {
        session.signal_status = "EXCELLENT";
        session.last_updated = "Just now";
      }

      // Advance sub-step interpolation fraction slowly and smoothly
      const curFraction = this.subStepFractions.get(sessionId) || 0;
      const currentMode = this.movementModes.get(sessionId) || "realistic";
      // Smooth movement: vehicles move slightly faster; non-vehicles move at courier / transit speed
      const baseStep = currentMode === "realistic" ? (isVehicle ? 0.035 : 0.025) : 0.12;
      const stepIncrement = baseStep * multiplier;
      const newFraction = curFraction + stepIncrement;

      if (newFraction < 1) {
        this.subStepFractions.set(sessionId, newFraction);
        const interp = interpolateLatLng(
          { lat: curWp.lat, lng: curWp.lng },
          { lat: nextWp.lat, lng: nextWp.lng },
          newFraction
        );

        // Calculate heading
        const heading = calculateBearing(curWp.lat, curWp.lng, nextWp.lat, nextWp.lng);
        const cardinal = getCardinalDirection(heading);

        // Distance delta
        const deltaKm = haversineKm(session.current_lat, session.current_lng, interp.lat, interp.lng);
        session.distance_travelled_km = Math.round((session.distance_travelled_km + deltaKm) * 100) / 100;

        session.current_lat = interp.lat;
        session.current_lng = interp.lng;
        session.heading_deg = heading;
        session.heading_cardinal = cardinal;

        // Dynamically resolve real-time road / landmark location from current map coordinates!
        session.current_location_name = resolveDynamicMapLocation(
          interp.lat,
          interp.lng,
          newFraction < 0.5 ? curWp.name : nextWp.name
        );

        // Dynamic speed with realistic minor jitter
        const defaultSpeed = isVehicle ? 42 : 18;
        const targetSpeed = nextWp.speed_kmh && nextWp.speed_kmh > 0 ? nextWp.speed_kmh : defaultSpeed;
        session.speed_kmh = Math.max(10, Math.round(targetSpeed + (Math.random() * 4 - 2)));
        session.movement_status = this.detector.evaluateStatus({
          speedKmh: session.speed_kmh,
          secondsSinceLastUpdate: isSignalLost ? 60 : 0,
          isPaused: false,
          isCompleted: false,
          isSimulatedSignalLost: Boolean(isSignalLost),
        });

        if (session.movement_status === "MOVING") {
          session.stationary_duration_seconds = 0;
          this.stationaryDurations.set(sessionId, 0);
        }

        // Append to travelled path (revealing ONLY points already travelled!)
        session.travelled_path.push({
          lat: interp.lat,
          lng: interp.lng,
          name: session.current_location_name,
        });
        if (session.travelled_path.length > 100) {
          session.travelled_path.shift();
        }
      } else {
        // Reached next waypoint
        this.subStepFractions.set(sessionId, 0);
        this.waypointIndices.set(sessionId, nextIdx);
        this.stopHoldTicks.set(sessionId, 0);

        session.current_lat = nextWp.lat;
        session.current_lng = nextWp.lng;
        session.current_location_name = resolveDynamicMapLocation(nextWp.lat, nextWp.lng, nextWp.name);
        session.travelled_path.push({
          lat: nextWp.lat,
          lng: nextWp.lng,
          name: session.current_location_name,
        });

        // Add milestone checkpoint to timeline if appropriate
        if (nextIdx % 3 === 0 || nextWp.speed_kmh === 0) {
          const nowStr = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
          const newCp: TimelineCheckpoint = {
            id: `tl-${Date.now()}`,
            time: nowStr,
            title: nextWp.speed_kmh === 0 ? "Stationary Stop" : "Movement Recorded",
            location_name: nextWp.name.split(",")[0] || nextWp.name,
            status: nextWp.speed_kmh === 0 ? "STATIONARY" : "MOVING",
            lat: nextWp.lat,
            lng: nextWp.lng,
            is_current: true,
          };
          // Reset previous current flag
          session.timeline.forEach((t) => (t.is_current = false));
          session.timeline.push(newCp);
          if (session.timeline.length > 6) session.timeline.shift();
        }
      }

      this.notifySubscribers(session);
    });
  }

  private notifySubscribers(session: TrackingSessionItem) {
    const payload: NormalizedTelemetryPayload = {
      session_id: session.id,
      item_id: session.product_id,
      source: "SIMULATION",
      latitude: session.current_lat,
      longitude: session.current_lng,
      location_label: session.current_location_name,
      speed_kmh: session.speed_kmh,
      heading: session.heading_deg,
      distance_travelled_km: session.distance_travelled_km,
      movement_status: session.movement_status,
      stationary_duration_seconds: session.stationary_duration_seconds,
      last_updated: session.last_updated,
      signal_status: session.signal_status,
      battery_pct: session.battery_pct,
      simulation: true,
    };

    this.listeners.forEach((callback) => {
      try {
        callback(payload);
      } catch (err) {
        console.error("Simulation listener error:", err);
      }
    });
  }

  // Control Actions
  public start(sessionId: string) {
    this.isRunning.set(sessionId, true);
    const session = this.sessions.get(sessionId);
    if (session) {
      session.movement_status = session.speed_kmh > 0 ? "MOVING" : "STATIONARY";
      this.notifySubscribers(session);
    }
  }

  public pause(sessionId: string) {
    this.isRunning.set(sessionId, false);
    const session = this.sessions.get(sessionId);
    if (session) {
      session.movement_status = "PAUSED";
      session.speed_kmh = 0;
      this.notifySubscribers(session);
    }
  }

  public resume(sessionId: string) {
    this.start(sessionId);
  }

  public reset(sessionId: string) {
    const session = this.sessions.get(sessionId);
    if (!session) return;

    const scenario = DEMO_SCENARIOS[session.scenario_id] || DEMO_SCENARIOS.SCENARIO_1_BANANI_CRUISE;
    const startWp = scenario.waypoints[0];

    this.waypointIndices.set(sessionId, 0);
    this.subStepFractions.set(sessionId, 0);
    this.stopHoldTicks.set(sessionId, 0);
    this.stationaryDurations.set(sessionId, 0);
    this.cycleTicks.set(sessionId, 0);

    session.current_lat = startWp.lat;
    session.current_lng = startWp.lng;
    session.current_location_name = startWp.name;
    session.speed_kmh = 0;
    session.heading_deg = 0;
    session.heading_cardinal = "N";
    session.distance_travelled_km = 0;
    session.movement_status = "STATIONARY";
    session.stationary_duration_seconds = 0;
    session.last_updated = "Just now";
    session.travelled_path = [
      {
        lat: startWp.lat,
        lng: startWp.lng,
        name: startWp.name || session.start_location_name,
      },
    ];
    session.timeline = [
      {
        id: `tl-reset-${Date.now()}`,
        time: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
        title: "Tracking Started",
        location_name: session.start_location_name,
        status: "STATIONARY",
        lat: startWp.lat,
        lng: startWp.lng,
        is_current: true,
      },
    ];

    this.notifySubscribers(session);
  }

  public step(sessionId: string) {
    const session = this.sessions.get(sessionId);
    if (!session) return;
    const scenario = DEMO_SCENARIOS[session.scenario_id] || DEMO_SCENARIOS.SCENARIO_1_BANANI_CRUISE;
    const waypoints = scenario.waypoints;
    const curIdx = this.waypointIndices.get(sessionId) || 0;
    const nextIdx = (curIdx + 1) % waypoints.length;
    const nextWp = waypoints[nextIdx];

    this.waypointIndices.set(sessionId, nextIdx);
    this.subStepFractions.set(sessionId, 0);

    const delta = haversineKm(session.current_lat, session.current_lng, nextWp.lat, nextWp.lng);
    session.distance_travelled_km = Math.round((session.distance_travelled_km + delta) * 100) / 100;
    session.current_lat = nextWp.lat;
    session.current_lng = nextWp.lng;
    session.current_location_name = nextWp.name;
    session.speed_kmh = nextWp.speed_kmh || scenario.default_speed_kmh;
    session.travelled_path.push({
      lat: nextWp.lat,
      lng: nextWp.lng,
      name: nextWp.name,
    });

    this.notifySubscribers(session);
  }

  public setSpeedMultiplier(sessionId: string, multiplier: 0.5 | 1 | 2 | 5 | 10) {
    this.speedMultipliers.set(sessionId, multiplier);
  }

  public setMovementMode(sessionId: string, mode: "realistic" | "fast_demo") {
    this.movementModes.set(sessionId, mode);
  }

  public setScenario(sessionId: string, scenarioId: string) {
    const session = this.sessions.get(sessionId);
    if (!session || !DEMO_SCENARIOS[scenarioId]) return;

    session.scenario_id = scenarioId;
    this.reset(sessionId);
  }

  public registerSession(item: TrackingSessionItem) {
    if (!this.sessions.has(item.id)) {
      this.sessions.set(item.id, { ...item });
      this.isRunning.set(item.id, true);
      this.waypointIndices.set(item.id, 0);
      this.subStepFractions.set(item.id, 0);
      this.speedMultipliers.set(item.id, 1);
      this.movementModes.set(item.id, "realistic");
      this.stopHoldTicks.set(item.id, 0);
      this.stationaryDurations.set(item.id, item.stationary_duration_seconds || 0);
      this.cycleTicks.set(item.id, 0);
    } else {
      // Update metadata if needed
      const existing = this.sessions.get(item.id)!;
      existing.product_title = item.product_title || existing.product_title;
      existing.product_image = item.product_image || existing.product_image;
      existing.renter_name = item.renter_name || existing.renter_name;
      existing.rental_period = item.rental_period || existing.rental_period;
      existing.booking_id = item.booking_id || existing.booking_id;
    }
  }

  public getSession(sessionId: string): TrackingSessionItem | null {
    return this.sessions.get(sessionId) || null;
  }

  public getAllSessions(): TrackingSessionItem[] {
    return Array.from(this.sessions.values());
  }

  public isSessionRunning(sessionId: string): boolean {
    return Boolean(this.isRunning.get(sessionId));
  }

  public subscribe(callback: ListenerCallback): () => void {
    this.listeners.add(callback);
    return () => {
      this.listeners.delete(callback);
    };
  }

  public destroy() {
    if (this.timer) {
      clearInterval(this.timer);
      this.timer = null;
    }
    this.listeners.clear();
  }
}
