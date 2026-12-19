package com.sppb.assistant.ui.screens.capture

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.size
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.sppb.assistant.ui.theme.TypeTokens
import com.sppb.assistant.ui.theme.semantic

/**
 * 计时环。
 *
 * 设计说明：
 *  - **环 + 中间大数字**是老人最容易读懂的形式（比「12.4s」这类文本公差少一个数量级）；
 *  - 无分段需求的项（起坐、步速）显示「进行中 / 秒数」；
 *  - 有分段需求的项（平衡 3×10 秒）环按 10 秒走满一圈，满圈时闪一下并切到下一姿势。
 *
 * 环的进度用 `animateFloatAsState` 平滑，数字用整数秒（避免读秒跳动干扰注意力）。
 */
@Composable
fun TimerRing(
    seconds: Float,
    active: Boolean,
    modifier: Modifier = Modifier,
    /** 分段信息：总段数 / 当前段序号（从 1 开始）/ 每段秒数；不需要分段传 null */
    phases: List<CaptureSpec.Phase>? = null,
    phaseIndex: Int = 0,
    countdown: Int? = null,
    preparing: Boolean = false,
) {
    val target = if (countdown != null) {
        countdown.toFloat() / CapturePreparation.COUNTDOWN_SECONDS
    } else if (phases != null && phases.isNotEmpty()) {
        val secs = phases[phaseIndex.coerceIn(0, phases.lastIndex)].seconds.toFloat()
        ((seconds - phases.take(phaseIndex).sumOf { it.seconds }) / secs).coerceIn(0f, 1f)
    } else {
        // 非分段项：一分钟走满一圈
        ((seconds % 60f) / 60f)
    }
    val progress by animateFloatAsState(target, tween(220), label = "ring")

    val s = semantic
    val trackColor = MaterialTheme.colorScheme.surfaceVariant
    val progressColor = if (preparing) s.overlayLine else if (active) s.good else MaterialTheme.colorScheme.onSurfaceVariant

    Box(modifier = modifier.size(128.dp), contentAlignment = Alignment.Center) {
        Canvas(Modifier.size(128.dp)) {
            val stroke = minOf(10.dp.toPx(), size.minDimension * 0.06f)
            val inset = stroke / 2f
            val arcSize = Size(size.width - stroke, size.height - stroke)
            drawArc(
                color = trackColor,
                startAngle = -90f,
                sweepAngle = 360f,
                useCenter = false,
                topLeft = Offset(inset, inset),
                size = arcSize,
                style = Stroke(width = stroke, cap = StrokeCap.Round),
            )
            if (progress > 0f) {
                drawArc(
                    color = progressColor,
                    startAngle = -90f,
                    sweepAngle = 360f * progress,
                    useCenter = false,
                    topLeft = Offset(inset, inset),
                    size = arcSize,
                    style = Stroke(width = stroke, cap = StrokeCap.Round),
                )
            }
        }
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            Text(
                text = if (preparing) countdown?.toString() ?: "…" else if (phases != null && phases.isNotEmpty()) {
                    (seconds.toInt() - phases.take(phaseIndex).sumOf { it.seconds }).coerceIn(0, phases[phaseIndex].seconds).toString()
                } else {
                    seconds.toInt().toString()
                },
                style = TypeTokens.Title.copy(fontWeight = FontWeight.Bold),
                color = androidx.compose.ui.graphics.Color.White,
            )
            if (!preparing) Text(
                text = if (phases != null && phases.isNotEmpty()) {
                    phases[phaseIndex.coerceIn(0, phases.lastIndex)].label
                } else {
                    if (active) "秒" else "待开始"
                },
                style = TypeTokens.Label,
                color = androidx.compose.ui.graphics.Color(0xFFD7E4DF),
                textAlign = TextAlign.Center,
            )
        }
    }
}
