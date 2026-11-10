"use client";

import React, { useEffect, useRef, useState } from "react";
import "leaflet/dist/leaflet.css";
import { TrackingSessionItem, LatLng } from "../types/tracking";

interface TrackingMapProps {
  session: TrackingSessionItem;
  viewMode?: "live" | "history" | "geofence";
  onViewModeChange?: (mode: "live" | "history" | "geofence") => void;
  onOpenHistory?: () => void;
  customTrail?: LatLng[];
}

export default function TrackingMap({
  session,
  viewMode = "live",
  onViewModeChange,
  onOpenHistory,
  customTrail,
}: TrackingMapProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapInstanceRef = useRef<any>(null);
  const startMarkerRef = useRef<any>(null);
  const currentMarkerRef = useRef<any>(null);
  const polylineRef = useRef<any>(null);
  const geofenceCircleRef = useRef<any>(null);
  const tileLayerRef = useRef<any>(null);

  const [mapLoaded, setMapLoaded] = useState(false);
  const [mapLayer, setMapLayer] = useState<"streets" | "satellite">("streets");
  const [followMode, setFollowMode] = useState(false);
  const [showGeofence, setShowGeofence] = useState(false);

  // Determine category badge emoji / symbol
  const getCategoryIcon = (category: string) => {
    switch (category) {
      case "vehicles":
        return "🚗";
      case "motorcycles":
        return "🏍️";
      case "cameras":
        return "📸";
      case "fashion":
        return "👗";
      case "electronics":
        return "💻";
      default:
        return "📍";
    }
  };

  // 1. Initialize Leaflet Map
  useEffect(() => {
    let isMounted = true;
    let resizeObserver: ResizeObserver | null = null;

    async function initLeaflet() {
      if (!containerRef.current || mapInstanceRef.current) return;
      const L = (await import("leaflet")).default;
      if (!isMounted || !containerRef.current) return;

      // Default center around Dhaka
      const map = L.map(containerRef.current, {
        center: [session.current_lat || 23.8103, session.current_lng || 90.4125],
        zoom: 13,
        zoomControl: false,
        attributionControl: true,
      });

      // Default OpenStreetMap Tiles (100% Free, No API Key Required)
      tileLayerRef.current = L.tileLayer(
        "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
        {
          maxZoom: 19,
          attribution: "© OpenStreetMap contributors",
        }
      ).addTo(map);

      mapInstanceRef.current = map;
      setMapLoaded(true);

      // Force recalculation of container dimensions so map appears fully without cutoffs
      setTimeout(() => {
        if (isMounted && map) map.invalidateSize();
      }, 100);
      setTimeout(() => {
        if (isMounted && map) map.invalidateSize();
      }, 400);

      // Initial fit: make sure start location and current position appear fully in view
      if (session.start_lat && session.current_lat) {
        const bounds = L.latLngBounds([
          [session.start_lat, session.start_lng],
          [session.current_lat, session.current_lng],
        ]);
        (customTrail || session.travelled_path || []).forEach((p) => {
          bounds.extend([p.lat, p.lng]);
        });
        map.fitBounds(bounds, { padding: [60, 60], maxZoom: 14 });
      }

      // Attach ResizeObserver to keep tiles fully aligned on any layout adjustment
      if (typeof ResizeObserver !== "undefined" && containerRef.current) {
        resizeObserver = new ResizeObserver(() => {
          if (map) map.invalidateSize();
        });
        resizeObserver.observe(containerRef.current);
      }
    }

    initLeaflet();

    return () => {
      isMounted = false;
      if (resizeObserver) resizeObserver.disconnect();
      if (mapInstanceRef.current) {
        mapInstanceRef.current.remove();
        mapInstanceRef.current = null;
      }
    };
  }, []);

  // 2. Switch Tile Layer (Streets vs Satellite)
  useEffect(() => {
    if (!mapLoaded || !mapInstanceRef.current) return;

    (async () => {
      const L = (await import("leaflet")).default;
      const map = mapInstanceRef.current;
      if (!map) return;

      if (tileLayerRef.current) {
        map.removeLayer(tileLayerRef.current);
      }

      if (mapLayer === "satellite") {
        tileLayerRef.current = L.tileLayer(
          "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
          {
            maxZoom: 19,
            attribution: "Esri World Imagery",
          }
        ).addTo(map);
      } else {
        tileLayerRef.current = L.tileLayer(
          "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
          {
            maxZoom: 19,
            attribution: "© OpenStreetMap contributors",
          }
        ).addTo(map);
      }
    })();
  }, [mapLoaded, mapLayer]);

  // 3. Render Markers, Travelled Polyline, and Geofence
  useEffect(() => {
    if (!mapLoaded || !mapInstanceRef.current) return;

    let isMounted = true;
    (async () => {
      const L = (await import("leaflet")).default;
      if (!isMounted || !mapInstanceRef.current) return;
      const map = mapInstanceRef.current;

      // ── Start Marker ──
      if (startMarkerRef.current) startMarkerRef.current.remove();

      const startHtml = `
        <div class="flex flex-col items-center cursor-pointer select-none">
          <div class="px-2.5 py-1 rounded-xl bg-white shadow-md border-2 border-emerald-500 text-[11px] font-black text-emerald-800 whitespace-nowrap mb-1">
            Start (${session.start_location_name.split(",")[0] || "Banani"})
          </div>
          <div class="w-5 h-5 rounded-full bg-emerald-500 border-2 border-white shadow-lg flex items-center justify-center">
            <div class="w-2 h-2 rounded-full bg-white"></div>
          </div>
        </div>
      `;

      const startIcon = L.divIcon({
        className: "start-custom-pin",
        html: startHtml,
        iconSize: [120, 50],
        iconAnchor: [60, 48],
      });

      startMarkerRef.current = L.marker([session.start_lat, session.start_lng], {
        icon: startIcon,
      }).addTo(map);

      // ── Current Item Marker ──
      if (currentMarkerRef.current) currentMarkerRef.current.remove();

      const categoryEmoji = getCategoryIcon(session.category);
      const isVehicleOrBike = session.category === "vehicles" || session.category === "motorcycles";
      const isFashion = session.category === "fashion";
      const isMoving = session.movement_status === "MOVING";

      let markerStatusText = "";
      if (isFashion) {
        markerStatusText = isMoving
          ? `In Transit (Courier Delivery) · ${Math.round(session.speed_kmh)} km/h`
          : `At Event Venue · Stationary`;
      } else if (isVehicleOrBike) {
        markerStatusText = isMoving
          ? `Moving · ${Math.round(session.speed_kmh)} km/h`
          : `Stationary / Parked · ${Math.round(session.stationary_duration_seconds / 60)}m`;
      } else if (session.category === "cameras") {
        markerStatusText = isMoving
          ? `In Transit (Shoot Relocation) · ${Math.round(session.speed_kmh)} km/h`
          : `Stationary at Studio · Safe Zone`;
      } else if (session.category === "electronics") {
        markerStatusText = isMoving
          ? `In Transit · ${Math.round(session.speed_kmh)} km/h`
          : `Stationary at Desk · Safe Zone`;
      } else {
        markerStatusText = isMoving
          ? `Moving · ${Math.round(session.speed_kmh)} km/h`
          : `Stationary · Safe Zone`;
      }

      if (session.movement_status === "GPS_SIGNAL_LOST") {
        markerStatusText = "Signal Lost (Last Known)";
      } else if (session.movement_status === "PAUSED") {
        markerStatusText = "Paused";
      }

      const badgeGradient = isFashion
        ? "from-violet-600 to-fuchsia-600 shadow-violet-500/40"
        : session.category === "motorcycles"
        ? "from-rose-600 to-red-600 shadow-rose-500/40"
        : session.category === "cameras"
        ? "from-sky-600 to-blue-600 shadow-sky-500/40"
        : "from-blue-600 to-indigo-600 shadow-blue-500/40";

      const rotationTransform = isVehicleOrBike && isMoving ? `transform: rotate(${session.heading_deg}deg);` : "";

      const currentHtml = `
        <div class="relative flex flex-col items-center select-none group">
          <!-- Pulse wave rings -->
          ${
            isMoving
              ? `<div class="absolute -top-3 w-14 h-14 rounded-full ${isFashion ? "bg-violet-500/25" : "bg-blue-500/25"} animate-ping"></div>`
              : ""
          }
          <!-- Floating status tooltip pill -->
          <div class="px-3 py-1 rounded-xl bg-slate-900/95 text-white shadow-xl text-[11px] font-black tracking-wide border border-slate-700/80 mb-1.5 whitespace-nowrap flex items-center gap-1.5">
            <span class="w-2 h-2 rounded-full ${
              isMoving
                ? "bg-emerald-400 animate-pulse"
                : session.movement_status === "STATIONARY"
                ? "bg-amber-400"
                : "bg-rose-400"
            }"></span>
            <span>${markerStatusText}</span>
          </div>

          <!-- Main Vehicle / Asset Circle -->
          <div class="w-11 h-11 rounded-2xl bg-gradient-to-tr ${badgeGradient} border-2 border-white shadow-xl flex items-center justify-center text-xl text-white transition-transform duration-500"
               style="${rotationTransform}">
            ${categoryEmoji}
          </div>
        </div>
      `;

      const currentIcon = L.divIcon({
        className: "current-custom-marker",
        html: currentHtml,
        iconSize: [160, 80],
        iconAnchor: [80, 75],
      });

      currentMarkerRef.current = L.marker([session.current_lat, session.current_lng], {
        icon: currentIcon,
        zIndexOffset: 1000,
      }).addTo(map);

      // ── Travelled Route Line (ONLY ALREADY TRAVELLED COORDINATES!) ──
      if (polylineRef.current) polylineRef.current.remove();

      const rawPath = customTrail || session.travelled_path;
      const pathCoords: [number, number][] =
        rawPath.length > 0
          ? rawPath.map((p) => [p.lat, p.lng])
          : [[session.start_lat, session.start_lng], [session.current_lat, session.current_lng]];

      if (pathCoords.length > 1) {
        polylineRef.current = L.polyline(pathCoords, {
          color: "#3b82f6", // Electric vibrant blue
          weight: 5,
          opacity: 0.9,
          lineJoin: "round",
          lineCap: "round",
        }).addTo(map);
      }

      // ── Optional Geofence Circle ──
      if (geofenceCircleRef.current) geofenceCircleRef.current.remove();
      if (showGeofence || viewMode === "geofence") {
        geofenceCircleRef.current = L.circle([session.start_lat, session.start_lng], {
          radius: 12000, // 12km default safe radius
          color: "#8b5cf6",
          weight: 2,
          dashArray: "6, 6",
          fillColor: "#8b5cf6",
          fillOpacity: 0.06,
        }).addTo(map);
      }

      // ── Gentle Follow Mode (Only pans smoothly if item moved far from center) ──
      if (followMode) {
        const center = map.getCenter();
        const dist = Math.hypot(center.lat - session.current_lat, center.lng - session.current_lng);
        if (dist > 0.008) {
          map.panTo([session.current_lat, session.current_lng], {
            animate: true,
            duration: 1.2,
          });
        }
      }
    })();
  }, [session, customTrail, mapLoaded, followMode, showGeofence, viewMode]);

  // Handle Recenter on Current Item
  const handleRecenter = () => {
    if (!mapInstanceRef.current) return;
    mapInstanceRef.current.setView([session.current_lat, session.current_lng], 14, {
      animate: true,
      duration: 0.8,
    });
  };

  // Handle Fit Full Route
  const handleFitRoute = async () => {
    if (!mapInstanceRef.current) return;
    const L = (await import("leaflet")).default;
    const map = mapInstanceRef.current;
    const bounds = L.latLngBounds([
      [session.start_lat, session.start_lng],
      [session.current_lat, session.current_lng],
    ]);
    (customTrail || session.travelled_path || []).forEach((p) => {
      bounds.extend([p.lat, p.lng]);
    });
    map.fitBounds(bounds, { padding: [60, 60], maxZoom: 14 });
  };

  // Handle Zoom In / Out
  const handleZoomIn = () => {
    if (mapInstanceRef.current) mapInstanceRef.current.zoomIn();
  };
  const handleZoomOut = () => {
    if (mapInstanceRef.current) mapInstanceRef.current.zoomOut();
  };

  return (
    <div
      className="relative w-full h-[540px] min-h-[540px] rounded-3xl overflow-hidden border border-slate-200/90 shadow-sm bg-slate-100"
      style={{ minHeight: "540px" }}
    >
      {/* Map DOM Container */}
      <div ref={containerRef} className="w-full h-full z-0" />

      {/* ── Top Floating Action Bar (Live View | History | Geofence | Fit Route | Center Item) ── */}
      <div className="absolute top-4 left-4 right-4 z-[400] flex items-center justify-between gap-3 pointer-events-none">
        {/* Left View Mode Switcher */}
        <div className="bg-white/95 backdrop-blur-md p-1 rounded-2xl shadow-md border border-slate-200/90 flex items-center gap-1 text-xs font-black pointer-events-auto">
          <button
            type="button"
            onClick={() => onViewModeChange?.("live")}
            className={`px-3 py-1.5 rounded-xl transition-all cursor-pointer flex items-center gap-1.5 ${
              viewMode === "live"
                ? "bg-violet-600 text-white shadow-xs"
                : "text-slate-600 hover:text-slate-900"
            }`}
          >
            <span>🎯</span> Live View
          </button>

          <button
            type="button"
            onClick={() => {
              onViewModeChange?.("history");
              onOpenHistory?.();
            }}
            className={`px-3 py-1.5 rounded-xl transition-all cursor-pointer flex items-center gap-1.5 ${
              viewMode === "history"
                ? "bg-violet-600 text-white shadow-xs"
                : "text-slate-600 hover:text-slate-900"
            }`}
          >
            <span>⏱️</span> History
          </button>

          <button
            type="button"
            onClick={() => {
              setShowGeofence(!showGeofence);
              onViewModeChange?.(showGeofence ? "live" : "geofence");
            }}
            className={`px-3 py-1.5 rounded-xl transition-all cursor-pointer flex items-center gap-1.5 ${
              showGeofence || viewMode === "geofence"
                ? "bg-violet-600 text-white shadow-xs"
                : "text-slate-600 hover:text-slate-900"
            }`}
          >
            <span>🛡️</span> Geofence
          </button>
        </div>

        {/* Right Re-center Button, Fit Route & Layer Switcher */}
        <div className="flex items-center gap-2 pointer-events-auto">
          {/* Fit Full Route Button */}
          <button
            type="button"
            onClick={handleFitRoute}
            className="bg-white hover:bg-slate-50 text-slate-700 hover:text-violet-600 px-3 py-1.5 rounded-xl text-xs font-bold shadow-md border border-slate-200/90 flex items-center gap-1 transition-all cursor-pointer"
            title="Fit full route and area bounds into view"
          >
            <span>🗺️</span> Fit Route
          </button>

          {/* Layer switcher */}
          <div className="bg-white/95 backdrop-blur-md p-1 rounded-xl shadow-md border border-slate-200/90 flex items-center gap-1 text-xs font-bold">
            <button
              type="button"
              onClick={() => setMapLayer("streets")}
              className={`px-2.5 py-1 rounded-lg transition-all cursor-pointer ${
                mapLayer === "streets"
                  ? "bg-violet-600 text-white shadow-xs"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              Streets
            </button>
            <button
              type="button"
              onClick={() => setMapLayer("satellite")}
              className={`px-2.5 py-1 rounded-lg transition-all cursor-pointer ${
                mapLayer === "satellite"
                  ? "bg-violet-600 text-white shadow-xs"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              Satellite
            </button>
          </div>

          <button
            type="button"
            onClick={handleRecenter}
            className="bg-white hover:bg-slate-50 text-slate-700 hover:text-violet-600 px-3 py-1.5 rounded-xl text-xs font-bold shadow-md border border-slate-200/90 flex items-center gap-1 transition-all cursor-pointer"
            title="Center camera on current vehicle position"
          >
            <span>🎯</span> Center Item
          </button>
        </div>
      </div>

      {/* ── Bottom-Left Zoom & Follow Controls ── */}
      <div className="absolute bottom-4 left-4 z-[400] flex flex-col gap-2">
        <div className="bg-white/95 backdrop-blur-md rounded-2xl shadow-md border border-slate-200/90 overflow-hidden flex flex-col">
          <button
            type="button"
            onClick={handleZoomIn}
            className="w-8 h-8 flex items-center justify-center font-black text-base text-slate-700 hover:bg-slate-100 transition-colors border-b border-slate-100 cursor-pointer"
            title="Zoom In"
          >
            +
          </button>
          <button
            type="button"
            onClick={handleZoomOut}
            className="w-8 h-8 flex items-center justify-center font-black text-base text-slate-700 hover:bg-slate-100 transition-colors cursor-pointer"
            title="Zoom Out"
          >
            −
          </button>
        </div>

        {/* Follow item toggle button */}
        <button
          type="button"
          onClick={() => setFollowMode(!followMode)}
          className={`px-2.5 py-1.5 rounded-xl text-[11px] font-black shadow-md border transition-all cursor-pointer ${
            followMode
              ? "bg-violet-600 text-white border-violet-600"
              : "bg-white/95 text-slate-600 border-slate-200 hover:bg-slate-50"
          }`}
          title="Toggle automatic tracking camera follow"
        >
          {followMode ? "● Following" : "Follow Off"}
        </button>
      </div>

      {/* ── Bottom Legend (Asset Tracking Only: Start | Travelled Route) ── */}
      <div className="absolute bottom-4 left-28 z-[400] bg-white/95 backdrop-blur-md px-3.5 py-1.5 rounded-2xl shadow-md border border-slate-200/90 flex items-center gap-4 text-xs font-bold text-slate-700">
        <div className="flex items-center gap-1.5">
          <span className="w-2.5 h-2.5 rounded-full bg-emerald-500" />
          <span>Start Point</span>
        </div>
        <div className="flex items-center gap-1.5">
          <span className="w-2.5 h-2.5 rounded-full bg-blue-500" />
          <span>Travelled Trail</span>
        </div>
        {showGeofence && (
          <div className="flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-full bg-violet-400 border border-violet-600" />
            <span>Safe Zone (12km)</span>
          </div>
        )}
      </div>
    </div>
  );
}
