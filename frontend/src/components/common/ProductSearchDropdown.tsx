"use client";

import React from "react";
import Link from "next/link";
import { Loader2, Package, ArrowRight, MapPin } from "lucide-react";
import { LiveProductMatch } from "@/lib/search";

interface ProductSearchDropdownProps {
  query: string;
  results: LiveProductMatch[];
  loading: boolean;
  isOpen: boolean;
  onSelect: (item: LiveProductMatch) => void;
  onExecuteSearch: () => void;
}

export default function ProductSearchDropdown({
  query,
  results,
  loading,
  isOpen,
  onSelect,
  onExecuteSearch,
}: ProductSearchDropdownProps) {
  const trimmed = query.trim();
  if (!isOpen || !trimmed) return null;

  return (
    <div className="absolute left-0 top-full mt-2 w-full min-w-[300px] bg-white dark:bg-[#131929] rounded-2xl shadow-2xl border border-slate-200 dark:border-slate-800 py-2.5 z-[60] max-h-[400px] overflow-y-auto text-left">
      <div className="px-4 pb-2 border-b border-slate-100 dark:border-slate-800 flex items-center justify-between text-[11px] font-bold text-slate-400 uppercase tracking-wider">
        <span>Starting with "{trimmed}"</span>
        {loading ? (
          <Loader2 size={12} className="animate-spin text-indigo-500" />
        ) : (
          <span>{results.length} found</span>
        )}
      </div>

      {results.length === 0 && !loading ? (
        <div className="px-4 py-5 text-center text-xs text-slate-500 dark:text-slate-400">
          No rentals starting with <span className="font-bold text-slate-700 dark:text-slate-200">"{trimmed}"</span>.
        </div>
      ) : (
        <div className="divide-y divide-slate-100 dark:divide-slate-800/80">
          {results.map((item) => (
            <Link
              key={item.id}
              href={`/listings/${item.slug || item.id}`}
              onClick={() => onSelect(item)}
              className="px-4 py-2.5 hover:bg-slate-50 dark:hover:bg-slate-800/80 flex items-center justify-between gap-3 transition-colors"
            >
              <div className="flex items-center gap-3 min-w-0">
                <div className="w-10 h-10 rounded-xl bg-slate-100 dark:bg-slate-800 overflow-hidden shrink-0 border border-slate-200/70 dark:border-slate-700 flex items-center justify-center">
                  {item.image_url ? (
                    <img
                      src={item.image_url}
                      alt={item.title}
                      className="w-full h-full object-cover"
                    />
                  ) : (
                    <Package size={16} className="text-slate-400" />
                  )}
                </div>
                <div className="min-w-0">
                  <p className="text-xs font-bold text-slate-900 dark:text-white truncate">
                    {item.title}
                  </p>
                  <p className="text-[11px] text-slate-400 flex items-center gap-1.5 truncate mt-0.5">
                    <span>{item.category_name || "Rental"}</span>
                    {item.city && (
                      <>
                        <span>•</span>
                        <span className="inline-flex items-center gap-0.5">
                          <MapPin size={10} /> {item.city}
                        </span>
                      </>
                    )}
                  </p>
                </div>
              </div>

              <span className="text-xs font-extrabold text-indigo-600 dark:text-indigo-400 shrink-0">
                ৳{Number(item.price_per_day || 0).toLocaleString()}/d
              </span>
            </Link>
          ))}
        </div>
      )}

      <div className="px-4 pt-2 mt-1 border-t border-slate-100 dark:border-slate-800">
        <button
          type="button"
          onClick={onExecuteSearch}
          className="text-xs font-bold text-indigo-600 dark:text-indigo-400 hover:text-indigo-700 flex items-center gap-1.5 cursor-pointer py-1 w-full"
        >
          <span>See all results starting with "{trimmed}"</span>
          <ArrowRight size={13} />
        </button>
      </div>
    </div>
  );
}
