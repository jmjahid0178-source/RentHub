export type VerificationStatusValue =
  | "NOT_STARTED"
  | "PENDING"
  | "PROCESSING"
  | "MANUAL_REVIEW"
  | "VERIFIED"
  | "FAILED"
  | "REVOKED";

export interface ExtractedNIDInfo {
  full_name: string;
  name_en?: string;
  name_bn?: string;
  nid_number: string;
  date_of_birth: string;
  father_name: string;
  mother_name: string;
  address: string;
  blood_group: string;
  card_format?: string;
  ocr_status?: string;
  ocr_note?: string;
  user_confirmed?: boolean;
  user_edited_fields?: string[];
}

export type ChallengeTypeValue =
  | "BLINK"
  | "TURN_LEFT"
  | "TURN_RIGHT"
  | "LOOK_UP";

export type VerificationStep =
  | "consent"
  | "email"
  | "document"
  | "review-info"
  | "selfie"
  | "result";
