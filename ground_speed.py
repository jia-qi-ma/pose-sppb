"""ground_speed.py —— 用砖缝做透视校正，从斜拍视频里量 4 米步速

坐标约定（校正后的地面平面，单位 cm）：
    x 轴 = 画面左右，y 轴 = 沿走廊纵深（越大越靠近相机）

标定点来自 ground_calib.py 自动检出的砖角，砖边长 40 cm。
"""
import sys

import cv2
import numpy as np
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision
from pathlib import Path

from build_grid import build

SRC = r"C:/Users/ZYburn/Downloads/VID_20261201_201114.mp4"
MODEL = r"D:/WORKBUDDYproject/pose-sppb/pose_landmarker_lite.task"


def build_homography():
    H, mx, mean = build()
    print(f"单应矩阵: 最大回投误差 {mx:.2f}cm, 平均 {mean:.2f}cm")
    return H


def to_ground(H, x, y):
    p = np.array([[[x, y]]], dtype=np.float32)
    q = cv2.perspectiveTransform(p, H).reshape(2)
    return float(q[0]), float(q[1])


def main():
    H = build_homography()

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
    rows = []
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
            # 左右脚分别取自己最低的点，避免两脚交替时来回切换
            ll = max((27, 29, 31), key=lambda i: p[i].y)
            lr = max((28, 30, 32), key=lambda i: p[i].y)
            _, yl = to_ground(H, p[ll].x * w, p[ll].y * h)
            _, yr = to_ground(H, p[lr].x * w, p[lr].y * h)
            if -300 < yl < 900 and -300 < yr < 900:
                rows.append((i / fps, yl, yr))
        i += 1
    cap.release()
    lm.close()

    print(f"\n有效帧 {len(rows)} / {i}")
    if not rows:
        return 1

    t = np.array([r[0] for r in rows])
    yl = np.array([r[1] for r in rows])
    yr = np.array([r[2] for r in rows])

    def med(a, k=15):
        pad = k // 2
        ap = np.pad(a, pad, mode="edge")
        return np.array([np.median(ap[i:i + k]) for i in range(len(a))])

    y = (med(yl) + med(yr)) / 2

    np.save(r"D:/WORKBUDDYproject/pose-sppb/samples/walk_track.npy",
            np.stack([t, yl, yr, y], axis=1))

    print(f"左轨 {yl.min():.0f}~{yl.max():.0f}  右轨 {yr.min():.0f}~{yr.max():.0f}")
    print(f"合并后 纵深 {y.min():.1f} ~ {y.max():.1f} cm，跨度 {y.max() - y.min():.1f} cm")
    print("\n时间(s)  纵深(cm)")
    for k2 in range(0, len(rows), max(1, len(rows) // 25)):
        print(f"  {t[k2]:5.1f}   {y[k2]:7.1f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
