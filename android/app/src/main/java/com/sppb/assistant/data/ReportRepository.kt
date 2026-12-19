package com.sppb.assistant.data

import kotlinx.coroutines.flow.StateFlow

/** 负责本机历史和离线评分。调用方只在分析和保存均成功时打开结果。 */
interface ReportRepository {

    /** 历史记录（按时间倒序）。StateFlow 让首页/历史页自动刷新。 */
    val records: StateFlow<List<AssessmentRecord>>

    suspend fun refresh()

    /** 保存一条本机评估记录。 */
    suspend fun save(record: AssessmentRecord)

    suspend fun delete(id: String)

    suspend fun get(id: String): AssessmentRecord?

    /** 最近一次结果（首页摘要用）。 */
    suspend fun latest(): AssessmentRecord?

    /**
     * 把一次采集分析成结果。
     *
     * @param req 三项中实际采集到的分量（缺项由核心层登记为「未计分」）
     */
    suspend fun analyzeCapture(req: AnalyzeRequest): AssessmentRecord
}

/** 受试者信息（姓名可选，编号必填）。 */
data class SubjectInfo(
    val name: String = "",
    val code: String = "",
    /** yyyy-MM-dd */
    val date: String = "",
) {
    val displayName: String get() = name.ifBlank { code.ifBlank { "未命名" } }
}

/** 单项采集产物：直接指向本机落盘的文件。 */
data class CaptureArtifact(
    val item: String,
    /** 关键点 JSONL 的绝对路径（`CaptureStore.Summary.jsonlPath`）。 */
    val jsonlPath: String,
    val csvPath: String? = null,
    /** 步速项必填：地面两条线的间距（米）。 */
    val walkDistM: Double? = null,
    /** 步速项可选：预览上点的两个点（归一化 x, 0..1），供核心层换算像素标线。 */
    val walkPointA: Float? = null,
    val walkPointB: Float? = null,
    val durationSec: Double = 0.0,
    val frames: Int = 0,
    val detected: Int = 0,
) {
    val detectRate: Double get() = if (frames > 0) detected.toDouble() / frames else 0.0
}

data class AnalyzeRequest(
    val subject: SubjectInfo,
    /** item → 采集产物（起坐 / 平衡 / 步速，最多三项）。 */
    val captures: Map<String, CaptureArtifact>,
)

/** 仓库来源说明：UI 上会显示「数据来源」角标，方便验收时一眼看出跑的是真数据还是样例。 */
data class RepositoryInfo(
    val label: String,
    val isRealData: Boolean,
    val hint: String,
)
