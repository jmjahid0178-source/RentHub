"use client";

import React from "react";
import Image from "next/image";
import { MapPin, Gauge, Activity, Radio, ShieldCheck } from "lucide-react";
import { TrackingSessionItem } from "../types/tracking";

interface TrackingSummaryProps {
  session: TrackingSessionItem;
}

export default function TrackingSummary({ session }: TrackingSummaryProps) {
  // Calculate a visual progress percentage based on travelled distance vs estimated leg (capped at 100%)
  const progressPct = Math.min(
    100,
    Math.max(12, Math.round((session.distance_travelled_km / 12.5) * 100))
  );

  // SVG circular progress parameters
  const radius = 22;
  const circumference = 2 * Math.PI * radius;
  const strokeDashoffset = circumference - (progressPct / 100) * circumference;

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
      {/* 1. Tracked Item Card */}
      <div className="bg-white rounded-2xl p-4 border border-slate-200/80 shadow-xs flex items-center gap-3.5 hover:shadow-sm transition-shadow">
        <div className="relative w-16 h-14 rounded-xl overflow-hidden bg-slate-100 shrink-0 border border-slate-200/70">
          <Image
            src={session.product_image}
            alt={session.product_title}
            fill
            className="object-cover"
            sizes="64px"
          />
        </div>
        <div className="min-w-0 flex-1">
          <h3 className="text-sm font-extrabold text-slate-900 truncate">
            {session.product_title}
          </h3>
          <div className="flex items-center gap-1.5 mt-1">
            <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
            <span className="text-xs font-bold text-emerald-600">Currently Rented</span>
          </div>
        </div>
      </div>

      {/* 2. Current Location Card */}
      <div className="bg-white rounded-2xl p-4 border border-slate-200/80 shadow-xs flex items-center gap-3.5 hover:shadow-sm transition-shadow">
        <div className="w-12 h-12 rounded-xl bg-violet-50 text-violet-600 flex items-center justify-center shrink-0 border border-violet-100">
          <MapPin size={22} className="text-violet-600" />
        </div>
        <div className="min-w-0 flex-1">
          <p className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
            Current Location
          </p>
          <p className="text-sm font-extrabold text-slate-900 truncate mt-0.5">
            {session.current_location_name}
          </p>
          <div className="flex items-center gap-1.5 mt-0.5">
            <span className="text-[11px] font-medium text-slate-500">
              Updated: {session.last_updated}
            </span>
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
          </div>
        </div>
      </div>

      {/* 3. Speed / Security Status Card */}
      <div className="bg-white rounded-2xl p-4 border border-slate-200/80 shadow-xs flex items-center gap-3.5 hover:shadow-sm transition-shadow">
        <div className={`w-12 h-12 rounded-xl flex items-center justify-center shrink-0 border ${
          session.category === "fashion"
            ? "bg-violet-50 text-violet-600 border-violet-100"
            : session.category === "cameras"
            ? "bg-sky-50 text-sky-600 border-sky-100"
            : session.category === "electronics"
            ? "bg-emerald-50 text-emerald-600 border-emerald-100"
            : "bg-blue-50 text-blue-600 border-blue-100"
        }`}>
          {session.category === "fashion" || session.category === "cameras" || session.category === "electronics" ? (
            <ShieldCheck size={22} className={session.category === "fashion" ? "text-violet-600" : session.category === "cameras" ? "text-sky-600" : "text-emerald-600"} />
          ) : (
            <Gauge size={22} className="text-blue-600" />
          )}
        </div>
        <div className="min-w-0 flex-1">
          <p className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
            {session.category === "vehicles" || session.category === "motorcycles"
              ? "Speed"
              : "Transit & Security"}
          </p>
          <p className="text-xl font-black text-slate-900 mt-0.5 truncate">
            {session.category === "fashion"
              ? session.speed_kmh > 0
                ? "Courier In Transit"
                : "Stationary at Venue"
              : session.category === "cameras"
              ? session.speed_kmh > 0
                ? "Shoot Relocation"
                : "Stationary in Studio"
              : session.category === "electronics"
              ? session.speed_kmh > 0
                ? "Courier In Transit"
                : "Stationary at Desk"
              : session.speed_kmh > 0
              ? `${Math.round(session.speed_kmh)} km/h`
              : "0 km/h"}
          </p>
          <p className="text-[11px] font-bold text-slate-500 truncate mt-0.5">
            {session.movement_status === "GPS_SIGNAL_LOST"
              ? "GPS Signal Lost"
              : session.movement_status === "PAUSED"
              ? "Simulation Paused"
              : session.category === "vehicles" || session.category === "motorcycles"
              ? session.movement_status === "MOVING"
                ? `Heading ${session.heading_cardinal} (${Math.round(session.heading_deg)}°)`
                : `Stationary / Parked · ${Math.round(session.stationary_duration_seconds / 60)}m`
              : session.speed_kmh > 0
              ? `In Transit (${Math.round(session.speed_kmh)} km/h) · Safe Zone`
              : `Stationary · ${session.stationary_duration_seconds > 0 ? `${Math.round(session.stationary_duration_seconds / 60)}m · Safe Zone` : "Verified Safe Zone"}`}
          </p>
        </div>
      </div>

      {/* 4. Geofence & Boundary Security Status Card (Replaces Route Progress) */}
      <div className="bg-white rounded-2xl p-4 border border-slate-200/80 shadow-xs flex items-center justify-between gap-3 hover:shadow-sm transition-shadow">
        <div className="min-w-0 flex-1">
          <p className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
            {session.category === "fashion"
              ? "Venue Geofence"
              : session.category === "cameras"
              ? "Studio Geofence"
              : session.category === "electronics"
              ? "Workstation Geofence"
              : "Geofence Safe Zone"}
          </p>
          <div className="flex items-center gap-1.5 mt-0.5">
            <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
            <p className="text-lg font-black text-slate-900 truncate">
              {session.category === "fashion"
                ? "Inside Venue"
                : session.category === "cameras"
                ? "Inside Studio"
                : session.category === "electronics"
                ? "Inside Workstation"
                : "Inside Safe Zone"}
            </p>
          </div>
          <p className="text-[11px] font-medium text-slate-500 mt-0.5 truncate">
            {session.category === "fashion"
              ? "White Hall Venue · 0 Perimeter Breaches"
              : session.category === "cameras"
              ? "Studio 9 Soundstage · Verified Safe"
              : session.category === "electronics"
              ? "Silicon Tower · Verified Safe Desk"
              : `${session.distance_travelled_km.toFixed(1)} km travelled · Authorized Area`}
          </p>
        </div>

        {/* Circular Geofence Shield Visual */}
        <div className="relative w-14 h-14 shrink-0 flex items-center justify-center">
          <div className="w-12 h-12 rounded-2xl bg-emerald-50 border border-emerald-200/80 flex items-center justify-center relative shadow-xs">
            <ShieldCheck size={26} className="text-emerald-600" />
            <span className="absolute -top-1 -right-1 w-2.5 h-2.5 rounded-full bg-emerald-500 animate-ping" />
          </div>
        </div>
      </div>
    </div>
  );
}
