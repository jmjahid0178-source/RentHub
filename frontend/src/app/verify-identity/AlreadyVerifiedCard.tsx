"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { CheckCircle2, ArrowRight } from "lucide-react";

interface Props {
  returnUrl: string | null;
  verificationVersion?: string | null;
  idPhotoMatched?: boolean;
}

export default function AlreadyVerifiedCard({
  returnUrl,
  verificationVersion,
  idPhotoMatched,
}: Props) {
  const router = useRouter();
  const [countdown, setCountdown] = useState(3);
  const target = returnUrl || "/dashboard";

  useEffect(() => {
    const timer = setInterval(() => {
      setCountdown((prev) => {
        if (prev <= 1) {
          clearInterval(timer);
          router.replace(target);
          return 0;
        }
        return prev - 1;
      });
    }, 1000);
    return () => clearInterval(timer);
  }, [router, target]);

  const isLegacy =
    verificationVersion !== "v2_self_hosted" &&
    verificationVersion !== "v3_manual_review";

  return (
    <div className="bg-white rounded-2xl border border-emerald-200 shadow-sm p-8 flex flex-col items-center text-center gap-5 max-w-md mx-auto">
      <div className="w-16 h-16 rounded-full bg-emerald-50 flex items-center justify-center text-emerald-600">
        <CheckCircle2 className="w-9 h-9" />
      </div>

      <span className="px-3 py-1 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-700 text-xs font-semibold">
        {isLegacy ? "IDENTITY VERIFIED (PRIOR FLOW)" : "IDENTITY VERIFIED · ID PHOTO MATCHED"}
      </span>

      <div>
        <h1 className="text-2xl font-bold text-slate-900">You Are Already Verified</h1>
        <p className="text-sm text-slate-600 mt-2">
          {idPhotoMatched && !isLegacy
            ? "Your identity was confirmed under the self-hosted NID + face verification flow."
            : "Your account carries an approved verification status."}
        </p>
      </div>

      <button
        type="button"
        onClick={() => router.replace(target)}
        className="w-full py-3 px-5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-sm font-semibold inline-flex items-center justify-center gap-2"
      >
        <span>{returnUrl ? "Return to Booking" : "Go to Dashboard"}</span>
        <ArrowRight className="w-4 h-4" />
      </button>

      <p className="text-xs text-slate-400">Redirecting automatically in {countdown}s...</p>
    </div>
  );
}
