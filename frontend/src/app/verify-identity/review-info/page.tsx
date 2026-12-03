"use client";

import { useEffect, useState, useRef, useCallback, Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  FileSearch,
  CheckCircle2,
  AlertCircle,
  Loader2,
  ArrowLeft,
  RotateCw,
  RefreshCw,
} from "lucide-react";
import {
  identityVerificationApi,
  extractVerificationError,
  DraftStatusResult,
} from "@/features/identity-verification/api/identityVerificationApi";
import type { ExtractedNIDInfo } from "@/features/identity-verification/types";

const EMPTY_FORM: ExtractedNIDInfo = {
  full_name: "",
  name_en: "",
  name_bn: "",
  nid_number: "",
  date_of_birth: "",
  father_name: "",
  mother_name: "",
  address: "",
  blood_group: "",
};

const EDITABLE_KEYS = [
  "full_name",
  "name_en",
  "name_bn",
  "nid_number",
  "date_of_birth",
  "father_name",
  "mother_name",
  "address",
  "blood_group",
] as const;

type EditableKey = (typeof EDITABLE_KEYS)[number];

function SideImagePanel({
  title,
  status,
  errorText,
  imageSrc,
  side,
  retryingSide,
  onRotate,
  onRetry,
}: {
  title: string;
  status: string;
  errorText: string | null;
  imageSrc: string | null;
  side: "front" | "back";
  retryingSide: string | null;
  onRotate: () => void;
  onRetry: () => void;
}) {
  const isBusy =
    retryingSide === side || status === "PENDING" || status === "PROCESSING";
  const isFailed = status === "FAILED";

  return (
    <div className="rounded-xl border border-slate-200 overflow-hidden bg-slate-50 flex flex-col">
      <div className="px-3.5 py-2.5 bg-white border-b border-slate-200 flex items-center justify-between gap-2">
        <span className="text-xs font-semibold uppercase tracking-wide text-slate-700">
          {title}
        </span>
        <span
          className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold ${
            status === "COMPLETED"
              ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
              : status === "FAILED"
                ? "bg-red-50 text-red-700 border border-red-200"
                : "bg-indigo-50 text-indigo-700 border border-indigo-200"
          }`}
        >
          {isBusy && <Loader2 className="w-3 h-3 animate-spin" />}
          {status === "COMPLETED"
            ? "Read Complete"
            : status === "FAILED"
              ? "Could Not Read"
              : "Reading…"}
        </span>
      </div>

      {imageSrc ? (
        <div className="bg-slate-900/5 p-2 flex items-center justify-center">
          <img
            src={imageSrc}
            alt={title}
            className="w-full max-h-52 object-contain rounded-lg bg-white"
          />
        </div>
      ) : (
        <div className="h-36 flex items-center justify-center text-xs text-slate-400">
          Saved image preview loading…
        </div>
      )}

      {isFailed && errorText && (
        <div className="px-3 py-2 bg-red-50 border-t border-red-100 text-[11px] text-red-700">
          {errorText}
        </div>
      )}

      <div className="px-3 py-2 bg-white border-t border-slate-100 flex items-center justify-between gap-2">
        <button
          type="button"
          onClick={onRotate}
          disabled={isBusy}
          className="inline-flex items-center gap-1 text-xs font-medium text-slate-700 hover:text-indigo-600 disabled:opacity-50"
        >
          <RotateCw className="w-3.5 h-3.5" />
          <span>Rotate 90° &amp; Re-read</span>
        </button>

        <button
          type="button"
          onClick={onRetry}
          disabled={isBusy}
          className={`inline-flex items-center gap-1 text-xs font-semibold px-2.5 py-1 rounded-lg transition-colors disabled:opacity-50 ${
            isFailed
              ? "bg-amber-100 text-amber-900 hover:bg-amber-200"
              : "text-indigo-600 hover:bg-indigo-50"
          }`}
        >
          <RefreshCw className={`w-3.5 h-3.5 ${isBusy ? "animate-spin" : ""}`} />
          <span>{side === "front" ? "Retry front side" : "Retry back side"}</span>
        </button>
      </div>
    </div>
  );
}

function ReviewInfoContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const queryDraftId = searchParams.get("draft_id");

  const [draftId, setDraftId] = useState<string | null>(queryDraftId);
  const [draft, setDraft] = useState<DraftStatusResult | null>(null);
  const [form, setForm] = useState<ExtractedNIDInfo>(EMPTY_FORM);
  const editedFieldsRef = useRef<Set<EditableKey>>(new Set());
  const saveTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [retryingSide, setRetryingSide] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const mergeDraftIntoForm = useCallback((nextDraft: DraftStatusResult) => {
    const incoming = nextDraft.extracted_info ?? {};
    if (Array.isArray(incoming.user_edited_fields)) {
      for (const f of incoming.user_edited_fields) {
        if (EDITABLE_KEYS.includes(f as EditableKey)) {
          editedFieldsRef.current.add(f as EditableKey);
        }
      }
    }

    setForm((prev) => {
      const next: ExtractedNIDInfo = { ...prev };
      for (const key of EDITABLE_KEYS) {
        if (editedFieldsRef.current.has(key)) {
          continue;
        }
        const val = incoming[key];
        if (typeof val === "string") {
          next[key] = val;
        }
      }
      // Keep full_name synced with name_en unless user edited full_name directly
      if (!editedFieldsRef.current.has("full_name") && !next.full_name && next.name_en) {
        next.full_name = next.name_en;
      }
      if (!editedFieldsRef.current.has("name_en") && !next.name_en && next.full_name) {
        next.name_en = next.full_name;
      }
      return next;
    });
  }, []);

  useEffect(() => {
    let active = true;

    async function init() {
      let resolvedDraftId =
        queryDraftId ||
        (typeof window !== "undefined"
          ? sessionStorage.getItem("renthub_nid_draft_id")
          : null);

      try {
        if (!resolvedDraftId) {
          const statusRes = await identityVerificationApi.getStatus();
          if (!active) return;
          if (!statusRes.has_nid_front || !statusRes.has_nid_back) {
            router.replace("/verify-identity/document");
            return;
          }
          resolvedDraftId = statusRes.draft_id;
          if (!resolvedDraftId) {
            // Legacy fallback without draft_id
            const info = { ...EMPTY_FORM, ...(statusRes.extracted_info ?? {}) };
            setForm((prev) => ({ ...prev, ...info }));
            setLoading(false);
            return;
          }
        }

        if (!active || !resolvedDraftId) return;
        setDraftId(resolvedDraftId);
        if (typeof window !== "undefined") {
          sessionStorage.setItem("renthub_nid_draft_id", resolvedDraftId);
        }

        const draftRes = await identityVerificationApi.getDraft(resolvedDraftId);
        if (!active) return;
        setDraft(draftRes);
        mergeDraftIntoForm(draftRes);
      } catch (err) {
        if (!active) return;
        setError(
          extractVerificationError(
            err,
            "Could not load saved NID draft. You may enter details manually or re-upload."
          )
        );
      } finally {
        if (active) setLoading(false);
      }
    }

    init();
    return () => {
      active = false;
    };
  }, [queryDraftId, router, mergeDraftIntoForm]);

  const frontStatus = draft?.front_ocr_status ?? "COMPLETED";
  const backStatus = draft?.back_ocr_status ?? "COMPLETED";
  const ocrRunning =
    frontStatus === "PENDING" ||
    frontStatus === "PROCESSING" ||
    backStatus === "PENDING" ||
    backStatus === "PROCESSING";

  // Background poll while front or back OCR is pending/processing
  useEffect(() => {
    if (!draftId || !ocrRunning) return;

    const timer = setInterval(async () => {
      try {
        const updated = await identityVerificationApi.getDraft(draftId);
        setDraft(updated);
        mergeDraftIntoForm(updated);
      } catch {
        // Ignore transient poll errors; next tick retries
      }
    }, 2000);

    return () => clearInterval(timer);
  }, [draftId, ocrRunning, mergeDraftIntoForm]);

  const queueSaveDraftFields = (nextForm: ExtractedNIDInfo) => {
    if (!draftId) return;
    if (saveTimerRef.current) clearTimeout(saveTimerRef.current);
    saveTimerRef.current = setTimeout(() => {
      identityVerificationApi
        .saveDraftFields(draftId, {
          ...nextForm,
          user_edited_fields: Array.from(editedFieldsRef.current),
        })
        .catch(() => {});
    }, 500);
  };

  const handleFieldChange = (key: EditableKey, value: string) => {
    editedFieldsRef.current.add(key);
    setForm((prev) => {
      const next = { ...prev, [key]: value };
      if (key === "name_en") {
        next.full_name = value;
        editedFieldsRef.current.add("full_name");
      }
      queueSaveDraftFields(next);
      return next;
    });
  };

  const handleRetrySide = async (
    side: "front" | "back",
    rotateDeg = 0
  ) => {
    if (!draftId) return;
    setError(null);
    setRetryingSide(side);
    try {
      const updated = await identityVerificationApi.retryDraftOcr(draftId, {
        side,
        rotate_front_deg: side === "front" ? rotateDeg : 0,
        rotate_back_deg: side === "back" ? rotateDeg : 0,
      });
      setDraft(updated);
      mergeDraftIntoForm(updated);
    } catch (err) {
      setError(extractVerificationError(err, `Failed to retry ${side} side OCR.`));
    } finally {
      setRetryingSide(null);
    }
  };

  const handleConfirm = async (e: React.FormEvent) => {
    e.preventDefault();
    const resolvedFullName = (form.name_en || form.full_name).trim();
    if (!resolvedFullName || !form.nid_number.trim() || !form.date_of_birth.trim()) {
      setError(
        "Please make sure Full Name, NID Number, and Date of Birth are filled in before continuing."
      );
      return;
    }

    setSaving(true);
    setError(null);
    try {
      const payload: ExtractedNIDInfo = {
        ...form,
        full_name: resolvedFullName,
        name_en: form.name_en || resolvedFullName,
        user_edited_fields: Array.from(editedFieldsRef.current),
      };
      await identityVerificationApi.confirmInfo(payload);
      if (typeof window !== "undefined") {
        sessionStorage.setItem(
          "renthub_nid_extracted_info",
          JSON.stringify({ ...payload, user_confirmed: true })
        );
      }
      router.push("/verify-identity/selfie");
    } catch (err: unknown) {
      setError(
        extractVerificationError(err, "Failed to save NID details. Please try again.")
      );
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <div className="bg-white rounded-2xl border border-slate-200 p-12 flex flex-col items-center justify-center gap-3 max-w-3xl mx-auto">
        <Loader2 className="w-7 h-7 animate-spin text-indigo-600" />
        <p className="text-sm text-slate-600">Loading your saved NID photos…</p>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-5">
      {/* Status Banner */}
      {ocrRunning ? (
        <div className="rounded-2xl bg-indigo-50 border border-indigo-200 px-5 py-4 flex items-center gap-3 text-indigo-900 shadow-sm">
          <Loader2 className="w-5 h-5 animate-spin text-indigo-600 flex-shrink-0" />
          <div>
            <p className="text-sm font-semibold">
              Photos saved. Reading your NID details…
            </p>
            <p className="text-xs text-indigo-700 mt-0.5">
              Fields will fill in automatically as each side finishes. You can start typing or correcting details right now — anything you edit will be preserved.
            </p>
          </div>
        </div>
      ) : frontStatus === "COMPLETED" && backStatus === "FAILED" ? (
        <div className="rounded-2xl bg-amber-50 border border-amber-200 px-5 py-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-amber-900">
          <div>
            <p className="text-sm font-semibold">
              Front side extracted, but Back side could not be read automatically.
            </p>
            <p className="text-xs text-amber-800 mt-0.5">
              You can retry reading the back side (or rotate it 90°), or enter your address manually below.
            </p>
          </div>
          <button
            type="button"
            onClick={() => handleRetrySide("back", 0)}
            disabled={retryingSide === "back"}
            className="px-3.5 py-2 rounded-xl bg-amber-600 hover:bg-amber-700 text-white text-xs font-semibold inline-flex items-center gap-1.5 flex-shrink-0"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            <span>Retry back side</span>
          </button>
        </div>
      ) : frontStatus === "FAILED" && backStatus === "COMPLETED" ? (
        <div className="rounded-2xl bg-amber-50 border border-amber-200 px-5 py-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-amber-900">
          <div>
            <p className="text-sm font-semibold">
              Back side extracted, but Front side could not be read automatically.
            </p>
            <p className="text-xs text-amber-800 mt-0.5">
              You can retry reading the front side (or rotate it 90°), or fill in your details below.
            </p>
          </div>
          <button
            type="button"
            onClick={() => handleRetrySide("front", 0)}
            disabled={retryingSide === "front"}
            className="px-3.5 py-2 rounded-xl bg-amber-600 hover:bg-amber-700 text-white text-xs font-semibold inline-flex items-center gap-1.5 flex-shrink-0"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            <span>Retry front side</span>
          </button>
        </div>
      ) : (
        <div className="rounded-2xl bg-emerald-50 border border-emerald-200 px-5 py-3.5 text-xs text-emerald-900">
          <strong>Double-check carefully:</strong> Compare every extracted field against your NID photos beside the form before continuing to face capture.
        </div>
      )}

      {/* Side-by-side Card Previews + Editable Form */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Left: Saved NID Front & Back Images for visual comparison */}
        <div className="lg:col-span-5 flex flex-col gap-4">
          <SideImagePanel
            title="NID Front Side"
            status={frontStatus}
            errorText={draft?.front_ocr_error ?? null}
            imageSrc={draft?.nid_front_image ?? null}
            side="front"
            retryingSide={retryingSide}
            onRotate={() => handleRetrySide("front", 90)}
            onRetry={() => handleRetrySide("front", 0)}
          />
          <SideImagePanel
            title="NID Back Side"
            status={backStatus}
            errorText={draft?.back_ocr_error ?? null}
            imageSrc={draft?.nid_back_image ?? null}
            side="back"
            retryingSide={retryingSide}
            onRotate={() => handleRetrySide("back", 90)}
            onRetry={() => handleRetrySide("back", 0)}
          />
        </div>

        {/* Right: Editable NID Fields */}
        <form
          onSubmit={handleConfirm}
          className="lg:col-span-7 bg-white rounded-2xl border border-slate-200 shadow-sm p-6 flex flex-col gap-5"
        >
          <div className="flex items-start gap-3">
            <div className="w-10 h-10 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center flex-shrink-0">
              <FileSearch className="w-5 h-5" />
            </div>
            <div>
              <span className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
                Step 3 of 4 — Recheck Extracted Information
              </span>
              <h1 className="text-lg font-bold text-slate-900 mt-0.5">
                Recheck &amp; Confirm Your NID Details
              </h1>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="sm:col-span-2">
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                Full Name (English) <span className="text-red-500">*</span>
              </label>
              <input
                type="text"
                required
                value={form.name_en || form.full_name}
                onChange={(e) => handleFieldChange("name_en", e.target.value)}
                placeholder="e.g. MD. MUJIBUR RAHMAN"
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>

            <div className="sm:col-span-2">
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                নাম (Bangla Name)
              </label>
              <input
                type="text"
                value={form.name_bn ?? ""}
                onChange={(e) => handleFieldChange("name_bn", e.target.value)}
                placeholder="যেমন: মোঃ মুজিবুর রহমান"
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
                onChange={(e) => handleFieldChange("nid_number", e.target.value)}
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
                onChange={(e) => handleFieldChange("date_of_birth", e.target.value)}
                placeholder="e.g. 02 Nov 1978"
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                Father&apos;s Name (পিতা)
              </label>
              <input
                type="text"
                value={form.father_name}
                onChange={(e) => handleFieldChange("father_name", e.target.value)}
                placeholder="Father's name (Bangla or English)"
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                Mother&apos;s Name (মাতা)
              </label>
              <input
                type="text"
                value={form.mother_name}
                onChange={(e) => handleFieldChange("mother_name", e.target.value)}
                placeholder="Mother's name (Bangla or English)"
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>

            <div className="sm:col-span-2">
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                Address (ঠিকানা — NID Back Side)
              </label>
              <textarea
                rows={3}
                value={form.address}
                onChange={(e) => handleFieldChange("address", e.target.value)}
                placeholder="House / Village, Post Office, Upazila, District"
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500 resize-y"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                Blood Group (optional)
              </label>
              <input
                type="text"
                value={form.blood_group}
                onChange={(e) => handleFieldChange("blood_group", e.target.value)}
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

          <div className="flex flex-col sm:flex-row gap-3 pt-2">
            <button
              type="button"
              onClick={() => router.push("/verify-identity/document")}
              className="py-3 px-4 rounded-xl border border-slate-200 hover:bg-slate-50 text-slate-700 text-sm font-semibold inline-flex items-center justify-center gap-2"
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
                  <span>Saving Verified Details...</span>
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
      </div>
    </div>
  );
}

export default function VerifyIdentityReviewInfoPage() {
  return (
    <Suspense
      fallback={
        <div className="bg-white rounded-2xl border border-slate-200 p-12 flex flex-col items-center justify-center gap-3 max-w-3xl mx-auto">
          <Loader2 className="w-7 h-7 animate-spin text-indigo-600" />
          <p className="text-sm text-slate-600">Loading NID review…</p>
        </div>
      }
    >
      <ReviewInfoContent />
    </Suspense>
  );
}
