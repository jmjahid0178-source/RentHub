"use client";

import { useState, useEffect, Suspense } from "react";
import { useRouter } from "next/navigation";
import {
  Mail,
  Send,
  CheckCircle2,
  Loader2,
  AlertCircle,
  ArrowRight,
  RefreshCw,
} from "lucide-react";
import {
  identityVerificationApi,
  extractVerificationError,
} from "@/features/identity-verification/api/identityVerificationApi";
import { useAuthStore } from "@/features/auth/authStore";

function EmailVerifyContent() {
  const router = useRouter();
  const { user } = useAuthStore();

  const [checking, setChecking] = useState(true);
  const [alreadyEmailVerified, setAlreadyEmailVerified] = useState(false);
  const [targetEmail, setTargetEmail] = useState<string>("");
  const [maskedEmail, setMaskedEmail] = useState<string>("");
  const [codeSent, setCodeSent] = useState(false);
  const [code, setCode] = useState("");
  const [devCode, setDevCode] = useState<string | null>(null);
  const [cooldown, setCooldown] = useState(0);
  const [sending, setSending] = useState(false);
  const [verifying, setVerifying] = useState(false);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    identityVerificationApi
      .getStatus()
      .then((st) => {
        if (!active) return;
        if (st.status === "VERIFIED" || st.status === "MANUAL_REVIEW") {
          router.replace("/verify-identity/result");
          return;
        }
        if (!st.consent_given) {
          router.replace("/verify-identity/consent");
          return;
        }
        setTargetEmail(st.verification_email || user?.email || "");
        if (st.email_verified) {
          setAlreadyEmailVerified(true);
        }
        setChecking(false);
      })
      .catch(() => {
        if (!active) return;
        setTargetEmail(user?.email || "");
        setChecking(false);
      });

    return () => {
      active = false;
    };
  }, [router, user?.email]);

  useEffect(() => {
    if (cooldown <= 0) return;
    const timer = window.setInterval(() => {
      setCooldown((prev) => (prev <= 1 ? 0 : prev - 1));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [cooldown]);

  const handleSendCode = async () => {
    setSending(true);
    setError(null);
    setStatusMessage(null);
    try {
      const res = await identityVerificationApi.sendEmailCode();
      setCodeSent(true);
      setMaskedEmail(res.masked_email || res.email);
      setTargetEmail(res.email || targetEmail);
      setStatusMessage(res.message);
      setDevCode(res.dev_code || null);
      setCooldown(60);
    } catch (err: unknown) {
      setError(
        extractVerificationError(
          err,
          "Could not send verification code to your email. Please try again."
        )
      );
    } finally {
      setSending(false);
    }
  };

  const handleVerifyCode = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = code.replace(/\D/g, "");
    if (cleaned.length !== 6) {
      setError("Please enter the 6-digit verification code sent to your email.");
      return;
    }

    setVerifying(true);
    setError(null);
    try {
      await identityVerificationApi.verifyEmailCode(cleaned);
      setAlreadyEmailVerified(true);
      router.push("/verify-identity/document");
    } catch (err: unknown) {
      setError(
        extractVerificationError(
          err,
          "Invalid or expired verification code. Please check your email and try again."
        )
      );
    } finally {
      setVerifying(false);
    }
  };

  if (checking) {
    return (
      <div className="bg-white rounded-2xl border border-slate-200 p-12 flex flex-col items-center justify-center gap-3 max-w-2xl mx-auto">
        <Loader2 className="w-7 h-7 animate-spin text-indigo-600" />
        <p className="text-sm text-slate-600">Checking verification step...</p>
      </div>
    );
  }

  return (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-6 sm:p-8 flex flex-col gap-6 max-w-2xl mx-auto">
      <div className="flex items-start gap-3">
        <div className="w-11 h-11 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center flex-shrink-0">
          <Mail className="w-6 h-6" />
        </div>
        <div>
          <span className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
            Step 2 of 5 — Email Verification
          </span>
          <h1 className="text-xl font-bold text-slate-900 mt-0.5">
            Verify Your Email Address
          </h1>
          <p className="text-sm text-slate-600 mt-1">
            Before uploading your Bangladesh NID, confirm ownership of your account email by entering the 6-digit code we send you.
          </p>
        </div>
      </div>

      <div className="rounded-xl bg-slate-50 border border-slate-200 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
            Account Email Address
          </p>
          <p className="text-sm font-bold text-slate-900 mt-0.5">
            {targetEmail || user?.email || "Signed-in account email"}
          </p>
        </div>

        {!alreadyEmailVerified && (
          <button
            type="button"
            onClick={handleSendCode}
            disabled={sending || cooldown > 0}
            className="px-4 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white text-xs font-semibold inline-flex items-center justify-center gap-2 transition-colors cursor-pointer shrink-0"
          >
            {sending ? (
              <>
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
                <span>Sending Code...</span>
              </>
            ) : codeSent ? (
              <>
                <RefreshCw className="w-3.5 h-3.5" />
                <span>{cooldown > 0 ? `Resend in ${cooldown}s` : "Resend Code"}</span>
              </>
            ) : (
              <>
                <Send className="w-3.5 h-3.5" />
                <span>Send Verification Code</span>
              </>
            )}
          </button>
        )}
      </div>

      {alreadyEmailVerified ? (
        <div className="rounded-xl bg-emerald-50 border border-emerald-200 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex items-start gap-2.5 text-emerald-900">
            <CheckCircle2 className="w-5 h-5 text-emerald-600 mt-0.5 flex-shrink-0" />
            <div className="text-sm">
              <p className="font-semibold">Email verified for this verification session.</p>
              <p className="text-xs text-emerald-700 mt-0.5">
                You can now upload the front and back of your Bangladesh NID.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => router.push("/verify-identity/document")}
            className="px-5 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-sm font-semibold inline-flex items-center justify-center gap-2 shrink-0 cursor-pointer"
          >
            <span>Continue to NID Upload</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </div>
      ) : (
        <form onSubmit={handleVerifyCode} className="flex flex-col gap-4">
          {statusMessage && (
            <div className="rounded-xl bg-indigo-50 border border-indigo-200 px-4 py-3 text-xs text-indigo-900">
              <p className="font-semibold">{statusMessage}</p>
              <p className="text-indigo-700 mt-0.5">
                Check your inbox (and spam/junk folder) for the 6-digit code sent to{" "}
                <span className="font-semibold">{maskedEmail || targetEmail}</span>.
              </p>
              {devCode && (
                <p className="mt-1.5 font-mono text-indigo-800 bg-white/80 border border-indigo-200 rounded-lg px-2.5 py-1 inline-block">
                  Dev mode code: <strong>{devCode}</strong>
                </p>
              )}
            </div>
          )}

          <div>
            <label
              htmlFor="identity-email-otp"
              className="block text-xs font-semibold text-slate-700 mb-1.5"
            >
              Enter 6-Digit Email Verification Code
            </label>
            <input
              id="identity-email-otp"
              type="text"
              inputMode="numeric"
              autoComplete="one-time-code"
              maxLength={6}
              placeholder="e.g. 482910"
              value={code}
              onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
              className="w-full px-4 py-3 rounded-xl border border-slate-300 text-slate-900 text-base font-mono tracking-[0.35em] text-center focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
            />
          </div>

          {error && (
            <div className="rounded-xl bg-red-50 border border-red-200 px-4 py-3 text-sm text-red-700 flex items-start gap-2">
              <AlertCircle className="w-4 h-4 mt-0.5 flex-shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <button
            type="submit"
            disabled={verifying || code.replace(/\D/g, "").length !== 6}
            className="w-full py-3 px-5 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white font-semibold text-sm flex items-center justify-center gap-2 transition-colors cursor-pointer"
          >
            {verifying ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                <span>Verifying Email Code...</span>
              </>
            ) : (
              <>
                <CheckCircle2 className="w-4 h-4" />
                <span>Verify Email &amp; Continue to NID Upload</span>
              </>
            )}
          </button>
        </form>
      )}
    </div>
  );
}

export default function VerifyIdentityEmailPage() {
  return (
    <Suspense
      fallback={
        <div className="flex items-center justify-center py-20">
          <Loader2 className="w-6 h-6 animate-spin text-indigo-600" />
        </div>
      }
    >
      <EmailVerifyContent />
    </Suspense>
  );
}
