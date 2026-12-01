"""balance_pose.py —— SPPB 三种站姿的特征提取与分类

特征（用像素坐标算，避免 x/y 归一化尺度不同的问题）：
    r_dx  两脚中心水平距离 / 肩宽
    r_dy  两脚中心垂直落差 / 脚长   （正面视角下代表前后错开）
    r_gap 两踝间距 / 肩宽

用法：
    python balance_pose.py            打印所有样本特征
    python balance_pose.py --classify 用规则分类并算准确率
"""
import argparse
import csv
import glob
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

ROOT = Path(r"D:/WORKBUDDYproject/pose-sppb")
DATA = ROOT / "datasets/balance/test"
MODEL = ROOT / "pose_landmarker_lite.task"
CLASSES = ["feet-together", "semi-tandem", "tandem", "no-balance"]


class Detector:
    def __init__(self):
        base = python.BaseOptions(model_asset_path=str(MODEL))
        opts = vision.PoseLandmarkerOptions(
            base_options=base,
            running_mode=vision.RunningMode.IMAGE,
            num_poses=1,
        )
        self.lm = vision.PoseLandmarker.create_from_options(opts)

    def landmarks(self, path):
        img = cv2.imread(str(path))
        if img is None:
            return None
        h, w = img.shape[:2]
        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        res = self.lm.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
        if not res.pose_landmarks:
            return None
        return [(p.x * w, p.y * h) for p in res.pose_landmarks[0]]

    def close(self):
        self.lm.close()


def dist(a, b):
    return float(np.hypot(a[0] - b[0], a[1] - b[1]))


def y_overlap_ratio(pts):
    """两只脚在竖直方向的投影重叠率。1 = 完全重合，越小说明前后错开越多。"""
    l_top, l_bot = sorted([pts[29][1], pts[31][1]])
    r_top, r_bot = sorted([pts[30][1], pts[32][1]])
    ov = min(l_bot, r_bot) - max(l_top, r_top)
    avg = ((l_bot - l_top) + (r_bot - r_top)) / 2
    return ov / avg if avg > 1 else 0.0


def features(pts):
    """pts 为像素坐标的 33 点"""
    shoulder = dist(pts[11], pts[12])
    ankle_gap = dist(pts[27], pts[28])

    foot_l = (pts[29], pts[31])   # 左脚跟、左脚尖
    foot_r = (pts[30], pts[32])
    len_l = dist(*foot_l)
    len_r = dist(*foot_r)
    foot_len = (len_l + len_r) / 2

    c_l = ((foot_l[0][0] + foot_l[1][0]) / 2, (foot_l[0][1] + foot_l[1][1]) / 2)
    c_r = ((foot_r[0][0] + foot_r[1][0]) / 2, (foot_r[0][1] + foot_r[1][1]) / 2)
    c = ((c_l[0] + c_r[0]) / 2, (c_l[1] + c_r[1]) / 2)

    if shoulder < 1 or foot_len < 1:
        return None

    return {
        "r_dx": abs(c_l[0] - c_r[0]) / shoulder,
        "r_dy": abs(c_l[1] - c_r[1]) / foot_len,
        "r_gap": ankle_gap / shoulder,
        "foot_sh": foot_len / shoulder,
        "r_ov": y_overlap_ratio(pts),
        "cy": c[1],
    }


def classify(f):
    """三层判断：
    横向拉得很开 -> 失稳；
    两脚竖直投影几乎重合 -> 并排；
    横向几乎重合但前后错开 -> 全足距；
    其余 -> 半足距。
    """
    if f["r_dx"] > 0.80:
        return "no-balance"
    if f["r_ov"] > 0.65:
        return "feet-together"
    if f["r_dx"] < 0.25:
        return "tandem"
    return "semi-tandem"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--classify", action="store_true")
    args = ap.parse_args()

    det = Detector()
    rows = []
    for cls in CLASSES:
        for p in sorted(glob.glob(str(DATA / cls / "*.jpg"))):
            pts = det.landmarks(p)
            if pts is None:
                rows.append({"file": Path(p).name, "label": cls, "ok": 0})
                continue
            f = features(pts)
            if f is None:
                rows.append({"file": Path(p).name, "label": cls, "ok": 0})
                continue
            rows.append({"file": Path(p).name, "label": cls, "ok": 1, **f})
    det.close()

    ok = [r for r in rows if r.get("ok")]
    print(f"检出 {len(ok)}/{len(rows)} 张\n")

    if args.classify:
        hit = 0
        for r in ok:
            pred = classify(r)
            mark = "OK " if pred == r["label"] else "ERR"
            if pred == r["label"]:
                hit += 1
            print(f"  {mark} 真实 {r['label']:<14} 预测 {pred:<14} "
                  f"dx={r['r_dx']:.2f} dy={r['r_dy']:.2f} gap={r['r_gap']:.2f}")
        print(f"\n准确率 {hit}/{len(ok)} = {hit / len(ok) * 100:.1f}%")
        return 0

    print(f"{'类别':<16}{'dx':>6}{'dy':>6}{'gap':>6}{'ov':>6}{'foot/sh':>8}")
    for cls in CLASSES:
        sub = [r for r in ok if r["label"] == cls]
        if not sub:
            continue
        dx = np.mean([r["r_dx"] for r in sub])
        dy = np.mean([r["r_dy"] for r in sub])
        gp = np.mean([r["r_gap"] for r in sub])
        ov = np.mean([r["r_ov"] for r in sub])
        fs = np.mean([r["foot_sh"] for r in sub])
        print(f"{cls:<16}{dx:>6.2f}{dy:>6.2f}{gp:>6.2f}{ov:>6.2f}{fs:>8.2f}")

    out = ROOT / "samples" / "balance_features.csv"
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["file", "label", "ok", "r_dx", "r_dy", "r_gap", "foot_sh", "r_ov", "cy"])
        w.writeheader()
        w.writerows(rows)
    print(f"\n明细: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
