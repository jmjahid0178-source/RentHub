"use client";

import React from "react";
import {
  Play,
  Pause,
  RotateCcw,
  FastForward,
  Gauge,
  Sliders,
  Car,
  Bike,
  Camera,
  Shirt,
  Laptop,
  Check,
} from "lucide-react";
import { DEMO_SCENARIOS } from "../simulation/demoRoutes";
import { TrackingSessionItem } from "../types/tracking";

interface SimulationControlsProps {
  activeSession: TrackingSessionItem;
  allSessions: TrackingSessionItem[];
  isRunning: boolean;
  speedMultiplier: number;
  movementMode: "realistic" | "fast_demo";
  onSelectSession: (sessionId: string) => void;
  onTogglePlay: () => void;
  onStep: () => void;
  onReset: () => void;
  onSetSpeed: (multiplier: 0.5 | 1 | 2 | 5 | 10) => void;
  onSetScenario?: (scenarioId: string) => void;
  onSetMovementMode: (mode: "realistic" | "fast_demo") => void;
}

export default function SimulationControls({
  activeSession,
  allSessions,
  isRunning,
  speedMultiplier,
  movementMode,
  onSelectSession,
  onTogglePlay,
  onStep,
  onReset,
  onSetSpeed,
  onSetScenario,
  onSetMovementMode,
}: SimulationControlsProps) {
  const getItemIcon = (category: string) => {
    switch (category) {
      case "vehicles":
        return <Car size={14} className="text-indigo-600" />;
      case "motorcycles":
        return <Bike size={14} className="text-rose-600" />;
      case "cameras":
        return <Camera size={14} className="text-sky-600" />;
      case "fashion":
        return <Shirt size={14} className="text-violet-600" />;
      case "electronics":
        return <Laptop size={14} className="text-emerald-600" />;
      default:
        return <Car size={14} className="text-slate-600" />;
    }
  };

  return (
    <div className="bg-white rounded-3xl p-5 border border-slate-200/80 shadow-xs space-y-5">
      {/* ── Fleet Item Switcher Pills ── */}
      <div>
        <div className="flex items-center justify-between mb-2.5">
          <span className="text-xs font-black uppercase tracking-wider text-slate-400">
            Tracked Demo Fleet Items ({allSessions.length})
          </span>
          <span className="text-[11px] font-bold text-violet-600">
            Click any item to switch view & preserve history
          </span>
        </div>

        <div className="flex items-center gap-2 overflow-x-auto pb-1.5 scrollbar-thin">
          {allSessions.map((session) => {
            const isSelected = session.id === activeSession.id;
            return (
              <button
                key={session.id}
                type="button"
                onClick={() => onSelectSession(session.id)}
                className={`px-3 py-2 rounded-2xl text-xs font-bold shrink-0 flex items-center gap-2 border transition-all cursor-pointer ${
                  isSelected
                    ? "bg-violet-600 text-white border-violet-600 shadow-sm shadow-violet-200"
                    : "bg-slate-50 hover:bg-slate-100 text-slate-700 border-slate-200"
                }`}
              >
                <span className={isSelected ? "text-white" : ""}>
                  {getItemIcon(session.category)}
                </span>
                <span className="max-w-[130px] truncate">{session.product_title}</span>
                {isSelected && <Check size={13} className="text-white shrink-0" />}
              </button>
            );
          })}
        </div>
      </div>

      {/* ── Playback Controls & Speed Row ── */}
      <div className="flex flex-wrap items-center justify-between gap-4 pt-3 border-t border-slate-100">
        {/* Play/Pause/Step/Reset Buttons */}
        <div className="flex items-center gap-2 flex-wrap">
          <button
            type="button"
            onClick={onTogglePlay}
            className={`px-4 py-2 rounded-xl text-xs font-black flex items-center gap-1.5 shadow-sm transition-all cursor-pointer ${
              isRunning
                ? "bg-amber-500 hover:bg-amber-600 text-white shadow-amber-200"
                : "bg-emerald-600 hover:bg-emerald-700 text-white shadow-emerald-200"
            }`}
          >
            {isRunning ? (
              <>
                <Pause size={14} /> Pause
              </>
            ) : (
              <>
                <Play size={14} /> Run Simulation
              </>
            )}
          </button>

          <button
            type="button"
            onClick={onStep}
            className="px-3 py-2 rounded-xl text-xs font-bold bg-slate-100 hover:bg-slate-200 text-slate-700 flex items-center gap-1.5 transition-colors cursor-pointer"
            title="Step to next simulated coordinate"
          >
            <FastForward size={14} /> Step
          </button>

          <button
            type="button"
            onClick={onReset}
            className="p-2 rounded-xl border border-slate-200 hover:bg-slate-50 text-slate-500 hover:text-slate-800 transition-colors cursor-pointer"
            title="Reset to starting origin"
          >
            <RotateCcw size={14} />
          </button>
        </div>

        {/* Speed Multiplier & Movement Mode */}
        <div className="flex items-center gap-4 flex-wrap">
          {/* Speed Multiplier */}
          <div className="flex items-center gap-1.5 text-xs">
            <span className="font-bold text-slate-400">Speed:</span>
            {([0.5, 1, 2, 5] as const).map((spd) => (
              <button
                key={spd}
                type="button"
                onClick={() => onSetSpeed(spd)}
                className={`px-2.5 py-1 rounded-lg text-xs font-black transition-all cursor-pointer ${
                  speedMultiplier === spd
                    ? "bg-violet-600 text-white shadow-xs"
                    : "bg-slate-100 hover:bg-slate-200 text-slate-600"
                }`}
                title={spd === 0.5 ? "Very Slow (Leisurely movement)" : spd === 1 ? "Normal Slow & Realistic" : `${spd}x speed`}
              >
                {spd}x
              </button>
            ))}
          </div>

          {/* Mode Selector */}
          <div className="flex items-center gap-1 bg-slate-100 p-1 rounded-xl text-xs font-bold">
            <button
              type="button"
              onClick={() => onSetMovementMode("realistic")}
              className={`px-2.5 py-1 rounded-lg transition-all cursor-pointer ${
                movementMode === "realistic"
                  ? "bg-white text-violet-700 shadow-xs"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              Realistic
            </button>
            <button
              type="button"
              onClick={() => onSetMovementMode("fast_demo")}
              className={`px-2.5 py-1 rounded-lg transition-all cursor-pointer ${
                movementMode === "fast_demo"
                  ? "bg-white text-violet-700 shadow-xs"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              Fast Demo
            </button>
          </div>
        </div>
      </div>

      {/* ── Active Category Simulation Scenario Badge (Replaces manual scenario buttons) ── */}
      <div className="pt-3 border-t border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs">
        <div className="flex items-center gap-2">
          <span className="text-[10px] font-black uppercase tracking-wider text-slate-400">
            Route Scenario:
          </span>
          <span className="font-extrabold text-violet-700 bg-violet-50 px-2.5 py-1 rounded-xl border border-violet-100 flex items-center gap-1.5 shadow-xs">
            <span>{getItemIcon(activeSession.category)}</span>
            <span>
              {DEMO_SCENARIOS[activeSession.scenario_id]?.name ||
                `${activeSession.category.toUpperCase()} Route Simulation`}
            </span>
          </span>
        </div>
        <p className="text-[11px] text-slate-500 font-medium line-clamp-1">
          {DEMO_SCENARIOS[activeSession.scenario_id]?.description ||
            "Algorithmic GPS route simulation tailored to item category"}
        </p>
      </div>
    </div>
  );
}
