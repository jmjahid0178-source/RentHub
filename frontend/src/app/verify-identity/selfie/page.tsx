"use client";

import { useState, useEffect, useRef, useCallback } from "react";
import { useRouter } from "next/navigation";
import {
  Camera,
  Loader2,
  AlertCircle,
  RefreshCw,
  ShieldCheck,
  Video,
  Square,
} from "lucide-react";
import {
  identityVerificationApi,
  extractVerificationError,
  SelfieChallenge,
} from "@/features/identity-verification/api/identityVerificationApi";
import {
  useCamera,
  RecordedVideoClip,
} from "@/features/identity-verification/hooks/useCamera";
import { useFaceLandmarks } from "@/features/identity-verification/hooks/useFaceLandmarks";

export default function VerifyIdentitySelfiePage() {
  const router = useRouter();
  const {
    videoRef,
    isReady: cameraReady,
    isRecording,
    error: cameraError,
    setError: setCameraError,
    startCamera,
    stopCamera,
    startRecording,
    stopRecording,
  } = useCamera({ facingMode: "user" });

  const [checkingPrereq, setCheckingPrereq] = useState(true);
  const [challenge, setChallenge] = useState<SelfieChallenge | null>(null);
  const [activeStepIdx, setActiveStepIdx] = useState<number>(-1);
  const [recordedClip, setRecordedClip] = useState<RecordedVideoClip | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const abortFlowRef = useRef(false);

  const steps = challenge?.steps ?? [];
  const currentStep =
    activeStepIdx >= 0 && activeStepIdx < steps.length
      ? steps[activeStepIdx]
      : steps[0] ?? { code: "LOOK_STRAIGHT", instruction: "Look straight at the camera.", min_duration_ms: 1800 };

  const { guidance, startGuidance, stopGuidance } = useFaceLandmarks(
    videoRef,
    isRecording ? currentStep.code : cameraReady ? "LOOK_STRAIGHT" : null
  );

  const loadFreshChallenge = useCallback(async () => {
    const ch = await identityVerificationApi.getSelfieChallenge();
    setChallenge(ch);
    return ch;
  }, []);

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
        if (!st.consent_given) {
          router.replace("/verify-identity/consent");
          return;
        }
        if (!st.email_verified) {
          router.replace("/verify-identity/email");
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

        await loadFreshChallenge();
        if (!active) return;
        setCheckingPrereq(false);
        const started = await startCamera();
        if (active && started) {
          startGuidance();
        }
      } catch (err) {
        if (!active) return;
        setCheckingPrereq(false);
        setSubmitError(
          extractVerificationError(err, "Unable to initialize selfie challenge. Please try again.")
        );
      }
    }

    init();
    return () => {
      active = false;
      abortFlowRef.current = true;
      stopGuidance();
      stopCamera();
    };
  }, [router, loadFreshChallenge, startCamera, stopCamera, startGuidance, stopGuidance]);

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  const handleStartGuidedVideo = async () => {
    if (!cameraReady || isRecording) return;

    setSubmitError(null);
    setCameraError(null);
    abortFlowRef.current = false;

    // Ensure challenge has not expired before starting recording
    let activeChallenge = challenge;
    if (
      !activeChallenge ||
      new Date(activeChallenge.expires_at).getTime() - Date.now() < 20_000
    ) {
      try {
        activeChallenge = await loadFreshChallenge();
      } catch (err) {
        setSubmitError(extractVerificationError(err, "Could not obtain verification challenge."));
        return;
      }
    }

    const challengeSteps = activeChallenge.steps;
    const ok = startRecording();
    if (!ok) return;

    try {
      for (let idx = 0; idx < challengeSteps.length; idx += 1) {
        if (abortFlowRef.current) break;
        setActiveStepIdx(idx);
        const waitMs = Math.max(1800, challengeSteps[idx]?.min_duration_ms || 3500);
        await new Promise((resolve) => setTimeout(resolve, waitMs));
      }

      if (abortFlowRef.current) return;

      const clip = await stopRecording();
      setActiveStepIdx(-1);

      if (!clip || clip.blob.size < 1024) {
        setSubmitError("Video recording was too short or empty. Please try recording again.");
        return;
      }

      if (previewUrl) URL.revokeObjectURL(previewUrl);
      const url = URL.createObjectURL(clip.blob);
      setRecordedClip(clip);
      setPreviewUrl(url);
      stopGuidance();
      stopCamera();
    } catch {
      setActiveStepIdx(-1);
      await stopRecording();
      setSubmitError("Recording interrupted. Please try again.");
    }
  };

  const handleStopEarly = async () => {
    if (!isRecording) return;
    abortFlowRef.current = true;
    setActiveStepIdx(-1);
    const clip = await stopRecording();
    if (!clip || clip.blob.size < 1024) {
      setSubmitError("Video recording was too short. Please complete the prompts and try again.");
      return;
    }
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setRecordedClip(clip);
    setPreviewUrl(URL.createObjectURL(clip.blob));
    stopGuidance();
    stopCamera();
  };

  const handleRetake = async () => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setPreviewUrl(null);
    setRecordedClip(null);
    setSubmitError(null);
    setCameraError(null);
    setActiveStepIdx(-1);
    try {
      await loadFreshChallenge();
    } catch {
      // keep error check for submit/record
    }
    const ok = await startCamera();
    if (ok) startGuidance();
  };

  const handleSubmitVideo = async () => {
    if (!recordedClip || !challenge?.nonce || submitting) return;
    setSubmitting(true);
    setSubmitError(null);

    try {
      await identityVerificationApi.uploadSelfieVideo(recordedClip.blob, challenge.nonce);
      router.push("/verify-identity/result");
    } catch (err: unknown) {
      const msg = extractVerificationError(
        err,
        "Could not verify your selfie video. Please retake and follow each instruction clearly."
      );
      setSubmitError(msg);
      setSubmitting(false);
    }
  };

  if (checkingPrereq) {
    return (
      <div className="bg-white rounded-2xl border border-slate-200 p-12 flex flex-col items-center justify-center gap-3 max-w-3xl mx-auto">
        <Loader2 className="w-7 h-7 animate-spin text-indigo-600" />
        <p className="text-sm text-slate-600">Preparing live video verification…</p>
      </div>
    );
  }

  const combinedError = submitError || cameraError;

  return (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-6 sm:p-8 flex flex-col gap-5 max-w-3xl mx-auto">
      <div className="flex items-start gap-3">
        <div className="w-11 h-11 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center flex-shrink-0">
          <Camera className="w-6 h-6" />
        </div>
        <div>
          <span className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
            Step 5 of 5 — Live Selfie Video Verification
          </span>
          <h1 className="text-xl font-bold text-slate-900 mt-0.5">
            Record a Short Live Video
          </h1>
          <p className="text-sm text-slate-600 mt-1">
            Look straight at the camera to begin, then follow one prompt at a time in one continuous clip (no audio recorded).
          </p>
        </div>
      </div>

      {!previewUrl ? (
        <>
          {/* Single active instruction banner above/over camera */}
          <div className="rounded-xl bg-indigo-50 border border-indigo-200 px-4 py-3 flex items-center justify-between gap-3">
            <div>
              <span className="text-[11px] font-semibold uppercase tracking-wider text-indigo-600 block">
                {isRecording && activeStepIdx >= 0
                  ? `Prompt ${activeStepIdx + 1} of ${steps.length}`
                  : "Before you start"}
              </span>
              <p className="text-sm font-bold text-indigo-950">
                {isRecording && activeStepIdx >= 0
                  ? currentStep.instruction
                  : "Look straight at the camera."}
              </p>
            </div>
            {cameraReady && guidance.hint && (
              <span
                className={`text-xs font-semibold px-2.5 py-1 rounded-full border flex-shrink-0 ${
                  guidance.faceDetected
                    ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                    : "bg-amber-50 text-amber-800 border-amber-200"
                }`}
              >
                {guidance.hint}
              </span>
            )}
          </div>

          <div className="relative rounded-2xl overflow-hidden bg-slate-900 aspect-[4/3] flex items-center justify-center">
            <video
              ref={videoRef}
              autoPlay
              playsInline
              muted
              className="w-full h-full object-cover scale-x-[-1]"
            />

            {/* Subtle face guide oval */}
            {cameraReady && (
              <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
                <div
                  className={`w-48 h-64 sm:w-56 sm:h-72 rounded-full border-2 border-dashed transition-colors ${
                    guidance.faceDetected ? "border-emerald-400/80" : "border-white/50"
                  }`}
                />
              </div>
            )}

            {isRecording && (
              <div className="absolute top-3 left-3 right-3 flex items-center justify-between gap-2 bg-slate-950/85 text-white px-4 py-2.5 rounded-xl backdrop-blur">
                <span className="inline-flex items-center gap-1.5 text-xs font-bold text-red-400">
                  <span className="w-2.5 h-2.5 rounded-full bg-red-500 animate-ping" />
                  REC
                </span>
                <span className="text-sm font-semibold text-center flex-1">
                  {currentStep.instruction}
                </span>
                <span className="text-xs text-slate-300 font-mono">
                  {Math.max(1, activeStepIdx + 1)}/{Math.max(1, steps.length)}
                </span>
              </div>
            )}

            {!cameraReady && !combinedError && (
              <div className="absolute inset-0 flex flex-col items-center justify-center text-white/80 gap-2 bg-slate-900/75">
                <Loader2 className="w-6 h-6 animate-spin" />
                <span className="text-xs">Starting front camera…</span>
              </div>
            )}
          </div>

          {combinedError && (
            <div className="rounded-xl bg-red-50 border border-red-200 p-4 flex items-start gap-2.5 text-sm text-red-700">
              <AlertCircle className="w-5 h-5 flex-shrink-0 mt-0.5" />
              <span>{combinedError}</span>
            </div>
          )}

          <div className="flex flex-wrap items-center gap-3">
            {!isRecording ? (
              <button
                type="button"
                onClick={handleStartGuidedVideo}
                disabled={!cameraReady || !challenge}
                className="w-full py-3.5 px-5 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white font-semibold text-sm flex items-center justify-center gap-2 transition-colors"
              >
                <Video className="w-4 h-4" />
                <span>Start Live Video Verification</span>
              </button>
            ) : (
              <button
                type="button"
                onClick={handleStopEarly}
                disabled={activeStepIdx < steps.length - 1}
                className="w-full py-3.5 px-5 rounded-xl bg-slate-800 hover:bg-slate-900 disabled:opacity-60 text-white font-semibold text-sm flex items-center justify-center gap-2 transition-colors"
              >
                <Square className="w-4 h-4" />
                <span>
                  {activeStepIdx < steps.length - 1
                    ? `Follow prompt (${activeStepIdx + 1}/${steps.length})…`
                    : "Finish & Preview Recording"}
                </span>
              </button>
            )}
          </div>
        </>
      ) : (
        <>
          <div className="rounded-xl bg-emerald-50 border border-emerald-200 px-4 py-3 text-xs text-emerald-900">
            <strong>Video recorded.</strong> Preview your clip below to make sure your face, blink, and head turn are clear, or retake before submitting.
          </div>

          <div className="rounded-2xl overflow-hidden bg-slate-950 aspect-[4/3] flex items-center justify-center border border-slate-200">
            <video
              src={previewUrl}
              controls
              playsInline
              autoPlay
              loop
              muted
              className="w-full h-full object-contain scale-x-[-1]"
            />
          </div>

          {combinedError && (
            <div className="rounded-xl bg-red-50 border border-red-200 p-4 flex items-start gap-2.5 text-sm text-red-700">
              <AlertCircle className="w-5 h-5 flex-shrink-0 mt-0.5" />
              <span>{combinedError}</span>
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
              onClick={handleSubmitVideo}
              disabled={submitting}
              className="flex-1 py-3 px-5 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white font-semibold text-sm flex items-center justify-center gap-2 transition-colors"
            >
              {submitting ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  <span>Verifying &amp; submitting video…</span>
                </>
              ) : (
                <>
                  <ShieldCheck className="w-4 h-4" />
                  <span>Submit Video for Review</span>
                </>
              )}
            </button>
          </div>
        </>
      )}
    </div>
  );
}
