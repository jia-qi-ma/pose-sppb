"""compliance.py —— 动作合规检查

SPPB 对动作有硬性要求，做不标准会影响评分：
    起坐  双手必须交叉抱胸
    起坐  必须完全坐回椅子

抱胸的几何特征：人面向相机时，左手腕本来在画面右侧；
一旦双臂在胸前交叉，左右腕的横向顺序会反过来。
"""
import sys

import cv2
import csv
from pathlib import Path

import numpy as np


def load_csv(video):
    from run_sppb import to_csv
    video = Path(video)
    cap = cv2.VideoCapture(str(video))
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or 1920
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or 1080
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    cap.release()
    return list(csv.DictReader(open(to_csv(video), encoding="utf-8"))), w, h, fps


def cross_signal(row, w, h):
    """返回 (左右腕横向顺序, 两腕相对肩宽的横向差)

    正值 = 正常张开（左手腕在右侧）
    负值 = 双臂交叉
    """
    try:
        lx = float(row["p15_x"]) * w
        rx = float(row["p16_x"]) * w
        lsy = float(row["p11_y"]) * h
        rsy = float(row["p12_y"]) * h
        sw = abs(float(row["p11_x"]) - float(row["p12_x"])) * w
    except (KeyError, TypeError, ValueError):
        return None
    if sw < 5:
        return None
    return (lx - rx) / sw


def analyze(video):
    rows, w, h, fps = load_csv(video)
    vals = []
    for r in rows:
        s = cross_signal(r, w, h)
        if s is not None:
            vals.append(s)
    if not vals:
        return None
    a = np.array(vals)
    k = 9
    pad = k // 2
    ap = np.pad(a, pad, mode="edge")
    sm = np.array([np.median(ap[i:i + k]) for i in range(len(a))])
    return {
        "n": len(sm),
        "median": float(np.median(sm)),
        "p10": float(np.percentile(sm, 10)),
        "p90": float(np.percentile(sm, 90)),
        "cross_ratio": float((sm < 0).mean()),
    }


def main():
    if len(sys.argv) < 2:
        print("用法: python compliance.py 视频")
        return 1
    m = analyze(sys.argv[1])
    if m is None:
        print("数据不足")
        return 2
    print(f"有效帧 {m['n']}")
    print(f"  横向差中位数 {m['median']:+.3f}（负值=交叉）")
    print(f"  10%~90% 分位 {m['p10']:+.3f} ~ {m['p90']:+.3f}")
    print(f"  判为交叉的帧占比 {m['cross_ratio']*100:.1f}%")
    return 0


if __name__ == "__main__":
    sys.exit(main())
