"use client";

import { useState, useRef, useEffect } from "react";
import { useRouter } from "next/navigation";
import {
  FileText,
  Upload,
  CheckCircle2,
  AlertCircle,
  Loader2,
  CreditCard,
  RotateCw,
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

function isHeicFile(file: File): boolean {
  const mime = (file.type || "").toLowerCase();
  const name = (file.name || "").toLowerCase();
  return mime.includes("heic") || mime.includes("heif") || /\.(heic|heif)$/i.test(name);
}

/**
 * Downscale any browser-decodable Blob to max 1600px JPEG so uploads are ~200KB
 * and preview cleanly in every browser.
 */
async function compressBlobToJpeg(
  blob: Blob,
  originalName: string
): Promise<{ file: File; previewUrl: string }> {
  const objectUrl = URL.createObjectURL(blob);
  try {
    const img = await new Promise<HTMLImageElement>((resolve, reject) => {
      const el = new Image();
      el.onload = () => resolve(el);
      el.onerror = () => reject(new Error("Browser failed to decode image"));
      el.src = objectUrl;
    });

    const maxDim = 1600;
    const scale =
      Math.max(img.naturalWidth, img.naturalHeight) > maxDim
        ? maxDim / Math.max(img.naturalWidth, img.naturalHeight)
        : 1;
    const targetW = Math.max(1, Math.round(img.naturalWidth * scale));
    const targetH = Math.max(1, Math.round(img.naturalHeight * scale));

    const canvas = document.createElement("canvas");
    canvas.width = targetW;
    canvas.height = targetH;
    const ctx = canvas.getContext("2d");
    if (!ctx) {
      return {
        file: new File([blob], originalName.replace(/\.(heic|heif)$/i, ".jpg"), {
          type: blob.type || "image/jpeg",
        }),
        previewUrl: objectUrl,
      };
    }

    ctx.drawImage(img, 0, 0, targetW, targetH);
    const jpegBlob = await new Promise<Blob | null>((resolve) =>
      canvas.toBlob((b) => resolve(b), "image/jpeg", 0.88)
    );
    if (!jpegBlob) {
      return {
        file: new File([blob], originalName, { type: blob.type || "image/jpeg" }),
        previewUrl: objectUrl,
      };
    }

    URL.revokeObjectURL(objectUrl);
    const cleanName = originalName.replace(/\.[^.]+$/, "") + ".jpg";
    const jpegFile = new File([jpegBlob], cleanName, { type: "image/jpeg" });
    return {
      file: jpegFile,
      previewUrl: URL.createObjectURL(jpegBlob),
    };
  } catch (err) {
    URL.revokeObjectURL(objectUrl);
    throw err;
  }
}

/**
 * Rotate a browser-decodable File 90° clockwise on canvas.
 */
async function rotateFileClockwise90(
  file: File
): Promise<{ file: File; previewUrl: string }> {
  const objectUrl = URL.createObjectURL(file);
  try {
    const img = await new Promise<HTMLImageElement>((resolve, reject) => {
      const el = new Image();
      el.onload = () => resolve(el);
      el.onerror = () => reject(new Error("Rotate decode failed"));
      el.src = objectUrl;
    });

    const canvas = document.createElement("canvas");
    canvas.width = img.naturalHeight;
    canvas.height = img.naturalWidth;
    const ctx = canvas.getContext("2d");
    if (!ctx) {
      return { file, previewUrl: objectUrl };
    }

    ctx.translate(canvas.width / 2, canvas.height / 2);
    ctx.rotate(Math.PI / 2);
    ctx.drawImage(img, -img.naturalWidth / 2, -img.naturalHeight / 2);

    const rotatedBlob = await new Promise<Blob | null>((resolve) =>
      canvas.toBlob((b) => resolve(b), "image/jpeg", 0.9)
    );
    URL.revokeObjectURL(objectUrl);
    if (!rotatedBlob) {
      return { file, previewUrl: URL.createObjectURL(file) };
    }
    const cleanName = file.name.replace(/\.[^.]+$/, "") + ".jpg";
    return {
      file: new File([rotatedBlob], cleanName, { type: "image/jpeg" }),
      previewUrl: URL.createObjectURL(rotatedBlob),
    };
  } catch (err) {
    URL.revokeObjectURL(objectUrl);
    throw err;
  }
}

/**
 * Convert HEIC/HEIF to JPEG in-browser via heic2any for universal preview + fast upload.
 * Falls back to uploading the raw HEIC file (decoded by backend pillow-heif) if conversion fails.
 */
async function prepareImageForUpload(
  rawFile: File
): Promise<{ file: File; previewUrl: string | null; previewUnsupported: boolean }> {
  let workingBlob: Blob = rawFile;

  if (isHeicFile(rawFile)) {
    try {
      const mod = await import("heic2any");
      const heic2any = (mod.default ?? mod) as (opts: {
        blob: Blob;
        toType?: string;
        quality?: number;
      }) => Promise<Blob | Blob[]>;
      const converted = await heic2any({
        blob: rawFile,
        toType: "image/jpeg",
        quality: 0.88,
      });
      workingBlob = Array.isArray(converted) ? converted[0] : converted;
    } catch {
      const readerUrl = await new Promise<string | null>((resolve) => {
        const reader = new FileReader();
        reader.onload = () =>
          resolve(typeof reader.result === "string" ? reader.result : null);
        reader.onerror = () => resolve(null);
        reader.readAsDataURL(rawFile);
      });
      return {
        file: rawFile,
        previewUrl: readerUrl,
        previewUnsupported: readerUrl === null,
      };
    }
  }

  try {
    const { file, previewUrl } = await compressBlobToJpeg(workingBlob, rawFile.name);
    return { file, previewUrl, previewUnsupported: false };
  } catch {
    return {
      file: new File([workingBlob], rawFile.name.replace(/\.(heic|heif)$/i, ".jpg"), {
        type: workingBlob.type || "image/jpeg",
      }),
      previewUrl: URL.createObjectURL(workingBlob),
      previewUnsupported: false,
    };
  }
}

interface SideSlotProps {
  id: string;
  label: string;
  subtitle: string;
  file: File | null;
  displayName: string | null;
  previewUrl: string | null;
  previewUnsupported: boolean;
  preparing: boolean;
  onSelect: (file: File) => void;
  onRotate: () => void;
  onReset: () => void;
  onPreviewError: () => void;
  inputRef: React.RefObject<HTMLInputElement | null>;
}

function NIDSideCard({
  id,
  label,
  subtitle,
  file,
  displayName,
  previewUrl,
  previewUnsupported,
  preparing,
  onSelect,
  onRotate,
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

      {preparing ? (
        <div className="border-2 border-dashed border-indigo-300 rounded-2xl p-6 flex flex-col items-center justify-center gap-2.5 text-center bg-indigo-50/40 min-h-[190px]">
          <Loader2 className="w-7 h-7 animate-spin text-indigo-600" />
          <p className="text-xs font-semibold text-indigo-800">
            Converting &amp; preparing image preview...
          </p>
        </div>
      ) : !file || (!previewUrl && !previewUnsupported) ? (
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
          {previewUnsupported || !previewUrl ? (
            <div className="py-10 px-4 flex flex-col items-center justify-center text-center gap-2 bg-slate-50 min-h-[150px]">
              <FileText className="w-7 h-7 text-indigo-600" />
              <p className="text-xs font-semibold text-slate-800">
                HEIC Photo Ready for Upload
              </p>
              <p className="text-[11px] text-slate-500">
                Server will convert &amp; extract details automatically after saving.
              </p>
            </div>
          ) : (
            <img
              src={previewUrl}
              alt={label}
              onError={onPreviewError}
              className="w-full h-48 object-contain bg-slate-100 mx-auto"
            />
          )}
          <div className="px-3.5 py-2 bg-white border-t border-slate-100 flex items-center justify-between text-xs text-slate-600 gap-2">
            <span className="truncate">{displayName || file.name}</span>
            <div className="flex items-center gap-3 flex-shrink-0">
              {!previewUnsupported && previewUrl && (
                <button
                  type="button"
                  onClick={onRotate}
                  title="Rotate 90 degrees"
                  className="inline-flex items-center gap-1 text-slate-600 hover:text-indigo-600 font-semibold"
                >
                  <RotateCw className="w-3.5 h-3.5" />
                  <span>Rotate</span>
                </button>
              )}
              <button
                type="button"
                onClick={onReset}
                className="text-indigo-600 hover:text-indigo-700 font-semibold"
              >
                Change
              </button>
            </div>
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
  const [frontName, setFrontName] = useState<string | null>(null);
  const [frontPreview, setFrontPreview] = useState<string | null>(null);
  const [frontUnsupported, setFrontUnsupported] = useState(false);
  const [frontPreparing, setFrontPreparing] = useState(false);

  const [backFile, setBackFile] = useState<File | null>(null);
  const [backName, setBackName] = useState<string | null>(null);
  const [backPreview, setBackPreview] = useState<string | null>(null);
  const [backUnsupported, setBackUnsupported] = useState(false);
  const [backPreparing, setBackPreparing] = useState(false);

  const [uploadStatus, setUploadStatus] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    identityVerificationApi.warmup();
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
        if (!st.email_verified) {
          router.replace("/verify-identity/email");
        }
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [router]);

  const handleSelectSide = async (side: "front" | "back", rawFile: File) => {
    if (!isAcceptedImageFile(rawFile)) {
      setError("Please choose a JPEG, PNG, WebP, or HEIC photo of your Bangladesh NID.");
      return;
    }

    setError(null);
    if (side === "front") {
      setFrontPreparing(true);
      setFrontName(rawFile.name);
    } else {
      setBackPreparing(true);
      setBackName(rawFile.name);
    }

    try {
      const prepared = await prepareImageForUpload(rawFile);
      if (side === "front") {
        if (frontPreview?.startsWith("blob:")) URL.revokeObjectURL(frontPreview);
        setFrontFile(prepared.file);
        setFrontPreview(prepared.previewUrl);
        setFrontUnsupported(prepared.previewUnsupported);
      } else {
        if (backPreview?.startsWith("blob:")) URL.revokeObjectURL(backPreview);
        setBackFile(prepared.file);
        setBackPreview(prepared.previewUrl);
        setBackUnsupported(prepared.previewUnsupported);
      }
    } finally {
      if (side === "front") setFrontPreparing(false);
      else setBackPreparing(false);
    }
  };

  const handleRotateSide = async (side: "front" | "back") => {
    const targetFile = side === "front" ? frontFile : backFile;
    if (!targetFile) return;

    try {
      if (side === "front") setFrontPreparing(true);
      else setBackPreparing(true);

      const rotated = await rotateFileClockwise90(targetFile);
      if (side === "front") {
        if (frontPreview?.startsWith("blob:")) URL.revokeObjectURL(frontPreview);
        setFrontFile(rotated.file);
        setFrontPreview(rotated.previewUrl);
      } else {
        if (backPreview?.startsWith("blob:")) URL.revokeObjectURL(backPreview);
        setBackFile(rotated.file);
        setBackPreview(rotated.previewUrl);
      }
    } catch {
      setError("Could not rotate image locally; you can rotate after uploading.");
    } finally {
      if (side === "front") setFrontPreparing(false);
      else setBackPreparing(false);
    }
  };

  const handleUpload = async () => {
    if (!frontFile || !backFile) {
      setError("Please upload both the Front and Back photos of your Bangladesh NID card.");
      return;
    }

    setUploading(true);
    setUploadStatus("Uploading photos");
    setError(null);
    try {
      const result = await identityVerificationApi.uploadDocuments(frontFile, backFile);
      setUploadStatus("Photos saved. Reading your NID details…");
      if (typeof window !== "undefined") {
        if (result.draft_id) {
          sessionStorage.setItem("renthub_nid_draft_id", result.draft_id);
        }
        sessionStorage.setItem(
          "renthub_nid_extracted_info",
          JSON.stringify(result.extracted_info ?? {})
        );
      }
      const nextUrl = result.draft_id
        ? `/verify-identity/review-info?draft_id=${encodeURIComponent(result.draft_id)}`
        : "/verify-identity/review-info";
      router.push(nextUrl);
    } catch (err: unknown) {
      setUploadStatus(null);
      setError(
        extractVerificationError(
          err,
          "Could not save your NID images. Please upload clear front and back photos."
        )
      );
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-6 sm:p-8 flex flex-col gap-6 max-w-3xl mx-auto">
      <div className="flex items-start gap-3">
        <div className="w-11 h-11 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center flex-shrink-0">
          <CreditCard className="w-6 h-6" />
        </div>
        <div>
          <span className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
            Step 3 of 5 — NID Front &amp; Back Upload
          </span>
          <h1 className="text-xl font-bold text-slate-900 mt-0.5">
            Upload Front &amp; Back of Your Bangladesh NID
          </h1>
          <p className="text-sm text-slate-600 mt-1">
            Upload clear photos of both sides of your National ID Card. If a photo appears sideways, use the Rotate button, then continue to review your extracted details.
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        <NIDSideCard
          id="nid-front-input"
          label="NID Front Side"
          subtitle="Upload Front of NID Card"
          file={frontFile}
          displayName={frontName}
          previewUrl={frontPreview}
          previewUnsupported={frontUnsupported}
          preparing={frontPreparing}
          onSelect={(f) => handleSelectSide("front", f)}
          onRotate={() => handleRotateSide("front")}
          onReset={() => {
            if (frontPreview?.startsWith("blob:")) URL.revokeObjectURL(frontPreview);
            setFrontFile(null);
            setFrontName(null);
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
          displayName={backName}
          previewUrl={backPreview}
          previewUnsupported={backUnsupported}
          preparing={backPreparing}
          onSelect={(f) => handleSelectSide("back", f)}
          onRotate={() => handleRotateSide("back")}
          onReset={() => {
            if (backPreview?.startsWith("blob:")) URL.revokeObjectURL(backPreview);
            setBackFile(null);
            setBackName(null);
            setBackPreview(null);
            setBackUnsupported(false);
            if (backInputRef.current) backInputRef.current.value = "";
          }}
          onPreviewError={() => setBackUnsupported(true)}
          inputRef={backInputRef}
        />
      </div>

      {uploadStatus && (
        <div className="rounded-xl bg-indigo-50 border border-indigo-200 p-4 flex items-center gap-3 text-sm text-indigo-800 font-medium">
          <Loader2 className="w-5 h-5 animate-spin flex-shrink-0 text-indigo-600" />
          <span>{uploadStatus}</span>
        </div>
      )}

      {error && (
        <div className="rounded-xl bg-red-50 border border-red-200 p-4 flex items-start gap-2.5 text-sm text-red-700">
          <AlertCircle className="w-5 h-5 flex-shrink-0 mt-0.5" />
          <span>{error}</span>
        </div>
      )}

      <button
        type="button"
        onClick={handleUpload}
        disabled={uploading || frontPreparing || backPreparing || !frontFile || !backFile}
        className="w-full py-3 px-5 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white font-semibold text-sm flex items-center justify-center gap-2 transition-colors"
      >
        {uploading ? (
          <>
            <Loader2 className="w-4 h-4 animate-spin" />
            <span>Uploading photos...</span>
          </>
        ) : (
          <>
            <CheckCircle2 className="w-4 h-4" />
            <span>Save Photos &amp; Extract NID Details</span>
          </>
        )}
      </button>
    </div>
  );
}
