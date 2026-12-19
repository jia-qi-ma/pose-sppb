package com.sppb.assistant.core

import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import com.sppb.assistant.ui.screens.capture.WalkCalibration
import org.junit.Assert.*
import org.junit.Test

class CaptureSessionTest {
    @Test fun cameraVideosAndCameraUseOneIncreasingDetectorClock() {
        val clock = DetectionTimeline()
        assertEquals(0L, clock.next(100500))
        assertEquals(33L, clock.next(100533))
        clock.changeSource()
        assertEquals(34L, clock.next(0))
        assertEquals(30034L, clock.next(30000))
        clock.changeSource()
        assertEquals(30035L, clock.next(0))
        assertEquals(30036L, clock.next(0))
        clock.changeSource()
        assertEquals(30037L, clock.next(105500))
        assertEquals(30067L, clock.next(105530))
    }

    @Test fun frontAndBackMarkersMapToSameSourcePixels() {
        val canvas = Size(1000f, 800f)
        fun marks(x: Float, end: Float) = WalkCalibration()
            .tap(Offset(x, 200f), canvas, 600, 800).tap(Offset(end, 250f), canvas, 600, 800)
        // 600x800 source is centered with 200px padding at each side.
        val back = marks(680f, 260f).toNormX()!!
        val front = marks(320f, 740f).toNormX(mirrorX = true)!!
        assertEquals(0.8f, back.first, 1e-5f)
        assertEquals(0.1f, back.second, 1e-5f)
        assertEquals(back.first, front.first, 1e-5f)
        assertEquals(back.second, front.second, 1e-5f)
        assertNull(marks(980f, 220f).toNormX())
        assertNull(WalkCalibration().toNormX())
    }

    @Test fun markersStayOnImageAfterControlsResizeTheViewport() {
        val initial = Size(1000f, 800f)
        val small = Size(1000f, 400f)
        val marks = WalkCalibration().tap(Offset(680f, 200f), initial, 600, 800)
            .tap(Offset(380f, 125f), small, 600, 800)
        val projected = marks.project(small, 600, 800)
        assertEquals(590f, projected.first().x, 0.01f)
        assertEquals(100f, projected.first().y, 0.01f)
        assertEquals(0.1f, marks.toNormX()!!.second, 1e-5f)
        assertEquals(marks, marks.tap(Offset(40f, 50f), small, 600, 800))
        assertEquals(marks, marks.tap(Offset(500f, 5f), initial, 1600, 900))
    }
}
