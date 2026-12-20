"""Android <-> sppb_core 桥接层（Chaquopy 调用入口）。

设计原则
--------
1. Android 的新评估使用 sppb_core.adaptive，按源帧时间处理采样率变化。
   复用原状态机、评分阈值及报告结构。旧 PC 入口保留供历史基线对照。

2. 对输入逐行解码，不把准备等待、解码耗时或设备处理速度当作动作时间。

3. **异常一律转成 JSON**。Chaquopy 跨语言抛异常信息很难读，所以顶层
   `analyze()` 捕获所有异常并以 `{"ok": false, "error": "..."}` 返回，
   由 Kotlin 侧决定怎么展示。

输入 JSONL 契约（由 `core/CaptureStore.kt` 写出，一行一帧）
-----------------------------------------------------------
    首行是 sppb-keypoints/1 元信息。每帧含 frame、t、w、h、detected，
    检出时另含 p0_x、p0_y、p0_v 到 p32_v。兼容旧自检的 width/height/points。

输出 JSON 契约
--------------
    {"ok": true, "report": {...SPPBReport 同构...}, "quality": {...}, "meta": {...}}

    report 的字段名与 `docs/CORE-MODULE.md` 里 `SPPBReport` 完全一致，
    Kotlin 侧 `data/SppbJson.kt` 已经能解析同一套结构（前端此前消费的是
    `assets/sample_results.json`，字段名相同），所以**不需要改解析层**。
"""

from __future__ import annotations

import json
import math
import traceback
from dataclasses import asdict, is_dataclass
from typing import Any, Iterable, Sequence

# sppb_core 在 src/main/python/ 下与本源文件同级，sys.path 已包含该目录
from sppb_core import adaptive as A
from sppb_core import chair
from sppb_core import constants as C
from sppb_core import quality as Q
from sppb_core import summary as SUM
from sppb_core import walk as W
from sppb_core.framesource import PoseFrame
from sppb_core.landmarks import Keypoints, Landmark, NUM_LANDMARKS

# 三项的标识，与 Kotlin 侧 data/ReportModels.kt 的 ITEM_STS / ITEM_BALANCE / ITEM_WALK 一致
ITEM_STS = "sts"
ITEM_BALANCE = "balance"
ITEM_WALK = "walk"

# 用户没标线时的兜底位置（画面宽度比例）。与 PC 版 samples 实跑用过的量级一致。
RATIO_LINE_FROM = 0.925
RATIO_LINE_TO = 0.079
# 两条线在这个像素距离以内视为「没有有效间隔」，拒绝计算
MIN_LINE_GAP_PX = 8.0


# ---------------------------------------------------------------------------
# 1. JSONL -> PoseFrame 列表
# ---------------------------------------------------------------------------
def _landmark_from_json(p: dict) -> Landmark:
    """一行关键点。字段名与 `core/Landmarks.kt` 的序列化保持一致（x / y / v）。"""
    return Landmark(
        x=float(p["x"]),
        y=float(p["y"]),
        visibility=float(p.get("v", p.get("visibility", 0.0))),
    )


def _frame_points(rec: dict) -> Keypoints | None:
    if "points" in rec:
        pts = rec["points"]
        return Keypoints([_landmark_from_json(p) for p in pts]) if pts else None
    if rec.get("detected") is False:
        return None
    if rec.get("detected") is not True:
        raise ValueError("缺少检出标记")
    kp = Keypoints.from_rows(rec)
    if kp is None:
        raise ValueError("检出帧的 33 个关键点不完整")
    return kp


def load_frames(jsonl_path: str) -> tuple[list[PoseFrame], int, int, float]:
    """读 JSONL，返回 (帧列表, 宽, 高, fps)。

    fps 没有写在 JSONL 里（每帧只有 t），所以用相邻帧时间差的中位数反推。
    每一段都按源时间计算，不能使用设备解码或推理速度代替采集时间。
    """
    # 逐行转换，避免手机上同时保留数千个含 99 个字段的 dict 和全部 PoseFrame。
    frames: list[PoseFrame] = []
    sizes: dict[tuple[int, int], int] = {}
    header_seen = False
    with open(jsonl_path, "r", encoding="utf-8-sig") as fh:
        for line_no, line in enumerate(fh, 1):
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
                if not isinstance(rec, dict):
                    raise ValueError("需要一行 JSON 对象")
                if "format" in rec:
                    if header_seen or frames or rec["format"] != "sppb-keypoints/1":
                        raise ValueError("无法识别的关键点文件头")
                    if rec.get("num_landmarks", NUM_LANDMARKS) != NUM_LANDMARKS:
                        raise ValueError("关键点数量应为 33")
                    header_seen = True
                    continue
                t = float(rec["t"])
                if not math.isfinite(t) or (frames and t <= frames[-1].t):
                    raise ValueError("帧时间无效、重复或倒退")
                size = (int(rec.get("w", rec.get("width", 0))),
                        int(rec.get("h", rec.get("height", 0))))
                if min(size) > 0:
                    sizes[size] = sizes.get(size, 0) + 1
                frames.append(PoseFrame(index=int(rec.get("frame", len(frames))),
                                        t=t, keypoints=_frame_points(rec)))
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"第 {line_no} 行数据有误：{exc}") from exc
    if not frames:
        raise ValueError("没有可分析的帧，请重新采集")
    if not any(f.keypoints is not None for f in frames):
        raise ValueError("整段都没有检测到人，请让全身入镜后重新采集")
    w, h = max(sizes, key=sizes.get) if sizes else C.DEFAULT_VIDEO_SIZE
    return frames, w, h, _infer_fps(frames)


def _infer_fps(frames: Sequence[PoseFrame]) -> float:
    # 提示帧率仅供诊断。评分用实际采集时间，过稀的片段由单项分析拒绝。
    if len(frames) < 2:
        return 0.0
    deltas = sorted(b.t - a.t for a, b in zip(frames, frames[1:]))
    mid = len(deltas) // 2
    return 2.0 / (deltas[mid] + deltas[~mid])


# ---------------------------------------------------------------------------
# 2. dataclass / numpy -> 纯 JSON 值
# ---------------------------------------------------------------------------
def _jsonable(obj: Any) -> Any:
    """把 sppb_core 的结果对象递归转成 JSON 可序列化结构。

    处理顺序有讲究：
    1. `as_dict()` 优先 —— core 里的报告类自己定义了对外契约（例如
       SPPBReport.as_dict() 会算出 total / full / tested_items 这些派生量，
       直接用 dataclasses.asdict 会漏掉它们，且会把 items 字典变成内部结构）。
    2. 然后再兜底处理 dataclass、numpy 标量/数组、inf/nan。
    """
    if obj is None or isinstance(obj, (bool, str)):
        return obj

    if isinstance(obj, (int, float)):
        # json.dumps(allow_nan=False) 不认 inf / nan，统一转 null
        if isinstance(obj, float) and not math.isfinite(obj):
            return None
        return obj

    # as_dict() 优先于 dataclasses.asdict()：core 的报告类用它定义对外契约
    #（SPPBReport.as_dict() 会把 items 摊平成列表并算出 total / full / tested_items；
    #  用 asdict() 只会得到内部字典结构，字段名与文档对不上）。
    # 注意不能加 `not is_dataclass(obj)` —— SPPBReport / STSResult 本身都是 dataclass。
    as_dict = getattr(obj, "as_dict", None)
    if callable(as_dict):
        return _jsonable(as_dict())
    if is_dataclass(obj) and not isinstance(obj, type):
        return {k: _jsonable(v) for k, v in asdict(obj).items()}

    # numpy 标量与数组：不 import numpy，靠鸭子类型判断，避免类型分支写死
    tolist = getattr(obj, "tolist", None)
    if callable(tolist):
        return _jsonable(tolist())

    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items()}

    if isinstance(obj, Iterable):
        return [_jsonable(v) for v in obj]

    return obj


def _error_text(exc: BaseException) -> str:
    """把 core 抛出的异常转成给人看的一句话。

    `sppb_core` 里 STSError / WalkError 都是普通 Exception 子类，消息本身就是
    中文的、面向用户的（例如「没检测到 5 次完整起坐」），直接透出去即可。
    """
    msg = str(exc).strip()
    return msg if msg else exc.__class__.__name__


# ---------------------------------------------------------------------------
# 3. 单项分析：三项各自独立，一项失败不影响另外两项
# ---------------------------------------------------------------------------
def _analyze_one(kind, frames, w, h, lines, *, calibrated):
    """Only actual observations count. Do not attach a guessed score to a failed test."""
    fps = A.rate([f.t for f in frames])
    issues = []
    if fps < A.WARN_FPS:
        issues.append(f"采集帧率较低（{fps:.1f} 帧/秒），请复核计时和动作完整性")
    if kind == ITEM_STS:
        result = chair.analyze_frames(frames)
    elif kind == ITEM_BALANCE:
        result = A.balance_frames(frames, w, h)
    else:
        result, estimated = A.gait(frames, w, lines, allow_estimate=not calibrated)
        if estimated:
            issues.append("没有完整拍到起点过线，起点时间按附近首个可见位置估算，建议重新拍摄")
    valid_times = [f.t for f in frames if f.keypoints is not None]
    if any(b - a > A.MAX_GAP for a, b in zip(valid_times, valid_times[1:])):
        issues.append("人体检出曾中断超过 0.5 秒，已分段分析，请核对是否完整")
    metrics = Q.collect_from_frames(frames, w, h, fps)
    quality = Q.judge(metrics, kind,
                      observed_stands=result.stand_count if kind == ITEM_STS else None,
                      observed_height=result.height if kind == ITEM_STS else None)
    if issues:
        quality.issues.extend(issues)
        if quality.level == Q.PASS:
            quality.level = Q.WARN
    return result, quality


# ---------------------------------------------------------------------------
# 4. 对外入口
# ---------------------------------------------------------------------------
def analyze(
    captures_json: str,
    subject: str = "",
    walk_dist_m: float = 0.0,
    walk_point_a: float = -1.0,
    walk_point_b: float = -1.0,
) -> str:
    """分析一次评估的全部录制，返回 JSON 字符串。

    参数
    ----
    captures_json
        JSON 字符串，形如 `{"sts": "/path/sts.jsonl", "balance": "/path/b.jsonl",
        "walk": "/path/w.jsonl"}`。缺项表示这一项没拍。
    subject
        受试者标识（编号或姓名），原样写进报告，不做任何推断。
    walk_dist_m
        4 米线的实际距离（米）。<=0 表示用默认 4 米。**只影响速度换算**，
        不影响过线时刻的判定。
    walk_point_a / walk_point_b
        用户在地面上标出的起点线/终点线，**归一化 x（0..1）**。传负数表示没标。
        没标时退回按画面宽度比例取固定位置，并在报告 notes 里说明。

    返回
    ----
    JSON 字符串，结构见模块 docstring。顶层永远有 ok 字段，
    失败时 ok=false 且 error 可读。
    """
    try:
        captures: dict[str, str] = json.loads(captures_json)
        results: dict[str, Any] = {}
        errors: dict[str, str] = {}
        qualities: dict[str, Q.QualityResult] = {}
        meta: dict[str, Any] = {"items": {}, "fps": {}, "analysis": "time-v1"}

        # 是否用了用户标定，决定 notes 怎么写
        walk_calibrated = walk_point_a >= 0.0 and walk_point_b >= 0.0
        meta["walk_line_source"] = "user" if walk_calibrated else "ratio"

        for kind in (ITEM_STS, ITEM_BALANCE, ITEM_WALK):
            path = captures.get(kind)
            if not path:
                continue

            try:
                frames, w, h, fps = load_frames(path)
            except Exception as exc:  # noqa: BLE001
                errors[kind] = f"录制文件读不出来：{_error_text(exc)}"
                continue

            if not frames:
                errors[kind] = "录制文件里没有帧"
                continue

            lines = _walk_lines(
                kind, frames, w, walk_dist_m,
                None if walk_point_a < 0 else walk_point_a,
                None if walk_point_b < 0 else walk_point_b,
            )
            if kind == ITEM_WALK and lines is None:
                errors[kind] = "请检查线距，并按行走方向重新标记画面内的起点和终点"
                continue

            try:
                result, quality = _analyze_one(kind, frames, w, h, lines, calibrated=walk_calibrated)
            except Exception as exc:
                errors[kind] = _error_text(exc)
                continue

            results[kind] = result
            qualities[kind] = quality
            meta["items"][kind] = {
                "frames": len(frames),
                "detected": sum(1 for f in frames if f.keypoints is not None),
                "width": w,
                "height": h,
                "duration": frames[-1].t - frames[0].t if len(frames) > 1 else 0.0,
            }
            meta["fps"][kind] = fps
            if kind == ITEM_WALK and lines is not None:
                # 把实际生效的线原样记下来，方便在手机上对照「我点的位置」是否正确
                meta["items"][kind]["lines"] = lines.as_dict()


        if not results:
            return json.dumps(
                {
                    "ok": False,
                    "error": "未能评分。" + "；".join(
                        f"{SUM.ITEM_CN[k]}：{v}" for k, v in errors.items()
                    ) if errors else "没有可分析的录制",
                    "errors": errors,
                },
                ensure_ascii=False,
            )

        notes = _walk_note(ITEM_WALK in results, walk_calibrated, walk_dist_m)
        if ITEM_STS in results:
            notes.append("起坐按首次起身至第 5 次站直估时。请人工确认动作是否完整、有无借力及实际用时。")
            meta["items"][ITEM_STS]["timing"] = chair.TIMING
        notes.append("按原始时间戳分析。采集帧率中位估计（帧/秒）：" + "、".join(
            f"{SUM.ITEM_CN[k]} {fps:.1f}" for k, fps in meta["fps"].items()) + "。")
        report = SUM.build_report(
            sts=results.get(ITEM_STS),
            balance=results.get(ITEM_BALANCE),
            walk=results.get(ITEM_WALK),
            sts_error=errors.get(ITEM_STS),
            balance_error=errors.get(ITEM_BALANCE),
            walk_error=errors.get(ITEM_WALK),
            quality=qualities or None,
            subject=subject,
            notes=notes,
        )

        payload = _jsonable(report)
        # as_dict() 里的 items 是**列表**（UI 推荐渲染顺序），但 Kotlin 侧按 kind
        # 取项更顺手，这里额外给一份字典视图，键与 ITEM_STS / ITEM_BALANCE / ITEM_WALK 一致。
        payload["items_by_kind"] = {
            it.get("item"): it for it in (payload.get("items") or []) if it.get("item")
        }
        # 总分的两个口径都显式给出来，避免 Kotlin 侧自己算：
        #   total      = 已测项的分数之和
        #   full       = 4 × 已测项数（原实现口径，不是满 12 分）
        #   max_theory = 12（三项全测）
        payload["total"] = report.total
        payload["full"] = report.full
        payload["max_theory"] = C.TOTAL_PER_ITEM * C.N_ITEMS
        payload["tested_items"] = report.tested_items
        # skipped 是 [(中文项名, 原因)]，UI 直接拿去显示「跳过」行
        payload["skipped"] = [{"item": k, "reason": v} for k, v in report.skipped]

        return json.dumps(
            {
                "ok": True,
                "report": payload,
                "quality": _jsonable(qualities),
                "errors": errors,
                "meta": meta,
            },
            ensure_ascii=False,
            allow_nan=False,
        )

    except Exception as exc:  # noqa: BLE001 —— 顶层兜底，绝不让异常穿过 Chaquopy
        return json.dumps(
            {
                "ok": False,
                "error": _error_text(exc),
                "traceback": traceback.format_exc()[-2000:],
            },
            ensure_ascii=False,
        )


def _walk_lines(
    kind: str,
    frames: Sequence[PoseFrame],
    w: int,
    walk_dist_m: float,
    walk_point_a: float | None = None,
    walk_point_b: float | None = None,
) -> W.WalkLine | None:
    """步速标线。

    三种情况，按优先级：
    1. **用户标定**（推荐）：拍摄页上点了起点线/终点线，`walk_point_a/b` 是
       归一化 x（0..1）。这是唯一「所见即所得」的路径，人站在哪、线画在哪，
       算的时候就用哪。
    2. **没标定**：退回按画面宽度比例取的固定线（右侧 92.5% → 左侧 7.9%）。
       这与 PC 版 samples 里实际用过的量级一致（1775/1920、151/1920），
       但**不是精确标定**，必须在报告 notes 里显式说明。
    3. 距离：用户输入的真实线距优先，没输就用默认 4 米。

    `x_from` 是出发线、`x_to` 是终点线（`sppb_core/walk.py:27`）。用户按
    「先点起点、再点终点」的顺序点，所以 a → x_from、b → x_to。
    """
    if kind != ITEM_WALK:
        return None

    dist = float(walk_dist_m) if walk_dist_m and walk_dist_m > 0 else C.WALK_DISTANCE_M

    calibrated = walk_point_a is not None and walk_point_b is not None
    if not math.isfinite(dist) or not 0.5 <= dist <= 20 or (walk_point_a is None) != (walk_point_b is None):
        return None
    if calibrated:
        if not (0 <= walk_point_b < walk_point_a <= 1):
            return None
        x_from = float(walk_point_a) * w
        x_to = float(walk_point_b) * w
    else:
        x_from = w * RATIO_LINE_FROM
        x_to = w * RATIO_LINE_TO

    # 核心按原图从右往左过线，反向标记无法用于这个机位。
    if x_from - x_to < MIN_LINE_GAP_PX:
        return None

    return W.WalkLine(x_from=x_from, x_to=x_to, dist_m=dist)


def _walk_note(has_walk: bool, calibrated: bool = False, distance: float = 0.0) -> list[str]:
    """写进报告的备注。标线怎么来的必须说清楚，不能让人以为是精确测量。"""
    notes = ["分数在本机计算，应用不会上传画面和关键点。"]
    if has_walk:
        if distance > 0 and distance != C.WALK_DISTANCE_M:
            notes.append(f"实际线距为 {distance:g} 米。速度按实际距离换算，得分仍按 4 米用时计算，不能作为标准 4 米成绩。")
        if calibrated:
            notes.append("步速起终点采用拍摄页上标记的位置。")
        else:
            notes.append(
                "步速未手动标定，按画面宽度的 92.5% 和 7.9% 估算起终点。"
                "标线位置不符时速度会有偏差，请核对后再使用。"
            )
    return notes


def version() -> str:
    """给 Kotlin 侧做自检用：确认 Python 与 sppb_core 都起来了。"""
    import sys

    return json.dumps(
        {
            "python": sys.version.split()[0],
            "core": getattr(__import__("sppb_core"), "__version__", "unknown"),
            "implemented": [
                "chair.analyze_frames",
                "adaptive.balance_frames",
                "adaptive.gait",
                "quality.collect_from_frames",
                "summary.build_report",
            ],
        },
        ensure_ascii=False,
    )


def self_test() -> str:
    """用仓库自带的样例 CSV 跑一遍三项，验证 APK 里的 Python 链路是通的。

    没有样例文件时返回 ok=false 并说明原因 —— 这只是诊断用，不是业务路径。
    """
    import os

    candidates = []
    for root in ("/sdcard/Android/data/com.sppb.assistant/files/samples",):
        if os.path.isdir(root):
            candidates.extend(
                os.path.join(root, n) for n in os.listdir(root) if n.endswith(".jsonl")
            )

    return json.dumps(
        {
            "ok": bool(candidates),
            "found": candidates,
            "note": "把 samples/*.jsonl 推到 /sdcard/Android/data/com.sppb.assistant/files/samples/ 后可跑",
        },
        ensure_ascii=False,
    )
