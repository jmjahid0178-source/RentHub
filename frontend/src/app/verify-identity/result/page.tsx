"use client";

import { useState, useEffect, Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  CheckCircle2,
  XCircle,
  AlertTriangle,
  Loader2,
  RefreshCw,
  ArrowRight,
  ShieldCheck,
} from "lucide-react";
import { useAuthStore } from "@/features/auth/authStore";
import {
  identityVerificationApi,
  VerificationStatus,
} from "@/features/identity-verification/api/identityVerificationApi";

function ResultContent() {
  const router = useRouter();
  const params = useSearchParams();
  const returnUrl =
    params.get("returnUrl") ||
    (typeof window !== "undefined" ? sessionStorage.getItem("renthub_verify_return_url") : null);

  const [statusData, setStatusData] = useState<VerificationStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;

    async function loadAuthoritativeStatus() {
      try {
        const res = await identityVerificationApi.getStatus();
        if (!active) return;
        setStatusData(res);
        // Sync Zustand auth user strictly from FastAPI's authoritative /auth/me response
        await useAuthStore.getState().refreshUser().catch(() => {});
      } catch {
        if (!active) return;
        setError("Could not load verification decision from server.");
      } finally {
        if (active) setLoading(false);
      }
    }

    loadAuthoritativeStatus();
    return () => {
      active = false;
    };
  }, []);

  if (loading) {
    return (
      <div className="bg-white rounded-2xl border border-slate-200 p-12 flex flex-col items-center justify-center gap-3">
        <Loader2 className="w-7 h-7 animate-spin text-indigo-600" />
        <p className="text-sm text-slate-600">Checking verification decision from server...</p>
      </div>
    );
  }

  if (error || !statusData) {
    return (
      <div className="bg-white rounded-2xl border border-slate-200 p-8 flex flex-col items-center text-center gap-4">
        <AlertTriangle className="w-10 h-10 text-amber-500" />
        <div>
          <h1 className="text-lg font-bold text-slate-900">Unable to Confirm Status</h1>
          <p className="text-sm text-slate-600 mt-1">{error || "Please try again."}</p>
        </div>
        <button
          type="button"
          onClick={() => router.push("/verify-identity/document")}
          className="px-5 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold"
        >
          Retry Verification
        </button>
      </div>
    );
  }

  const isVerified = statusData.status === "VERIFIED";
  const isMatched = Boolean(statusData.id_photo_matched);
  const isInconclusive = statusData.status === "INCONCLUSIVE" || statusData.status === "PENDING" || statusData.status === "PROCESSING";
  const isLegacyApproval =
    isVerified && statusData.verification_version !== "v2_self_hosted";

  let heading = "Verification Failed";
  let badgeLabel = statusData.status;
  let badgeClass = "bg-red-50 text-red-700 border-red-200";
  let Icon = XCircle;
  let iconClass = "text-red-600 bg-red-50";

  if (isVerified) {
    heading = isMatched ? "ID photo matched" : "Identity Verified";
    badgeLabel = isLegacyApproval ? "Verified (Prior Flow)" : "Verified";
    badgeClass = "bg-emerald-50 text-emerald-700 border-emerald-200";
    Icon = CheckCircle2;
    iconClass = "text-emerald-600 bg-emerald-50";
  } else if (isInconclusive) {
    heading = isMatched ? "ID photo matched" : "Verification Inconclusive";
    badgeLabel = isMatched ? "Auto-Approval Paused" : "Inconclusive — Retry Needed";
    badgeClass = "bg-amber-50 text-amber-800 border-amber-200";
    Icon = AlertTriangle;
    iconClass = "text-amber-600 bg-amber-50";
  }

  return (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-6 sm:p-8 flex flex-col items-center text-center gap-5">
      <div className={`w-16 h-16 rounded-full flex items-center justify-center ${iconClass}`}>
        <Icon className="w-9 h-9" />
      </div>

      <span className={`px-3 py-1 rounded-full text-xs font-semibold border ${badgeClass}`}>
        {badgeLabel}
      </span>

      <div className="max-w-md">
        <h1 className="text-2xl font-bold text-slate-900">{heading}</h1>
        <p className="text-sm text-slate-600 mt-2 leading-relaxed">
          {statusData.decision_reason ||
            (isVerified
              ? "Your identity verification is complete."
              : "Verification could not be completed. Please retry with a clear Bangladesh NID photo and well-lit selfie.")}
        </p>
      </div>

      {isMatched && (
        <div className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-emerald-50 border border-emerald-200 text-xs font-semibold text-emerald-800">
          <ShieldCheck className="w-4 h-4" />
          <span>ID photo matched across document screening, liveness, and SFace</span>
        </div>
      )}

      {!isVerified && isMatched && !statusData.auto_approval_enabled && (
        <div className="w-full rounded-xl bg-amber-50 border border-amber-200 px-4 py-3 text-xs text-amber-900 text-left">
          <strong>Booking Access Not Yet Unlocked:</strong> Automated approval is currently disabled until self-hosted liveness and face-match thresholds are evaluated on representative captures.
        </div>
      )}

      <div className="w-full grid grid-cols-1 sm:grid-cols-2 gap-4 text-left bg-slate-50 border border-slate-100 rounded-xl p-4 text-xs">
        <div className="min-w-0">
          <span className="text-slate-400 block">Status</span>
          <strong className="text-slate-800 break-words">{statusData.status}</strong>
        </div>
        <div className="min-w-0">
          <span className="text-slate-400 block">Card Format</span>
          <strong className="text-slate-800 break-all">
            {statusData.card_format === "BD_NID_SMART_CARD_FRONT"
              ? "Smart NID Front (BD_NID_SMART_CARD_FRONT)"
              : statusData.card_format === "BD_NID_CLASSIC_FRONT"
              ? "Classic NID Front (BD_NID_CLASSIC_FRONT)"
              : statusData.card_format ?? "—"}
          </strong>
        </div>
        <div className="min-w-0">
          <span className="text-slate-400 block">Liveness</span>
          <strong className="text-slate-800">
            {statusData.liveness_score != null
              ? `${(statusData.liveness_score * 100).toFixed(0)}%`
              : "—"}
          </strong>
        </div>
        <div className="min-w-0">
          <span className="text-slate-400 block">Flow Version</span>
          <strong className="text-slate-800 break-words">
            {statusData.verification_version ?? "v1"}
          </strong>
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-center gap-3 w-full pt-2">
        {isVerified ? (
          <button
            type="button"
            onClick={() => {
              if (typeof window !== "undefined") {
                sessionStorage.removeItem("renthub_verify_return_url");
              }
              router.push(returnUrl || "/dashboard");
            }}
            className="px-6 py-3 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-sm font-semibold inline-flex items-center gap-2"
          >
            <span>{returnUrl ? "Return to Booking" : "Go to Dashboard"}</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        ) : (
          <>
            <button
              type="button"
              onClick={() => router.push("/verify-identity/document")}
              className="px-6 py-3 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold inline-flex items-center gap-2"
            >
              <RefreshCw className="w-4 h-4" />
              <span>Try Again</span>
            </button>
            <button
              type="button"
              onClick={() => router.push("/dashboard")}
              className="px-5 py-3 rounded-xl border border-slate-200 hover:bg-slate-50 text-slate-700 text-sm font-semibold"
            >
              Back to Dashboard
            </button>
          </>
        )}
      </div>
    </div>
  );
}

export default function VerifyIdentityResultPage() {
  return (
    <Suspense
      fallback={
        <div className="flex items-center justify-center py-20">
          <Loader2 className="w-6 h-6 animate-spin text-indigo-600" />
        </div>
      }
    >
      <ResultContent />
    </Suspense>
  );
}
