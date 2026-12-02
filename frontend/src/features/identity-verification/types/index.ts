export type VerificationStatusValue =
  | "NOT_STARTED"
  | "PENDING"
  | "PROCESSING"
  | "INCONCLUSIVE"
  | "VERIFIED"
  | "FAILED"
  | "REVOKED";

export type SupportedCardFormat =
  | "BD_NID_SMART_CARD_FRONT"
  | "BD_NID_CLASSIC_FRONT";

export type ChallengeTypeValue =
  | "BLINK"
  | "TURN_LEFT"
  | "TURN_RIGHT"
  | "LOOK_UP";

export type VerificationStep =
  | "consent"
  | "document"
  | "selfie"
  | "result";
