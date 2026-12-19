package com.sppb.assistant.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.ImeAction
import com.sppb.assistant.data.ITEM_CN
import com.sppb.assistant.data.ITEM_CN_SHORT
import com.sppb.assistant.data.ITEM_ORDER
import com.sppb.assistant.data.SubjectInfo
import com.sppb.assistant.ui.AssessmentViewModel
import com.sppb.assistant.ui.common.DisclaimerFooter
import com.sppb.assistant.ui.common.NoteBox
import com.sppb.assistant.ui.common.NoteKind
import com.sppb.assistant.ui.common.SppbCard
import com.sppb.assistant.ui.common.SppbScreen
import com.sppb.assistant.ui.theme.Space
import com.sppb.assistant.ui.theme.Touch
import com.sppb.assistant.ui.theme.TypeTokens
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.clickable
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.ui.draw.clip

/**
 * 受试者信息页。
 *
 * 设计取舍：
 *  - **姓名是选填**，编号是必填的「主键」。治疗师通常不方便输真名，
 *    用编号或首字母更省事；界面上把两者都留出来，绝不会因为没填姓名卡住流程。
 *  - 日期默认今天，点一下就能改（不做日历弹窗，避免老人不熟悉控件；
 *    给「今天 / 昨天」两个快捷按钮 + 手动输入，三种人都能用）。
 */
@Composable
fun SubjectScreen(
    assessment: AssessmentViewModel,
    firstItem: String,
    onBack: () -> Unit,
    onNext: (String) -> Unit,
) {
    // 新评估与从历史发起的重测都须重新确认编号，防止沿用上次受试者。
    var name by remember { mutableStateOf("") }
    var code by remember { mutableStateOf("") }
    var date by remember { mutableStateOf(java.time.LocalDate.now().toString()) }
    val codeError = code.isBlank()
    val dateError = !isDateLike(date)

    SppbScreen(title = "受试者信息", onBack = onBack) {
        Column(
            Modifier
                .fillMaxWidth()
                .verticalScroll(rememberScrollState())
                .padding(bottom = Space.XXL),
            verticalArrangement = Arrangement.spacedBy(Space.L),
        ) {
            Text(
                "填个编号方便以后翻记录，姓名可以不填。",
                style = TypeTokens.Body,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )

            SppbCard {
                Column(verticalArrangement = Arrangement.spacedBy(Space.L)) {
                    OutlinedTextField(
                        value = name,
                        onValueChange = { name = it.take(24) },
                        label = { Text("姓名（可不填）", style = TypeTokens.Label) },
                        singleLine = true,
                        textStyle = TypeTokens.Body,
                        modifier = Modifier.fillMaxWidth().heightIn(min = Touch.Min),
                        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Next),
                    )
                    OutlinedTextField(
                        value = code,
                        onValueChange = { code = it.take(20) },
                        label = { Text("编号", style = TypeTokens.Label) },
                        placeholder = { Text("例如 P001", style = TypeTokens.Body) },
                        isError = codeError,
                        supportingText = if (codeError) {
                            { Text("编号必填，随便取一个就行，如 P001。", style = TypeTokens.Caption) }
                        } else null,
                        singleLine = true,
                        textStyle = TypeTokens.Body,
                        modifier = Modifier.fillMaxWidth().heightIn(min = Touch.Min),
                        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Next),
                    )
                    OutlinedTextField(
                        value = date,
                        onValueChange = {
                            date = it.filter { ch -> ch.isDigit() || ch == '-' }.take(10)
                        },
                        label = { Text("评估日期", style = TypeTokens.Label) },
                        isError = dateError,
                        supportingText = {
                            Text(
                                if (dateError) "格式应为 2026-12-06。" else "按 年-月-日 填写。",
                                style = TypeTokens.Caption,
                            )
                        },
                        singleLine = true,
                        textStyle = TypeTokens.Body,
                        modifier = Modifier.fillMaxWidth().heightIn(min = Touch.Min),
                        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
                        keyboardActions = KeyboardActions(onDone = {}),
                    )
                    Row(horizontalArrangement = Arrangement.spacedBy(Space.S)) {
                        DateQuickChip("今天") { date = com.sppb.assistant.data.LocalReportRepository.dateOf(System.currentTimeMillis()) }
                        DateQuickChip("昨天") { date = java.time.LocalDate.now().minusDays(1).toString() }
                    }
                }
            }

            NoteBox(
                text = "接下来要拍三段：${ITEM_CN_SHORT[ITEM_ORDER[0]]}、${ITEM_CN_SHORT[ITEM_ORDER[1]]}、${ITEM_CN_SHORT[ITEM_ORDER[2]]}。每段之前都有图示说明，按提示摆好位置再拍最省事。",
                kind = NoteKind.INFO,
            )

            Button(
                onClick = {
                    assessment.setSubject(SubjectInfo(name = name.trim(), code = code.trim(), date = date))
                    onNext(firstItem)
                },
                enabled = !codeError && !dateError,
                modifier = Modifier.fillMaxWidth().height(Touch.Primary),
            ) {
                Text("下一步：拍${ITEM_CN_SHORT[firstItem]}", style = TypeTokens.Title)
            }

            TextButton(onClick = onBack, modifier = Modifier.fillMaxWidth().heightIn(min = Touch.Min)) {
                Text("先不填，回去看看", style = TypeTokens.Label, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }

            DisclaimerFooter()
        }
    }
}

@Composable
private fun DateQuickChip(text: String, onClick: () -> Unit) {
    Column(
        Modifier
            .clip(RoundedCornerShape(com.sppb.assistant.ui.theme.Radius.Chip))
            .clickable(onClick = onClick)
            .padding(horizontal = Space.L, vertical = Space.M)
            .heightIn(min = Touch.Min),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center,
    ) {
        Text(text, style = TypeTokens.Label, color = MaterialTheme.colorScheme.primary)
    }
}

private val DATE_RE = Regex("""\d{4}-\d{2}-\d{2}""")

private fun isDateLike(s: String): Boolean {
    if (!DATE_RE.matches(s)) return false
    return runCatching { java.time.LocalDate.parse(s).year in 2000..2100 }.getOrDefault(false)
}

/** 三项名称速查（给引导页 / 结果页复用）。 */
internal val AllItemTitles: List<Pair<String, String>> =
    ITEM_ORDER.map { it to (ITEM_CN[it] ?: it) }
