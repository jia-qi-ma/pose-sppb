"""抓一帧摄像头画面，跑姿态检测，保存带骨架和编号的截图。

用法：
    .venv\\Scripts\\python.exe snapshot.py [输出文件名]

用来验证「摄像头 -> 模型 -> 画骨架」这条链路是否通，
顺便生成一张带编号的图，方便认关键点。
"""
import sys
import time

import cv2
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

from live_pose import MODEL_PATH, draw


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "snapshot.jpg"

    base = python.BaseOptions(model_asset_path=str(MODEL_PATH))
    opts = vision.PoseLandmarkerOptions(
        base_options=base,
        running_mode=vision.RunningMode.VIDEO,
        num_poses=1,
    )
    landmarker = vision.PoseLandmarker.create_from_options(opts)

    cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    if not cap.isOpened():
        print("CAMERA FAIL: 摄像头打不开，检查是否被占用")
        return 1

    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

    t0 = time.monotonic()
    best = None
    last = None
    hit = 0

    for _ in range(60):
        ok, frame = cap.read()
        if not ok:
            continue
        last = frame.copy()

        frame = cv2.flip(frame, 1)
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        ts = int((time.monotonic() - t0) * 1000)
        result = landmarker.detect_for_video(mp_img, ts)

        if result.pose_landmarks:
            hit += 1
            draw(frame, result.pose_landmarks[0], True)
            best = frame

    cap.release()
    landmarker.close()

    if best is None:
        print(f"NO POSE: 抓到 {hit}/60 帧有人")
        if last is not None:
            cv2.imwrite(out, last)
            print("SAVED_RAW", out)
        return 2

    cv2.imwrite(out, best)
    print(f"OK: {hit}/60 帧检出人体，已保存 {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
