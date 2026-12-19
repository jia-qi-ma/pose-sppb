package com.sppb.assistant.core

import org.junit.Assert.*
import org.junit.Test

class CapturePerformanceTest {
    @Test fun constrainedProfilesUseLessMemoryAndStorage() {
        assertTrue(CapturePerformance.limited(true, 512, 8))
        assertTrue(CapturePerformance.limited(false, 128, 8))
        assertTrue(CapturePerformance.limited(false, 256, 4))
        assertFalse(CapturePerformance.limited(false, 256, 8))
        assertFalse(CapturePerformance(true).writeCsv)
        assertTrue(CapturePerformance(false).writeCsv)
        assertEquals(1280, CapturePerformance(true).maxVideoEdge)
    }

    @Test fun previewAdaptsButRecordingAlwaysReceivesDeliveredFrames() {
        val perf = CapturePerformance(true)
        assertTrue(perf.acceptCamera(0, false))
        assertFalse(perf.acceptCamera(33, false))
        assertTrue(perf.acceptCamera(100, false))
        repeat(30) { perf.observe(170) }
        assertEquals(200L, perf.previewIntervalMs)
        assertFalse(perf.acceptCamera(260, false))
        assertTrue(perf.acceptCamera(266, true))
        assertTrue(perf.acceptCamera(267, true))
        assertTrue(perf.acceptCamera(12, false))
        repeat(30) { perf.observe(10) }
        assertEquals(95L, perf.previewIntervalMs)
        perf.reset()
        assertTrue(perf.acceptCamera(13, false))
    }

    @Test fun throttlingOverlayNeverAffectsTimingOrFrameSelection() {
        val perf = CapturePerformance(true)
        assertTrue(perf.drawOverlay(10))
        assertFalse(perf.drawOverlay(42))
        assertTrue(perf.acceptCamera(42, true))
        assertTrue(perf.drawOverlay(110))
        perf.reset()
        assertTrue(perf.drawOverlay(110))
    }

    @Test fun decodeSizePreservesOrientationAndNeverUpscales() {
        assertEquals(1280 to 720, CapturePerformance.fit(3840, 2160, 1280))
        assertEquals(720 to 1280, CapturePerformance.fit(1080, 1920, 1280))
        assertEquals(480 to 640, CapturePerformance.fit(480, 640, 1280))
        assertEquals(1920 to 1080, CapturePerformance.fit(1920, 1080, 1920))
        assertEquals(1280 to 719, CapturePerformance.fit(1921, 1079, 1280))
    }
}
