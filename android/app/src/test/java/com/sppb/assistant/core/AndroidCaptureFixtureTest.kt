package com.sppb.assistant.core

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assume.assumeTrue
import org.junit.Test
import java.io.File

/** 可选本机集成测试。用正式序列化器写出三份 JSONL，供 Python 测试和设备自检使用。 */
class AndroidCaptureFixtureTest {
    @Test
    fun writeCameraContractFromLocalReference() {
        val reference = File("../../_diag/jsonl")
        val cases = mapOf("sts" to 775, "balance" to 1110, "walk" to 433)
        assumeTrue("本机没有对照素材", cases.keys.all { File(reference, "$it.jsonl").isFile })
        val output = File("build/verification/captures").apply { mkdirs() }
        for ((item, expected) in cases) {
            var count = 0
            File(output, "$item.jsonl").bufferedWriter().use { writer ->
                writer.appendLine(KeypointJson.header("video", "pose_landmarker_lite.task", "CPU", 30.0))
                File(reference, "$item.jsonl").forEachLine { line ->
                    val row = JSONObject(line)
                    val points = row.optJSONArray("points")?.let { pts ->
                        List(pts.length()) { i ->
                            val p = pts.getJSONObject(i)
                            Landmark(p.getDouble("x").toFloat(), p.getDouble("y").toFloat(), p.getDouble("v").toFloat())
                        }
                    }
                    val frame = PoseFrame(row.getInt("frame"), row.getDouble("t"),
                        row.getInt("width"), row.getInt("height"), points)
                    writer.appendLine(KeypointJson.toJsonLine(frame))
                    count++
                }
            }
            assertEquals(expected, count)
        }
    }
}
