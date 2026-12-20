"""Five chair rises, timed from visible first movement to the fifth upright posture.

No grade, label, age or camera-specific calibration is an input. This is a
conservative 2D estimate. A failed observation is never interpreted as inability.
"""
from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np

from . import adaptive, constants as C, sts
from .landmarks import (HIP_Y_VALID_MAX, LEFT_ANKLE, RIGHT_ANKLE, LEFT_KNEE, RIGHT_KNEE,
                        LEFT_SHOULDER, RIGHT_SHOULDER, LEFT_HIP, RIGHT_HIP)

TIMING = "rise-to-upright-v1"
# Engineering checks for one fixed camera. These are not clinical cut-offs.
REFERENCE_HEIGHT = .70
VISIBLE = .35
EDGE_FRACTION = .10
MAX_ENDPOINT_SEARCH = 1.5
POSE_WINDOW = .24
MIN_KNEE_CHANGE = .02
MIN_TRUNK_CHANGE = .05


class ChairReview(sts.STSError):
    """Insufficient observations or inconclusive movement, not an automatic zero."""

    def __init__(self, reason: str, message: str):
        self.reason = reason
        caption = "画面不足" if reason == "capture" else "动作待复核"
        super().__init__(f"{caption}：{message}")


@dataclass(frozen=True)
class Tracks:
    hip: np.ndarray
    shoulder: np.ndarray
    knee: np.ndarray
    ankle: np.ndarray
    nose: np.ndarray

    def sample(self, step, offset=0):
        return Tracks(*(v[offset::step] for v in
                        (self.hip, self.shoulder, self.knee, self.ankle, self.nose)))


@dataclass
class ChairResult(sts.STSResult):
    onset: float = 0.0
    height: float = 0.0

    def as_dict(self):
        return {**super().as_dict(), "timing": TIMING, "onset": round(self.onset, 3),
                "upright": round(self.rep_times[-1], 3), "body_height": round(self.height, 4)}


def extract(frames):
    """Only keep the five vertical traces needed for the checks."""
    data = np.full((5, len(frames)), np.nan)
    for i, fr in enumerate(frames):
        kp = fr.keypoints
        if kp is None:
            continue

        def y(j):
            p = kp[j]
            return p.y if p.visibility >= VISIBLE and 0 < p.y < HIP_Y_VALID_MAX else math.nan

        def either(a, b):
            pair = [v for v in (y(a), y(b)) if math.isfinite(v)]
            return sum(pair) / len(pair) if pair else math.nan

        data[:, i] = ((y(LEFT_HIP) + y(RIGHT_HIP)) / 2, either(LEFT_SHOULDER, RIGHT_SHOULDER),
                      either(LEFT_KNEE, RIGHT_KNEE), either(LEFT_ANKLE, RIGHT_ANKLE), y(0))
    return Tracks(*data)


def _median(values):
    valid = values[np.isfinite(values)]
    if len(valid) < 2:
        raise ChairReview("capture", "膝部、肩部或脚踝被遮挡，请让全身持续入镜")
    return float(np.median(valid))


def analyze(times, tracks: Tracks) -> ChairResult:
    t = np.asarray(times, dtype=float)
    adaptive.rate(t)
    y = tracks.hip
    if any(v.shape != t.shape for v in (y, tracks.shoulder, tracks.knee, tracks.ankle, tracks.nose)):
        raise ValueError("关键点和时间轴长度不一致")
    heights = tracks.ankle - tracks.nose
    heights = heights[np.isfinite(heights) & (heights > 0)]
    good = np.flatnonzero(np.isfinite(y))
    if len(heights) < C.MIN_VALID_FRAMES or len(good) < C.MIN_VALID_FRAMES:
        raise ChairReview("capture", "无法确认人体大小或髋部位置，请拍全头部、膝盖和双脚")
    height = float(np.percentile(heights, 90))
    if height < .10:
        raise ChairReview("capture", "画面中的人太小，请调整机位后重拍")
    scaled = .5 + (y - np.median(y[good])) * (REFERENCE_HEIGHT / height)
    try:
        candidate = adaptive.chair_series(t, scaled)
    except sts.STSError as exc:
        if len(good) < len(t) * C.DETECT_FATAL or np.any(np.diff(t[good]) > adaptive.MAX_GAP):
            raise ChairReview("capture", "髋部检出中断，无法确认连续的 5 次起立") from exc
        raise ChairReview("motion", "未确认 5 次完整起立，请人工核对次数、动作和是否借力") from exc

    high = candidate.thresholds["stand_base"]
    low = candidate.thresholds["sit_base"]
    span = low - high
    first = candidate.rep_frames[0]
    fifth = candidate.rep_frames[-1]

    def boundary(anchor, step):
        i = anchor
        while 0 <= i < len(t) and abs(t[i] - t[anchor]) <= MAX_ENDPOINT_SEARCH:
            if not np.isfinite(scaled[i]) or (i != anchor and abs(t[i] - t[i-step]) > adaptive.MAX_GAP):
                raise ChairReview("capture", "起身或站直的关键时刻缺帧，无法可靠计时")
            if step < 0 and scaled[i] >= low - span * EDGE_FRACTION:
                return i
            if step > 0 and scaled[i] <= high + span * EDGE_FRACTION:
                return i
            i += step
        raise ChairReview("motion", "未确认首次起身或第 5 次站直，请人工复核完整动作")

    start = boundary(first, -1)
    end = boundary(fifth, 1)
    # Both cues are relative. Translating the whole image (e.g. moving the
    # camera) cannot by itself create a thigh extension or a rising torso.
    leg = tracks.knee - tracks.hip
    torso = tracks.ankle - tracks.shoulder
    reps = []
    for number, anchor in enumerate(candidate.rep_frames):
        previous = reps[-1] if reps else -1
        following = candidate.rep_frames[number+1] if number+1 < C.STS_TARGET_REPS else len(t)
        lower = max(previous + 1, int(np.searchsorted(t, t[anchor]-MAX_ENDPOINT_SEARCH)))
        upper = min(following, int(np.searchsorted(t, t[anchor]+MAX_ENDPOINT_SEARCH, side="right")))
        seated = np.flatnonzero(scaled[lower:anchor] >= candidate.thresholds["th_sit"]) + lower
        standing = np.flatnonzero(scaled[anchor:upper] <= candidate.thresholds["th_stand"]) + anchor
        if not len(seated) or not len(standing):
            raise ChairReview("motion", f"第 {number+1} 次坐站转换不清楚，请人工复核")
        # Use the same near-upright threshold for all five observed event times.
        near = standing[scaled[standing] <= high + EDGE_FRACTION * span]
        up = int(near[0]) if len(near) else int(standing[0])
        if number == C.STS_TARGET_REPS - 1:
            up = end
        if up <= max(previous, start) or up >= following:
            raise ChairReview("motion", "无法分清相邻起立动作，请人工复核次数")
        down = int(seated[-1])
        # Inspect the local seated and standing plateaus, not a single jittery point.
        dt = max(POSE_WINDOW, 1.25 / candidate.fps)
        before = slice(max(lower,int(np.searchsorted(t,t[down]-dt))), down+1)
        after = slice(up, min(upper,int(np.searchsorted(t,t[up]+dt,side="right"))))
        if (_median(leg[after]) - _median(leg[before]) < MIN_KNEE_CHANGE * height or
                _median(torso[after]) - _median(torso[before]) < MIN_TRUNK_CHANGE * height):
            raise ChairReview("motion", f"第 {number+1} 次髋部、膝部与躯干变化不一致，请人工复核")
        reps.append(up)
    duration = round(float(t[end] - t[start]), 3)
    if duration <= 0:
        raise ChairReview("capture", "计时无效，请检查视频")
    return ChairResult(rep_frames=reps, rep_times=[float(t[i]) for i in reps],
                       total_seconds=duration, score=sts.score(duration),
                       stand_count=len(reps), events=candidate.events, thresholds=candidate.thresholds,
                       fps=candidate.fps, onset=float(t[start]), height=height)


def analyze_frames(frames):
    return analyze([f.t for f in frames], extract(frames))
