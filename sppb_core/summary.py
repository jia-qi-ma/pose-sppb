"""summary.py —— 三项汇总 + 可直接喂给移动端 UI 的结果结构

汇总口径（出处 sppb_report.py:326-338，原样保留）
    n_items = 实际完成的项数（平衡 / 步速 / 起坐，0..3）
    full    = 4 * n_items
    total   = 平衡原始分 + 步速分 + 起坐分

【关于「0-12」】
    README/NOTES 里写的是 12 分制，那是**三项全测时的上限**
    （平衡 4 + 步速 4 + 起坐 4）。但 sppb_report 打印的「满分」是
    4 × 实际项数：只测两项时显示 /8，只测一项时显示 /4。
    这是原实现的行为，本次重构不改（改了就是改计分口径）。
    如果 UI 需要固定 12 分制，请在展示层自己按 12 展示，并保留
    `tested_items` 字段让用户看到少测了哪项 —— 见 docs/CORE-MODULE.md。

序列化约定
    所有结构都有 `as_dict()`，只产出 JSON 原生类型（str/int/float/bool/None/
    list/dict）。float('nan') 与 ±inf 会被转成字符串 "NaN" / "Infinity" /
    "-Infinity"，因为标准 JSON 不支持非有限数。
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from . import constants as C
from .balance import BalanceResult, StabilityMetrics
from .quality import QualityResult
from .sts import STSResult
from .walk import WalkResult

ITEM_BALANCE = "balance"
ITEM_WALK = "walk"
ITEM_STS = "sts"
ITEM_CN = {ITEM_BALANCE: "平衡", ITEM_WALK: "4 米步速", ITEM_STS: "5 次起坐"}
ITEM_MAX = {ITEM_BALANCE: 4, ITEM_WALK: 4, ITEM_STS: 4}


def jsonable(obj: Any) -> Any:
    """递归转成 JSON 原生类型，非有限浮点转字符串。"""
    if isinstance(obj, float):
        if math.isnan(obj):
            return "NaN"
        if obj == float("inf"):
            return "Infinity"
        if obj == float("-inf"):
            return "-Infinity"
        return obj
    if isinstance(obj, dict):
        return {str(k): jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [jsonable(v) for v in obj]
    if hasattr(obj, "as_dict"):
        return jsonable(obj.as_dict())
    if hasattr(obj, "tolist"):
        return jsonable(obj.tolist())
    return obj


@dataclass
class ItemOutcome:
    """单项结果：要么有分数，要么有一条「为什么没分」。"""
    item: str
    score: int | None = None
    error: str | None = None
    detail: Any = None

    @property
    def scored(self) -> bool:
        return self.score is not None

    def as_dict(self) -> dict:
        d: dict = {"item": self.item, "name_cn": ITEM_CN.get(self.item, self.item)}
        if self.score is None:
            d["scored"] = False
            d["error"] = self.error or "未知原因"
        else:
            d["scored"] = True
            d["score"] = int(self.score)
            d["max"] = ITEM_MAX[self.item]
        if self.detail is not None:
            d["detail"] = jsonable(self.detail)
        return d


@dataclass
class SPPBReport:
    """一次完整评估的最终产物。字段顺序就是 UI 的推荐渲染顺序。"""
    subject: str = ""
    created_at: str = ""
    items: dict[str, ItemOutcome] = field(default_factory=dict)
    quality: dict[str, QualityResult] = field(default_factory=dict)
    stability: StabilityMetrics | None = None
    notes: list[str] = field(default_factory=list)

    # -- 派生量 -----------------------------------------------------------
    @property
    def tested_items(self) -> list[str]:
        return [k for k, v in self.items.items() if v.scored]

    @property
    def total(self) -> int:
        return sum(int(v.score) for v in self.items.values() if v.scored)

    @property
    def full(self) -> int:
        """满分 = 4 × 实际完成的项数（原实现口径）。"""
        return C.TOTAL_PER_ITEM * len(self.tested_items)

    @property
    def skipped(self) -> list[tuple[str, str]]:
        return [(ITEM_CN.get(k, k), v.error or "未知原因")
                for k, v in self.items.items() if not v.scored]

    def as_dict(self) -> dict:
        return jsonable({
            "subject": self.subject,
            "created_at": self.created_at or datetime.now().isoformat(timespec="seconds"),
            "total": self.total,
            "full": self.full,
            "max_theory": C.TOTAL_PER_ITEM * C.N_ITEMS,
            "tested_items": self.tested_items,
            "items": list(self.items.values()),
            "quality": self.quality,
            "stability": self.stability,
            "notes": self.notes,
        })

    def to_json(self, indent: int | None = 2) -> str:
        return json.dumps(self.as_dict(), ensure_ascii=False, indent=indent)


# ---------------------------------------------------------------------------
# 组装
# ---------------------------------------------------------------------------
def build_report(*,
                 balance: BalanceResult | None = None,
                 walk: WalkResult | None = None,
                 sts: STSResult | None = None,
                 balance_error: str | None = None,
                 walk_error: str | None = None,
                 sts_error: str | None = None,
                 quality: dict[str, QualityResult] | None = None,
                 stability: StabilityMetrics | None = None,
                 subject: str = "",
                 notes: list[str] | None = None) -> SPPBReport:
    """把三项结果拼成报告。

    没跑 / 跑失败的项也要显式登记（传 error），这样 UI 能显示「跳过」，
    而不是把缺失项当成 0 分。这一条是原 run_sppb / sppb_report 的既定行为
    （skipped 列表 + "已测 n/3 项"）。
    """
    items: dict[str, ItemOutcome] = {}

    if balance is not None:
        items[ITEM_BALANCE] = ItemOutcome(ITEM_BALANCE, score=balance.score,
                                          detail=balance)
    elif balance_error:
        items[ITEM_BALANCE] = ItemOutcome(ITEM_BALANCE, error=balance_error)

    if walk is not None:
        items[ITEM_WALK] = ItemOutcome(ITEM_WALK, score=walk.score, detail=walk)
    elif walk_error:
        items[ITEM_WALK] = ItemOutcome(ITEM_WALK, error=walk_error)

    if sts is not None:
        items[ITEM_STS] = ItemOutcome(ITEM_STS, score=sts.score, detail=sts)
    elif sts_error:
        items[ITEM_STS] = ItemOutcome(ITEM_STS, error=sts_error)

    return SPPBReport(subject=subject,
                      created_at=datetime.now().isoformat(timespec="seconds"),
                      items=items, quality=quality or {},
                      stability=stability, notes=list(notes or []))


def score_band_text(item: str, score_value: int | None) -> str:
    """给 UI 用的「分数 -> 区间文字」。与 run_sppb.py:121 / sppb_report 文案一致。"""
    if score_value is None:
        return "未评分"
    from . import sts as _sts, walk as _walk
    if item == ITEM_STS:
        return _sts.score_band(score_value)
    if item == ITEM_WALK:
        return _walk.score_band(score_value)
    return ""
