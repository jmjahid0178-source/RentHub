"""
RentHub — Self-Hosted Server-Evaluated Liveness Service

Evaluates a sequence of real camera frames on the FastAPI server using OpenCV YuNet
5-point facial landmarks + frame-to-frame pixel/ROI motion checks bound to a fresh,
expiring verification session & challenge nonce.

Does NOT trust any browser-submitted `challenge_completed` boolean.

Honest Validation Scope:
- Server checks non-static frame progression, single-face YuNet continuity, and basic
  head pose excursion (yaw/pitch) or eye-band contrast change across submitted frames.
- Active 3D anti-spoofing (screen replay / silicone / deepfake detection) has NOT yet
  been calibrated on representative Bangladesh capture datasets. Automatic approval
  must remain disabled (`IDENTITY_AUTO_APPROVAL_ENABLED=False`) until benchmarked.
"""

from __future__ import annotations

import abc
import asyncio
import math
import random
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum

import cv2
import numpy as np

from app.core.config import settings
from app.core.logging import get_logger
from app.services.identity_verification.face_detection import (
    FaceLocation,
    YuNetFaceDetectionProvider,
    decode_image_bgr,
    get_face_detection_service,
)
from app.services.identity_verification.image_quality import ImageQualityService

logger = get_logger(__name__)


class ChallengeType(str, Enum):
    BLINK = "BLINK"
    TURN_LEFT = "TURN_LEFT"
    TURN_RIGHT = "TURN_RIGHT"
    LOOK_UP = "LOOK_UP"


CHALLENGE_INSTRUCTIONS: dict[ChallengeType, str] = {
    ChallengeType.BLINK: "Please blink slowly while keeping your face in the frame",
    ChallengeType.TURN_LEFT: "Please turn your head slightly to the left, then look back",
    ChallengeType.TURN_RIGHT: "Please turn your head slightly to the right, then look back",
    ChallengeType.LOOK_UP: "Please tilt your head slightly upward, then look forward",
}


@dataclass
class LivenessChallenge:
    challenge_type: str
    challenge_nonce: str
    instruction: str
    expires_at: datetime


@dataclass
class LivenessResult:
    passed: bool
    status: str  # "SELFIE_ACCEPTED" | "INCONCLUSIVE"
    confidence: float
    challenge_type: str
    selected_frame_bytes: bytes | None = None
    selected_face_location: FaceLocation | None = None
    error: str | None = None


class LivenessService(abc.ABC):
    @abc.abstractmethod
    def generate_challenge(self) -> LivenessChallenge:
        ...

    @abc.abstractmethod
    async def verify_frames(
        self,
        *,
        frames_bytes: list[bytes],
        challenge_type: str,
        expected_challenge_type: str | None = None,
        session_expires_at: datetime | None = None,
    ) -> LivenessResult:
        ...


class ServerMultiFrameLivenessProvider(LivenessService):
    """
    Server-evaluated multi-frame liveness detector using YuNet 5-point landmarks
    and frame-to-frame face ROI variation.
    """

    def __init__(self, face_detector: YuNetFaceDetectionProvider | None = None) -> None:
        self.face_detector = face_detector or get_face_detection_service()
        self.quality_service = ImageQualityService()

    def generate_challenge(self) -> LivenessChallenge:
        challenge_type = random.choice(list(ChallengeType))
        now = datetime.now(timezone.utc)
        return LivenessChallenge(
            challenge_type=challenge_type.value,
            challenge_nonce=secrets.token_urlsafe(24),
            instruction=CHALLENGE_INSTRUCTIONS[challenge_type],
            expires_at=now + timedelta(minutes=settings.IDENTITY_SESSION_TTL_MINUTES),
        )

    async def verify_frames(
        self,
        *,
        frames_bytes: list[bytes],
        challenge_type: str,
        expected_challenge_type: str | None = None,
        session_expires_at: datetime | None = None,
    ) -> LivenessResult:
        loop = asyncio.get_running_loop()
        result = await loop.run_in_executor(
            None,
            self._verify_frames_sync,
            frames_bytes,
            challenge_type,
            expected_challenge_type,
            session_expires_at,
        )
        if result.passed and result.selected_frame_bytes is not None:
            quality = await self.quality_service.check(result.selected_frame_bytes)
            if not quality.passed:
                return LivenessResult(
                    passed=False,
                    status="INCONCLUSIVE",
                    confidence=0.0,
                    challenge_type=challenge_type,
                    error=quality.error or "Selfie lighting or sharpness was insufficient. Please retry.",
                )
        return result

    def _verify_frames_sync(
        self,
        frames_bytes: list[bytes],
        challenge_type: str,
        expected_challenge_type: str | None,
        session_expires_at: datetime | None,
    ) -> LivenessResult:
        now = datetime.now(timezone.utc)
        if session_expires_at is not None and now > session_expires_at:
            return LivenessResult(
                passed=False,
                status="INCONCLUSIVE",
                confidence=0.0,
                challenge_type=challenge_type,
                error="Verification session expired. Please start a fresh verification attempt.",
            )

        if expected_challenge_type and challenge_type != expected_challenge_type:
            return LivenessResult(
                passed=False,
                status="INCONCLUSIVE",
                confidence=0.0,
                challenge_type=challenge_type,
                error="Liveness challenge mismatch. Please refresh and try again.",
            )

        if len(frames_bytes) < settings.IDENTITY_LIVENESS_MIN_FRAMES:
            return LivenessResult(
                passed=False,
                status="INCONCLUSIVE",
                confidence=0.0,
                challenge_type=challenge_type,
                error=(
                    f"Liveness check was inconclusive: at least {settings.IDENTITY_LIVENESS_MIN_FRAMES} "
                    "live camera frames are required."
                ),
            )

        # Ensure YuNet model loads cleanly (raises VerificationUnavailableException if missing)
        self.face_detector._ensure_detector(320, 320)

        decoded_frames: list[tuple[bytes, np.ndarray, FaceLocation, np.ndarray]] = []
        yaws: list[float] = []
        pitches: list[float] = []
        eye_metrics: list[float] = []

        for raw in frames_bytes[: settings.IDENTITY_LIVENESS_MAX_FRAMES]:
            bgr = decode_image_bgr(raw)
            if bgr is None:
                return LivenessResult(
                    passed=False,
                    status="INCONCLUSIVE",
                    confidence=0.0,
                    challenge_type=challenge_type,
                    error="One or more captured camera frames could not be read. Please retry.",
                )

            det = self.face_detector.detect_bgr_sync(bgr, min_face_pixels=56)
            if not det.passed or not det.face_locations:
                return LivenessResult(
                    passed=False,
                    status="INCONCLUSIVE",
                    confidence=0.0,
                    challenge_type=challenge_type,
                    error=det.error or "Face visibility was lost during capture. Keep one face centered and retry.",
                )

            loc = det.face_locations[0]
            if len(loc.landmarks_5pt) < 5:
                return LivenessResult(
                    passed=False,
                    status="INCONCLUSIVE",
                    confidence=0.0,
                    challenge_type=challenge_type,
                    error="Facial landmarks could not be measured reliably. Please retry in better lighting.",
                )

            re_pt, le_pt, nt_pt, _, _ = loc.landmarks_5pt
            iod = max(8.0, math.hypot(le_pt[0] - re_pt[0], le_pt[1] - re_pt[1]))
            eye_mid_x = (re_pt[0] + le_pt[0]) / 2.0
            eye_mid_y = (re_pt[1] + le_pt[1]) / 2.0

            yaw_ratio = (nt_pt[0] - eye_mid_x) / iod
            pitch_ratio = (nt_pt[1] - eye_mid_y) / iod
            yaws.append(yaw_ratio)
            pitches.append(pitch_ratio)

            # Standardized grayscale face ROI (64x64) for temporal anti-static check
            face_roi = cv2.resize(
                cv2.cvtColor(bgr[loc.top : loc.bottom, loc.left : loc.right], cv2.COLOR_BGR2GRAY),
                (64, 64),
            )
            eye_metrics.append(self._eye_darkness_ratio(bgr, re_pt, le_pt, iod))
            decoded_frames.append((raw, bgr, loc, face_roi))

        # 1. Anti-static / replay guard: ensure frames actually differ over time
        diffs = [
            float(
                np.mean(
                    np.abs(
                        decoded_frames[i][3].astype(np.float32)
                        - decoded_frames[i + 1][3].astype(np.float32)
                    )
                )
            )
            / 255.0
            for i in range(len(decoded_frames) - 1)
        ]
        max_roi_delta = max(diffs) if diffs else 0.0
        if max_roi_delta < 0.008:
            logger.info("liveness_inconclusive_static_frames", max_roi_delta=round(max_roi_delta, 4))
            return LivenessResult(
                passed=False,
                status="INCONCLUSIVE",
                confidence=0.1,
                challenge_type=challenge_type,
                error="Live movement could not be confirmed from static frames. Please repeat the prompt clearly.",
            )

        # 2. Server-evaluated challenge kinematics
        yaw_span = max(yaws) - min(yaws)
        pitch_span = max(pitches) - min(pitches)
        eye_span = max(eye_metrics) - min(eye_metrics)

        challenge_passed = False
        confidence = 0.0

        if challenge_type in (ChallengeType.TURN_LEFT.value, ChallengeType.TURN_RIGHT.value):
            # Horizontal head yaw excursion across frames
            challenge_passed = yaw_span >= 0.065
            if challenge_passed:
                confidence = min(0.95, max(settings.IDENTITY_LIVENESS_MIN_SCORE, 0.55 + (yaw_span / 0.20) * 0.40))
        elif challenge_type == ChallengeType.LOOK_UP.value:
            # Upward pitch reduces vertical nose-to-eye offset relative to baseline/end frames
            upward_shift = max(pitches[0], pitches[-1]) - min(pitches)
            challenge_passed = pitch_span >= 0.045 and upward_shift >= 0.03
            if challenge_passed:
                confidence = min(0.95, max(settings.IDENTITY_LIVENESS_MIN_SCORE, 0.55 + (pitch_span / 0.14) * 0.40))
        elif challenge_type == ChallengeType.BLINK.value:
            # Eye contrast fluctuation + subtle face ROI motion across frames
            challenge_passed = eye_span >= 0.024 and max_roi_delta >= 0.010
            if challenge_passed:
                confidence = min(0.95, max(settings.IDENTITY_LIVENESS_MIN_SCORE, 0.55 + (eye_span / 0.09) * 0.35))
        else:
            return LivenessResult(
                passed=False,
                status="INCONCLUSIVE",
                confidence=0.0,
                challenge_type=challenge_type,
                error="Unsupported liveness challenge type.",
            )

        if not challenge_passed:
            logger.info(
                "liveness_inconclusive_kinematics",
                challenge_type=challenge_type,
                yaw_span=round(yaw_span, 4),
                pitch_span=round(pitch_span, 4),
                eye_span=round(eye_span, 4),
            )
            return LivenessResult(
                passed=False,
                status="INCONCLUSIVE",
                confidence=round(confidence, 3),
                challenge_type=challenge_type,
                error=(
                    "Liveness check was inconclusive because the requested movement was not detected clearly. "
                    "Please retry in good lighting."
                ),
            )

        # Select the most frontal, open-eyed frame for downstream SFace matching
        max_eye = max(eye_metrics) if eye_metrics else 0.0
        frontal_idx = min(
            range(len(decoded_frames)),
            key=lambda i: (
                abs(yaws[i])
                + 0.35 * max(0.0, pitches[0] - pitches[i])
                + 0.8 * max(0.0, max_eye - eye_metrics[i])
            ),
        )
        selected_raw, _, selected_loc, _ = decoded_frames[frontal_idx]

        logger.info(
            "liveness_passed_server",
            challenge_type=challenge_type,
            frames_evaluated=len(decoded_frames),
            confidence=round(confidence, 3),
        )
        return LivenessResult(
            passed=True,
            status="SELFIE_ACCEPTED",
            confidence=round(max(0.55, confidence), 4),
            challenge_type=challenge_type,
            selected_frame_bytes=selected_raw,
            selected_face_location=selected_loc,
        )

    def _eye_darkness_ratio(
        self,
        bgr: np.ndarray,
        re_pt: tuple[float, float],
        le_pt: tuple[float, float],
        iod: float,
    ) -> float:
        h, w = bgr.shape[:2]
        half_w = max(4, int(iod * 0.22))
        half_h = max(3, int(iod * 0.14))
        vals: list[float] = []
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        for ex, ey in (re_pt, le_pt):
            x1 = max(0, int(ex) - half_w)
            y1 = max(0, int(ey) - half_h)
            x2 = min(w, int(ex) + half_w)
            y2 = min(h, int(ey) + half_h)
            if x2 > x1 and y2 > y1:
                patch = gray[y1:y2, x1:x2]
                vals.append(float(np.std(patch)) / 255.0)
        return sum(vals) / len(vals) if vals else 0.0


_liveness_instance: ServerMultiFrameLivenessProvider | None = None


def get_liveness_service() -> ServerMultiFrameLivenessProvider:
    global _liveness_instance
    if _liveness_instance is None:
        _liveness_instance = ServerMultiFrameLivenessProvider()
    return _liveness_instance


def reset_liveness_service() -> None:
    global _liveness_instance
    _liveness_instance = None
