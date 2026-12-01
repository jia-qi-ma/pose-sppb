"""ground_calib.py —— 找地面砖缝交点，为透视校正做准备

用法：
    python ground_calib.py            检测线段 + 自动求交点，输出可视化
    python ground_calib.py --frame N  指定用第 N 帧标定（默认自动挑人最少的一帧）
"""
import argparse
import sys
from pathlib import Path

import cv2
import numpy as np

SRC = r"C:/Users/ZYburn/Downloads/VID_20261201_201114.mp4"
OUT = Path(r"D:/WORKBUDDYproject/pose-sppb/samples")


def pick_frame(video):
    """挑一帧地面最干净的：人在画面里占的比例小"""
    cap = cv2.VideoCapture(video)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    best, best_score = 0, 1e9
    for idx in range(total - 1, 0, -max(1, total // 20)):
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, f = cap.read()
        if not ok:
            continue
        h, w = f.shape[:2]
        ground = f[int(h * 0.5):, :]
        g = cv2.cvtColor(ground, cv2.COLOR_BGR2GRAY)
        # 地砖区域应该纹理均匀，方差小说明没被大物体挡住
        score = float(np.var(g))
        if score < best_score:
            best, best_score = idx, score
    cap.release()
    return best


def detect(video, idx=None):
    cap = cv2.VideoCapture(video)
    if idx is None:
        idx = pick_frame(video)
    cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
    ok, frame = cap.read()
    cap.release()
    if not ok:
        raise SystemExit("读不到帧")

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(cv2.GaussianBlur(gray, (5, 5), 0), 40, 120)
    raw = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=70,
                          minLineLength=100, maxLineGap=15)
    segs = np.asarray(raw).reshape(-1, 4) if raw is not None else np.zeros((0, 4))
    return frame, edges, segs, idx


def split_hv(segs, h_img):
    hor, ver = [], []
    for x1, y1, x2, y2 in segs:
        ang = abs(np.degrees(np.arctan2(y2 - y1, x2 - x1)))
        if min(y1, y2) < h_img * 0.45:      # 只看地面区域
            continue
        if ang < 20:
            hor.append((x1, y1, x2, y2))
        elif ang > 70:
            ver.append((x1, y1, x2, y2))
    return hor, ver


def intersect(s1, s2):
    x1, y1, x2, y2 = s1
    x3, y3, x4, y4 = s2
    den = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    if abs(den) < 1e-6:
        return None
    px = ((x1 * y2 - y1 * x2) * (x3 - x4) - (x1 - x2) * (x3 * y4 - y3 * x4)) / den
    py = ((x1 * y2 - y1 * x2) * (y3 - y4) - (y1 - y2) * (x3 * y4 - y3 * x4)) / den
    return px, py


def pt_seg_dist(p, s):
    x, y = p
    x1, y1, x2, y2 = s
    dx, dy = x2 - x1, y2 - y1
    L2 = dx * dx + dy * dy
    if L2 < 1:
        return np.hypot(x - x1, y - y1)
    t = max(0, min(1, ((x - x1) * dx + (y - y1) * dy) / L2))
    return np.hypot(x - (x1 + t * dx), y - (y1 + t * dy))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frame", type=int, default=None)
    args = ap.parse_args()

    frame, edges, segs, idx = detect(SRC, args.frame)
    h, w = frame.shape[:2]
    print(f"标定帧 #{idx}, 尺寸 {w}x{h}, 线段 {len(segs)}")

    hor, ver = split_hv(segs, h)
    print(f"地面横线 {len(hor)}, 竖线 {len(ver)}")

    pts = []
    for a in hor:
        for b in ver:
            p = intersect(a, b)
            if p is None:
                continue
            x, y = p
            if not (0 <= x < w and h * 0.45 <= y < h):
                continue
            if pt_seg_dist(p, a) > 35 or pt_seg_dist(p, b) > 35:
                continue
            pts.append(p)

    # 聚类去重
    pts.sort(key=lambda q: (q[1], q[0]))
    merged = []
    for p in pts:
        if all(np.hypot(p[0] - q[0], p[1] - q[1]) > 25 for q in merged):
            merged.append(p)
    print(f"候选交点 {len(pts)}, 去重后 {len(merged)}")

    vis = frame.copy()
    for i, (x, y) in enumerate(merged):
        cv2.circle(vis, (int(x), int(y)), 8, (0, 0, 255), 2)
        cv2.putText(vis, str(i), (int(x) + 10, int(y) - 8),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)

    cv2.imwrite(str(OUT / "calib_points.jpg"), vis)
    cv2.imwrite(str(OUT / "calib_frame.jpg"), frame)
    print("已保存 calib_points.jpg / calib_frame.jpg")
    for i, (x, y) in enumerate(merged):
        print(f"  #{i}: ({x:.0f}, {y:.0f})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
