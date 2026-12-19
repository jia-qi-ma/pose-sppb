package com.sppb.assistant.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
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
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.sppb.assistant.data.AssessmentRecord
import com.sppb.assistant.data.ITEM_CN
import com.sppb.assistant.data.ITEM_CN_SHORT
import com.sppb.assistant.data.ITEM_ORDER
import com.sppb.assistant.ui.AssessmentViewModel
import com.sppb.assistant.ui.PlainLanguage
import com.sppb.assistant.ui.Tone
import com.sppb.assistant.ui.common.DisclaimerFooter
import com.sppb.assistant.ui.common.NoteBox
import com.sppb.assistant.ui.common.NoteKind
import com.sppb.assistant.ui.common.SppbCard
import com.sppb.assistant.ui.theme.SppbIcon
import com.sppb.assistant.ui.common.SppbScreen
import com.sppb.assistant.ui.common.SectionTitle
import com.sppb.assistant.ui.common.ToneChip
import com.sppb.assistant.ui.illustration.CaptureDiagram
import com.sppb.assistant.ui.theme.Radius
import com.sppb.assistant.ui.theme.Space
import com.sppb.assistant.ui.theme.SppbIcons
import com.sppb.assistant.ui.theme.Touch
import com.sppb.assistant.ui.theme.TypeTokens
import com.sppb.assistant.ui.theme.semantic
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * 首页。
 *
 * 信息层级（自上而下、一屏内能看完）：
 *  1. 一句话说明这是什么；
 *  2. 三项测试卡片（大按钮，48dp 以上，含「已完成」状态）；
 *  3. 上次结果摘要（点进去看详情）；
 *  4. 免责声明常驻底部。
 */
@Composable
fun HomeScreen(
    assessment: AssessmentViewModel,
    onStartSubject: () -> Unit,
    onHistory: () -> Unit,
    onOpenRecord: (String) -> Unit,
    onAbout: () -> Unit,
    onQuickCapture: (String) -> Unit,
) {
    val ui by assessment.state.collectAsState()
    val records by assessment.repository.records.collectAsState()
    val latest = remember(records) { records.firstOrNull() }

    SppbScreen(
        title = "三项功能评估",
        subtitle = "起坐 · 平衡 · 步速",
        actions = { AboutIconButton(onClick = { if (!ui.analyzing) onAbout() }) },
    ) {
        Column(
            Modifier
                .fillMaxWidth()
                .verticalScroll(rememberScrollState())
                .padding(bottom = Space.XXL),
            verticalArrangement = Arrangement.spacedBy(Space.L),
        ) {
            // ── 上次结果摘要 ───────────────────────────
            if (latest != null) {
                LastResultCard(record = latest, onClick = { if (!ui.analyzing) onOpenRecord(latest.id) })
            } else {
                SppbCard {
                    Column(verticalArrangement = Arrangement.spacedBy(Space.S)) {
                        Text("还没有记录", style = TypeTokens.TitleL)
                        Text(
                            "拍完起坐、平衡、步速三段，这里就会出现上一次的得分。",
                            style = TypeTokens.Body,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                }
            }

            // ── 当前评估进度 ───────────────────────────
            // 坑（真机复测踩到）：这一段原来只处理「1..2 项」，三项都拍完时**什么都不显示**，
            // 而 `AssessmentViewModel.analyze()` 全仓没有任何调用点 —— 也就是用户拍完三段后
            // 界面上根本没有「出结果」的入口，只能当成没拍过。这里把 3/3 的情况补成主按钮。
            when {
                ui.doneCount == 3 -> {
                    Button(
                        onClick = { assessment.analyze { id -> onOpenRecord(id) } },
                        enabled = !ui.analyzing,
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(Touch.Primary),
                        shape = RoundedCornerShape(Radius.Button),
                    ) {
                        SppbIcon(SppbIcons.Chart, contentDescription = null, size = 24.dp)
                        Spacer(Modifier.width(Space.S))
                        Text(when {
                            ui.analyzing -> "正在算分…"
                            ui.finishedRecordId != null -> "查看这次得分"
                            else -> "三项都拍好了 · 算出这次得分"
                        }, style = TypeTokens.Title)
                    }
                }

                ui.doneCount in 1..2 -> {
                    NoteBox(
                        text = "正在进行：已拍好 ${ui.doneCount}/3 项，接着把剩下的拍完就能出结果。",
                        kind = NoteKind.INFO,
                        action = "继续",
                        onAction = { onQuickCapture(ITEM_ORDER.first { !ui.done(it) }) },
                    )
                }
            }

            // 分析失败的提示（分数算不出来时必须是可见的原话，而不是静默）
            ui.analyzeError?.let { err ->
                NoteBox(text = err, kind = NoteKind.WARN)
            }

            SectionTitle("拍了什么")
            ITEM_ORDER.forEach { item ->
                TestEntryCard(
                    item = item,
                    done = ui.done(item),
                    onClick = { if (!ui.analyzing) onQuickCapture(item) },
                )
            }

            // ── 主操作 ─────────────────────────────────
            Button(
                // 确认编号后再清空旧片段，取消输入仍可继续原来的评估。
                onClick = onStartSubject,
                enabled = !ui.analyzing,
                modifier = Modifier
                    .fillMaxWidth()
                    .height(Touch.Primary),
                shape = RoundedCornerShape(Radius.Button),
            ) {
                SppbIcon(SppbIcons.Play, contentDescription = null, size = 24.dp)
                Spacer(Modifier.width(Space.S))
                Text("开始新的一次评估", style = TypeTokens.Title)
            }

            OutlinedButton(
                onClick = onHistory,
                enabled = !ui.analyzing,
                modifier = Modifier
                    .fillMaxWidth()
                    .height(Touch.Primary),
                shape = RoundedCornerShape(Radius.Button),
            ) {
                SppbIcon(SppbIcons.Chart, contentDescription = null, size = 24.dp, tint = MaterialTheme.colorScheme.primary)
                Spacer(Modifier.width(Space.S))
                Text("看历史记录", style = TypeTokens.Title, color = MaterialTheme.colorScheme.primary)
            }

            DisclaimerFooter()
        }
    }
}

// ─────────────────────────────────────────────────────────────
// 上次结果摘要
// ─────────────────────────────────────────────────────────────

@Composable
private fun LastResultCard(record: AssessmentRecord, onClick: () -> Unit) {
    val full = record.displayFull
    val tone = Tone.forScore(record.report.total, full)
    SppbCard(onClick = onClick) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(Space.XS)) {
                Text(if (record.isSample) "示例结果 · 尚无本机记录" else "上次结果", style = TypeTokens.Caption, color = MaterialTheme.colorScheme.onSurfaceVariant)
                Row(verticalAlignment = Alignment.Bottom) {
                    Text(
                        record.report.total.toString(),
                        style = TypeTokens.NumberXL.copy(fontWeight = FontWeight.Bold),
                        color = toneColor(tone),
                    )
                    Text(
                        " / $full",
                        style = TypeTokens.Title,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.padding(bottom = 8.dp),
                    )
                }
                Text(
                    "${record.displayName} · ${record.date}",
                    style = TypeTokens.Caption,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            SppbIcon(SppbIcons.ChevronRight, contentDescription = null, size = 28.dp, tint = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        Spacer(Modifier.height(Space.M))
        Row(horizontalArrangement = Arrangement.spacedBy(Space.S)) {
            ITEM_ORDER.forEach { item ->
                val o = record.report.item(item)
                MiniScoreChip(
                    label = ITEM_CN_SHORT[item] ?: item,
                    text = when {
                        o == null -> "未测"
                        !o.scored -> "跳过"
                        else -> "${o.score}/4"
                    },
                    tone = when {
                        o == null -> Tone.MUTED
                        !o.scored -> Tone.MUTED
                        else -> Tone.forScore(o.score, 4)
                    },
                )
            }
        }
    }
}

@Composable
private fun MiniScoreChip(label: String, text: String, tone: Tone) {
    val c = toneColor(tone)
    Row(
        Modifier
            .clip(RoundedCornerShape(Radius.Chip))
            .background(c.copy(alpha = 0.12f))
            .padding(horizontal = Space.M, vertical = Space.S),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(Space.XS),
    ) {
        Text(label, style = TypeTokens.Caption, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Text(text, style = TypeTokens.Caption.copy(fontWeight = FontWeight.Bold), color = c)
    }
}

@Composable
internal fun toneColor(tone: Tone): Color = when (tone) {
    Tone.GOOD -> semantic.good
    Tone.WARN -> semantic.warn
    Tone.BAD -> semantic.bad
    Tone.MUTED -> MaterialTheme.colorScheme.onSurfaceVariant
    Tone.NEUTRAL -> MaterialTheme.colorScheme.onSurface
}

// ─────────────────────────────────────────────────────────────
// 单项入口卡
// ─────────────────────────────────────────────────────────────

private fun subtitleOf(item: String): String = when (item) {
    "sts" -> "坐 → 站 5 次，看看腿劲"
    "balance" -> "三种站法，各站 10 秒"
    else -> "走 4 米，看看走得快不快"
}

private fun metaOf(item: String): String = when (item) {
    "sts" -> "正对拍 · 2.5–3 米 · 无轮椅 · 抱胸 · 约 1 分钟"
    "balance" -> "侧面 30° · 拍清脚 · 约 1 分钟"
    else -> "地面 4 米标线 · 单程走 · 约 1 分钟"
}

@Composable
private fun TestEntryCard(item: String, done: Boolean, onClick: () -> Unit) {
    SppbCard(onClick = onClick) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            CaptureDiagram(
                item = item,
                modifier = Modifier
                    .width(112.dp)
                    .height(70.dp)
                    .clip(RoundedCornerShape(Radius.Thumb)),
            )
            Spacer(Modifier.width(Space.L))
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(Space.XS)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(ITEM_CN[item] ?: item, style = TypeTokens.Title, modifier = Modifier.weight(1f))
                    if (done) {
                        Box(
                            Modifier
                                .size(26.dp)
                                .clip(CircleShape)
                                .background(semantic.good),
                            contentAlignment = Alignment.Center,
                        ) {
                            SppbIcon(SppbIcons.Check, contentDescription = "已完成", size = 18.dp, tint = Color.White)
                        }
                    }
                }
                Text(subtitleOf(item), style = TypeTokens.Body, color = MaterialTheme.colorScheme.onSurface)
                Text(metaOf(item), style = TypeTokens.Caption, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            SppbIcon(SppbIcons.ChevronRight, contentDescription = null, size = 26.dp, tint = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}
