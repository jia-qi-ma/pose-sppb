"""balance_stability.py —— 平衡项的摆动量化

SPPB 的平衡分是 0/1/2 的离散值，两个满分的人分不出谁更稳。
这里输出连续量：摆动幅度、包络面积、脚移位次数、手臂外展次数。

指标统一以肩宽归一化，消除身高和拍摄距离的影响。
"""
import csv
import sys
from pathlib import Path

import cv2
import numpy as np


def load(video):
    from run_sppb import to_csv
    video = Path(video)
    cap = cv2.VideoCapture(str(video))
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or 1920
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or 1080
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    cap.release()

    out = []
    for r in csv.DictReader(open(to_csv(video), encoding="utf-8")):
        try:
            t = float(r["t"])
            sw = abs(float(r["p11_x"]) - float(r["p12_x"])) * w
            if sw < 10:
                continue
            out.append({
                "t": t,
                "sw": sw,
                "hip_x": (float(r["p23_x"]) + float(r["p24_x"])) / 2 * w,
                "hip_y": (float(r["p23_y"]) + float(r["p24_y"])) / 2 * h,
                "ank_l": float(r["p27_x"]) * w,
                "ank_r": float(r["p28_x"]) * w,
                "ank_ly": float(r["p27_y"]) * h,
                "ank_ry": float(r["p28_y"]) * h,
                "wr_l": float(r["p15_x"]) * w,
                "wr_r": float(r["p16_x"]) * w,
                "sh_l": float(r["p11_x"]) * w,
                "sh_r": float(r["p12_x"]) * w,
            })
        except (KeyError, TypeError, ValueError):
            continue
    return out, fps


def metrics(sub):
    if len(sub) < 30:
        return None
    sw = np.median([r["sw"] for r in sub])
    hx = np.array([r["hip_x"] for r in sub]) / sw
    hy = np.array([r["hip_y"] for r in sub]) / sw

    # 去趋势：只保留围绕均值的摆动，排除整体缓慢漂移
    hx = hx - np.median(hx)
    hy = hy - np.median(hy)

    rms = float(np.sqrt(np.mean(hx ** 2 + hy ** 2)))
    span_x = float(np.percentile(hx, 95) - np.percentile(hx, 5))
    span_y = float(np.percentile(hy, 95) - np.percentile(hy, 5))
    area = span_x * span_y

    # 脚移位：先平滑，再检测「一次跳变后保持在新位置」，
    # 不能直接数单帧差分，否则关键点每帧抖动都会被算成挪脚
    ank = (np.array([r["ank_l"] for r in sub]) + np.array([r["ank_r"] for r in sub])) / 2 / sw
    kk = 15
    padk = kk // 2
    anks = np.median(np.pad(ank, padk, mode="edge")[
        np.arange(len(ank))[:, None] + np.arange(kk)[None, :]], axis=1)
    foot_moves = 0
    i = 0
    jump = 0.10          # 一次真实挪脚至少 10% 肩宽
    hold = max(3, int(0.4 * 30))
    while i < len(anks) - hold:
        if abs(anks[i + hold] - anks[i]) > jump:
            foot_moves += 1
            i += hold
        else:
            i += 1

    # 手臂外展：连续外展算一次，间隔超过 0.5 秒才重新计数
    out_l = np.abs(np.array([r["wr_l"] for r in sub]) - np.array([r["sh_l"] for r in sub])) / sw
    out_r = np.abs(np.array([r["wr_r"] for r in sub]) - np.array([r["sh_r"] for r in sub])) / sw
    mask = (out_l > 0.75) | (out_r > 0.75)
    arm_out = 0
    prev = -999
    for idx in np.where(mask)[0]:
        if idx - prev > int(0.5 * 30):
            arm_out += 1
        prev = idx

    return {
        "n": len(sub),
        "rms": rms,
        "span_x": span_x,
        "span_y": span_y,
        "area": area,
        "foot_moves": foot_moves,
        "arm_out_frames": arm_out,
    }


def trim_edges(hx, hy, fps=30.0, min_hold=0.6, k=2.5):
    """自适应裁掉段首段尾的「进入/退出动作」，不写死秒数。

    做法：以全段的中位数为稳健中心，用 MAD 估离散度定阈值，
    从两端向内找第一个「之后连续 min_hold 秒都在阈值内」的位置。
    只裁两端，不裁中间——中间晃的那一下正是要测的东西。
    """
    n = len(hx)
    if n < 30:
        return 0, n

    cx, cy = np.median(hx), np.median(hy)
    dev = np.hypot(hx - cx, hy - cy)
    mad = float(np.median(dev)) * 1.4826
    thr = max(k * mad, 0.03)      # 下限 3% 肩宽，避免全稳时裁掉太多

    hold = max(3, int(min_hold * fps))

    start = 0
    for i in range(0, n - hold):
        if np.all(dev[i:i + hold] < thr):
            start = i
            break

    end = n
    for i in range(n - hold, hold, -1):
        if np.all(dev[i - hold:i] < thr):
            end = i
            break

    if end - start < hold * 3:
        return 0, n
    return start, end


def analyze(video):
    from balance_video import frame_labels, segments, smooth

    raw, fps = frame_labels(Path(video))
    sm = smooth(raw)
    segs = [s for s in segments(sm) if s[1] - s[0] >= 2.0]
    data, fps = load(video)

    results = []
    for t0, t1, label in segs:
        sub = [r for r in data if t0 <= r["t"] <= t1]
        if len(sub) < 40:
            continue
        hx = np.array([r["hip_x"] / r["sw"] for r in sub])
        hy = np.array([r["hip_y"] / r["sw"] for r in sub])
        a, b = trim_edges(hx, hy, fps)
        # a、b 是段内下标，换算回时间
        ta, tb = sub[a]["t"], sub[b - 1]["t"]
        sub2 = [r for r in data if ta <= r["t"] <= tb]
        m = metrics(sub2)
        if m:
            m.update({"t0": ta, "t1": tb, "label": label, "dur": tb - ta,
                      "trim": (ta - t0, t1 - tb)})
            results.append(m)
    return results


def main():
    if len(sys.argv) < 2:
        print("用法: python balance_stability.py 视频")
        return 1

    res = analyze(sys.argv[1])
    if not res:
        print("没有可用段")
        return 2

    names = {"feet-together": "并排", "semi-tandem": "半足距",
             "tandem": "全足距", "no-balance": "失稳"}
    print(f"{'姿势':<8}{'有效段':>8}{'裁头':>7}{'裁尾':>7}{'摆动RMS':>10}"
          f"{'横摆':>8}{'包络面积':>10}{'脚移位':>8}{'手外展':>8}")
    print("-" * 82)
    for m in res:
        trim_head, trim_tail = m.get("trim", (0, 0))
        print(f"{names.get(m['label'], m['label']):<8}{m['dur']:>7.1f}s"
              f"{trim_head:>6.1f}s{trim_tail:>6.1f}s"
              f"{m['rms']:>10.3f}{m['span_x']:>8.3f}"
              f"{m['area']:>10.4f}{m['foot_moves']:>8}{m['arm_out_frames']:>8}")

    print("\n说明：数值以肩宽归一化。裁头裁尾由算法按偏离程度自动决定，不是固定秒数。")
    print("      RMS 和包络面积越大越不稳；脚移位、手外展对应「挪脚」「伸手找平衡」。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
