"use client";

import React from "react";
import Image from "next/image";
import {
  User as UserIcon,
  Calendar,
  MapPin,
  Clock,
  Gauge,
  Compass,
  Pause,
  Play,
  RotateCcw,
  FileText,
  Info,
  ShieldCheck,
  Radio,
  BatteryCharging,
  Package,
  Lock,
} from "lucide-react";
import { TrackingSessionItem } from "../types/tracking";

interface TrackingItemDetailsProps {
  session: TrackingSessionItem;
  isRunning: boolean;
  onTogglePlay: () => void;
  onReset: () => void;
  onViewHistory: () => void;
}

export default function TrackingItemDetails({
  session,
  isRunning,
  onTogglePlay,
  onReset,
  onViewHistory,
}: TrackingItemDetailsProps) {
  // Format category badge display
  const getCategoryLabel = (cat: string) => {
    switch (cat) {
      case "vehicles":
        return "Vehicle";
      case "motorcycles":
        return "Motorcycle";
      case "cameras":
        return "Camera";
      case "electronics":
        return "Electronics";
      case "fashion":
        return "Fashion & Apparel";
      default:
        return "Asset";
    }
  };

  return (
    <div className="bg-white rounded-3xl p-5 border border-slate-200/80 shadow-xs space-y-6">
      {/* ── Section 1: Item Details ── */}
      <div>
        <h3 className="text-base font-black text-slate-900 mb-3 tracking-tight">
          Item Details
        </h3>

        <div className="flex items-center gap-3.5 pb-4 border-b border-slate-100">
          <div className="relative w-20 h-16 rounded-2xl overflow-hidden bg-slate-100 shrink-0 border border-slate-200">
            <Image
              src={session.product_image}
              alt={session.product_title}
              fill
              className="object-cover"
              sizes="80px"
            />
          </div>
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2 flex-wrap">
              <h4 className="text-sm font-extrabold text-slate-900 truncate">
                {session.product_title}
              </h4>
              <span className="px-2 py-0.5 rounded-full text-[10px] font-black uppercase tracking-wider bg-emerald-50 text-emerald-700 border border-emerald-200">
                ● Rented
              </span>
            </div>
            <p className="text-xs font-semibold text-slate-400 mt-1">
              Category: <span className="text-slate-600 font-bold">{getCategoryLabel(session.category)}</span>
            </p>
          </div>
        </div>

        {/* Renter & Rental Period */}
        <div className="mt-3.5 space-y-2.5">
          <div className="flex items-center gap-2.5 text-xs">
            <div className="w-6 h-6 rounded-lg bg-slate-100 flex items-center justify-center text-slate-500 shrink-0">
              <UserIcon size={14} />
            </div>
            <div className="min-w-0">
              <span className="text-slate-400 font-medium">Renter: </span>
              <span className="text-slate-800 font-bold">{session.renter_name}</span>
            </div>
          </div>

          <div className="flex items-center gap-2.5 text-xs">
            <div className="w-6 h-6 rounded-lg bg-slate-100 flex items-center justify-center text-slate-500 shrink-0">
              <Calendar size={14} />
            </div>
            <div className="min-w-0">
              <span className="text-slate-400 font-medium">Rental Period: </span>
              <span className="text-slate-800 font-bold">{session.rental_period}</span>
            </div>
          </div>
        </div>
      </div>

      {/* ── Section 2: Tracking Info ── */}
      <div>
        <h3 className="text-base font-black text-slate-900 mb-3 tracking-tight">
          Tracking Info
        </h3>

        <div className="space-y-3">
          {/* Current Location */}
          <div className="flex items-start gap-2.5 text-xs">
            <div className="w-6 h-6 rounded-lg bg-violet-50 text-violet-600 flex items-center justify-center shrink-0 mt-0.5">
              <MapPin size={14} />
            </div>
            <div className="min-w-0 flex-1">
              <span className="text-slate-400 font-medium block">Current Location</span>
              <span className="text-slate-900 font-extrabold text-xs block leading-snug">
                {session.current_location_name}
              </span>
            </div>
          </div>

          {/* Last Updated */}
          <div className="flex items-center gap-2.5 text-xs">
            <div className="w-6 h-6 rounded-lg bg-slate-100 text-slate-500 flex items-center justify-center shrink-0">
              <Clock size={14} />
            </div>
            <div className="min-w-0">
              <span className="text-slate-400 font-medium">Last Updated: </span>
              <span className="text-slate-800 font-bold">{session.last_updated}</span>
            </div>
          </div>

          {/* Category-Specific Telemetry Rows */}
          {session.category === "fashion" ? (
            <>
              {/* Row 1: Tag & Battery */}
              <div className="grid grid-cols-2 gap-2 pt-1">
                <div className="flex items-center gap-2 text-xs bg-violet-50/50 p-2.5 rounded-xl border border-violet-100">
                  <Lock size={14} className="text-violet-600 shrink-0" />
                  <div className="min-w-0">
                    <span className="text-[10px] text-slate-400 font-bold uppercase tracking-wider block">Security Tag</span>
                    <span className="text-xs font-black text-slate-900 truncate block">
                      Discreet Micro Tag
                    </span>
                  </div>
                </div>

                <div className="flex items-center gap-2 text-xs bg-slate-50 p-2.5 rounded-xl border border-slate-100">
                  <BatteryCharging size={14} className="text-emerald-500 shrink-0" />
                  <div className="min-w-0">
                    <span className="text-[10px] text-slate-400 font-bold uppercase tracking-wider block">Tag Battery</span>
                    <span className="text-xs font-black text-slate-900 truncate block">
                      {session.battery_pct}% · CR2032 1-Yr
                    </span>
                  </div>
                </div>
              </div>

              {/* Row 2: Transit Status & Geofence Safe Zone */}
              <div className="grid grid-cols-2 gap-2">
                <div className="flex items-center gap-2 text-xs bg-slate-50 p-2.5 rounded-xl border border-slate-100">
                  <Package size={14} className="text-blue-500 shrink-0" />
                  <div className="min-w-0">
                    <span className="text-[10px] text-slate-400 font-bold uppercase tracking-wider block">Transit Mode</span>
                    <span className="text-xs font-black text-slate-900 truncate block">
                      {session.speed_kmh > 0 ? "Courier In Transit" : "At Event Venue"}
                    </span>
                  </div>
                </div>

                <div className="flex items-center gap-2 text-xs bg-emerald-50/60 p-2.5 rounded-xl border border-emerald-100">
                  <ShieldCheck size={14} className="text-emerald-600 shrink-0" />
                  <div className="min-w-0">
                    <span className="text-[10px] text-slate-400 font-bold uppercase tracking-wider block">Geofence</span>
                    <span className="text-xs font-black text-emerald-700 truncate block">
                      Venue Safe Zone
                    </span>
                  </div>
                </div>
              </div>
            </>
          ) : (
            <>
              {/* Speed & Heading Row for Vehicles */}
              <div className="grid grid-cols-2 gap-2 pt-1">
                <div className="flex items-center gap-2 text-xs bg-slate-50 p-2.5 rounded-xl border border-slate-100">
                  <Gauge size={14} className="text-blue-500 shrink-0" />
                  <div className="min-w-0">
                    <span className="text-[10px] text-slate-400 font-bold uppercase tracking-wider block">Speed</span>
                    <span className="text-xs font-black text-slate-900">
                      {session.speed_kmh > 0 ? `${Math.round(session.speed_kmh)} km/h` : "0 km/h"}
                    </span>
                  </div>
                </div>

                <div className="flex items-center gap-2 text-xs bg-slate-50 p-2.5 rounded-xl border border-slate-100">
                  <Compass size={14} className="text-indigo-500 shrink-0" />
                  <div className="min-w-0">
                    <span className="text-[10px] text-slate-400 font-bold uppercase tracking-wider block">Direction</span>
                    <span className="text-xs font-black text-slate-900">
                      {session.heading_cardinal} ({Math.round(session.heading_deg)}°)
                    </span>
                  </div>
                </div>
              </div>

              {/* Distance & Status Row */}
              <div className="grid grid-cols-2 gap-2">
                <div className="flex items-center gap-2 text-xs bg-slate-50 p-2.5 rounded-xl border border-slate-100">
                  <ShieldCheck size={14} className="text-emerald-500 shrink-0" />
                  <div className="min-w-0">
                    <span className="text-[10px] text-slate-400 font-bold uppercase tracking-wider block">Distance</span>
                    <span className="text-xs font-black text-slate-900">
                      {session.distance_travelled_km.toFixed(1)} km
                    </span>
                  </div>
                </div>

                <div className="flex items-center gap-2 text-xs bg-slate-50 p-2.5 rounded-xl border border-slate-100">
                  <Radio size={14} className="text-violet-500 shrink-0" />
                  <div className="min-w-0">
                    <span className="text-[10px] text-slate-400 font-bold uppercase tracking-wider block">Signal</span>
                    <span className="text-xs font-black text-emerald-600">
                      {session.signal_status === "LOST" ? "Offline" : "4G / GPS Locked"}
                    </span>
                  </div>
                </div>
              </div>
            </>
          )}

          {/* Stationary Timer if stopped */}
          {session.movement_status === "STATIONARY" && session.stationary_duration_seconds > 0 && (
            <div className="p-2.5 rounded-xl bg-amber-50 border border-amber-200/80 text-amber-900 flex items-center justify-between text-xs">
              <span className="font-bold flex items-center gap-1.5">
                <span className="w-2 h-2 rounded-full bg-amber-500 animate-ping" />
                {session.category === "fashion" ? "Stationary at Venue" : "Stationary Timer"}
              </span>
              <span className="font-black font-mono">
                {Math.floor(session.stationary_duration_seconds / 60)}m {session.stationary_duration_seconds % 60}s
              </span>
            </div>
          )}
        </div>
      </div>

      {/* ── Section 3: Action Buttons ── */}
      <div className="space-y-2 pt-2 border-t border-slate-100">
        <div className="grid grid-cols-2 gap-2">
          <button
            type="button"
            onClick={onTogglePlay}
            className={`py-2.5 px-3 rounded-xl text-xs font-black flex items-center justify-center gap-1.5 shadow-xs transition-all cursor-pointer ${
              isRunning
                ? "bg-amber-500 hover:bg-amber-600 text-white shadow-amber-200/50"
                : "bg-violet-600 hover:bg-violet-700 text-white shadow-violet-200/50"
            }`}
          >
            {isRunning ? (
              <>
                <Pause size={14} /> Pause Tracking
              </>
            ) : (
              <>
                <Play size={14} /> Resume Tracking
              </>
            )}
          </button>

          <button
            type="button"
            onClick={onReset}
            className="py-2.5 px-3 rounded-xl text-xs font-black bg-slate-100 hover:bg-slate-200 text-slate-700 flex items-center justify-center gap-1.5 transition-colors cursor-pointer"
          >
            <RotateCcw size={14} /> Reset
          </button>
        </div>

        <button
          type="button"
          onClick={onViewHistory}
          className="w-full py-2.5 px-3 rounded-xl text-xs font-black bg-indigo-50 hover:bg-indigo-100 text-indigo-700 border border-indigo-200/70 flex items-center justify-center gap-1.5 transition-colors cursor-pointer"
        >
          <FileText size={14} /> View Full History
        </button>
      </div>

      {/* ── Section 4: Notice Callout Box ── */}
      <div className="p-3 bg-violet-50/70 rounded-2xl border border-violet-100 text-xs text-violet-900 flex items-start gap-2">
        <Info size={15} className="text-violet-600 shrink-0 mt-0.5" />
        <p className="text-[11px] leading-relaxed text-slate-600">
          {session.category === "fashion"
            ? "Your luxury apparel is tracked via a discreet, stitched micro-tag. Venue safe-zones and tamper seals are continuously verified in real time."
            : "You can monitor your item's current location and movement in real-time. Destination and customer journey details are private and not tracked."}
        </p>
      </div>
    </div>
  );
}
