"use client";

import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import {
  Shield,
  Filter,
  ChevronRight,
  CheckCircle2,
  Clock,
  XCircle,
  AlertTriangle,
  Ban,
} from "lucide-react";
import { adminIdentityApi } from "@/features/identity-verification/api/identityVerificationApi";

const STATUS_FILTERS = ["ALL", "MANUAL_REVIEW", "VERIFIED", "PENDING", "FAILED", "REVOKED"];

const STATUS_CONFIG: Record<string, { icon: React.ElementType; label: string; badge: string }> = {
  MANUAL_REVIEW: {
    icon: AlertTriangle,
    label: "Pending Review",
    badge: "bg-amber-100 text-amber-800",
  },
  VERIFIED: { icon: CheckCircle2, label: "Approved", badge: "bg-emerald-100 text-emerald-700" },
  PENDING: { icon: Clock, label: "In Progress", badge: "bg-blue-100 text-blue-700" },
  PROCESSING: { icon: Clock, label: "Processing", badge: "bg-violet-100 text-violet-700" },
  FAILED: { icon: XCircle, label: "Rejected", badge: "bg-red-100 text-red-700" },
  REVOKED: { icon: Ban, label: "Revoked", badge: "bg-slate-100 text-slate-600" },
};

interface VerificationRecord {
  id: string;
  user_id: string;
  user_email?: string;
  user_name?: string;
  nid_full_name?: string | null;
  document_number_masked?: string | null;
  status: string;
  attempt_count: number;
  has_nid_front?: boolean;
  has_nid_back?: boolean;
  face_frames_count?: number;
  has_selfie_video?: boolean;
  verified_at: string | null;
  updated_at: string;
  created_at: string;
}

export default function AdminIdentityVerificationsPage() {
  const router = useRouter();
  const [records, setRecords] = useState<VerificationRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [activeFilter, setActiveFilter] = useState("ALL");

  const fetchRecords = async (filter: string) => {
    setLoading(true);
    try {
      const status = filter === "ALL" ? undefined : filter;
      const data = await adminIdentityApi.list(status);
      setRecords(data);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchRecords(activeFilter);
  }, [activeFilter]);

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-indigo-50 flex items-center justify-center">
            <Shield className="w-5 h-5 text-indigo-600" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-slate-900">Identity Verifications</h1>
            <p className="text-sm text-slate-500">
              Review submitted NID front/back photos, confirmed details, and live face capture poses
            </p>
          </div>
        </div>
      </div>

      <div className="flex items-center gap-2 flex-wrap">
        <Filter className="w-4 h-4 text-slate-400 flex-shrink-0" />
        {STATUS_FILTERS.map((f) => (
          <button
            key={f}
            id={`filter-${f.toLowerCase()}`}
            onClick={() => setActiveFilter(f)}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-all ${
              activeFilter === f
                ? "bg-indigo-600 text-white shadow-sm"
                : "bg-slate-100 text-slate-600 hover:bg-slate-200"
            }`}
          >
            {f === "MANUAL_REVIEW" ? "PENDING REVIEW" : f.replace("_", " ")}
          </button>
        ))}
      </div>

      <div className="bg-white rounded-2xl border border-slate-100 shadow-sm overflow-x-auto">
        {loading ? (
          <div className="flex items-center justify-center py-16">
            <div className="w-8 h-8 rounded-full border-3 border-indigo-200 border-t-indigo-600 animate-spin" />
          </div>
        ) : records.length === 0 ? (
          <div className="text-center py-16 text-slate-400 text-sm">No records found.</div>
        ) : (
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-slate-100 bg-slate-50">
                <th className="text-left px-5 py-3.5 text-xs font-semibold text-slate-500 uppercase tracking-wide">
                  Customer
                </th>
                <th className="text-left px-4 py-3.5 text-xs font-semibold text-slate-500 uppercase tracking-wide">
                  NID Name / Number
                </th>
                <th className="text-left px-4 py-3.5 text-xs font-semibold text-slate-500 uppercase tracking-wide">
                  Status
                </th>
                <th className="text-left px-4 py-3.5 text-xs font-semibold text-slate-500 uppercase tracking-wide">
                  Evidence
                </th>
                <th className="text-left px-4 py-3.5 text-xs font-semibold text-slate-500 uppercase tracking-wide">
                  Updated
                </th>
                <th className="px-4 py-3.5" />
              </tr>
            </thead>
            <tbody>
              {records.map((r) => {
                const cfg = STATUS_CONFIG[r.status] ?? STATUS_CONFIG.FAILED;
                const Icon = cfg.icon;
                return (
                  <tr
                    key={r.id}
                    className="border-b border-slate-50 hover:bg-slate-50/60 cursor-pointer transition-colors"
                    onClick={() => router.push(`/admin/identity-verifications/${r.id}`)}
                  >
                    <td className="px-5 py-4">
                      <div className="font-medium text-slate-900">
                        {r.user_name || r.user_id.slice(0, 8)}
                      </div>
                      {r.user_email && (
                        <div className="text-xs text-slate-500">{r.user_email}</div>
                      )}
                    </td>
                    <td className="px-4 py-4">
                      <div className="text-slate-800 font-medium text-xs">
                        {r.nid_full_name || "—"}
                      </div>
                      <div className="text-slate-500 font-mono text-xs">
                        {r.document_number_masked || "—"}
                      </div>
                    </td>
                    <td className="px-4 py-4">
                      <span
                        className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold ${cfg.badge}`}
                      >
                        <Icon className="w-3 h-3" />
                        {cfg.label}
                      </span>
                    </td>
                    <td className="px-4 py-4 text-xs text-slate-600">
                      {r.has_nid_front && r.has_nid_back ? "NID F+B" : r.has_nid_front ? "NID Front" : "No NID"} ·{" "}
                      {r.has_selfie_video ? "Selfie Video" : `${r.face_frames_count ?? 0} frames`}
                    </td>
                    <td className="px-4 py-4 text-slate-500 text-xs">
                      {new Date(r.updated_at || r.created_at).toLocaleDateString()}
                    </td>
                    <td className="px-4 py-4 text-right">
                      <ChevronRight className="w-4 h-4 text-slate-400 ml-auto" />
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
