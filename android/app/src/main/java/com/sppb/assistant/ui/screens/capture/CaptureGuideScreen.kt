package com.sppb.assistant.ui.screens.capture

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.sppb.assistant.data.ITEM_CN_SHORT
import com.sppb.assistant.data.ITEM_ORDER
import com.sppb.assistant.ui.AssessmentViewModel
import com.sppb.assistant.ui.common.DisclaimerFooter
import com.sppb.assistant.ui.common.NoteBox
import com.sppb.assistant.ui.common.NoteKind
import com.sppb.assistant.ui.common.SppbCard
import com.sppb.assistant.ui.theme.SppbIcon
import com.sppb.assistant.ui.common.SppbScreen
import com.sppb.assistant.ui.common.SectionTitle
import com.sppb.assistant.ui.illustration.CaptureDiagram
import com.sppb.assistant.ui.theme.Radius
import com.sppb.assistant.ui.theme.Space
import com.sppb.assistant.ui.theme.SppbIcons
import com.sppb.assistant.ui.theme.Touch
import com.sppb.assistant.ui.theme.TypeTokens
import com.sppb.assistant.ui.theme.semantic

/**
 * 拍摄引导页（进入拍摄前的图示化说明卡）。
 *
 * 结构固定，三项共用一套版式，只换内容：
 *  1. **构图示意**（Canvas 自绘，见 CaptureDiagram）——先让人「看见」怎么站、怎么摆机位；
 *  2. 三条机位要点（角度 / 距离 / 高度）；
 *  3. 动作要点（分条，带序号）；
 *  4. 时长提示 + 分段（平衡项列出三种站法）；
 *  5. 主按钮「开始拍摄」，次按钮「我拍好了，回首页」。
 *
 * 老人可用性：主按钮 58dp 高、正文 18sp、每条要点独立成行不折行过长。
 */
@Composable
fun CaptureGuideScreen(
    item: String,
    assessment: AssessmentViewModel,
    onBack: () -> Unit,
    onStartCapture: () -> Unit,
    onDoneAll: () -> Unit,
) {
    val spec = CaptureSpecs.of(item)
    val ui by assessment.state.collectAsState()
    val already = ui.captures[item]

    SppbScreen(
        title = spec.title,
        subtitle = "拍摄说明",
        onBack = onBack,
    ) {
        Column(
            Modifier
                .fillMaxWidth()
                .verticalScroll(rememberScrollState())
                .padding(bottom = Space.XXL),
            verticalArrangement = Arrangement.spacedBy(Space.L),
        ) {
            // ── 1. 构图示意 ─────────────────────────────
            SppbCard {
                CaptureDiagram(
                    item = item,
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(210.dp)
                        .clip(RoundedCornerShape(Radius.Thumb)),
                )
                Spacer(Modifier.height(Space.M))
                Text(spec.goal, style = TypeTokens.BodyStrong)
            }

            // ── 2. 机位 ────────────────────────────────
            SppbCard {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    SppbIcon(SppbIcons.Camera, contentDescription = null, size = 22.dp, tint = MaterialTheme.colorScheme.primary)
                    Spacer(Modifier.width(Space.S))
                    Text("机位", style = TypeTokens.Title)
                }
                Spacer(Modifier.height(Space.M))
                spec.camera.forEachIndexed { i, line ->
                    NumberedLine(i + 1, line)
                }
            }

            // ── 3. 动作要点 ─────────────────────────────
            SppbCard {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    SppbIcon(SppbIcons.Person, contentDescription = null, size = 22.dp, tint = MaterialTheme.colorScheme.primary)
                    Spacer(Modifier.width(Space.S))
                    Text("动作要点", style = TypeTokens.Title)
                }
                Spacer(Modifier.height(Space.M))
                spec.tips.forEachIndexed { i, line ->
                    NumberedLine(i + 1, line)
                }
            }

            // ── 4. 分段 / 时长 ───────────────────────────
            if (spec.phases.isNotEmpty()) {
                SppbCard {
                    Text("三种站法，各 10 秒", style = TypeTokens.Title)
                    Spacer(Modifier.height(Space.M))
                    Row(horizontalArrangement = Arrangement.spacedBy(Space.S)) {
                        spec.phases.forEachIndexed { i, p ->
                            Column(
                                Modifier
                                    .weight(1f)
                                    .clip(RoundedCornerShape(Radius.Chip))
                                    .background(MaterialTheme.colorScheme.primary.copy(alpha = 0.10f))
                                    .padding(vertical = Space.M),
                                horizontalAlignment = Alignment.CenterHorizontally,
                            ) {
                                Text("${i + 1}", style = TypeTokens.Caption, color = MaterialTheme.colorScheme.onSurfaceVariant)
                                Text(p.label, style = TypeTokens.BodyStrong, color = MaterialTheme.colorScheme.primary)
                                Text("${p.seconds} 秒", style = TypeTokens.Caption, color = MaterialTheme.colorScheme.onSurfaceVariant)
                            }
                        }
                    }
                }
            }
            NoteBox(
                text = spec.durationHint + "\n进入取景页后，先点「开始测试」再就位。保持姿势约 1 秒，听到三声短音和一声长音后开始。请提前调好媒体音量。",
                kind = NoteKind.INFO,
            )

            // 安全提醒：平衡项必须有人守护（不是诊断，是现场安全）
            if (item == "balance") {
                NoteBox(
                    text = "请让受试者身边一直有人护着，脚下保持干燥。站稳有困难时随时可以停下。",
                    kind = NoteKind.WARN,
                )
            }

            // ── 已拍过一次 ───────────────────────────────
            if (already != null) {
                SppbCard {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        SppbIcon(SppbIcons.Check, contentDescription = null, size = 22.dp, tint = semantic.good)
                        Spacer(Modifier.width(Space.S))
                        Text("这一项已经拍过", style = TypeTokens.BodyStrong)
                    }
                    Spacer(Modifier.height(Space.XS))
                    Text(
                        "上次时长 ${"%.1f".format(already.durationSec)} 秒，${already.frames} 帧。重拍会替换掉上一次。",
                        style = TypeTokens.Caption,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }

            // ── 主操作 ─────────────────────────────────
            Button(
                onClick = onStartCapture,
                modifier = Modifier
                    .fillMaxWidth()
                    .height(Touch.Primary),
                shape = RoundedCornerShape(Radius.Button),
            ) {
                SppbIcon(SppbIcons.Video, contentDescription = null, size = 24.dp)
                Spacer(Modifier.width(Space.S))
                Text(if (already != null) "重拍这一项" else "开始拍摄", style = TypeTokens.Title)
            }

            OutlinedButton(
                onClick = onDoneAll,
                modifier = Modifier
                    .fillMaxWidth()
                    .height(Touch.Primary),
                shape = RoundedCornerShape(Radius.Button),
            ) {
                Text("先拍别的 / 回首页", style = TypeTokens.Title, color = MaterialTheme.colorScheme.primary)
            }

            // ── 进度条：三项完成情况 ──────────────────────
            AssessmentProgress(ui = ui, current = item)

            DisclaimerFooter()
        }
    }
}

@Composable
private fun NumberedLine(n: Int, text: String) {
    Row(Modifier.padding(vertical = Space.XS), verticalAlignment = Alignment.Top) {
        Text(
            n.toString(),
            style = TypeTokens.Caption.copy(fontWeight = FontWeight.Bold),
            color = MaterialTheme.colorScheme.primary,
            modifier = Modifier
                .size(20.dp)
                .clip(CircleShape)
                .background(MaterialTheme.colorScheme.primary.copy(alpha = 0.14f))
                .padding(top = 1.dp),
        )
        Spacer(Modifier.width(Space.M))
        Text(text, style = TypeTokens.Body)
    }
}

@Composable
private fun AssessmentProgress(ui: AssessmentViewModel.UiState, current: String) {
    Column(verticalArrangement = Arrangement.spacedBy(Space.S)) {
        LinearProgressIndicator(
            progress = { ui.doneCount / 3f },
            modifier = Modifier
                .fillMaxWidth()
                .height(10.dp)
                .clip(RoundedCornerShape(5.dp)),
        )
        Row(horizontalArrangement = Arrangement.spacedBy(Space.L)) {
            ITEM_ORDER.forEach { itemKey ->
                val done = ui.done(itemKey)
                Row(verticalAlignment = Alignment.CenterVertically) {
                    SppbIcon(
                        if (done) SppbIcons.Check else SppbIcons.Play,
                        contentDescription = null,
                        size = 16.dp,
                        tint = if (done) semantic.good else MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                    Spacer(Modifier.width(Space.XS))
                    Text(
                        ITEM_CN_SHORT[itemKey] ?: itemKey,
                        style = TypeTokens.Caption,
                        color = if (itemKey == current) MaterialTheme.colorScheme.onSurface
                        else MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }
        }
    }
}
