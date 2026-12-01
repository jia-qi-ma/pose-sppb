"""build_grid.py —— 用人工标注的砖角建立地面坐标系

人工在 calib_frame 上标了 12 行 × 2 列砖角，砖边长 40cm。
这里拟合单应矩阵，把整条走廊的地面映射到俯视平面。

关键假设：相邻两行相隔一块砖（40cm）；两列之间也隔一块砖。
若回投误差偏大，说明列间距假设不对，改 COL_CM 再试。
"""
import cv2
import numpy as np

TILE = 40.0
COL_CM = TILE   # 两列之间的实际距离，先按一块砖算

# 人工标注（图像坐标），按行从上（远）到下（近）
# 最远那行（y≈511）砖缝太细，标注偏差 30cm，已剔除
PAIRS = [
    ((409.5, 546.5), (541.5, 546.5)),
    ((410.0, 574.5), (549.0, 573.0)),
    ((405.0, 604.0), (561.0, 605.0)),
    ((400.5, 643.0), (572.5, 640.5)),
    ((395.5, 686.0), (587.0, 685.1)),
    ((392.5, 743.1), (603.5, 742.0)),
    ((382.1, 816.6), (625.1, 813.1)),
    ((370.0, 915.0), (659.5, 910.6)),
    ((350.1, 1053.1), (701.5, 1046.5)),
    ((330.5, 1266.5), (770.6, 1254.1)),
    ((293.5, 1639.0), (886.1, 1614.1)),
]


def build(col_cm=COL_CM):
    src, dst = [], []
    for i, (l, r) in enumerate(PAIRS):
        src.append(l); dst.append((0.0, i * TILE))
        src.append(r); dst.append((col_cm, i * TILE))
    src = np.float32(src)
    dst = np.float32(dst)
    H, _ = cv2.findHomography(src, dst, cv2.RANSAC, 3.0)
    back = cv2.perspectiveTransform(src.reshape(-1, 1, 2), H).reshape(-1, 2)
    err = np.abs(back - dst)
    return H, err.max(), err.mean()


if __name__ == "__main__":
    H, mx, mean = build(COL_CM)
    print(f"采用列间距 {COL_CM:.0f}cm：最大回投误差 {mx:.2f}cm，平均 {mean:.2f}cm")
    print(f"纵向覆盖 {len(PAIRS) * TILE / 100:.2f} 米\n")

    src, dst = [], []
    for i, (l, r) in enumerate(PAIRS):
        src.append(l); dst.append((0.0, i * TILE))
        src.append(r); dst.append((COL_CM, i * TILE))
    src = np.float32(src)
    dst = np.float32(dst)
    back = cv2.perspectiveTransform(src.reshape(-1, 1, 2), H).reshape(-1, 2)
    err = np.linalg.norm(back - dst, axis=1)

    print(f"{'行':>3}{'列':>4}{'图像点':>20}{'回投误差':>10}")
    for k in range(len(PAIRS)):
        for c in (0, 1):
            idx = k * 2 + c
            flag = "  <-- 偏差大" if err[idx] > 5 else ""
            print(f"{k:>3}{c:>4}   ({src[idx][0]:6.1f},{src[idx][1]:6.1f})"
                  f"{err[idx]:>9.2f}cm{flag}")
