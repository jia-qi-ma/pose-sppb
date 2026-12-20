package com.sppb.assistant.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.unit.dp
import com.sppb.assistant.data.ITEM_CN_SHORT
import com.sppb.assistant.data.ITEM_STS
import com.sppb.assistant.data.AssessmentRecord
import com.sppb.assistant.data.SppbJson
import com.sppb.assistant.ui.AssessmentViewModel
import com.sppb.assistant.ui.PlainLanguage
import com.sppb.assistant.ui.common.DisclaimerFooter
import com.sppb.assistant.ui.common.EmptyState
import com.sppb.assistant.ui.common.SppbCard
import com.sppb.assistant.ui.common.SppbScreen
import com.sppb.assistant.ui.common.SectionTitle
import com.sppb.assistant.ui.illustration.EmptyHistoryIllustration
import com.sppb.assistant.ui.theme.Radius
import com.sppb.assistant.ui.theme.Space
import com.sppb.assistant.ui.theme.Touch
import com.sppb.assistant.ui.theme.TypeTokens
import com.sppb.assistant.ui.theme.semantic

/**
 * 历史记录页：本地列表 + 单项趋势。
 *
 * 趋势图**用 Compose Canvas 自绘**，不引第三方图表库——需求明确要求，
 * 而且自绘才能保证 16sp 起的大字标签、≥3px 的线宽、够大的点，
 * 第三方库在老人机上普遍偏细偏小。
 */
@Composable
fun HistoryScreen(
    assessment: AssessmentViewModel,
    onBack: () -> Unit,
    onOpenRecord: (String) -> Unit,
    onStartNew: () -> Unit,
) {
    val entries by assessment.repository.records.collectAsState()
    val records = remember(entries) { entries.filterNot { it.isSample } }
    // 不把不同受试者的记录连成同一条趋势线。未填写编号时无法判断是否同一人。
    val chrono = remember(records) { trendRecords(records) }

    SppbScreen(title = "历史记录", onBack = onBack, subtitle = "${records.size} 次记录") {
        if (records.isEmpty()) {
            EmptyState(
                illustration = { EmptyHistoryIllustration(Modifier.size(180.dp)) },
                title = "还没有记录",
                message = "完成一次评估后，这里会按时间列出每一次的分数，并画出变化趋势。",
                actionText = "现在开始",
                onAction = onStartNew,
            )
            return@SppbScreen
        }

        Column(
            Modifier
                .fillMaxWidth()
                .verticalScroll(rememberScrollState())
                .padding(bottom = Space.XXL),
            verticalArrangement = Arrangement.spacedBy(Space.L),
        ) {
            SectionTitle("每一项的变化")
            Text(
                if (chrono.last().subjectCode.isBlank()) "这次没有填写编号，只展示最近一次的得分。"
                else "编号 ${chrono.last().subjectCode} · 最近 ${minOf(10, chrono.size)} 次评估，按时间从左到右排列。",
                style = TypeTokens.Caption,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            TrendChart(records = chrono)

            SectionTitle("全部记录")
            records.forEach { r ->
                RecordRow(record = r, onClick = { onOpenRecord(r.id) })
            }

            Button(
                onClick = onStartNew,
                modifier = Modifier.fillMaxWidth().height(Touch.Primary),
                shape = RoundedCornerShape(Radius.Button),
            ) {
                Text("开始新的一次评估", style = TypeTokens.Title)
            }

            DisclaimerFooter()
        }
    }
}

// ─────────────────────────────────────────────────────────────
// 折线图（Canvas 自绘）
// ─────────────────────────────────────────────────────────────

internal fun trendRecords(records: List<com.sppb.assistant.data.AssessmentRecord>): List<com.sppb.assistant.data.AssessmentRecord> {
    val latest = records.maxByOrNull { it.savedAtMs } ?: return emptyList()
    if (latest.subjectCode.isBlank()) return listOf(latest)
    return records.filter { it.subjectCode == latest.subjectCode }.sortedBy { it.savedAtMs }
}

internal fun chairTiming(record: AssessmentRecord): String? {
    val outcome = record.report.item(ITEM_STS)?.takeIf { it.scored } ?: return null
    return SppbJson.parseSts(outcome.detailRaw).timing ?: "legacy"
}

private val COLOR_STS = androidx.compose.ui.graphics.Color(0xFF0F6B4F)
private val COLOR_BAL = androidx.compose.ui.graphics.Color(0xFF2F6FB5)
private val COLOR_WLK = androidx.compose.ui.graphics.Color(0xFFB26A00)

/** 同分时把 n 个系列的点横向摊开，居中对称。只有一个系列时返回 0。 */
private fun laneOffset(index: Int, count: Int, step: Float): Float =
    if (count <= 1) 0f else (index - (count - 1) / 2f) * step

@Composable
private fun TrendChart(records: List<com.sppb.assistant.data.AssessmentRecord>) {
    // 只画最近 10 次，避免点挤在一起
    val shown = records.takeLast(10)
    val chairTimings = remember(shown) { shown.map(::chairTiming) }
    val series = listOf(
        Triple("sts", ITEM_CN_SHORT["sts"] ?: "起坐", COLOR_STS),
        Triple("balance", ITEM_CN_SHORT["balance"] ?: "平衡", COLOR_BAL),
        Triple("walk", ITEM_CN_SHORT["walk"] ?: "步速", COLOR_WLK),
    )

    SppbCard {
        Column(verticalArrangement = Arrangement.spacedBy(Space.M)) {
            if (chairTimings.filterNotNull().distinct().size > 1) {
                Text("起坐计时方式有变化，新旧记录之间不连线。", style = TypeTokens.Caption,
                    color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            // 图例
            Row(horizontalArrangement = Arrangement.spacedBy(Space.L)) {
                series.forEach { (_, label, color) ->
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Box(Modifier.size(12.dp).clip(RoundedCornerShape(3.dp)).background(color))
                        Spacer(Modifier.width(Space.XS))
                        Text(label, style = TypeTokens.Caption, color = MaterialTheme.colorScheme.onSurface)
                    }
                }
            }

            val labelHalfHeight = with(androidx.compose.ui.platform.LocalDensity.current) { TypeTokens.Caption.lineHeight.toPx() / 2f }
            val axisColor = MaterialTheme.colorScheme.outlineVariant
            val gridColor = axisColor.copy(alpha = 0.5f)
            // 在 Composable 作用域里取好再交给 Canvas：Canvas 的 lambda 不是 @Composable
            val pointRingColor = MaterialTheme.colorScheme.surface

            Row {
                // Y 轴刻度：用 Text 排在 Canvas 左侧，字号跟随系统，比画布写字清晰
                // 刻度必须和 Canvas 里 yAt() 的公式对齐：yAt(4)=topPad、yAt(2)=中线、
                // yAt(0)= 底边，所以顶部/底部各留出 Canvas 的 topPad/bottomPad（12dp），
                // 中间用三等分（4 在上三分之一线、2 在中间、0 在下三分之一线）。
                // 以前用 SpaceBetween 把三个文字平均分到 0/105/210 三个位置，与网格线
                // 差着一半的间距，看上去就成了「点画在 2 分高度」。
                val pad = 12.dp
                Column(
                    Modifier
                        .width(30.dp)
                        .height(210.dp)
                        .padding(top = pad, bottom = pad),
                    verticalArrangement = Arrangement.SpaceBetween,
                ) {
                    listOf("4", "2", "0").forEach {
                        Text(it, style = TypeTokens.Caption, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                }
                androidx.compose.foundation.Canvas(
                    modifier = Modifier
                        .weight(1f)
                        .height(210.dp)
                ) {
                    val leftPad = 12.dp.toPx()
                    val rightPad = 12.dp.toPx()
                    val topPad = 12.dp.toPx() + labelHalfHeight
                    val bottomPad = topPad
                    val plotW = size.width - leftPad - rightPad
                    val plotH = size.height - topPad - bottomPad
                    if (plotW <= 0 || plotH <= 0) return@Canvas

                    fun xAt(i: Int): Float =
                        if (shown.size <= 1) leftPad + plotW / 2f
                        else leftPad + plotW * i / (shown.size - 1).toFloat()

                    fun yAt(score: Int): Float = topPad + plotH * (1f - score / 4f)

                    listOf(0, 2, 4).forEach { v ->
                        drawLine(
                            color = gridColor,
                            start = androidx.compose.ui.geometry.Offset(leftPad, yAt(v)),
                            end = androidx.compose.ui.geometry.Offset(size.width - rightPad, yAt(v)),
                            strokeWidth = 1.5f,
                        )
                    }

                    drawLine(
                        color = axisColor,
                        start = androidx.compose.ui.geometry.Offset(leftPad, size.height - bottomPad),
                        end = androidx.compose.ui.geometry.Offset(size.width - rightPad, size.height - bottomPad),
                        strokeWidth = 2f,
                    )

                    // ── 折线 + 数据点 ───────────────────────────────────
                    // 两项一定要分开做：先画完三条折线，再统一画点。
                    // 以前是三系列各自「线+点」一轮，谁后画谁的点压在上面——三项同分时
                    // 先画的那个系列的点就被后画的完全盖住（样例里起坐/步速都是 4 分，
                    // 于是绿色起坐点整个消失）。分开画 + 横向错位之后，同分的点也能各露一半。
                    val visibleSeries = series.filter { (key, _, _) ->
                        shown.any { rec -> rec.report.item(key)?.let { it.scored && it.score != null } == true }
                    }
                    val seriesPointCount = visibleSeries.size
                    val laneStep = if (seriesPointCount > 1) 6.dp.toPx() else 0f

                    // 相邻两次同分且多个系列重合时，沿同一条水平线交替用色。
                    // 分值仍落在原刻度。任一端缺测就不连线。
                    for (i in 1 until shown.size) {
                        val segments = visibleSeries.mapIndexedNotNull { index, (item, _, color) ->
                            fun scoreAt(n: Int) = shown[n].report.item(item)?.takeIf { it.scored }?.score?.coerceIn(0, 4)
                            if (item == ITEM_STS && chairTimings[i-1] != chairTimings[i]) {
                                return@mapIndexedNotNull null
                            }
                            val from = scoreAt(i - 1) ?: return@mapIndexedNotNull null
                            val to = scoreAt(i) ?: return@mapIndexedNotNull null
                            val dx = laneOffset(index, seriesPointCount, laneStep)
                            val start = androidx.compose.ui.geometry.Offset(xAt(i - 1) + dx, yAt(from))
                            val end = androidx.compose.ui.geometry.Offset(xAt(i) + dx, yAt(to))
                            Triple(start, end, color)
                        }
                        val horizontal = segments.filter { it.first.y == it.second.y }.groupBy { it.first.y }
                        segments.forEach { (start, end, color) ->
                            if (start.y != end.y) drawLine(color, start, end, strokeWidth = 4.5f)
                        }
                        horizontal.values.forEach { same ->
                            val start = same.first().first
                            val end = same.last().second
                            val length = end.x - start.x
                            val repeats = if (same.size == 1) 1 else
                                (length / (10.dp.toPx() * same.size)).toInt().coerceAtLeast(1)
                            val count = repeats * same.size
                            repeat(count) { j ->
                                val a = start.copy(x = start.x + length * j / count)
                                val b = start.copy(x = start.x + length * (j + 1) / count)
                                drawLine(same[j % same.size].third, a, b, strokeWidth = 4.5f)
                            }
                        }
                    }
                    visibleSeries.forEachIndexed { si, (item, _, color) ->
                        shown.forEachIndexed { i, rec ->
                            val o = rec.report.item(item)
                            if (o == null || !o.scored || o.score == null) return@forEachIndexed
                            val p = androidx.compose.ui.geometry.Offset(
                                xAt(i) + laneOffset(si, seriesPointCount, laneStep),
                                yAt(o.score.coerceIn(0, 4)),
                            )
                            // 实心圆点 + 深色描边圈：即使两个系列的点落到同一像素高度，
                            // 错位后也能看出是两个点；单系列时描边圈只做视觉分隔。
                            drawCircle(color = color, radius = 4.dp.toPx(), center = p)
                            drawCircle(
                                color = pointRingColor,
                                radius = 4.dp.toPx(),
                                center = p,
                                style = Stroke(width = 1.dp.toPx()),
                            )
                        }
                    }

                }
            }

            // X 轴 / Y 轴标签用 Compose Text 排（比 Canvas 画字更清晰、能跟随系统字号）
            // 纵轴说明（刻度 4/2/0 已在左侧）；不要写成「4 分」——那会被误读成
            // 某条线的数值标签，图上真实的 4 分刻度在最上面一条网格线。
            Row(Modifier.fillMaxWidth()) {
                Text(
                    "纵轴：单项得分（0–4）",
                    style = TypeTokens.Caption,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                Text("第 ${records.size - shown.size + 1} 次", style = TypeTokens.Caption, color = MaterialTheme.colorScheme.onSurfaceVariant)
                if (shown.size > 1) {
                    Text("第 ${records.size} 次", style = TypeTokens.Caption, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
            Text(
                "纵轴为单项得分（满分 4 分）。该次没做或没测出来的项，那一条线上不画点。",
                style = TypeTokens.Caption,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

// ─────────────────────────────────────────────────────────────
// 记录行
// ─────────────────────────────────────────────────────────────

@Composable
private fun RecordRow(record: com.sppb.assistant.data.AssessmentRecord, onClick: () -> Unit) {
    SppbCard(onClick = onClick) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(Space.XS)) {
                Text(
                    record.displayName,
                    style = TypeTokens.BodyStrong,
                )
                Text(
                    "${record.date} · 已测 ${record.report.testedItems.size} 项",
                    style = TypeTokens.Caption,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            Column(horizontalAlignment = Alignment.End) {
                Text(
                    "${record.report.total}/${record.displayFull}",
                    style = TypeTokens.Title.copy(fontWeight = FontWeight.Bold),
                    color = toneColor(com.sppb.assistant.ui.Tone.forScore(record.report.total, record.displayFull)),
                )
                Text(
                    PlainLanguage.totalBand(record.report.total, record.report.testedItems.size),
                    style = TypeTokens.Caption,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
    }
}
