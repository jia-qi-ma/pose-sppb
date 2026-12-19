package com.sppb.assistant.ui.screens.capture

import com.sppb.assistant.core.KeypointJson
import com.sppb.assistant.core.Landmark
import com.sppb.assistant.core.LandmarkIndex
import java.io.File
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Test

class CapturePreparationTest {
    private fun pose(x: Float = .5f, y: Float = .50f, head: Float = .12f, foot: Float = .87f,
                     spread: Float = .08f): List<Landmark> {
        val pts = MutableList(LandmarkIndex.NUM_LANDMARKS) { Landmark(x, .3f) }
        pts[LandmarkIndex.NOSE] = Landmark(x, head)
        pts[LandmarkIndex.L_HIP] = Landmark(x - spread / 2, y)
        pts[LandmarkIndex.R_HIP] = Landmark(x + spread / 2, y)
        pts[LandmarkIndex.L_SHOULDER] = Landmark(x - spread / 2, .32f)
        pts[LandmarkIndex.R_SHOULDER] = Landmark(x + spread / 2, .32f)
        for (i in LandmarkIndex.FOOT_ALL) pts[i] = Landmark(x, foot)
        return pts
    }

    private fun CapturePreparation.feed(at: Long, pts: List<Landmark>? = pose()) =
        advance(pts, 720, 960, at)

    @Test fun canArmWhileOutOfViewAndStartOnlyOnFinalValidFrame() {
        var s = CapturePreparation("sts")
        assertTrue(s.validSetup(0))
        for (t in 0L..5100L step 100L) {
            s = s.feed(t, null)
            assertNull(s.seconds)
        }
        for (t in 0L..4000L step 100L) {
            s = s.feed(5200 + t)
            assertEquals("elapsed=$t", if (t < 1000) null else 4 - (t / 1000).toInt(), s.seconds)
        }
    }

    @Test fun missingPersonOrCroppedBodyOnLastFrameRequiresANewFullCountdown() {
        for (bad in listOf(null, pose(head = .02f), pose(foot = .99f), emptyList())) {
            var s = CapturePreparation("sts")
            for (t in 0L..3900L step 100L) s = s.feed(t)
            assertEquals(1, s.seconds)
            s = s.feed(4000, bad)
            assertNull(s.seconds)
            for (t in 4100L..8000L step 100L) {
                s = s.feed(t)
                assertNotEquals(0, s.seconds)
            }
            assertEquals(0, s.feed(8100).seconds)
        }
    }

    @Test fun gapsAndOutOfOrderFramesDoNotStartFromStalePose() {
        var s = CapturePreparation("sts")
        for (t in 1000L..4300L step 100L) s = s.feed(t)
        assertEquals(1, s.seconds)
        assertNull(s.feed(4300).seconds)
        assertNull(s.feed(4000).seconds)
        assertNull(s.feed(5100).seconds)
        assertNull(s.feed(24000).seconds)
    }

    @Test fun walkingTowardsChairAndSittingDownDoNotCountAsTheReadyPose() {
        var s = CapturePreparation("sts")
        for (i in 0..50) {
            s = s.feed(i * 100L, pose(x = .2f + i * .012f))
            assertNull(s.seconds)
        }
        for (t in 5100L..7200L step 100L) s = s.feed(t, pose(.80f))
        assertEquals(2, s.seconds)
        assertNull(s.feed(7300, pose(.80f, .65f)).seconds)
    }

    @Test fun balanceChecksExistingAngleRuleAndDoesNotBlockOnAdviceAlone() {
        val frontal = pose(spread = .29f)
        val ready = pose()
        assertTrue(LiveGuide.evaluate(frontal, 720, 960, "balance").hasBlocker)
        assertEquals(LiveGuide.Level.TIP, LiveGuide.evaluate(ready, 720, 960, "balance").top.level)
        var s = CapturePreparation("balance")
        for (t in 0L..4500L step 100L) s = s.feed(t, frontal)
        assertNull(s.seconds)
        for (t in 4600L..8600L step 100L) s = s.feed(t, ready)
        assertEquals(0, s.seconds)
    }

    @Test fun walkNeedsValidLinesAndWaitsForPersonToReachStartSide() {
        val walk = CapturePreparation("walk", .83f to .13f, 4.0)
        assertTrue(walk.validSetup(720))
        for (bad in listOf(walk.copy(lines = null), walk.copy(lines = .1f to .8f),
            walk.copy(lines = .801f to .8f), walk.copy(distance = null), walk.copy(distance = 0.0))) {
            assertFalse(bad.validSetup(720))
            assertNull(bad.feed(100, pose(.85f)).seconds)
        }
        assertTrue(walk.feed(100, pose(.81f)).waitingForStartLine)
        var s = walk
        for (t in 0L..5000L step 100L) s = s.feed(t)
        assertTrue(s.waitingForStartLine)
        assertNull(s.seconds)
        for (t in 5100L..9100L step 100L) s = s.feed(t, pose(.84f))
        assertEquals(0, s.seconds)
        assertEquals(walk.lines, s.lines)
        assertEquals(walk.distance, s.distance)
    }

    @Test fun countdownHandlesNaturalMovementFromARealBalanceClip() {
        val file = File("../../_diag/device_capture_check/balance.jsonl")
        assumeTrue(file.exists())
        var state = CapturePreparation("balance")
        var firstReady: Double? = null
        file.forEachLine { line ->
            val f = KeypointJson.fromJsonLine(line) ?: return@forEachLine
            if (firstReady == null) {
                state = state.advance(f.points, f.width, f.height, (f.t * 1000).toLong())
                if (state.seconds == 0) firstReady = f.t
            }
        }
        assertTrue("should finish countdown during the first stance: $firstReady", firstReady?.let { it in 7.0..14.0 } == true)
    }

    @Test fun actualAndroidLandmarksCanPassAllThreeReadinessChecks() {
        // 私有样例只在本机存在。重放每一项中实际可用的姿势，模拟站稳等待。
        val dir = File("../../_diag/device_capture_check")
        val items = listOf("sts", "balance", "walk")
        assumeTrue(items.all { File(dir, "$it.jsonl").exists() })
        for (item in items) {
            val setup = if (item == "walk") CapturePreparation(item, .75f to .13f, 4.0)
                else CapturePreparation(item)
            val frame = File(dir, "$item.jsonl").useLines { lines ->
                lines.mapNotNull { KeypointJson.fromJsonLine(it) }.first { f ->
                    val next = setup.advance(f.points, f.width, f.height, 0)
                    next.advance(f.points, f.width, f.height, 500).advance(f.points, f.width, f.height, 1000).seconds == 3
                }
            }
            var s = setup
            for (t in 0L..4000L step 100L) s = s.advance(frame.points, frame.width, frame.height, t)
            assertEquals(item, 0, s.seconds)
        }
    }
}
