"""analyze_video.py —— 离线视频姿态分析

用法：
    .venv\\Scripts\\python.exe analyze_video.py 视频路径
    .venv\\Scripts\\python.exe analyze_video.py 视频路径 --max-frames 300
    .venv\\Scripts\\python.exe analyze_video.py 视频路径 -o out.mp4 --csv out.csv

输出：
    默认在视频同目录生成 <名字>_pose.mp4（带骨架）和 <名字>_pose.csv（每帧 33 点坐标）
"""
import argparse
import csv
import time
from pathlib import Path

import cv2
import numpy as np
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

from live_pose import MODEL_PATH, draw


def calc_angle(a, b, c):
    """三点夹角（度），b 为顶点。用 2D 坐标。"""
    ba = np.array([a[0] - b[0], a[1] - b[1]], dtype=float)
    bc = np.array([c[0] - b[0], c[1] - b[1]], dtype=float)
    denom = np.linalg.norm(ba) * np.linalg.norm(bc)
    if denom < 1e-6:
        return float("nan")
    cos = np.clip(np.dot(ba, bc) / denom, -1.0, 1.0)
    return float(np.degrees(np.arccos(cos)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("-o", "--out", default=None)
    ap.add_argument("--csv", default=None)
    ap.add_argument("--max-frames", type=int, default=0, help="0 = 全部")
    ap.add_argument("--ids", action="store_true", help="视频里显示关键点编号")
    ap.add_argument("--no-video", action="store_true", help="不写骨架视频（只出 CSV，快很多）")
    args = ap.parse_args()

    src = Path(args.video)
    out_video = Path(args.out) if args.out else src.with_name(src.stem + "_pose.mp4")
    out_csv = Path(args.csv) if args.csv else src.with_name(src.stem + "_pose.csv")

    cap = cv2.VideoCapture(str(src))
    if not cap.isOpened():
        print("打不开视频:", src)
        return 1

    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    print(f"视频 {w}x{h} @ {fps:.2f}fps, 共 {total} 帧")

    # 先建检测器：模型路径必须传字符串，Path 对象会在 to_ctypes 里报错
    base = python.BaseOptions(model_asset_path=str(MODEL_PATH))
    opts = vision.PoseLandmarkerOptions(
        base_options=base,
        running_mode=vision.RunningMode.VIDEO,
        num_poses=1,
        min_pose_detection_confidence=0.5,
        min_tracking_confidence=0.5,
    )
    landmarker = vision.PoseLandmarker.create_from_options(opts)

    # 检测器建好后再开写入器，避免中途失败留下空视频文件
    writer = None
    if not args.no_video:
        writer = cv2.VideoWriter(str(out_video), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))

    header = ["frame", "t"]
    for i in range(33):
        header += [f"p{i}_x", f"p{i}_y", f"p{i}_v"]
    header += ["elbow_l", "elbow_r", "knee_l", "knee_r", "hip_l", "hip_r"]

    f_csv = open(out_csv, "w", newline="", encoding="utf-8")
    cw = csv.writer(f_csv)
    cw.writerow(header)

    idx = 0
    hit = 0
    t_start = time.monotonic()

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if args.max_frames and idx >= args.max_frames:
            break

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        ts = int(idx * 1000 / fps)
        result = landmarker.detect_for_video(mp_img, ts)

        row = [idx, round(idx / fps, 3)]
        if result.pose_landmarks:
            hit += 1
            lm = result.pose_landmarks[0]
            for p in lm:
                row += [round(p.x, 5), round(p.y, 5), round(p.visibility, 3)]

            pts = [(p.x * w, p.y * h) for p in lm]
            row += [
                round(calc_angle(pts[11], pts[13], pts[15]), 2),  # 左肘
                round(calc_angle(pts[12], pts[14], pts[16]), 2),  # 右肘
                round(calc_angle(pts[23], pts[25], pts[27]), 2),  # 左膝
                round(calc_angle(pts[24], pts[26], pts[28]), 2),  # 右膝
                round(calc_angle(pts[11], pts[23], pts[25]), 2),  # 左髋
                round(calc_angle(pts[12], pts[24], pts[26]), 2),  # 右髋
            ]
            draw(frame, lm, args.ids)
        else:
            row += [""] * 99 + [""] * 6
            cv2.putText(frame, "NO POSE", (30, 60), cv2.FONT_HERSHEY_SIMPLEX,
                        1.2, (0, 0, 255), 3)

        cw.writerow(row)
        if writer is not None:
            writer.write(frame)
        idx += 1

        if idx % 100 == 0:
            print(f"  {idx} 帧, 检出 {hit}")

    cap.release()
    if writer is not None:
        writer.release()
    landmarker.close()
    f_csv.close()

    dt = time.monotonic() - t_start
    print(f"完成: {idx} 帧, 检出率 {hit / max(idx, 1) * 100:.1f}%, 耗时 {dt:.1f}s ({idx / dt:.1f} fps)")
    if writer is not None:
        print("骨架视频:", out_video)
    print("数据 CSV:", out_csv)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
