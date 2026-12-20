package com.sppb.assistant.ui

import com.sppb.assistant.data.BalanceDetailDto
import com.sppb.assistant.data.ITEM_BALANCE
import com.sppb.assistant.data.ITEM_STS
import com.sppb.assistant.data.ITEM_WALK
import com.sppb.assistant.data.QualityDto
import com.sppb.assistant.data.SppbReportDto
import com.sppb.assistant.data.StsDetailDto
import com.sppb.assistant.data.fromFirstRise
import com.sppb.assistant.data.WalkDetailDto

/**
 * 白话解释层 —— 把算法层的数字翻译成「家里老人 / 治疗师」都看得懂的一句话。
 *
 * ## 写作纪律（重要，别改坏）
 * - **只描述「本次视频里看到了什么」**，不做健康判断、不下结论、不比较同龄人；
 * - 不提任何量表英文缩写名，不写「XX 评分标准」「正常/异常」这类词；
 * - 每句话后面都可以安全地跟上一句「动作是否标准仍需人工确认」；
 * - 分数区间文字沿用算法层的口径（CORE-MODULE 的 score_band），不自己发明门槛。
 */
object PlainLanguage {

    /** 页面底部统一的边界声明。 */
    const val DISCLAIMER =
        "本工具只做辅助评估，不能替代治疗师判断，也不作为诊断依据。分数由肢体位置自动算出，动作是否标准仍需人工复核。"

    const val PRIVACY =
        "应用在本机处理画面和关键点，不会自动上传。"

    // -----------------------------------------------------------------------
    // 区间文字（与 sppb_core 的 score_band 一致）
    // -----------------------------------------------------------------------
    fun stsBand(score: Int?): String = when (score) {
        4 -> "起坐计时较短"
        3 -> "起坐计时偏短"
        2 -> "起坐计时偏长"
        1 -> "起坐计时较长"
        else -> "本次未计分"
    }

    fun walkBand(score: Int?): String = when (score) {
        4 -> "两线间用时很短"
        3 -> "两线间用时偏短"
        2 -> "两线间用时偏长"
        1 -> "两线间用时较长"
        else -> "本次未计分"
    }

    fun balanceBand(score: Int?): String = when (score) {
        4 -> "三个姿势都保持住了"
        1, 2, 3 -> "部分姿势得分，详见各姿势保持时间"
        0 -> "三个姿势都没保持住"
        else -> "本次未计分"
    }

    /** 总分区间（使用说明 §三：10-12 良好 / 7-9 中等 / 0-6 较差，这里只复述不评判）。 */
    fun totalBand(total: Int, testedCount: Int): String = when {
        testedCount == 0 -> "这次没有可计分的项目"
        testedCount < 3 -> "已计分 $testedCount 项（满分 ${testedCount * 4}）"
        total >= 10 -> "合计 10–12 分（满分 12）"
        total >= 7 -> "合计 7-9 分（满分 12）"
        else -> "合计 0–6 分（满分 12）"
    }

    /** 总分说明：强调「分母是已测项 × 4」，避免只测一项时被误解成 12 分制。 */
    fun totalExplain(report: SppbReportDto): String {
        val tested = report.testedItems.size
        return when {
            tested == 0 -> "本次没有完成的测试项，因此没有总分。"
            tested == 3 -> "三项都测了，满分 12 分。"
            else -> "本次只测了 $tested 项，满分是 ${tested * 4} 分。" +
                "未测的项不算 0 分，只是没有算进去。"
        }
    }

    // -----------------------------------------------------------------------
    // 每项指标
    // -----------------------------------------------------------------------
    /** 起坐：用时 + 每次站起的间隔。 */
    fun stsLines(item: com.sppb.assistant.data.ItemOutcomeDto, d: StsDetailDto): List<MetricLine> {
        if (!item.scored) {
            return listOf(MetricLine("未计分", item.error ?: "未知原因", Tone.BAD))
        }
        val sec = d.totalSeconds
        val out = ArrayList<MetricLine>()
        out += MetricLine(
            if (d.fromFirstRise) "5 次起坐用时" else "首次至第 5 次站直（旧）",
            if (sec != null) fmt1(sec) + " 秒" else "—",
            Tone.NEUTRAL,
            fmt1(sec ?: 0.0) + "s",
        )
        if (d.fromFirstRise && d.onset != null && d.upright != null) {
            out += MetricLine("首次起身时刻", fmt2(d.onset) + " 秒", Tone.NEUTRAL)
            out += MetricLine("第 5 次站直时刻", fmt2(d.upright) + " 秒", Tone.NEUTRAL)
        }
        out += MetricLine("完成次数", "${d.standCount ?: 0} 次站直", Tone.NEUTRAL)
        if (d.repSeconds.isNotEmpty()) {
            out += MetricLine(
                "相邻站直间隔",
                d.repSeconds.joinToString("、") { fmt1(it) + "s" },
                Tone.NEUTRAL,
            )
        }
        out += MetricLine("本次读到的是", stsBand(item.score), Tone.forScore(item.score, 4))
        return out
    }

    /** 平衡：三个姿势各保持了几秒（10 秒是算法层的达标线）。 */
    fun balanceLines(b: BalanceDetailDto): List<MetricLine> {
        val out = ArrayList<MetricLine>()
        for (p in b.poses) {
            val hold = p.holdSeconds ?: 0.0
            val partial = p.pose == "tandem" && p.score == 1
            val met = p.score != null && p.score > 0 && !partial
            val status = when {
                partial -> "部分得分"
                met -> "保持住了"
                else -> "未达目标"
            }
            out += MetricLine(
                "${p.poseCn}（目标 10 秒）",
                fmt1(hold) + " 秒 · " + status,
                if (met) Tone.GOOD else Tone.WARN,
                fmt1(hold) + "s",
            )
        }
        return out
    }

    /** 步速：用时 + 速度 + 标线距离。 */
    fun walkLines(w: WalkDetailDto): List<MetricLine> {
        val out = ArrayList<MetricLine>()
        out += MetricLine(
            "走完用时",
            w.duration?.let { fmt2(it) + " 秒" } ?: "—",
            Tone.NEUTRAL,
            w.duration?.let { fmt2(it) + "s" },
        )
        out += MetricLine(
            "平均速度",
            w.speed?.let { fmt2(it) + " 米/秒" } ?: "—",
            Tone.NEUTRAL,
        )
        out += MetricLine(
            "标线间距",
            fmt1(w.line.distM) + " 米" + if (w.line.distM != 4.0) "（不是标准 4 米）" else "",
            if (w.line.distM == 4.0) Tone.NEUTRAL else Tone.WARN,
        )
        return out
    }

    // -----------------------------------------------------------------------
    // 问题项（不达标 / 视频不合格）的白话解释
    // -----------------------------------------------------------------------
    /**
     * 一个「问题项」的可读说明：标题 + 为什么 + 怎么办。
     * 来源有三处：核心层的 error（没找到坐姿段等）、quality.issues（脚长不足…）、分数偏低。
     */
    fun problems(report: SppbReportDto): List<ProblemItem> {
        val out = ArrayList<ProblemItem>()

        for (item in report.orderedItems()) {
            if (!item.scored) {
                out += ProblemItem(
                    title = "${item.nameCn}这次没有给分",
                    reason = explainError(item.error),
                    advice = adviceFor(item.item, item.error),
                    tone = Tone.BAD,
                    scoreLabel = "未计分",
                )
                continue
            }
            val low = (item.score ?: 4) <= 2
            if (low) {
                out += ProblemItem(
                    title = "${item.nameCn}得 ${item.score} 分（满分 4）",
                    reason = scoreReason(item.item),
                    advice = scoreAdvice(item.item),
                    tone = Tone.WARN,
                    scoreLabel = "${item.score}/4",
                )
            }
        }

        // 视频质量提示（与分数无关，但必须让人看到）
        for ((item, q) in report.quality) {
            for (issue in q.issues) {
                out += ProblemItem(
                    title = "${com.sppb.assistant.data.ITEM_CN_SHORT[item] ?: item}视频质量提示",
                    reason = issue,
                    advice = qualityAdvice(item),
                    tone = Tone.WARN,
                    scoreLabel = "提示",
                )
            }
        }
        return out
    }

    private fun explainError(err: String?): String = when {
        err == null -> "这一段没有算出结果。"
        err.startsWith("动作待复核") || err.startsWith("画面不足") -> err
        err.contains("坐姿") -> "这段起坐视频里，程序没有找到「人确实坐在椅子上」的时刻。"
        err.contains("标线") -> "这段视频里，程序没看到人从一条线走到另一条线。"
        err.contains("姿势") || err.contains("姿态") -> "这段平衡视频里，有三种站立姿势没有分清楚。"
        err.contains("未测") -> "这一项这次没有测。"
        err.contains("帧率") || err.contains("时间戳") || err.contains("连续") -> err
        err.contains("帧") -> "这段视频里能看清人的时间太短了。"
        else -> "这一段没能算出结果：$err"
    }

    private fun adviceFor(item: String, err: String?): String = when {
        err?.contains("未测") == true -> "需要的话可以补测这一项，再合并成一份完整结果。"
        item == ITEM_STS && err?.startsWith("动作待复核") == true ->
            "请由评估人员核对动作、借力及中止原因。本项未计分。"
        item == ITEM_STS -> "请确认全身和椅子入镜，肩、髋、膝和双脚清晰可见。"
        item == ITEM_BALANCE -> "换姿势时停稳一些，每个姿势保持 10 秒，脚不要挪动。"
        item == ITEM_WALK -> "检查地面两条线是否在画面里，人是否从一条线走到另一条线。"
        else -> "建议重拍一段。"
    }

    private fun scoreReason(item: String): String = when (item) {
        ITEM_STS -> "这次 5 次起坐用的时间比较长，所以分数偏低。"
        ITEM_WALK -> "这次通过两条标线之间的用时较长。"
        ITEM_BALANCE -> "部分姿势未获得满分，请核对各姿势的保持时间。"
        else -> "这一项分数偏低。"
    }

    private fun scoreAdvice(item: String): String = when (item) {
        ITEM_STS -> "坐着时把背贴住椅背，起立时尽量快，手臂抱胸不借力。"
        ITEM_WALK -> "按平时走路的速度走，不要刻意放慢或加快；确认标线间距是 4 米。"
        ITEM_BALANCE -> "先练并排站立，稳定后再练半足距、全足距；旁边一定要有人保护。"
        else -> "如有需要，可以在治疗师指导下复测。"
    }

    private fun qualityAdvice(item: String): String = when (item) {
        ITEM_BALANCE -> "平衡视频请靠近一点或把手机放低，让鞋在画面里明显一些，机位侧偏 30 度。"
        ITEM_STS -> "确认能拍到全身和椅子，人不要中途出画。"
        ITEM_WALK -> "确认相机能拍到全程，人不要走出画面。"
        else -> "按拍摄要求重拍一段。"
    }

    // -----------------------------------------------------------------------
    fun fmt1(v: Double): String = String.format(java.util.Locale.US, "%.1f", v)
    fun fmt2(v: Double): String = String.format(java.util.Locale.US, "%.2f", v)
}

enum class Tone { NEUTRAL, GOOD, WARN, BAD, MUTED
    ;
    companion object {
        fun forScore(score: Int?, max: Int): Tone = when {
            score == null -> MUTED
            score >= max -> GOOD
            score >= max - 1 -> NEUTRAL
            score >= 2 -> WARN
            else -> BAD
        }
    }
}

/** 指标行：标签 / 值 / 情感色调 / 短值（数字用的，可空）。 */
data class MetricLine(
    val label: String,
    val value: String,
    val tone: Tone = Tone.NEUTRAL,
    val shortValue: String? = null,
)

/** 问题项卡片。 */
data class ProblemItem(
    val title: String,
    val reason: String,
    val advice: String,
    val tone: Tone,
    val scoreLabel: String,
)
