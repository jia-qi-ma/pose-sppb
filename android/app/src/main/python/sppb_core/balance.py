"""balance.py —— 平衡三姿势：并排 / 半足距 / 全足距

两件事分开：
    1. 单帧几何判定（foot_decompose + classify）—— 纯 2D，不碰 z
    2. 时序侧（多帧投票 -> 分段 -> 保持时长 -> 评分）

【为什么用多帧投票】
    单帧的 along（沿脚方向的前后错开量）是 2D 投影 + 肩宽归一，站在侧面拍
    时它对脚的朝向极度敏感，偶发一帧就会把半足距判成全足距。原实现用
    30 帧滑窗多数票（balance_video.smooth）把这种抖动压掉。这里原样保留，
    窗口大小见 constants.BALANCE_VOTE_WIN，不允许按效果调。

【为什么 2D 判前后是近似】
    真正的「前后错开」需要地面尺度。本项目只有一个固定机位 + 2D 关键点，
    所以用「脚掌点沿着自己朝向的单位向量分出度量」来近似。它在「机位大致在
    侧面/斜侧」时成立，机位正前方拍摄时 along 会趋近 0 —— 这是已知限制，
    写进 docs/CORE-MODULE.md 的「未解决的坑」，不在算法里打补丁。
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Sequence

import numpy as np

from . import constants as C
from . import signals
TANDEM = "tandem"
SEMI_TANDEM = "semi-tandem"
FEET_TOGETHER = "feet-together"
UNKNOWN = "unknown"

POSES = (FEET_TOGETHER, SEMI_TANDEM, TANDEM)
POSE_CN = {FEET_TOGETHER: "并排", SEMI_TANDEM: "半足距", TANDEM: "全足距",
           UNKNOWN: "未识别"}


# ---------------------------------------------------------------------------
# 1. 单帧几何
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class FootFeature:
    """单帧双脚姿态特征。全部是「以脚长/肩宽为单位」的无量纲量。"""
    foot_len_left: float
    foot_len_right: float
    along: float          # 前后错开量 / 脚长
    across: float         # 左右分开量 / 脚长
    r_gap: float          # 两踝间距 / 肩宽
    mid: tuple[float, float]


def foot_decompose(kp, w: int, h: int) -> FootFeature | None:
    """把两脚中心的位移分解到「沿脚长」和「垂直脚」两个方向。

    出处 balance_pose.py:58-78（逐项对齐，含 abs 和归一化顺序）：
      ul = p31 - p29（左脚 脚尖-脚跟）、ur = p32 - p30
      foot_len = (|ul| + |ur|) / 2，< 1px 判无效
      u  = ul/(|ul|+1e-6) + ur/(|ur|+1e-6)，再 u/(|u|+1e-6)
      perp = (-u.y, u.x)
      d = 左脚中心 - 右脚中心
      along  = |d·u|    / foot_len
      across = |d·perp| / foot_len
    注意：这是「两脚中心连线」在脚朝向上的投影，不是脚尖相对脚跟。
    """
    pts = kp.to_pixel_points(w, h)
    p29, p30, p31, p32 = pts[29], pts[30], pts[31], pts[32]
    ulx, uly = p31[0] - p29[0], p31[1] - p29[1]
    urx, ury = p32[0] - p30[0], p32[1] - p30[1]
    nl = math.hypot(ulx, uly)
    nr = math.hypot(urx, ury)
    foot_len = (nl + nr) / 2.0
    if foot_len < C.FOOT_LEN_MIN_PX:
        return None

    ux = ulx / (nl + C.NORM_EPS) + urx / (nr + C.NORM_EPS)
    uy = uly / (nl + C.NORM_EPS) + ury / (nr + C.NORM_EPS)
    un = math.hypot(ux, uy)
    ux, uy = ux / (un + C.NORM_EPS), uy / (un + C.NORM_EPS)
    perp_x, perp_y = -uy, ux

    clx, cly = (p29[0] + p31[0]) / 2.0, (p29[1] + p31[1]) / 2.0
    crx, cry = (p30[0] + p32[0]) / 2.0, (p30[1] + p32[1]) / 2.0
    dx, dy = clx - crx, cly - cry

    sw = kp_shoulder_width(kp, w, h)
    if sw < C.SHOULDER_MIN_PX:
        return None

    return FootFeature(
        foot_len_left=nl,
        foot_len_right=nr,
        along=abs(dx * ux + dy * uy) / foot_len,
        across=abs(dx * perp_x + dy * perp_y) / foot_len,
        r_gap=math.hypot(pts[27][0] - pts[28][0], pts[27][1] - pts[28][1]) / sw,
        mid=((pts[27][0] + pts[28][0]) / 2.0, (pts[27][1] + pts[28][1]) / 2.0),
    )


def kp_shoulder_width(kp, w: int, h: int) -> float:
    lx, ly = kp[11].scaled(w, h)
    rx, ry = kp[12].scaled(w, h)
    sw = math.hypot(lx - rx, ly - ry)
    return sw if sw >= C.SHOULDER_MIN_PX else 0.0


def classify(feat: FootFeature | None) -> str:
    """按 along / across 判三姿势。出处 balance_pose.py:100-110。

    注意判定顺序：先看 along（前后错开）—— 只要前后错开够大就是全足距；
    再看 across（左右分开）—— 够大就是并排；两者都不够就是半足距。
    """
    if feat is None:
        return UNKNOWN
    if feat.along > C.ALONG_TANDEM_TH:
        return TANDEM
    if feat.across > C.ACROSS_TOGETHER_TH:
        return FEET_TOGETHER
    return SEMI_TANDEM


def classify_frame(kp, w: int, h: int) -> str:
    if kp is None:
        return UNKNOWN
    return classify(foot_decompose(kp, w, h))


# ---------------------------------------------------------------------------
# 2. 多帧投票与分段
# ---------------------------------------------------------------------------
def vote_labels(frames, w: int, h: int) -> list[str | None]:
    """逐帧标签。None 表示这一帧没有有效特征（未检出 / 脚长太小 / 肩宽太小）。"""
    out: list[str | None] = []
    for fr in frames:
        kp = fr.keypoints if hasattr(fr, "keypoints") else fr
        out.append(None if kp is None else classify(foot_decompose(kp, w, h)))
    return out


def smooth_votes(labels: Sequence[str | None], win: int = C.BALANCE_VOTE_WIN,
                 fps: float = C.DEFAULT_VIDEO_FPS) -> list[str | None]:
    """滑窗多数票。出处 balance_video.py:73-80。

    窗口 [i - win//2, i + win//2]，只统计有效标签。
    平票时原实现是 Counter.most_common(1) —— 即「首次出现顺序」取胜；
    这里同样按首次出现顺序取胜（不要改成保留上一帧，那会改变输出）。
    """
    n = len(labels)
    half = win // 2
    out: list[str | None] = []
    for i in range(n):
        window = [x for x in labels[max(0, i - half):i + half + 1] if x is not None]
        if not window:
            out.append(None)
            continue
        counts: dict[str, int] = {}
        for x in window:
            counts[x] = counts.get(x, 0) + 1
        best = max(counts.values())
        pick = next(k for k in window if counts[k] == best)
        out.append(pick)
    return out


@dataclass(frozen=True)
class Segment:
    t0: float
    t1: float
    label: str

    @property
    def dur(self) -> float:
        return self.t1 - self.t0

    def as_list(self) -> list:
        """原脚本的 [start, end, label] 三元组形状，便于 A/B 对照。"""
        return [self.t0, self.t1, self.label]

    def as_dict(self) -> dict:
        return {"t0": round(self.t0, 3), "t1": round(self.t1, 3),
                "label": self.label, "label_cn": POSE_CN.get(self.label, self.label),
                "dur": round(self.dur, 3)}


def segments(t, labels: Sequence[str | None],
             min_dur: float = C.BALANCE_SEG_MIN_SEC) -> list[Segment]:
    """把连续同标签的帧合成段，丢掉短于 min_dur 的段。出处 balance_video.py:83-93。

    时间取段的**起始帧**与「标签变化那一帧」的时间戳（原实现记 t 而不是
    t-1/fps），最后一段的终点取全序列最后一帧。这里逐字对齐。
    """
    t = np.asarray(t, dtype=float)
    n = len(labels)
    segs: list[tuple[float, float, str]] = []
    cur, start = None, None
    for i in range(n):
        lab = labels[i]
        if lab != cur:
            if cur is not None and start is not None:
                segs.append((start, float(t[i]), cur))
            cur, start = lab, float(t[i])
    if cur is not None and start is not None:
        segs.append((start, float(t[n - 1]), cur))
    return [Segment(a, b, c) for a, b, c in segs if b - a >= min_dur]


def confidence(t, labels: Sequence[str | None], seg: Segment) -> float:
    """段内与该段标签一致的帧占比。出处 balance_video.py:96-100（t0 <= t <= t1 闭区间）。"""
    t = np.asarray(t, dtype=float)
    sub = [l for tt, l in zip(t, labels) if seg.t0 <= tt <= seg.t1 and l is not None]
    if not sub:
        return 0.0
    return sum(1 for l in sub if l == seg.label) / len(sub)


def refine_bounds(raw_labels, seg: Segment, expand: float = C.REFINE_EXPAND_SEC
                  ) -> tuple[float, float]:
    """用**未平滑**的原始标签在 seg 两侧 ±expand 秒内重新定段的起止。

    出处 sppb_report.py:38-46，逐行搬运（注意它按时间筛选而不是按帧下标，
    且分位点用 int(len*0.03)-1 / int(len*0.97)，<10 个标签时原样返回）。
    raw_labels: [(t, label|None), ...]
    """
    lab = seg.label
    ts = sorted(t for t, l in raw_labels
                if l == lab and seg.t0 - expand <= t <= seg.t1 + expand)
    if len(ts) < C.REFINE_MIN_LABELS:
        return seg.t0, seg.t1
    lo = ts[max(0, int(len(ts) * C.REFINE_LO_FRAC) - 1)]
    hi = ts[min(len(ts) - 1, int(len(ts) * C.REFINE_HI_FRAC))]
    return float(lo), float(hi)


def best_holds(segs: Sequence[Segment]) -> dict:
    """每种姿势取「最长的一段」作为保持时长。出处 sppb_report.py:49-56。"""
    best: dict[str, float] = {}
    for s in segs:
        best[s.label] = max(best.get(s.label, 0.0), s.dur)
    return best


# ---------------------------------------------------------------------------
# 3. 评分
# ---------------------------------------------------------------------------
@dataclass
class BalanceDetail:
    pose: str
    hold_seconds: float = 0.0
    score: int = 0
    note: str = ""

    def as_dict(self) -> dict:
        return {"pose": self.pose, "pose_cn": POSE_CN.get(self.pose, self.pose),
                "hold_seconds": round(self.hold_seconds, 3), "score": int(self.score),
                "note": self.note}


@dataclass
class BalanceResult:
    score: int = 0
    detail: list[BalanceDetail] = field(default_factory=list)
    segments: list[Segment] = field(default_factory=list)
    counts: dict = field(default_factory=dict)
    fps: float = 0.0

    def as_dict(self) -> dict:
        return {
            "score": int(self.score),
            "total_possible": 3,
            "detail": [d.as_dict() for d in self.detail],
            "segments": [s.as_dict() for s in self.segments],
            "counts": {k: int(v) for k, v in self.counts.items()},
            "fps": round(float(self.fps), 3),
        }


def balance_score(holds: dict, hold: float = C.BALANCE_HOLD_SEC,
                  tol: float = C.BALANCE_HOLD_TOL,
                  tandem_partial: float = C.BALANCE_TANDEM_PARTIAL_SEC
                  ) -> tuple[int, list[BalanceDetail]]:
    """平衡项的总分（3 个姿势的原始分之和，最高 4）。

    holds 是 {pose: 秒}。出处 sppb_report.py:49-64，逐行搬运：
      parts = [1 if 并排 >= HOLD-TOL else 0,
               1 if 半足距 >= HOLD-TOL else 0,
               2 if 全足距 >= HOLD-TOL else (1 if 全足距 >= 3.0 else 0)]
    【口径提醒】这里的原始满分是 4，不是 3。SPPB 量表里平衡项满分 3，
    外加上「全足距部分得分」这条本地规则，单项最高可到 4 分；总分 12 的
    截断发生在 summary.py（沿用了原 run_sppb 的算法）。本次重构**不动**这个口径。
    """
    detail: list[BalanceDetail] = []
    total = 0

    for pose, want in ((FEET_TOGETHER, 1), (SEMI_TANDEM, 1), (TANDEM, 2)):
        h = float(holds.get(pose, 0.0))
        if h >= hold - tol:
            total += want
            detail.append(BalanceDetail(pose, h, want, f"保持 {h:.1f}s，达标"))
        elif pose == TANDEM and h >= tandem_partial:
            total += 1
            detail.append(BalanceDetail(pose, h, 1, f"保持 {h:.1f}s，部分得分"))
        else:
            detail.append(BalanceDetail(pose, h, 0, f"保持 {h:.1f}s，未达标"))

    return total, detail


def balance_parts(segs: Sequence[Segment]) -> tuple[int, list[tuple]]:
    """与 sppb_report.balance_score 返回结构完全一致的版本（A/B 用）。

    返回 (总分, [(中文名, 时长, 得分, 满分), ...]) —— 这个四元组形状
    是原脚本直接打印给报告用的，保持它便于逐字段比对。
    """
    best = best_holds(segs)
    sb = best.get(FEET_TOGETHER, 0.0)
    st = best.get(SEMI_TANDEM, 0.0)
    td = best.get(TANDEM, 0.0)
    parts = [1 if sb >= C.BALANCE_HOLD_SEC - C.BALANCE_HOLD_TOL else 0,
             1 if st >= C.BALANCE_HOLD_SEC - C.BALANCE_HOLD_TOL else 0,
             2 if td >= C.BALANCE_HOLD_SEC - C.BALANCE_HOLD_TOL
             else (1 if td >= C.BALANCE_TANDEM_PARTIAL_SEC else 0)]
    return sum(parts), [("并排", sb, parts[0], 1),
                        ("半足距", st, parts[1], 1),
                        ("全足距", td, parts[2], 2)]


# ---------------------------------------------------------------------------
# 4. 稳定性（辅助指标，不进总分）
# ---------------------------------------------------------------------------
@dataclass
class StabilityMetrics:
    frames: int = 0
    rms: float = 0.0
    span_x: float = 0.0
    span_y: float = 0.0
    area: float = 0.0
    foot_jumps: int = 0
    arm_out_frames: int = 0

    def as_dict(self) -> dict:
        return {
            "frames": int(self.frames),
            "rms": round(self.rms, 4),
            "span_x": round(self.span_x, 4),
            "span_y": round(self.span_y, 4),
            "area": round(self.area, 4),
            "foot_jumps": int(self.foot_jumps),
            "arm_out_frames": int(self.arm_out_frames),
        }


def stability_metrics(rows: Sequence[dict], fps: float) -> StabilityMetrics | None:
    """肩宽归一化的身体摆动指标。出处 balance_stability.py:51-104。

    rows 的字段与 balance_stability.load() 完全一致（全部是像素坐标 + sw）：
        sw, hip_x, hip_y, ank_l, ank_r, wr_l, wr_r, sh_l, sh_r
    口径（逐行搬运，不要"改进"）：
      - 髋部先去中位数（去趋势），rms 用**去趋势后**的坐标；
      - rms / span 用的是这段的**中位肩宽** sw；
      - 挪脚：对 ank_l/ank_r 各自用像素 x 平均后取 (l+r)/2 的**逐帧中值平滑**
        （k=15），然后比较 anks[i+hold] - anks[i] 是否 > 10% 肩宽，
        hold = max(3, int(0.4*30)) —— 注意这是**写死的 30fps**，不是真实 fps；
      - 手臂外展：|腕x - 肩x| > 0.75 肩宽算一次，与上一次间隔 > int(0.5*30) 帧
        才重新计数 —— 同样写死 30fps。
    这两个写死的 30 已提取为常量并在文档里标记为「已知不一致项」，
    因为改了会改变输出，本次重构不允许改。
    """
    if len(rows) < C.BALANCE_METRIC_MIN_FRAMES:
        return None
    sw = float(np.median([r["sw"] for r in rows]))
    if sw <= 0:
        return None
    hx = np.array([r["hip_x"] for r in rows]) / sw
    hy = np.array([r["hip_y"] for r in rows]) / sw
    hx = hx - np.median(hx)
    hy = hy - np.median(hy)

    rms = float(np.sqrt(np.mean(hx ** 2 + hy ** 2)))
    span_x = float(np.percentile(hx, 95) - np.percentile(hx, 5))
    span_y = float(np.percentile(hy, 95) - np.percentile(hy, 5))
    area = span_x * span_y

    ank = (np.array([r["ank_l"] for r in rows]) + np.array([r["ank_r"] for r in rows])) / 2.0 / sw
    anks = signals.median_filter_edge(ank, C.ANK_SMOOTH_K)
    foot_moves = 0
    hold = max(3, int(C.FOOT_JUMP_HOLD_SEC * C.STABILITY_REF_FPS))
    i = 0
    while i < len(anks) - hold:
        if abs(anks[i + hold] - anks[i]) > C.FOOT_JUMP_TH:
            foot_moves += 1
            i += hold
        else:
            i += 1

    out_l = np.abs(np.array([r["wr_l"] for r in rows]) - np.array([r["sh_l"] for r in rows])) / sw
    out_r = np.abs(np.array([r["wr_r"] for r in rows]) - np.array([r["sh_r"] for r in rows])) / sw
    mask = (out_l > C.ARM_OUT_TH) | (out_r > C.ARM_OUT_TH)
    arm_out = 0
    prev = -999
    for idx in np.where(mask)[0]:
        if idx - prev > int(C.ARM_OUT_GAP_SEC * C.STABILITY_REF_FPS):
            arm_out += 1
        prev = idx

    return StabilityMetrics(frames=len(rows), rms=rms, span_x=span_x, span_y=span_y,
                            area=area, foot_jumps=foot_moves, arm_out_frames=arm_out)


def stability_rows(frames, w: int, h: int) -> list[dict]:
    """把帧列表转成 balance_stability.load() 那种行（像素坐标）。

    肩宽 < 10px 的帧直接丢弃（出处 balance_stability.py:30）。
    注意 load() 里只捕获了 KeyError/TypeError/ValueError，NaN 不会被丢掉，
    这里保持同样行为（NaN 会一路算下去）。
    """
    rows = []
    for fr in frames:
        kp = fr.keypoints if hasattr(fr, "keypoints") else fr
        if kp is None:
            continue
        sw = abs(kp[11].x - kp[12].x) * w
        if not (sw >= C.STAB_SHOULDER_MIN_PX):
            continue
        rows.append({
            "t": fr.t if hasattr(fr, "t") else float("nan"),
            "sw": sw,
            "hip_x": (kp[23].x + kp[24].x) / 2 * w,
            "hip_y": (kp[23].y + kp[24].y) / 2 * h,
            "ank_l": kp[27].x * w,
            "ank_r": kp[28].x * w,
            "ank_ly": kp[27].y * h,
            "ank_ry": kp[28].y * h,
            "wr_l": kp[15].x * w,
            "wr_r": kp[16].x * w,
            "sh_l": kp[11].x * w,
            "sh_r": kp[12].x * w,
        })
    return rows


# ---------------------------------------------------------------------------
# 5. 一站式入口
# ---------------------------------------------------------------------------
@dataclass
class BalanceAnalysis:
    result: BalanceResult
    holds: dict
    labels_raw: list
    labels_smoothed: list

    def as_dict(self) -> dict:
        d = self.result.as_dict()
        d["holds"] = {k: round(float(v), 3) for k, v in self.holds.items()}
        return d


def analyze_frames(frames, w: int, h: int, fps: float,
                   win: int = C.BALANCE_VOTE_WIN) -> BalanceAnalysis:
    """帧列表 -> 三姿势分段 + 保持时长 + 评分。PC 与安卓共用这条路。

    保持时长的口径 = **该姿势最长的那一段**（sppb_report.balance_score），
    不是「所有该姿势帧数之和」。两种口径都容易被误读，文档里写清了。
    """
    frames = list(frames)
    t = np.array([fr.t for fr in frames], dtype=float)
    raw_labels = [(float(tt), l) for tt, l in zip(t, vote_labels(frames, w, h))]
    sm = smooth_votes([l for _, l in raw_labels], win=win, fps=fps)
    segs = segments(t, sm)

    # 报告口径：用「未平滑标签」把每个段的边界再收紧一次（sppb_report.py:38-46）。
    # 滑窗投票会在切换点吃掉头尾各约 0.5 秒，PC 版正是靠这一步把时长补回来；
    # 不做这一步，报告上的保持时长会系统性偏短（实测差 0.5~1.2 秒）。
    segs_refined = [
        Segment(*refine_bounds(raw_labels, s), s.label) for s in segs
    ]

    holds = best_holds(segs_refined)
    score_value, detail = balance_score(holds)
    counts: dict[str, int] = {}
    for l in sm:
        if l is not None:
            counts[l] = counts.get(l, 0) + 1

    # segments 报 refine 后的段：这是报告展示与归档使用的口径。
    # 平滑段的原始结果仍可通过 labels_smoothed 复原，不丢信息。
    res = BalanceResult(score=score_value, detail=detail,
                        segments=segs_refined, counts=counts, fps=fps)
    sm_pairs = [(float(tt), l) for tt, l in zip(t, sm)]
    return BalanceAnalysis(result=res, holds=holds, labels_raw=raw_labels,
                           labels_smoothed=sm_pairs)
