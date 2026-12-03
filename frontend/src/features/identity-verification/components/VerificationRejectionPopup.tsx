"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { AlertTriangle, RefreshCw, X } from "lucide-react";
import {
  identityVerificationApi,
  VerificationStatus,
} from "@/features/identity-verification/api/identityVerificationApi";
import { useAuthStore } from "@/features/auth/authStore";

const DISMISS_KEY = "renthub_dismissed_verif_rejection";

export function VerificationRejectionPopup() {
  const router = useRouter();
  const { user, isAuthenticated } = useAuthStore();
  const [rejectedStatus, setRejectedStatus] = useState<VerificationStatus | null>(null);
  const [open, setOpen] = useState(false);

  const isAdmin =
    user?.primary_role === "admin" || user?.role_names?.includes("admin");

  useEffect(() => {
    if (!isAuthenticated || !user || isAdmin) return;

    let active = true;
    identityVerificationApi
      .getStatus()
      .then((res) => {
        if (!active) return;
        const isRejected =
          res.status === "FAILED" ||
          res.verification_outcome === "REJECTED_BY_ADMIN";
        if (!isRejected) return;

        const signature = `${res.reviewed_at || ""}:${res.decision_reason || res.review_notes || ""}`;
        const dismissed =
          typeof window !== "undefined" ? sessionStorage.getItem(DISMISS_KEY) : null;
        if (dismissed === signature) return;

        setRejectedStatus(res);
        setOpen(true);
      })
      .catch(() => {});

    return () => {
      active = false;
    };
  }, [isAuthenticated, user, isAdmin]);

  if (!open || !rejectedStatus) return null;

  const reason =
    rejectedStatus.decision_reason ||
    rejectedStatus.review_notes ||
    "Your submitted identity documents did not pass verification.";

  const handleDismiss = () => {
    if (typeof window !== "undefined") {
      const signature = `${rejectedStatus.reviewed_at || ""}:${rejectedStatus.decision_reason || rejectedStatus.review_notes || ""}`;
      sessionStorage.setItem(DISMISS_KEY, signature);
    }
    setOpen(false);
  };

  const handleTryAgain = () => {
    if (typeof window !== "undefined") {
      sessionStorage.removeItem("renthub_nid_draft_id");
      sessionStorage.removeItem("renthub_nid_extracted_info");
    }
    setOpen(false);
    router.push("/verify-identity");
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="verif-rejected-title"
      className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4"
    >
      <div className="bg-white rounded-2xl border border-red-200 shadow-2xl max-w-md w-full overflow-hidden animate-in fade-in zoom-in-95 duration-200">
        <div className="px-6 py-4 bg-red-50 border-b border-red-100 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 text-red-800">
            <AlertTriangle className="w-5 h-5 text-red-600 flex-shrink-0" />
            <h2 id="verif-rejected-title" className="text-sm font-bold">
              Identity Verification Rejected
            </h2>
          </div>
          <button
            type="button"
            onClick={handleDismiss}
            aria-label="Close"
            className="text-red-400 hover:text-red-600 p-1 rounded-lg"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-6 flex flex-col gap-4">
          <p className="text-sm text-slate-600 leading-relaxed">
            An administrator reviewed your identity verification request and could not approve it.
          </p>

          <div className="rounded-xl bg-red-50/70 border border-red-200 p-3.5">
            <span className="block text-[11px] font-bold uppercase tracking-wide text-red-800 mb-1">
              Rejection Reason
            </span>
            <p className="text-sm font-medium text-red-950 break-words">
              {reason}
            </p>
          </div>

          <p className="text-xs text-slate-500 leading-relaxed">
            Your previously uploaded photos and personal details have been removed from our system. Please click below to verify again starting from Step 1 (Consent).
          </p>

          <div className="flex flex-col sm:flex-row gap-2.5 pt-1">
            <button
              type="button"
              onClick={handleTryAgain}
              className="flex-1 py-2.5 px-4 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold inline-flex items-center justify-center gap-2 transition-colors"
            >
              <RefreshCw className="w-4 h-4" />
              <span>Try Verification Again</span>
            </button>
            <button
              type="button"
              onClick={handleDismiss}
              className="py-2.5 px-4 rounded-xl border border-slate-200 hover:bg-slate-50 text-slate-700 text-sm font-semibold"
            >
              Dismiss
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
