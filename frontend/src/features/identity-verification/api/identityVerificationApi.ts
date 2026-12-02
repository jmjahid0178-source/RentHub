/**
 * RentHub — Self-Hosted Identity Verification API Client
 */

import apiClient from "@/lib/axios";

export interface VerificationStatus {
  status: string;
  attempt_count: number;
  card_format: string | null;
  document_type: string | null;
  document_number_masked: string | null;
  face_match_score: number | null;
  liveness_score: number | null;
  id_photo_matched: boolean;
  verification_outcome: string | null;
  decision_reason: string | null;
  verification_method: string | null;
  verification_version: string | null;
  auto_approval_enabled: boolean;
  consent_given: boolean;
  consent_at: string | null;
  verified_at: string | null;
  supported_formats: string[];
  can_retry: boolean;
}

export interface VerificationStartResult {
  status: string;
  already_verified: boolean;
  session_id: string | null;
  expires_at: string | null;
  supported_formats: string[];
  auto_approval_enabled: boolean;
  verification_version: string | null;
  message: string;
}

export interface ChallengeInfo {
  session_id: string;
  challenge_type: string;
  challenge_nonce: string;
  instruction: string;
  expires_at: string;
  min_frames: number;
  max_frames: number;
}

export interface DocumentUploadResult {
  status: string;
  passed: boolean;
  card_format: string | null;
  face_detected: boolean;
  document_number_masked: string | null;
  session_id: string | null;
  expires_at: string | null;
  supported_formats: string[];
  message: string;
}

export interface SelfieUploadResult {
  status: string;
  passed: boolean;
  liveness_score: number;
  can_retry: boolean;
  id_photo_matched: boolean;
  session_id: string | null;
  message: string;
}

export interface CompleteResult {
  status: string;
  face_match_score: number | null;
  liveness_score: number | null;
  id_photo_matched: boolean;
  verification_outcome: string | null;
  verification_version: string | null;
  auto_approval_enabled: boolean;
  can_retry: boolean;
  message: string;
}

const BASE = "/identity-verification";

export const identityVerificationApi = {
  /** Initialize a fresh expiring verification session */
  start: async (): Promise<VerificationStartResult> => {
    const res = await apiClient.post(`${BASE}/start`);
    return res.data;
  },

  /** Get authoritative status directly from FastAPI */
  getStatus: async (): Promise<VerificationStatus> => {
    const res = await apiClient.get(`${BASE}/status`);
    return res.data;
  },

  /** Issue a fresh server-bound liveness challenge nonce after NID screening passes */
  getChallenge: async (sessionId?: string | null): Promise<ChallengeInfo> => {
    const params = sessionId ? { session_id: sessionId } : undefined;
    const res = await apiClient.get(`${BASE}/challenge`, { params });
    return res.data;
  },

  /** Record explicit biometric consent */
  recordConsent: async () => {
    const res = await apiClient.post(`${BASE}/consent`, { consent_given: true });
    return res.data;
  },

  /** Screen Bangladesh NID document locally before opening camera */
  uploadDocument: async (
    file: File,
    sessionId?: string | null
  ): Promise<DocumentUploadResult> => {
    const formData = new FormData();
    formData.append("file", file);
    formData.append("document_type", "NID");
    if (sessionId) {
      formData.append("session_id", sessionId);
    }
    const res = await apiClient.post(`${BASE}/document`, formData, {
      headers: { "Content-Type": "multipart/form-data" },
      timeout: 90_000,
    });
    return res.data;
  },

  /** Submit multi-frame camera sequence for server-evaluated liveness */
  uploadSelfieFrames: async (
    frames: Blob[],
    sessionId: string,
    challengeType: string,
    challengeNonce: string
  ): Promise<SelfieUploadResult> => {
    const formData = new FormData();
    frames.forEach((blob, idx) => {
      formData.append("frames", blob, `frame_${idx}.jpg`);
    });
    formData.append("session_id", sessionId);
    formData.append("challenge_type", challengeType);
    formData.append("challenge_nonce", challengeNonce);
    const res = await apiClient.post(`${BASE}/selfie`, formData, {
      headers: { "Content-Type": "multipart/form-data" },
      timeout: 90_000,
    });
    return res.data;
  },

  /** Finalize server-side SFace comparison & decision */
  complete: async (sessionId?: string | null): Promise<CompleteResult> => {
    const res = await apiClient.post(
      `${BASE}/complete`,
      {
        session_id: sessionId ?? null,
      },
      { timeout: 90_000 }
    );
    return res.data;
  },
};

export function extractVerificationError(err: unknown, fallback: string): string {
  const axiosErr = err as {
    code?: string;
    message?: string;
    response?: {
      status?: number;
      data?: {
        detail?: string;
        message?: string;
        error?: { code?: string; message?: string };
      };
    };
  };
  const resp = axiosErr?.response;
  if (resp?.status === 503) {
    return "Verification temporarily unavailable.";
  }
  if (axiosErr?.code === "ECONNABORTED") {
    return "Verification request timed out while processing on server. Please try again in a moment.";
  }
  if (!resp) {
    return `Unable to reach verification server (${axiosErr?.message || "network or CORS interruption — backend may be waking up or out of memory"}). Please try again in 30 seconds.`;
  }
  const serverMessage =
    resp?.data?.error?.message ||
    resp?.data?.detail ||
    resp?.data?.message;
  if (serverMessage) {
    return serverMessage;
  }
  return `Server returned HTTP ${resp.status} while processing verification. ${fallback}`;
}

// ── Admin Read-Only Audit API ──────────────────────────────────────────────

export const adminIdentityApi = {
  list: async (statusFilter?: string, skip = 0, limit = 20) => {
    const params = new URLSearchParams({ skip: String(skip), limit: String(limit) });
    if (statusFilter) params.append("status", statusFilter);
    const res = await apiClient.get(`/admin/identity-verifications?${params}`);
    return res.data;
  },

  getById: async (id: string) => {
    const res = await apiClient.get(`/admin/identity-verifications/${id}`);
    return res.data;
  },
};
