"""quality.py —— 质量校验（宁可拒绝分析，也不给一个看起来正常的错误分数）

检查项与判定（出处 quality_check.py:103-173，逐条对齐）
    通用   检出率 < 0.45 拒绝 / < 0.75 警告
           人体高度 < 260px 拒绝 / < 400px 警告
           踝关节可见度 < 0.40 拒绝 / < 0.60 警告
    平衡   脚长 < 55px 拒绝 / < 80px 警告
    起坐   髋高 5-95 分位跨度 < 0.08 拒绝（帧数 > 30 才查）
           状态机找不到稳定坐姿 -> 拒绝；站起 < 4 拒绝 / < 5 警告

三点值得注意（都保持原样，不修）：
  1. 阈值比较一律是「严格小于」，等于 0.75 / 400 / 80 都算通过。
  2. 起坐的动作完整性检查在内部异常时**降级成一条警告**，而不是让整份
     报告失败（quality_check.py:166-167）。
  3. total 是 CSV 行数，不是视频帧数；CSV 是逐帧落盘的，所以两者相等。
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Iterable, Sequence

import numpy as np

from . import constants as C
from . import signals
from . import sts
from .landmarks import angle3

REJECT = "拒绝"
WARN = "警告"
PASS = "通过"


@dataclass
class QualityMetrics:
    """与 quality_check.collect() 返回字典的键一一对应（hip_y/knee/times 用 ndarray）。"""
    total: int = 0
    hit: int = 0
    detect_ratio: float = 0.0
    fps: float = C.DEFAULT_VIDEO_FPS
    duration: float = 0.0
    body_h: float = 0.0
    foot_px: float = 0.0
    ankle_vis: float = 0.0
    hip_y: np.ndarray = field(default_factory=lambda: np.array([]))
    knee: np.ndarray = field(default_factory=lambda: np.array([]))
    times: np.ndarray = field(default_factory=lambda: np.array([]))

    def as_dict(self) -> dict:
        return {
            "total": int(self.total),
            "hit": int(self.hit),
            "detect_ratio": round(float(self.detect_ratio), 6),
            "fps": round(float(self.fps), 3),
            "duration": round(float(self.duration), 3),
            "body_h": round(float(self.body_h), 3),
            "foot_px": round(float(self.foot_px), 3),
            "ankle_vis": round(float(self.ankle_vis), 4),
            "hip_span": (round(signals.pctl_span(self.hip_y), 6)
                         if len(self.hip_y) else None),
        }


@dataclass
class QualityResult:
    level: str = PASS
    issues: list[str] = field(default_factory=list)
    cycles: int | None = None
    kind: str = ""

    @property
    def ok(self) -> bool:
        return self.level != REJECT

    def as_dict(self) -> dict:
        d = {"kind": self.kind, "level": self.level, "ok": self.ok,
             "issues": list(self.issues)}
        if self.cycles is not None:
            d["cycles"] = int(self.cycles)
        return d


# ---------------------------------------------------------------------------
# 1. 指标采集
# ---------------------------------------------------------------------------
def _num(row: dict, key: str) -> float:
    try:
        return float(row[key])
    except (KeyError, TypeError, ValueError):
        return float("nan")


def collect_from_rows(rows: Iterable[dict], w: int, h: int, fps: float) -> QualityMetrics:
    """从 CSV 宽表行算指标。出处 quality_check.py:71-112。

    纯数据版：不读文件、不碰 OpenCV。行里缺 t 或 p23_y 的那一行整行跳过
    （既不算进 hit，也不算进 times/hip_y）。
    """
    body_h: list[float] = []
    foot_px: list[float] = []
    ankle_vis: list[float] = []
    hip_y: list[float] = []
    knee: list[float] = []
    times: list[float] = []
    hit = 0

    total = 0
    for r in rows:
        total += 1
        t = _num(r, "t")
        if math.isnan(t) or math.isnan(_num(r, "p23_y")):
            continue
        hit += 1
        times.append(t)

        def pt(i: int) -> tuple[float, float]:
            return _num(r, f"p{i}_x") * w, _num(r, f"p{i}_y") * h

        head = pt(0)
        a_l, a_r = pt(27), pt(28)
        body_h.append(abs(a_l[1] - head[1]))

        h_l, h_r = pt(29), pt(30)
        t_l, t_r = pt(31), pt(32)
        foot_px.append((math.hypot(t_l[0] - h_l[0], t_l[1] - h_l[1]) +
                        math.hypot(t_r[0] - h_r[0], t_r[1] - h_r[1])) / 2)

        ankle_vis.append(min(_num(r, "p27_v"), _num(r, "p28_v")))
        hip_y.append((_num(r, "p23_y") + _num(r, "p24_y")) / 2)
        a = angle3(pt(23), pt(25), a_l)
        b = angle3(pt(24), pt(26), a_r)
        knee.append(b if math.isnan(a) else a if math.isnan(b) else (a + b) / 2)

    return QualityMetrics(
        total=total,
        hit=hit,
        detect_ratio=(hit / total) if total else 0,
        fps=fps,
        duration=(total / fps) if fps else 0,
        body_h=float(np.median(body_h)) if body_h else 0.0,
        foot_px=float(np.median(foot_px)) if foot_px else 0.0,
        ankle_vis=float(np.median(ankle_vis)) if ankle_vis else 0.0,
        hip_y=np.array(hip_y) if hip_y else np.array([]),
        knee=np.array(knee) if knee else np.array([]),
        times=np.array(times) if times else np.array([]),
    )


def collect_from_frames(frames, w: int, h: int, fps: float) -> QualityMetrics:
    """从帧列表算指标（安卓端可直接用；与 CSV 路径等价，因为 CSV 是逐帧落盘）。

    total = 帧数；hit = 检出人的帧数。
    """
    # Feed one compact row at a time instead of duplicating 99 fields per frame.
    def rows():
        for fr in frames:
            kp = fr.keypoints
            row = {"t": fr.t}
            if kp is not None:
                for i in (0, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32):
                    row[f"p{i}_x"] = kp[i].x
                    row[f"p{i}_y"] = kp[i].y
                for i in (27, 28):
                    row[f"p{i}_v"] = kp[i].visibility
            yield row
    return collect_from_rows(rows(), w, h, fps)


# ---------------------------------------------------------------------------
# 2. 判定
# ---------------------------------------------------------------------------
def judge(m: QualityMetrics, kind: str, *, observed_stands: int | None = None,
          observed_height: float | None = None) -> QualityResult:
    """返回 (等级, 问题列表)。出处 quality_check.py:115-173。"""
    fatal: list[str] = []
    warn: list[str] = []
    cycles: int | None = observed_stands

    if m.detect_ratio < C.DETECT_FATAL:
        fatal.append(f"只有 {m.detect_ratio * 100:.0f}% 的帧能检测到人，画面里可能没有人或严重遮挡")
    elif m.detect_ratio < C.DETECT_WARN:
        warn.append(f"检出率 {m.detect_ratio * 100:.0f}%，偏低，可能中途有人出画")

    if m.body_h < C.BODY_H_FATAL:
        fatal.append(f"人体高度仅 {m.body_h:.0f} 像素，太远，关键点会不稳（建议 ≥ {C.BODY_H_WARN}）")
    elif m.body_h < C.BODY_H_WARN:
        warn.append(f"人体高度 {m.body_h:.0f} 像素，偏小")

    if m.ankle_vis < C.ANKLE_VIS_FATAL:
        fatal.append(f"踝关节可见度仅 {m.ankle_vis:.2f}，脚被遮挡或光线不足")
    elif m.ankle_vis < C.ANKLE_VIS_WARN:
        warn.append(f"踝关节可见度 {m.ankle_vis:.2f}，偏低")

    if kind == "balance":
        if m.foot_px < C.FOOT_PX_FATAL:
            fatal.append(f"脚长仅 {m.foot_px:.0f} 像素，无法区分三种站姿（需 ≥ {C.FOOT_PX_REQUIRED}）")
        elif m.foot_px < C.FOOT_PX_WARN:
            warn.append(f"脚长 {m.foot_px:.0f} 像素，接近下限，建议靠近相机")

    if kind == "sts":
        if len(m.hip_y) > C.STS_QLTY_MIN_FRAMES:
            span = signals.pctl_span(m.hip_y)
            if observed_height is not None:
                from .chair import REFERENCE_HEIGHT
                if span * REFERENCE_HEIGHT / observed_height < C.STS_HIP_SPAN_MIN:
                    warn.append("相对身高的髋部位移较小，请人工核对是否完整站直和坐下")
            elif span < C.STS_HIP_SPAN_MIN:
                fatal.append(f"髋部高度只变化了 {span:.3f}，没有真正坐下再站起")
            try:
                # The adaptive path already checked five complete transitions.
                ys = signals.fill_and_smooth(m.hip_y) if observed_stands is None else None
                if ys is not None:
                    events, _, _ = sts.detect_events(ys, m.fps)
                    k = sts.first_stable_sit(events, m.times)
                    if k is None:
                        fatal.append("找不到稳定的坐姿段，没有真正坐到椅子上")
                    else:
                        stands = [e.frame for e in events[k + 1:] if e.state == sts.STAND]
                        cycles = len(stands)
                        if len(stands) < C.STS_MIN_STANDS_FATAL:
                            fatal.append(
                                f"只识别到 {len(stands)} 次完整站起，"
                                "动作可能没做到位（要坐到底再站直，共 5 次）")
                        elif len(stands) < C.STS_MIN_STANDS_WARN:
                            warn.append(f"识别到 {len(stands)} 次站起，少做或少识别一次")
            except Exception as e:  # noqa: BLE001 —— 原实现就是吞掉异常降级为警告
                warn.append(f"动作完整性检查未执行：{e}")

    if fatal:
        level, issues = REJECT, fatal + warn
    elif warn:
        level, issues = WARN, warn
    else:
        level, issues = PASS, []

    return QualityResult(level=level, issues=issues, cycles=cycles, kind=kind)


def check_frames(frames, w: int, h: int, fps: float, kind: str) -> tuple[QualityMetrics, QualityResult]:
    """一站式：帧列表 -> (指标, 判定)。"""
    m = collect_from_frames(frames, w, h, fps)
    return m, judge(m, kind)
