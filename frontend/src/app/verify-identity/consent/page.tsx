"use client";

import { useState, useEffect, Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Shield, Lock, CheckCircle2, Loader2, FileCheck2, Camera, Mail } from "lucide-react";
import {
  identityVerificationApi,
  extractVerificationError,
} from "@/features/identity-verification/api/identityVerificationApi";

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
      setError("Please review and accept the identity verification consent first.");
      return;
    }

    setSubmitting(true);
    setError(null);
    try {
      await identityVerificationApi.start();
      await identityVerificationApi.recordConsent();
      router.push("/verify-identity/email");
    } catch (err: unknown) {
      setError(
        extractVerificationError(
          err,
          "Unable to initialize verification session. Please try again."
        )
      );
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
          <span className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
            Step 1 of 5 — Verification Consent
          </span>
          <h1 className="text-xl font-bold text-slate-900 mt-0.5">
            Verify Your Bangladesh National ID
          </h1>
          <p className="text-sm text-slate-600 mt-1">
            To keep our rental marketplace safe for owners and renters, RentHub team manually reviews your NID submission before enabling bookings.
          </p>
        </div>
      </div>

      <div className="grid gap-3">
        <div className="flex items-start gap-3 p-3.5 rounded-xl bg-slate-50 border border-slate-100">
          <Mail className="w-4 h-4 text-indigo-600 mt-0.5 flex-shrink-0" />
          <div className="text-xs text-slate-600 leading-relaxed">
            <strong className="text-slate-800 block">Step 2: Email Verification Code</strong>
            Confirm your account email with a free 6-digit verification code sent to your inbox before uploading your NID.
          </div>
        </div>

        <div className="flex items-start gap-3 p-3.5 rounded-xl bg-slate-50 border border-slate-100">
          <FileCheck2 className="w-4 h-4 text-indigo-600 mt-0.5 flex-shrink-0" />
          <div className="text-xs text-slate-600 leading-relaxed">
            <strong className="text-slate-800 block">NID Front &amp; Back + Detail Recheck</strong>
            You will upload both sides of your Bangladesh NID, review the extracted name, NID number, date of birth, and address, and correct any typos.
          </div>
        </div>

        <div className="flex items-start gap-3 p-3.5 rounded-xl bg-slate-50 border border-slate-100">
          <Camera className="w-4 h-4 text-indigo-600 mt-0.5 flex-shrink-0" />
          <div className="text-xs text-slate-600 leading-relaxed">
            <strong className="text-slate-800 block">Guided Short Camera Check</strong>
            You will record a quick 3-second guided face check (right turn, left turn, blink, and smile) so an admin can confirm it matches your ID photo.
          </div>
        </div>

        <div className="flex items-start gap-3 p-3.5 rounded-xl bg-slate-50 border border-slate-100">
          <Lock className="w-4 h-4 text-indigo-600 mt-0.5 flex-shrink-0" />
          <div className="text-xs text-slate-600 leading-relaxed">
            <strong className="text-slate-800 block">Private Admin-Only Review</strong>
            Your NID photos and camera captures are stored privately inside RentHub and are only visible to authorized verification admins.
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
          I consent to RentHub collecting my Bangladesh NID front and back images, personal ID details, and live camera captures strictly for manual identity verification review.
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
            <span>Starting verification...</span>
          </>
        ) : (
          <>
            <CheckCircle2 className="w-4 h-4" />
            <span>I Consent &amp; Continue</span>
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
