"""find_corners.py —— 自动检测地面砖角，输出可视化

用于横屏走廊图：砖缝在画面下半部，检测两组近似垂直的线段，求交点聚类。
"""
import sys

import cv2
import numpy as np

SRC = r"D:/WORKBUDDYproject/pose-sppb/samples/walk3_marked.png"
OUT = r"D:/WORKBUDDYproject/pose-sppb/samples/walk3_corners.jpg"


def main():
    img = cv2.imdecode(np.fromfile(SRC, dtype=np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        print("读不到图")
        return 1
    h, w = img.shape[:2]
    print(f"图像 {w}x{h}")

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(cv2.GaussianBlur(gray, (5, 5), 0), 40, 110)
    raw = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=60,
                          minLineLength=110, maxLineGap=10)
    if raw is None:
        print("没检测到线段")
        return 1

    segs = np.asarray(raw).reshape(-1, 4)
    print(f"线段 {len(segs)}")

    hor, ver = [], []
    for x1, y1, x2, y2 in segs:
        if min(y1, y2) < h * 0.5:
            continue
        ang = abs(np.degrees(np.arctan2(y2 - y1, x2 - x1)))
        if ang < 25:
            hor.append((x1, y1, x2, y2))
        elif abs(ang - 90) < 25:
            ver.append((x1, y1, x2, y2))
    print(f"地面横线 {len(hor)}，竖线 {len(ver)}")

    def inter(a, b):
        x1, y1, x2, y2 = a
        x3, y3, x4, y4 = b
        d = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
        if abs(d) < 1e-6:
            return None
        px = ((x1 * y2 - y1 * x2) * (x3 - x4) - (x1 - x2) * (x3 * y4 - y3 * x4)) / d
        py = ((x1 * y2 - y1 * x2) * (y3 - y4) - (y1 - y2) * (x3 * y4 - y3 * x4)) / d
        return px, py

    def seg_dist(p, s):
        x, y = p
        x1, y1, x2, y2 = s
        dx, dy = x2 - x1, y2 - y1
        L = dx * dx + dy * dy
        if L < 1:
            return 9e9
        t = max(0, min(1, ((x - x1) * dx + (y - y1) * dy) / L))
        return float(np.hypot(x - (x1 + t * dx), y - (y1 + t * dy)))

    cand = []
    for a in hor:
        for b in ver:
            p = inter(a, b)
            if p is None:
                continue
            if not (0 <= p[0] < w and h * 0.5 <= p[1] < h):
                continue
            if seg_dist(p, a) > 30 or seg_dist(p, b) > 30:
                continue
            cand.append(p)

    cand.sort(key=lambda q: (q[1], q[0]))
    merged = []
    for p in cand:
        if all(np.hypot(p[0] - q[0], p[1] - q[1]) > 30 for q in merged):
            merged.append(p)

    print(f"候选交点 {len(cand)}，去重 {len(merged)}")
    vis = img.copy()
    for i, (x, y) in enumerate(merged):
        cv2.circle(vis, (int(x), int(y)), 7, (0, 255, 0), 2)
        cv2.putText(vis, str(i), (int(x) + 9, int(y) - 6),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 2)
    cv2.imwrite(OUT, vis)
    print(f"已保存 {OUT}")
    for i, (x, y) in enumerate(merged):
        print(f"  #{i}: ({x:.0f}, {y:.0f})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
