"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ShieldAlert, Clock, ArrowRight, AlertTriangle } from "lucide-react";
import { useAuthStore } from "@/features/auth/authStore";
import { identityVerificationApi } from "@/features/identity-verification/api/identityVerificationApi";

export function IdentityVerificationBanner() {
  const { user, refreshUser } = useAuthStore();
  const [liveStatus, setLiveStatus] = useState<string | null>(null);
  const [decisionReason, setDecisionReason] = useState<string | null>(null);

  const isAdmin =
    user?.primary_role === "admin" || user?.role_names?.includes("admin");

  useEffect(() => {
    if (!user || isAdmin) return;
    let active = true;
    identityVerificationApi
      .getStatus()
      .then((st) => {
        if (!active) return;
        setLiveStatus(st.status);
        setDecisionReason(st.decision_reason || st.review_notes || null);
        if (st.status !== user.identity_verification_status) {
          refreshUser().catch(() => {});
        }
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [user?.id, user?.identity_verification_status, isAdmin, refreshUser]);

  if (!user || isAdmin) return null;

  const effectiveStatus = liveStatus || user.identity_verification_status || "NOT_STARTED";
  if (effectiveStatus === "VERIFIED" || user.is_identity_verified) {
    return null;
  }

  if (effectiveStatus === "MANUAL_REVIEW") {
    return (
      <div className="rounded-2xl border border-indigo-200 bg-indigo-50/80 px-4 py-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-start gap-3">
          <div className="w-9 h-9 rounded-xl bg-indigo-100 text-indigo-700 flex items-center justify-center shrink-0">
            <Clock className="w-4 h-4" />
          </div>
          <div>
            <p className="text-xs font-bold text-indigo-950">
              Identity Verification Under Review
            </p>
            <p className="text-xs text-indigo-800 mt-0.5">
              Your NID and live selfie video were submitted. A RentHub admin will review and approve your account soon.
            </p>
          </div>
        </div>
        <Link
          href="/verify-identity/result"
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold shrink-0 self-start sm:self-center"
        >
          <span>Check Status</span>
          <ArrowRight className="w-3.5 h-3.5" />
        </Link>
      </div>
    );
  }

  const isRejected = effectiveStatus === "FAILED";

  return (
    <div
      className={`rounded-2xl border px-4 py-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${
        isRejected
          ? "border-red-200 bg-red-50/90"
          : "border-amber-200 bg-amber-50/90"
      }`}
    >
      <div className="flex items-start gap-3">
        <div
          className={`w-9 h-9 rounded-xl flex items-center justify-center shrink-0 ${
            isRejected
              ? "bg-red-100 text-red-700"
              : "bg-amber-100 text-amber-700"
          }`}
        >
          {isRejected ? (
            <AlertTriangle className="w-4 h-4" />
          ) : (
            <ShieldAlert className="w-4 h-4" />
          )}
        </div>
        <div>
          <p
            className={`text-xs font-bold ${
              isRejected ? "text-red-950" : "text-amber-950"
            }`}
          >
            {isRejected
              ? "Identity Verification Rejected — Action Required"
              : "Identity Verification Required"}
          </p>
          <p
            className={`text-xs mt-0.5 ${
              isRejected ? "text-red-800" : "text-amber-800"
            }`}
          >
            {isRejected && decisionReason
              ? `Reason: ${decisionReason}. Please restart verification from Step 1.`
              : "All accounts (including Google sign-in accounts) must verify email, Bangladesh NID, and a live selfie video for admin approval."}
          </p>
        </div>
      </div>

      <Link
        href="/verify-identity"
        className={`inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-white text-xs font-semibold shrink-0 self-start sm:self-center ${
          isRejected
            ? "bg-red-600 hover:bg-red-700"
            : "bg-amber-600 hover:bg-amber-700"
        }`}
      >
        <span>{isRejected ? "Try Verification Again" : "Verify Identity Now"}</span>
        <ArrowRight className="w-3.5 h-3.5" />
      </Link>
    </div>
  );
}
