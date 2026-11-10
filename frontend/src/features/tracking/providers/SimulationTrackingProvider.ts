/**
 * RentHub — Simulation Tracking Provider Implementation
 *
 * Implements ITrackingProvider using SimulationEngine.
 */

import {
  ITrackingProvider,
  NormalizedTelemetryPayload,
  TrackingSessionItem,
} from "../types/tracking";
import { SimulationEngine } from "../simulation/SimulationEngine";

export class SimulationTrackingProvider implements ITrackingProvider {
  private engine: SimulationEngine;
  private static instance: SimulationTrackingProvider | null = null;

  constructor() {
    this.engine = new SimulationEngine();
  }

  public static getInstance(): SimulationTrackingProvider {
    if (!SimulationTrackingProvider.instance) {
      SimulationTrackingProvider.instance = new SimulationTrackingProvider();
    }
    return SimulationTrackingProvider.instance;
  }

  public async startSession(sessionId: string): Promise<void> {
    this.engine.start(sessionId);
  }

  public async pauseSession(sessionId: string): Promise<void> {
    this.engine.pause(sessionId);
  }

  public async resumeSession(sessionId: string): Promise<void> {
    this.engine.resume(sessionId);
  }

  public async resetSession(sessionId: string): Promise<void> {
    this.engine.reset(sessionId);
  }

  public async stopSession(sessionId: string): Promise<void> {
    this.engine.pause(sessionId);
  }

  public stepSession(sessionId: string): void {
    this.engine.step(sessionId);
  }

  public setSpeedMultiplier(sessionId: string, multiplier: 0.5 | 1 | 2 | 5 | 10): void {
    this.engine.setSpeedMultiplier(sessionId, multiplier);
  }

  public setMovementMode(sessionId: string, mode: "realistic" | "fast_demo"): void {
    this.engine.setMovementMode(sessionId, mode);
  }

  public async setScenario(sessionId: string, scenarioId: string): Promise<void> {
    this.engine.setScenario(sessionId, scenarioId);
  }

  public getCurrentSession(sessionId: string): TrackingSessionItem | null {
    return this.engine.getSession(sessionId);
  }

  public getAllSessions(): TrackingSessionItem[] {
    return this.engine.getAllSessions();
  }

  public registerSession(item: TrackingSessionItem): void {
    this.engine.registerSession(item);
  }

  public isRunning(sessionId: string): boolean {
    return this.engine.isSessionRunning(sessionId);
  }

  public subscribe(callback: (payload: NormalizedTelemetryPayload) => void): () => void {
    return this.engine.subscribe(callback);
  }

  public destroy(): void {
    this.engine.destroy();
    SimulationTrackingProvider.instance = null;
  }
}
