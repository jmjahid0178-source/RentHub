"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { FileSearch, CheckCircle2, AlertCircle, Loader2, ArrowLeft } from "lucide-react";
import {
  identityVerificationApi,
  extractVerificationError,
} from "@/features/identity-verification/api/identityVerificationApi";
import type { ExtractedNIDInfo } from "@/features/identity-verification/types";

const EMPTY_FORM: ExtractedNIDInfo = {
  full_name: "",
  nid_number: "",
  date_of_birth: "",
  father_name: "",
  mother_name: "",
  address: "",
  blood_group: "",
};

export default function VerifyIdentityReviewInfoPage() {
  const router = useRouter();
  const [form, setForm] = useState<ExtractedNIDInfo>(EMPTY_FORM);
  const [ocrNote, setOcrNote] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;

    async function loadExtracted() {
      try {
        const statusRes = await identityVerificationApi.getStatus();
        if (!active) return;

        if (!statusRes.has_nid_front || !statusRes.has_nid_back) {
          router.replace("/verify-identity/document");
          return;
        }

        const cachedRaw =
          typeof window !== "undefined"
            ? sessionStorage.getItem("renthub_nid_extracted_info")
            : null;
        const cached = cachedRaw ? JSON.parse(cachedRaw) : {};
        const info = {
          ...EMPTY_FORM,
          ...cached,
          ...(statusRes.extracted_info ?? {}),
        };
        setForm({
          full_name: info.full_name || "",
          nid_number: info.nid_number || "",
          date_of_birth: info.date_of_birth || "",
          father_name: info.father_name || "",
          mother_name: info.mother_name || "",
          address: info.address || "",
          blood_group: info.blood_group || "",
        });
        setOcrNote(info.ocr_note || "");
      } catch {
        // Fallback to sessionStorage if status call fails
        if (typeof window !== "undefined") {
          const raw = sessionStorage.getItem("renthub_nid_extracted_info");
          if (raw) {
            const parsed = JSON.parse(raw);
            setForm({ ...EMPTY_FORM, ...parsed });
            setOcrNote(parsed.ocr_note || "");
          }
        }
      } finally {
        if (active) setLoading(false);
      }
    }

    loadExtracted();
    return () => {
      active = false;
    };
  }, [router]);

  const handleConfirm = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.full_name.trim() || !form.nid_number.trim() || !form.date_of_birth.trim()) {
      setError("Please verify that Full Name, NID Number, and Date of Birth are filled in.");
      return;
    }

    setSaving(true);
    setError(null);
    try {
      await identityVerificationApi.confirmInfo(form);
      if (typeof window !== "undefined") {
        sessionStorage.setItem(
          "renthub_nid_extracted_info",
          JSON.stringify({ ...form, user_confirmed: true })
        );
      }
      router.push("/verify-identity/selfie");
    } catch (err: unknown) {
      setError(extractVerificationError(err, "Failed to save NID details. Please try again."));
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <div className="bg-white rounded-2xl border border-slate-200 p-12 flex flex-col items-center justify-center gap-3">
        <Loader2 className="w-7 h-7 animate-spin text-indigo-600" />
        <p className="text-sm text-slate-600">Loading extracted NID information...</p>
      </div>
    );
  }

  return (
    <form
      onSubmit={handleConfirm}
      className="bg-white rounded-2xl border border-slate-200 shadow-sm p-6 sm:p-8 flex flex-col gap-6"
    >
      <div className="flex items-start gap-3">
        <div className="w-11 h-11 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center flex-shrink-0">
          <FileSearch className="w-6 h-6" />
        </div>
        <div>
          <span className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
            Step 3 of 4 — Recheck Extracted Information
          </span>
          <h1 className="text-xl font-bold text-slate-900 mt-0.5">
            Please Recheck Your NID Details
          </h1>
          <p className="text-sm text-slate-600 mt-1">
            Review every field retrieved from your NID front &amp; back images below. Correct any OCR misreads so our verification team receives accurate information.
          </p>
        </div>
      </div>

      <div className="rounded-xl bg-amber-50 border border-amber-200 px-4 py-3 text-xs text-amber-900">
        {ocrNote ? (
          <>
            <strong>OCR Notice:</strong> {ocrNote}
          </>
        ) : (
          <>
            <strong>Double-check carefully:</strong> Ensure your Full Name, NID Number, Date of Birth, and Address match your physical NID card exactly before continuing.
          </>
        )}
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div className="sm:col-span-2">
          <label className="block text-xs font-semibold text-slate-700 mb-1.5">
            Full Name (as on NID) <span className="text-red-500">*</span>
          </label>
          <input
            type="text"
            required
            value={form.full_name}
            onChange={(e) => setForm((p) => ({ ...p, full_name: e.target.value }))}
            placeholder="e.g. MD. WASHIM AKRAM"
            className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500"
          />
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1.5">
            NID Number <span className="text-red-500">*</span>
          </label>
          <input
            type="text"
            required
            value={form.nid_number}
            onChange={(e) => setForm((p) => ({ ...p, nid_number: e.target.value }))}
            placeholder="10, 13, or 17 digit NID"
            className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm text-slate-900 font-mono focus:outline-none focus:ring-2 focus:ring-indigo-500"
          />
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1.5">
            Date of Birth <span className="text-red-500">*</span>
          </label>
          <input
            type="text"
            required
            value={form.date_of_birth}
            onChange={(e) => setForm((p) => ({ ...p, date_of_birth: e.target.value }))}
            placeholder="e.g. 01 Jan 2004"
            className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500"
          />
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1.5">
            Father&apos;s Name
          </label>
          <input
            type="text"
            value={form.father_name}
            onChange={(e) => setForm((p) => ({ ...p, father_name: e.target.value }))}
            placeholder="Father's name (Bangla or English)"
            className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500"
          />
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1.5">
            Mother&apos;s Name
          </label>
          <input
            type="text"
            value={form.mother_name}
            onChange={(e) => setForm((p) => ({ ...p, mother_name: e.target.value }))}
            placeholder="Mother's name (Bangla or English)"
            className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500"
          />
        </div>

        <div className="sm:col-span-2">
          <label className="block text-xs font-semibold text-slate-700 mb-1.5">
            Address (from NID Back Side)
          </label>
          <textarea
            rows={2}
            value={form.address}
            onChange={(e) => setForm((p) => ({ ...p, address: e.target.value }))}
            placeholder="House / Village, Post Office, Upazila, District"
            className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500 resize-none"
          />
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1.5">
            Blood Group (optional)
          </label>
          <input
            type="text"
            value={form.blood_group}
            onChange={(e) => setForm((p) => ({ ...p, blood_group: e.target.value }))}
            placeholder="e.g. O+, A+, B+"
            className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500"
          />
        </div>
      </div>

      {error && (
        <div className="rounded-xl bg-red-50 border border-red-200 p-4 flex items-start gap-2.5 text-sm text-red-700">
          <AlertCircle className="w-5 h-5 flex-shrink-0 mt-0.5" />
          <span>{error}</span>
        </div>
      )}

      <div className="flex flex-wrap items-center gap-3 pt-1">
        <button
          type="button"
          onClick={() => router.push("/verify-identity/document")}
          className="px-4 py-3 rounded-xl border border-slate-200 hover:bg-slate-50 text-slate-700 text-sm font-semibold inline-flex items-center gap-1.5"
        >
          <ArrowLeft className="w-4 h-4" />
          <span>Re-upload NID</span>
        </button>

        <button
          type="submit"
          disabled={saving}
          className="flex-1 py-3 px-5 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white font-semibold text-sm flex items-center justify-center gap-2 transition-colors"
        >
          {saving ? (
            <>
              <Loader2 className="w-4 h-4 animate-spin" />
              <span>Saving confirmed details...</span>
            </>
          ) : (
            <>
              <CheckCircle2 className="w-4 h-4" />
              <span>Confirm Details &amp; Continue to Face Capture</span>
            </>
          )}
        </button>
      </div>
    </form>
  );
}
