package com.sppb.assistant.core

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Matrix
import android.os.Build
import android.util.Log
import androidx.camera.core.ImageProxy
import java.io.BufferedWriter
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * 采集结果落盘：只写逐帧关键点 JSONL（资源充足时另存同列 CSV），**不存整段视频**，
 * 避免内存与存储被视频占满（任务要求）。
 *
 * 目录：app 私有目录 filesDir/captures/（Android 10+ 分区存储下无需任何权限）。
 * 文件名：keypoints_<yyyyMMdd_HHmmss_SSS>.jsonl / .csv
 */
class CaptureStore(context: Context) : AutoCloseable {

    private val dir = File(context.filesDir, "captures").apply { mkdirs() }
    private var writer: BufferedWriter? = null
    private var csvWriter: BufferedWriter? = null

    var jsonlFile: File? = null
        private set
    var csvFile: File? = null
        private set

    var frameCount = 0
        private set
    var detectedCount = 0
        private set
    private var firstFrameSec = 0.0
    var durationSec = 0.0
        private set

    fun start(source: String, model: String, delegate: String, fpsHint: Double, writeCsv: Boolean = true): File {
        close()
        val stamp = SimpleDateFormat("yyyyMMdd_HHmmss_SSS", Locale.US).format(Date())
        val jsonl = File(dir, "keypoints_$stamp.jsonl")
        val csv = if (writeCsv) File(dir, "keypoints_$stamp.csv") else null
        writer = jsonl.bufferedWriter(Charsets.UTF_8).apply {
            write(KeypointJson.header(source, model, delegate, fpsHint))
            newLine()
        }
        csvWriter = csv?.bufferedWriter(Charsets.UTF_8)?.apply {
            write(KeypointCsv.header())
            newLine()
        }
        jsonlFile = jsonl
        csvFile = csv
        frameCount = 0
        detectedCount = 0
        durationSec = 0.0
        return jsonl
    }

    val recording: Boolean get() = writer != null

    fun append(frame: PoseFrame) {
        val w = writer ?: return
        w.write(KeypointJson.toJsonLine(frame)); w.newLine()
        csvWriter?.let { it.write(KeypointCsv.row(frame)); it.newLine() }
        if (frameCount == 0) firstFrameSec = frame.t
        durationSec = (frame.t - firstFrameSec).coerceAtLeast(0.0)
        frameCount++
        if (frame.detected) detectedCount++
        // 每 30 帧落一次盘，停止时再 flush；既不丢数据也不会每帧 syscall
        if (frameCount % 30 == 0) { w.flush(); csvWriter?.flush() }
    }

    fun stop(
        walkPointA: Float? = null,
        walkPointB: Float? = null,
        walkDistM: Double? = null,
    ): Summary {
        val json = writer
        val csv = csvWriter
        writer = null
        csvWriter = null
        try { json?.close() } finally { csv?.close() }
        return Summary(
            jsonlPath = jsonlFile?.absolutePath,
            csvPath = csvFile?.absolutePath,
            frames = frameCount,
            detected = detectedCount,
            durationSec = durationSec,
            walkPointA = walkPointA,
            walkPointB = walkPointB,
            walkDistM = walkDistM,
        )
    }

    override fun close() { stop() }

    data class Summary(
        val jsonlPath: String?,
        val csvPath: String?,
        val frames: Int,
        val detected: Int,
        val durationSec: Double,
        /** 步速项专用：用户点出的起点线归一化 x（0..1），未标为 null。 */
        val walkPointA: Float? = null,
        /** 步速项专用：终点线归一化 x（0..1）。 */
        val walkPointB: Float? = null,
        /** 步速项专用：两条线的真实距离（米）。 */
        val walkDistM: Double? = null,
    ) {
        val detectRate: Double get() = if (frames > 0) detected.toDouble() / frames else 0.0
    }

    companion object {
        private const val TAG = "CaptureStore"
        fun listCaptures(context: Context): List<File> =
            File(context.filesDir, "captures").listFiles()?.filter { it.name.endsWith(".jsonl") }
                ?.sortedByDescending { it.lastModified() } ?: emptyList()
    }
}

/** ImageProxy → 已转正的 Bitmap（对应 PC 版「先按 rotationDegrees 转正再送检测」，R7）。 */
fun ImageProxy.toUprightBitmap(): Bitmap {
    val bmp = toBitmap()
    val deg = imageInfo.rotationDegrees
    if (deg == 0) return bmp
    val m = Matrix().apply { postRotate(deg.toFloat()) }
    val upright = Bitmap.createBitmap(bmp, 0, 0, bmp.width, bmp.height, m, true)
    if (upright !== bmp) bmp.recycle()
    return upright
}

/** Bitmap 旋转（视频路径用）。 */
fun Bitmap.rotated(degrees: Int): Bitmap {
    if (degrees == 0) return this
    val m = Matrix().apply { postRotate(degrees.toFloat()) }
    val upright = Bitmap.createBitmap(this, 0, 0, width, height, m, true)
    if (upright !== this) recycle()
    return upright
}

/** 调试打印用：设备信息（首次构建/运行排查 R1 双 .so 问题）。 */
fun logDeviceInfo() {
    Log.i(
        "DeviceInfo",
        "sdk=${Build.VERSION.SDK_INT} abi=${Build.SUPPORTED_ABIS.joinToString()} model=${Build.MODEL}"
    )
}
