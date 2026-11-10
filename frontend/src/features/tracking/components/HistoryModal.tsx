"use client";

import React, { useState } from "react";
import {
  X,
  Play,
  Pause,
  RotateCcw,
  Clock,
  MapPin,
  Gauge,
  Compass,
  Calendar,
  Sliders,
  CheckCircle2,
} from "lucide-react";
import { TrackingSessionItem } from "../types/tracking";
import { resolveDynamicMapLocation } from "../simulation/demoLocations";

interface HistoryModalProps {
  isOpen: boolean;
  onClose: () => void;
  session: TrackingSessionItem;
  onScrubHistory?: (index: number) => void;
}

export default function HistoryModal({
  isOpen,
  onClose,
  session,
  onScrubHistory,
}: HistoryModalProps) {
  const [filter, setFilter] = useState<string>("all");
  const [playbackIndex, setPlaybackIndex] = useState<number>(
    session.travelled_path.length - 1
  );
  const [isPlaybackRunning, setIsPlaybackRunning] = useState<boolean>(false);

  if (!isOpen) return null;

  const totalPoints = session.travelled_path.length;

  const handleSliderChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const idx = parseInt(e.target.value, 10);
    setPlaybackIndex(idx);
    onScrubHistory?.(idx);
  };

  const handleReplay = () => {
    setPlaybackIndex(0);
    setIsPlaybackRunning(true);
    let cur = 0;
    const interval = setInterval(() => {
      cur += 1;
      if (cur >= totalPoints) {
        clearInterval(interval);
        setIsPlaybackRunning(false);
      } else {
        setPlaybackIndex(cur);
        onScrubHistory?.(cur);
      }
    }, 400);
  };

  return (
    <div className="fixed inset-0 z-[1000] bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="bg-white w-full max-w-3xl rounded-3xl shadow-2xl border border-slate-200 overflow-hidden flex flex-col max-h-[90vh] animate-in fade-in zoom-in-95 duration-200">
        {/* Header */}
        <div className="p-5 border-b border-slate-100 flex items-center justify-between bg-slate-50/60">
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-lg font-black text-slate-900">
                Tracking History & Route Playback
              </h2>
              <span className="px-2.5 py-0.5 rounded-full text-[10px] font-black uppercase tracking-wider bg-violet-100 text-violet-800">
                {session.product_title}
              </span>
            </div>
            <p className="text-xs text-slate-500 font-medium mt-0.5">
              Playback recorded movement without exposing destination data
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="w-8 h-8 rounded-xl bg-slate-200/60 hover:bg-slate-200 text-slate-600 flex items-center justify-center transition-colors cursor-pointer"
          >
            <X size={16} />
          </button>
        </div>

        {/* Playback Scrubber Control Bar */}
        <div className="p-5 bg-gradient-to-r from-violet-50 via-indigo-50 to-slate-50 border-b border-indigo-100 space-y-3">
          <div className="flex items-center justify-between text-xs font-black text-slate-700">
            <span className="flex items-center gap-1.5 text-violet-700">
              <Clock size={14} /> Historical Playback Scrubber
            </span>
            <span className="font-mono text-slate-500">
              Location {playbackIndex + 1} of {totalPoints} ({Math.round(((playbackIndex + 1) / Math.max(1, totalPoints)) * 100)}%)
            </span>
          </div>

          {/* Range Slider */}
          <input
            type="range"
            min={0}
            max={Math.max(0, totalPoints - 1)}
            value={playbackIndex}
            onChange={handleSliderChange}
            className="w-full accent-violet-600 cursor-pointer h-2 bg-slate-200 rounded-lg appearance-none"
          />

          {/* Highlight Current Scrubbed Location */}
          {session.travelled_path[playbackIndex] && (
            <div className="flex items-center justify-between text-xs bg-white/85 backdrop-blur-xs px-3.5 py-2 rounded-xl border border-violet-100/90 shadow-2xs">
              <div className="flex items-center gap-2 min-w-0 flex-1 pr-2">
                <MapPin size={14} className="text-violet-600 shrink-0" />
                <span className="text-slate-400 font-semibold text-[11px] shrink-0">Scrubbed Place:</span>
                <span className="font-black text-slate-900 truncate">
                  {session.travelled_path[playbackIndex]?.name ||
                    resolveDynamicMapLocation(
                      session.travelled_path[playbackIndex].lat,
                      session.travelled_path[playbackIndex].lng,
                      playbackIndex === 0 ? session.start_location_name : undefined
                    )}
                </span>
              </div>
              <span className="font-mono text-[10px] text-slate-400 shrink-0">
                {session.travelled_path[playbackIndex].lat.toFixed(5)}°N, {session.travelled_path[playbackIndex].lng.toFixed(5)}°E
              </span>
            </div>
          )}

          <div className="flex items-center justify-between pt-1">
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={handleReplay}
                disabled={isPlaybackRunning || totalPoints <= 1}
                className="px-3.5 py-1.5 rounded-xl bg-violet-600 hover:bg-violet-700 disabled:opacity-50 text-white font-bold text-xs flex items-center gap-1.5 shadow-sm transition-all cursor-pointer"
              >
                <Play size={13} /> Replay Route
              </button>

              <button
                type="button"
                onClick={() => {
                  setPlaybackIndex(totalPoints - 1);
                  onScrubHistory?.(totalPoints - 1);
                }}
                className="px-3 py-1.5 rounded-xl bg-white hover:bg-slate-100 text-slate-700 font-bold text-xs border border-slate-200 transition-colors cursor-pointer"
              >
                Jump to Latest
              </button>
            </div>

            <span className="text-[11px] text-slate-400 font-medium">
              Start: {session.start_location_name}
            </span>
          </div>
        </div>

        {/* Location History Logs */}
        <div className="p-5 overflow-y-auto flex-1 space-y-3">
          <div className="flex items-center justify-between pb-2">
            <h3 className="text-xs font-black uppercase tracking-wider text-slate-400">
              Recorded Location History ({session.travelled_path.length} places)
            </h3>
            <div className="flex items-center gap-1.5 text-xs font-bold text-slate-500">
              <span>Status:</span>
              <span className="text-emerald-600 font-extrabold">{session.movement_status}</span>
            </div>
          </div>

          <div className="divide-y divide-slate-100 border border-slate-100 rounded-2xl overflow-hidden bg-white shadow-xs">
            {session.travelled_path.map((pt, i) => {
              const isSelected = i === playbackIndex;
              const placeName =
                pt.name ||
                resolveDynamicMapLocation(
                  pt.lat,
                  pt.lng,
                  i === 0 ? session.start_location_name : undefined
                );

              return (
                <div
                  key={i}
                  onClick={() => {
                    setPlaybackIndex(i);
                    onScrubHistory?.(i);
                  }}
                  className={`p-3.5 flex items-center justify-between text-xs cursor-pointer transition-colors ${
                    isSelected
                      ? "bg-violet-50/90 text-violet-900 border-l-4 border-violet-600 pl-3 font-medium"
                      : "hover:bg-slate-50 text-slate-700"
                  }`}
                >
                  <div className="flex items-center gap-3 min-w-0 flex-1 pr-3">
                    <span
                      className={`w-6 h-6 rounded-full flex items-center justify-center text-[10px] font-mono font-black shrink-0 ${
                        isSelected
                          ? "bg-violet-600 text-white shadow-xs"
                          : "bg-slate-100 text-slate-600"
                      }`}
                    >
                      {i + 1}
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-1.5">
                        <MapPin
                          size={13}
                          className={
                            isSelected ? "text-violet-600 shrink-0" : "text-slate-400 shrink-0"
                          }
                        />
                        <span
                          className={`text-xs truncate block ${
                            isSelected ? "font-black text-violet-950" : "font-extrabold text-slate-800"
                          }`}
                        >
                          {placeName}
                        </span>
                      </div>
                      <span className="font-mono text-[10px] text-slate-400 pl-4 block mt-0.5">
                        {pt.lat.toFixed(5)}°N, {pt.lng.toFixed(5)}°E
                      </span>
                    </div>
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    {i === 0 && (
                      <span className="px-2.5 py-0.5 rounded-md text-[10px] font-black bg-emerald-100 text-emerald-800 border border-emerald-200">
                        Start Point
                      </span>
                    )}
                    {i === session.travelled_path.length - 1 && (
                      <span className="px-2.5 py-0.5 rounded-md text-[10px] font-black bg-violet-100 text-violet-800 border border-violet-200">
                        Latest
                      </span>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Footer */}
        <div className="p-4 border-t border-slate-100 bg-slate-50 flex items-center justify-between">
          <span className="text-xs text-slate-500 font-medium">
            Total distance recorded: <b>{session.distance_travelled_km.toFixed(1)} km</b>
          </span>
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-white font-bold text-xs transition-colors cursor-pointer"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
}
