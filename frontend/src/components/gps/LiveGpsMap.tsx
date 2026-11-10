"use client";

import React, { useEffect, useRef, useState } from "react";

export interface GpsLocationWaypoint {
  lat: number;
  lng: number;
  address: string;
  speed_kmh?: number;
  landmark?: string;
}

export interface MapSessionItem {
  booking_id: string;
  product_title: string;
  category: "fashion" | "vehicles" | "cameras" | "electronics" | "apartments" | "sports" | "furniture" | "books" | "general";
  tracker_id: string;
  status: string;
  current_lat: number;
  current_lng: number;
  current_address: string;
  current_speed_kmh: number;
  battery_pct: number;
  battery_label?: string; // e.g. "Micro Tag Battery" vs "12V Vehicle Power"
  signal_strength: number;
  geofence_active: boolean;
  geofence_radius_km: number;
  home_lat: number;
  home_lng: number;
  home_address?: string;
  renter_name?: string;
  started_at?: string;
  movement_state?: string; // "At Event Venue" | "In Transit" | "Stationary at Studio"
  security_state?: string; // "Tamper Seal Intact" | "Inside Geofence"
  waypoints: GpsLocationWaypoint[];
}

interface LiveGpsMapProps {
  sessions: MapSessionItem[];
  selectedId: string | null;
  onSelect: (bookingId: string) => void;
  trail: { lat: number; lng: number }[];
}

export default function LiveGpsMap({
  sessions,
  selectedId,
  onSelect,
  trail,
}: LiveGpsMapProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapInstanceRef = useRef<any>(null);
  const markersRef = useRef<Record<string, any>>({});
  const polylineRef = useRef<any>(null);
  const circleRef = useRef<any>(null);
  const activeTileLayerRef = useRef<any>(null);
  const [mapLoaded, setMapLoaded] = useState(false);
  const [mapLayerMode, setMapLayerMode] = useState<"streets" | "satellite">("streets");

  const selectedSession = sessions.find((s) => s.booking_id === selectedId) || sessions[0];

  // Helper for category emoji / icon
  const getCategoryBadge = (category: string) => {
    switch (category) {
      case "fashion":
        return "👗";
      case "vehicles":
        return "🚗";
      case "cameras":
        return "📸";
      case "electronics":
        return "💻";
      case "apartments":
        return "🏠";
      case "sports":
        return "🚴";
      default:
        return "📦";
    }
  };

  // Initialize Leaflet Map
  useEffect(() => {
    let isMounted = true;

    async function initMap() {
      if (!containerRef.current || mapInstanceRef.current) return;

      const L = (await import("leaflet")).default;
      if (!isMounted || !containerRef.current) return;

      // Center in Dhaka by default (Dhanmondi / Gulshan corridor)
      const initialLat = selectedSession?.current_lat || 23.7538;
      const initialLng = selectedSession?.current_lng || 90.3762;

      const map = L.map(containerRef.current, {
        center: [initialLat, initialLng],
        zoom: 14,
        zoomControl: true,
        attributionControl: false,
      });

      // 100% Free OpenStreetMap HOT tiles — No API key needed, high quality streets
      activeTileLayerRef.current = L.tileLayer(
        "https://{s}.tile.openstreetmap.fr/hot/{z}/{x}/{y}.png",
        {
          maxZoom: 19,
          subdomains: ["a", "b"],
          attribution: "© OpenStreetMap contributors",
        }
      ).addTo(map);

      mapInstanceRef.current = map;
      setMapLoaded(true);
    }

    initMap();

    return () => {
      isMounted = false;
      if (mapInstanceRef.current) {
        mapInstanceRef.current.remove();
        mapInstanceRef.current = null;
      }
    };
  }, []);

  // Switch Tile Layer between Streets and Satellite (Both 100% Free, NO API Key needed)
  useEffect(() => {
    if (!mapLoaded || !mapInstanceRef.current) return;

    (async () => {
      const L = (await import("leaflet")).default;
      const map = mapInstanceRef.current;
      if (!map) return;

      if (activeTileLayerRef.current) {
        map.removeLayer(activeTileLayerRef.current);
      }

      if (mapLayerMode === "satellite") {
        activeTileLayerRef.current = L.tileLayer(
          "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
          {
            maxZoom: 19,
            attribution: "Esri World Imagery",
          }
        ).addTo(map);
      } else {
        activeTileLayerRef.current = L.tileLayer(
          "https://{s}.tile.openstreetmap.fr/hot/{z}/{x}/{y}.png",
          {
            maxZoom: 19,
            subdomains: ["a", "b"],
            attribution: "© OpenStreetMap contributors",
          }
        ).addTo(map);
      }
    })();
  }, [mapLoaded, mapLayerMode]);

  // Update Markers, Trail, and Geofence whenever sessions or selectedId change
  useEffect(() => {
    if (!mapLoaded || !mapInstanceRef.current) return;

    let isMounted = true;
    (async () => {
      const L = (await import("leaflet")).default;
      if (!isMounted || !mapInstanceRef.current) return;
      const map = mapInstanceRef.current;

      // Clean existing markers
      Object.values(markersRef.current).forEach((m) => m.remove());
      markersRef.current = {};

      if (polylineRef.current) {
        polylineRef.current.remove();
        polylineRef.current = null;
      }
      if (circleRef.current) {
        circleRef.current.remove();
        circleRef.current = null;
      }

      // 1. Draw all session markers
      sessions.forEach((s) => {
        const isSelected = s.booking_id === selectedId;
        const emoji = getCategoryBadge(s.category);

        const customHtml = `
          <div class="relative group cursor-pointer flex flex-col items-center">
            ${
              isSelected
                ? `<div class="absolute -top-1 w-10 h-10 rounded-full bg-violet-500/25 animate-ping"></div>`
                : ""
            }
            <div class="w-9 h-9 rounded-2xl flex items-center justify-center shadow-lg border-2 text-base transition-transform duration-300 ${
              isSelected
                ? "bg-violet-600 border-white text-white scale-110 shadow-violet-500/40"
                : "bg-white border-slate-300 hover:scale-105"
            }">
              ${emoji}
            </div>
            <div class="mt-1 px-2 py-0.5 rounded-md text-[10px] font-black tracking-tight whitespace-nowrap shadow-sm border ${
              isSelected
                ? "bg-slate-900 text-white border-slate-800"
                : "bg-white/95 text-slate-700 border-slate-200"
            }">
              ${s.product_title.length > 18 ? s.product_title.slice(0, 16) + "…" : s.product_title}
            </div>
          </div>
        `;

        const icon = L.divIcon({
          className: "gps-custom-marker",
          html: customHtml,
          iconSize: [40, 48],
          iconAnchor: [20, 24],
        });

        const marker = L.marker([s.current_lat, s.current_lng], { icon }).addTo(map);

        marker.on("click", () => {
          onSelect(s.booking_id);
        });

        // Popup with rich location details
        const popupContent = `
          <div style="font-family: 'Inter', sans-serif; padding: 4px; min-width: 220px;">
            <div style="font-size: 11px; font-weight: 800; color: #4338ca; text-transform: uppercase; margin-bottom: 2px;">
              ${emoji} ${s.category.toUpperCase()} ITEM
            </div>
            <div style="font-size: 13px; font-weight: 800; color: #0f172a; margin-bottom: 4px;">
              ${s.product_title}
            </div>
            <div style="font-size: 11px; color: #475569; margin-bottom: 6px; line-height: 1.4;">
              📍 <b>Current Location:</b><br/>${s.current_address}
            </div>
            <div style="font-size: 10px; background: #f8fafc; padding: 6px; border-radius: 8px; border: 1px solid #e2e8f0; line-height: 1.5;">
              <div>👤 <b>Renter:</b> ${s.renter_name || "Verified Customer"}</div>
              <div>🛡️ <b>Status:</b> ${s.security_state || "Inside Geofence Zone"}</div>
              <div>⚡ <b>Tracker:</b> ${s.battery_pct}% (${s.battery_label || "Active Tag"})</div>
            </div>
          </div>
        `;
        marker.bindPopup(popupContent);

        markersRef.current[s.booking_id] = marker;
      });

      // 2. Draw Geofence and Trail for Selected Session
      if (selectedSession) {
        // Draw Geofence Circle around home / origin
        circleRef.current = L.circle([selectedSession.home_lat, selectedSession.home_lng], {
          radius: selectedSession.geofence_radius_km * 1000,
          color: "#7c3aed",
          weight: 1.5,
          dashArray: "6, 6",
          fillColor: "#7c3aed",
          fillOpacity: 0.05,
        }).addTo(map);

        // Draw Breadcrumb Route Trail
        const latLngs: [number, number][] =
          trail.length > 0
            ? trail.map((t) => [t.lat, t.lng] as [number, number])
            : [
                [selectedSession.home_lat, selectedSession.home_lng],
                [selectedSession.current_lat, selectedSession.current_lng],
              ];

        if (latLngs.length > 1) {
          polylineRef.current = L.polyline(latLngs, {
            color: "#6366f1",
            weight: 4,
            opacity: 0.8,
            dashArray: "1, 8",
            lineCap: "round",
          }).addTo(map);
        }

        // Center map smoothly to the selected item
        map.panTo([selectedSession.current_lat, selectedSession.current_lng], {
          animate: true,
          duration: 0.8,
        });
      }
    })();

    return () => {
      isMounted = false;
    };
  }, [mapLoaded, sessions, selectedId, trail]);

  // Map Controls: Center on current item
  const handleRecenter = () => {
    if (mapInstanceRef.current && selectedSession) {
      mapInstanceRef.current.setView([selectedSession.current_lat, selectedSession.current_lng], 15, {
        animate: true,
      });
    }
  };

  return (
    <div className="relative w-full h-[540px] rounded-3xl overflow-hidden shadow-inner border border-slate-200">
      <div ref={containerRef} className="w-full h-full" />

      {/* Floating Map Overlays */}
      <div className="absolute top-4 left-4 z-[400] flex flex-col gap-2">
        {/* Dhaka Live Map Pill */}
        <div className="bg-white/95 backdrop-blur-md px-3 py-1.5 rounded-xl shadow-md border border-slate-200/80 flex items-center gap-2 text-xs font-bold text-slate-800">
          <span className="w-2.5 h-2.5 rounded-full bg-emerald-500 animate-pulse" />
          <span>Dhaka Metro Area Map · {mapLayerMode === "satellite" ? "Satellite View" : "Street View"}</span>
        </div>

        {/* Selected Item Location Alert Card */}
        {selectedSession && (
          <div className="bg-slate-900/90 backdrop-blur-md text-white p-3 rounded-2xl shadow-xl border border-slate-700/80 max-w-xs space-y-1 animate-in fade-in slide-in-from-top-2">
            <div className="flex items-center gap-1.5 text-[10px] font-black uppercase tracking-wider text-violet-400">
              <span>{getCategoryBadge(selectedSession.category)}</span>
              <span>{selectedSession.movement_state || "Live Telemetry"}</span>
            </div>
            <div className="text-xs font-extrabold text-slate-100 line-clamp-1">
              {selectedSession.product_title}
            </div>
            <div className="text-[11px] text-slate-300 leading-snug flex items-start gap-1">
              <span className="text-rose-400 shrink-0">📍</span>
              <span>{selectedSession.current_address}</span>
            </div>
          </div>
        )}
      </div>

      {/* Floating Map Action Buttons */}
      <div className="absolute bottom-4 right-4 z-[400] flex items-center gap-2">
        {/* Layer Mode Toggle */}
        <div className="bg-white/95 backdrop-blur-md p-1 rounded-xl shadow-md border border-slate-200 flex items-center gap-1 text-xs font-bold">
          <button
            type="button"
            onClick={() => setMapLayerMode("streets")}
            className={`px-2.5 py-1.5 rounded-lg transition-all cursor-pointer ${
              mapLayerMode === "streets"
                ? "bg-violet-600 text-white shadow-xs"
                : "text-slate-600 hover:text-slate-900"
            }`}
          >
            🗺️ Streets
          </button>
          <button
            type="button"
            onClick={() => setMapLayerMode("satellite")}
            className={`px-2.5 py-1.5 rounded-lg transition-all cursor-pointer ${
              mapLayerMode === "satellite"
                ? "bg-violet-600 text-white shadow-xs"
                : "text-slate-600 hover:text-slate-900"
            }`}
          >
            🛰️ Satellite
          </button>
        </div>

        <button
          type="button"
          onClick={handleRecenter}
          className="bg-white hover:bg-slate-50 text-slate-700 hover:text-indigo-600 px-3 py-2 rounded-xl text-xs font-bold shadow-md border border-slate-200 flex items-center gap-1.5 transition-all cursor-pointer"
        >
          <span>🎯</span> Re-center Item
        </button>
      </div>
    </div>
  );
}
