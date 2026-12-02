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
} from "lucide-react";
import {
  identityVerificationApi,
  extractVerificationError,
} from "@/features/identity-verification/api/identityVerificationApi";

function isAcceptedImageFile(file: File): boolean {
  const mime = (file.type || "").toLowerCase();
  const nameLower = (file.name || "").toLowerCase();
  const allowedMimes = [
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/webp",
    "image/heic",
    "image/heif",
    "image/heic-sequence",
    "image/heif-sequence",
  ];
  const isAllowedExt = /\.(jpg|jpeg|png|webp|heic|heif)$/i.test(nameLower);
  return allowedMimes.includes(mime) || isAllowedExt;
}

interface SideSlotProps {
  id: string;
  label: string;
  subtitle: string;
  file: File | null;
  previewUrl: string | null;
  previewUnsupported: boolean;
  onSelect: (file: File) => void;
  onReset: () => void;
  onPreviewError: () => void;
  inputRef: React.RefObject<HTMLInputElement | null>;
}

function NIDSideCard({
  id,
  label,
  subtitle,
  file,
  previewUrl,
  previewUnsupported,
  onSelect,
  onReset,
  onPreviewError,
  inputRef,
}: SideSlotProps) {
  return (
    <div className="flex flex-col gap-2">
      <label className="text-xs font-semibold uppercase tracking-wide text-slate-700">
        {label} <span className="text-red-500">*</span>
      </label>
      <input
        ref={inputRef}
        id={id}
        type="file"
        accept="image/jpeg,image/png,image/webp,image/heic,image/heif,.heic,.heif"
        onChange={(e) => {
          const picked = e.target.files?.[0];
          if (picked) onSelect(picked);
        }}
        className="hidden"
      />

      {!file || !previewUrl ? (
        <button
          type="button"
          onClick={() => inputRef.current?.click()}
          className="border-2 border-dashed border-slate-300 hover:border-indigo-400 rounded-2xl p-6 flex flex-col items-center justify-center gap-2.5 text-center transition-colors bg-slate-50/60 min-h-[190px]"
        >
          <div className="w-11 h-11 rounded-full bg-indigo-50 text-indigo-600 flex items-center justify-center">
            <Upload className="w-5 h-5" />
          </div>
          <div>
            <p className="text-sm font-semibold text-slate-800">{subtitle}</p>
            <p className="text-[11px] text-slate-500 mt-1">
              JPEG, PNG, WebP, or iPhone HEIC (max 10MB)
            </p>
          </div>
        </button>
      ) : (
        <div className="rounded-2xl border border-slate-200 overflow-hidden bg-slate-900/5">
          {previewUnsupported ? (
            <div className="py-10 px-4 flex flex-col items-center justify-center text-center gap-2 bg-slate-50 min-h-[150px]">
              <FileText className="w-7 h-7 text-indigo-600" />
              <p className="text-xs font-semibold text-slate-800">
                HEIC Photo Ready for Upload
              </p>
              <p className="text-[11px] text-slate-500">
                Server will convert &amp; extract details on submission.
              </p>
            </div>
          ) : (
            <img
              src={previewUrl}
              alt={label}
              onError={onPreviewError}
              className="w-full h-44 object-contain bg-slate-100 mx-auto"
            />
          )}
          <div className="px-3.5 py-2 bg-white border-t border-slate-100 flex items-center justify-between text-xs text-slate-600 gap-2">
            <span className="truncate">{file.name}</span>
            <button
              type="button"
              onClick={onReset}
              className="text-indigo-600 hover:text-indigo-700 font-semibold flex-shrink-0"
            >
              Change
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

export default function VerifyIdentityDocumentPage() {
  const router = useRouter();
  const frontInputRef = useRef<HTMLInputElement | null>(null);
  const backInputRef = useRef<HTMLInputElement | null>(null);

  const [frontFile, setFrontFile] = useState<File | null>(null);
  const [frontPreview, setFrontPreview] = useState<string | null>(null);
  const [frontUnsupported, setFrontUnsupported] = useState(false);

  const [backFile, setBackFile] = useState<File | null>(null);
  const [backPreview, setBackPreview] = useState<string | null>(null);
  const [backUnsupported, setBackUnsupported] = useState(false);

  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSelectSide = (side: "front" | "back", file: File) => {
    if (!isAcceptedImageFile(file)) {
      setError("Please choose a JPEG, PNG, WebP, or HEIC photo of your Bangladesh NID.");
      return;
    }
    setError(null);
    const reader = new FileReader();
    reader.onload = () => {
      const url = typeof reader.result === "string" ? reader.result : null;
      if (side === "front") {
        setFrontFile(file);
        setFrontPreview(url);
        setFrontUnsupported(false);
      } else {
        setBackFile(file);
        setBackPreview(url);
        setBackUnsupported(false);
      }
    };
    reader.readAsDataURL(file);
  };

  const handleUpload = async () => {
    if (!frontFile || !backFile) {
      setError("Please upload both the Front and Back photos of your Bangladesh NID card.");
      return;
    }

    setUploading(true);
    setError(null);
    try {
      const result = await identityVerificationApi.uploadDocuments(frontFile, backFile);
      if (typeof window !== "undefined") {
        sessionStorage.setItem(
          "renthub_nid_extracted_info",
          JSON.stringify(result.extracted_info ?? {})
        );
      }
      router.push("/verify-identity/review-info");
    } catch (err: unknown) {
      setError(
        extractVerificationError(
          err,
          "Could not process your NID images. Please upload clear front and back photos."
        )
      );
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
            Step 2 of 4 — NID Front &amp; Back Upload
          </span>
          <h1 className="text-xl font-bold text-slate-900 mt-0.5">
            Upload Front &amp; Back of Your Bangladesh NID
          </h1>
          <p className="text-sm text-slate-600 mt-1">
            Upload clear photos of both sides of your National ID Card. We will automatically extract your card details so you can recheck them in the next step.
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        <NIDSideCard
          id="nid-front-input"
          label="NID Front Side"
          subtitle="Upload Front of NID Card"
          file={frontFile}
          previewUrl={frontPreview}
          previewUnsupported={frontUnsupported}
          onSelect={(f) => handleSelectSide("front", f)}
          onReset={() => {
            setFrontFile(null);
            setFrontPreview(null);
            setFrontUnsupported(false);
            if (frontInputRef.current) frontInputRef.current.value = "";
          }}
          onPreviewError={() => setFrontUnsupported(true)}
          inputRef={frontInputRef}
        />

        <NIDSideCard
          id="nid-back-input"
          label="NID Back Side"
          subtitle="Upload Back of NID Card"
          file={backFile}
          previewUrl={backPreview}
          previewUnsupported={backUnsupported}
          onSelect={(f) => handleSelectSide("back", f)}
          onReset={() => {
            setBackFile(null);
            setBackPreview(null);
            setBackUnsupported(false);
            if (backInputRef.current) backInputRef.current.value = "";
          }}
          onPreviewError={() => setBackUnsupported(true)}
          inputRef={backInputRef}
        />
      </div>

      {error && (
        <div className="rounded-xl bg-red-50 border border-red-200 p-4 flex items-start gap-2.5 text-sm text-red-700">
          <AlertCircle className="w-5 h-5 flex-shrink-0 mt-0.5" />
          <span>{error}</span>
        </div>
      )}

      <button
        type="button"
        onClick={handleUpload}
        disabled={uploading || !frontFile || !backFile}
        className="w-full py-3 px-5 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white font-semibold text-sm flex items-center justify-center gap-2 transition-colors"
      >
        {uploading ? (
          <>
            <Loader2 className="w-4 h-4 animate-spin" />
            <span>Extracting NID info &amp; saving photos...</span>
          </>
        ) : (
          <>
            <CheckCircle2 className="w-4 h-4" />
            <span>Extract NID Details &amp; Recheck</span>
          </>
        )}
      </button>
    </div>
  );
}
