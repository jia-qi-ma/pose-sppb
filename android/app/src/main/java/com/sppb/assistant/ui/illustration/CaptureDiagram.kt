package com.sppb.assistant.ui.illustration

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.TextMeasurer
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.sppb.assistant.data.ITEM_BALANCE
import com.sppb.assistant.data.ITEM_STS
import com.sppb.assistant.data.ITEM_WALK
import com.sppb.assistant.ui.theme.semantic

/**
 * 三类测试的**构图示意图**（矢量自绘，无位图、无外部资源）。
 *
 * 为什么自绘而不是放 PNG/SVG 进 res/drawable：
 *  1) 示意图要跟随深浅色主题取色，位图做不到「一套图两套色」；
 *  2) 图里带文字标注（2.5–3 米 / 侧偏 30° / 4 米），文字要跟系统字号缩放一起变；
 *  3) 自绘没有分辨率损失，平板 / 大屏不会糊。
 *
 * 画的内容与 `使用说明.md §二 拍摄要求` 一一对应：
 *  - [StsDiagram]：正面机位、2.5–3 米、无轮椅、双手抱胸；
 *  - [BalanceDiagram]：侧面偏 30° 机位、脚部放大提示、三种足距；
 *  - [WalkDiagram]：地面两条线 4 米、单程走、全程在画面内。
 */
@Composable
fun CaptureDiagram(item: String, modifier: Modifier = Modifier) {
    val s = semantic
    val measured = rememberTextMeasurer()
    Box(
        modifier = modifier
            .fillMaxWidth()
            .aspectRatio(16f / 10f)
    ) {
        // 底板色从语义主题里取，深色下自动变暗
        val bg = if (isDark()) Color(0xFF14201C) else Color(0xFFF0F5F2)
        val ink = if (isDark()) Color(0xFFDDEAE5) else Color(0xFF25322E)
        val accent = s.good
        val sub = if (isDark()) Color(0xFF7E918B) else Color(0xFF7A8A85)
        Canvas(Modifier.fillMaxWidth().aspectRatio(16f / 10f)) {
            drawRoundRect(bg, size = size, cornerRadius = CornerRadius(16.dp.toPx(), 16.dp.toPx()))
            val painter = DiagramPainter(
                scope = this,
                ink = ink,
                accent = accent,
                sub = sub,
                tm = measured,
                scale = 1f,
                // 缩略图（首页卡片 112dp 宽）里字号按画布宽度等比缩小，
                // 否则 12sp 的标注会互相压在一起。小到看不清就直接省略文字，只留图形。
                showText = size.width >= 420f,
            )
            when (item) {
                ITEM_STS -> painter.drawSts()
                ITEM_BALANCE -> painter.drawBalance()
                ITEM_WALK -> painter.drawWalk()
                else -> painter.drawPlaceholder()
            }
        }
    }
}

@Composable
private fun isDark(): Boolean =
    androidx.compose.material3.MaterialTheme.colorScheme.background.luminance() < 0.5f

private fun Color.luminance(): Float =
    0.2126f * red + 0.7152f * green + 0.0722f * blue

/** 内部画师：坐标一律用「画布宽 W / 高 H 的比例」，保证任意尺寸不变形。 */
private class DiagramPainter(
    val scope: DrawScope,
    val ink: Color,
    val accent: Color,
    val sub: Color,
    val tm: TextMeasurer,
    val scale: Float,
    /** false 时所有标注文字不画，仅保留图形（用于列表缩略图）。 */
    private val showText: Boolean = true,
) {
    val W = scope.size.width
    val H = scope.size.height

    fun text(t: String, x: Float, y: Float, sizeSp: Float = 12f, color: Color = ink, bold: Boolean = false, center: Boolean = false) {
        if (!showText) return
        // 小画布上统一缩小字号，保持与图形比例协调
        val factor = (W / 900f).coerceIn(0.45f, 1.35f)
        val size = (sizeSp * factor).coerceAtLeast(7f)
        val layout = tm.measure(
            t,
            style = TextStyle(fontSize = size.sp, color = color, fontWeight = if (bold) FontWeight.Bold else FontWeight.Normal),
        )
        val dx = if (center) x - layout.size.width / 2f else x
        scope.drawText(layout, topLeft = Offset(dx, y))
    }

    fun circle(cx: Float, cy: Float, r: Float, color: Color, filled: Boolean = true) {
        if (filled) scope.drawCircle(color, r, Offset(cx, cy))
        else scope.drawCircle(color, r, Offset(cx, cy), style = Stroke(2f))
    }

    fun line(x1: Float, y1: Float, x2: Float, y2: Float, color: Color, w: Float = 2f, dash: Boolean = false) {
        if (dash) {
            scope.drawLine(
                color, Offset(x1, y1), Offset(x2, y2), strokeWidth = w,
                pathEffect = PathEffect.dashPathEffect(floatArrayOf(8f, 8f)), cap = StrokeCap.Round,
            )
        } else {
            scope.drawLine(color, Offset(x1, y1), Offset(x2, y2), strokeWidth = w, cap = StrokeCap.Round)
        }
    }

    fun roundRect(l: Float, t: Float, r: Float, b: Float, color: Color, radius: Float = 0f, filled: Boolean = true, w: Float = 2f) {
        val rect = Rect(l, t, r, b)
        if (filled) scope.drawRoundRect(color, Offset(rect.left, rect.top), Size(rect.width, rect.height), CornerRadius(radius, radius))
        else scope.drawRoundRect(color, Offset(rect.left, rect.top), Size(rect.width, rect.height), CornerRadius(radius, radius), style = Stroke(w))
    }

    /** 火柴人：头、躯干、双臂、双腿。x/y 为髋部中点。 */
    fun stickFigure(cx: Float, hipY: Float, h: Float, color: Color, w: Float = 3f, armsCrossed: Boolean = false, legsTogether: Boolean = true) {
        val headR = h * 0.075f
        val headY = hipY - h * 0.42f
        scope.drawCircle(color, headR, Offset(cx, headY), style = Stroke(w))
        val neckY = headY + headR
        line(cx, neckY, cx, hipY, color, w)
        val shY = neckY + h * 0.06f
        if (armsCrossed) {
            // 抱胸：两条斜线在胸前交叉
            line(cx - h * 0.12f, shY, cx + h * 0.10f, shY + h * 0.12f, color, w)
            line(cx + h * 0.12f, shY, cx - h * 0.10f, shY + h * 0.12f, color, w)
        } else {
            line(cx, shY, cx - h * 0.14f, hipY, color, w)
            line(cx, shY, cx + h * 0.14f, hipY, color, w)
        }
        val footY = hipY + h * 0.46f
        val spread = if (legsTogether) h * 0.05f else h * 0.10f
        line(cx, hipY, cx - spread, footY, color, w)
        line(cx, hipY, cx + spread, footY, color, w)
        // 脚
        line(cx - spread, footY, cx - spread + h * 0.06f, footY, color, w)
        line(cx + spread, footY, cx + spread + h * 0.06f, footY, color, w)
    }

    // -----------------------------------------------------------------------
    // 1) 5 次起坐：正面机位
    // -----------------------------------------------------------------------
    fun drawSts() {
        // 取景框（手机屏幕比例，画出"全身 + 椅子都在框里"）
        val frameW = W * 0.34f
        val frameH = H * 0.72f
        val fx = W * 0.10f
        val fy = H * 0.14f
        roundRect(fx, fy, fx + frameW, fy + frameH, sub, radius = 12f, filled = false, w = 2.5f)
        text("取景框", fx + 8f, fy - 20f, 11f, sub)

        // 椅子（无轮：椅子腿画到地面，没有轮子圆圈）
        val chairX = fx + frameW * 0.52f
        val seatY = fy + frameH * 0.62f
        val chairW = frameW * 0.30f
        roundRect(chairX - chairW / 2, seatY, chairX + chairW / 2, seatY + 8f, ink, 3f, filled = true)
        roundRect(chairX - chairW / 2, seatY - frameH * 0.26f, chairX - chairW / 2 + 6f, seatY, ink, 2f, filled = true)
        line(chairX - chairW / 2 + 4f, seatY + 8f, chairX - chairW / 2 + 4f, seatY + frameH * 0.24f, ink, 2.5f)
        line(chairX + chairW / 2 - 4f, seatY + 8f, chairX + chairW / 2 - 4f, seatY + frameH * 0.24f, ink, 2.5f)

        // 人（双手抱胸）
        stickFigure(cx = chairX, hipY = seatY - 4f, h = frameH * 0.52f, color = accent, w = 3f, armsCrossed = true)

        // 机位：正面手机
        val phoneX = W * 0.72f
        val phoneY = H * 0.46f
        roundRect(phoneX - 16f, phoneY - 30f, phoneX + 16f, phoneY + 30f, ink, 6f, filled = false, w = 3f)
        circle(phoneX, phoneY, 5f, ink)
        text("正面", phoneX - 18f, phoneY + 40f, 13f, ink, bold = true)

        // 距离标注：2.5–3 米
        line(phoneX, phoneY, fx + frameW, fy + frameH * 0.55f, sub, 2f, dash = true)
        text("2.5–3 米", W * 0.42f, H * 0.20f, 14f, ink, bold = true)
        text("全身 + 椅子完整入镜", fx, fy + frameH + 10f, 12f, sub)
    }

    // -----------------------------------------------------------------------
    // 2) 平衡：侧面偏 30°
    // -----------------------------------------------------------------------
    fun drawBalance() {
        // 俯视示意：地面 + 人朝向 + 相机偏 30°
        val groundY = H * 0.72f
        line(W * 0.06f, groundY, W * 0.94f, groundY, sub, 2f)
        val cx = W * 0.42f
        val cy = groundY - H * 0.06f

        // 人体俯视：肩线 + 脚（前后脚）
        val facing = -90.0
        val dir = Math.toRadians(facing)
        // 脚：并排 → 示意为前后两只脚
        circle(cx - 10f, cy, 9f, accent)
        circle(cx + 12f, cy, 9f, accent.copy(alpha = 0.55f))

        // 视线/朝向箭头
        val ax = cx + (cos(dir) * W * 0.16f).toFloat()
        val ay = cy + (sin(dir) * W * 0.16f).toFloat()
        line(cx, cy, ax, ay, ink, 2.5f)
        arrowHead(cx, cy, ax, ay, ink)

        // 相机：与朝向偏 30°
        val camAngle = Math.toRadians(facing + 30.0)
        val camX = cx + (cos(camAngle) * W * 0.30f).toFloat()
        val camY = cy + (sin(camAngle) * W * 0.30f).toFloat()
        roundRect(camX - 15f, camY - 24f, camX + 15f, camY + 24f, ink, 6f, filled = false, w = 3f)
        line(camX, camY, cx, cy, sub, 2f, dash = true)

        // 30° 角标
        val arcR = W * 0.13f
        scope.drawArc(
            color = sub,
            startAngle = facing.toFloat() - 90f,
            sweepAngle = 30f,
            useCenter = false,
            topLeft = Offset(cx - arcR, cy - arcR),
            size = Size(arcR * 2, arcR * 2),
            style = Stroke(2f),
        )
        text("30°", cx + arcR * 0.62f, cy - arcR * 0.92f, 13f, ink, bold = true)
        text("侧面偏 30°", camX - 34f, camY + 30f, 13f, ink, bold = true)

        // 脚部放大镜
        val mx = W * 0.80f
        val my = H * 0.30f
        scope.drawCircle(ink, W * 0.085f, Offset(mx, my), style = Stroke(3f))
        line(mx + W * 0.06f, my + W * 0.06f, mx + W * 0.12f, my + W * 0.12f, ink, 4f)
        // 放大镜里的两只脚（前后脚）
        roundRect(mx - 18f, my - 6f, mx + 4f, my + 6f, accent, 6f)
        roundRect(mx + 2f, my - 14f, mx + 22f, my - 4f, accent.copy(alpha = 0.6f), 6f)
        text("鞋约占拇指盖大", mx - W * 0.11f, my + W * 0.11f, 11f, sub)

        text("并排 → 半足距 → 全足距，每个 10 秒", W * 0.06f, H * 0.06f, 12f, sub)
    }

    // -----------------------------------------------------------------------
    // 3) 4 米步速：地面两条线
    // -----------------------------------------------------------------------
    fun drawWalk() {
        val frameX = W * 0.06f
        val frameY = H * 0.10f
        val frameW = W * 0.88f
        val frameH = H * 0.78f
        roundRect(frameX, frameY, frameX + frameW, frameY + frameH, sub, radius = 12f, filled = false, w = 2.5f)
        text("相机取景范围", frameX + 8f, frameY - 18f, 11f, sub)

        // 地面两条线（透视：梯形地面，两线为横向短线段）
        val groundTop = frameY + frameH * 0.34f
        val groundBottom = frameY + frameH * 0.94f
        // 两侧边界
        line(frameX + frameW * 0.10f, groundBottom, frameX + frameW * 0.30f, groundTop, sub, 1.5f, dash = true)
        line(frameX + frameW * 0.90f, groundBottom, frameX + frameW * 0.70f, groundTop, sub, 1.5f, dash = true)

        // 起点线（远）与终点线（近）
        val lineA_y = groundTop + frameH * 0.10f
        val lineB_y = groundBottom - frameH * 0.06f
        val ax1 = frameX + frameW * (0.30f + 0.06f * 0.3f)
        val ax2 = frameX + frameW * (0.70f - 0.06f * 0.3f)
        line(ax1, lineA_y, ax2, lineA_y, accent, 4f)
        line(frameX + frameW * 0.10f + frameW * 0.04f, lineB_y, frameX + frameW * 0.90f - frameW * 0.04f, lineB_y, accent, 4f)
        text("起点线", ax1, lineA_y - 20f, 11f, accent, bold = true)
        text("终点线", frameX + frameW * 0.10f + frameW * 0.04f, lineB_y + 6f, 11f, accent, bold = true)

        // 人：单程，从左走向右
        val px = frameX + frameW * 0.36f
        val py = lineA_y + (lineB_y - lineA_y) * 0.45f
        stickFigure(cx = px, hipY = py, h = frameH * 0.40f, color = ink, w = 2.5f, legsTogether = false)
        // 前进箭头
        line(px + 18f, py, px + 70f, py - 6f, ink, 2f)
        arrowHead(px + 18f, py, px + 70f, py - 6f, ink)
        text("单程走", px + 26f, py + 12f, 11f, sub)

        // 4 米标注
        val dimX = frameX + frameW * 0.94f
        line(dimX, lineA_y, dimX, lineB_y, ink, 2f)
        line(dimX - 6f, lineA_y, dimX + 6f, lineA_y, ink, 2f)
        line(dimX - 6f, lineB_y, dimX + 6f, lineB_y, ink, 2f)
        text("4 米", dimX - 30f, (lineA_y + lineB_y) / 2 - 8f, 14f, ink, bold = true)

        text("人不要走出取景框", frameX, frameY + frameH + 12f, 12f, sub)
    }

    fun drawPlaceholder() {
        text("示意图", W * 0.45f, H * 0.45f, 14f, sub)
    }

    private fun arrowHead(x1: Float, y1: Float, x2: Float, y2: Float, color: Color) {
        val ang = Math.atan2((y2 - y1).toDouble(), (x2 - x1).toDouble())
        val len = 10f
        for (d in doubleArrayOf(ang + 2.6, ang - 2.6)) {
            line(x2, y2, x2 + (cos(d) * len).toFloat(), y2 + (sin(d) * len).toFloat(), color, 2f)
        }
    }

    private fun cos(a: Double) = Math.cos(a).toFloat()
    private fun sin(a: Double) = Math.sin(a).toFloat()
}

/** 空状态插画：一张空白的记录纸 + 一个问号。 */
@Composable
fun EmptyHistoryIllustration(modifier: Modifier = Modifier) {
    val measured = rememberTextMeasurer()
    val s = semantic
    val ink = androidx.compose.material3.MaterialTheme.colorScheme.onSurfaceVariant
    Canvas(modifier.fillMaxWidth().aspectRatio(2f)) {
        val w = size.width
        val h = size.height
        val cw = w * 0.24f
        val ch = h * 0.66f
        val l = w / 2 - cw / 2
        val t = h * 0.14f
        drawRoundRect(ink.copy(alpha = 0.10f), Offset(l, t), Size(cw, ch), CornerRadius(16f, 16f))
        drawRoundRect(ink.copy(alpha = 0.45f), Offset(l, t), Size(cw, ch), CornerRadius(16f, 16f), style = Stroke(3f))
        for (i in 0..3) {
            drawRoundRect(
                ink.copy(alpha = 0.30f),
                Offset(l + cw * 0.16f, t + ch * (0.26f + i * 0.15f)),
                Size(cw * 0.68f, 6f), CornerRadius(3f, 3f)
            )
        }
        // 右侧小趋势线
        val p = Path().apply {
            moveTo(w * 0.70f, h * 0.78f)
            lineTo(w * 0.76f, h * 0.62f)
            lineTo(w * 0.82f, h * 0.68f)
            lineTo(w * 0.90f, h * 0.42f)
        }
        drawPath(p, s.good, style = Stroke(4f, cap = StrokeCap.Round))
    }
}

/** 空状态插画：相机 + 「还没有拍」的提示点。 */
@Composable
fun EmptyCaptureIllustration(modifier: Modifier = Modifier) {
    val s = semantic
    val ink = androidx.compose.material3.MaterialTheme.colorScheme.onSurfaceVariant
    Canvas(modifier.fillMaxWidth().aspectRatio(2f)) {
        val w = size.width
        val h = size.height
        val bw = w * 0.30f
        val bh = h * 0.44f
        val l = w / 2 - bw / 2
        val t = h * 0.30f
        drawRoundRect(ink.copy(alpha = 0.10f), Offset(l, t), Size(bw, bh), CornerRadius(14f, 14f))
        drawRoundRect(ink.copy(alpha = 0.45f), Offset(l, t), Size(bw, bh), CornerRadius(14f, 14f), style = Stroke(3f))
        // 镜头
        drawCircle(s.good, bh * 0.30f, Offset(w / 2, t + bh / 2), style = Stroke(4f))
        // 闪光灯小方块
        drawRoundRect(ink.copy(alpha = 0.5f), Offset(l + bw * 0.10f, t - h * 0.06f), Size(bw * 0.18f, h * 0.06f), CornerRadius(3f, 3f))
        // 底部虚线地面
        val path = Path()
        for (x in 0..10) {
            val x0 = w * 0.16f + x * (w * 0.68f / 10f)
            path.moveTo(x0, h * 0.86f)
            path.lineTo(x0 + w * 0.03f, h * 0.86f)
        }
        drawPath(path, ink.copy(alpha = 0.35f), style = Stroke(3f, cap = StrokeCap.Round))
    }
}
