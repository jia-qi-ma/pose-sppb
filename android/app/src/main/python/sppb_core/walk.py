"""walk.py —— 4 米步速：标线 -> 过线 -> 计时 -> 速度 -> 评分

【标线是人工标定的，算法不找线】
    x_from / x_to 是操作者在地上的两条胶带位置，换算成视频里的**像素 x**。
    标定方法见 NOTES.md：录一段「已知站在起点/终点」的画面，读髋部横向像素。
    算法只负责「髋部什么时候越过这两条 x」。

【起点为什么要从最右位置之后开始找】
    受试者常常先从左往右走到起点再折返。朴素地「第一次 x < x_from」会把
    走向起点的那次过线当成出发，把时间算短一倍。原实现的处理是：
    先找髋部 x 的全局最大值（最右侧），只在它之后搜索第一次 x < x_from。
    这是**机位在受试者右侧、人向左走**这一构图下的假设，写在文档的坑里。
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import constants as C
from . import signals
from .landmarks import hip_mid_px


@dataclass(frozen=True)
class WalkLine:
    """标线。x_from 是出发线，x_to 是终点线（像素 x，原图坐标系）。"""
    x_from: float
    x_to: float
    dist_m: float = C.WALK_DISTANCE_M

    def as_dict(self) -> dict:
        return {"x_from": float(self.x_from), "x_to": float(self.x_to),
                "dist_m": float(self.dist_m)}


@dataclass
class WalkResult:
    """4 米步速结果。

    【已知缺陷，原样保留】起点线与终点线重合（或 t_from == t_to）时
    duration = 0，速度按 IEEE 语义为 inf。原脚本在 samples 里的
    VID_20261201_211159 上就是这个情况（两条标线都取 1775/151 时
    t_from == t_to），为了 A/B 一致，这里**不修**。
    """
    duration: float = 0.0          # 秒
    speed: float = 0.0             # m/s
    score: int = 0
    t_from: float = 0.0
    t_to: float = 0.0
    frames: int = 0
    lines: WalkLine | None = None

    def as_dict(self) -> dict:
        return {
            "duration": _json_float(self.duration),
            "speed": _json_float(self.speed),
            "score": int(self.score),
            "t_from": round(float(self.t_from), 3),
            "t_to": round(float(self.t_to), 3),
            "frames": int(self.frames),
            "lines": self.lines.as_dict() if self.lines else None,
        }


def _json_float(v: float) -> float | str:
    """inf / nan 不是合法 JSON，序列化成字符串，读的一方要按字面处理。"""
    v = float(v)
    if v != v:
        return "NaN"
    if v == float("inf"):
        return "Infinity"
    if v == float("-inf"):
        return "-Infinity"
    return round(v, 4)


@dataclass
class WalkSeries:
    t: np.ndarray
    xs: np.ndarray
    hip_x_raw: np.ndarray


class WalkError(Exception):
    """没找到过线时刻（原实现返回 None）。"""


# ---------------------------------------------------------------------------
# 1. 序列
# ---------------------------------------------------------------------------
def hips_x_series(frames, w: int) -> tuple[np.ndarray, np.ndarray]:
    """抽 (t, 髋中点像素 x)。未检出的帧整行跳过（与原实现一致）。"""
    ts, xs = [], []
    for fr in frames:
        if fr.keypoints is None:
            continue
        x, _ = hip_mid_px(fr.keypoints, w, 1)
        ts.append(fr.t)
        xs.append(x)
    return np.array(ts, dtype=float), np.array(xs, dtype=float)


def build_series(frames, w: int) -> WalkSeries:
    t, xs = hips_x_series(frames, w)
    if len(t) == 0:
        raise WalkError("没有有效帧")
    smooth = signals.median_filter_edge(xs, C.WALK_SMOOTH_K)
    return WalkSeries(t=t, xs=smooth, hip_x_raw=xs)


# ---------------------------------------------------------------------------
# 2. 过线判定
# ---------------------------------------------------------------------------
def crossing_times(t, xs, lines: WalkLine) -> tuple[float, float]:
    """起点、终点过线时刻。出处 sppb_report.py:110-121 / walk_cross.py。

    1) imax = argmax(xs) 之后，第一次 xs < lines.x_from 记为出发；
    2) 从 t_from 那一帧开始（searchsorted，含该帧），第一次 xs < lines.x_to 记为到达。
    """
    t = np.asarray(t, dtype=float)
    xs = np.asarray(xs, dtype=float)
    imax = int(np.argmax(xs))
    t_from = t_to = None
    for i in range(imax, len(t)):
        if xs[i] < lines.x_from:
            t_from = float(t[i])
            break
    if t_from is not None:
        for i in range(int(np.searchsorted(t, t_from)), len(t)):
            if xs[i] < lines.x_to:
                t_to = float(t[i])
                break
    if t_from is None or t_to is None:
        raise WalkError("髋部没有越过两条标线，检查标线位置或视频人次")
    return t_from, t_to


def speed(dist_m: float, duration: float) -> float:
    """速度 = 距离 / 时间。duration 为 0 时按 numpy 语义返回 inf。"""
    with np.errstate(divide="ignore"):
        return float(np.float64(dist_m) / np.float64(duration))


def score(seconds: float) -> int:
    """4 米步速评分。出处 sppb_report.py:67-74（第一档是严格小于）。"""
    return C.score_rule(C.WALK_SCORE_TABLE, float(seconds))


def score_band(score_value: int) -> str:
    return {4: "< 4.83s", 3: "4.8 - 6.2s", 2: "6.2 - 8.7s", 1: "> 8.7s"}[score_value]


# ---------------------------------------------------------------------------
# 3. 入口
# ---------------------------------------------------------------------------
def measure(t, xs_smoothed, lines: WalkLine) -> WalkResult:
    t_from, t_to = crossing_times(t, xs_smoothed, lines)
    dur = t_to - t_from
    spd = speed(lines.dist_m, dur)
    return WalkResult(duration=dur, speed=spd, score=score(dur),
                      t_from=t_from, t_to=t_to, frames=len(t), lines=lines)


def analyze_frames(frames, w: int, lines: WalkLine) -> tuple[WalkResult, WalkSeries]:
    """帧列表 -> 4 米步速结果。PC 与安卓共用。"""
    series = build_series(frames, w)
    result = measure(series.t, series.xs, lines)
    return result, series
