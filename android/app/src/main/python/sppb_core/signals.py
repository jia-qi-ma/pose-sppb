"""signals.py —— 时序小工具（纯数值，不做任何业务判断）

全是原脚本里反复出现的几段后处理，原样搬到这里：
    中值滤波（edge padding 版本，和原实现逐位等价）
    离群点剔除 + 线性插值
    分位数阈值
"""
from __future__ import annotations

import numpy as np

from . import constants as C


def median_filter_edge(a, k: int):
    """逐点中值滤波，边界用 edge padding。

    与 count_sts.py:55-57、walk_speed.py:83-86、sppb_report.py:102-104、
    compliance.py:60-62 里那段循环等价；k 为偶数时行为与原实现一致，
    不要「顺手把它改成奇数窗口」。
    """
    a = np.asarray(a, dtype=float)
    pad = k // 2
    ap = np.pad(a, pad, mode="edge")
    n = len(a)
    return np.array([np.median(ap[i:i + k]) for i in range(n)])


def drop_outliers(y, p5=C.OUTLIER_P5, p95=C.OUTLIER_P95,
                  high_k=C.OUTLIER_HIGH_K, low_k=C.OUTLIER_LOW_K,
                  eps=C.SPAN_EPS):
    """用 5/95 分位数定容忍带，带外的位置置 NaN。

    出处 count_sts.py:46-48。注意 NaN 会被原样保留（参与比较永远 False）。
    """
    y = np.asarray(y, dtype=float)
    good = ~np.isnan(y)
    if not good.any():
        return y.copy()
    lo, hi = np.percentile(y[good], [p5, p95])
    span = max(hi - lo, eps)
    return np.where((y > hi + high_k * span) | (y < lo - low_k * span), np.nan, y)


def interpolate_nan(y):
    """线性插值补缺，NaN 段两端用最近的已知值（np.interp 的默认外推行为）。"""
    y = np.asarray(y, dtype=float)
    n = len(y)
    idx = np.arange(n)
    good = ~np.isnan(y)
    return np.interp(idx, idx[good], y[good])


def fill_and_smooth(y, k: int = C.SMOOTH_K):
    """踢离群点 -> 判有效帧数 -> 插值 -> 中值滤波。

    出处 count_sts.py:36-57。有效帧不足 MIN_VALID_FRAMES 时返回 None。
    """
    y = np.asarray(y, dtype=float)
    if (~np.isnan(y)).sum() < C.MIN_VALID_FRAMES:
        return None
    y = drop_outliers(y)
    if (~np.isnan(y)).sum() < C.MIN_VALID_FRAMES:
        return None
    y = interpolate_nan(y)
    return median_filter_edge(y, k)


def percentile_build(y):
    """基线：站立取 10% 分位（最高），坐下取 90% 分位（最低）。出处 count_sts.py:62-63。"""
    return float(np.percentile(y, C.STAND_BASELINE_PCT)), float(np.percentile(y, C.SIT_BASELINE_PCT))


def hysteresis_thresholds(y):
    """迟滞双阈值 (th_sit, th_stand)。出处 count_sts.py:69-70 / compare_stopwatch.py:23-27。"""
    stand, sit = percentile_build(y)
    span = sit - stand
    return stand + C.TH_SIT_FRAC * span, stand + C.TH_STAND_FRAC * span


def pctl_span(a, lo=5, hi=95) -> float:
    """分位数跨度，多处用到（髋高幅度、摆动包络）。"""
    a = np.asarray(a, dtype=float)
    return float(np.percentile(a, hi) - np.percentile(a, lo))
