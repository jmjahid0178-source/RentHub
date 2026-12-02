"use client";

import { useState, useEffect, Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  CheckCircle2,
  XCircle,
  Clock,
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
        await useAuthStore.getState().refreshUser().catch(() => {});
      } catch {
        if (!active) return;
        setError("Could not load verification status from server.");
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
        <p className="text-sm text-slate-600">Loading your verification status...</p>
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
          Back to Document Upload
        </button>
      </div>
    );
  }

  const isVerified = statusData.status === "VERIFIED";
  const isManualReview = statusData.status === "MANUAL_REVIEW";

  let heading = "Verification Needs Attention";
  let badgeLabel = statusData.status;
  let badgeClass = "bg-red-50 text-red-700 border-red-200";
  let Icon = XCircle;
  let iconClass = "text-red-600 bg-red-50";
  let description =
    statusData.review_notes ||
    statusData.decision_reason ||
    "Your verification could not be approved. Please re-upload clear NID front/back photos and complete face capture.";

  if (isVerified) {
    heading = "Identity Verified & Approved";
    badgeLabel = "VERIFIED";
    badgeClass = "bg-emerald-50 text-emerald-700 border-emerald-200";
    Icon = CheckCircle2;
    iconClass = "text-emerald-600 bg-emerald-50";
    description =
      statusData.decision_reason ||
      "Your Bangladesh National ID and live capture have been reviewed and approved. You now have full access to submit rental bookings.";
  } else if (isManualReview) {
    heading = "Submission Under Admin Review";
    badgeLabel = "PENDING ADMIN APPROVAL";
    badgeClass = "bg-indigo-50 text-indigo-700 border-indigo-200";
    Icon = Clock;
    iconClass = "text-indigo-600 bg-indigo-50";
    description =
      "Thank you for submitting your identity verification. Our RentHub verification team is carefully reviewing your NID front & back photos, confirmed details, and guided face captures. You will be approved shortly and notified once bookings are unlocked.";
  }

  return (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-6 sm:p-8 flex flex-col items-center text-center gap-5">
      <div className={`w-16 h-16 rounded-full flex items-center justify-center ${iconClass}`}>
        <Icon className="w-9 h-9" />
      </div>

      <span className={`px-3.5 py-1 rounded-full text-xs font-semibold border ${badgeClass}`}>
        {badgeLabel}
      </span>

      <div className="max-w-lg">
        <h1 className="text-2xl font-bold text-slate-900">{heading}</h1>
        <p className="text-sm text-slate-600 mt-2.5 leading-relaxed">{description}</p>
      </div>

      {isManualReview && (
        <div className="w-full rounded-xl bg-indigo-50/70 border border-indigo-100 px-4 py-3 text-xs text-indigo-900 flex items-center justify-center gap-2">
          <ShieldCheck className="w-4 h-4 text-indigo-600 flex-shrink-0" />
          <span>
            No further action is required right now. An administrator will verify your documents shortly.
          </span>
        </div>
      )}

      <div className="w-full grid grid-cols-1 sm:grid-cols-2 gap-4 text-left bg-slate-50 border border-slate-100 rounded-xl p-4 text-xs">
        <div className="min-w-0">
          <span className="text-slate-400 block">Confirmed Name</span>
          <strong className="text-slate-800 break-words">
            {statusData.extracted_info?.full_name || "—"}
          </strong>
        </div>
        <div className="min-w-0">
          <span className="text-slate-400 block">NID Number</span>
          <strong className="text-slate-800 font-mono">
            {statusData.document_number_masked || "—"}
          </strong>
        </div>
        <div className="min-w-0">
          <span className="text-slate-400 block">Submitted Documents</span>
          <strong className="text-slate-800">
            {statusData.has_nid_front && statusData.has_nid_back
              ? "NID Front & Back"
              : "Incomplete"}
          </strong>
        </div>
        <div className="min-w-0">
          <span className="text-slate-400 block">Face Capture Sequence</span>
          <strong className="text-slate-800">
            {statusData.face_frames_count > 0
              ? `${statusData.face_frames_count} pose captures`
              : "—"}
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
        ) : isManualReview ? (
          <button
            type="button"
            onClick={() => router.push("/dashboard")}
            className="px-6 py-3 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold inline-flex items-center gap-2"
          >
            <span>Return to Dashboard</span>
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
              <span>Start Fresh Submission</span>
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
