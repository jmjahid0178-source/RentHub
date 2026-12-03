"""
RentHub — Self-Hosted Live Selfie Video Challenge & Landmark Evaluator

Security & Verification Scope:
- Issues a fresh, expiring server-side challenge bound to `(user_id, draft_id, nonce)`.
- Requires BOTH a blink (`open -> closed -> open`) AND a head turn (`forward -> LEFT/RIGHT -> center`).
- Randomizes both turn direction (`LEFT` or `RIGHT`) and action order (`BLINK` then `TURN`, or `TURN` then `BLINK`).
- Evaluates the continuous uploaded video strictly on the backend using locally hosted
  OpenCV YuNet 5-point facial landmarks + SFace embeddings (no browser completion flags trusted).
- Rejects static portraits, sideways-translated flat portraits, missing faces, multiple faces,
  blurry video, incomplete actions, wrong turn direction, wrong action order, and expired challenges
  with specific user-facing retry instructions.
"""

from __future__ import annotations

import abc
import asyncio
import math
import os
import random
import secrets
import tempfile
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any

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
from app.services.identity_verification.face_recognition_service import (
    SFaceRecognitionProvider,
    get_face_recognition_service,
)
from app.services.identity_verification.image_quality import ImageQualityService

logger = get_logger(__name__)

MIN_CHALLENGE_TTL_SECONDS = 300
MIN_VIDEO_FRAMES = 8
MAX_SAMPLED_FRAMES = 54
MIN_FACE_SHARPNESS_LAPLACIAN = 14.0
TURN_YAW_THRESHOLD = 0.075
CENTER_YAW_TOLERANCE = 0.055


class ChallengeType(str, Enum):
    BLINK = "BLINK"
    TURN_LEFT = "TURN_LEFT"
    TURN_RIGHT = "TURN_RIGHT"
    LOOK_UP = "LOOK_UP"


CHALLENGE_INSTRUCTIONS: dict[ChallengeType, str] = {
    ChallengeType.BLINK: "Blink your eyes slowly.",
    ChallengeType.TURN_LEFT: "Turn your head slowly to the left, then look back at the center.",
    ChallengeType.TURN_RIGHT: "Turn your head slowly to the right, then look back at the center.",
    ChallengeType.LOOK_UP: "Tilt your head slightly upward, then look forward.",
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


@dataclass
class VideoLivenessEvaluation:
    passed: bool
    confidence: float = 0.0
    error: str | None = None
    key_frames: list[tuple[str, bytes]] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)


@dataclass
class _BlinkEvent:
    open1_idx: int
    closed_idx: int
    open2_idx: int
    t_open1_ms: int
    t_closed_ms: int
    t_open2_ms: int
    drop_ratio: float


@dataclass
class _TurnEvent:
    fwd_idx: int
    peak_idx: int
    center_idx: int
    t_fwd_ms: int
    t_peak_ms: int
    t_center_ms: int
    peak_excursion: float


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
    Self-hosted challenge issuer and backend video landmark evaluator
    using OpenCV YuNet 5-point landmarks + SFace continuity checks.
    """

    def __init__(
        self,
        face_detector: YuNetFaceDetectionProvider | None = None,
        face_recognizer: SFaceRecognitionProvider | None = None,
    ) -> None:
        self.face_detector = face_detector or get_face_detection_service()
        self.face_recognizer = face_recognizer or get_face_recognition_service()
        self.quality_service = ImageQualityService()

    def generate_challenge(self) -> LivenessChallenge:
        challenge_type = random.choice([ChallengeType.BLINK, ChallengeType.TURN_LEFT, ChallengeType.TURN_RIGHT])
        now = datetime.now(timezone.utc)
        return LivenessChallenge(
            challenge_type=challenge_type.value,
            challenge_nonce=secrets.token_urlsafe(24),
            instruction=CHALLENGE_INSTRUCTIONS[challenge_type],
            expires_at=now + timedelta(seconds=MIN_CHALLENGE_TTL_SECONDS),
        )

    def generate_video_challenge(
        self,
        *,
        user_id: uuid.UUID,
        draft_id: str | None = None,
        ttl_seconds: int = MIN_CHALLENGE_TTL_SECONDS,
    ) -> dict[str, Any]:
        """Issue a fresh randomized blink + turn challenge bound to user_id & draft_id."""
        turn_direction = random.choice(["LEFT", "RIGHT"])
        turn_code = f"TURN_{turn_direction}"
        actions = random.choice([["BLINK", turn_code], [turn_code, "BLINK"]])

        steps: list[dict[str, Any]] = [
            {
                "code": "LOOK_STRAIGHT",
                "instruction": "Look straight at the camera.",
                "min_duration_ms": 1800,
            }
        ]
        for action in actions:
            steps.append(
                {
                    "code": action,
                    "instruction": CHALLENGE_INSTRUCTIONS[ChallengeType(action)],
                    "min_duration_ms": 3800,
                }
            )

        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(seconds=max(30, ttl_seconds))
        nonce = secrets.token_urlsafe(24)

        return {
            "nonce": nonce,
            "user_id": str(user_id),
            "draft_id": draft_id,
            "turn_direction": turn_direction,
            "actions": actions,
            "steps": steps,
            "issued_at": now.isoformat(),
            "expires_at": expires_at.isoformat(),
        }

    async def evaluate_selfie_video(
        self,
        *,
        video_bytes: bytes,
        mime_type: str,
        expected_challenge: dict[str, Any],
        user_id: uuid.UUID,
    ) -> VideoLivenessEvaluation:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            None,
            self._evaluate_selfie_video_sync,
            video_bytes,
            mime_type,
            expected_challenge,
            user_id,
        )

    def _evaluate_selfie_video_sync(
        self,
        video_bytes: bytes,
        mime_type: str,
        expected_challenge: dict[str, Any],
        user_id: uuid.UUID,
    ) -> VideoLivenessEvaluation:
        if not expected_challenge or not expected_challenge.get("nonce"):
            return VideoLivenessEvaluation(
                passed=False,
                error="No active verification challenge found. Please start a fresh recording.",
            )

        if str(expected_challenge.get("user_id") or "") != str(user_id):
            return VideoLivenessEvaluation(
                passed=False,
                error="Verification challenge does not match your account. Please retake your selfie video.",
            )

        expires_raw = expected_challenge.get("expires_at")
        if expires_raw:
            try:
                expires_at = datetime.fromisoformat(str(expires_raw))
                if expires_at.tzinfo is None:
                    expires_at = expires_at.replace(tzinfo=timezone.utc)
                if datetime.now(timezone.utc) > expires_at:
                    return VideoLivenessEvaluation(
                        passed=False,
                        error="Your verification challenge expired. Please start a fresh recording.",
                    )
            except ValueError:
                return VideoLivenessEvaluation(
                    passed=False,
                    error="Invalid verification challenge timestamp. Please refresh and try again.",
                )

        # Ensure YuNet & SFace ONNX models are loaded cleanly (fail-closed)
        self.face_detector._ensure_detector(320, 320)
        recognizer = self.face_recognizer._ensure_recognizer()

        sampled = self._extract_sampled_video_frames(video_bytes, mime_type)
        if len(sampled) < MIN_VIDEO_FRAMES:
            return VideoLivenessEvaluation(
                passed=False,
                error="We couldn't read enough video frames. Record the full guided prompt and try again.",
            )

        # Evaluate each sampled frame for face detection, landmarks, sharpness, and identity continuity
        valid_frames: list[dict[str, Any]] = []
        missing_count = 0
        consecutive_missing = 0
        max_consecutive_missing = 0
        baseline_feat: np.ndarray | None = None
        prev_feat: np.ndarray | None = None
        prev_cx: float | None = None
        prev_cy: float | None = None
        prev_iod: float | None = None

        for t_ms, bgr in sampled:
            fh, fw = bgr.shape[:2]
            det = self.face_detector.detect_bgr_sync(bgr, min_face_pixels=52)
            if det.faces_found > 1:
                return VideoLivenessEvaluation(
                    passed=False,
                    error="Multiple faces appeared in the video. Ensure only you are in the frame and try again.",
                )
            if det.faces_found == 0 or not det.face_locations:
                missing_count += 1
                consecutive_missing += 1
                max_consecutive_missing = max(max_consecutive_missing, consecutive_missing)
                continue

            consecutive_missing = 0
            loc = det.face_locations[0]
            if len(loc.landmarks_5pt) < 5 or loc.width < 48 or loc.height < 48:
                missing_count += 1
                continue

            face_gray = cv2.cvtColor(bgr[loc.top : loc.bottom, loc.left : loc.right], cv2.COLOR_BGR2GRAY)
            sharpness = float(cv2.Laplacian(face_gray, cv2.CV_64F).var())

            re_pt, le_pt, nt_pt, _, _ = loc.landmarks_5pt
            iod = max(8.0, math.hypot(le_pt[0] - re_pt[0], le_pt[1] - re_pt[1]))
            eye_mid_x = (re_pt[0] + le_pt[0]) / 2.0
            yaw = (nt_pt[0] - eye_mid_x) / iod
            cx, cy = loc.center

            # Check centroid continuity against sudden splices or jumps
            if prev_cx is not None and prev_cy is not None and prev_iod is not None:
                jump = math.hypot(cx - prev_cx, cy - prev_cy) / max(prev_iod, 8.0)
                if jump > 2.4:
                    return VideoLivenessEvaluation(
                        passed=False,
                        error="Your face moved out of frame abruptly. Keep your face steady and try again.",
                    )
            prev_cx, prev_cy, prev_iod = cx, cy, iod

            # SFace identity continuity check every 3rd tracked frame (+ first frame)
            feat: np.ndarray | None = None
            if baseline_feat is None or len(valid_frames) % 3 == 0:
                if loc.raw_row is not None:
                    with self.face_recognizer._lock:
                        aligned = recognizer.alignCrop(bgr, loc.raw_row)
                        raw_feat = recognizer.feature(aligned)
                    feat = np.asarray(raw_feat, dtype=np.float32).flatten()
                    norm = float(np.linalg.norm(feat))
                    if norm > 0.0:
                        feat = feat / norm

                    if baseline_feat is None:
                        baseline_feat = feat
                    else:
                        sim_base = float(np.dot(baseline_feat, feat))
                        if sim_base < 0.25:
                            return VideoLivenessEvaluation(
                                passed=False,
                                error="We couldn't track one continuous face across the video. Keep only your face in view and try again.",
                            )
                    if prev_feat is not None:
                        sim_prev = float(np.dot(prev_feat, feat))
                        if sim_prev < 0.28:
                            return VideoLivenessEvaluation(
                                passed=False,
                                error="Your face changed or cut away mid-video. Record one continuous clip and try again.",
                            )
                    prev_feat = feat

            eye_l, eye_r = self._measure_eye_openness(bgr, re_pt, le_pt, iod)
            roi_64 = cv2.resize(face_gray, (64, 64)).astype(np.float32)

            valid_frames.append(
                {
                    "t_ms": int(t_ms),
                    "bgr": bgr,
                    "loc": loc,
                    "sharpness": sharpness,
                    "yaw": yaw,
                    "cx_norm": cx / max(fw, 1),
                    "iod": iod,
                    "eye_l": eye_l,
                    "eye_r": eye_r,
                    "roi_64": roi_64,
                }
            )

        if len(valid_frames) < MIN_VIDEO_FRAMES or missing_count > max(2, len(sampled) // 4) or max_consecutive_missing > 3:
            return VideoLivenessEvaluation(
                passed=False,
                error="We couldn't see your face continuously in the video. Keep your face centered and try again.",
            )

        median_sharpness = float(np.median([f["sharpness"] for f in valid_frames]))
        if median_sharpness < MIN_FACE_SHARPNESS_LAPLACIAN:
            return VideoLivenessEvaluation(
                passed=False,
                error="The video was too blurry to evaluate. Clean your camera lens, use brighter lighting, and try again.",
            )

        # Baseline yaw and eye openness from opening frontal segment
        init_count = max(2, min(8, len(valid_frames) // 4))
        init_yaws = [f["yaw"] for f in valid_frames[:init_count]]
        yaw_base = float(np.median(init_yaws))
        delta_yaws = [f["yaw"] - yaw_base for f in valid_frames]

        # Frontal eye baselines
        frontal_eyes_l = [f["eye_l"] for idx, f in enumerate(valid_frames) if abs(delta_yaws[idx]) <= 0.14]
        frontal_eyes_r = [f["eye_r"] for idx, f in enumerate(valid_frames) if abs(delta_yaws[idx]) <= 0.14]
        if len(frontal_eyes_l) < 4:
            return VideoLivenessEvaluation(
                passed=False,
                error="Look straight at the camera at the start and end of the recording, then try again.",
            )

        baseline_l = float(np.percentile(frontal_eyes_l, 75))
        baseline_r = float(np.percentile(frontal_eyes_r, 75))

        # Temporal ROI movement (guard against completely frozen still frames)
        roi_diffs = [
            float(np.mean(np.abs(valid_frames[i]["roi_64"] - valid_frames[i + 1]["roi_64"]))) / 255.0
            for i in range(len(valid_frames) - 1)
        ]
        max_roi_delta = max(roi_diffs) if roi_diffs else 0.0
        yaw_span = max(delta_yaws) - min(delta_yaws)

        # Detect all blink events (open -> closed -> open on near-frontal frames)
        blink_events = self._detect_blink_events(
            valid_frames,
            delta_yaws=delta_yaws,
            baseline_l=baseline_l,
            baseline_r=baseline_r,
        )

        # Detect turn events for requested & opposite directions (forward -> direction -> center)
        turn_dir = str(expected_challenge.get("turn_direction") or "LEFT").upper()
        actions = list(expected_challenge.get("actions") or ["BLINK", f"TURN_{turn_dir}"])
        opp_dir = "RIGHT" if turn_dir == "LEFT" else "LEFT"

        req_turns, saw_req_peak_without_return = self._detect_turn_events(
            valid_frames,
            delta_yaws=delta_yaws,
            direction=turn_dir,
        )
        opp_turns, saw_opp_peak = self._detect_turn_events(
            valid_frames,
            delta_yaws=delta_yaws,
            direction=opp_dir,
        )

        # Specific actionable diagnostics so genuine retries preserve NID + confirmed details
        if max_roi_delta < 0.006 and yaw_span < 0.045 and not blink_events:
            return VideoLivenessEvaluation(
                passed=False,
                error="Live movement was not detected. A still photo cannot be accepted—record a real live video.",
            )

        if not req_turns:
            if opp_turns or saw_opp_peak:
                return VideoLivenessEvaluation(
                    passed=False,
                    error=f"Wrong turn direction. Please turn your head to the {turn_dir.lower()}, then back to the center, and try again.",
                )
            if saw_req_peak_without_return:
                return VideoLivenessEvaluation(
                    passed=False,
                    error=f"We saw your turn to the {turn_dir.lower()}, but you need to look back at the center before finishing.",
                )
            return VideoLivenessEvaluation(
                passed=False,
                error=f"We couldn’t see your head turn to the {turn_dir.lower()}. Face the camera and try again.",
            )

        if not blink_events:
            return VideoLivenessEvaluation(
                passed=False,
                error="We couldn’t see the blink. Face the camera, blink clearly, and try again.",
            )

        # Enforce exact issued action order: first action's peak must occur before second action's peak
        matched_pair: tuple[_BlinkEvent, _TurnEvent] | None = None
        first_action = actions[0] if actions else "BLINK"

        for b_ev in blink_events:
            for t_ev in req_turns:
                if first_action == "BLINK":
                    if b_ev.closed_idx < t_ev.peak_idx:
                        matched_pair = (b_ev, t_ev)
                        break
                else:
                    if t_ev.peak_idx < b_ev.closed_idx:
                        matched_pair = (b_ev, t_ev)
                        break
            if matched_pair is not None:
                break

        if matched_pair is None:
            order_desc = (
                f"first blink, then turn your head {turn_dir.lower()}"
                if first_action == "BLINK"
                else f"first turn your head {turn_dir.lower()}, then blink"
            )
            return VideoLivenessEvaluation(
                passed=False,
                error=f"Please perform the steps in the exact order shown ({order_desc}) and try again.",
            )

        b_ev, t_ev = matched_pair
        confidence = min(
            0.97,
            max(
                0.70,
                0.65
                + min(0.16, t_ev.peak_excursion * 0.8)
                + min(0.16, b_ev.drop_ratio * 0.3),
            ),
        )

        # Extract 4 representative JPEG keyframes for admin quick glance alongside the playable video
        key_indices = [
            ("Look Straight", 0),
            ("Blink", b_ev.closed_idx),
            (f"Turn {turn_dir.title()}", t_ev.peak_idx),
            ("Return Center", t_ev.center_idx),
        ]
        key_frames: list[tuple[str, bytes]] = []
        for lbl, idx in key_indices:
            idx = max(0, min(len(valid_frames) - 1, idx))
            ok, buf = cv2.imencode(".jpg", valid_frames[idx]["bgr"], [int(cv2.IMWRITE_JPEG_QUALITY), 82])
            if ok:
                key_frames.append((lbl, buf.tobytes()))

        return VideoLivenessEvaluation(
            passed=True,
            confidence=round(confidence, 4),
            key_frames=key_frames,
            metrics={
                "nonce": expected_challenge.get("nonce"),
                "turn_direction": turn_dir,
                "actions": actions,
                "frames_sampled": len(sampled),
                "frames_tracked": len(valid_frames),
                "duration_ms": int(valid_frames[-1]["t_ms"]),
                "blink_at_ms": int(b_ev.t_closed_ms),
                "blink_range_ms": [int(b_ev.t_open1_ms), int(b_ev.t_open2_ms)],
                "turn_at_ms": int(t_ev.t_peak_ms),
                "turn_range_ms": [int(t_ev.t_fwd_ms), int(t_ev.t_center_ms)],
                "yaw_excursion": round(t_ev.peak_excursion, 4),
                "eye_drop_ratio": round(b_ev.drop_ratio, 4),
                "median_sharpness": round(median_sharpness, 2),
            },
        )

    def _extract_sampled_video_frames(
        self, video_bytes: bytes, mime_type: str
    ) -> list[tuple[int, np.ndarray]]:
        if not video_bytes or len(video_bytes) < 512:
            return []

        base_mime = (mime_type or "").split(";")[0].strip().lower()
        suffix = ".webm" if ("webm" in base_mime or video_bytes[:4] == b"\x1a\x45\xdf\xa3") else ".mp4"
        tmp_path = None
        cap = None
        all_frames: list[tuple[int, np.ndarray]] = []
        try:
            with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tf:
                tf.write(video_bytes)
                tmp_path = tf.name

            cap = cv2.VideoCapture(tmp_path)
            if not cap.isOpened():
                return []

            fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
            if not (1.0 <= fps <= 120.0):
                fps = 15.0

            idx = 0
            while len(all_frames) < 360:
                ok, frame = cap.read()
                if not ok or frame is None:
                    break
                pos_ms = float(cap.get(cv2.CAP_PROP_POS_MSEC) or 0.0)
                if pos_ms <= 0.0 and idx > 0:
                    pos_ms = (idx / fps) * 1000.0
                fh, fw = frame.shape[:2]
                if max(fh, fw) > 640:
                    scale = 640.0 / float(max(fh, fw))
                    frame = cv2.resize(
                        frame,
                        (max(1, int(fw * scale)), max(1, int(fh * scale))),
                        interpolation=cv2.INTER_AREA,
                    )
                all_frames.append((int(round(pos_ms)), frame))
                idx += 1
        except Exception as exc:
            logger.warning("selfie_video_decode_error", error=str(exc))
            return []
        finally:
            if cap is not None:
                cap.release()
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass

        if len(all_frames) <= MAX_SAMPLED_FRAMES:
            return all_frames

        indices = np.linspace(0, len(all_frames) - 1, num=MAX_SAMPLED_FRAMES, dtype=int)
        return [all_frames[int(i)] for i in indices]

    def _measure_eye_openness(
        self,
        bgr: np.ndarray,
        re_pt: tuple[float, float],
        le_pt: tuple[float, float],
        iod: float,
    ) -> tuple[float, float]:
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        h, w = gray.shape
        hw = max(6, int(iod * 0.22))
        hh = max(4, int(iod * 0.14))
        scores: list[float] = []
        for ex, ey in (re_pt, le_pt):
            x1 = max(0, int(ex) - hw)
            y1 = max(0, int(ey) - hh)
            x2 = min(w, int(ex) + hw)
            y2 = min(h, int(ey) + hh)
            if x2 <= x1 or y2 <= y1:
                scores.append(0.0)
                continue
            patch = gray[y1:y2, x1:x2]
            std_norm = float(np.std(patch)) / 255.0
            med = float(np.median(patch))
            dark_frac = float(np.mean(patch < med - 18.0))
            gy = cv2.Sobel(patch, cv2.CV_32F, 0, 1, ksize=3)
            v_grad = float(np.mean(np.abs(gy))) / 255.0
            scores.append(0.45 * std_norm + 0.30 * dark_frac + 0.25 * v_grad)
        return scores[0], scores[1]

    def _detect_blink_events(
        self,
        valid_frames: list[dict[str, Any]],
        *,
        delta_yaws: list[float],
        baseline_l: float,
        baseline_r: float,
    ) -> list[_BlinkEvent]:
        if baseline_l < 0.04 or baseline_r < 0.04:
            return []

        events: list[_BlinkEvent] = []
        n = len(valid_frames)
        # Scan open -> closed -> open across near-frontal frames
        for i_open1 in range(n - 2):
            if abs(delta_yaws[i_open1]) > 0.14:
                continue
            r1 = valid_frames[i_open1]["eye_l"] / baseline_l
            l1 = valid_frames[i_open1]["eye_r"] / baseline_r
            if r1 < 0.83 or l1 < 0.83:
                continue

            # Locate closed trough shortly after i_open1
            min_idx = -1
            min_mean = 999.0
            for i_mid in range(i_open1 + 1, min(n - 1, i_open1 + 14)):
                if abs(delta_yaws[i_mid]) > 0.14:
                    continue
                if valid_frames[i_mid]["t_ms"] - valid_frames[i_open1]["t_ms"] > 2400:
                    break
                rm = valid_frames[i_mid]["eye_l"] / baseline_l
                lm = valid_frames[i_mid]["eye_r"] / baseline_r
                mean_r = (rm + lm) / 2.0
                if rm <= 0.78 and lm <= 0.78 and mean_r <= 0.73:
                    if mean_r < min_mean:
                        min_mean = mean_r
                        min_idx = i_mid

            if min_idx == -1:
                continue

            # Locate reopen frame shortly after min_idx
            for i_open2 in range(min_idx + 1, min(n, min_idx + 14)):
                if valid_frames[i_open2]["t_ms"] - valid_frames[i_open1]["t_ms"] > 3500:
                    break
                if abs(delta_yaws[i_open2]) > 0.14:
                    continue
                r2 = valid_frames[i_open2]["eye_l"] / baseline_l
                l2 = valid_frames[i_open2]["eye_r"] / baseline_r
                if r2 >= 0.83 and l2 >= 0.83:
                    events.append(
                        _BlinkEvent(
                            open1_idx=i_open1,
                            closed_idx=min_idx,
                            open2_idx=i_open2,
                            t_open1_ms=valid_frames[i_open1]["t_ms"],
                            t_closed_ms=valid_frames[min_idx]["t_ms"],
                            t_open2_ms=valid_frames[i_open2]["t_ms"],
                            drop_ratio=max(0.0, 1.0 - min_mean),
                        )
                    )
                    break

        return events

    def _detect_turn_events(
        self,
        valid_frames: list[dict[str, Any]],
        *,
        delta_yaws: list[float],
        direction: str,
    ) -> tuple[list[_TurnEvent], bool]:
        sign = 1.0 if direction == "LEFT" else -1.0
        n = len(valid_frames)
        events: list[_TurnEvent] = []
        saw_peak_without_return = False

        for j_fwd in range(n - 2):
            if abs(delta_yaws[j_fwd]) > CENTER_YAW_TOLERANCE:
                continue
            best_peak_idx = -1
            best_exc = 0.0
            for j_mid in range(j_fwd + 1, n - 1):
                exc = delta_yaws[j_mid] * sign
                if exc >= TURN_YAW_THRESHOLD:
                    saw_peak_without_return = True
                    if exc > best_exc:
                        best_exc = exc
                        best_peak_idx = j_mid
                elif best_peak_idx != -1 and abs(delta_yaws[j_mid]) <= CENTER_YAW_TOLERANCE:
                    events.append(
                        _TurnEvent(
                            fwd_idx=j_fwd,
                            peak_idx=best_peak_idx,
                            center_idx=j_mid,
                            t_fwd_ms=valid_frames[j_fwd]["t_ms"],
                            t_peak_ms=valid_frames[best_peak_idx]["t_ms"],
                            t_center_ms=valid_frames[j_mid]["t_ms"],
                            peak_excursion=best_exc,
                        )
                    )
                    break

            # Also check final frame as return center
            if best_peak_idx != -1 and not events and abs(delta_yaws[-1]) <= CENTER_YAW_TOLERANCE and n - 1 > best_peak_idx:
                events.append(
                    _TurnEvent(
                        fwd_idx=j_fwd,
                        peak_idx=best_peak_idx,
                        center_idx=n - 1,
                        t_fwd_ms=valid_frames[j_fwd]["t_ms"],
                        t_peak_ms=valid_frames[best_peak_idx]["t_ms"],
                        t_center_ms=valid_frames[-1]["t_ms"],
                        peak_excursion=best_exc,
                    )
                )

        return events, saw_peak_without_return or bool(events)

    async def verify_frames(
        self,
        *,
        frames_bytes: list[bytes],
        challenge_type: str,
        expected_challenge_type: str | None = None,
        session_expires_at: datetime | None = None,
    ) -> LivenessResult:
        """Legacy compatibility helper."""
        return LivenessResult(
            passed=False,
            status="INCONCLUSIVE",
            confidence=0.0,
            challenge_type=challenge_type,
            error="Please submit a continuous live verification video clip.",
        )


_liveness_instance: ServerMultiFrameLivenessProvider | None = None


def get_liveness_service() -> ServerMultiFrameLivenessProvider:
    global _liveness_instance
    if _liveness_instance is None:
        _liveness_instance = ServerMultiFrameLivenessProvider()
    return _liveness_instance


def reset_liveness_service() -> None:
    global _liveness_instance
    _liveness_instance = None
