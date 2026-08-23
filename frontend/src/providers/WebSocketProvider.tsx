"use client";

import React, { createContext, useContext, useEffect, useState, useRef, useCallback } from "react";
import { useAuthStore } from "@/features/auth/authStore";
import { Notification, Message } from "@/types";

// ─── GPS telemetry types ─────────────────────────────────────────────────────

export interface GpsLocationUpdate {
  booking_id: string;
  lat: number;
  lng: number;
  speed_kmh: number;
  battery_pct: number | null;
  signal_strength: number | null;
  timestamp: string;
}

export interface GpsAlertUpdate {
  booking_id: string;
  alert_type: "geofence_breach" | "speed_alert" | "low_battery" | "signal_lost";
  message: string;
}

type GpsLocationListener = (update: GpsLocationUpdate) => void;
type GpsAlertListener = (alert: GpsAlertUpdate) => void;

// ─── Context ─────────────────────────────────────────────────────────────────

interface WebSocketContextType {
  isConnected: boolean;
  latestMessage: Message | null;
  latestNotification: Notification | null;
  /** Subscribe to GPS_LOCATION_UPDATE events. Returns an unsubscribe function. */
  onGpsLocation: (listener: GpsLocationListener) => () => void;
  /** Subscribe to GPS_ALERT events. Returns an unsubscribe function. */
  onGpsAlert: (listener: GpsAlertListener) => () => void;
}

const WebSocketContext = createContext<WebSocketContextType>({
  isConnected: false,
  latestMessage: null,
  latestNotification: null,
  onGpsLocation: () => () => {},
  onGpsAlert: () => () => {},
});

export const useWebSocket = () => useContext(WebSocketContext);

// ─── Provider ────────────────────────────────────────────────────────────────

export const WebSocketProvider = ({ children }: { children: React.ReactNode }) => {
  const { user, accessToken } = useAuthStore();
  const [isConnected, setIsConnected] = useState(false);
  const [latestMessage, setLatestMessage] = useState<Message | null>(null);
  const [latestNotification, setLatestNotification] = useState<Notification | null>(null);
  const ws = useRef<WebSocket | null>(null);

  // GPS listener registries (kept in refs to avoid stale closure issues)
  const gpsLocationListeners = useRef<Set<GpsLocationListener>>(new Set());
  const gpsAlertListeners = useRef<Set<GpsAlertListener>>(new Set());

  const onGpsLocation = useCallback((listener: GpsLocationListener) => {
    gpsLocationListeners.current.add(listener);
    return () => gpsLocationListeners.current.delete(listener);
  }, []);

  const onGpsAlert = useCallback((listener: GpsAlertListener) => {
    gpsAlertListeners.current.add(listener);
    return () => gpsAlertListeners.current.delete(listener);
  }, []);

  useEffect(() => {
    if (!user || !accessToken) {
      if (ws.current) {
        ws.current.close();
      }
      return;
    }

    const connectWs = () => {
      // Create WebSocket URL from API URL
      const apiUrl = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";
      const wsUrl = apiUrl.replace(/^http/, "ws") + `/ws?token=${accessToken}`;

      ws.current = new WebSocket(wsUrl);

      ws.current.onopen = () => {
        setIsConnected(true);
      };

      ws.current.onclose = () => {
        setIsConnected(false);
        // Only attempt to reconnect if user is still logged in
        if (useAuthStore.getState().user) {
          setTimeout(connectWs, 3000);
        }
      };

      ws.current.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);

          if (data.type === "NEW_MESSAGE") {
            setLatestMessage(data.message);
          } else if (data.type === "NEW_NOTIFICATION") {
            setLatestNotification(data.notification);
          } else if (data.type === "GPS_LOCATION_UPDATE") {
            const update: GpsLocationUpdate = data.data;
            gpsLocationListeners.current.forEach((fn) => fn(update));
          } else if (data.type === "GPS_ALERT") {
            const alert: GpsAlertUpdate = data.data;
            gpsAlertListeners.current.forEach((fn) => fn(alert));
          }
        } catch (e) {
          console.error("Failed to parse websocket message", e);
        }
      };
    };

    connectWs();

    return () => {
      if (ws.current) {
        ws.current.close();
      }
    };
  }, [user, accessToken]);

  return (
    <WebSocketContext.Provider value={{ isConnected, latestMessage, latestNotification, onGpsLocation, onGpsAlert }}>
      {children}
    </WebSocketContext.Provider>
  );
};

