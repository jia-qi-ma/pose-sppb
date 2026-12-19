package com.sppb.assistant.core

/** 检测器要求毫秒严格递增。切换来源时只平移检测时间，落盘仍用画面自身的时间戳。 */
internal class DetectionTimeline {
    private var lastMs = -1L
    private var offset: Long? = null

    fun changeSource() { offset = null }

    fun next(sourceMs: Long): Long {
        val base = offset ?: (lastMs + 1 - sourceMs).also { offset = it }
        lastMs = maxOf(lastMs + 1, sourceMs + base)
        return lastMs
    }
}
