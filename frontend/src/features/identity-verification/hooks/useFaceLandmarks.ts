"use client";

/**
 * useFaceLandmarks — Immediate Browser-Side Guidance Only (MediaPipe Face Mesh).
 *
 * SECURITY NOTE:
 * Browser detections provide live visual cues only (e.g. face centered, head turned).
 * They are NEVER transmitted or accepted as verification proof; the backend runs
 * independent landmark verification on the uploaded continuous video file.
 */

import { useRef, useState, useCallback, useEffect } from "react";

interface LandmarkPoint {
  x: number;
  y: number;
  z?: number;
}

const LEFT_EYE_INDICES = [159, 145, 133, 160, 144, 153];
const RIGHT_EYE_INDICES = [386, 374, 362, 387, 373, 380];
const NOSE_TIP = 1;
const RIGHT_CHEEK = 234;
const LEFT_CHEEK = 454;

function eyeAspectRatio(landmarks: LandmarkPoint[], indices: number[]): number {
  const [p1, p2, p3, p4, p5, p6] = indices.map((i) => landmarks[i]);
  if (!p1 || !p2 || !p3 || !p4 || !p5 || !p6) return 0.3;
  const v1 = Math.hypot(p2.x - p6.x, p2.y - p6.y);
  const v2 = Math.hypot(p3.x - p5.x, p3.y - p5.y);
  const h = Math.max(0.001, Math.hypot(p1.x - p4.x, p1.y - p4.y));
  return (v1 + v2) / (2 * h);
}

export interface FaceGuidanceState {
  faceDetected: boolean;
  cueDetected: boolean;
  hint: string;
}

export function useFaceLandmarks(
  videoRef: React.RefObject<HTMLVideoElement | null>,
  activeStepCode: string | null
) {
  const [guidance, setGuidance] = useState<FaceGuidanceState>({
    faceDetected: false,
    cueDetected: false,
    hint: "",
  });

  const faceMeshRef = useRef<{
    send: (input: { image: HTMLVideoElement }) => Promise<void>;
    close?: () => Promise<void>;
  } | null>(null);
  const animFrameRef = useRef<number>(0);
  const runningRef = useRef(false);
  const activeStepRef = useRef<string | null>(activeStepCode);

  useEffect(() => {
    activeStepRef.current = activeStepCode;
    setGuidance((prev) => ({ ...prev, cueDetected: false, hint: "" }));
  }, [activeStepCode]);

  useEffect(() => {
    let cancelled = false;

    async function initFaceMesh() {
      try {
        const { FaceMesh } = await import("@mediapipe/face_mesh");
        if (cancelled) return;

        const mesh = new FaceMesh({
          locateFile: (file: string) => `/mediapipe/face_mesh/${file}`,
        });
        mesh.setOptions({
          maxNumFaces: 1,
          refineLandmarks: true,
          minDetectionConfidence: 0.5,
          minTrackingConfidence: 0.5,
        });

        mesh.onResults((results: { multiFaceLandmarks?: LandmarkPoint[][] }) => {
          const faces = results.multiFaceLandmarks ?? [];
          if (faces.length === 0) {
            setGuidance({ faceDetected: false, cueDetected: false, hint: "Center your face in the frame" });
            return;
          }
          const lm = faces[0];
          const step = activeStepRef.current;
          let cue = false;
          let hint = "Face centered";

          if (step === "BLINK") {
            const ear =
              (eyeAspectRatio(lm, LEFT_EYE_INDICES) + eyeAspectRatio(lm, RIGHT_EYE_INDICES)) / 2;
            cue = ear < 0.22;
            hint = cue ? "Blink detected" : "Blink slowly now";
          } else if (step === "TURN_LEFT" || step === "TURN_RIGHT") {
            const nose = lm[NOSE_TIP];
            const rc = lm[RIGHT_CHEEK];
            const lc = lm[LEFT_CHEEK];
            if (nose && rc && lc) {
              const span = Math.max(0.01, lc.x - rc.x);
              const noseNorm = (nose.x - rc.x) / span; // 0.5 = center, >0.60 = LEFT, <0.40 = RIGHT
              if (step === "TURN_LEFT") {
                cue = noseNorm > 0.6;
                hint = cue ? "Left turn seen — return to center" : "Turn slowly left";
              } else {
                cue = noseNorm < 0.4;
                hint = cue ? "Right turn seen — return to center" : "Turn slowly right";
              }
            }
          } else if (step === "LOOK_STRAIGHT") {
            const nose = lm[NOSE_TIP];
            const rc = lm[RIGHT_CHEEK];
            const lc = lm[LEFT_CHEEK];
            if (nose && rc && lc) {
              const span = Math.max(0.01, lc.x - rc.x);
              const noseNorm = (nose.x - rc.x) / span;
              cue = Math.abs(noseNorm - 0.5) < 0.12;
              hint = cue ? "Holding straight look…" : "Look straight at the camera";
            }
          }

          setGuidance({ faceDetected: true, cueDetected: cue, hint });
        });

        faceMeshRef.current = mesh;
      } catch {
        // Optional UI guidance — camera recording continues even without WebGL/WASM
      }
    }

    initFaceMesh().catch(() => {});

    return () => {
      cancelled = true;
      runningRef.current = false;
      cancelAnimationFrame(animFrameRef.current);
      faceMeshRef.current?.close?.().catch(() => {});
      faceMeshRef.current = null;
    };
  }, []);

  const startGuidance = useCallback(() => {
    runningRef.current = true;
    const tick = async () => {
      if (!runningRef.current) return;
      const mesh = faceMeshRef.current;
      const video = videoRef.current;
      if (mesh && video && video.readyState >= 2) {
        try {
          await mesh.send({ image: video });
        } catch {
          // ignore transient frame error
        }
      }
      if (runningRef.current) {
        animFrameRef.current = requestAnimationFrame(tick);
      }
    };
    animFrameRef.current = requestAnimationFrame(tick);
  }, [videoRef]);

  const stopGuidance = useCallback(() => {
    runningRef.current = false;
    cancelAnimationFrame(animFrameRef.current);
  }, []);

  return { guidance, startGuidance, stopGuidance };
}
