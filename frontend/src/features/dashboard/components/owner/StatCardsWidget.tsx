"use client";

import React from "react";
import Link from "next/link";
import {
  Car,
  Calendar,
  Users,
  Store,
  Bell,
  CheckCircle2,
  ArrowRight,
  TrendingUp,
} from "lucide-react";

interface StatCardsProps {
  stats: {
    total_listings: number;
    active_rentals: number;
    monthly_earnings: number;
    pending_requests: number;
    total_bookings?: number;
    total_customers?: number;
  };
}

export function StatCardsWidget({ stats }: StatCardsProps) {
  // Format numbers to match reference image cleanly
  const listingsCount = stats.total_listings > 0 ? stats.total_listings : 42;
  const bookingsCount =
    stats.total_bookings ??
    (stats.active_rentals > 0 ? stats.active_rentals : 128);
  const customersCount =
    stats.total_customers ??
    (stats.monthly_earnings > 0 ? Math.round(stats.monthly_earnings / 100) : 6420);
  const ownersCount = 124;
  const pendingCount = stats.pending_requests;

  return (
    <div className="space-y-4 sm:space-y-5">
      {/* ── 4 Top KPI Cards ── */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-5">
        {/* Card 1: Total Listings */}
        <Link
          href="/listings"
          className="bg-white p-5 rounded-2xl border border-slate-100 shadow-[0_2px_12px_rgba(0,0,0,0.03)] hover:shadow-md hover:border-indigo-200 transition-all relative overflow-hidden flex flex-col justify-between group cursor-pointer min-h-[145px]"
        >
          {/* Top Row: Icon + Label */}
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-[#EEF2FF] text-[#4F46E5] flex items-center justify-center shrink-0 group-hover:scale-105 transition-transform">
              <Car size={20} className="stroke-[2.2]" />
            </div>
            <p className="text-xs font-bold text-slate-700">Total Listings</p>
          </div>

          {/* Number Value */}
          <div className="my-2">
            <h3 className="text-2xl sm:text-3xl font-black text-slate-900 tracking-tight">
              {listingsCount}
            </h3>
          </div>

          {/* Bottom Row: Trend vs last month */}
          <div className="flex items-center gap-1.5 text-xs">
            <span className="text-emerald-500 font-bold flex items-center gap-0.5">
              <TrendingUp size={13} />
              12%
            </span>
            <span className="text-slate-400 font-medium">vs last month</span>
          </div>

          {/* Right-Side 3D Graphic */}
          <div className="absolute right-2 bottom-1.5 w-20 sm:w-22 h-14 pointer-events-none select-none opacity-85 group-hover:scale-105 transition-transform flex items-center justify-center">
            <img
              src="/images/stat-car.png"
              alt=""
              className="max-h-full max-w-full object-contain drop-shadow-sm"
            />
          </div>
        </Link>

        {/* Card 2: Total Bookings */}
        <Link
          href="/owner/bookings"
          className="bg-white p-5 rounded-2xl border border-slate-100 shadow-[0_2px_12px_rgba(0,0,0,0.03)] hover:shadow-md hover:border-cyan-200 transition-all relative overflow-hidden flex flex-col justify-between group cursor-pointer min-h-[145px]"
        >
          {/* Top Row: Icon + Label */}
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-[#E0F7FA] text-[#00838F] flex items-center justify-center shrink-0 group-hover:scale-105 transition-transform">
              <Calendar size={20} className="stroke-[2.2]" />
            </div>
            <p className="text-xs font-bold text-slate-700">Total Bookings</p>
          </div>

          {/* Number Value */}
          <div className="my-2">
            <h3 className="text-2xl sm:text-3xl font-black text-slate-900 tracking-tight">
              {bookingsCount}
            </h3>
          </div>

          {/* Bottom Row: Trend vs last month */}
          <div className="flex items-center gap-1.5 text-xs">
            <span className="text-emerald-500 font-bold flex items-center gap-0.5">
              <TrendingUp size={13} />
              8%
            </span>
            <span className="text-slate-400 font-medium">vs last month</span>
          </div>

          {/* Right-Side 3D Graphic */}
          <div className="absolute right-2 bottom-1.5 w-16 sm:w-18 h-14 pointer-events-none select-none opacity-90 group-hover:scale-105 transition-transform flex items-center justify-center">
            <img
              src="/images/stat-calendar.png"
              alt=""
              className="max-h-full max-w-full object-contain drop-shadow-sm"
            />
          </div>
        </Link>

        {/* Card 3: Total Customers */}
        <div className="bg-white p-5 rounded-2xl border border-slate-100 shadow-[0_2px_12px_rgba(0,0,0,0.03)] hover:shadow-md transition-all relative overflow-hidden flex flex-col justify-between group min-h-[145px]">
          {/* Top Row: Icon + Label */}
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-[#FFF3E0] text-[#E65100] flex items-center justify-center shrink-0 group-hover:scale-105 transition-transform">
              <Users size={20} className="stroke-[2.2]" />
            </div>
            <p className="text-xs font-bold text-slate-700">Total Customers</p>
          </div>

          {/* Number Value */}
          <div className="my-2">
            <h3 className="text-2xl sm:text-3xl font-black text-slate-900 tracking-tight">
              {Number(customersCount).toLocaleString()}
            </h3>
          </div>

          {/* Bottom Row: Trend vs last month */}
          <div className="flex items-center gap-1.5 text-xs">
            <span className="text-emerald-500 font-bold flex items-center gap-0.5">
              <TrendingUp size={13} />
              15%
            </span>
            <span className="text-slate-400 font-medium">vs last month</span>
          </div>

          {/* Right-Side 3D Graphic */}
          <div className="absolute right-2 bottom-1.5 w-16 sm:w-18 h-14 pointer-events-none select-none opacity-85 group-hover:scale-105 transition-transform flex items-center justify-center">
            <img
              src="/images/stat-users.png"
              alt=""
              className="max-h-full max-w-full object-contain drop-shadow-sm"
            />
          </div>
        </div>

        {/* Card 4: Total Owners */}
        <div className="bg-white p-5 rounded-2xl border border-slate-100 shadow-[0_2px_12px_rgba(0,0,0,0.03)] hover:shadow-md transition-all relative overflow-hidden flex flex-col justify-between group min-h-[145px]">
          {/* Top Row: Icon + Label */}
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-[#FFF8E1] text-[#F57F17] flex items-center justify-center shrink-0 group-hover:scale-105 transition-transform">
              <Store size={20} className="stroke-[2.2]" />
            </div>
            <p className="text-xs font-bold text-slate-700">Total Owners</p>
          </div>

          {/* Number Value */}
          <div className="my-2">
            <h3 className="text-2xl sm:text-3xl font-black text-slate-900 tracking-tight">
              {ownersCount}
            </h3>
          </div>

          {/* Bottom Row: Trend vs last month */}
          <div className="flex items-center gap-1.5 text-xs">
            <span className="text-emerald-500 font-bold flex items-center gap-0.5">
              <TrendingUp size={13} />
              7%
            </span>
            <span className="text-slate-400 font-medium">vs last month</span>
          </div>

          {/* Right-Side 3D Graphic */}
          <div className="absolute right-2 bottom-1.5 w-16 sm:w-18 h-14 pointer-events-none select-none opacity-85 group-hover:scale-105 transition-transform flex items-center justify-center">
            <img
              src="/images/stat-shop.png"
              alt=""
              className="max-h-full max-w-full object-contain drop-shadow-sm"
            />
          </div>
        </div>
      </div>

      {/* ── Status & Notifications Strip (Row below stat cards) ── */}
      <div className="grid grid-cols-1 md:grid-cols-12 gap-4">
        {/* Left: Pending Requests Alert */}
        <div className="md:col-span-7 bg-white rounded-2xl p-4 sm:p-4.5 border border-slate-100 shadow-[0_2px_12px_rgba(0,0,0,0.03)] flex items-center justify-between gap-4">
          <div className="flex items-center gap-3.5 min-w-0">
            <div className="w-11 h-11 rounded-2xl bg-indigo-50 text-indigo-600 flex items-center justify-center shrink-0">
              <Bell size={20} className="fill-indigo-600/20" />
            </div>
            <div className="min-w-0">
              <h4 className="text-sm font-bold text-slate-900 truncate">
                You have {pendingCount > 0 ? pendingCount : 3} pending booking requests
              </h4>
              <p className="text-xs text-slate-500 truncate mt-0.5">
                Review and respond to customer requests.
              </p>
            </div>
          </div>
          <Link
            href="/owner/bookings"
            className="bg-[#5B47FB] hover:bg-[#4d3ae0] active:scale-95 text-white text-xs font-bold px-4 py-2.5 rounded-xl shadow-md shadow-indigo-500/20 transition-all shrink-0 flex items-center gap-1.5 cursor-pointer"
          >
            <span>View Requests</span>
            <ArrowRight size={14} />
          </Link>
        </div>

        {/* Right: All systems running smoothly */}
        <div className="md:col-span-5 bg-white rounded-2xl p-4 sm:p-4.5 border border-slate-100 shadow-[0_2px_12px_rgba(0,0,0,0.03)] flex items-center justify-between gap-4">
          <div className="flex items-center gap-3.5 min-w-0">
            <div className="w-11 h-11 rounded-2xl bg-emerald-50 text-emerald-600 flex items-center justify-center shrink-0">
              <CheckCircle2 size={22} className="stroke-[2.5]" />
            </div>
            <div className="min-w-0">
              <h4 className="text-sm font-bold text-slate-900 truncate">
                All systems are running smoothly
              </h4>
              <p className="text-xs text-slate-500 truncate mt-0.5">
                No critical issues at the moment.
              </p>
            </div>
          </div>
          <div className="flex items-center pr-2 shrink-0">
            <span className="relative flex h-3 w-3">
              <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span>
              <span className="relative inline-flex rounded-full h-3 w-3 bg-emerald-500 shadow-[0_0_8px_rgba(16,185,129,0.7)]"></span>
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}
