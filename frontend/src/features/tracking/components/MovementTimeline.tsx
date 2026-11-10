"use client";

import React from "react";
import { Car, Bike, Camera, Shirt, Laptop, Package, MapPin, CheckCircle, Clock, Navigation } from "lucide-react";
import { TimelineCheckpoint } from "../types/tracking";

function renderCategoryTimelineIcon(cat: string) {
  switch (cat) {
    case "fashion":
      return <Shirt size={16} />;
    case "motorcycles":
      return <Bike size={16} />;
    case "cameras":
      return <Camera size={16} />;
    case "electronics":
      return <Laptop size={16} />;
    case "vehicles":
      return <Car size={16} />;
    default:
      return <Package size={16} />;
  }
}

interface MovementTimelineProps {
  checkpoints: TimelineCheckpoint[];
  category: string;
  isMoving: boolean;
  onSelectLocation?: (lat: number, lng: number) => void;
}

export default function MovementTimeline({
  checkpoints,
  category,
  isMoving,
  onSelectLocation,
}: MovementTimelineProps) {
  // If no checkpoints yet, provide defaults
  const items = checkpoints && checkpoints.length > 0 ? checkpoints : [];

  return (
    <div className="bg-white rounded-3xl p-5 border border-slate-200/80 shadow-xs">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h3 className="text-base font-black text-slate-900 tracking-tight">
            Movement Timeline
          </h3>
          <p className="text-xs text-slate-400 font-medium">
            Chronological recorded checkpoints along the authorized rental corridor
          </p>
        </div>
        <span className="text-[10px] font-black uppercase tracking-wider px-2.5 py-1 rounded-full bg-slate-100 text-slate-600">
          {items.length} Checkpoints
        </span>
      </div>

      {/* Horizontal Stepper Track */}
      <div className="relative pt-6 pb-4">
        {/* Continuous Connecting Line */}
        <div className="absolute top-10 left-4 right-4 h-1 bg-slate-100 -translate-y-1/2 z-0" />

        {/* Progress Line up to Current */}
        <div className="absolute top-10 left-4 right-1/4 h-1 bg-gradient-to-r from-violet-600 to-indigo-600 -translate-y-1/2 z-0" />

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 relative z-10">
          {items.map((cp, idx) => {
            const isLast = idx === items.length - 1;
            const isCurrent = cp.is_current ?? isLast;

            return (
              <div
                key={cp.id}
                onClick={() => onSelectLocation?.(cp.lat, cp.lng)}
                className={`flex flex-col items-center text-center cursor-pointer group transition-transform ${
                  isCurrent ? "scale-105" : "hover:scale-102"
                }`}
              >
                {/* Floating "Here" Badge if current */}
                {isCurrent && (
                  <div className="absolute -top-6 animate-bounce">
                    <span className="px-2.5 py-0.5 rounded-full text-[10px] font-black uppercase tracking-wider bg-violet-600 text-white shadow-md shadow-violet-300">
                      Here
                    </span>
                  </div>
                )}

                {/* Node Circle */}
                <div
                  className={`w-9 h-9 rounded-full flex items-center justify-center text-sm shadow-md transition-all ${
                    isCurrent
                      ? "bg-violet-600 text-white ring-4 ring-violet-100 shadow-violet-300"
                      : "bg-white border-2 border-indigo-500 text-indigo-600 hover:border-violet-600"
                  }`}
                >
                  {isCurrent ? (
                    renderCategoryTimelineIcon(category)
                  ) : idx === 0 ? (
                    <span className="w-2.5 h-2.5 rounded-full bg-emerald-500" />
                  ) : (
                    <span className="w-2.5 h-2.5 rounded-full bg-indigo-500" />
                  )}
                </div>

                {/* Checkpoint Details */}
                <div className="mt-2.5">
                  <p className="text-xs font-black text-slate-900 group-hover:text-violet-600 transition-colors">
                    {cp.title}
                  </p>
                  <p className="text-[11px] font-bold text-slate-500 mt-0.5">
                    {cp.time}
                  </p>
                  <p className="text-[11px] font-medium text-slate-400 mt-0.5 truncate max-w-[130px]">
                    ({cp.location_name})
                  </p>
                </div>
              </div>
            );
          })}

          {/* Final Ongoing Status Node */}
          <div className="flex flex-col items-center text-center">
            <div className="w-9 h-9 rounded-full bg-slate-50 border-2 border-dashed border-slate-300 flex items-center justify-center text-slate-400">
              <Clock size={16} />
            </div>
            <div className="mt-2.5">
              <p className="text-xs font-bold text-slate-500">
                {isMoving ? "Still Moving..." : "Stationary..."}
              </p>
              <p className="text-[10px] text-slate-400 mt-0.5">Continuous Monitoring</p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
