package com.sppb.assistant.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.sppb.assistant.data.AssessmentRecord
import com.sppb.assistant.data.ITEM_CN
import com.sppb.assistant.data.ITEM_ORDER
import com.sppb.assistant.data.ItemOutcomeDto
import com.sppb.assistant.ui.MetricLine
import com.sppb.assistant.ui.PlainLanguage
import com.sppb.assistant.ui.ProblemItem
import com.sppb.assistant.ui.Tone
import com.sppb.assistant.ui.common.DisclaimerFooter
import com.sppb.assistant.ui.common.NoteBox
import com.sppb.assistant.ui.common.NoteKind
import com.sppb.assistant.ui.common.SppbCard
import com.sppb.assistant.ui.theme.SppbIcon
import com.sppb.assistant.ui.common.SppbScreen
import com.sppb.assistant.ui.common.SectionTitle
import com.sppb.assistant.ui.common.ToneChip
import com.sppb.assistant.ui.theme.Radius
import com.sppb.assistant.ui.theme.Space
import com.sppb.assistant.ui.theme.SppbIcons
import com.sppb.assistant.ui.theme.Touch
import com.sppb.assistant.ui.theme.TypeTokens
import com.sppb.assistant.ui.theme.semantic

/**
 * 结果页。
 *
 * 版面顺序＝阅读顺序（老人一屏能读完关键信息）：
 *  ① 大分数 + 一句「属于哪一档」的区间描述（**不是判定**："三项合计 7-9 分"）；
 *  ② 三项各自的小分条（跳过项显示「跳过」，不是 0 分）；
 *  ③ 每项的关键指标（计时 / 速度 / 保持秒数）；
 *  ④ 「需要留意的地方」——把问题项翻译成白话 + 下一步建议；
 *  ⑤ 免责声明（常驻）。
 */
@Composable
fun ResultScreen(
    record: AssessmentRecord,
    repoHint: String?,
    onBack: () -> Unit,
    onReport: () -> Unit,
    onHome: () -> Unit,
    onRetest: (String) -> Unit,
) {
    val report = record.report
    val full = record.displayFull
    val tone = Tone.forScore(report.total, full)

    SppbScreen(title = "评估结果", onBack = onBack, subtitle = "${record.displayName} · ${record.date}") {
        Column(
            Modifier
                .fillMaxWidth()
                .verticalScroll(rememberScrollState())
                .padding(bottom = Space.XXL),
            verticalArrangement = Arrangement.spacedBy(Space.L),
        ) {
            // ── 总分 ───────────────────────────────────
            SppbCard {
                Column(Modifier.fillMaxWidth(), horizontalAlignment = Alignment.CenterHorizontally) {
                    Text(if (report.testedItems.size == 3) "三项合计" else "已计分项目合计", style = TypeTokens.Caption, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    Spacer(Modifier.height(Space.XS))
                    Row(verticalAlignment = Alignment.Bottom) {
                        Text(
                            report.total.toString(),
                            style = TypeTokens.NumberXL.copy(fontWeight = FontWeight.Bold),
                            color = toneColor(tone),
                        )
                        Text(
                            " / $full",
                            style = TypeTokens.TitleL,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            modifier = Modifier.padding(bottom = 10.dp),
                        )
                    }
                    Spacer(Modifier.height(Space.S))
                    ToneChip(text = PlainLanguage.totalBand(report.total, report.testedItems.size), tone = tone)
                    Spacer(Modifier.height(Space.S))
                    Text(
                        PlainLanguage.totalExplain(report),
                        style = TypeTokens.Caption,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }

            // ── 三项小分 ────────────────────────────────
            SectionTitle("每一项")
            ITEM_ORDER.forEach { item ->
                ItemScoreRow(
                    outcome = report.item(item),
                    itemName = ITEM_CN[item] ?: item,
                    onRetest = { onRetest(item) },
                )
            }

            // ── 关键指标 ────────────────────────────────
            SectionTitle("关键数据")
            ITEM_ORDER.forEach { item ->
                val o = report.item(item)
                if (o != null && o.scored) {
                    DetailCard(o = o)
                }
            }

            // ── 需要留意的地方 ───────────────────────────
            val problems = PlainLanguage.problems(report)
            SectionTitle("需要留意的地方")
            if (problems.isEmpty()) {
                NoteBox(text = "这次三项都按常规完成了，没有需要特别说明的地方。", kind = NoteKind.GOOD)
            } else {
                problems.forEach { p -> ProblemCard(p) }
            }

            // ── 拍摄质量 ────────────────────────────────
            val qualityIssues = report.quality.values.filter { it.issues.isNotEmpty() }
            if (qualityIssues.isNotEmpty()) {
                SectionTitle("拍摄质量提示")
                qualityIssues.forEach { q ->
                    NoteBox(
                        text = "${ITEM_CN[q.kind] ?: q.kind}：" + q.issues.joinToString("；") +
                                if (q.ok) "" else "。本项质量未通过，请重拍后再使用。",
                        kind = if (q.ok) NoteKind.INFO else NoteKind.WARN,
                    )
                }
            }

            report.notes.filter { it.contains("未手动标定") || it.contains("没有标定") || it.contains("不能作为标准") || it.startsWith("起坐按首次起身") }.forEach {
                NoteBox(text = it.replace("**", ""), kind = NoteKind.WARN)
            }
            // ── 数据来源 ────────
            if (repoHint != null) {
                Text(
                    "数据来源：$repoHint",
                    style = TypeTokens.Caption,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }

            // ── 主操作 ─────────────────────────────────
            Button(
                onClick = onReport,
                modifier = Modifier
                    .fillMaxWidth()
                    .height(Touch.Primary),
                shape = RoundedCornerShape(Radius.Button),
            ) {
                SppbIcon(SppbIcons.Share, contentDescription = null, size = 24.dp)
                Spacer(Modifier.width(Space.S))
                Text("生成报告 / 分享", style = TypeTokens.Title)
            }
            OutlinedButton(
                onClick = onHome,
                modifier = Modifier
                    .fillMaxWidth()
                    .height(Touch.Primary),
                shape = RoundedCornerShape(Radius.Button),
            ) {
                Text("回到首页", style = TypeTokens.Title, color = MaterialTheme.colorScheme.primary)
            }

            DisclaimerFooter()
        }
    }
}

// ─────────────────────────────────────────────────────────────
// 单项分数条
// ─────────────────────────────────────────────────────────────

@Composable
private fun ItemScoreRow(outcome: ItemOutcomeDto?, itemName: String, onRetest: () -> Unit) {
    val max = outcome?.max ?: 4
    val tone = when {
        outcome == null -> Tone.MUTED
        !outcome.scored -> Tone.MUTED
        else -> Tone.forScore(outcome.score, max)
    }
    SppbCard {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(Space.XS)) {
                Text(itemName, style = TypeTokens.BodyStrong)
                Text(
                    when {
                        outcome == null -> "这次没有测这一项"
                        !outcome.scored -> "这次跳过了，不计分"
                        else -> bandOf(outcome.item, outcome.score ?: 0)
                    },
                    style = TypeTokens.Caption,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            Spacer(Modifier.width(Space.M))
            Text(
                when {
                    outcome == null -> "未测"
                    !outcome.scored -> "跳过"
                    else -> "${outcome.score}/$max"
                },
                style = TypeTokens.Title.copy(fontWeight = FontWeight.Bold),
                color = toneColor(tone),
            )
            TextButton(onClick = onRetest, modifier = Modifier.heightIn(min = Touch.Min)) {
                Text("重测", style = TypeTokens.Caption, color = MaterialTheme.colorScheme.primary)
            }
        }
        // 4 格小分点：读得快，不用算
        Spacer(Modifier.height(Space.S))
        Row(horizontalArrangement = Arrangement.spacedBy(Space.XS)) {
            repeat(max) { i ->
                val filled = outcome != null && outcome.scored && i < (outcome.score ?: 0)
                Box(
                    Modifier
                        .weight(1f)
                        .height(10.dp)
                        .clip(RoundedCornerShape(5.dp))
                        .background(if (filled) toneColor(tone) else MaterialTheme.colorScheme.surfaceVariant)
                )
            }
        }
    }
}

// ─────────────────────────────────────────────────────────────
// 关键指标卡
// ─────────────────────────────────────────────────────────────

@Composable
private fun DetailCard(o: ItemOutcomeDto) {
    // detail 在原 JSON 里是三套不同结构，这里按需解析（解析失败就当作「没读出来」）
    val raw = o.detailRaw
    val lines: List<MetricLine> = when (o.item) {
        com.sppb.assistant.data.ITEM_STS ->
            com.sppb.assistant.data.SppbJson.parseSts(raw)?.let { PlainLanguage.stsLines(o, it) } ?: emptyList()
        com.sppb.assistant.data.ITEM_BALANCE ->
            com.sppb.assistant.data.SppbJson.parseBalance(raw)?.let { PlainLanguage.balanceLines(it) } ?: emptyList()
        com.sppb.assistant.data.ITEM_WALK ->
            com.sppb.assistant.data.SppbJson.parseWalk(raw)?.let { PlainLanguage.walkLines(it) } ?: emptyList()
        else -> emptyList()
    }
    SppbCard {
        Text(ITEM_CN[o.item] ?: o.nameCn, style = TypeTokens.BodyStrong)
        Spacer(Modifier.height(Space.S))
        if (lines.isEmpty()) {
            Text("这一项的数据没有读出，可以重测一次。", style = TypeTokens.Caption, color = MaterialTheme.colorScheme.onSurfaceVariant)
        } else {
            lines.forEach { m ->
                Row(Modifier.padding(vertical = Space.XS), verticalAlignment = Alignment.CenterVertically) {
                    Text(m.label, style = TypeTokens.Body, color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.weight(1f))
                    Text(
                        m.value,
                        style = TypeTokens.BodyStrong,
                        color = toneColor(m.tone),
                    )
                }
            }
        }
    }
}

// ─────────────────────────────────────────────────────────────
// 问题项白话卡
// ─────────────────────────────────────────────────────────────

@Composable
private fun ProblemCard(p: ProblemItem) {
    val c = toneColor(p.tone)
    Row(
        Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(Radius.Card))
            .background(MaterialTheme.colorScheme.surface)
            .padding(Space.L),
        verticalAlignment = Alignment.Top,
    ) {
        Box(
            Modifier
                .padding(top = 8.dp)
                .size(10.dp)
                .clip(CircleShape)
                .background(c),
        )
        Spacer(Modifier.width(Space.M))
        Column(verticalArrangement = Arrangement.spacedBy(Space.XS)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(p.title, style = TypeTokens.BodyStrong, modifier = Modifier.weight(1f))
                Text(p.scoreLabel, style = TypeTokens.Caption.copy(fontWeight = FontWeight.Bold), color = c)
            }
            Text(p.reason, style = TypeTokens.Body, color = MaterialTheme.colorScheme.onSurface)
            Text(
                p.advice,
                style = TypeTokens.Caption,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

/** 单项的「分数区间」描述（只说区间，不下结论）。 */
private fun bandOf(item: String, score: Int): String = when (item) {
    "sts" -> PlainLanguage.stsBand(score)
    "balance" -> PlainLanguage.balanceBand(score)
    else -> PlainLanguage.walkBand(score)
}
