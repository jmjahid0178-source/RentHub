"use client";

import { useState, useEffect, useRef, Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  Camera,
  Loader2,
  AlertCircle,
  RefreshCw,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import {
  identityVerificationApi,
  extractVerificationError,
  ChallengeInfo,
} from "@/features/identity-verification/api/identityVerificationApi";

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
    canvas.toBlob((blob) => resolve(blob), "image/jpeg", 0.88);
  });
}

function SelfieContent() {
  const router = useRouter();
  const params = useSearchParams();
  const initialSessionId = params.get("session_id");

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);

  const [challenge, setChallenge] = useState<ChallengeInfo | null>(null);
  const [loadingChallenge, setLoadingChallenge] = useState(true);
  const [cameraReady, setCameraReady] = useState(false);
  const [capturing, setCapturing] = useState(false);
  const [captureProgress, setCaptureProgress] = useState<string>("");
  const [error, setError] = useState<string | null>(null);
  const [documentRequiredError, setDocumentRequiredError] = useState(false);

  const stopCamera = () => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
  };

  useEffect(() => {
    let active = true;

    async function init() {
      try {
        const ch = await identityVerificationApi.getChallenge(initialSessionId);
        if (!active) return;
        setChallenge(ch);
        setLoadingChallenge(false);

        const stream = await navigator.mediaDevices.getUserMedia({
          video: {
            facingMode: "user",
            width: { ideal: 640 },
            height: { ideal: 480 },
          },
          audio: false,
        });
        if (!active) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }
        streamRef.current = stream;
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          await videoRef.current.play();
        }
        setCameraReady(true);
      } catch (err: unknown) {
        if (!active) return;
        setLoadingChallenge(false);
        const resp = (err as { response?: { status?: number } })?.response;
        if (resp?.status === 400) {
          setDocumentRequiredError(true);
          setError(
            extractVerificationError(
              err,
              "Bangladesh NID document screening must pass before opening the camera."
            )
          );
        } else {
          setError(
            extractVerificationError(
              err,
              "Unable to start camera or verification challenge. Please allow camera access and try again."
            )
          );
        }
      }
    }

    init();

    return () => {
      active = false;
      stopCamera();
    };
  }, [initialSessionId]);

  const handleCaptureAndVerify = async () => {
    if (!challenge || !videoRef.current || !canvasRef.current || capturing) {
      return;
    }

    setCapturing(true);
    setError(null);

    try {
      const targetFrames = Math.min(Math.max(challenge.min_frames || 3, 8), challenge.max_frames || 10);
      const frames: Blob[] = [];

      for (let i = 0; i < targetFrames; i += 1) {
        if (i === 0) {
          setCaptureProgress(`Frame 1 of ${targetFrames}: Look straight at the camera...`);
        } else if (i >= targetFrames - 2) {
          setCaptureProgress(`Frame ${i + 1} of ${targetFrames}: Look straight back at the camera...`);
        } else {
          setCaptureProgress(
            `Frame ${i + 1} of ${targetFrames}: Perform now — ${challenge.instruction}`
          );
        }
        const blob = await captureCanvasBlob(videoRef.current, canvasRef.current);
        if (blob) {
          frames.push(blob);
        }
        if (i < targetFrames - 1) {
          await new Promise((r) => setTimeout(r, 420));
        }
      }

      if (frames.length < (challenge.min_frames || 3)) {
        setError("Could not capture enough clear camera frames. Please try again.");
        setCapturing(false);
        setCaptureProgress("");
        return;
      }

      stopCamera();
      setCaptureProgress("Evaluating liveness frames on RentHub server...");

      const selfieResult = await identityVerificationApi.uploadSelfieFrames(
        frames,
        challenge.session_id,
        challenge.challenge_type,
        challenge.challenge_nonce
      );

      if (!selfieResult.passed || selfieResult.status !== "SELFIE_ACCEPTED") {
        router.push("/verify-identity/result");
        return;
      }

      setCaptureProgress("Comparing facial embedding with NID portrait...");
      await identityVerificationApi.complete(challenge.session_id);
      router.push("/verify-identity/result");
    } catch (err: unknown) {
      setError(
        extractVerificationError(
          err,
          "Liveness submission failed. Please restart from NID screening."
        )
      );
      setCapturing(false);
      setCaptureProgress("");
    }
  };

  if (loadingChallenge) {
    return (
      <div className="bg-white rounded-2xl border border-slate-200 p-12 flex flex-col items-center justify-center gap-3">
        <Loader2 className="w-7 h-7 animate-spin text-indigo-600" />
        <p className="text-sm text-slate-600">Preparing secure liveness challenge...</p>
      </div>
    );
  }

  if (documentRequiredError) {
    return (
      <div className="bg-white rounded-2xl border border-slate-200 p-8 flex flex-col items-center text-center gap-4">
        <AlertCircle className="w-10 h-10 text-amber-500" />
        <div>
          <h1 className="text-lg font-bold text-slate-900">NID Screening Required First</h1>
          <p className="text-sm text-slate-600 mt-1">{error}</p>
        </div>
        <button
          type="button"
          onClick={() => router.push("/verify-identity/document")}
          className="px-5 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold"
        >
          Go to NID Capture
        </button>
      </div>
    );
  }

  return (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-6 sm:p-8 flex flex-col gap-5">
      <div className="flex items-start gap-3">
        <div className="w-11 h-11 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center flex-shrink-0">
          <Camera className="w-6 h-6" />
        </div>
        <div>
          <span className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
            Step 2 of 2 — Server-Evaluated Live Check
          </span>
          <h1 className="text-xl font-bold text-slate-900 mt-0.5">
            Live Selfie &amp; Movement Challenge
          </h1>
          <p className="text-sm text-slate-600 mt-1">
            Look clearly into the camera and perform the movement prompt while RentHub captures multiple frames for server evaluation.
          </p>
        </div>
      </div>

      {challenge && (
        <div className="rounded-xl bg-indigo-50 border border-indigo-200 px-4 py-3.5 flex items-center gap-3">
          <Sparkles className="w-5 h-5 text-indigo-600 flex-shrink-0" />
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-indigo-700">
              Challenge: {challenge.challenge_type.replace("_", " ")}
            </p>
            <p className="text-sm font-medium text-indigo-950 mt-0.5">{challenge.instruction}</p>
          </div>
        </div>
      )}

      <div className="relative rounded-2xl overflow-hidden bg-slate-900 aspect-[4/3] flex items-center justify-center">
        <video
          ref={videoRef}
          autoPlay
          playsInline
          muted
          className="w-full h-full object-cover scale-x-[-1]"
        />
        <canvas ref={canvasRef} className="hidden" />
        {!cameraReady && !error && (
          <div className="absolute inset-0 flex flex-col items-center justify-center text-white/80 gap-2 bg-slate-900/70">
            <Loader2 className="w-6 h-6 animate-spin" />
            <span className="text-xs">Starting camera...</span>
          </div>
        )}
      </div>

      {captureProgress && (
        <div className="rounded-xl bg-slate-50 border border-slate-200 px-4 py-3 text-sm text-slate-700 flex items-center gap-2.5">
          <Loader2 className="w-4 h-4 animate-spin text-indigo-600 flex-shrink-0" />
          <span>{captureProgress}</span>
        </div>
      )}

      {error && (
        <div className="rounded-xl bg-red-50 border border-red-200 p-4 flex items-start justify-between gap-3 text-sm text-red-700">
          <div className="flex items-start gap-2.5">
            <AlertCircle className="w-5 h-5 flex-shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
          <button
            type="button"
            onClick={() => router.push("/verify-identity/document")}
            className="text-xs font-semibold underline flex-shrink-0 flex items-center gap-1"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            <span>Restart</span>
          </button>
        </div>
      )}

      <button
        type="button"
        onClick={handleCaptureAndVerify}
        disabled={!cameraReady || capturing || !challenge}
        className="w-full py-3 px-5 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white font-semibold text-sm flex items-center justify-center gap-2 transition-colors"
      >
        {capturing ? (
          <>
            <Loader2 className="w-4 h-4 animate-spin" />
            <span>Verifying frames...</span>
          </>
        ) : (
          <>
            <ShieldCheck className="w-4 h-4" />
            <span>Capture Live Frames &amp; Verify</span>
          </>
        )}
      </button>
    </div>
  );
}

export default function VerifyIdentitySelfiePage() {
  return (
    <Suspense
      fallback={
        <div className="flex items-center justify-center py-20">
          <Loader2 className="w-6 h-6 animate-spin text-indigo-600" />
        </div>
      }
    >
      <SelfieContent />
    </Suspense>
  );
}
