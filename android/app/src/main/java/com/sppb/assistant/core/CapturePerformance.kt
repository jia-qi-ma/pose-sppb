package com.sppb.assistant.core

import kotlin.math.max
import kotlin.math.roundToInt

/** Analysis-thread only. The preview can slow down, but every delivered recording
 * frame and every decoded video frame still reaches the detector with its own timestamp. */
internal class CapturePerformance(val constrained: Boolean) {
    private var costMs = 0.0
    private var lastPreview: Long? = null
    private var lastOverlay: Long? = null

    val maxVideoEdge = if (constrained) 1280 else 1920
    val writeCsv get() = !constrained
    val previewIntervalMs: Long
        get() = max(if (constrained) 95L else 62L, (costMs * 1.2).toLong()).coerceAtMost(200L)

    fun reset() {
        lastPreview = null
        lastOverlay = null
        costMs = 0.0
    }

    fun observe(elapsedMs: Long) {
        val cost = elapsedMs.coerceIn(1, 500).toDouble()
        costMs = if (costMs == 0.0) cost else costMs * .8 + cost * .2
    }

    fun acceptCamera(timestampMs: Long, recording: Boolean): Boolean {
        val last = lastPreview
        if (!recording && last != null && timestampMs > last && timestampMs - last < previewIntervalMs) return false
        lastPreview = timestampMs
        return true
    }

    fun drawOverlay(nowMs: Long): Boolean {
        val last = lastOverlay
        if (last != null && nowMs >= last && nowMs - last < (if (constrained) 100L else 50L)) return false
        lastOverlay = nowMs
        return true
    }

    companion object {
        fun limited(lowRam: Boolean, heapMiB: Int, cores: Int) =
            lowRam || heapMiB in 1..192 || cores in 1..4

        fun fit(width: Int, height: Int, maxEdge: Int): Pair<Int, Int> {
            require(width > 0 && height > 0 && maxEdge > 0)
            val scale = minOf(1.0, maxEdge.toDouble() / max(width, height))
            return (width * scale).roundToInt().coerceAtLeast(1) to
                (height * scale).roundToInt().coerceAtLeast(1)
        }
    }
}
