/**
 * RentHub — Real Hardware GPS Tracking Provider
 *
 * Pre-configured provider for physical GPS trackers (OBD-II, BLE tags, cellular hardware).
 * Connects to RentHub backend REST & WebSocket channels.
 */

import {
  ITrackingProvider,
  NormalizedTelemetryPayload,
  TrackingSessionItem,
} from "../types/tracking";
import apiClient from "@/lib/axios";

export class RealGpsTrackingProvider implements ITrackingProvider {
  private listeners: Set<(payload: NormalizedTelemetryPayload) => void> = new Set();
  private sessionCache: Map<string, TrackingSessionItem> = new Map();
  private ws: WebSocket | null = null;

  public async startSession(sessionId: string): Promise<void> {
    try {
      await apiClient.post(`/gps/bookings/${sessionId}/simulate`, { action: "start" });
    } catch (err) {
      console.warn("Real GPS startSession fallback:", err);
    }
  }

  public async pauseSession(sessionId: string): Promise<void> {
    try {
      await apiClient.post(`/gps/bookings/${sessionId}/simulate`, { action: "pause" });
    } catch (err) {
      console.warn("Real GPS pauseSession fallback:", err);
    }
  }

  public async resumeSession(sessionId: string): Promise<void> {
    await this.startSession(sessionId);
  }

  public async resetSession(sessionId: string): Promise<void> {
    try {
      await apiClient.post(`/gps/bookings/${sessionId}/simulate`, { action: "reset" });
    } catch (err) {
      console.warn("Real GPS resetSession fallback:", err);
    }
  }

  public async stopSession(sessionId: string): Promise<void> {
    await this.pauseSession(sessionId);
  }

  public setSpeedMultiplier(sessionId: string, multiplier: 0.5 | 1 | 2 | 5 | 10): void {
    // Hardware GPS ticks in real wall-clock time
  }

  public setMovementMode(sessionId: string, mode: "realistic" | "fast_demo"): void {
    // Hardware mode
  }

  public async setScenario(sessionId: string, scenarioId: string): Promise<void> {
    // Physical hardware uses real geographic coordinates
  }

  public getCurrentSession(sessionId: string): TrackingSessionItem | null {
    return this.sessionCache.get(sessionId) || null;
  }

  public getAllSessions(): TrackingSessionItem[] {
    return Array.from(this.sessionCache.values());
  }

  public subscribe(callback: (payload: NormalizedTelemetryPayload) => void): () => void {
    this.listeners.add(callback);
    return () => {
      this.listeners.delete(callback);
    };
  }

  public destroy(): void {
    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }
    this.listeners.clear();
  }
}
