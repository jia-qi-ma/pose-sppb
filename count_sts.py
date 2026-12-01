"""count_sts.py —— 从姿态 CSV 里数「坐下-站起」次数并计时

用法：
    .venv\\Scripts\\python.exe count_sts.py samples/front_pose.csv

原理（三段）：
    1. 取左右髋中点的 y 坐标当「离地高度」，y 越小越高
    2. 用分位数定相对基线，不用写死的绝对阈值
    3. 迟滞 + 最短持续时间，防止关键点抖动导致来回误判
"""
import argparse
import csv
import sys

import numpy as np


def load_series(path):
    """读 CSV，返回时间轴和髋部高度序列；缺失帧用 NaN 占位。"""
    times, heights = [], []
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            times.append(float(r["t"]))
            try:
                lh, rh = float(r["p23_y"]), float(r["p24_y"])
                # 归一化坐标被检测器偶尔抛出 1.2 这种离谱值，直接判缺失
                if 0 < lh < 1.05 and 0 < rh < 1.05:
                    heights.append((lh + rh) / 2)
                else:
                    heights.append(np.nan)
            except (ValueError, KeyError):
                heights.append(np.nan)
    return np.array(times), np.array(heights)


def fill_and_smooth(y, k=5):
    """先踢离群点，再线性插值补缺，最后中值滤波压毛刺。"""
    n = len(y)
    idx = np.arange(n)
    good = ~np.isnan(y)
    if good.sum() < 10:
        return None

    # 关键：髋部检测点偶尔会跳到画面外，产生 1.2 这种离谱的 y。
    # 用 5/95 分位数定一个容忍带，带外的直接判为无效，别让它参与插值。
    p5, p95 = np.percentile(y[good], [5, 95])
    span = max(p95 - p5, 1e-6)
    y = np.where((y > p95 + 0.3 * span) | (y < p5 - 0.5 * span), np.nan, y)

    good = ~np.isnan(y)
    if good.sum() < 10:
        return None
    y = np.interp(idx, idx[good], y[good])

    pad = k // 2
    yp = np.pad(y, pad, mode="edge")
    return np.array([np.median(yp[i:i + k]) for i in range(n)])


def detect_events(y, fps, min_hold=0.30):
    """状态机：返回 [(帧号, 'sit'/'stand'), ...]，以及两个阈值。"""
    stand_base = np.percentile(y, 10)   # 最高位置，作为站立基线
    sit_base = np.percentile(y, 90)     # 最低位置，作为坐下基线
    span = sit_base - stand_base
    if span < 0.02:
        return [], stand_base, sit_base

    # 两条阈值之间留一条「不敏感带」，这就是迟滞
    th_sit = stand_base + 0.62 * span
    th_stand = stand_base + 0.38 * span
    min_frames = max(2, int(min_hold * fps))

    state = "sit" if y[0] > (th_sit + th_stand) / 2 else "stand"
    events = [(0, state)]
    pending, count = None, 0

    for i, v in enumerate(y):
        if v > th_sit:
            target = "sit"
        elif v < th_stand:
            target = "stand"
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
            events.append((i, state))
            pending, count = None, 0

    return events, stand_base, sit_base


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--fps", type=float, default=30.0)
    args = ap.parse_args()

    t, y = load_series(args.csv)
    y = fill_and_smooth(y)
    if y is None:
        print("有效数据太少")
        return 1

    actual_fps = 1.0 / np.median(np.diff(t)) if len(t) > 1 else args.fps
    events, sb, sitb = detect_events(y, actual_fps)

    print(f"样本 {len(y)} 帧, 实际帧率 {actual_fps:.2f}")
    print(f"站立基线 y={sb:.3f}, 坐下基线 y={sitb:.3f}, 幅度 {sitb - sb:.3f}")

    transitions = [e for e in events[1:]]
    print(f"\n状态切换 {len(transitions)} 次:")
    for i, (f, s) in enumerate(transitions):
        dur = t[f] - t[transitions[i - 1][0]] if i else t[f] - t[0]
        print(f"  #{i+1:02d}  {t[f]:6.2f}s  -> {s:5s}  (距上次 {dur:.2f}s)")

    stands = [f for f, s in transitions if s == "stand"]
    sits = [f for f, s in transitions if s == "sit"]
    print(f"\n站起 {len(stands)} 次, 坐下 {len(sits)} 次")

    if len(stands) >= 2:
        total = sum(t[stands[i]] - t[stands[i - 1]] for i in range(1, len(stands)))
        print(f"首次站起到末次站起总时长: {total:.2f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
