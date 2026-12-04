"use client";

import { useEffect, useState, Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Loader2 } from "lucide-react";
import {
  identityVerificationApi,
  VerificationStatus,
} from "@/features/identity-verification/api/identityVerificationApi";
import AlreadyVerifiedCard from "./AlreadyVerifiedCard";

function EntryContent() {
  const router = useRouter();
  const params = useSearchParams();
  const returnUrl = params.get("returnUrl");

  const [verifiedState, setVerifiedState] = useState<VerificationStatus | null>(null);

  useEffect(() => {
    if (returnUrl && typeof window !== "undefined") {
      sessionStorage.setItem("renthub_verify_return_url", returnUrl);
    }

    let active = true;
    identityVerificationApi
      .getStatus()
      .then((res) => {
        if (!active) return;
        if (res.status === "VERIFIED") {
          setVerifiedState(res);
          return;
        }
        if (res.status === "MANUAL_REVIEW") {
          router.replace("/verify-identity/result");
          return;
        }
        const qs = returnUrl ? `?returnUrl=${encodeURIComponent(returnUrl)}` : "";
        if (!res.consent_given) {
          router.replace(`/verify-identity/consent${qs}`);
        } else if (!res.email_verified) {
          router.replace("/verify-identity/email");
        } else if (res.has_nid_front && res.has_nid_back && !res.extracted_info?.user_confirmed) {
          const draftQs = res.draft_id ? `?draft_id=${encodeURIComponent(res.draft_id)}` : "";
          router.replace(`/verify-identity/review-info${draftQs}`);
        } else if (res.has_nid_front && res.has_nid_back && res.extracted_info?.user_confirmed) {
          router.replace("/verify-identity/selfie");
        } else {
          router.replace("/verify-identity/document");
        }
      })
      .catch(() => {
        if (!active) return;
        const qs = returnUrl ? `?returnUrl=${encodeURIComponent(returnUrl)}` : "";
        router.replace(`/verify-identity/consent${qs}`);
      });

    return () => {
      active = false;
    };
  }, [router, returnUrl]);

  if (verifiedState) {
    return (
      <AlreadyVerifiedCard
        returnUrl={returnUrl}
        verificationVersion={verifiedState.verification_version}
        idPhotoMatched={verifiedState.id_photo_matched}
      />
    );
  }

  return (
    <div className="flex flex-col items-center justify-center py-24 gap-3">
      <Loader2 className="w-7 h-7 animate-spin text-indigo-600" />
      <p className="text-sm text-slate-600">Checking verification status...</p>
    </div>
  );
}

export default function VerifyIdentityEntryPage() {
  return (
    <Suspense
      fallback={
        <div className="flex items-center justify-center py-24">
          <Loader2 className="w-7 h-7 animate-spin text-indigo-600" />
        </div>
      }
    >
      <EntryContent />
    </Suspense>
  );
}
