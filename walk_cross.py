"""walk_cross.py —— 用人工标定的两条起止线判过线时刻

不做透视校正：只取两条线的中点位置当阈值，
逐帧跟踪髋部中点（横走时最稳），判断何时越过两条线。

适用：人横向穿过画面（从右到左或反向）。
"""
import sys

import cv2
import numpy as np
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

SRC = r"C:/Users/ZYburn/Downloads/VID_20261201_211159.mp4"
MODEL = r"D:/WORKBUDDYproject/pose-sppb/pose_landmarker_lite.task"

# 人工标注线中点（图像 x 坐标）
X_FROM = 1775.0   # 起点：红线（画面右侧）
X_TO = 151.0      # 终点：蓝线（画面左侧）
DIST_M = 4.0


def main():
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
            # 髋中点：横向移动时最稳定，不受两脚交替影响
            cx = (p[23].x + p[24].x) / 2 * w
            cy = (p[23].y + p[24].y) / 2 * h
            rows.append((i / fps, cx, cy))
        i += 1
    cap.release()
    lm.close()

    if not rows:
        print("没检测到人")
        return 1

    t = np.array([r[0] for r in rows])
    x = np.array([r[1] for r in rows])

    # 中值滤波
    k = 9
    pad = k // 2
    xp = np.pad(x, pad, mode="edge")
    xs = np.array([np.median(xp[i2:i2 + k]) for i2 in range(len(x))])

    print(f"有效帧 {len(t)}，时长 {t[-1]:.1f}s")
    print(f"髋部 x 范围 {xs.min():.0f} ~ {xs.max():.0f}")
    print(f"起点阈值 x<{X_FROM:.0f}，终点阈值 x<{X_TO:.0f}")

    t_from = t_to = None
    # 起点要从「x 最大处之后」开始找：
    # 之前那次穿过阈值是走向起点，不是出发。
    imax = int(np.argmax(xs))
    print(f"髋部最右位置出现在 {t[imax]:.2f}s (x={xs[imax]:.0f})")

    for i2 in range(imax, len(t)):
        if xs[i2] < X_FROM:
            t_from = t[i2]
            break
    if t_from is not None:
        for i2 in range(int(np.searchsorted(t, t_from)), len(t)):
            if xs[i2] < X_TO:
                t_to = t[i2]
                break

    print()
    if t_from is None:
        print("没越过起点线")
        return 2
    if t_to is None:
        print(f"越过起点 {t_from:.2f}s，但没走到终点线（最左 {xs.min():.0f}）")
        return 3

    dur = t_to - t_from
    print(f"过起点 {t_from:.2f}s → 过终点 {t_to:.2f}s")
    print(f"用时 {dur:.2f}s，速度 {DIST_M / dur:.2f} m/s")

    np.save(r"D:/WORKBUDDYproject/pose-sppb/samples/walk3_x.npy",
            np.stack([t, xs], axis=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
