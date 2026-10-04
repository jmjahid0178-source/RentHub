"use client";

import React from "react";
import Link from "next/link";
import { Plus } from "lucide-react";

interface OwnerHeaderProps {
  user: any;
  pendingRequestsCount?: number;
  activeRentalsCount?: number;
}

export function OwnerHeaderWidget({ user }: OwnerHeaderProps) {
  // Time-aware greeting
  const hour = new Date().getHours();
  let greetingTime = "Good morning";
  if (hour >= 12 && hour < 17) {
    greetingTime = "Good afternoon";
  } else if (hour >= 17 || hour < 5) {
    greetingTime = "Good evening";
  }

  const firstName =
    user?.first_name ||
    (user?.full_name ? user.full_name.split(" ")[0] : "Partner");

  return (
    <div className="relative rounded-2xl sm:rounded-3xl bg-gradient-to-r from-[#211666] via-[#33258A] to-[#4F40BE] overflow-hidden shadow-md mb-6 border border-indigo-900/40">
      {/* Right Background: luxury dark sports car with sunset city skyline */}
      <div className="absolute right-0 top-0 bottom-0 w-full sm:w-8/12 md:w-7/12 pointer-events-none select-none overflow-hidden">
        <img
          src="/images/dashboard-hero-car-faded.png"
          alt=""
          className="w-full h-full object-cover object-right sm:object-right-bottom opacity-90"
        />
        {/* Smooth gradient blend overlay from the left */}
        <div className="absolute inset-0 bg-gradient-to-r from-[#211666] via-[#211666]/70 to-transparent" />
        <div className="absolute inset-0 bg-gradient-to-t from-[#211666]/60 via-transparent to-transparent" />
      </div>

      {/* Content Container */}
      <div className="relative z-10 flex flex-col sm:flex-row sm:items-start justify-between p-6 sm:p-8 min-h-[160px] sm:min-h-[175px] gap-4">
        {/* Left: Pill badge, Greeting, Subtitle */}
        <div className="flex flex-col justify-center max-w-xl">
          {/* Welcome back pill */}
          <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-white/10 backdrop-blur-md border border-white/20 text-white/95 text-xs font-semibold w-fit mb-3 shadow-xs">
            <span>Welcome back, {firstName}! 👋</span>
          </div>

          {/* Heading */}
          <h1 className="text-2xl sm:text-3xl lg:text-4xl font-extrabold text-white tracking-tight mb-2">
            {greetingTime}, {firstName}!
          </h1>

          {/* Subtitle */}
          <p className="text-xs sm:text-sm text-indigo-100/90 font-normal">
            Here&apos;s what&apos;s happening with your rental business today.
          </p>
        </div>

        {/* Right: + Add New Listing Button */}
        <div className="shrink-0 self-start sm:self-auto sm:mt-1">
          <Link
            href="/products/new"
            className="bg-[#5B47FB] hover:bg-[#4d3ae0] active:scale-95 text-white text-xs sm:text-sm font-bold px-4 sm:px-5 py-2.5 rounded-xl shadow-lg shadow-indigo-950/40 flex items-center gap-1.5 transition-all cursor-pointer border border-white/15"
          >
            <Plus size={16} />
            <span>Add New Listing</span>
          </Link>
        </div>
      </div>
    </div>
  );
}
