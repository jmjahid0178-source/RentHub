"use client";

import { useState, useEffect } from "react";
import { useParams, useRouter } from "next/navigation";
import { ArrowLeft, ShieldCheck } from "lucide-react";
import { adminIdentityApi } from "@/features/identity-verification/api/identityVerificationApi";

interface Detail {
  id: string;
  user_id: string;
  status: string;
  attempt_count: number;
  card_format: string | null;
  document_type: string | null;
  document_number_masked: string | null;
  face_match_score: number | null;
  liveness_score: number | null;
  liveness_challenge_type: string | null;
  id_photo_matched: boolean;
  verification_outcome: string | null;
  decision_reason: string | null;
  verification_method: string | null;
  verification_version: string | null;
  consent_given: boolean;
  consent_at: string | null;
  verified_at: string | null;
  created_at: string;
}

export default function AdminVerificationDetailPage() {
  const params = useParams();
  const router = useRouter();
  const id = params?.id as string;
  const [detail, setDetail] = useState<Detail | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    adminIdentityApi
      .getById(id)
      .then((d) => setDetail(d))
      .finally(() => setLoading(false));
  }, [id]);

  if (loading) {
    return (
      <div className="flex items-center justify-center py-24">
        <div className="w-8 h-8 rounded-full border-3 border-indigo-200 border-t-indigo-600 animate-spin" />
      </div>
    );
  }

  if (!detail) return <p className="text-slate-500 text-sm">Record not found.</p>;

  const rows: [string, string | number | null][] = [
    ["User ID", detail.user_id],
    ["Status", detail.status],
    ["ID Photo Matched", detail.id_photo_matched ? "Yes" : "No"],
    ["Outcome", detail.verification_outcome ?? "—"],
    ["Decision Reason", detail.decision_reason ?? "—"],
    ["Attempt Count", detail.attempt_count],
    ["Card Format", detail.card_format ?? "—"],
    ["Document Type", detail.document_type],
    ["Masked NID", detail.document_number_masked ?? "Not retained"],
    [
      "SFace Cosine Score",
      detail.face_match_score != null ? detail.face_match_score.toFixed(4) : "—",
    ],
    [
      "Liveness Score",
      detail.liveness_score != null ? `${(detail.liveness_score * 100).toFixed(0)}%` : "—",
    ],
    ["Liveness Challenge", detail.liveness_challenge_type],
    ["Method", detail.verification_method],
    ["Version", detail.verification_version],
    ["Consent Given", detail.consent_given ? "Yes" : "No"],
    ["Consent At", detail.consent_at ? new Date(detail.consent_at).toLocaleString() : "—"],
    ["Verified At", detail.verified_at ? new Date(detail.verified_at).toLocaleString() : "—"],
    ["Created At", new Date(detail.created_at).toLocaleString()],
  ];

  return (
    <div className="flex flex-col gap-6 max-w-3xl">
      <button
        onClick={() => router.back()}
        className="flex items-center gap-1.5 text-sm text-slate-500 hover:text-slate-700 transition-colors w-fit"
      >
        <ArrowLeft className="w-4 h-4" /> Back to list
      </button>

      <div className="bg-white rounded-2xl border border-slate-100 shadow-sm overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-100 flex items-center gap-2">
          <ShieldCheck className="w-4 h-4 text-indigo-500" />
          <h1 className="font-bold text-slate-900">Verification Metadata (Read-Only)</h1>
          <span className="ml-auto font-mono text-xs text-slate-400">{id.slice(0, 8)}…</span>
        </div>

        <dl className="divide-y divide-slate-50">
          {rows.map(([label, value]) => (
            <div key={label} className="flex px-6 py-3 gap-4">
              <dt className="w-44 flex-shrink-0 text-xs font-semibold text-slate-500">{label}</dt>
              <dd className="text-xs text-slate-700 font-mono break-all">{value ?? "—"}</dd>
            </div>
          ))}
        </dl>
      </div>

      <div className="rounded-xl bg-slate-50 border border-slate-200 px-5 py-4 text-xs text-slate-600">
        Manual admin approval/rejection is disabled. Verification decisions are computed solely by the automated self-hosted pipeline, and transient evidence files are not stored for manual viewing.
      </div>
    </div>
  );
}
