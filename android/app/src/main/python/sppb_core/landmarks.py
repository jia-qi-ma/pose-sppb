"""landmarks.py —— 关键点类型与坐标归一化

【重要：只使用 2D】
    本项目只使用 MediaPipe Pose 的 33 点里的 **x / y** 两个分量。
    z 是「相对髋部深度、以髋宽为单位」的**估计量**，没有标定、没有真实
    尺度，单目视频里误差可以比人物真实的步距还大。用它判断「脚在前还是在后」
    会导致全足距/半足距判定随机翻转（NOTES.md 第 8 节踩过）。
    所以：Landmark 保留 z 字段只是为了兼容 CSV 的列结构，
    **任何算法都不许读它**。要判前后，用 2D 图像平面上的投影距离
    （balance.py 里的 along / across 就是这种「投影到图像平面」的近似）。
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable, Sequence

# ---- 33 点索引（MediaPipe Pose 官方定义，不要改） -------------------------
NOSE = 0
LEFT_EYE_INNER, LEFT_EYE, LEFT_EYE_OUTER = 1, 2, 3
RIGHT_EYE_INNER, RIGHT_EYE, RIGHT_EYE_OUTER = 4, 5, 6
LEFT_EAR, RIGHT_EAR = 7, 8
MOUTH_LEFT, MOUTH_RIGHT = 9, 10
LEFT_SHOULDER, RIGHT_SHOULDER = 11, 12
LEFT_ELBOW, RIGHT_ELBOW = 13, 14
LEFT_WRIST, RIGHT_WRIST = 15, 16
LEFT_PINKY, RIGHT_PINKY = 17, 18
LEFT_INDEX, RIGHT_INDEX = 19, 20
LEFT_THUMB, RIGHT_THUMB = 21, 22
LEFT_HIP, RIGHT_HIP = 23, 24
LEFT_KNEE, RIGHT_KNEE = 25, 26
LEFT_ANKLE, RIGHT_ANKLE = 27, 28
LEFT_HEEL, RIGHT_HEEL = 29, 30
LEFT_FOOT_INDEX, RIGHT_FOOT_INDEX = 31, 32

NUM_LANDMARKS = 33
FOOT_ALL = (LEFT_FOOT_INDEX, RIGHT_FOOT_INDEX)
FOOT_LEFT = (LEFT_FOOT_INDEX,)
FOOT_RIGHT = (RIGHT_FOOT_INDEX,)

# CSV 里 hip_y 的合法区间：y 归一化到 [0,1]，1.05 是给检测抖动留的口子。
# 出了这个区间说明模型把髋画到画面外了，直接当 NaN。出处 count_sts.py:23-24。
HIP_Y_VALID_MAX = 1.05
# 长度退化保护（除零）。出处 balance_pose.py:66 / quality_check.py:31
DEGENERATE_LEN = 1e-6


@dataclass(frozen=True, slots=True)
class Landmark:
    """单点。x/y 为归一化坐标（0-1，原点左上）；visibility 为模型置信度。"""
    x: float
    y: float
    visibility: float = 0.0
    # z 仅用于承接输入，算法层禁止读取（见文件头注释）
    z: float = 0.0

    def scaled(self, w: int, h: int) -> tuple[float, float]:
        return self.x * w, self.y * h


class Keypoints:
    """一帧的 33 点。缺失（未检出）时上层传 None，而不是塞个空对象。"""

    __slots__ = ("points",)

    def __init__(self, points: Sequence[Landmark]):
        if len(points) != NUM_LANDMARKS:
            raise ValueError(f"需要 {NUM_LANDMARKS} 个关键点，收到 {len(points)} 个")
        self.points = tuple(points)

    # -- 构造 -------------------------------------------------------------
    @classmethod
    def from_xy(cls, xy: Sequence[tuple[float, float]],
                vis: Iterable[float] | None = None) -> "Keypoints":
        vis = list(vis) if vis is not None else [1.0] * len(xy)
        return cls([Landmark(float(x), float(y), float(v)) for (x, y), v in zip(xy, vis)])

    @classmethod
    def from_rows(cls, row: dict, vis_row: dict | None = None) -> "Keypoints | None":
        """从 *_pose.csv 的宽表行解析（列名 p23_x / p23_y / p23_v ...）。

        与 count_sts.load_series 的取数习惯一致：任一 (i, x) 缺列或 NaN 就
        整体返回 None（等于「这一帧没检出人」）。出处 count_sts.py:25-33。
        """
        pts = []
        for i in range(NUM_LANDMARKS):
            kx, ky = f"p{i}_x", f"p{i}_y"
            if kx not in row or ky not in row:
                return None
            try:
                x, y = float(row[kx]), float(row[ky])
            except (TypeError, ValueError):
                return None
            if math.isnan(x) or math.isnan(y):
                return None
            v = 1.0
            if f"p{i}_v" in row:
                try:
                    v = float(row[f"p{i}_v"])
                except (TypeError, ValueError):
                    v = 1.0
            v = 0.0 if math.isnan(v) else v
            pts.append(Landmark(x, y, v))
        return cls(pts)

    # -- 访问 -------------------------------------------------------------
    def __getitem__(self, i: int) -> Landmark:
        return self.points[i]

    def __len__(self) -> int:
        return NUM_LANDMARKS

    def xy(self, i: int) -> tuple[float, float]:
        p = self.points[i]
        return p.x, p.y

    def vis(self, i: int) -> float:
        return self.points[i].visibility

    def to_pixel_points(self, w: int, h: int) -> list[tuple[float, float]]:
        return [p.scaled(w, h) for p in self.points]

    def as_numpy(self):
        """(33,2) 的 ndarray，给 numpy 侧用。"""
        import numpy as np
        return np.array([(p.x, p.y) for p in self.points], dtype=float)

    def lowest(self, idx: Sequence[int]) -> tuple[float, float]:
        """在候选点里挑 y 最大（画面里最靠下）的那个，返回像素无关的归一化坐标。"""
        best = max(idx, key=lambda i: self.points[i].y)
        return self.points[best].x, self.points[best].y


# ---------------------------------------------------------------------------
# 角度（一律用像素坐标算，避免非等比缩放把角度带偏）
# ---------------------------------------------------------------------------
def angle3(a: tuple[float, float], b: tuple[float, float],
           c: tuple[float, float]) -> float:
    """以 b 为顶点的夹角（度）。退化时返回 NaN。出处 quality_check.py:30-37。"""
    bax, bay = a[0] - b[0], a[1] - b[1]
    bcx, bcy = c[0] - b[0], c[1] - b[1]
    na = math.hypot(bax, bay)
    nc = math.hypot(bcx, bcy)
    if na < DEGENERATE_LEN or nc < DEGENERATE_LEN:
        return float("nan")
    cos = (bax * bcx + bay * bcy) / (na * nc)
    cos = max(-1.0, min(1.0, cos))
    return math.degrees(math.acos(cos))


def _tri(kp: Keypoints, i: int, j: int, k: int, w: int, h: int) -> float:
    pts = kp.to_pixel_points(w, h)
    return angle3(pts[i], pts[j], pts[k])


def hip_angle(kp: Keypoints, side: str, w: int, h: int) -> float:
    """髋角：肩-髋-膝。左 11-23-25 / 右 12-24-26（角度统一用左腿三点表示）。"""
    if side == "L":
        return _tri(kp, LEFT_SHOULDER, LEFT_HIP, LEFT_KNEE, w, h)
    return _tri(kp, RIGHT_SHOULDER, RIGHT_HIP, RIGHT_KNEE, w, h)


def knee_angle(kp: Keypoints, side: str, w: int, h: int) -> float:
    """膝角：髋-膝-踝。左 23-25-27 / 右 24-26-28。"""
    if side == "L":
        return _tri(kp, LEFT_HIP, LEFT_KNEE, LEFT_ANKLE, w, h)
    return _tri(kp, RIGHT_HIP, RIGHT_KNEE, RIGHT_ANKLE, w, h)


# 报告里用的别名（对齐需求描述里的 11-23-25 / 12-24-26 写法）
HIP_ANGLE_TRIPLETS = {"L": (LEFT_SHOULDER, LEFT_HIP, LEFT_KNEE),
                      "R": (RIGHT_SHOULDER, RIGHT_HIP, RIGHT_KNEE)}
KNEE_ANGLE_TRIPLETS = {"L": (LEFT_HIP, LEFT_KNEE, LEFT_ANKLE),
                       "R": (RIGHT_HIP, RIGHT_KNEE, RIGHT_ANKLE)}


def joint_angles(kp: Keypoints, w: int, h: int) -> dict:
    """六个角一次给齐。键名与原 CSV 表头一致（hip_l/hip_r/knee_l/knee_r 等）。"""
    return {
        "hip_l": hip_angle(kp, "L", w, h),
        "hip_r": hip_angle(kp, "R", w, h),
        "knee_l": knee_angle(kp, "L", w, h),
        "knee_r": knee_angle(kp, "R", w, h),
        "elbow_l": _tri(kp, LEFT_SHOULDER, LEFT_ELBOW, LEFT_WRIST, w, h),
        "elbow_r": _tri(kp, RIGHT_SHOULDER, RIGHT_ELBOW, RIGHT_WRIST, w, h),
    }


# ---------------------------------------------------------------------------
# 常用坐标
# ---------------------------------------------------------------------------
def hip_mid_y(kp: Keypoints) -> float:
    """髋中点归一化 y。落在 (0, 1.05) 之外返回 NaN。出处 count_sts.py:23-24。"""
    y = (kp[LEFT_HIP].y + kp[RIGHT_HIP].y) / 2.0
    if not (0.0 < y < HIP_Y_VALID_MAX):
        return float("nan")
    return y


def hip_mid_px(kp: Keypoints, w: int, h: int) -> tuple[float, float]:
    """髋中点像素坐标。出处 sppb_report.py / walk_speed.py。"""
    lx, ly = kp[LEFT_HIP].scaled(w, h)
    rx, ry = kp[RIGHT_HIP].scaled(w, h)
    return (lx + rx) / 2.0, (ly + ry) / 2.0


def shoulder_width_px(kp: Keypoints, w: int, h: int) -> float:
    lx, ly = kp[LEFT_SHOULDER].scaled(w, h)
    rx, ry = kp[RIGHT_SHOULDER].scaled(w, h)
    return math.hypot(lx - rx, ly - ry)
