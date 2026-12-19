package com.sppb.assistant.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** 数据契约自测：字段名 / 精度 / 未检出帧语义，必须与 PC 版 CSV 一致。 */
class KeypointContractTest {

    private fun sampleFrame(detected: Boolean): PoseFrame {
        val pts = (0 until LandmarkIndex.NUM_LANDMARKS).map {
            Landmark(x = it / 100f, y = it / 50f, visibility = 0.75f)
        }
        return PoseFrame(
            frame = 7,
            t = 1.2345,
            width = 1280,
            height = 720,
            points = if (detected) pts else null,
        )
    }

    @Test
    fun json_line_has_contract_fields() {
        val line = KeypointJson.toJsonLine(sampleFrame(true))
        assertTrue(line.contains("\"frame\":7"))
        assertTrue(line.contains("\"t\":1.235"))            // t 保留 3 位
        assertTrue(line.contains("\"p0_v\":0.75"))
        // 数值字段用 JSON 解析后比对（org.json 会把 0.0 写成 0，不做字符串匹配）
        val o = org.json.JSONObject(line)
        assertEquals(0.0, o.getDouble("p0_x"), 1e-9)
        assertEquals(0.64, o.getDouble("p32_y"), 1e-9)
        assertEquals(0.75, o.getDouble("p0_v"), 1e-9)
        var pointFields = 0
        for (k in o.keys()) if (k.startsWith("p")) pointFields++
        assertEquals(33 * 3, pointFields)                 // 每点 x/y/v 三列
        // z 不允许出现在契约里
        assertTrue(!line.contains("_z"))
    }

    @Test
    fun undetected_frame_has_no_points() {
        val line = KeypointJson.toJsonLine(sampleFrame(false))
        assertTrue(line.contains("\"detected\":false"))
        assertTrue(!line.contains("p0_x"))
        val back = KeypointJson.fromJsonLine(line)
        assertTrue(back != null && !back.detected)
    }

    @Test
    fun round_trip_preserves_values() {
        val f = sampleFrame(true)
        val back = KeypointJson.fromJsonLine(KeypointJson.toJsonLine(f))!!
        assertEquals(f.frame, back.frame)
        assertEquals(33, back.points!!.size)
        assertEquals(f.points!![23].x, back.points!![23].x, 1e-5f)
        assertEquals(f.points!![23].visibility, back.points!![23].visibility, 1e-3f)
    }

    @Test
    fun csv_header_matches_pc_contract() {
        val h = KeypointCsv.header().split(",")
        assertEquals("frame", h[0])
        assertEquals("t", h[1])
        assertEquals("p0_x", h[2])
        assertEquals("p0_y", h[3])
        assertEquals("p0_v", h[4])
        assertEquals("p32_v", h[2 + 33 * 3 - 1])
        // 6 个角度列在最后
        assertEquals("elbow_l", h[h.size - 6])
        assertEquals("hip_r", h[h.size - 1])
    }

    @Test
    fun csv_row_empty_when_not_detected() {
        val row = KeypointCsv.row(sampleFrame(false)).split(",")
        // frame + t + 99 个关键点列 + 6 个角度列
        assertEquals(2 + 99 + 6, row.size)
        assertEquals("", row[2])
        assertEquals("", row.last())
    }

    @Test
    fun angle3_matches_python_formula() {
        // 直角：应为 90 度
        val a = KeypointCsv.angle3(0f, 0f, 1f, 0f, 1f, 1f)
        assertEquals(90.0, a, 1e-6)
        // 退化：三点重合 -> NaN
        assertTrue(KeypointCsv.angle3(1f, 1f, 1f, 1f, 1f, 1f).isNaN())
    }

    @Test
    fun hip_mid_y_respects_valid_range() {
        val pts = (0 until LandmarkIndex.NUM_LANDMARKS).map { Landmark(0.5f, 0.5f, 1f) }.toMutableList()
        pts[LandmarkIndex.L_HIP] = Landmark(0.5f, 0.4f, 1f)
        pts[LandmarkIndex.R_HIP] = Landmark(0.5f, 0.6f, 1f)
        assertEquals(0.5, PoseFrame(0, 0.0, 1, 1, pts).hipMidY!!, 1e-6)
        // y 冲到 1.2（画面外）-> 无效
        pts[LandmarkIndex.L_HIP] = Landmark(0.5f, 1.2f, 1f)
        assertNull(PoseFrame(0, 0.0, 1, 1, pts).hipMidY)
    }

    @Test
    fun coordinates_may_exceed_one() {
        val pts = (0 until LandmarkIndex.NUM_LANDMARKS).map { Landmark(1.2f, 1.05f, 0.1f) }
        val f = PoseFrame(0, 0.0, 1280, 720, pts)
        // 契约：允许越界，序列化不得裁剪
        val line = KeypointJson.toJsonLine(f)
        assertTrue(line.contains("\"p0_x\":1.2"))
        assertTrue(line.contains("\"p0_y\":1.05"))
    }
}
