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


def foot_decompose(pts):
    """把两脚中心的位移分解到「沿脚长」和「垂直脚」两个方向。

    这样得到的量跟机位角度无关：不管相机正对还是斜侧，
    「前后错开」永远落在脚自己的朝向上，不会被投影搅乱。
    """
    ul = np.array(pts[31]) - np.array(pts[29])
    ur = np.array(pts[32]) - np.array(pts[30])
    foot_len = (np.linalg.norm(ul) + np.linalg.norm(ur)) / 2
    if foot_len < 1:
        return None

    u = ul / (np.linalg.norm(ul) + 1e-6) + ur / (np.linalg.norm(ur) + 1e-6)
    u = u / (np.linalg.norm(u) + 1e-6)
    perp = np.array([-u[1], u[0]])

    c_l = (np.array(pts[29]) + np.array(pts[31])) / 2
    c_r = (np.array(pts[30]) + np.array(pts[32])) / 2
    d = c_l - c_r

    return abs(float(d @ u)) / foot_len, abs(float(d @ perp)) / foot_len, foot_len


def features(pts):
    """pts 为像素坐标的 33 点"""
    res = foot_decompose(pts)
    if res is None:
        return None
    along, across, foot_len = res

    shoulder = dist(pts[11], pts[12])
    if shoulder < 1:
        return None

    return {
        "along": along,      # 前后错开，以脚长为单位
        "across": across,    # 左右分开，以脚长为单位
        "r_gap": dist(pts[27], pts[28]) / shoulder,
        "foot_px": foot_len,
    }


def classify(f):
    """按「前后错开」优先判断：
    前后错开超过 0.7 个脚长 -> 全足距；
    前后几乎对齐、左右明显分开 -> 并排；
    两头都不明显 -> 半足距（两脚重叠一半）。
    """
    if f["along"] > 0.70:
        return "tandem"
    if f["across"] > 0.70:
        return "feet-together"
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
                  f"前后={r['along']:.2f} 左右={r['across']:.2f} gap={r['r_gap']:.2f}")
        print(f"\n准确率 {hit}/{len(ok)} = {hit / len(ok) * 100:.1f}%")
        return 0

    print(f"{'类别':<16}{'前后':>7}{'左右':>7}{'gap':>7}{'脚长px':>8}")
    for cls in CLASSES:
        sub = [r for r in ok if r["label"] == cls]
        if not sub:
            continue
        al = np.mean([r["along"] for r in sub])
        ac = np.mean([r["across"] for r in sub])
        gp = np.mean([r["r_gap"] for r in sub])
        fp = np.mean([r["foot_px"] for r in sub])
        print(f"{cls:<16}{al:>7.2f}{ac:>7.2f}{gp:>7.2f}{fp:>8.0f}")

    out = ROOT / "samples" / "balance_features.csv"
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["file", "label", "ok", "along", "across", "r_gap", "foot_px"])
        w.writeheader()
        w.writerows(rows)
    print(f"\n明细: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
