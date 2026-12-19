package com.sppb.assistant.ui.screens.capture

import com.sppb.assistant.core.Landmark
import com.sppb.assistant.core.LandmarkIndex
import com.sppb.assistant.data.ITEM_WALK
import kotlin.math.abs

/**
 * 点击开始后，按相机逐帧检查就位情况。只用传感器时间推进，不能靠定时器在无画面时开拍。
 * 相机未镜像的原始坐标和线距随本次准备一起固定。准备帧永远不交给评分。
 */
data class CapturePreparation(
    val item: String,
    val lines: Pair<Float, Float>? = null,
    val distance: Double? = null,
    private val sinceMs: Long? = null,
    private val lastMs: Long? = null,
    private val hipX: Float = 0f,
    private val hipY: Float = 0f,
    private val headToHip: Float = 0f,
    val waitingForStartLine: Boolean = false,
) {
    // null 表示等候就位，3、2、1 为提示，0 只在通过最后一帧复核时产生。
    val seconds: Int?
        get() {
            val elapsed = (lastMs ?: return null) - (sinceMs ?: return null) - SETTLE_MS
            return if (elapsed < 0) null else (COUNTDOWN_SECONDS - elapsed / 1000L).toInt().coerceAtLeast(0)
        }

    fun advance(points: List<Landmark>?, width: Int, height: Int, timestampMs: Long): CapturePreparation {
        fun waiting(forLine: Boolean = false) = copy(sinceMs = null, lastMs = null, waitingForStartLine = forLine)
        if (points == null || LiveGuide.evaluate(points, width, height, item, validSetup(width)).hasBlocker) {
            return waiting()
        }
        val left = points[LandmarkIndex.L_HIP]
        val right = points[LandmarkIndex.R_HIP]
        val x = (left.x + right.x) / 2f
        val y = (left.y + right.y) / 2f
        if (x !in 0f..1f || y !in 0f..1f) return waiting()
        // 手动标定的步速要求拍到实际过线。不要让倒数在起点线内就触发。
        if (item == ITEM_WALK && x < checkNotNull(lines).first) return waiting(true)
        val nose = points[LandmarkIndex.NOSE]
        val size = if (nose.visibility >= .5f) y - nose.y else headToHip
        // 用就位首帧作参照，避免慢慢走向椅子时每帧位移很小、累计位移很大。
        val moved = abs(x - hipX) > 0.05f || abs(y - hipY) > 0.05f || abs(size - headToHip) > 0.06f
        if (sinceMs == null || lastMs == null || timestampMs - lastMs !in 1L..MAX_GAP_MS || moved) {
            return copy(sinceMs = timestampMs, lastMs = timestampMs, hipX = x, hipY = y,
                headToHip = size, waitingForStartLine = false)
        }
        return copy(lastMs = timestampMs)
    }

    fun validSetup(width: Int): Boolean = item != ITEM_WALK ||
        (lines != null && lines.first in 0f..1f && lines.second in 0f..1f &&
            (lines.first - lines.second) * width >= 8f && distance != null && distance in 0.5..20.0)

    companion object {
        const val COUNTDOWN_SECONDS = 3
        private const val SETTLE_MS = 1000L
        private const val MAX_GAP_MS = 750L
    }
}
