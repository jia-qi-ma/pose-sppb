"""baseline_capture.py —— 用「PC 版原脚本」跑一遍，把输出存成基线 JSON

这个脚本只 import 原仓库里的脚本，不改动它们。
存下来的 baseline_<case>.json 是 scripts/compare_core.py 的对照基准。

用法：
    .venv\\Scripts\\python.exe scripts/baseline_capture.py
    .venv\\Scripts\\python.exe scripts/baseline_capture.py --out scripts/_baseline

设计要点
    1. 所有「视频」入口在这里才被调用；纯 CSV 的用例直接把 CSV 喂给原函数，
       避免依赖 ffmpeg / OpenCV 解码链。
    2. 必须让 sys.path 指向仓库根目录，原脚本之间是平铺互相 import 的。
    3. 只读：不会覆盖 samples/ 里的任何东西。
"""
import argparse
import json
import sys
import traceback
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import count_sts  # noqa: E402
import compare_stopwatch  # noqa: E402
import quality_check  # noqa: E402
import run_sppb  # noqa: E402
import sppb_report  # noqa: E402
from balance_pose import classify, features  # noqa: E402
from balance_video import smooth as bal_smooth  # noqa: E402

SAMPLES = ROOT / "samples"

# 5 次起坐的四个片段（compare_stopwatch.CASES 里的名字），外加一段平衡视频
STS_CASES = ["b_185016", "b_185105", "b_185223", "b_185249"]
# 平衡/步速片段的原始 mp4 已不在仓库里（只剩 CSV + 骨架视频），
# 所以这两类用例必须走「帧来源桩」：喂 CSV 里已有的检测结果。
BALANCE_VIDEO = "VID_20261201_193414"
WALK_VIDEO = "VID_20261201_211159"
RAW_SIZE = (1920, 1080)   # 这两段竖屏转横屏时探到的原始分辨率


def csv_rows(path):
    import csv as _csv
    with open(path, encoding="utf-8") as fh:
        return list(_csv.DictReader(fh))


def _csv_of(name):
    """统一数据源：优先 samples/<name>.csv（与 to_csv() 产物同名），退回 _pose.csv。

    2026-12-04 实测：b_185105.csv 与 b_185105_pose.csv 是两份不同的检测结果
    （同一 CSV 里的非空行分别是 615 / 609），基线必须和分析用同一份文件。
    """
    p = SAMPLES / f"{name}.csv"
    if p.exists():
        return p
    return SAMPLES / f"{name}_pose.csv"


def safe(fn, *a, **kw):
    try:
        return {"ok": True, "value": fn(*a, **kw)}
    except BaseException as e:  # SystemExit 也算
        return {"ok": False, "error": f"{type(e).__name__}: {e}",
                "tb": traceback.format_exc().splitlines()[-3:]}


def to_jsonable(obj):
    if isinstance(obj, np.ndarray):
        return {"__ndarray__": obj.tolist()}
    if isinstance(obj, (np.floating, np.integer)):
        return obj.item()
    if isinstance(obj, tuple):
        return [to_jsonable(x) for x in obj]
    if isinstance(obj, list):
        return [to_jsonable(x) for x in obj]
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    return obj


def sts_case(name):
    """原 run_sppb.analyze 的等价调用，但 CSV 直接给定。"""
    csv = SAMPLES / f"{name}.csv"
    t, y = count_sts.load_series(str(csv))
    y = count_sts.fill_and_smooth(y)
    if y is None:
        raise SystemExit("有效帧太少，无法分析")
    fps = 1.0 / np.median(np.diff(t))
    events, stand_base, sit_base = count_sts.detect_events(y, fps)
    k = compare_stopwatch.first_stable_sit(events, t)
    if k is None:
        raise SystemExit("没找到稳定的坐姿段，确认视频里有没有完整坐下")
    stands = [f for f, s in events[k + 1:] if s == "stand"]
    if len(stands) < 5:
        raise SystemExit(f"只数到 {len(stands)} 次站起，不够 5 次")
    _, th_stand = compare_stopwatch.thresholds(y)

    def precise(f):
        for m in range(max(0, f - 15), f + 1):
            if y[m] < th_stand:
                return m
        return f

    frames = [precise(f) for f in stands[:5]]
    total = float(t[frames[4]] - t[frames[0]])
    return {
        "fps": float(fps),
        "n_frames": int(len(t)),
        "stand_base": float(stand_base),
        "sit_base": float(sit_base),
        "events": [[int(f), s] for f, s in events],
        "first_stable_sit_k": int(k),
        "stands_after_sit": [int(f) for f in stands],
        "th_sit_th_stand": [float(x) for x in compare_stopwatch.thresholds(y)],
        "frames_precise": [int(f) for f in frames],
        "total_seconds": total,
        "score": int(run_sppb.score_5xsts(total)),
        # compare_stopwatch.measure 的另一套起止口径
        "measure": safe(lambda: (lambda r: [r[0], r[1]])(compare_stopwatch.measure(t, y, events))),
        "y_hash": {"len": int(len(y)), "sum": float(np.sum(y)),
                   "head": [float(v) for v in y[:5]], "tail": [float(v) for v in y[-5:]]},
    }


def quality_case(name, kind):
    # 原 collect() 需要 OpenCV 读宽高；没有 mp4 的用例改走 collect_from_rows
    # 与分析同源：直接用 _csv_of()，不再走 collect(mp4)。
    # collect(mp4) 会经 to_csv() 复用到 samples/<name>_pose.csv，
    # 而那是与 samples/<name>.csv 不同的另一份检测结果（见 _csv_of 注释）。
    m = None
    if m is None:
        m = quality_check.collect_from_rows(_csv_of(name), *RAW_SIZE, fps=30.0)
    level, issues = quality_check.judge(m, kind)
    return {
        "detect_ratio": float(m["detect_ratio"]),
        "body_h": float(m["body_h"]),
        "foot_px": float(m["foot_px"]),
        "ankle_vis": float(m["ankle_vis"]),
        "fps": float(m["fps"]),
        "total": int(m["total"]),
        "hit": int(m["hit"]),
        "hip_span_p95_p5": float(np.percentile(m["hip_y"], 95) - np.percentile(m["hip_y"], 5))
        if len(m["hip_y"]) else 0.0,
        "cycles": m.get("cycles"),
        "level": level,
        "issues": issues,
        "csv_head": [float(v) for v in m["hip_y"][:5]] if len(m["hip_y"]) else [],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "scripts" / "_baseline"))
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    manifest = {"sts": {}, "quality": {}, "walk": {}, "balance_standalone": {}}

    for name in STS_CASES:
        print(f"[sts] {name} ...", flush=True)
        manifest["sts"][name] = safe(sts_case, name)

    for name, kind in [("b_185105", "sts"), ("b_185223", "sts"), ("b_185249", "sts"),
                       (BALANCE_VIDEO, "balance"), (WALK_VIDEO, "walk")]:
        print(f"[quality:{kind}] {name} ...", flush=True)
        manifest["quality"][f"{name}:{kind}"] = safe(quality_case, name, kind)

    # 原 sppb_report.walk_measure 需要视频（读宽高），用 samples 里的真实文件
    for name, xf, xt in [(WALK_VIDEO, 1775.0, 151.0),
                         (WALK_VIDEO, 1500.0, 200.0)]:
        key = f"{name}:{xf:.0f}->{xt:.0f}"
        print(f"[walk] {key} ...", flush=True)
        manifest["walk"][key] = safe(lambda: _walk(name, xf, xt))

    # 平衡三姿势：走原 balance_video 链路（CSV 已存在，to_csv 会复用）
    for name in [BALANCE_VIDEO]:
        print(f"[balance] {name} ...", flush=True)
        manifest["balance_standalone"][name] = safe(lambda: _balance(name))

    (out / "manifest.json").write_text(
        json.dumps(to_jsonable(manifest), ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n基线已写入 {out / 'manifest.json'}")
    return 0


def _walk(name, xf, xt):
    w, h = RAW_SIZE
    # 注意签名：walk_measure_from_rows(csv_path, w, x_from, x_to, dist_m)
    # 早先误传 (_csv_of(name), w, h, xf, xt) 造成参数错位，基线里的
    # [0.0, inf, 7.721, 7.721] 是那个错位的结果，已作废重录。
    res = sppb_report.walk_measure_from_rows(_csv_of(name), w, xf, xt)
    if res is None:
        return {"measure": None}
    dur, speed, t, xs, t_from, t_to = res
    return {"measure": [float(dur), float(speed), float(t_from), float(t_to)],
            "score": int(sppb_report.score_walk(dur)),
            "n": int(len(t)), "xs_head": [float(v) for v in xs[:10]],
            "xs_sum": float(np.sum(xs))}


def _balance(name):
    from balance_video import frame_labels_from_rows
    w, h = RAW_SIZE
    raw, fps = frame_labels_from_rows(_csv_of(name), w, h, 30.0)
    sm = bal_smooth(raw)
    segs = []
    sb = []   # 平滑后、未 refine 的段（score 用的就是这份）
    for s in segments_all(sm):
        a, b = sppb_report.refine_bounds(raw, s)
        segs.append([float(a), float(b), s[2]])
        sb.append([float(s[0]), float(s[1]), s[2]])
    if sb != segs:
        print(f"  [note] {name} refine 改变了段边界；A 侧 score 用平滑段（口径不一致，见 docs）",
              flush=True)
    score, detail = sppb_report.balance_score(segs)
    score_smoothed = sppb_report.balance_score(sb)
    return {"fps": float(fps), "n": len(raw), "segments": segs, "segments_smoothed": sb,
            "score": int(score), "detail": [[d[0], float(d[1]), int(d[2]), int(d[3])] for d in detail],
            "score_using_smoothed_segments": int(score_smoothed[0]),
            "detail_using_smoothed_segments":
                [[d[0], float(d[1]), int(d[2]), int(d[3])] for d in score_smoothed[1]],
            "labels_hash": {"n": len(sm), "nonnull": sum(1 for _, l in sm if l),
                            "counts": _counts(sm)}}


def segments_all(labels, min_dur=1.5):
    from balance_video import segments
    return segments(labels, min_dur)


def _counts(sm):
    from collections import Counter
    return dict(Counter(l for _, l in sm if l))


if __name__ == "__main__":
    sys.exit(main())
