"""Sensor-time analysis for Android and offline validation.

Existing PC entry points stay available for historical comparisons. Filtering is
performed on small scalar signals only. Never synthesize missing poses across a
long pause, and return event times and indices on the actual source timeline.
"""
from __future__ import annotations

import numpy as np

from . import balance, constants as C, signals, sts, walk
from .landmarks import HIP_Y_VALID_MAX

# Engineering limits, not clinical cut-offs. The original windows are defined
# at 30 Hz. At >0.5 s between observations we cannot confirm uninterrupted motion.
MAX_GAP = 0.5
MIN_FPS = 4.9  # small allowance for sensor rounding at 5 Hz
WARN_FPS = 12.0
REF = C.DEFAULT_VIDEO_FPS


def rate(times):
    t = np.asarray(times, dtype=float)
    dt = np.diff(t)
    if not len(dt) or not np.isfinite(t).all() or np.any(dt <= 0):
        raise ValueError("有效时间戳不足或重复，请重新采集")
    fps = 1.0 / float(np.median(dt))
    if fps < MIN_FPS:
        raise ValueError("有效帧率低于约 5 帧/秒，无法可靠计时，请重新采集")
    return fps


def _runs(t, valid):
    """Continuous runs of usable source indices. Leading/trailing misses are ignored."""
    idx = np.flatnonzero(valid)
    if len(idx):
        yield from np.split(idx, np.flatnonzero(np.diff(t[idx]) > MAX_GAP) + 1)


def _grid(t):
    # Size is bounded by observations per run, not by an untrusted absolute timestamp.
    n = int(round((t[-1] - t[0]) * REF))
    return np.linspace(t[0], t[-1], max(2, n + 1))


def _nearest(t, samples):
    hi = np.searchsorted(t, samples).clip(1, len(t) - 1)
    return np.where(samples - t[hi - 1] <= t[hi] - samples, hi - 1, hi)


def _sufficient(t):
    return len(t) >= 3 and (len(t) - 1) >= MIN_FPS * (t[-1] - t[0])


def chair_series(times, hip_y):
    """Retain the project's first-to-fifth standing interval and original score bands."""
    t = np.asarray(times, dtype=float)
    y = np.asarray(hip_y, dtype=float)
    fps = rate(t)
    good = np.isfinite(y) & (y > 0) & (y < HIP_Y_VALID_MAX)
    longest = 0
    for idx in _runs(t, good):
        if len(idx) < C.MIN_VALID_FRAMES or not _sufficient(t[idx]):
            continue
        cleaned = signals.drop_outliers(y[idx])
        for keep in _runs(t[idx], np.isfinite(cleaned)):
            obs = idx[keep]
            if len(obs) < C.MIN_VALID_FRAMES or not _sufficient(t[obs]):
                continue
            grid = _grid(t[obs])
            smooth = signals.median_filter_edge(np.interp(grid, t[obs], y[obs]), C.SMOOTH_K)
            events, high, low = sts.detect_events(smooth, REF)
            if not events:
                continue
            sit, stand = signals.hysteresis_thresholds(smooth)
            # The countdown can end while the subject is already seated. Confirm
            # that initial state from observed frames instead of relying on frame 0.
            k = sts.first_stable_sit(events, grid)
            if (len(events) > 1 and events[0].state == sts.SIT and t[obs[0]] - t[0] <= MAX_GAP and
                    (k is None or len(sts.stands_after(events, k)) < C.STS_TARGET_REPS)):
                initial = obs[t[obs] < grid[events[1].frame]]
                seated = initial[y[initial] >= sit]
                if len(seated) >= 2 and t[seated[-1]] - t[seated[0]] >= 0.15:
                    k = 0
            if k is None:
                continue
            rises = sts.stands_after(events, k)
            longest = max(longest, len(rises))
            if len(rises) < C.STS_TARGET_REPS:
                continue
            positions = sts.precise_stand_frames(smooth, rises[:C.STS_TARGET_REPS], stand)
            source = obs[_nearest(t[obs], grid)]
            reps = [int(source[i]) for i in positions]
            if not all(b > a for a, b in zip(reps, reps[1:])):
                continue
            duration = sts.total_seconds(t, reps)
            return sts.STSResult(
                rep_frames=reps, rep_times=[float(t[i]) for i in reps],
                total_seconds=duration, score=sts.score(duration), stand_count=len(rises),
                events=[sts.Event(int(source[e.frame]), e.state) for e in events],
                thresholds=dict(stand_base=high, sit_base=low, th_sit=sit, th_stand=stand), fps=fps)
    raise sts.STSError(f"连续画面中只确认了 {longest} 次站起，请从坐稳开始，完整拍摄 5 次起坐")


def gait(frames, width, lines, *, allow_estimate=False):
    """Find one continuous right-to-left traversal. Never count an off-screen wait."""
    t, x = walk.hips_x_series(frames, width)
    if lines is None or not lines.x_from > lines.x_to:
        raise walk.WalkError("请先按行走方向标定起点和终点")
    for idx in _runs(t, np.isfinite(x)):
        times = t[idx]
        if not _sufficient(times):
            continue
        grid = _grid(times)
        smoothed = signals.median_filter_edge(np.interp(grid, times, x[idx]), C.WALK_SMOOTH_K)
        xs = np.interp(times, grid, smoothed)
        # The last point on the start side before crossing wins. If someone
        # returns to the phone after the finish, do not restart the timer.
        start = None
        estimated = False
        for i, value in enumerate(xs):
            if value >= lines.x_from:
                start = None
                estimated = False
                continue
            if start is None:
                if i and xs[i - 1] >= lines.x_from:
                    start = i
                elif i == 0 and allow_estimate and value >= lines.x_from - min(
                        .04 * width, .08 * (lines.x_from - lines.x_to)):
                    start = i
                    estimated = True
                else:
                    continue
            if value >= lines.x_to:
                continue
            if i - start < 2 or not _sufficient(times[start:i+1]):
                break
            duration = float(times[i] - times[start])
            result = walk.WalkResult(duration=duration, speed=walk.speed(lines.dist_m, duration),
                                     score=walk.score(duration), t_from=float(times[start]),
                                     t_to=float(times[i]), frames=len(t), lines=lines)
            return result, estimated
    raise walk.WalkError("未连续拍到髋部通过起点和终点，请从起点线外开始，保持全程入镜")


def balance_frames(frames, width, height):
    """Time-weighted voting on labels. Never join holds over a detection gap."""
    t = np.array([f.t for f in frames])
    fps = rate(t)
    labels = balance.vote_labels(frames, width, height)
    valid = [label in balance.POSES for label in labels]
    segs, counts = [], {}
    usable = False
    for idx in _runs(t, valid):
        tt = t[idx]
        if not _sufficient(tt) or tt[-1] - tt[0] < C.BALANCE_SEG_MIN_SEC:
            continue
        usable = True
        grid = _grid(tt)
        sampled = [labels[i] for i in idx[_nearest(tt, grid)]]
        votes = balance.smooth_votes(sampled)
        raw = [(float(t[i]), labels[i]) for i in idx]
        for seg in balance.segments(grid, votes):
            a, b = balance.refine_bounds(raw, seg)
            segs.append(balance.Segment(a, b, seg.label))
        for i in _nearest(grid, tt):
            k = votes[i]
            counts[k] = counts.get(k, 0) + 1
    if not usable:
        raise ValueError("缺少连续、清晰的双脚画面，请调整机位后重拍")
    score, detail = balance.balance_score(balance.best_holds(segs))
    return balance.BalanceResult(score, detail, segs, counts, fps)
