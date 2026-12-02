"use client";

import { useState, useEffect, useRef } from "react";
import { useRouter } from "next/navigation";
import {
  Camera,
  Loader2,
  AlertCircle,
  RefreshCw,
  ShieldCheck,
  Video,
  CheckCircle2,
} from "lucide-react";
import {
  identityVerificationApi,
  extractVerificationError,
} from "@/features/identity-verification/api/identityVerificationApi";

const GUIDED_STEPS = [
  { label: "Look Straight", instruction: "Look straight into the camera" },
  { label: "Turn Right", instruction: "Turn your head slightly to the RIGHT" },
  { label: "Turn Left", instruction: "Turn your head slightly to the LEFT" },
  { label: "Blink Eyes", instruction: "Blink your eyes once or twice" },
  { label: "Smile", instruction: "Give a clear smile looking straight ahead" },
];

interface CapturedShot {
  label: string;
  blob: Blob;
  previewUrl: string;
}

function captureCanvasBlob(
  video: HTMLVideoElement,
  canvas: HTMLCanvasElement
): Promise<Blob | null> {
  return new Promise((resolve) => {
    const rawW = video.videoWidth || 640;
    const rawH = video.videoHeight || 480;
    const scale = rawW > 640 ? 640 / rawW : 1;
    const width = Math.max(320, Math.round(rawW * scale));
    const height = Math.max(240, Math.round(rawH * scale));
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext("2d");
    if (!ctx) {
      resolve(null);
      return;
    }
    ctx.drawImage(video, 0, 0, width, height);
    canvas.toBlob((blob) => resolve(blob), "image/jpeg", 0.86);
  });
}

export default function VerifyIdentitySelfiePage() {
  const router = useRouter();
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);

  const [checkingPrereq, setCheckingPrereq] = useState(true);
  const [cameraReady, setCameraReady] = useState(false);
  const [recording, setRecording] = useState(false);
  const [activeStepIdx, setActiveStepIdx] = useState<number>(-1);
  const [shots, setShots] = useState<CapturedShot[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const stopCamera = () => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
    setCameraReady(false);
  };

  const startCamera = async () => {
    setError(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: {
          facingMode: "user",
          width: { ideal: 640 },
          height: { ideal: 480 },
        },
        audio: false,
      });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      }
      setCameraReady(true);
    } catch {
      setError(
        "Unable to access your camera. Please allow camera permission in your browser settings and try again."
      );
    }
  };

  useEffect(() => {
    let active = true;

    async function init() {
      try {
        const st = await identityVerificationApi.getStatus();
        if (!active) return;

        if (st.status === "VERIFIED" || st.status === "MANUAL_REVIEW") {
          router.replace("/verify-identity/result");
          return;
        }
        if (!st.has_nid_front || !st.has_nid_back) {
          router.replace("/verify-identity/document");
          return;
        }
        if (!st.extracted_info?.user_confirmed) {
          router.replace("/verify-identity/review-info");
          return;
        }

        setCheckingPrereq(false);
        await startCamera();
      } catch {
        if (!active) return;
        setCheckingPrereq(false);
        await startCamera();
      }
    }

    init();
    return () => {
      active = false;
      stopCamera();
    };
  }, [router]);

  const handleStartGuidedCapture = async () => {
    if (!videoRef.current || !canvasRef.current || recording) return;

    setError(null);
    setShots([]);
    setRecording(true);

    const captured: CapturedShot[] = [];
    try {
      for (let i = 0; i < GUIDED_STEPS.length; i += 1) {
        setActiveStepIdx(i);
        // Pause briefly (~600ms) on each prompt so user can perform the cue before capture
        await new Promise((r) => setTimeout(r, 620));
        if (!videoRef.current || !canvasRef.current) break;
        const blob = await captureCanvasBlob(videoRef.current, canvasRef.current);
        if (blob) {
          captured.push({
            label: GUIDED_STEPS[i].label,
            blob,
            previewUrl: URL.createObjectURL(blob),
          });
        }
      }

      if (captured.length < 3) {
        setError("Could not capture enough frames. Please try recording again.");
      } else {
        setShots(captured);
        stopCamera();
      }
    } finally {
      setRecording(false);
      setActiveStepIdx(-1);
    }
  };

  const handleRetake = async () => {
    shots.forEach((s) => URL.revokeObjectURL(s.previewUrl));
    setShots([]);
    setError(null);
    await startCamera();
  };

  const handleSubmitForReview = async () => {
    if (shots.length < 2 || submitting) return;
    setSubmitting(true);
    setError(null);

    try {
      await identityVerificationApi.uploadFaceSequence(
        shots.map((s) => s.blob),
        shots.map((s) => s.label)
      );
      router.push("/verify-identity/result");
    } catch (err: unknown) {
      setError(
        extractVerificationError(
          err,
          "Failed to submit your face captures. Please try again."
        )
      );
      setSubmitting(false);
    }
  };

  if (checkingPrereq) {
    return (
      <div className="bg-white rounded-2xl border border-slate-200 p-12 flex flex-col items-center justify-center gap-3">
        <Loader2 className="w-7 h-7 animate-spin text-indigo-600" />
        <p className="text-sm text-slate-600">Checking NID submission status...</p>
      </div>
    );
  }

  const currentPrompt =
    activeStepIdx >= 0 && activeStepIdx < GUIDED_STEPS.length
      ? GUIDED_STEPS[activeStepIdx]
      : null;

  return (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-6 sm:p-8 flex flex-col gap-5">
      <div className="flex items-start gap-3">
        <div className="w-11 h-11 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center flex-shrink-0">
          <Camera className="w-6 h-6" />
        </div>
        <div>
          <span className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
            Step 4 of 4 — Guided Face Video Capture
          </span>
          <h1 className="text-xl font-bold text-slate-900 mt-0.5">
            Record 3-Second Guided Face Check
          </h1>
          <p className="text-sm text-slate-600 mt-1">
            Follow each short prompt (look straight, turn right, turn left, blink, and smile). We will capture each pose for manual verification by our admin team.
          </p>
        </div>
      </div>

      {/* Prompt checklist pills */}
      <div className="flex flex-wrap gap-2">
        {GUIDED_STEPS.map((step, idx) => {
          const isCurrent = activeStepIdx === idx;
          const isDone = (recording && activeStepIdx > idx) || shots.length > idx;
          return (
            <span
              key={step.label}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-semibold border transition-colors ${
                isCurrent
                  ? "bg-indigo-600 text-white border-indigo-600 animate-pulse"
                  : isDone
                  ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                  : "bg-slate-50 text-slate-600 border-slate-200"
              }`}
            >
              {isDone && !isCurrent && <CheckCircle2 className="w-3.5 h-3.5" />}
              <span>
                {idx + 1}. {step.label}
              </span>
            </span>
          );
        })}
      </div>

      {shots.length === 0 ? (
        <>
          <div className="relative rounded-2xl overflow-hidden bg-slate-900 aspect-[4/3] flex items-center justify-center">
            <video
              ref={videoRef}
              autoPlay
              playsInline
              muted
              className="w-full h-full object-cover scale-x-[-1]"
            />
            <canvas ref={canvasRef} className="hidden" />

            {recording && currentPrompt && (
              <div className="absolute top-3 left-3 right-3 flex items-center justify-between gap-2 bg-slate-950/80 text-white px-4 py-2.5 rounded-xl backdrop-blur">
                <span className="inline-flex items-center gap-1.5 text-xs font-bold text-red-400">
                  <span className="w-2.5 h-2.5 rounded-full bg-red-500 animate-ping" />
                  REC
                </span>
                <span className="text-sm font-semibold text-center flex-1">
                  {currentPrompt.instruction}
                </span>
                <span className="text-xs text-slate-300 font-mono">
                  {activeStepIdx + 1}/{GUIDED_STEPS.length}
                </span>
              </div>
            )}

            {!cameraReady && !error && (
              <div className="absolute inset-0 flex flex-col items-center justify-center text-white/80 gap-2 bg-slate-900/70">
                <Loader2 className="w-6 h-6 animate-spin" />
                <span className="text-xs">Starting camera...</span>
              </div>
            )}
          </div>

          {error && (
            <div className="rounded-xl bg-red-50 border border-red-200 p-4 flex items-start gap-2.5 text-sm text-red-700">
              <AlertCircle className="w-5 h-5 flex-shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          <button
            type="button"
            onClick={handleStartGuidedCapture}
            disabled={!cameraReady || recording}
            className="w-full py-3.5 px-5 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white font-semibold text-sm flex items-center justify-center gap-2 transition-colors"
          >
            {recording ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                <span>Recording guided poses ({activeStepIdx + 1}/{GUIDED_STEPS.length})...</span>
              </>
            ) : (
              <>
                <Video className="w-4 h-4" />
                <span>Start 3-Second Guided Capture</span>
              </>
            )}
          </button>
        </>
      ) : (
        <>
          <div className="rounded-xl bg-emerald-50 border border-emerald-200 px-4 py-3 text-xs text-emerald-900">
            <strong>All {shots.length} expression photos captured.</strong> Check that your face is clear and well-lit before submitting to our admin team.
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
            {shots.map((shot) => (
              <div
                key={shot.label}
                className="rounded-xl border border-slate-200 overflow-hidden bg-slate-50 flex flex-col"
              >
                <img
                  src={shot.previewUrl}
                  alt={shot.label}
                  className="w-full aspect-square object-cover scale-x-[-1]"
                />
                <span className="text-[11px] font-semibold text-slate-700 px-2 py-1.5 text-center truncate bg-white border-t border-slate-100">
                  {shot.label}
                </span>
              </div>
            ))}
          </div>

          {error && (
            <div className="rounded-xl bg-red-50 border border-red-200 p-4 flex items-start gap-2.5 text-sm text-red-700">
              <AlertCircle className="w-5 h-5 flex-shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={handleRetake}
              disabled={submitting}
              className="px-4 py-3 rounded-xl border border-slate-200 hover:bg-slate-50 text-slate-700 text-sm font-semibold inline-flex items-center gap-1.5"
            >
              <RefreshCw className="w-4 h-4" />
              <span>Retake</span>
            </button>

            <button
              type="button"
              onClick={handleSubmitForReview}
              disabled={submitting}
              className="flex-1 py-3 px-5 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white font-semibold text-sm flex items-center justify-center gap-2 transition-colors"
            >
              {submitting ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  <span>Submitting to admin review...</span>
                </>
              ) : (
                <>
                  <ShieldCheck className="w-4 h-4" />
                  <span>Submit for Verification Review</span>
                </>
              )}
            </button>
          </div>
        </>
      )}
    </div>
  );
}
