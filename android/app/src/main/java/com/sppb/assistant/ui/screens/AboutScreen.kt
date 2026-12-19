package com.sppb.assistant.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.sppb.assistant.ui.AssessmentViewModel
import com.sppb.assistant.ui.common.DisclaimerFooter
import com.sppb.assistant.ui.common.NoteBox
import com.sppb.assistant.ui.common.NoteKind
import com.sppb.assistant.ui.common.SppbCard
import com.sppb.assistant.ui.common.SppbScreen
import com.sppb.assistant.ui.theme.Space
import com.sppb.assistant.ui.theme.TypeTokens

@Composable
fun AboutScreen(onBack: () -> Unit) {
    SppbScreen(title = "关于与使用须知", onBack = onBack) {
        Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(Space.L)) {
            SppbCard {
                Column(verticalArrangement = Arrangement.spacedBy(Space.M)) {
                    Text("这个 app 做什么", style = TypeTokens.BodyStrong)
                    Text(
                        "用相机采集或导入三段视频，自动找出人体关键点，再算出起坐、平衡、步速三项的计时与分数，方便您记录和跟进。",
                        style = TypeTokens.Body,
                    )
                    Text(
                        "相机采集只保存关键点，不录制原视频。应用离线计算并保存结果。分享或打印前，请核对报告中的姓名和编号。",
                        style = TypeTokens.Body,
                    )
                }
            }

            SppbCard {
                Column(verticalArrangement = Arrangement.spacedBy(Space.M)) {
                    Text("拍摄要点", style = TypeTokens.BodyStrong)
                    Text("起坐：正对拍摄，全身和椅子都要入镜，人离相机 2.5–3 米，椅子不能带轮子。", style = TypeTokens.Body)
                    Text("平衡：从侧面偏 30 度拍，脚要拍清楚，并排、半足距、全足距各站 10 秒。", style = TypeTokens.Body)
                    Text("步速：地面贴两条相距 4 米的线，固定手机拍下全程，人不要走出画面。", style = TypeTokens.Body)
                }
            }

            NoteBox(
                text = "如果拍摄质量提示「建议重拍」，别着急去算分，先按提示调整机位再拍一次会更准。",
                kind = NoteKind.INFO,
            )

            DisclaimerFooter()

            Spacer(Modifier.height(Space.M))
            Row(
                Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.Center,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text("版本 ${buildVersion()}", style = TypeTokens.Caption, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            Spacer(Modifier.height(Space.XXL))
        }
    }
}

/** 首页顶部的「关于」入口按钮。 */
@Composable
fun AboutIconButton(onClick: () -> Unit) {
    IconButton(onClick = onClick, modifier = Modifier.size(com.sppb.assistant.ui.theme.Touch.IconButton)) {
        Icon(
            imageVector = com.sppb.assistant.ui.theme.SppbIcons.Info,
            contentDescription = "关于与使用须知",
            tint = MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier.size(26.dp),
        )
    }
}

/** 供其它页面复用的「返回首页 + 重新开始」小条。 */
@Composable
fun HomeShortcut(modifier: Modifier = Modifier, text: String = "回到首页", onClick: () -> Unit) {
    TextButton(onClick = onClick, modifier = modifier) {
        Text(text, style = TypeTokens.Label.copy(fontWeight = FontWeight.SemiBold), textAlign = TextAlign.Center)
    }
}

/** 版本号：从包信息里读，避免依赖 BuildConfig（当前工程未开 buildConfig 生成）。 */
@Composable
private fun buildVersion(): String {
    val ctx = androidx.compose.ui.platform.LocalContext.current
    return remember(ctx) {
        runCatching {
            ctx.packageManager.getPackageInfo(ctx.packageName, 0).versionName
        }.getOrNull() ?: "未知"
    }
}
