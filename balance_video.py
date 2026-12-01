"""balance_video.py —— 视频滑窗投票判定 SPPB 站姿

单帧分类会因为脚部关键点抖动而误判，但误判方向随机，多帧投票能对冲。
流程：逐帧分类 -> 滑窗多数票 -> 合并成稳定段 -> 输出每段姿势与置信度

用法：
    python balance_video.py 视频路径
"""
import sys
from collections import Counter
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

from balance_pose import classify, features

ROOT = Path(r"D:/WORKBUDDYproject/pose-sppb")
MODEL = ROOT / "pose_landmarker_lite.task"

LABEL_CN = {
    "feet-together": "并排",
    "semi-tandem": "半足距",
    "tandem": "全足距",
    "no-balance": "失稳/分腿",
}


def frame_labels(video):
    base = python.BaseOptions(model_asset_path=str(MODEL))
    opts = vision.PoseLandmarkerOptions(
        base_options=base,
        running_mode=vision.RunningMode.VIDEO,
        num_poses=1,
        min_pose_detection_confidence=0.5,
        min_tracking_confidence=0.5,
    )
    lm = vision.PoseLandmarker.create_from_options(opts)

    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    out = []
    i = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        h, w = frame.shape[:2]
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        res = lm.detect_for_video(
            mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), int(i * 1000 / fps)
        )
        t = i / fps
        if res.pose_landmarks:
            pts = [(p.x * w, p.y * h) for p in res.pose_landmarks[0]]
            f = features(pts)
            out.append((t, classify(f) if f else None))
        else:
            out.append((t, None))
        i += 1

    cap.release()
    lm.close()
    return out, fps


def smooth(labels, win=30):
    """滑窗多数票，win 为窗口帧数"""
    half = win // 2
    out = []
    for i, (t, _) in enumerate(labels):
        window = [l for _, l in labels[max(0, i - half):i + half + 1] if l]
        out.append((t, Counter(window).most_common(1)[0][0] if window else None))
    return out


def segments(labels, min_dur=1.5):
    segs = []
    cur, start = None, None
    for t, lab in labels:
        if lab != cur:
            if cur is not None and start is not None:
                segs.append([start, t, cur])
            cur, start = lab, t
    if cur is not None and start is not None:
        segs.append([start, labels[-1][0], cur])
    return [s for s in segs if s[1] - s[0] >= min_dur]


def confidence(labels, seg):
    sub = [l for t, l in labels if seg[0] <= t <= seg[1] and l]
    if not sub:
        return 0.0
    return sum(1 for l in sub if l == seg[2]) / len(sub)


def main():
    if len(sys.argv) < 2:
        print("用法: python balance_video.py 视频路径")
        return 1

    video = Path(sys.argv[1])
    print(f"分析 {video.name} ...")
    raw, fps = frame_labels(video)
    detected = sum(1 for _, l in raw if l)
    print(f"{len(raw)} 帧, 检出 {detected}, 帧率 {fps:.2f}")

    sm = smooth(raw)
    segs = segments(sm)

    print()
    print(f"{'段':<4}{'起止':<18}{'时长':>7}{'判定':<10}{'置信度':>8}")
    print("-" * 50)
    for i, s in enumerate(segs, 1):
        conf = confidence(sm, s)
        print(f"{i:<4}{s[0]:5.1f}s - {s[1]:5.1f}s{'':<3}{s[1]-s[0]:>6.1f}s"
              f"{LABEL_CN.get(s[2], s[2]):<12}{conf * 100:>6.0f}%")

    print()
    print("单帧原始分布:", dict(Counter(l for _, l in raw if l)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
