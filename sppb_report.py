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
import csv as _csv
import sys
from pathlib import Path

import cv2
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from balance_video import frame_labels, segments, smooth
from run_sppb import analyze, score_5xsts, to_csv

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

from paths import MODEL, OUT_DIR, ROOT  # noqa: E402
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
    """用髋部横向位移判过两条线的时刻，数据取自统一 CSV。"""
    video = Path(video)
    csv_path = to_csv(video)

    cap = cv2.VideoCapture(str(video))
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or 1920
    cap.release()

    return walk_measure_from_rows(csv_path, w, x_from, x_to, dist_m)


def walk_measure_from_rows(csv_path, w, x_from, x_to, dist_m=4.0):
    """walk_measure 的纯数据版本：CSV 行 + 图像宽度已经给定，不碰 OpenCV。"""
    rows = []
    for r in _csv.DictReader(open(csv_path, encoding="utf-8")):
        try:
            t = float(r["t"])
            x = (float(r["p23_x"]) + float(r["p24_x"])) / 2 * w
        except (KeyError, TypeError, ValueError):
            continue
        rows.append((t, x))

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


def build_pdf(bal_detail, walk_detail, sts_detail, total, full, out_path, subject="", skipped=None):
    """生成 A4 单页报告，可打印、可存档"""
    from datetime import datetime

    skipped = skipped or []
    fig = plt.figure(figsize=(8.27, 11.69))
    fig.patch.set_facecolor("white")

    fig.text(0.5, 0.955, "SPPB 简易体能状况评估", ha="center",
             fontsize=20, fontweight="bold", color="#1a202c")
    fig.text(0.5, 0.925, "Short Physical Performance Battery", ha="center",
             fontsize=9, color="#718096")

    today = datetime.now().strftime("%Y 年 %m 月 %d 日")
    info = f"评估日期  {today}"
    if subject:
        info += f"        受试者  {subject}"
    fig.text(0.5, 0.895, info, ha="center", fontsize=10, color="#4a5568")

    # 总分
    fig.text(0.5, 0.845, f"{total}", ha="center", fontsize=44,
             fontweight="bold", color="#2f855a")
    fig.text(0.5, 0.808, f"总分  /  {full}", ha="center", fontsize=11, color="#4a5568")

    # 三项分数条
    items = []
    if bal_detail:
        items.append(("平衡", sum(d[2] for d in bal_detail), 4))
    if walk_detail:
        items.append(("步速", score_walk(walk_detail[4]), 4))
    if sts_detail:
        items.append(("起坐", sts_detail[4], 4))

    n = len(items)
    if n:
        w = 0.22
        gap = (1 - n * w) / (n + 1)
        ax = fig.add_axes([0, 0.705, 1, 0.09])
        ax.axis("off")
        for i, (name, sc, top) in enumerate(items):
            x0 = gap + i * (w + gap)
            ax.add_patch(plt.Rectangle((x0, 0.12), w, 0.72,
                                       facecolor="#f7fafc", edgecolor="#cbd5e0", lw=0.8,
                                       transform=ax.transAxes, zorder=1))
            ax.text(x0 + w / 2, 0.62, name, ha="center", va="center",
                    fontsize=11, color="#4a5568", transform=ax.transAxes)
            ax.text(x0 + w / 2, 0.34, f"{sc} / {top}", ha="center", va="center",
                    fontsize=18, fontweight="bold", color="#2f855a",
                    transform=ax.transAxes)

    # 三张曲线
    y0 = 0.535
    hgt = 0.125
    step = 0.175

    if bal_detail:
        ax = fig.add_axes([0.13, y0, 0.75, hgt])
        names = [d[0] for d in bal_detail]
        durs = [d[1] for d in bal_detail]
        cols = ["#2f855a" if d >= HOLD - TOL else ("#d69e2e" if d > 0 else "#c53030")
                for d in durs]
        ax.barh(names, durs, color=cols, height=0.5)
        ax.axvline(HOLD, color="#4a5568", ls="--", lw=1)
        ax.set_xlim(0, max(12, max(durs) + 1))
        ax.tick_params(labelsize=7.5, pad=1)
        ax.set_title("平衡：三种站姿保持时长（虚线为 10 秒达标线）", fontsize=9.5, loc="left", pad=4)
        ax.grid(axis="x", alpha=0.25)
        y0 -= step

    if walk_detail:
        ax = fig.add_axes([0.13, y0, 0.75, hgt])
        t, xs, tf, tt, dur, speed, xf, xt = walk_detail
        ax.plot(t, xs, color="#2b6cb0", lw=1.3)
        ax.axhline(xf, color="#c53030", ls="--", lw=0.9)
        ax.axhline(xt, color="#2f855a", ls="--", lw=0.9)
        ax.axvspan(tf, tt, color="#f6e05e", alpha=0.3, lw=0)
        ax.set_ylabel("髋部横向位置", fontsize=7.5)
        ax.tick_params(labelsize=7.5, pad=1)
        ax.set_title(f"步速：4 米用时 {dur:.2f}s，速度 {speed:.2f} m/s", fontsize=9.5, loc="left", pad=4)
        ax.grid(alpha=0.25)
        y0 -= step

    if sts_detail:
        ax = fig.add_axes([0.13, y0, 0.75, hgt])
        t, y, frames, dur, sc = sts_detail
        ax.plot(t, y, color="#2b6cb0", lw=1.2)
        ax.invert_yaxis()
        for f in frames:
            ax.axvline(t[f], color="#2f855a", ls="--", lw=0.8)
        ax.axvspan(t[frames[0]], t[frames[4]], color="#f6e05e", alpha=0.25, lw=0)
        ax.set_xlabel("时间 (s)", fontsize=7.5, labelpad=1)
        ax.set_ylabel("髋部高度", fontsize=7.5)
        ax.tick_params(labelsize=7.5, pad=1)
        ax.set_title(f"起坐：5 次用时 {dur:.2f}s（虚线为每次站直时刻）", fontsize=9.5, loc="left", pad=4)
        ax.grid(alpha=0.25)

    note = ("说明：本报告由单目摄像头视频自动分析生成，用于体能筛查参考。\n"
            "动作规范性与测试安全性须由专业人员现场确认，不能作为诊断依据。")
    fig.text(0.5, 0.085, note, ha="center", fontsize=8, color="#718096", linespacing=1.6)

    if skipped:
        txt = "未计分项：" + "；".join(f"{k}（{v}）" for k, v in skipped)
        fig.text(0.5, 0.135, txt, ha="center", fontsize=8.5, color="#c05621")

    fig.savefig(out_path, format="pdf")
    plt.close(fig)
    return out_path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sts", help="5 次起坐视频")
    ap.add_argument("--balance", help="平衡姿势视频")
    ap.add_argument("--walk", help="4 米步速视频")
    ap.add_argument("--walk-from", type=float, default=None, help="起点线中点 x（像素）")
    ap.add_argument("--walk-to", type=float, default=None, help="终点线中点 x（像素）")
    ap.add_argument("--tag", default=None, help="报告文件名标记")
    ap.add_argument("--subject", default="", help="受试者姓名或编号（可留空）")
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
    skipped = []

    # ---------- 平衡 ----------
    if args.balance:
        print(f"分析平衡视频: {Path(args.balance).name}")
        try:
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
        except (SystemExit, Exception) as e:
            msg = str(e) or type(e).__name__
            print(f"  平衡项无法评分: {msg}")
            lines += ["平衡项", f"  无法评分：{msg}"]
            skipped.append(("平衡", msg))

    # ---------- 步速 ----------
    if args.walk:
        print(f"分析步速视频: {Path(args.walk).name}")
        lines.append("")
        lines.append("4 米步速")
        try:
            res = walk_measure(args.walk, args.walk_from, args.walk_to)
            if res is None:
                lines.append("  未能判定起止，检查起止线坐标")
            else:
                dur, speed, t, xs, tf, tt = res
                sc = score_walk(dur)
                total += sc
                walk_detail = (t, xs, tf, tt, dur, speed, args.walk_from, args.walk_to)
                lines.append(f"  用时      {dur:>6.2f}s   速度 {speed:.2f} m/s")
                lines.append(f"  小计      {sc}/4 分")
        except (SystemExit, Exception) as e:
            msg = str(e) or type(e).__name__
            print(f"  步速无法评分: {msg}")
            lines.append(f"  无法评分：{msg}")
            skipped.append(("步速", msg))

    # ---------- 起坐 ----------
    if args.sts:
        print(f"分析起坐视频: {Path(args.sts).name}")
        lines.append("")
        lines.append("5 次起坐")
        try:
            csv = to_csv(Path(args.sts))
            t, y, frames = analyze(csv)
            dur = t[frames[4]] - t[frames[0]]
            sc = score_5xsts(dur)
            total += sc
            sts_detail = (t, y, frames, dur, sc)

            lines.append("  各次站直  " + "  ".join(f"{t[f]:.2f}s" for f in frames))
            lines.append(f"  总时长    {dur:>6.2f}s   {sc}/4 分")
        except (SystemExit, Exception) as e:
            msg = str(e) or type(e).__name__
            print(f"  起坐无法评分: {msg}")
            lines.append(f"  无法评分：{msg}")
            skipped.append(("起坐", msg))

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
    out = OUT_DIR / f"sppb_report_{tag}.png"
    fig.tight_layout()
    fig.savefig(out, dpi=130)
    print(f"\n报告图: {out}")

    pdf_out = OUT_DIR / f"sppb_report_{tag}.pdf"
    build_pdf(bal_detail, walk_detail, sts_detail, total, full, pdf_out, args.subject, skipped)
    print(f"报告 PDF: {pdf_out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
