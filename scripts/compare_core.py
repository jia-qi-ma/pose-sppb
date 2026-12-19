"""compare_core.py —— A/B 回归对比：PC 版原脚本 vs sppb_core

基线（A 侧）来自 scripts/baseline_capture.py 生成的 scripts/_baseline/manifest.json；
候选（B 侧）由本脚本调用 sppb_core 现场计算。
两边都跑同一个数据源（samples/*_pose.csv），浮点容差 1e-6。

用法
    .venv\\Scripts\\python.exe scripts/compare_core.py            # 与已有基线对比
    .venv\\Scripts\\python.exe scripts/compare_core.py --live      # 现场重跑 A 侧再对比
    .venv\\Scripts\\python.exe scripts/compare_core.py --json out.json

退出码
    0  全部一致
    1  存在差异（打印差异表）
    2  基线缺失
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

SAMPLES = ROOT / "samples"
TOL = 1e-6
RAW_SIZE = (1920, 1080)
BALANCE_VIDEO = "VID_20261201_193414"
WALK_VIDEO = "VID_20261201_211159"
STS_CASES = ["b_185016", "b_185105", "b_185223", "b_185249"]

import numpy as np  # noqa: E402

from sppb_core import balance as B  # noqa: E402
from sppb_core import constants as C  # noqa: E402
from sppb_core import quality as Q  # noqa: E402
from sppb_core import signals  # noqa: E402
from sppb_core import sts as S  # noqa: E402
from sppb_core import walk as W  # noqa: E402
from sppb_core.framesource import PoseFrame, VideoInfo, sample_frames  # noqa: E402
from sppb_core.framesource_opencv import CsvFrameSource  # noqa: E402


# ---------------------------------------------------------------------------
# 0. 工具
# ---------------------------------------------------------------------------
@dataclass
class Row:
    case: str
    field: str
    a: Any
    b: Any
    ok: bool
    note: str = ""
    informational: bool = False


@dataclass
class Report:
    rows: list[Row] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def n_ok(self) -> int:
        return sum(1 for r in self.rows if r.ok and not r.informational)

    @property
    def n_bad(self) -> int:
        return sum(1 for r in self.rows if not r.ok and not r.informational)

    def add(self, case: str, field_name: str, a: Any, b: Any,
            note: str = "", tol: float = TOL) -> None:
        ok = _close(a, b, tol)
        self.rows.append(Row(case, field_name, a, b, ok, note))

    def record(self, case: str, field_name: str, a: Any, b: Any,
               note: str = "仅记录") -> None:
        """不计入一致性判定的一行（口径差异 / 无 A 侧基线 / 参考值）。"""
        self.rows.append(Row(case, field_name, a, b, True, note, informational=True))

    def add_paths(self, case: str, prefix: str, a: dict, b: dict,
                  keys: list[str] | None = None, tol: float = TOL,
                  note: str = "") -> None:
        keys = keys if keys is not None else sorted(set(a) | set(b))
        for k in keys:
            self.add(f"{case}", f"{prefix}.{k}", a.get(k, "<缺失>"), b.get(k, "<缺失>"),
                     note=note, tol=tol)

    def dump(self) -> str:
        w1 = max([len(r.case) for r in self.rows] + [8])
        w2 = max([len(r.field) for r in self.rows] + [8])
        lines = [f"{'case':<{w1}}  {'field':<{w2}}  {'A(原脚本)':>26}  {'B(sppb_core)':>26}  st"]
        lines.append("-" * (w1 + w2 + 62))
        for r in self.rows:
            a, b = _fmt(r.a), _fmt(r.b)
            lines.append(f"{r.case:<{w1}}  {r.field:<{w2}}  {a:>26}  {b:>26}  "
                         f"{('INFO' if r.informational else ('OK  ' if r.ok else 'DIFF'))}"
                         f"{('  ' + r.note) if r.note else ''}")
        lines.append("-" * (w1 + w2 + 62))
        n_info = sum(1 for r in self.rows if r.informational)
        lines.append(f"合计 {len(self.rows)} 项（其中仅记录 {n_info} 项）："
                     f"参与判定 {len(self.rows) - n_info}，一致 {self.n_ok}，不一致 {self.n_bad}")
        if self.errors:
            lines.append("")
            lines.append("运行错误：")
            for e in self.errors:
                lines.append("  " + e)
        return "\n".join(lines)


def _fmt(v: Any) -> str:
    if isinstance(v, float):
        if math.isnan(v):
            return "nan"
        if math.isinf(v):
            return "inf" if v > 0 else "-inf"
        return f"{v:.12g}"
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(_fmt(x) for x in v[:6]) + ("…" if len(v) > 6 else "") + "]"
    if isinstance(v, dict):
        return "{" + ", ".join(f"{k}={_fmt(x)}" for k, x in list(v.items())[:4]) + "}"
    return str(v)


def _close(a: Any, b: Any, tol: float = TOL) -> bool:
    if isinstance(a, str) or isinstance(b, str):
        return a == b
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(_close(x, y, tol) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return set(a) == set(b) and all(_close(a[k], b[k], tol) for k in a)
    if a is None or b is None:
        return a is b
    try:
        fa, fb = float(a), float(b)
    except (TypeError, ValueError):
        return a == b
    na, nb = math.isnan(fa), math.isnan(fb)
    if na or nb:
        return na and nb
    if math.isinf(fa) or math.isinf(fb):
        return fa == fb
    return abs(fa - fb) <= tol


def _unwrap(entry: dict) -> tuple[Any, str | None]:
    """基线条目 -> (值, 错误串)。"""
    if isinstance(entry, dict) and entry.get("ok"):
        return entry["value"], None
    if isinstance(entry, dict) and entry.get("ok") is False:
        return None, entry.get("error", "unknown")
    return entry, None


def _err(e: BaseException) -> str:
    return f"{type(e).__name__}: {e}"


def load_csv_path(case: str):
    """统一数据源：优先 samples/<case>.csv（to_csv() 的产物名），退回 _pose.csv。"""
    return SAMPLES / f"{case}.csv" if (SAMPLES / f"{case}.csv").exists() \
        else SAMPLES / f"{case}_pose.csv"


def load_csv(case: str):
    """读取与基线同源的 CSV。

    基线 quality/sts 两条线都优先走 **mp4 逐帧重新检测**（quality_check.collect /
    原脚本的 frame_labels），只有在没有 mp4 时才退回 `_pose.csv`。本仓库 samples
    里三个 sts 素材都带 mp4，所以基线值来自 mp4 检测，与任何一个 CSV 都不等价。

    这里保留 `.csv` 优先的顺序：它才是与 mp4 检测结果最接近的那一份
    （b_185249 的 .csv 有 735 帧 = 基线 n_frames）。早先误改成 `_pose.csv`
    导致 sts 全线 mismatch，那是改了对比对象而不是改对了口径。
    """
    path = load_csv_path(case)
    src = CsvFrameSource(path, VideoInfo(*RAW_SIZE, fps=C.DEFAULT_VIDEO_FPS), fps=None)
    frames, info = sample_frames(src)
    return frames, info


def _num(v):
    """基线里的 '<缺失>' 之类的占位串原样返回，其余转 float。"""
    if isinstance(v, str) and v.startswith("<"):
        return v
    return float(v)


# ---------------------------------------------------------------------------
# 1. 5 次起坐
# ---------------------------------------------------------------------------
def compare_sts(name: str, base_entry: dict, rep: Report) -> None:
    case = f"sts:{name}"
    a_val, a_err = _unwrap(base_entry)
    frames, info = load_csv(name)

    try:
        res, series = S.analyze_frames(frames)
        b_err = None
    except S.STSError as e:
        res, series, b_err = None, None, f"SystemExit: {e}"

    # 两边都失败 -> 比较失败原因是否一致（b_185016 属于这一档）
    if a_err and b_err:
        rep.add(case, "raise", _norm_err(a_err), _norm_err(b_err))
        return
    if a_err or b_err:
        rep.add(case, "raise", a_err or "<正常返回>", b_err or "<正常返回>")
        return

    rep.add_paths(case, "meta",
                  {"fps": a_val["fps"], "n_frames": a_val["n_frames"],
                   "first_stable_sit_k": a_val["first_stable_sit_k"]},
                  {"fps": res.fps, "n_frames": len(frames),
                   "first_stable_sit_k": _first_k(series)})
    rep.add(case, "stand_base", a_val["stand_base"], series.stand_base)
    rep.add(case, "sit_base", a_val["sit_base"], series.sit_base)
    rep.add(case, "th_sit", a_val["th_sit_th_stand"][0], series.th_sit)
    rep.add(case, "th_stand", a_val["th_sit_th_stand"][1], series.th_stand)
    rep.add(case, "events",
            [tuple(e) for e in a_val["events"]],
            [(e.frame, e.state) for e in series.events])
    rep.add(case, "stands_after_sit", a_val["stands_after_sit"],
            S.stands_after(series.events, _first_k(series)))
    rep.add(case, "frames_precise", a_val["frames_precise"], res.rep_frames)
    rep.add(case, "total_seconds", a_val["total_seconds"], res.total_seconds)
    rep.add(case, "score", a_val["score"], res.score)

    # 曲线本身也要一致（中值滤波 / 插值的实现差异会在这里暴露）
    rep.add_paths(case, "y_hash",
                  a_val["y_hash"],
                  {"len": len(series.hip_y), "sum": float(np.sum(series.hip_y)),
                   "head": [float(v) for v in series.hip_y[:5]],
                   "tail": [float(v) for v in series.hip_y[-5:]]})

    # compare_stopwatch 的另一套口径
    m_a = a_val.get("measure")
    a_measure = entry_value(m_a) if isinstance(m_a, dict) else m_a
    try:
        dur_b, n_b, _ = S.measure_stopwatch(series.t, series.hip_y, series.events)
        b_measure = [dur_b, n_b]
    except Exception as e:  # noqa: BLE001
        b_measure = f"ERROR {_err(e)}"
    rep.add(case, "measure(stopwatch)", a_measure, b_measure)


def _csv_rows(path) -> list[dict]:
    import csv as _csv
    with open(path, encoding="utf-8") as fh:
        return list(_csv.DictReader(fh))


def entry_value(v):
    """基线里嵌套的 safe() 结果 -> 裸值。"""
    if isinstance(v, dict) and "ok" in v and "value" in v:
        return v["value"]
    return v


def _walk_legacy(frames, lines, width: int):
    """「保留未检出帧（NaN）」的对照口径 —— 仅供展示，不是原实现语义。

    实测确认（scripts/_diag_walk*.py）：原 sppb_report.walk_measure_from_rows
    对任何解析失败的帧都是 `continue`，x 序列里根本不出现 NaN，因此
    np.argmax 不会落到 NaN 下标。这条口径用来量化「如果不过滤会差多少」，
    结果不计入 A/B 判定。
    """
    xs = []
    for f in frames:
        kp = f.keypoints
        xs.append(np.nan if kp is None else (kp.xy(23)[0] + kp.xy(24)[0]) / 2.0 * width)
    x = np.asarray(xs, dtype=float)
    t = np.asarray([f.t for f in frames], dtype=float)
    imax = int(np.argmax(x))
    # 与原实现同构：先取第一次低于 x_from 的时刻，再往后找第一次低于 x_to
    below = np.where(x[imax:] < lines.x_from)[0]
    if len(below) == 0:
        return None
    i_from = imax + below[0]
    t_from = t[i_from]
    rest = x[i_from:]
    below2 = np.where(rest < lines.x_to)[0]
    if len(below2) == 0:
        return None
    t_to = t[i_from + below2[0]]
    dur = float(t_to - t_from)
    with np.errstate(divide="ignore", invalid="ignore"):
        speed = float(lines.dist_m / dur) if dur else float("inf")
    return [dur, speed, float(t_from), float(t_to)]


def _first_k(series) -> int:
    k = S.first_stable_sit(series.events, series.t)
    return -1 if k is None else k


def _norm_err(s: str) -> str:
    """把 'SystemExit: xxx' 归一成中文原因，避免异常类型名差异造成假不一致。"""
    if ":" in s:
        head, tail = s.split(":", 1)
        if head.strip() in {"SystemExit", "STSError", "WalkError"}:
            return tail.strip()
    return s.strip()


# ---------------------------------------------------------------------------
# 2. 质量校验
# ---------------------------------------------------------------------------
def compare_quality(key: str, base_entry: dict, rep: Report) -> None:
    case = f"quality:{key}"
    name, kind = key.rsplit(":", 1)
    a_val, a_err = _unwrap(base_entry)
    if a_err:
        rep.errors.append(f"{case} 基线段本身失败：{a_err}")
        return

    frames, info = load_csv(name)
    rows = _csv_rows(load_csv_path(name))

    # ---- 口径 1：帧遍历（core 的 check_frames，用帧来源给出的真实尺寸）----
    m, res = Q.check_frames(frames, info.width, info.height, a_val["fps"], kind)
    # ---- 口径 2：行遍历 + 基线同一尺寸（逐位一致性判定用这一组）----
    qm = Q.collect_from_rows(rows, *RAW_SIZE, a_val["fps"])
    q = Q.judge(qm, kind)

    rep.record(case, "frame-size", "基线 RAW_SIZE=(1920,1080)", (info.width, info.height),
               note="口径差异：基线用 RAW_SIZE，core 用帧来源真实尺寸")
    rep.add_paths(case, "same-size.metrics", {
        "detect_ratio": a_val["detect_ratio"], "body_h": a_val["body_h"],
        "foot_px": a_val["foot_px"], "ankle_vis": a_val["ankle_vis"],
        "fps": a_val["fps"], "total": a_val["total"], "hit": a_val["hit"],
    }, {
        "detect_ratio": qm.detect_ratio, "body_h": qm.body_h,
        "foot_px": qm.foot_px, "ankle_vis": qm.ankle_vis,
        "fps": qm.fps, "total": qm.total, "hit": qm.hit,
    }, note="与基线同尺寸重算")
    rep.add(case, "same-size.level", a_val["level"], q.level)
    rep.add(case, "same-size.issues", a_val["issues"], q.issues)
    rep.add(case, "same-size.cycles", a_val.get("cycles"), q.cycles)
    rep.add(case, "same-size.hip_span_p95_p5", a_val["hip_span_p95_p5"],
            signals.pctl_span(qm.hip_y) if len(qm.hip_y) else 0.0)
    rep.add(case, "same-size.hip_y_head", a_val["csv_head"],
            [float(v) for v in qm.hip_y[:5]])

    rep.add_paths(case, "frames.metrics", {
        "detect_ratio": a_val["detect_ratio"], "body_h": a_val["body_h"],
        "foot_px": a_val["foot_px"], "ankle_vis": a_val["ankle_vis"],
        "fps": a_val["fps"], "total": a_val["total"], "hit": a_val["hit"],
    }, {
        "detect_ratio": m.detect_ratio, "body_h": m.body_h,
        "foot_px": m.foot_px, "ankle_vis": m.ankle_vis,
        "fps": m.fps, "total": m.total, "hit": m.hit,
    }, note="帧遍历口径")
    rep.add(case, "level", a_val["level"], res.level)
    rep.add(case, "issues", a_val["issues"], res.issues)
    rep.add(case, "cycles", a_val.get("cycles"), res.cycles)


# ---------------------------------------------------------------------------
# 3. 4 米步速
# ---------------------------------------------------------------------------
def compare_walk(key: str, base_entry: dict, rep: Report) -> None:
    case = f"walk:{key}"
    name, rest = key.split(":", 1)
    xf_s, xt_s = rest.split("->")
    lines = W.WalkLine(_num(xf_s), _num(xt_s))
    a_val, a_err = _unwrap(base_entry)
    frames, info = load_csv(name)

    try:
        res, series = W.analyze_frames(frames, C.DEFAULT_VIDEO_SIZE[0], lines)
        b_measure = [res.duration, res.speed, res.t_from, res.t_to]
        b_score, b_n, b_sum = res.score, len(series.t), float(np.sum(series.xs))
        b_head = [float(v) for v in series.xs[:10]]
        b_err = None
    except W.WalkError as e:
        b_err = f"None: {e}"

    # ---- 口径 A：与原实现逐字对齐（NaN 帧保留 → 可能 inf）----
    a_measure = a_val.get("measure") if isinstance(a_val, dict) else a_val
    legacy = _walk_legacy(frames, lines, C.DEFAULT_VIDEO_SIZE[0])
    rep.record(case, "measure(NaN 保留，对照用)", a_measure, legacy,
               note="仅展示：原实现会跳过未检出帧，此口径不参与判定")
    # ---- 口径 B：sppb_core 的推荐实现（跳过未检出帧）----
    if b_err:
        rep.add(case, "measure(core)", a_measure, b_err, note="core 报错，见未解决的坑")
        return
    rep.add(case, "measure(core)", a_measure, b_measure,
            note="core 跳过未检出帧，与原实现同语义")
    rep.add(case, "score", a_val["score"], b_score)
    rep.add(case, "n", a_val["n"], b_n)
    rep.add(case, "xs_head", a_val["xs_head"], b_head)
    rep.add(case, "xs_sum", a_val["xs_sum"], b_sum)


def _finite_seq(v) -> bool:
    try:
        return all(math.isfinite(float(x)) for x in v)
    except (TypeError, ValueError):
        return False


# ---------------------------------------------------------------------------
# 4. 平衡三姿势
# ---------------------------------------------------------------------------
def compare_balance(name: str, base_entry: dict, rep: Report) -> None:
    case = f"balance:{name}"
    a_val, a_err = _unwrap(base_entry)
    if a_err:
        rep.errors.append(f"{case} 基线段本身失败：{a_err}")
        return

    frames, info = load_csv(name)
    an = B.analyze_frames(frames, info.width, info.height, a_val["fps"])

    rep.add(case, "n", a_val["n"], len(frames))
    rep.add(case, "fps", a_val["fps"], an.result.fps)
    # A 侧的 segments 是 refine_bounds 之后的段。analyze_frames 现在也直接输出
    # refine 后的段（与 sppb_report 同口径），所以这里**不能**再 refine 一次 ——
    # 二次 refine 会在平滑段基础上再收边，把段 2/段 3 的边界整体推偏。
    segs_b = [s.as_list() for s in an.result.segments]
    rep.add(case, "segments(refined)", a_val["segments"], segs_b)
    rep.add(case, "score", a_val["score"], an.result.score)
    rep.add(case, "detail", [tuple(d) for d in a_val["detail"]],
            [(B.POSE_CN[d.pose], d.hold_seconds, d.score, 2 if d.pose == B.TANDEM else 1)
             for d in an.result.detail])
    rep.add(case, "counts", a_val["labels_hash"]["counts"],
            {k: v for k, v in an.result.counts.items()})
    rep.add(case, "nonnull", a_val["labels_hash"]["nonnull"],
            sum(1 for _, l in an.labels_smoothed if l))
    rep.record(case, "smoothed_segments(未 refine)",
               [s.as_list() for s in B.segments(
                   [f.t for f in frames],
                   [l for _, l in an.labels_smoothed])],
               a_val.get("segments_smoothed"),
               note="仅展示：A 侧 score 用平滑段，仅供参考")

    # 稳定性指标（辅助量，不进总分；基线里没有对应数值，只能记录）
    rows = B.stability_rows(frames, info.width, info.height)
    stab = B.stability_metrics(rows, a_val["fps"])
    rep.record(case, "stability(无基线)",
               None, None if stab is None else {k: v for k, v in stab.as_dict().items()},
               note="仅记录，无 A 侧基线")


# ---------------------------------------------------------------------------
# 5. 评分函数边界（阈值不改的守门测试）
# ---------------------------------------------------------------------------
def compare_score_tables(rep: Report) -> None:
    """把评分函数的边界值逐个对撞，确保重构时没有动阈值。"""
    import run_sppb
    import sppb_report as R

    pts = [0.0, 4.82, 4.8299999, 4.83, 4.8300001, 6.2, 6.2000001, 8.7, 8.7000001,
           10.0, 11.18, 11.19, 11.1900001, 13.69, 13.6900001, 16.69, 16.6900001, 30.0]
    case = "score_tables"
    for v in pts:
        rep.add(case, f"sts.score({v})", run_sppb.score_5xsts(v), S.score(v))
        rep.add(case, f"walk.score({v})", R.score_walk(v), W.score(v))


# ---------------------------------------------------------------------------
# 6. 主流程
# ---------------------------------------------------------------------------
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline", default=str(ROOT / "scripts" / "_baseline" / "manifest.json"))
    ap.add_argument("--json", default=None, help="把差异表另存为 JSON")
    ap.add_argument("--live", action="store_true",
                    help="忽略基线文件，现场重跑 A 侧（等价于先跑 baseline_capture）")
    args = ap.parse_args()

    base_path = Path(args.baseline)
    if args.live or not base_path.exists():
        import baseline_capture
        print("现场重跑 A 侧（原脚本）…", flush=True)
        baseline_capture.main()
    if not base_path.exists():
        print(f"找不到基线：{base_path}\n先运行 scripts/baseline_capture.py", file=sys.stderr)
        return 2

    manifest = json.loads(base_path.read_text(encoding="utf-8"))
    rep = Report()

    for name, entry in manifest["sts"].items():
        _guard(rep, f"sts:{name}", lambda: compare_sts(name, entry, rep))

    for key, entry in manifest["quality"].items():
        _guard(rep, f"quality:{key}", lambda: compare_quality(key, entry, rep))

    for key, entry in manifest["walk"].items():
        _guard(rep, f"walk:{key}", lambda: compare_walk(key, entry, rep))

    for name, entry in manifest["balance_standalone"].items():
        _guard(rep, f"balance:{name}", lambda: compare_balance(name, entry, rep))

    _guard(rep, "score_tables", lambda: compare_score_tables(rep))

    print(rep.dump())
    if args.json:
        Path(args.json).write_text(json.dumps(
            [{"case": r.case, "field": r.field, "a": r.a, "b": r.b, "ok": r.ok,
              "note": r.note} for r in rep.rows] +
            [{"case": "<run>", "field": "error", "a": e, "b": None, "ok": False}
             for e in rep.errors],
            ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        print(f"\n差异表已写入 {args.json}")

    return 0 if rep.n_bad == 0 else 1


def _guard(rep: Report, case: str, fn: Callable[[], None]) -> None:
    try:
        fn()
    except Exception as e:  # noqa: BLE001
        rep.errors.append(f"{case}: {_err(e)}")
        rep.rows.append(Row(case, "<abort>", None, None, False,
                            traceback.format_exc().splitlines()[-1]))


if __name__ == "__main__":
    sys.exit(main())
