"""sts.py —— 5 次起坐：状态机计数 + 分段计时 + 评分

数据流
    髋部归一化 y 序列 (+ 时间轴)
      -> fill_and_smooth          去离群点 / 插值 / 中值滤波
      -> detect_events            迟滞 + 最短持续时间状态机，输出 sit/stand 切换
      -> first_stable_sit         跳过开头「站着整理设备」的假动作
      -> precise_stand_frames     把每次站起精确到「第一次越过站立阈值」的帧
      -> total_seconds            首末站直时间差
      -> score                    0-4 分

口径（NOTES.md 第 10 节，两条都是踩过坑才定下来的）
    计数：必须从第一段「持续 >= 1 秒的坐稳」之后开始数。
    计时：起点 = 第 1 次站直帧，终点 = 第 5 次站直帧。
    另有一套 compare_stopwatch.measure 的口径（起点取起身前最后一个坐姿帧、
    终点取第 5 次站直前第一次越过站立阈值），保留在 `measure_stopwatch`
    里；两套口径都对外暴露，但**评分只认 run_sppb 那套**。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence

import numpy as np

from . import constants as C
from . import signals
from .landmarks import Keypoints, hip_mid_y

SIT = "sit"
STAND = "stand"


@dataclass(frozen=True)
class Event:
    """一次状态切换。frame 为帧下标，state 为切换后的状态。"""
    frame: int
    state: str


@dataclass
class STSSeries:
    """起坐分析的中间序列，保留全量数据方便画图和调试。"""
    t: np.ndarray
    hip_y_raw: np.ndarray          # 原始归一化髋高（NaN = 未检出）
    hip_y: np.ndarray              # 平滑后
    fps: float
    events: list[Event]
    stand_base: float              # 10% 分位
    sit_base: float                # 90% 分位
    th_sit: float
    th_stand: float


@dataclass
class STSResult:
    """5 次起坐的最终结果（可直接 json 化）。"""
    rep_frames: list[int] = field(default_factory=list)       # 5 次站直所在帧
    rep_times: list[float] = field(default_factory=list)      # 对应秒数
    total_seconds: float = 0.0
    score: int = 0
    stand_count: int = 0            # 「稳定坐姿」之后识别出的站起次数（可能 > 5）
    events: list[Event] = field(default_factory=list)
    thresholds: dict = field(default_factory=dict)
    fps: float = 0.0

    def as_dict(self) -> dict:
        return {
            "rep_frames": [int(f) for f in self.rep_frames],
            "rep_times": [round(float(t), 3) for t in self.rep_times],
            "total_seconds": round(float(self.total_seconds), 3),
            "score": int(self.score),
            "stand_count": int(self.stand_count),
            "events": [{"frame": int(e.frame), "state": e.state} for e in self.events],
            "thresholds": {k: round(float(v), 6) for k, v in self.thresholds.items()},
            "fps": round(float(self.fps), 3),
        }


class STSError(Exception):
    """起坐分析失败（原实现是 raise SystemExit(中文原因)）。"""


# ---------------------------------------------------------------------------
# 1. 取序列
# ---------------------------------------------------------------------------
def hip_series_from_frames(frames) -> tuple[np.ndarray, np.ndarray]:
    """从 PoseFrame 列表抽 (t, 髋高 y)。未检出人的帧记 NaN。"""
    ts, ys = [], []
    for fr in frames:
        ts.append(fr.t)
        ys.append(float("nan") if fr.keypoints is None else hip_mid_y(fr.keypoints))
    return np.array(ts, dtype=float), np.array(ys, dtype=float)


def fps_from_times(t: np.ndarray, fallback: float = C.DEFAULT_VIDEO_FPS) -> float:
    """用时间轴中位间隔反推帧率。出处 run_sppb.py:84 / count_sts.py:115。"""
    if len(t) < 2:
        return fallback
    d = np.diff(t)
    med = float(np.median(d))
    return 1.0 / med if med > 0 else fallback


# ---------------------------------------------------------------------------
# 2. 状态机
# ---------------------------------------------------------------------------
def detect_events(y, fps: float, min_hold: float = C.MIN_HOLD_SEC) -> tuple[list[Event], float, float]:
    """迟滞 + 最短持续时间状态机。出处 count_sts.py:60-100。

    返回 (events, stand_base, sit_base)。幅度过小时返回空列表。
    events[0] 是对首帧状态的**猜测**，不能当证据（见 first_stable_sit）。
    """
    y = np.asarray(y, dtype=float)
    stand_base, sit_base = signals.percentile_build(y)
    span = sit_base - stand_base
    if span < C.MIN_HIP_SPAN:
        return [], stand_base, sit_base

    th_sit, th_stand = signals.hysteresis_thresholds(y)
    min_frames = max(C.MIN_HOLD_FRAMES_MIN, int(min_hold * fps))

    state = SIT if y[0] > (th_sit + th_stand) / 2 else STAND
    events = [Event(0, state)]
    pending, count = None, 0

    for i, v in enumerate(y):
        if v > th_sit:
            target = SIT
        elif v < th_stand:
            target = STAND
        else:
            pending, count = None, 0
            continue

        if target == state:
            pending, count = None, 0
            continue

        if pending == target:
            count += 1
        else:
            pending, count = target, 1

        if count >= min_frames:
            state = target
            events.append(Event(i, state))
            pending, count = None, 0

    return events, stand_base, sit_base


def first_stable_sit(events: Sequence[Event], t, min_dur: float = C.STABLE_SIT_MIN_SEC):
    """找到第一段「持续 >= min_dur 秒的坐姿」，返回它在 events 里的下标。

    从 k=1 开始扫描：events[0] 是程序对首帧的猜测，不能当证据
    （NOTES.md 第 10 节第 2 条）。出处 compare_stopwatch.py:30-36。
    """
    for k in range(1, len(events) - 1):
        f, s = events[k].frame, events[k].state
        if s == SIT and t[events[k + 1].frame] - t[f] >= min_dur:
            return k
    return None


def stands_after(events: Sequence[Event], k: int) -> list[int]:
    """稳定坐姿之后的所有站起帧。"""
    return [e.frame for e in events[k + 1:] if e.state == STAND]


def precise_stand_frames(y, stands: Sequence[int],
                         th_stand: float,
                         back: int = C.PRECISE_BACKTRACK_FRAMES) -> list[int]:
    """把每次站起回溯到「第一次越过站立阈值」的帧。

    出处 run_sppb.py:97-101。窗口是 [f-back, f]，从前往后找第一个 y < th_stand。
    """
    def precise(f):
        for m in range(max(0, f - back), f + 1):
            if y[m] < th_stand:
                return m
        return f

    return [precise(f) for f in stands]


# ---------------------------------------------------------------------------
# 3. 计时与评分
# ---------------------------------------------------------------------------
def total_seconds(t, frames: Sequence[int], need: int = C.STS_TARGET_REPS) -> float:
    """首末站直时间差。需要至少 need 次。"""
    if len(frames) < need:
        raise STSError(f"只数到 {len(frames)} 次站起，不够 {need} 次")
    if need == 1:
        return 0.0
    return float(t[frames[need - 1]] - t[frames[0]])


def score(seconds: float) -> int:
    """5 次起坐单项 0-4 分。出处 run_sppb.py:30-38。"""
    return C.score_rule(C.STS_SCORE_TABLE, float(seconds))


def score_band(score_value: int) -> str:
    """给报告用的区间文字（与 run_sppb.py:121 的文案一致）。"""
    return {4: "<= 11.19s", 3: "11.2 - 13.6s", 2: "13.7 - 16.6s", 1: ">= 16.7s"}[score_value]


# ---------------------------------------------------------------------------
# 4. 两个入口
# ---------------------------------------------------------------------------
def build_series(t, hip_y_raw) -> STSSeries:
    """原始髋高 -> 平滑序列 + 事件。供 UI 画图 / 调试用。"""
    t = np.asarray(t, dtype=float)
    y_raw = np.asarray(hip_y_raw, dtype=float)
    y = signals.fill_and_smooth(y_raw)
    if y is None:
        raise STSError("有效帧太少，无法分析")
    fps = fps_from_times(t)
    events, stand_base, sit_base = detect_events(y, fps)
    th_sit, th_stand = signals.hysteresis_thresholds(y)
    return STSSeries(t=t, hip_y_raw=y_raw, hip_y=y, fps=fps, events=events,
                     stand_base=stand_base, sit_base=sit_base,
                     th_sit=th_sit, th_stand=th_stand)


def analyze_series(t, hip_y_raw) -> STSResult:
    """run_sppb.analyze 的等价实现（按时序参数 t 和髋高序列 y）。

    失败抛 STSError（原因文字与原 SystemExit 文案一致）。
    """
    s = build_series(t, hip_y_raw)
    k = first_stable_sit(s.events, s.t)
    if k is None:
        raise STSError("没找到稳定的坐姿段，确认视频里有没有完整坐下")
    stands = stands_after(s.events, k)
    if len(stands) < C.STS_TARGET_REPS:
        raise STSError(f"只数到 {len(stands)} 次站起，不够 {C.STS_TARGET_REPS} 次")

    frames = precise_stand_frames(s.hip_y, stands[:C.STS_TARGET_REPS], s.th_stand)
    total = total_seconds(s.t, frames)
    return STSResult(
        rep_frames=frames,
        rep_times=[float(s.t[f]) for f in frames],
        total_seconds=total,
        score=score(total),
        stand_count=len(stands),
        events=s.events,
        thresholds={"stand_base": s.stand_base, "sit_base": s.sit_base,
                    "th_sit": s.th_sit, "th_stand": s.th_stand},
        fps=s.fps,
    )


def analyze_frames(frames) -> tuple[STSResult, STSSeries]:
    """从帧来源的帧列表直接算（PC 与安卓共用这条路径）。"""
    t, y = hip_series_from_frames(frames)
    series = build_series(t, y)
    result = analyze_series(t, y)
    return result, series


def measure_stopwatch(t, y, events) -> tuple[float | None, int, list[int]]:
    """compare_stopwatch.measure 的口径，保留用于和秒表对照。

    起点：第 1 次站起之前，髋高还停在坐下阈值以上的最后一个时刻；
    终点：第 5 次站起之前，第一次越过站立阈值再往后的那一帧。
    出处 compare_stopwatch.py:39-60（原样搬运，不改边界）。
    """
    y = np.asarray(y, dtype=float)
    k = first_stable_sit(events, t)
    if k is None:
        return None, 0, []

    stands = stands_after(events, k)
    if len(stands) < C.STS_TARGET_REPS:
        return None, len(stands), stands

    th_sit, th_stand = signals.hysteresis_thresholds(y)

    i = stands[0]
    while i > 0 and y[i] < th_sit:
        i -= 1
    t_start = t[i]

    j = stands[4]
    while j > 0 and y[j] < th_stand:
        j -= 1
    t_end = t[min(j + 1, len(t) - 1)]

    return float(t_end - t_start), len(stands), stands


def hip_y_series_from_keypoints(keypoints: Sequence[Keypoints | None]) -> np.ndarray:
    """便捷函数：一串 Keypoints -> 髋高序列（NaN 表示未检出）。"""
    return np.array([float("nan") if kp is None else hip_mid_y(kp) for kp in keypoints])
