package com.sppb.assistant.data

/**
 * 结果数据类 —— **字段与 `docs/CORE-MODULE.md` 里 `sppb_core.summary` 的
 * `SPPBReport.as_dict()` 逐项一致**。任何一处改名都会让「接真数据」时解析失败，
 * 所以这里刻意不做「更漂亮的」重构（比如把 items 从数组改成 map）。
 *
 * 原 JSON 形状（CORE-MODULE §3.7）：
 * ```json
 * {
 *   "subject": "P001",
 *   "created_at": "2026-12-04T16:41:31",
 *   "total": 6,                 // 平衡 + 步速 + 起坐 之和（只算已测项）
 *   "full": 8,                  // 4 × 已测项数 —— 原实现口径
 *   "max_theory": 12,           // 三项全测的理论满分
 *   "tested_items": ["balance", "walk"],
 *   "items": [ {"item":"balance","name_cn":"平衡","scored":true,"score":2,"max":4,"detail":{...}},
 *              {"item":"sts","name_cn":"5 次起坐","scored":false,"error":"没找到稳定的坐姿段"} ],
 *   "quality": { "sts": {...}, "balance": {...} },
 *   "stability": null,
 *   "notes": []
 * }
 * ```
 *
 * 非有限浮点（NaN / ±Inf）在核心层会被序列化成字符串 `"NaN"` / `"Infinity"`，
 * 因此这里所有可能溢出的数值都声明为 `Double?` 并用 [num] 解析。
 */

const val ITEM_BALANCE = "balance"
const val ITEM_WALK = "walk"
const val ITEM_STS = "sts"

/** 三项固定顺序 —— 与 PC 版报告、首页卡片、结果页一致。 */
val ITEM_ORDER = listOf(ITEM_STS, ITEM_BALANCE, ITEM_WALK)

val ITEM_CN = mapOf(ITEM_STS to "5 次起坐", ITEM_BALANCE to "平衡三姿势", ITEM_WALK to "4 米步速")
val ITEM_CN_SHORT = mapOf(ITEM_STS to "起坐", ITEM_BALANCE to "平衡", ITEM_WALK to "步速")

/** 三项中文名兜底：核心层不一定带 name_cn（老版本 JSON）。 */
fun itemName(item: String, fromJson: String? = null): String =
    fromJson?.takeIf { it.isNotBlank() } ?: ITEM_CN[item] ?: item

// ---------------------------------------------------------------------------
// 顶层
// ---------------------------------------------------------------------------
data class SppbReportDto(
    val subject: String = "",
    val createdAt: String = "",
    val total: Int = 0,
    val full: Int = 0,
    val maxTheory: Int = 12,
    val testedItems: List<String> = emptyList(),
    val items: List<ItemOutcomeDto> = emptyList(),
    val quality: Map<String, QualityDto> = emptyMap(),
    val notes: List<String> = emptyList(),
    /** 稳定性指标（平衡项才有），核心层为 null 时这里也是 null。 */
    val stability: StabilityDto? = null,
) {
    fun item(key: String): ItemOutcomeDto? = items.firstOrNull { it.item == key }

    /** 按固定顺序排列的条目（缺项补成「未测」占位，UI 好画三行）。 */
    fun orderedItems(): List<ItemOutcomeDto> = ITEM_ORDER.map { key ->
        item(key) ?: ItemOutcomeDto(item = key, nameCn = ITEM_CN[key] ?: key, scored = false, error = "本次未测")
    }

    val skippedCount: Int get() = items.count { !it.scored }
}

data class ItemOutcomeDto(
    val item: String,
    val nameCn: String,
    val scored: Boolean,
    val score: Int? = null,
    val max: Int? = null,
    val error: String? = null,
    /** 三项的 detail 结构不同，这里保留原始 JSON 文本，交给各 ItemDetail 解析器。 */
    val detailRaw: String? = null,
)

/** 质量校验（CORE-MODULE §3.6）。 */
data class QualityDto(
    val kind: String = "",
    val level: String = "",
    val ok: Boolean = true,
    val issues: List<String> = emptyList(),
    val cycles: Int? = null,
    val detectRatio: Double? = null,
    val bodyH: Double? = null,
    val footPx: Double? = null,
    val ankleVis: Double? = null,
    val fps: Double? = null,
)

data class StabilityDto(
    val rmsX: Double? = null,
    val rmsY: Double? = null,
    val spanX: Double? = null,
    val spanY: Double? = null,
    val area: Double? = null,
    val steps: Int? = null,
)

// ---------------------------------------------------------------------------
// 三项 detail（字段与各自 as_dict() 一致）
// ---------------------------------------------------------------------------
data class StsDetailDto(
    val timing: String? = null,
    val onset: Double? = null,
    val upright: Double? = null,
    val totalSeconds: Double? = null,
    val score: Int? = null,
    val standCount: Int? = null,
    val repTimes: List<Double> = emptyList(),
    /** 相邻两次站直的时间间隔（由 rep_times 差分得到，UI 展示用）。 */
    val repSeconds: List<Double> = emptyList(),
    val fps: Double? = null,
)

val StsDetailDto.fromFirstRise: Boolean
    get() = timing == "rise-to-upright-v1"

data class BalancePoseDto(
    val pose: String,
    val poseCn: String,
    val holdSeconds: Double? = null,
    /** 0 / 1 / 2 —— 注意核心层的 score 是 0 起算（不是 0-4 里的 1-4）。 */
    val score: Int? = null,
    val note: String? = null,
)

data class BalanceDetailDto(
    val score: Int? = null,
    val totalPossible: Int? = null,
    val poses: List<BalancePoseDto> = emptyList(),
    val fps: Double? = null,
)

data class WalkLineDto(val xFrom: Double = 0.0, val xTo: Double = 0.0, val distM: Double = 4.0)

data class WalkDetailDto(
    val duration: Double? = null,
    val speed: Double? = null,
    val score: Int? = null,
    val tFrom: Double? = null,
    val tTo: Double? = null,
    val frames: Int? = null,
    val line: WalkLineDto = WalkLineDto(),
)

/**
 * 一次「评估记录」—— 在 [SppbReportDto] 外面套一层本机元信息。
 *
 * 为什么要在外面套一层：核心层的 SPPBReport 只有 subject 和 created_at，
 * 没有编号 / 日期 / 记录 id，而这些是首页「上次结果摘要」和历史列表要用的。
 * 这些**附加字段一律放在 [AssessmentRecord] 里，不动 [SppbReportDto] 的形状**，
 * 这样接真数据时核心层 JSON 可以原样塞进来。
 */
data class AssessmentRecord(
    val id: String,
    val subjectName: String,
    val subjectCode: String,
    /** 评定日期（yyyy-MM-dd），由受试者信息页填写，缺省取 created_at 的日期部分。 */
    val date: String,
    /** 本次跑了哪几项；UI 用它决定历史趋势图的分母。 */
    val testedItems: List<String> = emptyList(),
    val report: SppbReportDto,
    val savedAtMs: Long = 0L,
) {
    /** 未计分的项目不参与分母。 */
    val displayFull: Int get() = report.full
    val isSample: Boolean get() = id.startsWith(LocalReportRepository.ID_SAMPLE)
    val displayTotal: Int get() = report.total

    /** 列表/报告抬头用的称呼：有姓名用姓名，否则用编号，再否则「未命名」。 */
    val displayName: String
        get() = subjectName.ifBlank { subjectCode.ifBlank { "未命名" } }
}
