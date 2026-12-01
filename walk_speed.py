"""walk_speed.py —— 用「脚越过砖缝线」的时刻算步速

不依赖逐帧位移，避免单点抖动放大：
    1. 用人工标注的砖角拟合出 11 条横向砖缝的直线方程
    2. 每帧取脚部最低点的图像坐标，算它相对每条缝的有符号距离
    3. 距离由负变正即视为越过该缝，记下时刻
    4. 首尾两条缝相距 400cm，用时间差算速度

第一个/最后一个越线时刻就是 SPPB 的计时起止点。
"""
import sys

import cv2
import numpy as np
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

from build_grid import PAIRS

SRC = r"C:/Users/ZYburn/Downloads/VID_20261201_201114.mp4"
MODEL = r"D:/WORKBUDDYproject/pose-sppb/pose_landmarker_lite.task"
TILE = 40.0


def fit_lines():
    lines = []
    for (x1, y1), (x2, y2) in [tuple(p) for p in PAIRS]:
        a = (y2 - y1) / (x2 - x1) if abs(x2 - x1) > 1e-6 else 0.0
        b = y1 - a * x1
        lines.append((a, b))
    return lines


def main():
    lines = fit_lines()
    print(f"拟合 {len(lines)} 条横向砖缝，总跨度 {(len(lines) - 1) * TILE / 100:.2f} 米")

    base = python.BaseOptions(model_asset_path=MODEL)
    opts = vision.PoseLandmarkerOptions(
        base_options=base,
        running_mode=vision.RunningMode.VIDEO,
        num_poses=1,
        min_pose_detection_confidence=0.5,
        min_tracking_confidence=0.5,
    )
    lm = vision.PoseLandmarker.create_from_options(opts)

    cap = cv2.VideoCapture(SRC)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    series = []
    i = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        h, w = frame.shape[:2]
        res = lm.detect_for_video(
            mp.Image(image_format=mp.ImageFormat.SRGB,
                     data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)),
            int(i * 1000 / fps),
        )
        if res.pose_landmarks:
            p = res.pose_landmarks[0]
            low = max((27, 28, 29, 30, 31, 32), key=lambda k: p[k].y)
            px, py = p[low].x * w, p[low].y * h
            d = [(py - (a * px + b)) / np.hypot(1.0, a) for a, b in lines]
            series.append((i / fps, d))
        i += 1
    cap.release()
    lm.close()

    if not series:
        print("没检测到人")
        return 1

    t = np.array([s[0] for s in series])
    D = np.array([s[1] for s in series])   # 形状 (N, 11)

    # 中值滤波每条距离曲线
    k = 7
    pad = k // 2
    Ds = np.empty_like(D)
    for j in range(D.shape[1]):
        col = np.pad(D[:, j], pad, mode="edge")
        Ds[:, j] = np.array([np.median(col[i2:i2 + k]) for i2 in range(len(D))])

    print(f"\n有效帧 {len(t)}，时长 {t[-1]:.1f}s")
    print(f"{'缝号':>4}{'越线时刻(s)':>12}{'距上一缝(s)':>12}")
    cross = {}
    for j in range(D.shape[1]):
        for i2 in range(1, len(t)):
            if Ds[i2 - 1, j] <= 0 < Ds[i2, j]:
                cross[j] = t[i2]
                break

    prev = None
    for j in sorted(cross):
        gap = "" if prev is None else f"{cross[j] - prev:.2f}"
        print(f"{j:>4}{cross[j]:>12.2f}{gap:>12}")
        prev = cross[j]

    if 0 in cross and (len(lines) - 1) in cross:
        dur = cross[len(lines) - 1] - cross[0]
        dist = (len(lines) - 1) * TILE / 100
        print(f"\n首缝到末缝: {dist:.2f} 米 / {dur:.2f} 秒 = {dist / dur:.2f} m/s")
        print(f"折合 4 米用时: {4.0 / (dist / dur):.2f} 秒")
    else:
        print("\n首尾缝没都越过，无法算总时长")
    return 0


if __name__ == "__main__":
    sys.exit(main())
