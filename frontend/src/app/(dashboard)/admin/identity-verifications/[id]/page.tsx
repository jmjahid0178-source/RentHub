"use client";

import { useState, useEffect } from "react";
import { useParams, useRouter } from "next/navigation";
import {
  ArrowLeft,
  CheckCircle2,
  XCircle,
  RefreshCw,
  Ban,
  ShieldCheck,
  CreditCard,
  Camera,
  User as UserIcon,
} from "lucide-react";
import {
  adminIdentityApi,
  extractVerificationError,
} from "@/features/identity-verification/api/identityVerificationApi";
import type { ExtractedNIDInfo } from "@/features/identity-verification/types";

const ACTIONS = [
  {
    key: "APPROVE",
    label: "Approve Verification",
    icon: CheckCircle2,
    cls: "bg-emerald-600 hover:bg-emerald-700 text-white",
  },
  {
    key: "REJECT",
    label: "Reject",
    icon: XCircle,
    cls: "bg-red-600 hover:bg-red-700 text-white",
  },
  {
    key: "REQUEST_RETRY",
    label: "Request Retry",
    icon: RefreshCw,
    cls: "bg-amber-500 hover:bg-amber-600 text-white",
  },
  {
    key: "REVOKE",
    label: "Revoke",
    icon: Ban,
    cls: "bg-slate-700 hover:bg-slate-800 text-white",
  },
];

interface FaceFrame {
  label: string;
  image: string;
}

interface Detail {
  id: string;
  user_id: string;
  user_email?: string;
  user_name?: string;
  status: string;
  attempt_count: number;
  card_format: string | null;
  document_type: string | null;
  document_number_masked: string | null;
  extracted_info: Partial<ExtractedNIDInfo>;
  original_extracted_info?: Partial<ExtractedNIDInfo>;
  front_ocr_status?: string;
  back_ocr_status?: string;
  ocr_metrics?: Record<string, unknown>;
  nid_front_image: string | null;
  nid_back_image: string | null;
  face_capture_frames: FaceFrame[];
  has_selfie_video?: boolean;
  selfie_video_mime?: string | null;
  selfie_challenge?: {
    nonce?: string;
    turn_direction?: string;
    actions?: string[];
    issued_at?: string;
    completed_at?: string;
    steps?: { code: string; instruction: string; min_duration_ms?: number }[];
    evaluation?: {
      duration_ms?: number;
      blink_at_ms?: number;
      turn_at_ms?: number;
      frames_tracked?: number;
    };
  };
  verification_outcome: string | null;
  decision_reason: string | null;
  verification_method: string | null;
  verification_version: string | null;
  consent_given: boolean;
  consent_at: string | null;
  verified_at: string | null;
  reviewed_at: string | null;
  review_notes: string | null;
  created_at: string;
}

export default function AdminVerificationDetailPage() {
  const params = useParams();
  const router = useRouter();
  const id = params?.id as string;

  const [detail, setDetail] = useState<Detail | null>(null);
  const [selfieVideoUrl, setSelfieVideoUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [notes, setNotes] = useState("");
  const [actionLoading, setActionLoading] = useState(false);
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [actionErr, setActionErr] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    let objUrl: string | null = null;

    adminIdentityApi
      .getById(id)
      .then(async (d) => {
        if (!active) return;
        setDetail(d);
        if (d?.review_notes) setNotes(d.review_notes);
        if (d?.has_selfie_video) {
          try {
            const rawBlob = await adminIdentityApi.getSelfieVideoBlob(id);
            if (!active) return;
            const typed = new Blob([rawBlob], {
              type: d.selfie_video_mime || rawBlob.type || "video/mp4",
            });
            objUrl = URL.createObjectURL(typed);
            setSelfieVideoUrl(objUrl);
          } catch {
            // video load optional fallback to keyframes
          }
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
      if (objUrl) URL.revokeObjectURL(objUrl);
    };
  }, [id]);

  const handleAction = async (action: string) => {
    if (action === "REJECT" && notes.trim().length < 5) {
      setActionErr(
        "Please enter a clear rejection reason above (at least 5 characters) before rejecting. The user will receive this reason via email and dashboard notification, and their submitted details will be removed."
      );
      return;
    }

    setActionLoading(true);
    setActionErr(null);
    setActionMsg(null);
    try {
      const res = await adminIdentityApi.review(id, action, notes || undefined);
      setActionMsg(res.message || `Verification ${action} completed.`);
      if (action === "REJECT") {
        // Reload cleared state cleanly
        const refreshed = await adminIdentityApi.getById(id).catch(() => null);
        if (refreshed) {
          setDetail(refreshed);
          setSelfieVideoUrl(null);
          return;
        }
      }
      setDetail((prev) =>
        prev
          ? {
              ...prev,
              status: res.status,
              reviewed_at: res.reviewed_at,
              review_notes: res.review_notes,
            }
          : prev
      );
    } catch (err) {
      setActionErr(extractVerificationError(err, "Review action failed. Please try again."));
    } finally {
      setActionLoading(false);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center py-24">
        <div className="w-8 h-8 rounded-full border-3 border-indigo-200 border-t-indigo-600 animate-spin" />
      </div>
    );
  }

  if (!detail) return <p className="text-slate-500 text-sm">Verification record not found.</p>;

  const info = detail.extracted_info ?? {};
  const originalInfo = detail.original_extracted_info ?? {};
  const editedSet = new Set(info.user_edited_fields ?? []);

  const nidFieldComparisons: {
    key: keyof ExtractedNIDInfo;
    label: string;
    original: string;
    confirmed: string;
  }[] = [
    {
      key: "name_en",
      label: "Full Name (English)",
      original: originalInfo.name_en || originalInfo.full_name || "—",
      confirmed: info.name_en || info.full_name || "—",
    },
    {
      key: "name_bn",
      label: "Bangla Name (নাম)",
      original: originalInfo.name_bn || "—",
      confirmed: info.name_bn || "—",
    },
    {
      key: "nid_number",
      label: "NID Number",
      original: originalInfo.nid_number || "—",
      confirmed: info.nid_number || detail.document_number_masked || "—",
    },
    {
      key: "date_of_birth",
      label: "Date of Birth",
      original: originalInfo.date_of_birth || "—",
      confirmed: info.date_of_birth || "—",
    },
    {
      key: "father_name",
      label: "Father's Name (পিতা)",
      original: originalInfo.father_name || "—",
      confirmed: info.father_name || "—",
    },
    {
      key: "mother_name",
      label: "Mother's Name (মাতা)",
      original: originalInfo.mother_name || "—",
      confirmed: info.mother_name || "—",
    },
    {
      key: "address",
      label: "Address (ঠিকানা)",
      original: originalInfo.address || "—",
      confirmed: info.address || "—",
    },
    {
      key: "blood_group",
      label: "Blood Group",
      original: originalInfo.blood_group || "—",
      confirmed: info.blood_group || "—",
    },
  ];

  const rows: [string, string | number | null | undefined][] = [
    ["Account User", `${detail.user_name ?? "—"} (${detail.user_email ?? detail.user_id})`],
    ["Current Status", detail.status],
    [
      "OCR Engine Status",
      `Front: ${detail.front_ocr_status ?? "—"} · Back: ${detail.back_ocr_status ?? "—"}`,
    ],
    ["User Confirmed Info", info.user_confirmed ? "Yes" : "No"],
    ["Consent Given", detail.consent_given ? "Yes" : "No"],
    ["Attempt Count", detail.attempt_count],
    ["Reviewed At", detail.reviewed_at ? new Date(detail.reviewed_at).toLocaleString() : "—"],
    ["Verified At", detail.verified_at ? new Date(detail.verified_at).toLocaleString() : "—"],
    ["Submitted At", new Date(detail.created_at).toLocaleString()],
  ];

  return (
    <div className="flex flex-col gap-6 max-w-5xl">
      <button
        onClick={() => router.back()}
        className="flex items-center gap-1.5 text-sm text-slate-500 hover:text-slate-700 transition-colors w-fit"
      >
        <ArrowLeft className="w-4 h-4" /> Back to verifications list
      </button>

      {/* Account Summary */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-100 flex items-center gap-2">
          <UserIcon className="w-4 h-4 text-indigo-600" />
          <h1 className="font-bold text-slate-900">Applicant Verification Summary</h1>
          <span className="ml-auto px-2.5 py-1 rounded-full bg-slate-100 text-slate-700 font-semibold text-xs">
            {detail.status}
          </span>
        </div>

        <dl className="grid grid-cols-1 md:grid-cols-3 divide-y md:divide-y-0 md:gap-px bg-slate-100">
          {rows.map(([label, value]) => (
            <div key={label} className="flex flex-col px-6 py-3 bg-white gap-0.5">
              <dt className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
                {label}
              </dt>
              <dd className="text-sm text-slate-800 font-medium break-words">
                {value ?? "—"}
              </dd>
            </div>
          ))}
        </dl>
      </div>

      {/* Original OCR Extracted Info vs User-Confirmed Details */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between gap-2">
          <h2 className="font-bold text-slate-900 text-sm">
            Extracted NID Details vs User Corrections
          </h2>
          <span className="text-xs text-slate-500">
            Edited fields are highlighted for admin inspection
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-50 border-b border-slate-200 text-[11px] uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-6 py-3 font-semibold">Field</th>
                <th className="px-6 py-3 font-semibold">Original OCR Extracted</th>
                <th className="px-6 py-3 font-semibold">User-Confirmed Value</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {nidFieldComparisons.map((item) => {
                const changed =
                  editedSet.has(item.key) ||
                  (item.original !== "—" &&
                    item.confirmed !== "—" &&
                    item.original.trim() !== item.confirmed.trim());
                return (
                  <tr key={item.key} className={changed ? "bg-amber-50/60" : "bg-white"}>
                    <td className="px-6 py-3 font-medium text-slate-700 whitespace-nowrap">
                      <div className="flex items-center gap-2">
                        <span>{item.label}</span>
                        {changed && (
                          <span className="px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 text-[10px] font-semibold">
                            Edited by user
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="px-6 py-3 text-slate-500 break-words whitespace-pre-line">
                      {item.original}
                    </td>
                    <td className="px-6 py-3 text-slate-900 font-medium break-words whitespace-pre-line">
                      {item.confirmed}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* NID Front & Back Images */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-6 flex flex-col gap-4">
        <div className="flex items-center gap-2">
          <CreditCard className="w-4 h-4 text-indigo-600" />
          <h2 className="font-bold text-slate-900 text-sm">
            Submitted Bangladesh NID Photos
          </h2>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          <div className="rounded-xl border border-slate-200 overflow-hidden bg-slate-50">
            <div className="px-4 py-2 bg-white border-b border-slate-100 text-xs font-semibold text-slate-700">
              NID Front Side
            </div>
            {detail.nid_front_image ? (
              <img
                src={detail.nid_front_image}
                alt="NID Front"
                className="w-full max-h-80 object-contain bg-slate-900/5"
              />
            ) : (
              <div className="py-16 text-center text-xs text-slate-400">No NID front image</div>
            )}
          </div>

          <div className="rounded-xl border border-slate-200 overflow-hidden bg-slate-50">
            <div className="px-4 py-2 bg-white border-b border-slate-100 text-xs font-semibold text-slate-700">
              NID Back Side
            </div>
            {detail.nid_back_image ? (
              <img
                src={detail.nid_back_image}
                alt="NID Back"
                className="w-full max-h-80 object-contain bg-slate-900/5"
              />
            ) : (
              <div className="py-16 text-center text-xs text-slate-400">No NID back image</div>
            )}
          </div>
        </div>
      </div>

      {/* Live Selfie Video Beside NID Portrait + Challenge Timestamps */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-6 flex flex-col gap-4">
        <div className="flex items-center gap-2">
          <Camera className="w-4 h-4 text-indigo-600" />
          <h2 className="font-bold text-slate-900 text-sm">
            Live Selfie Verification Video &amp; NID Comparison
          </h2>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          <div className="rounded-xl border border-slate-200 overflow-hidden bg-slate-50 flex flex-col">
            <div className="px-4 py-2 bg-white border-b border-slate-100 text-xs font-semibold text-slate-700 flex items-center justify-between">
              <span>Live Selfie Challenge Video</span>
              {detail.selfie_challenge?.evaluation?.duration_ms ? (
                <span className="text-[11px] text-slate-400 font-mono">
                  {(detail.selfie_challenge.evaluation.duration_ms / 1000).toFixed(1)}s
                </span>
              ) : null}
            </div>
            {selfieVideoUrl ? (
              <video
                src={selfieVideoUrl}
                controls
                playsInline
                className="w-full max-h-80 bg-black object-contain"
              />
            ) : (
              <div className="py-16 text-center text-xs text-slate-400">
                {detail.has_selfie_video ? "Loading selfie video…" : "No selfie video uploaded."}
              </div>
            )}
          </div>

          <div className="rounded-xl border border-slate-200 overflow-hidden bg-slate-50 flex flex-col">
            <div className="px-4 py-2 bg-white border-b border-slate-100 text-xs font-semibold text-slate-700">
              NID Front Portrait Reference
            </div>
            {detail.nid_front_image ? (
              <img
                src={detail.nid_front_image}
                alt="NID Portrait Comparison"
                className="w-full max-h-80 object-contain bg-slate-900/5"
              />
            ) : (
              <div className="py-16 text-center text-xs text-slate-400">No NID front image</div>
            )}
          </div>
        </div>

        {detail.selfie_challenge?.steps && detail.selfie_challenge.steps.length > 0 && (
          <div className="rounded-xl bg-slate-50 border border-slate-200 p-4 text-xs text-slate-700 flex flex-col gap-2">
            <div className="flex flex-wrap items-center gap-3 font-semibold text-slate-800">
              <span>
                Prompts Issued:{" "}
                {(detail.selfie_challenge.actions ?? []).join(" → ") || "LOOK_STRAIGHT"}
              </span>
              {detail.selfie_challenge.evaluation?.blink_at_ms !== undefined && (
                <span className="px-2 py-0.5 rounded bg-emerald-100 text-emerald-800 font-mono text-[11px]">
                  Blink @ {(detail.selfie_challenge.evaluation.blink_at_ms / 1000).toFixed(2)}s
                </span>
              )}
              {detail.selfie_challenge.evaluation?.turn_at_ms !== undefined && (
                <span className="px-2 py-0.5 rounded bg-indigo-100 text-indigo-800 font-mono text-[11px]">
                  Turn {detail.selfie_challenge.turn_direction} @{" "}
                  {(detail.selfie_challenge.evaluation.turn_at_ms / 1000).toFixed(2)}s
                </span>
              )}
            </div>
            <div className="text-[11px] text-slate-500">
              Issued:{" "}
              {detail.selfie_challenge.issued_at
                ? new Date(detail.selfie_challenge.issued_at).toLocaleString()
                : "—"}{" "}
              · Completed:{" "}
              {detail.selfie_challenge.completed_at
                ? new Date(detail.selfie_challenge.completed_at).toLocaleString()
                : "—"}
            </div>
          </div>
        )}

        {detail.face_capture_frames && detail.face_capture_frames.length > 0 && (
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 pt-1">
            {detail.face_capture_frames.map((frame, idx) => (
              <div
                key={`${frame.label}-${idx}`}
                className="rounded-xl border border-slate-200 overflow-hidden bg-slate-50 flex flex-col"
              >
                <img
                  src={frame.image}
                  alt={frame.label}
                  className="w-full aspect-square object-cover"
                />
                <div className="px-2.5 py-2 bg-white border-t border-slate-100 text-xs font-semibold text-slate-700 text-center">
                  {idx + 1}. {frame.label}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Admin Decision Controls */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-6 flex flex-col gap-4">
        <div className="flex items-center gap-2">
          <ShieldCheck className="w-4 h-4 text-indigo-600" />
          <h2 className="font-bold text-slate-900 text-sm">Admin Verification Decision</h2>
        </div>

        <textarea
          className="w-full border border-slate-200 rounded-xl px-4 py-3 text-sm text-slate-700 resize-none focus:outline-none focus:ring-2 focus:ring-indigo-500"
          rows={3}
          placeholder="Required for Rejection (min 5 chars): enter the clear reason shown in the user's email, notification, and dashboard popup..."
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
        />

        {actionMsg && (
          <div className="bg-emerald-50 border border-emerald-200 rounded-xl px-4 py-3 text-sm text-emerald-700 flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 flex-shrink-0" />
            <span>{actionMsg}</span>
          </div>
        )}

        {actionErr && (
          <div className="bg-red-50 border border-red-200 rounded-xl px-4 py-3 text-sm text-red-700">
            {actionErr}
          </div>
        )}

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          {ACTIONS.map(({ key, label, icon: Icon, cls }) => (
            <button
              key={key}
              id={`btn-admin-${key.toLowerCase()}`}
              onClick={() => handleAction(key)}
              disabled={actionLoading}
              className={`flex items-center justify-center gap-1.5 py-2.5 px-3 rounded-xl text-xs font-semibold transition-all ${cls} disabled:opacity-50`}
            >
              <Icon className="w-3.5 h-3.5" />
              <span>{label}</span>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
