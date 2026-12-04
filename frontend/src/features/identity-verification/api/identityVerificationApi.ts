/**
 * RentHub — Manual Identity Verification API Client
 */

import apiClient from "@/lib/axios";
import type { ExtractedNIDInfo } from "../types";

export interface VerificationStatus {
  status: string;
  draft_id: string | null;
  front_ocr_status: string;
  back_ocr_status: string;
  front_ocr_error: string | null;
  back_ocr_error: string | null;
  attempt_count: number;
  card_format: string | null;
  document_type: string | null;
  document_number_masked: string | null;
  extracted_info: Partial<ExtractedNIDInfo>;
  original_extracted_info: Partial<ExtractedNIDInfo>;
  has_nid_front: boolean;
  has_nid_back: boolean;
  face_frames_count: number;
  has_selfie_video?: boolean;
  id_photo_matched: boolean;
  verification_outcome: string | null;
  decision_reason: string | null;
  review_notes: string | null;
  verification_method: string | null;
  verification_version: string | null;
  consent_given: boolean;
  consent_at: string | null;
  email_verified: boolean;
  email_verified_at: string | null;
  verification_email?: string | null;
  verified_at: string | null;
  reviewed_at: string | null;
  can_retry: boolean;
}

export interface EmailCodeSendResult {
  sent: boolean;
  email: string;
  masked_email: string;
  expires_in_seconds: number;
  message: string;
  dev_code?: string;
}

export interface EmailCodeVerifyResult {
  email_verified: boolean;
  email_verified_at: string;
  message: string;
}

export interface VerificationStartResult {
  status: string;
  already_verified: boolean;
  message: string;
}

export interface DocumentsUploadResult {
  status: string;
  draft_id: string;
  front_ocr_status: string;
  back_ocr_status: string;
  extracted_info: ExtractedNIDInfo;
  card_format: string | null;
  document_number_masked: string | null;
  message: string;
}

export interface DraftStatusResult {
  draft_id: string;
  status: string;
  front_ocr_status: string;
  back_ocr_status: string;
  front_ocr_error: string | null;
  back_ocr_error: string | null;
  extracted_info: Partial<ExtractedNIDInfo>;
  original_extracted_info: Partial<ExtractedNIDInfo>;
  card_format: string | null;
  document_number_masked: string | null;
  nid_front_image: string | null;
  nid_back_image: string | null;
  ocr_metrics: Record<string, unknown>;
}

export interface InfoConfirmResult {
  status: string;
  extracted_info: ExtractedNIDInfo;
  message: string;
}

export interface SelfieChallengeStep {
  code: string;
  instruction: string;
  min_duration_ms: number;
}

export interface SelfieChallenge {
  nonce: string;
  draft_id: string | null;
  turn_direction: "LEFT" | "RIGHT";
  actions: string[];
  steps: SelfieChallengeStep[];
  issued_at: string;
  expires_at: string;
}

export interface SelfieFramesResult {
  status: string;
  frames_saved: number;
  has_selfie_video?: boolean;
  verification_outcome: string | null;
  verification_version: string | null;
  message: string;
}

const BASE = "/identity-verification";

export const identityVerificationApi = {
  /** Initialize manual verification workflow */
  start: async (): Promise<VerificationStartResult> => {
    const res = await apiClient.post(`${BASE}/start`);
    return res.data;
  },

  /** Get current status & confirmed NID fields */
  getStatus: async (): Promise<VerificationStatus> => {
    const res = await apiClient.get(`${BASE}/status`);
    return res.data;
  },

  /** Pre-warm Render backend container silently before uploads */
  warmup: () => {
    apiClient.get("/health", { timeout: 60_000 }).catch(() => {});
  },

  /** Step 1: Record explicit consent */
  recordConsent: async () => {
    const res = await apiClient.post(`${BASE}/consent`, { consent_given: true });
    return res.data;
  },

  /** Step 2a: Send 6-digit email verification code */
  sendEmailCode: async (): Promise<EmailCodeSendResult> => {
    const res = await apiClient.post(`${BASE}/email/send-code`);
    return res.data;
  },

  /** Step 2b: Verify 6-digit email verification code */
  verifyEmailCode: async (code: string): Promise<EmailCodeVerifyResult> => {
    const res = await apiClient.post(`${BASE}/email/verify-code`, { code });
    return res.data;
  },

  /** Step 3: Upload NID Front + Back images & return draft_id immediately */
  uploadDocuments: async (
    frontFile: File,
    backFile: File
  ): Promise<DocumentsUploadResult> => {
    const formData = new FormData();
    formData.append("front_file", frontFile);
    formData.append("back_file", backFile);
    const res = await apiClient.post(`${BASE}/documents`, formData, {
      headers: { "Content-Type": "multipart/form-data" },
      timeout: 120_000,
    });
    return res.data;
  },

  /** Poll background OCR draft status, extracted fields & private card previews */
  getDraft: async (draftId: string): Promise<DraftStatusResult> => {
    const res = await apiClient.get(`${BASE}/drafts/${encodeURIComponent(draftId)}`);
    return res.data;
  },

  /** Retry OCR for front, back, or both sides, with optional 90°/180°/270° rotation */
  retryDraftOcr: async (
    draftId: string,
    opts?: {
      side?: "front" | "back" | "all";
      rotate_front_deg?: number;
      rotate_back_deg?: number;
    }
  ): Promise<DraftStatusResult> => {
    const res = await apiClient.post(
      `${BASE}/drafts/${encodeURIComponent(draftId)}/retry-ocr`,
      {
        side: opts?.side ?? "all",
        rotate_front_deg: opts?.rotate_front_deg ?? 0,
        rotate_back_deg: opts?.rotate_back_deg ?? 0,
      }
    );
    return res.data;
  },

  /** Auto-save partial manual edits to draft while OCR is still running or paused */
  saveDraftFields: async (
    draftId: string,
    info: ExtractedNIDInfo
  ): Promise<InfoConfirmResult> => {
    const res = await apiClient.put(
      `${BASE}/drafts/${encodeURIComponent(draftId)}/fields`,
      info
    );
    return res.data;
  },

  /** Step 3: Save user-rechecked & edited NID details */
  confirmInfo: async (info: ExtractedNIDInfo): Promise<InfoConfirmResult> => {
    const res = await apiClient.put(`${BASE}/review-info`, info);
    return res.data;
  },

  /** Step 4a: Request a fresh, expiring randomized blink+turn challenge */
  getSelfieChallenge: async (): Promise<SelfieChallenge> => {
    const res = await apiClient.post(`${BASE}/selfie/challenge`);
    return res.data;
  },

  /** Step 4b: Submit continuous video clip & challenge nonce for server landmark evaluation */
  uploadSelfieVideo: async (
    videoBlob: Blob,
    challengeNonce: string
  ): Promise<SelfieFramesResult> => {
    const formData = new FormData();
    const mime = (videoBlob.type || "").toLowerCase();
    const ext = mime.includes("webm") ? "webm" : mime.includes("quicktime") ? "mov" : "mp4";
    formData.append("video", videoBlob, `selfie_challenge.${ext}`);
    formData.append("challenge_nonce", challengeNonce);
    const res = await apiClient.post(`${BASE}/selfie`, formData, {
      headers: { "Content-Type": "multipart/form-data" },
      timeout: 120_000,
    });
    return res.data;
  },
};

// ── Admin Manual Review API ─────────────────────────────────────────────────

export const adminIdentityApi = {
  list: async (statusFilter?: string, skip = 0, limit = 50) => {
    const params = new URLSearchParams({ skip: String(skip), limit: String(limit) });
    if (statusFilter) params.append("status", statusFilter);
    const res = await apiClient.get(`/admin/identity-verifications?${params}`);
    return res.data;
  },

  getById: async (id: string) => {
    const res = await apiClient.get(`/admin/identity-verifications/${id}`);
    return res.data;
  },

  getSelfieVideoBlob: async (id: string): Promise<Blob> => {
    const res = await apiClient.get(`/admin/identity-verifications/${id}/selfie-video`, {
      responseType: "blob",
    });
    return res.data as Blob;
  },

  review: async (id: string, action: string, notes?: string) => {
    const res = await apiClient.patch(`/admin/identity-verifications/${id}/review`, {
      action,
      notes,
    });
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
    return "Verification service temporarily unavailable.";
  }
  if (axiosErr?.code === "ECONNABORTED") {
    return "Request timed out while uploading. Please check your connection and try again.";
  }
  if (!resp) {
    return `Unable to reach verification server (${axiosErr?.message || "network error"}). Please try again.`;
  }
  const serverMessage =
    resp?.data?.error?.message ||
    resp?.data?.detail ||
    resp?.data?.message;
  if (serverMessage) {
    return serverMessage;
  }
  return `Server returned HTTP ${resp.status}. ${fallback}`;
}
