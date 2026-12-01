"""sppb_report.py —— 合成 SPPB 报告（平衡 + 5 次起坐）

用法：
    python sppb_report.py --sts 起坐视频.mp4 --balance 平衡视频.mp4
    python sppb_report.py --sts 起坐视频.mp4         只出起坐项
    python sppb_report.py --balance 平衡视频.mp4     只出平衡项

评分依据 WS/T 888—2026 附录 B.3：
    平衡  并排 10s=1分，半足 10s=1分，全足 10s=2分（3-9s 得 1 分），满分 4
    起坐  <=11.19s=4分，11.2-13.69s=3分，13.7-16.69s=2分，>=16.7s=1分，满分 4
"""
import argparse
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from balance_video import LABEL_CN, confidence, frame_labels, segments, smooth
from run_sppb import analyze, score_5xsts, to_csv

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

ROOT = Path(r"D:/WORKBUDDYproject/pose-sppb")
HOLD = 10.0
# 滑窗投票（30 帧）在切换点会吃掉头尾各约 0.5 秒，
# 实际站满 10 秒的段测出来只剩 9 秒左右，这里补回去。
TOL = 0.35


def refine_bounds(raw, seg):
    """用未平滑的原始标签重新确定段边界。

    平滑后的段会被窗口收缩，实测时长系统性偏短；
    这里回到原始逐帧标签，取该标签出现时刻的 3%~97% 分位，
    既能去掉零散噪声帧，又不会被平滑吃掉头尾。
    """
    lab = seg[2]
    ts = sorted(t for t, l in raw
                if l == lab and seg[0] - 1.5 <= t <= seg[1] + 1.5)
    if len(ts) < 10:
        return seg[0], seg[1]
    lo = ts[max(0, int(len(ts) * 0.03) - 1)]
    hi = ts[min(len(ts) - 1, int(len(ts) * 0.97))]
    return lo, hi


def balance_score(segs):
    """按累积规则给平衡项打分，返回 (分数, 明细列表)"""
    best = {}
    for start, end, lab in segs:
        dur = end - start
        best[lab] = max(best.get(lab, 0.0), dur)

    detail = []
    sb = best.get("feet-together", 0.0)
    st = best.get("semi-tandem", 0.0)
    td = best.get("tandem", 0.0)

    parts = []
    parts.append(1 if sb >= HOLD - TOL else 0)
    parts.append(1 if st >= HOLD - TOL else 0)
    if td >= HOLD - TOL:
        parts.append(2)
    elif td >= 3.0:
        parts.append(1)
    else:
        parts.append(0)

    detail = [
        ("并排", sb, parts[0], 1),
        ("半足距", st, parts[1], 1),
        ("全足距", td, parts[2], 2),
    ]
    return sum(parts), detail


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sts", help="5 次起坐视频")
    ap.add_argument("--balance", help="平衡姿势视频")
    ap.add_argument("--tag", default=None, help="报告文件名标记")
    args = ap.parse_args()

    if not args.sts and not args.balance:
        print("至少要给一段视频")
        return 1

    total = 0
    lines = []

    # ---------- 平衡 ----------
    bal_detail = None
    if args.balance:
        print(f"分析平衡视频: {Path(args.balance).name}")
        raw, fps = frame_labels(Path(args.balance))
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

    # ---------- 起坐 ----------
    sts_detail = None
    if args.sts:
        print(f"分析起坐视频: {Path(args.sts).name}")
        csv = to_csv(Path(args.sts))
        t, y, frames = analyze(csv)
        start, end = t[frames[0]], t[frames[4]]
        dur = end - start
        sc = score_5xsts(dur)
        total += sc
        sts_detail = (t, y, frames, dur, sc)

        lines.append("")
        lines.append("5 次起坐")
        lines.append(f"  各次站直  " + "  ".join(f"{t[f]:.2f}s" for f in frames))
        lines.append(f"  总时长    {dur:>6.2f}s   {sc}/4 分")

    # ---------- 汇总 ----------
    print()
    print("=" * 50)
    print("  SPPB 评估报告")
    print("=" * 50)
    for ln in lines:
        print("  " + ln)
    print("-" * 50)
    print(f"  总分      {total}/8 分（步速项未实现，满分应为 12）")
    print("=" * 50)

    # ---------- 图 ----------
    fig, axes = plt.subplots(1, 2 if (bal_detail and sts_detail) else 1,
                             figsize=(12, 4.0), squeeze=False)
    ax = axes[0][0]

    if bal_detail:
        names = [d[0] for d in bal_detail]
        durs = [d[1] for d in bal_detail]
        cols = ["#2f855a" if d >= HOLD - TOL else ("#d69e2e" if d > 0 else "#c53030") for d in durs]
        ax.barh(names, durs, color=cols, height=0.5)
        ax.axvline(HOLD, color="#4a5568", ls="--", lw=1)
        ax.set_xlabel("保持时长 (s)")
        ax.set_title("平衡项", fontsize=12)
        ax.set_xlim(0, max(12, max(durs) + 1))
        for i, d in enumerate(durs):
            ax.text(d + 0.15, i, f"{d:.1f}s", va="center", fontsize=9)
    else:
        ax.axis("off")

    if sts_detail:
        t, y, frames, dur, sc = sts_detail
        ax2 = axes[0][1] if bal_detail else axes[0][0]
        ax2.plot(t, y, color="#2b6cb0", lw=1.2)
        ax2.invert_yaxis()
        for i, f in enumerate(frames):
            ax2.axvline(t[f], color="#2f855a", ls="--", lw=0.9)
        ax2.axvspan(t[frames[0]], t[frames[4]], color="#f6e05e", alpha=0.25, lw=0)
        ax2.set_xlabel("时间 (s)")
        ax2.set_ylabel("髋部高度")
        ax2.set_title(f"5 次起坐 · {dur:.2f}s · {sc} 分", fontsize=12)
        ax2.grid(alpha=0.25)

    tag = args.tag or (Path(args.sts).stem if args.sts else Path(args.balance).stem)
    out = ROOT / "samples" / f"sppb_report_{tag}.png"
    fig.tight_layout()
    fig.savefig(out, dpi=130)
    print(f"\n报告图: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
