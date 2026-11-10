"use client";

import React, { useState, useEffect, useRef, useCallback, Suspense } from "react";
import { useSearchParams } from "next/navigation";
import AppShell from "@/components/layout/AppShell";
import { useAuthStore } from "@/features/auth/authStore";
import {
  MapPin,
  Calendar,
  Radio,
  Info,
  Clock,
  Sparkles,
  SlidersHorizontal,
} from "lucide-react";

import { TrackingSessionItem, LatLng, MovementStatus } from "@/features/tracking/types/tracking";
import apiClient from "@/lib/axios";
import TrackingSummary from "@/features/tracking/components/TrackingSummary";
import TrackingMap from "@/features/tracking/components/TrackingMap";
import TrackingItemDetails from "@/features/tracking/components/TrackingItemDetails";
import MovementTimeline from "@/features/tracking/components/MovementTimeline";
import HistoryModal from "@/features/tracking/components/HistoryModal";

function mapBackendSessionToItem(s: any): TrackingSessionItem {
  const cat = (s.asset_category || "").toLowerCase();
  const normalizedCat =
    cat.includes("fashion") || cat.includes("cloth") || cat.includes("apparel") || cat.includes("lehenga")
      ? "fashion"
      : cat.includes("motorcycle") || cat.includes("bike") || cat.includes("cbr")
      ? "motorcycles"
      : cat.includes("camera") || cat.includes("sony")
      ? "cameras"
      : cat.includes("electronic") || cat.includes("tech") || cat.includes("laptop") || cat.includes("macbook")
      ? "electronics"
      : "vehicles";

  const period =
    s.rental_start_date && s.rental_end_date
      ? `${new Date(s.rental_start_date).toLocaleDateString("en-US", {
          month: "short",
          day: "numeric",
        })} – ${new Date(s.rental_end_date).toLocaleDateString("en-US", {
          month: "short",
          day: "numeric",
          year: "numeric",
        })}`
      : "Active Rental Period";

  const startTimeStr = s.started_at
    ? new Date(s.started_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
    : "09:00 AM";

  const startPt: LatLng = {
    lat: Number(s.starting_latitude),
    lng: Number(s.starting_longitude),
    name: s.start_location_name || "Starting Point",
    time: startTimeStr,
  };

  const currentPt: LatLng = {
    lat: Number(s.last_latitude),
    lng: Number(s.last_longitude),
    name: s.last_location_name || "Current Location",
    time: "Just now",
  };

  return {
    id: s.id,
    device_code: s.device_code || "GPS-DEVICE-001",
    booking_id: s.booking_id || s.id,
    product_id: s.asset_id,
    product_title: s.asset_title || "Rented Asset",
    product_image: s.asset_image || "/images/placeholders/product.png",
    category: normalizedCat,
    renter_name: s.renter_name || "Active Renter",
    rental_period: period,

    start_lat: Number(s.starting_latitude),
    start_lng: Number(s.starting_longitude),
    start_location_name: s.start_location_name || "Starting Point",
    start_time: startTimeStr,

    current_lat: Number(s.last_latitude),
    current_lng: Number(s.last_longitude),
    current_location_name: s.last_location_name || "Current Location",
    speed_kmh: Number(s.current_speed_kmh) || 0,
    heading_deg: Number(s.current_heading) || 0,
    heading_cardinal: s.heading_cardinal || "N",
    distance_travelled_km: Number(s.total_distance_km) || 0,
    movement_status: (s.movement_status as MovementStatus) || "STATIONARY",
    stationary_duration_seconds: s.stationary_duration_seconds || 0,
    last_updated: s.last_location_updated_at ? "Just now" : "Online",
    signal_status: s.signal_status === "NO_SIGNAL" ? "LOST" : s.signal_status === "POOR" ? "WEAK" : "EXCELLENT",
    battery_pct: s.battery_pct ?? 100,
    battery_label:
      normalizedCat === "fashion"
        ? "BLE Asset Tag (Battery: 100%)"
        : normalizedCat === "vehicles"
        ? "12V Vehicle Hardwire GPS"
        : "Rechargeable Asset Tracker",

    scenario_id: s.device_code || "CITY_MOVEMENT",
    travelled_path: [startPt, currentPt],
    breadcrumbs: [],
    timeline: [
      {
        id: "start",
        time: startTimeStr,
        title: "Started",
        location_name: s.start_location_name || "Starting Point",
        status: "STATIONARY",
        lat: Number(s.starting_latitude),
        lng: Number(s.starting_longitude),
      },
      {
        id: "current",
        time: "Currently Here",
        title: s.movement_status === "MOVING" ? "On the Move" : "Stationary",
        location_name: s.last_location_name || "Current Location",
        status: (s.movement_status as MovementStatus) || "STATIONARY",
        lat: Number(s.last_latitude),
        lng: Number(s.last_longitude),
        is_current: true,
      },
    ],
  };
}

function OwnerGpsTrackingContent() {
  const { user } = useAuthStore();
  const searchParams = useSearchParams();
  const targetBookingId = searchParams.get("booking_id");
  const targetCategory = searchParams.get("category");
  const targetTitle = searchParams.get("title");

  // Prevent URL query params from overriding user-selected tabs after initial mount
  const initialSelectionDone = useRef(false);

  // Fleet state
  const [fleet, setFleet] = useState<TrackingSessionItem[]>([]);
  const [selectedId, setSelectedId] = useState<string>("");
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [isRunning, setIsRunning] = useState<boolean>(true);

  const [viewMode, setViewMode] = useState<"live" | "history" | "geofence">("live");
  const [isHistoryOpen, setIsHistoryOpen] = useState<boolean>(false);
  const [customTrailScrub, setCustomTrailScrub] = useState<LatLng[] | undefined>(undefined);

  // 1. Initial Load of Database-Backed Tracking Sessions
  useEffect(() => {
    async function fetchSessions() {
      try {
        setIsLoading(true);
        const res = await apiClient.get("/tracking/sessions");
        const data = Array.isArray(res.data) ? res.data : [];

        if (data.length > 0) {
          const mapped = data.map(mapBackendSessionToItem);
          setFleet(mapped);

          // Only apply URL param selection on first load
          if (!initialSelectionDone.current) {
            initialSelectionDone.current = true;
            if (targetBookingId) {
              const match = mapped.find(
                (s) =>
                  s.booking_id === targetBookingId ||
                  s.id === targetBookingId ||
                  s.id === `booking-${targetBookingId}`
              );
              setSelectedId(match ? match.id : mapped[0].id);
            } else if (targetCategory || targetTitle) {
              const match = mapped.find((s) => {
                if (targetCategory && s.category === targetCategory) return true;
                if (targetTitle && s.product_title.toLowerCase().includes(targetTitle.toLowerCase())) return true;
                return false;
              });
              setSelectedId(match ? match.id : mapped[0].id);
            } else {
              setSelectedId(mapped[0].id);
            }
          }
        }
      } catch (err) {
        console.warn("Failed to load /tracking/sessions from backend:", err);
      } finally {
        setIsLoading(false);
      }
    }

    fetchSessions();
  }, [user?.id]);

  // Active selected session
  const activeSession = fleet.find((s) => s.id === selectedId) || fleet[0];

  // 2. Fetch Stored Breadcrumb History from DB whenever selected session changes
  useEffect(() => {
    if (!activeSession?.id) return;

    let isMounted = true;
    async function loadHistory() {
      try {
        const res = await apiClient.get(`/tracking/sessions/${activeSession.id}/history`);
        if (!isMounted) return;

        const readings = res.data?.readings;
        if (Array.isArray(readings) && readings.length > 0) {
          const recordedPts: LatLng[] = readings.map((r: any) => ({
            lat: Number(r.latitude),
            lng: Number(r.longitude),
            name: r.location_name || `${Number(r.latitude).toFixed(4)}°N, ${Number(r.longitude).toFixed(4)}°E`,
            time: new Date(r.recorded_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
          }));

          setFleet((prev) =>
            prev.map((s) => {
              if (s.id !== activeSession.id) return s;
              return {
                ...s,
                travelled_path: recordedPts,
              };
            })
          );
        }
      } catch (err) {
        console.warn("Failed to load breadcrumb history:", err);
      }
    }

    loadHistory();
    return () => {
      isMounted = false;
    };
  }, [activeSession?.id]);

  // 3. Real-time Telemetry Polling & Live Updates (Every 2.5s from Database)
  useEffect(() => {
    if (!activeSession?.id) return;

    const interval = setInterval(async () => {
      try {
        const res = await apiClient.get(`/tracking/sessions/${activeSession.id}/latest`);
        const latest = res.data;
        if (!latest) return;

        setFleet((prev) =>
          prev.map((s) => {
            if (s.id !== activeSession.id) return s;

            const newLat = Number(latest.latitude);
            const newLng = Number(latest.longitude);
            const newName = latest.location_name || s.current_location_name;

            // Append to path if moved
            const currentPath = [...s.travelled_path];
            const lastPoint = currentPath[currentPath.length - 1];
            if (!lastPoint || Math.abs(lastPoint.lat - newLat) > 0.00005 || Math.abs(lastPoint.lng - newLng) > 0.00005) {
              currentPath.push({
                lat: newLat,
                lng: newLng,
                name: newName,
                time: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
              });
            }

            return {
              ...s,
              current_lat: newLat,
              current_lng: newLng,
              current_location_name: newName,
              speed_kmh: Number(latest.speed_kmh) || 0,
              heading_deg: Number(latest.heading) || 0,
              heading_cardinal: latest.heading_cardinal || s.heading_cardinal,
              distance_travelled_km: Number(latest.total_distance_km) || s.distance_travelled_km,
              movement_status: (latest.movement_status as MovementStatus) || s.movement_status,
              stationary_duration_seconds: latest.stationary_duration_seconds ?? s.stationary_duration_seconds,
              battery_pct: latest.battery_pct ?? s.battery_pct,
              signal_status: latest.signal_status === "NO_SIGNAL" ? "LOST" : "EXCELLENT",
              last_updated: "Just now",
              travelled_path: currentPath,
            };
          })
        );
      } catch (err) {
        // Polling silent catch
      }
    }, 2500);

    return () => clearInterval(interval);
  }, [activeSession?.id]);

  // Dedicated selection handler that keeps URL in sync without bounce
  const handleSelectSession = (id: string) => {
    setCustomTrailScrub(undefined);
    setSelectedId(id);
    initialSelectionDone.current = true;

    if (typeof window !== "undefined") {
      const url = new URL(window.location.href);
      url.searchParams.delete("booking_id");
      url.searchParams.delete("category");
      url.searchParams.delete("title");
      window.history.replaceState(null, "", url.pathname);
    }
  };

  // Control handlers — routed to backend simulation service
  const handleTogglePlay = async () => {
    if (!activeSession?.device_code) return;
    const nextState = !isRunning;
    setIsRunning(nextState);

    try {
      await apiClient.post(`/tracking/simulation/devices/${activeSession.device_code}/control`, {
        action: nextState ? "resume" : "pause",
      });
    } catch (err) {
      console.warn("Error toggling simulation:", err);
    }
  };

  const handleReset = async () => {
    if (!activeSession?.device_code) return;
    setCustomTrailScrub(undefined);

    try {
      await apiClient.post(`/tracking/simulation/devices/${activeSession.device_code}/control`, {
        action: "reset",
        reset_to_start: true,
      });
      // Re-fetch latest coordinates
      const res = await apiClient.get(`/tracking/sessions/${activeSession.id}/latest`);
      if (res.data) {
        setFleet((prev) =>
          prev.map((s) => {
            if (s.id !== activeSession.id) return s;
            return {
              ...s,
              current_lat: Number(res.data.latitude),
              current_lng: Number(res.data.longitude),
              current_location_name: res.data.location_name,
              speed_kmh: 0,
              movement_status: "STATIONARY",
              travelled_path: [
                {
                  lat: Number(res.data.latitude),
                  lng: Number(res.data.longitude),
                  name: res.data.location_name,
                },
              ],
            };
          })
        );
      }
    } catch (err) {
      console.warn("Error resetting simulation:", err);
    }
  };

  const handleScrubHistory = (index: number) => {
    if (activeSession && index >= 0 && index < activeSession.travelled_path.length) {
      const slice = activeSession.travelled_path.slice(0, index + 1);
      setCustomTrailScrub(slice);
    }
  };

  if (isLoading && fleet.length === 0) {
    return (
      <AppShell>
        <div className="p-12 text-center text-slate-500 font-sans min-h-screen bg-[#F8FAFC]">
          <div className="w-8 h-8 border-4 border-violet-600 border-t-transparent rounded-full animate-spin mx-auto mb-4" />
          Connecting to Live GPS Asset Tracking Pipeline...
        </div>
      </AppShell>
    );
  }

  if (!activeSession) {
    return (
      <AppShell>
        <div className="p-12 text-center text-slate-500 font-sans min-h-screen bg-[#F8FAFC]">
          No active tracking sessions found. Please activate GPS tracking for rented items.
        </div>
      </AppShell>
    );
  }

  return (
    <AppShell>
      <div className="p-4 sm:p-6 lg:p-8 font-sans text-slate-800 space-y-6 max-w-[1600px] mx-auto pb-24">
        {/* ── Top Header Section ── */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex items-center gap-3.5">
            <div className="w-12 h-12 rounded-2xl bg-violet-600 text-white flex items-center justify-center shadow-lg shadow-violet-200 shrink-0">
              <MapPin size={26} className="text-white" />
            </div>
            <div>
              <div className="flex items-center gap-2.5">
                <h1 className="text-2xl sm:text-3xl font-black text-slate-900 tracking-tight">
                  GPS Tracking
                </h1>
              </div>
              <p className="text-xs sm:text-sm text-slate-500 font-medium">
                Know where your rented items are right now (Database-Driven Live Telemetry)
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3 flex-wrap">
            {/* Simulation Status Badge */}
            <div className="flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs font-black shadow-xs">
              <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
              <span>PostgreSQL Ingestion Active</span>
              <Info size={13} className="text-emerald-600 cursor-pointer" />
            </div>

            {/* Date Pill */}
            <div className="flex items-center gap-2 px-3.5 py-1.5 rounded-xl bg-white border border-slate-200 text-slate-700 text-xs font-bold shadow-xs">
              <Calendar size={13} className="text-slate-400" />
              <span>Dhaka Metro Area</span>
            </div>
          </div>
        </div>

        {/* ── Fleet Item Switcher Pill Bar ── */}
        <div className="flex items-center gap-2 overflow-x-auto pb-1 max-w-full scrollbar-thin">
          <span className="text-xs font-bold text-slate-500 uppercase tracking-wider shrink-0 mr-1 flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
            Rented Items ({fleet.length}):
          </span>

          {fleet.map((item) => {
            const isSelected = item.id === activeSession.id;
            const categoryEmoji =
              item.category === "fashion"
                ? "👗"
                : item.category === "motorcycles"
                ? "🏍️"
                : item.category === "cameras"
                ? "📸"
                : item.category === "electronics"
                ? "💻"
                : "🚗";

            return (
              <button
                key={item.id}
                type="button"
                onClick={() => handleSelectSession(item.id)}
                className={`px-3.5 py-2 rounded-xl text-xs font-black shrink-0 flex items-center gap-2 border transition-all cursor-pointer ${
                  isSelected
                    ? "bg-violet-600 text-white border-violet-600 shadow-sm shadow-violet-200"
                    : "bg-white text-slate-700 border-slate-200 hover:border-slate-300 hover:bg-slate-50"
                }`}
              >
                <span className="text-sm">{categoryEmoji}</span>
                <span className="max-w-[170px] truncate">{item.product_title}</span>
                <span
                  className={`text-[9px] px-1.5 py-0.5 rounded-md font-extrabold uppercase ${
                    isSelected ? "bg-white/20 text-white" : "bg-emerald-50 text-emerald-700 border border-emerald-200"
                  }`}
                >
                  {item.category === "fashion"
                    ? "Fashion"
                    : item.category === "motorcycles"
                    ? "Bike"
                    : item.category === "cameras"
                    ? "Camera"
                    : item.category === "electronics"
                    ? "Tech"
                    : "Vehicle"}
                </span>
              </button>
            );
          })}
        </div>

        {/* ── Top Summary Metric Cards (4 Cards) ── */}
        <TrackingSummary session={activeSession} />

        {/* ── Main 2-Column Grid: Map + Right Panel ── */}
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-6">
          {/* Left Column (8 cols): Interactive Map, Timeline, and Controls */}
          <div className="xl:col-span-8 space-y-6">
            {/* Leaflet Dhaka Map */}
            <TrackingMap
              session={activeSession}
              viewMode={viewMode}
              onViewModeChange={(mode) => setViewMode(mode)}
              onOpenHistory={() => setIsHistoryOpen(true)}
              customTrail={customTrailScrub}
            />

            {/* Movement Timeline */}
            <MovementTimeline
              checkpoints={activeSession.timeline}
              category={activeSession.category}
              isMoving={activeSession.movement_status === "MOVING"}
              onSelectLocation={() => {}}
            />
          </div>

          {/* Right Column (4 cols): Item Details, Rental Info & Telemetry */}
          <div className="xl:col-span-4 space-y-6">
            <TrackingItemDetails
              session={activeSession}
              isRunning={isRunning}
              onTogglePlay={handleTogglePlay}
              onReset={handleReset}
              onViewHistory={() => setIsHistoryOpen(true)}
            />
          </div>
        </div>

        {/* ── History & Route Playback Modal (Shows Place Names & Real Coordinates) ── */}
        <HistoryModal
          isOpen={isHistoryOpen}
          onClose={() => {
            setIsHistoryOpen(false);
            setCustomTrailScrub(undefined);
          }}
          session={activeSession}
          onScrubHistory={handleScrubHistory}
        />
      </div>
    </AppShell>
  );
}

export default function OwnerGpsTrackingPage() {
  return (
    <Suspense
      fallback={
        <AppShell>
          <div className="p-12 text-center text-slate-500 font-sans min-h-screen bg-[#F8FAFC]">
            <div className="w-8 h-8 border-4 border-violet-600 border-t-transparent rounded-full animate-spin mx-auto mb-4" />
            Loading GPS Asset Tracking System...
          </div>
        </AppShell>
      }
    >
      <OwnerGpsTrackingContent />
    </Suspense>
  );
}
