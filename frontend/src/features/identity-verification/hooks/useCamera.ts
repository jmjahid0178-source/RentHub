"use client";

import { useRef, useState, useCallback, useEffect } from "react";

interface UseCameraOptions {
  facingMode?: "user" | "environment";
}

export interface RecordedVideoClip {
  blob: Blob;
  mimeType: string;
}

export function pickSupportedVideoMimeType(): string {
  if (typeof MediaRecorder === "undefined" || typeof MediaRecorder.isTypeSupported !== "function") {
    return "";
  }
  // Prefer H.264 MP4 first when supported (iPhone Safari + modern Chromium), else VP8/WebM (Android Chrome)
  const candidates = [
    "video/mp4;codecs=avc1.42E01E",
    "video/mp4",
    "video/webm;codecs=vp8",
    "video/webm;codecs=vp9",
    "video/webm",
  ];
  for (const mime of candidates) {
    try {
      if (MediaRecorder.isTypeSupported(mime)) {
        return mime;
      }
    } catch {
      // ignore unsupported query
    }
  }
  return "";
}

export function useCamera({ facingMode = "user" }: UseCameraOptions = {}) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<BlobPart[]>([]);

  const [isReady, setIsReady] = useState(false);
  const [isRecording, setIsRecording] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [permissionDenied, setPermissionDenied] = useState(false);

  const attachStreamToVideo = useCallback(async (stream: MediaStream) => {
    const el = videoRef.current;
    if (!el) return;
    el.srcObject = stream;
    el.muted = true;
    el.playsInline = true;
    try {
      await el.play();
    } catch {
      // iOS Safari may defer until onloadedmetadata
    }
  }, []);

  const stopCamera = useCallback(() => {
    try {
      if (recorderRef.current && recorderRef.current.state !== "inactive") {
        recorderRef.current.stop();
      }
    } catch {
      // ignore recorder stop errors on unmount
    }
    recorderRef.current = null;
    chunksRef.current = [];
    setIsRecording(false);

    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    setIsReady(false);
  }, []);

  const startCamera = useCallback(async () => {
    setError(null);
    setPermissionDenied(false);

    if (
      typeof navigator === "undefined" ||
      !navigator.mediaDevices ||
      !navigator.mediaDevices.getUserMedia
    ) {
      setError("Camera recording is not supported in this browser. Please use Safari on iPhone or Chrome on Android.");
      return false;
    }

    try {
      // Stop any stale stream cleanly before opening fresh front-camera stream without audio
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((t) => t.stop());
        streamRef.current = null;
      }

      const stream = await navigator.mediaDevices.getUserMedia({
        video: {
          facingMode,
          width: { ideal: 640 },
          height: { ideal: 480 },
          frameRate: { ideal: 24, max: 30 },
        },
        audio: false,
      });

      streamRef.current = stream;
      await attachStreamToVideo(stream);
      setIsReady(true);
      return true;
    } catch (err: unknown) {
      const domErr = err as DOMException;
      if (domErr?.name === "NotAllowedError" || domErr?.name === "PermissionDeniedError") {
        setPermissionDenied(true);
        setError("Camera permission was denied. Please allow camera access in your browser settings and try again.");
      } else if (domErr?.name === "NotFoundError") {
        setError("No front camera was found on this device.");
      } else {
        setError("Unable to access your camera. Please ensure no other app is using it and try again.");
      }
      setIsReady(false);
      return false;
    }
  }, [attachStreamToVideo, facingMode]);

  const startRecording = useCallback((): boolean => {
    const stream = streamRef.current;
    if (!stream || typeof MediaRecorder === "undefined") {
      setError("Video recording is unavailable in this browser.");
      return false;
    }

    try {
      chunksRef.current = [];
      const chosenMime = pickSupportedVideoMimeType();
      const options: MediaRecorderOptions = chosenMime ? { mimeType: chosenMime } : {};
      const recorder = new MediaRecorder(stream, options);

      recorder.ondataavailable = (ev: BlobEvent) => {
        if (ev.data && ev.data.size > 0) {
          chunksRef.current.push(ev.data);
        }
      };

      recorderRef.current = recorder;
      // 250ms timeslice flushes chunks consistently on iPhone Safari & Android Chrome
      recorder.start(250);
      setIsRecording(true);
      return true;
    } catch {
      setError("Could not start video recording on this browser. Please retry.");
      setIsRecording(false);
      return false;
    }
  }, []);

  const stopRecording = useCallback((): Promise<RecordedVideoClip | null> => {
    const recorder = recorderRef.current;
    if (!recorder || recorder.state === "inactive") {
      setIsRecording(false);
      return Promise.resolve(null);
    }

    return new Promise((resolve) => {
      const fallbackMime = recorder.mimeType || pickSupportedVideoMimeType() || "video/mp4";
      recorder.onstop = () => {
        const parts = chunksRef.current;
        chunksRef.current = [];
        recorderRef.current = null;
        setIsRecording(false);
        if (!parts || parts.length === 0) {
          resolve(null);
          return;
        }
        const rawMime = (fallbackMime.split(";")[0] || "video/mp4").trim();
        const blob = new Blob(parts, { type: rawMime });
        resolve(blob.size > 0 ? { blob, mimeType: rawMime } : null);
      };
      recorder.onerror = () => {
        recorderRef.current = null;
        chunksRef.current = [];
        setIsRecording(false);
        resolve(null);
      };
      try {
        recorder.stop();
      } catch {
        setIsRecording(false);
        resolve(null);
      }
    });
  }, []);

  useEffect(() => {
    return () => {
      stopCamera();
    };
  }, [stopCamera]);

  return {
    videoRef,
    isReady,
    isRecording,
    error,
    permissionDenied,
    setError,
    startCamera,
    stopCamera,
    startRecording,
    stopRecording,
  };
}
