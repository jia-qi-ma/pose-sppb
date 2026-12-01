"""check_frame.py —— 把算法判定的「站直瞬间」截出来，供人工逐帧核对

用法：
    python check_frame.py 185105

输出：samples/check_<编号>.jpg，上下两行分别是第 1 次和第 5 次站直的判定帧及前后各两帧。
"""
import sys

import cv2
import numpy as np

from compare_stopwatch import first_stable_sit, thresholds
from count_sts import detect_events, fill_and_smooth, load_series

NAME = sys.argv[1] if len(sys.argv) > 1 else "185105"
SRC = rf"C:/Users/ZYburn/Downloads/VID_20261201_{NAME}.mp4"
OUT = rf"D:/WORKBUDDYproject/pose-sppb/samples/check_{NAME}.jpg"


def main():
    t, y = load_series(rf"D:/WORKBUDDYproject/pose-sppb/samples/b_{NAME}.csv")
    y = fill_and_smooth(y)
    fps = 1.0 / np.median(np.diff(t))
    events, _, _ = detect_events(y, fps)

    k = first_stable_sit(events, t)
    stands = [f for f, s in events[k + 1:] if s == "stand"][:5]
    _, th_stand = thresholds(y)

    def precise(f):
        for m in range(max(0, f - 15), f + 1):
            if y[m] < th_stand:
                return m
        return f

    targets = [("1st", precise(stands[0])), ("5th", precise(stands[4]))]

    cap = cv2.VideoCapture(SRC)
    rows = []
    for label, fidx in targets:
        cells = []
        for off in (-2, -1, 0, 1, 2):
            cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, fidx + off))
            ok, f = cap.read()
            if not ok:
                f = np.zeros((144, 256, 3), np.uint8)
            f = cv2.resize(f, (256, 144))
            if off == 0:
                cv2.rectangle(f, (1, 1), (254, 142), (0, 0, 255), 2)
            cv2.putText(f, f"{off * 33:+d}ms", (6, 132),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.48, (0, 255, 255), 1, cv2.LINE_AA)
            cells.append(f)
        row = np.hstack(cells)
        cv2.putText(row, label, (6, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2, cv2.LINE_AA)
        rows.append(row)
        print(f"{label}: frame {fidx}, t={t[fidx]:.2f}s, hip_y={y[fidx]:.3f} (threshold {th_stand:.3f})")

    cap.release()
    cv2.imwrite(OUT, np.vstack(rows))
    print("saved", OUT)


if __name__ == "__main__":
    main()
