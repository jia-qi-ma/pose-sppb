package com.sppb.assistant.ui

import androidx.compose.foundation.Canvas
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.unit.dp
import com.sppb.assistant.core.Landmark
import com.sppb.assistant.core.LandmarkIndex

/**
 * 骨架叠加层。画法照抄 live_pose.py:35-44：
 *   - 连线两端 visibility < 0.5 不画；
 *   - 点 visibility >= 0.5 绿，否则红。
 *
 * 后置摄像头与视频导入不做镜像（mirrorX = false），与落盘 CSV / JSONL 口径一致；
 * 前置摄像头实时预览时 PreviewView 默认水平镜像，传入 mirrorX = true 让骨架与画面对齐
 * （落盘坐标仍然保持原始非镜像，不改变算法输入）。
 */
@Composable
fun PoseOverlay(
    points: List<Landmark>?,
    srcWidth: Int,
    srcHeight: Int,
    modifier: Modifier = Modifier,
    mirrorX: Boolean = false,
) {
    val stroke = remember { Stroke(width = 3f) }
    Canvas(modifier) {
        val pts = points ?: return@Canvas
        if (srcWidth <= 0 || srcHeight <= 0) return@Canvas

        // 画面按 FIT_CENTER 铺进画布：先算缩放与留白
        val scale = minOf(size.width / srcWidth, size.height / srcHeight)
        val offX = (size.width - srcWidth * scale) / 2f
        val offY = (size.height - srcHeight * scale) / 2f

        fun pos(i: Int): Offset {
            val p = pts[i]
            val x = if (mirrorX) 1f - p.x else p.x
            return Offset(offX + x * srcWidth * scale, offY + p.y * srcHeight * scale)
        }

        for (c in LandmarkIndex.CONNECTIONS) {
            val a = c[0]
            val b = c[1]
            if (pts[a].visibility < LandmarkIndex.VIS_DRAW_TH ||
                pts[b].visibility < LandmarkIndex.VIS_DRAW_TH
            ) continue
            drawLine(Color(0xFF00E676), pos(a), pos(b), strokeWidth = stroke.width)
        }
        for (i in pts.indices) {
            val ok = pts[i].visibility >= LandmarkIndex.VIS_DRAW_TH
            drawCircle(
                color = if (ok) Color(0xFF00E676) else Color(0xFFFF1744),
                radius = 4.dp.toPx(),
                center = pos(i),
            )
        }
    }
}
