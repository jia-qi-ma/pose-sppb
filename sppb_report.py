"""sppb_report.py —— 合成 SPPB 报告（平衡 + 4 米步速 + 5 次起坐）

用法：
    python sppb_report.py --sts 起坐.mp4 --balance 平衡.mp4
    python sppb_report.py --walk 步速.mp4 --walk-from 1775 --walk-to 151
    python sppb_report.py --sts a.mp4 --balance b.mp4 --walk c.mp4 --walk-from 1775 --walk-to 151

--walk-from / --walk-to 是两条起止线中点的图像 x 坐标（像素），由人工标注帧读出。

评分依据 WS/T 888—2026 附录 B.3：
    平衡  并排 10s=1分，半足 10s=1分，全足 10s=2分（3-9s 得 1 分），满分 4
    步速  <4.82s=4分，4.83-6.20s=3分，6.21-8.70s=2分，>8.70s=1分，满分 4
    起坐  <=11.19s=4分，11.2-13.69s=3分，13.7-16.69s=2分，>=16.7s=1分，满分 4
"""
import argparse
import sys
from pathlib import Path

import cv2
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import mediapipe as mp
import numpy as np
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

from balance_video import frame_labels, segments, smooth
from run_sppb import analyze, score_5xsts, to_csv

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

ROOT = Path(r"D:/WORKBUDDYproject/pose-sppb")
MODEL = ROOT / "pose_landmarker_lite.task"
HOLD = 10.0
# 滑窗投票会在切换点吃掉头尾各约 0.5 秒，这里给一点容差
TOL = 0.35


def refine_bounds(raw, seg):
    """用未平滑的原始标签重新确定段边界，避免平滑把段长吃短。"""
    lab = seg[2]
    ts = sorted(t for t, l in raw if l == lab and seg[0] - 1.5 <= t <= seg[1] + 1.5)
    if len(ts) < 10:
        return seg[0], seg[1]
    lo = ts[max(0, int(len(ts) * 0.03) - 1)]
    hi = ts[min(len(ts) - 1, int(len(ts) * 0.97))]
    return lo, hi


def balance_score(segs):
    best = {}
    for start, end, lab in segs:
        best[lab] = max(best.get(lab, 0.0), end - start)

    sb = best.get("feet-together", 0.0)
    st = best.get("semi-tandem", 0.0)
    td = best.get("tandem", 0.0)

    parts = [1 if sb >= HOLD - TOL else 0,
             1 if st >= HOLD - TOL else 0,
             2 if td >= HOLD - TOL else (1 if td >= 3.0 else 0)]

    return sum(parts), [("并排", sb, parts[0], 1),
                        ("半足距", st, parts[1], 1),
                        ("全足距", td, parts[2], 2)]


def score_walk(sec):
    if sec < 4.83:
        return 4
    if sec <= 6.20:
        return 3
    if sec <= 8.70:
        return 2
    return 1


def walk_measure(video, x_from, x_to, dist_m=4.0):
    """用髋部横向位移判过两条线的时刻。人横向穿画面时最稳。"""
    base = python.BaseOptions(model_asset_path=str(MODEL))
    opts = vision.PoseLandmarkerOptions(
        base_options=base, running_mode=vision.RunningMode.VIDEO, num_poses=1,
        min_pose_detection_confidence=0.5, min_tracking_confidence=0.5)
    lm = vision.PoseLandmarker.create_from_options(opts)

    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    rows = []
    i = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        h, w = frame.shape[:2]
        res = lm.detect_for_video(
            mp.Image(image_format=mp.ImageFormat.SRGB,
                     data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)),
            int(i * 1000 / fps))
        if res.pose_landmarks:
            p = res.pose_landmarks[0]
            rows.append((i / fps, (p[23].x + p[24].x) / 2 * w))
        i += 1
    cap.release()
    lm.close()

    if not rows:
        return None

    t = np.array([r[0] for r in rows])
    x = np.array([r[1] for r in rows])
    k = 9
    pad = k // 2
    xp = np.pad(x, pad, mode="edge")
    xs = np.array([np.median(xp[i2:i2 + k]) for i2 in range(len(x))])

    # 起点从最右位置之后开始找：之前那次过线是走向起点，不是出发
    imax = int(np.argmax(xs))
    t_from = t_to = None
    for i2 in range(imax, len(t)):
        if xs[i2] < x_from:
            t_from = t[i2]
            break
    if t_from is not None:
        for i2 in range(int(np.searchsorted(t, t_from)), len(t)):
            if xs[i2] < x_to:
                t_to = t[i2]
                break

    if t_from is None or t_to is None:
        return None
    return t_to - t_from, dist_m / (t_to - t_from), t, xs, t_from, t_to


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sts", help="5 次起坐视频")
    ap.add_argument("--balance", help="平衡姿势视频")
    ap.add_argument("--walk", help="4 米步速视频")
    ap.add_argument("--walk-from", type=float, default=None, help="起点线中点 x（像素）")
    ap.add_argument("--walk-to", type=float, default=None, help="终点线中点 x（像素）")
    ap.add_argument("--tag", default=None, help="报告文件名标记")
    args = ap.parse_args()

    if not any([args.sts, args.balance, args.walk]):
        print("至少要给一段视频")
        return 1
    if args.walk and (args.walk_from is None or args.walk_to is None):
        print("给了步速视频就必须给 --walk-from 和 --walk-to")
        return 1

    total = 0
    lines = []
    bal_detail = sts_detail = walk_detail = None

    # ---------- 平衡 ----------
    if args.balance:
        print(f"分析平衡视频: {Path(args.balance).name}")
        raw, _ = frame_labels(Path(args.balance))
        sm = smooth(raw)
        segs = []
        for s in segments(sm):
            a, b = refine_bounds(raw, s)
            segs.append([a, b, s[2]])
        score, bal_detail = balance_score(segs)
        total += score

        lines.append("平衡项")
        for name, dur, sc, full in bal_detail:
            lines.append(f"  {name:<6}{dur:>6.1f}s   {sc}/{full} 分")
        lines.append(f"  小计      {score}/4 分")

    # ---------- 步速 ----------
    if args.walk:
        print(f"分析步速视频: {Path(args.walk).name}")
        res = walk_measure(args.walk, args.walk_from, args.walk_to)
        lines.append("")
        lines.append("4 米步速")
        if res is None:
            lines.append("  未能判定起止，检查起止线坐标")
        else:
            dur, speed, t, xs, tf, tt = res
            sc = score_walk(dur)
            total += sc
            walk_detail = (t, xs, tf, tt, dur, speed, args.walk_from, args.walk_to)
            lines.append(f"  用时      {dur:>6.2f}s   速度 {speed:.2f} m/s")
            lines.append(f"  小计      {sc}/4 分")

    # ---------- 起坐 ----------
    if args.sts:
        print(f"分析起坐视频: {Path(args.sts).name}")
        csv = to_csv(Path(args.sts))
        t, y, frames = analyze(csv)
        dur = t[frames[4]] - t[frames[0]]
        sc = score_5xsts(dur)
        total += sc
        sts_detail = (t, y, frames, dur, sc)

        lines.append("")
        lines.append("5 次起坐")
        lines.append("  各次站直  " + "  ".join(f"{t[f]:.2f}s" for f in frames))
        lines.append(f"  总时长    {dur:>6.2f}s   {sc}/4 分")

    # ---------- 汇总 ----------
    n_items = sum(1 for v in (bal_detail, walk_detail, sts_detail) if v)
    full = 4 * n_items

    print()
    print("=" * 52)
    print("  SPPB 评估报告")
    print("=" * 52)
    for ln in lines:
        print("  " + ln)
    print("-" * 52)
    tail = "" if n_items == 3 else f"（已测 {n_items}/3 项）"
    print(f"  总分      {total}/{full} 分{tail}")
    print("=" * 52)

    # ---------- 图 ----------
    fig, axes = plt.subplots(1, n_items, figsize=(5 * n_items, 4.0), squeeze=False)
    col = 0

    if bal_detail:
        ax = axes[0][col]
        names = [d[0] for d in bal_detail]
        durs = [d[1] for d in bal_detail]
        cols = ["#2f855a" if d >= HOLD - TOL else ("#d69e2e" if d > 0 else "#c53030")
                for d in durs]
        ax.barh(names, durs, color=cols, height=0.5)
        ax.axvline(HOLD, color="#4a5568", ls="--", lw=1)
        ax.set_xlabel("保持时长 (s)")
        ax.set_title("平衡项", fontsize=12)
        ax.set_xlim(0, max(12, max(durs) + 1))
        for i, d in enumerate(durs):
            ax.text(d + 0.15, i, f"{d:.1f}s", va="center", fontsize=9)
        col += 1

    if walk_detail:
        ax = axes[0][col]
        t, xs, tf, tt, dur, speed, xf, xt = walk_detail
        ax.plot(t, xs, color="#2b6cb0", lw=1.4)
        ax.axhline(xf, color="#c53030", ls="--", lw=1)
        ax.axhline(xt, color="#2f855a", ls="--", lw=1)
        ax.axvspan(tf, tt, color="#f6e05e", alpha=0.3, lw=0)
        ax.set_xlabel("时间 (s)")
        ax.set_ylabel("髋部横向位置 (px)")
        ax.set_title(f"4 米步速 · {dur:.2f}s · {speed:.2f} m/s", fontsize=12)
        ax.grid(alpha=0.25)
        col += 1

    if sts_detail:
        ax = axes[0][col]
        t, y, frames, dur, sc = sts_detail
        ax.plot(t, y, color="#2b6cb0", lw=1.2)
        ax.invert_yaxis()
        for f in frames:
            ax.axvline(t[f], color="#2f855a", ls="--", lw=0.9)
        ax.axvspan(t[frames[0]], t[frames[4]], color="#f6e05e", alpha=0.25, lw=0)
        ax.set_xlabel("时间 (s)")
        ax.set_ylabel("髋部高度")
        ax.set_title(f"5 次起坐 · {dur:.2f}s · {sc} 分", fontsize=12)
        ax.grid(alpha=0.25)

    tag = args.tag or "sppb"
    out = ROOT / "samples" / f"sppb_report_{tag}.png"
    fig.tight_layout()
    fig.savefig(out, dpi=130)
    print(f"\n报告图: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
