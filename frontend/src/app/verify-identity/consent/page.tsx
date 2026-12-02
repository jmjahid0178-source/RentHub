"use client";

import { useState, useEffect, Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Shield, Lock, Trash2, CheckCircle2, Loader2, Server } from "lucide-react";
import { identityVerificationApi } from "@/features/identity-verification/api/identityVerificationApi";

function ConsentContent() {
  const router = useRouter();
  const params = useSearchParams();
  const returnUrl = params.get("returnUrl");

  const [agreed, setAgreed] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (returnUrl && typeof window !== "undefined") {
      sessionStorage.setItem("renthub_verify_return_url", returnUrl);
    }
  }, [returnUrl]);

  const handleContinue = async () => {
    if (!agreed) {
      setError("Please review and accept the biometric verification consent first.");
      return;
    }

    setSubmitting(true);
    setError(null);
    try {
      await identityVerificationApi.start();
      await identityVerificationApi.recordConsent();
      router.push("/verify-identity/document");
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string; message?: string } } })?.response?.data
          ?.detail ||
        (err as { response?: { data?: { message?: string } } })?.response?.data?.message ||
        "Unable to initialize verification session. Please try again.";
      setError(detail);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-6 sm:p-8 flex flex-col gap-6">
      <div className="flex items-start gap-3">
        <div className="w-11 h-11 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center flex-shrink-0">
          <Shield className="w-6 h-6" />
        </div>
        <div>
          <h1 className="text-xl font-bold text-slate-900">
            Automated Self-Hosted Bangladesh NID Check
          </h1>
          <p className="text-sm text-slate-600 mt-1">
            Verify your identity before making bookings. All document screening, liveness checks, and facial comparisons run inside RentHub servers.
          </p>
        </div>
      </div>

      <div className="grid gap-3">
        <div className="flex items-start gap-3 p-3.5 rounded-xl bg-slate-50 border border-slate-100">
          <Server className="w-4 h-4 text-indigo-600 mt-0.5 flex-shrink-0" />
          <div className="text-xs text-slate-600 leading-relaxed">
            <strong className="text-slate-800 block">100% Self-Hosted Processing</strong>
            No third-party KYC vendor, external OCR service, cloud face API, or analytics replay ever receives your NID photo or selfie frames.
          </div>
        </div>

        <div className="flex items-start gap-3 p-3.5 rounded-xl bg-slate-50 border border-slate-100">
          <Trash2 className="w-4 h-4 text-indigo-600 mt-0.5 flex-shrink-0" />
          <div className="text-xs text-slate-600 leading-relaxed">
            <strong className="text-slate-800 block">Transient Private Evidence Only</strong>
            Only the cropped ID portrait and live check frames are held briefly in private non-public storage and deleted automatically upon completion, failure, or session expiry.
          </div>
        </div>

        <div className="flex items-start gap-3 p-3.5 rounded-xl bg-slate-50 border border-slate-100">
          <Lock className="w-4 h-4 text-indigo-600 mt-0.5 flex-shrink-0" />
          <div className="text-xs text-slate-600 leading-relaxed">
            <strong className="text-slate-800 block">Supported Bangladesh NID Formats</strong>
            Supports clear front captures of Bangladesh Smart National ID Cards and Classic Laminated National ID Cards.
          </div>
        </div>
      </div>

      <label className="flex items-start gap-3 p-4 rounded-xl border border-slate-200 cursor-pointer hover:bg-slate-50 transition-colors">
        <input
          type="checkbox"
          checked={agreed}
          onChange={(e) => setAgreed(e.target.checked)}
          className="mt-1 h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
        />
        <span className="text-sm text-slate-700 leading-relaxed">
          I consent to RentHub extracting text signals locally from my Bangladesh NID front image and comparing a live camera frame against the card&apos;s portrait inside RentHub infrastructure.
        </span>
      </label>

      {error && (
        <div className="rounded-xl bg-red-50 border border-red-200 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      <button
        type="button"
        onClick={handleContinue}
        disabled={submitting || !agreed}
        className="w-full py-3 px-5 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white font-semibold text-sm flex items-center justify-center gap-2 transition-colors"
      >
        {submitting ? (
          <>
            <Loader2 className="w-4 h-4 animate-spin" />
            <span>Starting verification session...</span>
          </>
        ) : (
          <>
            <CheckCircle2 className="w-4 h-4" />
            <span>I Consent &amp; Continue to NID Upload</span>
          </>
        )}
      </button>
    </div>
  );
}

export default function VerifyIdentityConsentPage() {
  return (
    <Suspense
      fallback={
        <div className="flex items-center justify-center py-20">
          <Loader2 className="w-6 h-6 animate-spin text-indigo-600" />
        </div>
      }
    >
      <ConsentContent />
    </Suspense>
  );
}
