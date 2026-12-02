"use client";

import { useState, useRef } from "react";
import { useRouter } from "next/navigation";
import {
  FileText,
  Upload,
  CheckCircle2,
  AlertCircle,
  Loader2,
  CreditCard,
  ShieldAlert,
} from "lucide-react";
import {
  identityVerificationApi,
  DocumentUploadResult,
} from "@/features/identity-verification/api/identityVerificationApi";

const SUPPORTED_FORMATS_INFO = [
  {
    code: "BD_NID_SMART_CARD_FRONT",
    title: "Bangladesh Smart NID Card (Front)",
    hint: "Chip-style card showing People's Republic of Bangladesh / National ID Card header, English/Bangla fields, and left portrait.",
  },
  {
    code: "BD_NID_CLASSIC_FRONT",
    title: "Bangladesh Classic / Laminated NID (Front)",
    hint: "Green/white laminated NID showing গণপ্রজাতন্ত্রী বাংলাদেশ সরকার / জাতীয় পরিচয় পত্র header, ID NO, and left portrait.",
  },
];

export default function VerifyIdentityDocumentPage() {
  const router = useRouter();
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [previewUnsupported, setPreviewUnsupported] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [screenResult, setScreenResult] = useState<DocumentUploadResult | null>(null);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    const mime = (file.type || "").toLowerCase();
    const nameLower = (file.name || "").toLowerCase();
    const isAllowedMime = [
      "image/jpeg",
      "image/jpg",
      "image/png",
      "image/webp",
      "image/heic",
      "image/heif",
      "image/heic-sequence",
      "image/heif-sequence",
    ].includes(mime);
    const isHeicExt = nameLower.endsWith(".heic") || nameLower.endsWith(".heif");
    const isStandardExt =
      nameLower.endsWith(".jpg") ||
      nameLower.endsWith(".jpeg") ||
      nameLower.endsWith(".png") ||
      nameLower.endsWith(".webp");

    if (!isAllowedMime && !(mime === "" && (isHeicExt || isStandardExt)) && !isHeicExt) {
      setError("Please select a JPEG, PNG, WebP, or HEIC photo of your Bangladesh NID card.");
      return;
    }

    setError(null);
    setScreenResult(null);
    setPreviewUnsupported(false);
    setSelectedFile(file);
    const reader = new FileReader();
    reader.onload = () => setPreviewUrl(typeof reader.result === "string" ? reader.result : null);
    reader.readAsDataURL(file);
  };

  const handleResetCapture = () => {
    setSelectedFile(null);
    setPreviewUrl(null);
    setPreviewUnsupported(false);
    setError(null);
    setScreenResult(null);
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  };

  const handleUpload = async () => {
    if (!selectedFile) {
      setError("Please capture or choose your Bangladesh NID front image first.");
      return;
    }

    setUploading(true);
    setError(null);
    setScreenResult(null);

    try {
      const result = await identityVerificationApi.uploadDocument(selectedFile);
      setScreenResult(result);

      if (
        result.passed &&
        result.status === "DOCUMENT_ACCEPTED" &&
        result.face_detected &&
        result.session_id
      ) {
        router.push(
          `/verify-identity/selfie?session_id=${encodeURIComponent(result.session_id)}`
        );
        return;
      }

      // Stop before opening the camera on unrelated images or unreadable cards
      setError(
        result.message ||
          "This image could not be verified as a readable Bangladesh NID front card. Please capture a clear photo of your card."
      );
    } catch (err: unknown) {
      const resp = (err as { response?: { status?: number; data?: { detail?: string; message?: string } } })
        ?.response;
      if (resp?.status === 503) {
        setError("Verification temporarily unavailable.");
      } else {
        setError(
          resp?.data?.detail ||
            resp?.data?.message ||
            "Document screening failed. Please upload a clear photo of your Bangladesh NID front card."
        );
      }
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-6 sm:p-8 flex flex-col gap-6">
      <div className="flex items-start gap-3">
        <div className="w-11 h-11 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center flex-shrink-0">
          <CreditCard className="w-6 h-6" />
        </div>
        <div>
          <span className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
            Step 1 of 2 — Document Screening
          </span>
          <h1 className="text-xl font-bold text-slate-900 mt-0.5">
            Capture Your Bangladesh NID Front Side
          </h1>
          <p className="text-sm text-slate-600 mt-1">
            We screen the card layout, Bangla/English NID fields, and designated left-side portrait locally before opening your camera.
          </p>
        </div>
      </div>

      {/* Supported card formats disclosure */}
      <div className="rounded-xl bg-slate-50 border border-slate-200 p-4 flex flex-col gap-2.5">
        <div className="flex items-center gap-2 text-xs font-semibold text-slate-800 uppercase tracking-wide">
          <FileText className="w-3.5 h-3.5 text-indigo-600" />
          <span>Supported Bangladesh NID Formats</span>
        </div>
        <div className="grid sm:grid-cols-2 gap-2.5">
          {SUPPORTED_FORMATS_INFO.map((fmt) => (
            <div
              key={fmt.code}
              className="rounded-lg bg-white border border-slate-200 p-3 text-xs text-slate-600"
            >
              <strong className="text-slate-900 block mb-0.5">{fmt.title}</strong>
              <span>{fmt.hint}</span>
            </div>
          ))}
        </div>
        <p className="text-[11px] text-slate-500">
          App screenshots, back sides, cropped portraits, and blurry images are automatically rejected before camera capture.
        </p>
      </div>

      {/* Upload / Preview Zone */}
      <div className="flex flex-col gap-3">
        <input
          ref={fileInputRef}
          type="file"
          accept="image/jpeg,image/png,image/webp,image/heic,image/heif,.heic,.heif"
          onChange={handleFileChange}
          className="hidden"
          id="nid-document-input"
        />

        {!previewUrl ? (
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            className="border-2 border-dashed border-slate-300 hover:border-indigo-400 rounded-2xl p-8 flex flex-col items-center justify-center gap-3 text-center transition-colors bg-slate-50/50"
          >
            <div className="w-12 h-12 rounded-full bg-indigo-50 text-indigo-600 flex items-center justify-center">
              <Upload className="w-6 h-6" />
            </div>
            <div>
              <p className="text-sm font-semibold text-slate-800">
                Upload or capture front of Bangladesh NID
              </p>
              <p className="text-xs text-slate-500 mt-1">
                JPEG, PNG, WebP, or iPhone HEIC · Flat surface · Clear readable text &amp; face portrait
              </p>
            </div>
          </button>
        ) : (
          <div className="rounded-2xl border border-slate-200 overflow-hidden bg-slate-900/5">
            {previewUnsupported ? (
              <div className="py-12 px-6 flex flex-col items-center justify-center text-center gap-2 bg-slate-50">
                <FileText className="w-8 h-8 text-indigo-600" />
                <p className="text-sm font-semibold text-slate-800">
                  HEIC Photo Ready for Server Screening
                </p>
                <p className="text-xs text-slate-500 max-w-sm">
                  This browser cannot preview HEIC images locally, so RentHub will decode and screen your photo securely on submission.
                </p>
              </div>
            ) : (
              <img
                src={previewUrl}
                alt="Selected NID capture preview"
                onError={() => setPreviewUnsupported(true)}
                className="w-full max-h-72 object-contain mx-auto"
              />
            )}
            <div className="px-4 py-2.5 bg-white border-t border-slate-100 flex items-center justify-between text-xs text-slate-600">
              <span className="truncate">{selectedFile?.name}</span>
              <button
                type="button"
                onClick={handleResetCapture}
                className="text-indigo-600 hover:text-indigo-700 font-semibold"
              >
                Choose another photo
              </button>
            </div>
          </div>
        )}
      </div>

      {screenResult && !screenResult.passed && (
        <div className="rounded-xl bg-amber-50 border border-amber-200 p-4 flex items-start gap-3">
          <ShieldAlert className="w-5 h-5 text-amber-600 mt-0.5 flex-shrink-0" />
          <div className="text-sm text-amber-900">
            <p className="font-semibold">Document Not Accepted — Camera Locked</p>
            <p className="text-xs text-amber-800 mt-1">{screenResult.message}</p>
            <button
              type="button"
              onClick={handleResetCapture}
              className="mt-2 text-xs font-semibold text-amber-900 underline"
            >
              Take or upload a new capture
            </button>
          </div>
        </div>
      )}

      {error && !screenResult && (
        <div className="rounded-xl bg-red-50 border border-red-200 p-4 flex items-start gap-2.5 text-sm text-red-700">
          <AlertCircle className="w-5 h-5 flex-shrink-0 mt-0.5" />
          <span>{error}</span>
        </div>
      )}

      <button
        type="button"
        onClick={handleUpload}
        disabled={uploading || !selectedFile}
        className="w-full py-3 px-5 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white font-semibold text-sm flex items-center justify-center gap-2 transition-colors"
      >
        {uploading ? (
          <>
            <Loader2 className="w-4 h-4 animate-spin" />
            <span>Screening Bangladesh NID locally...</span>
          </>
        ) : (
          <>
            <CheckCircle2 className="w-4 h-4" />
            <span>Screen NID &amp; Continue to Live Check</span>
          </>
        )}
      </button>
    </div>
  );
}
