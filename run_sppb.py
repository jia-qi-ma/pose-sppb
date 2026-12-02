"""run_sppb.py —— 一条命令跑完 5 次起坐并出分

用法：
    .venv\\Scripts\\python.exe run_sppb.py 视频路径

流程：
    视频 -> 逐帧姿态 -> 髋高序列 -> 状态机 -> 计时 -> 评分 -> 报告图

输出：
    控制台报告 + samples/report_<名字>.png
"""
import subprocess
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from compare_stopwatch import first_stable_sit, thresholds
from count_sts import detect_events, fill_and_smooth, load_series

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

from paths import OUT_DIR, ROOT  # noqa: E402


def score_5xsts(seconds):
    """SPPB 5 次起坐单项评分（0-4 分）"""
    if seconds <= 11.19:
        return 4
    if seconds <= 13.69:
        return 3
    if seconds <= 16.69:
        return 2
    return 1


def to_csv(video):
    """视频先过一遍 analyze_video，生成 CSV

    复用条件：CSV 比视频新。视频若被替换过（哪怕同名），
    旧 CSV 会直接作废，避免用过期关键点算分。
    """
    video = Path(video)
    csv = OUT_DIR / f"{video.stem}_pose.csv"

    if csv.exists() and (
        not video.exists() or csv.stat().st_mtime >= video.stat().st_mtime
    ):
        print(f"复用已有数据: {csv.name}")
        return csv

    print(f"正在分析视频: {video.name}")

    # 直接在进程内跑，不能用 subprocess：
    # 打包成 exe 后 sys.executable 是 exe 自身，再起一次等于又开一个窗口，
    # 那个实例不会执行分析，CSV 永远生成不出来。
    from analyze_video import main as analyze_main

    old_argv = sys.argv
    try:
        # --no-video：临床出报告只要 CSV，写一份 1080p 骨架视频纯属浪费时间和磁盘
        sys.argv = ["analyze_video.py", str(video), "--csv", str(csv), "--no-video"]
        analyze_main()
    except SystemExit:
        pass
    finally:
        sys.argv = old_argv

    if not csv.exists():
        raise RuntimeError(f"关键点文件没有生成：{csv}")
    return csv


def analyze(csv):
    t, y = load_series(str(csv))
    y = fill_and_smooth(y)
    if y is None:
        raise SystemExit("有效帧太少，无法分析")

    fps = 1.0 / np.median(np.diff(t))
    events, _, _ = detect_events(y, fps)

    k = first_stable_sit(events, t)
    if k is None:
        raise SystemExit("没找到稳定的坐姿段，确认视频里有没有完整坐下")

    stands = [f for f, s in events[k + 1:] if s == "stand"]
    if len(stands) < 5:
        raise SystemExit(f"只数到 {len(stands)} 次站起，不够 5 次")

    _, th_stand = thresholds(y)

    def precise(f):
        for m in range(max(0, f - 15), f + 1):
            if y[m] < th_stand:
                return m
        return f

    frames = [precise(f) for f in stands[:5]]
    return t, y, frames


def report(t, y, frames, name):
    start, end = t[frames[0]], t[frames[4]]
    total = end - start
    sc = score_5xsts(total)

    print()
    print("=" * 46)
    print("  SPPB · 5 次起坐")
    print("=" * 46)
    print(f"  片段        {name}")
    print(f"  站起次数    {len(frames)} / 5")
    print(f"  各次站直    " + "  ".join(f"{t[f]:.2f}s" for f in frames))
    print(f"  总时长      {total:.2f} s")
    print(f"  单项得分    {sc} / 4 分")
    cut = {4: "<= 11.19s", 3: "11.2 - 13.6s", 2: "13.7 - 16.6s", 1: ">= 16.7s"}
    print(f"  评分区间    {cut[sc]}")
    print("=" * 46)

    fig, ax = plt.subplots(figsize=(11, 4.2))
    ax.plot(t, y, color="#2b6cb0", lw=1.3, label="髋部高度")
    ax.invert_yaxis()

    ax.axvspan(start, end, color="#f6e05e", alpha=0.28, lw=0, label="计时区间")
    for i, f in enumerate(frames):
        ax.axvline(t[f], color="#2f855a", ls="--", lw=1.0, alpha=0.9)
        ax.text(t[f], ax.get_ylim()[0], f" {i+1}", color="#2f855a",
                fontsize=9, va="bottom", ha="left")

    ax.set_xlabel("时间 (s)")
    ax.set_ylabel("髋部 y（向下 = 更低）")
    ax.set_title(f"5 次起坐 · 总时长 {total:.2f}s · {sc} 分", fontsize=13)
    ax.grid(alpha=0.25)
    ax.legend(loc="upper right", fontsize=9)

    out = OUT_DIR / f"report_{name}.png"
    fig.tight_layout()
    fig.savefig(out, dpi=130)
    print(f"\n报告图: {out}")
    return total, sc


def main():
    if len(sys.argv) < 2:
        print("用法: python run_sppb.py 视频路径")
        return 1

    src = Path(sys.argv[1])
    csv = src if src.suffix.lower() == ".csv" else to_csv(src)
    t, y, frames = analyze(csv)
    report(t, y, frames, csv.stem)
    return 0


if __name__ == "__main__":
    sys.exit(main())
