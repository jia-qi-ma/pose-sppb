"""live_pose.py —— 摄像头实时骨架（MediaPipe 1.x Tasks API）

用法：
    .venv\\Scripts\\python.exe live_pose.py          正常显示
    .venv\\Scripts\\python.exe live_pose.py --ids    额外显示关键点编号

按键：q 退出，s 保存截图
"""
import sys
import time

import cv2
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

MODEL_PATH = r"D:/WORKBUDDYproject/pose-sppb/pose_landmarker_lite.task"

# 33 点骨架连线（官方拓扑，自己手写比调 drawing_utils 省事）
CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 7), (0, 4), (4, 5), (5, 6), (6, 8),
    (9, 10),
    (11, 12), (11, 13), (13, 15), (15, 17), (15, 19), (17, 19),
    (12, 14), (14, 16), (16, 18), (16, 20), (18, 20),
    (11, 23), (12, 24), (23, 24),
    (23, 25), (25, 27), (27, 29), (29, 31), (27, 31),
    (24, 26), (26, 28), (28, 30), (30, 32), (28, 32),
]


def draw(frame, landmarks, show_ids):
    h, w = frame.shape[:2]
    pts = [(int(p.x * w), int(p.y * h)) for p in landmarks]

    for a, b in CONNECTIONS:
        if landmarks[a].visibility < 0.5 or landmarks[b].visibility < 0.5:
            continue
        cv2.line(frame, pts[a], pts[b], (0, 255, 0), 2)

    for i, p in enumerate(landmarks):
        color = (0, 255, 0) if p.visibility >= 0.5 else (0, 0, 255)
        cv2.circle(frame, pts[i], 4, color, -1)
        if show_ids:
            cv2.putText(frame, str(i), (pts[i][0] + 6, pts[i][1] - 6),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 0), 1, cv2.LINE_AA)


def main():
    show_ids = "--ids" in sys.argv

    base = python.BaseOptions(model_asset_path=MODEL_PATH)
    opts = vision.PoseLandmarkerOptions(
        base_options=base,
        running_mode=vision.RunningMode.VIDEO,
        num_poses=1,
        min_pose_detection_confidence=0.5,
        min_pose_presence_confidence=0.5,
        min_tracking_confidence=0.5,
    )
    landmarker = vision.PoseLandmarker.create_from_options(opts)

    cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    if not cap.isOpened():
        print("摄像头打不开：检查是否被其他程序占用，或换个 USB 口")
        return
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

    t0 = time.monotonic()
    last = t0
    fps = 0.0

    while True:
        ok, frame = cap.read()
        if not ok:
            break

        frame = cv2.flip(frame, 1)  # 镜像，符合自拍直觉
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)

        # VIDEO 模式要求时间戳单调递增，单位毫秒
        ts = int((time.monotonic() - t0) * 1000)
        result = landmarker.detect_for_video(mp_img, ts)

        if result.pose_landmarks:
            draw(frame, result.pose_landmarks[0], show_ids)
        else:
            cv2.putText(frame, "NO POSE", (30, 70), cv2.FONT_HERSHEY_SIMPLEX,
                        1.2, (0, 0, 255), 3)

        now = time.monotonic()
        fps = 0.9 * fps + 0.1 / max(now - last, 1e-6)
        last = now
        h = frame.shape[0]
        cv2.putText(frame, f"FPS {fps:.1f}", (30, h - 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)

        cv2.imshow("pose-sppb  |  q quit  |  s snap", frame)
        key = cv2.waitKey(1) & 0xFF
        if key == ord("q"):
            break
        if key == ord("s"):
            name = f"snapshot_{int(time.time())}.jpg"
            cv2.imwrite(name, frame)
            print("saved", name)

    cap.release()
    cv2.destroyAllWindows()
    landmarker.close()


if __name__ == "__main__":
    main()
