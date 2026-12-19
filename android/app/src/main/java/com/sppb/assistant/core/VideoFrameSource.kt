package com.sppb.assistant.core

import android.content.Context
import android.graphics.Bitmap
import android.media.MediaCodec
import android.media.MediaExtractor
import android.media.MediaFormat
import android.media.MediaMetadataRetriever
import android.net.Uri
import android.os.SystemClock
import android.util.Log
import java.util.concurrent.CancellationException
import java.nio.ByteBuffer

/**
 * 相册 mp4 → 逐帧 Bitmap。
 *
 * ## 为什么不用 Surface / ImageReader（2026-12-04 实机踩坑记录）
 *
 * 原始实现把 MediaCodec 的输出接到
 * `ImageReader.newInstance(w, h, PixelFormat.RGBA_8888, 4)` 的 Surface 上，
 * 再在 ImageReader 里取帧。**这条路在本项目所有视频上 100% 失败**：
 *
 * ```
 * E ImageReader_JNI: Producer output buffer format: 0x4, ImageReader configured format: 0x1
 * E VideoFrameSource: java.lang.UnsupportedOperationException: The producer output buffer format
 *    0x4 doesn't match the ImageReader's configured buffer format 0x1.
 * ```
 *
 * `0x4` = `ImageFormat.YUV_420_888`，`0x1` = `PixelFormat.RGBA_8888`。视频解码器只往
 * Surface 输出 YUV，不会输出 RGBA，所以 ImageReader 永远拿不到匹配的 buffer。
 *（Android 上只有相机 ImageReader 常配 RGBA_8888，解码器不行。）
 *
 * 第二条独立证据：本项目 samples 目录下所有 _pose.mp4 全是 **mpeg4 Simple Profile**，走
 * `OMX.google.mpeg4.decoder` 软解；换成 h264 视频在 MuMu 上同样报这个错 —— 与编码无关，
 * 是 Surface 输出格式本身的问题。
 *
 * ## 现在的做法
 *
 * `MediaCodec.configure(format, null, null, 0)` **不传 Surface**，让解码器把帧输出到
 * ByteBuffer（COLOR_FormatYUV420Flexible），再按 planes 的 rowStride/pixelStride 手动做
 * YUV→RGB。完全不依赖 Surface，模拟器与真机都能用。
 *
 * 时间戳仍用 `BufferInfo.presentationTimeUs`（解码器真实输出时间戳），
 * 不会像 MediaMetadataRetriever 那样"按时间戳猜最近的一帧"，VFR 视频也不会错位
 * （docs/ANDROID-PORT.md R4）。
 *
 * 备选：MediaMetadataRetriever 抽帧（设备上 MediaCodec 初始化失败时兜底）。
 */
class VideoFrameSource private constructor(
    private val context: Context,
    private val uri: Uri,
    private val maxFrames: Int,
    private val maxEdge: Int,
    private val onFrame: (Frame) -> Unit,
) {

    /** 一帧：已按视频 rotation 转正的 Bitmap + 该帧真实时间戳（微秒）。 */
    data class Frame(val index: Int, val timestampUs: Long, val bitmap: Bitmap)

    data class Meta(
        val width: Int,
        val height: Int,
        val rotationDegrees: Int,
        val durationUs: Long,
        val fpsHint: Double,
    )

    private var meta: Meta? = null

    private val frameCount = java.util.concurrent.atomic.AtomicInteger(0)

    /** 读元信息（不解码）。 */
    fun readMeta(): Meta? {
        val retriever = MediaMetadataRetriever()
        return try {
            retriever.setDataSource(context, uri)
            val w = retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_VIDEO_WIDTH)?.toIntOrNull() ?: 0
            val h = retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_VIDEO_HEIGHT)?.toIntOrNull() ?: 0
            val rot = retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_VIDEO_ROTATION)?.toIntOrNull() ?: 0
            val dur = retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION)?.toLongOrNull() ?: 0L
            val fps = retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_CAPTURE_FRAMERATE)
                ?.toDoubleOrNull()
            // 手机拍的视频不一定写 CAPTURE_FRAMERATE；取不到就记 0，由下层决定步长。
            // 这里不能默认 30，否则 getFrameAtTime 的步长会与实际帧率不符。
            val fpsHint = fps ?: 0.0
            Meta(w, h, rot, dur * 1000L, fpsHint).also { meta = it }
        } catch (e: Exception) {
            Log.e(TAG, "读元信息失败：${e.message}")
            null
        } finally {
            runCatching { retriever.release() }
        }
    }

    /**
     * 逐帧解码并回调。调用方必须在专用分析线程执行；`onFrame` 里做检测是阻塞的，
     * 所以调用方自己控制节奏（这里不做丢帧）。
     * @return 实际送出的帧数
     */
    fun decode(): Int {
        if (!decodeWithMediaCodec()) {
            // 已写入部分帧时不能从头重放第二条时间轴。
            check(frameCount.get() == 0) { "视频解码中断，请重新导入。" }
            Log.w(TAG, "MediaCodec 未产出画面，改用系统抽帧")
            decodeWithRetriever()
        }
        return frameCount.get()
    }

    /**
     * 主路径：MediaCodec 解码到 ByteBuffer（YUV420Flexible）→ YUV→RGB → Bitmap。
     * @return 是否至少产出了一帧
     */
    private fun decodeWithMediaCodec(): Boolean {
        val extractor = MediaExtractor()
        var codec: MediaCodec? = null
        try {
            extractor.setDataSource(context, uri, null)
            var trackIndex = -1
            var format: MediaFormat? = null
            for (i in 0 until extractor.trackCount) {
                val f = extractor.getTrackFormat(i)
                val mime = f.getString(MediaFormat.KEY_MIME) ?: continue
                if (mime.startsWith("video/")) {
                    trackIndex = i
                    format = f
                    break
                }
            }
            if (trackIndex < 0 || format == null) {
                Log.e(TAG, "视频轨不存在")
                return false
            }
            extractor.selectTrack(trackIndex)

            val mime = format.getString(MediaFormat.KEY_MIME) ?: return false
            val srcW = format.getInteger(MediaFormat.KEY_WIDTH)
            val srcH = format.getInteger(MediaFormat.KEY_HEIGHT)
            val rotation = if (format.containsKey(MediaFormat.KEY_ROTATION)) {
                format.getInteger(MediaFormat.KEY_ROTATION)
            } else {
                meta?.rotationDegrees ?: 0
            }

            codec = MediaCodec.createDecoderByType(mime)
            // 关键：第二个参数传 null，不要传 Surface —— 见类注释
            codec.configure(format, null, null, 0)
            codec.start()

            val info = MediaCodec.BufferInfo()
            var inputDone = false
            var outputDone = false
            var lastTimestampUs = -1L
            var outW = srcW
            var outH = srcH
            var cropRect: android.graphics.Rect? = null
            var deadline = SystemClock.elapsedRealtime() + DECODE_TIMEOUT_MS
            var spinGuard = 0

            while (!outputDone) {
                if (SystemClock.elapsedRealtime() > deadline) {
                    Log.w(TAG, "解码超时（${DECODE_TIMEOUT_MS}ms），已出 ${frameCount.get()} 帧")
                    return false
                }

                // --- 喂输入 ---
                if (!inputDone) {
                    val inIdx = codec.dequeueInputBuffer(INPUT_TIMEOUT_US)
                    if (inIdx >= 0) {
                        val buf = codec.getInputBuffer(inIdx)
                        val size = if (buf != null) extractor.readSampleData(buf, 0) else -1
                        if (size < 0) {
                            codec.queueInputBuffer(inIdx, 0, 0, 0, MediaCodec.BUFFER_FLAG_END_OF_STREAM)
                            inputDone = true
                        } else {
                            codec.queueInputBuffer(inIdx, 0, size, extractor.sampleTime, 0)
                            extractor.advance()
                        }
                    }
                }

                // --- 取输出 ---
                val outIdx = codec.dequeueOutputBuffer(info, OUTPUT_TIMEOUT_US)
                when {
                    outIdx == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED -> {
                        val of = codec.outputFormat
                        outW = if (of.containsKey(MediaFormat.KEY_WIDTH)) of.getInteger(MediaFormat.KEY_WIDTH) else srcW
                        outH = if (of.containsKey(MediaFormat.KEY_HEIGHT)) of.getInteger(MediaFormat.KEY_HEIGHT) else srcH
                        // MediaFormat.getRect 是 @RequiresApi(29)，minSdk 26 不能用；
                        // 使用解码器返回的 crop-* 键值自行拼 Rect。
                        cropRect = readCropRect(of)
                        val cf = if (of.containsKey(MediaFormat.KEY_COLOR_FORMAT)) {
                            of.getInteger(MediaFormat.KEY_COLOR_FORMAT)
                        } else {
                            -1
                        }
                        Log.i(
                            TAG,
                            "解码输出格式 ${outW}x$outH colorFormat=$cf" +
                                (if (cropRect != null) " crop=$cropRect" else ""),
                        )
                    }
                    outIdx >= 0 -> {
                        spinGuard = 0
                        val eos = (info.flags and MediaCodec.BUFFER_FLAG_END_OF_STREAM) != 0
                        var produced: Bitmap? = null
                        if (info.size > 0) {
                            try {
                                val image = runCatching { codec.getOutputImage(outIdx) }.getOrNull()
                                produced = image?.use { yuvImageToBitmap(it) }
                                    ?: codec.getOutputBuffer(outIdx)?.let {
                                        yuvBufferToBitmap(it, info.offset, info.size, outW, outH, cropRect)
                                    }
                            } catch (e: Exception) {
                                codec.releaseOutputBuffer(outIdx, false)
                                Log.e(TAG, "视频帧转换失败", e)
                                return false
                            }
                        }
                        // 不向渲染器送帧
                        codec.releaseOutputBuffer(outIdx, false)
                        if (produced != null) {
                            val ts = info.presentationTimeUs
                            if (ts > lastTimestampUs) {
                                lastTimestampUs = ts
                                onFrame(Frame(frameCount.get(), ts, produced.rotated(rotation)))
                                frameCount.incrementAndGet()
                                deadline = SystemClock.elapsedRealtime() + DECODE_TIMEOUT_MS
                            }
                        }
                        if (maxFrames > 0 && frameCount.get() >= maxFrames) break
                        if (eos) outputDone = true
                    }
                    else -> {
                        // INFO_TRY_AGAIN_LATER(-1)：没有可用的输出缓冲
                        // 输入已全部喂完又长时间取不到输出，说明解码器卡住，防止死循环
                        if (inputDone) {
                            spinGuard++
                            if (spinGuard > MAX_IDLE_SPINS) {
                                Log.w(TAG, "输入已结束但仍无输出（连续 ${MAX_IDLE_SPINS} 次），退出解码循环")
                                return false
                            }
                        }
                    }
                }
            }
            Log.i(TAG, "MediaCodec 解码完成：${frameCount.get()} 帧，旋转 ${rotation}°")
            return frameCount.get() > 0
        } catch (e: Exception) {
            if (e is CancellationException) throw e
            Log.e(TAG, "MediaCodec 解码异常：${e.message}", e)
            return false
        } finally {
            runCatching { codec?.stop() }
            runCatching { codec?.release() }
            runCatching { extractor.release() }
        }
    }

    /**
     * 从输出 MediaFormat 读 crop 矩形（**闭区间语义**）。
     *
     * 解码器常把宽高对齐到 16 的倍数，实际画面只占左上角 crop 那么大。
     * 若按对齐后的尺寸当整帧用，归一化坐标的分母就错了 —— 这会直接让安卓端
     * 和 PC 端的关键点对不上，所以必须裁掉。
     *
     * ⚠ 两个容易踩的坑：
     * 1. `KEY_CROP_RIGHT` / `KEY_CROP_BOTTOM` 是**闭区间的边界坐标**——1280 宽的图
     *    给的是 `right = 1279`，不是 1280。直接塞进 `android.graphics.Rect`
     *    （其右/下是开区间）会少算 1 像素，`Rect.width()` 返回 1279。
     *    这里先转成开区间，让 `width() == right - left` 得到真实列数。
     * 2. crop 尺寸可能是**奇数**，而 YUV420 色度平面是 2×2 下采样，按奇数宽高
     *    求色度索引会越界。`yuvBufferToBitmap` 里已做了偶数对齐兜底。
     */
    private fun readCropRect(f: MediaFormat): android.graphics.Rect? {
        return try {
            if (!f.containsKey("crop-left")) return null
            val l = f.getInteger("crop-left")
            val t = f.getInteger("crop-top")
            val r = f.getInteger("crop-right")   // 闭区间 → 转开区间要 +1
            val b = f.getInteger("crop-bottom")  // 同上
            if (r >= l && b >= t) android.graphics.Rect(l, t, r + 1, b + 1) else null
        } catch (e: Exception) {
            null
        }
    }

    /*
     * MediaCodec 输出的 YUV_420_888（COLOR_FormatYUV420Flexible）→ ARGB_8888 Bitmap。
     *
     * 不能假定平面布局固定：必须按每个 plane 的 rowStride / pixelStride 取字节，
     * 否则遇到 stride 对齐（宽不是 16 的倍数时很常见）整帧就会错位 —— 而错位会直接
     * 污染归一化坐标，让安卓端结果和 PC 端对不上。
     *
     * YUV→RGB 用 BT.601 有限范围公式，与 OpenCV `COLOR_YUV2BGR_I420` 默认口径一致，
     * 也就是 PC 版 MediaPipe 预处理前的实际色彩口径。
     */
    private var rgb = IntArray(0)
    private val planesBuffer = Array(3) { ByteArray(0) }

    private fun yuvImageToBitmap(image: android.media.Image): Bitmap {
        val crop = image.cropRect
        val planes = image.planes
        // Scale while converting YUV. No full-size ARGB allocation on a low-memory device.
        val (w, h) = CapturePerformance.fit(crop.width(), crop.height(), maxEdge)
        val dx = crop.width().toDouble() / w
        val dy = crop.height().toDouble() / h
        if (rgb.size != w * h) rgb = IntArray(w * h)
        // At 4K even copying all three planes can use tens of MiB.
        // Copy just the needed rows while honoring stride, offset and the final short row.
        val buffers = Array(3) { planes[it].buffer.duplicate() }
        val offsets = IntArray(3) { buffers[it].position() }
        val rowBytes = IntArray(3) { i ->
            val lastColumn = (crop.right - 1) / if (i == 0) 1 else 2
            lastColumn * planes[i].pixelStride + 1
        }
        for (i in 0..2) {
            if (planesBuffer[i].size < rowBytes[i]) planesBuffer[i] = ByteArray(rowBytes[i])
        }
        val (ys, us, vs) = planesBuffer
        val yStep = planes[0].pixelStride
        val uStep = planes[1].pixelStride
        val vStep = planes[2].pixelStride
        val pixels = rgb
        var lastChroma = -1
        for (y in 0 until h) {
            val sy = ((y + .5) * dy).toInt() + crop.top
            for (i in 0..2) {
                if (i > 0 && sy / 2 == lastChroma) continue
                val row = if (i == 0) sy else sy / 2
                buffers[i].position(offsets[i] + row * planes[i].rowStride)
                buffers[i].get(planesBuffer[i], 0, rowBytes[i])
            }
            lastChroma = sy / 2
            val start = y * w
            for (x in 0 until w) {
                val sx = ((x + .5) * dx).toInt() + crop.left
                pixels[start + x] = yuvToArgb(
                    ys[sx * yStep].toInt() and 255,
                    us[(sx / 2) * uStep].toInt() and 255,
                    vs[(sx / 2) * vStep].toInt() and 255,
                )
            }
        }
        return Bitmap.createBitmap(pixels, w, h, Bitmap.Config.ARGB_8888)
    }

    /** 不提供 Image 平面的老设备沿用原有缓冲区回退路径。 */
    private fun yuvBufferToBitmap(
        buf: ByteBuffer,
        offset: Int,
        size: Int,
        width: Int,
        height: Int,
        crop: android.graphics.Rect?,
    ): Bitmap {
        // A packed buffer cannot supply reliable plane strides for large, cropped
        // images. Fall back before allocating a full-resolution intermediate.
        require(maxOf(width, height) <= maxEdge + 15) { "视频尺寸过大，改用系统缩放解码" }
        val frameSize = width * height
        val chromaWidth = width / 2
        val chromaHeight = height / 2
        val chromaSize = chromaWidth * chromaHeight
        val pixels = IntArray(frameSize)

        // 常见布局：I420（Y | U | V 三段）或 NV12/NV21（Y + 交织 UV）。
        // 通过缓冲区长度判断：I420 需要 Y + 2 个完整色度平面。
        val isPlanar = size >= frameSize + chromaSize * 2

        if (isPlanar) {
            val yStart = offset
            val uStart = offset + frameSize
            val vStart = offset + frameSize + chromaSize
            for (y in 0 until height) {
                val yRow = yStart + y * width
                val uvRow = uStart + (y / 2) * chromaWidth
                val vvRow = vStart + (y / 2) * chromaWidth
                val rowBase = y * width
                for (x in 0 until width) {
                    val yv = buf.get(yRow + x).toInt() and 0xFF
                    val u = buf.get(uvRow + (x / 2)).toInt() and 0xFF
                    val v = buf.get(vvRow + (x / 2)).toInt() and 0xFF
                    pixels[rowBase + x] = yuvToArgb(yv, u, v)
                }
            }
        } else {
            // NV12/NV21：Y 平面 + 交织 UV（U,V 顺序可能是任一）
            val yStart = offset
            val uvStart = offset + frameSize
            val uvRowStride = if (chromaHeight > 0) {
                ((size - frameSize) / chromaHeight).coerceAtLeast(width)
            } else {
                width
            }
            for (y in 0 until height) {
                val yRow = yStart + y * width
                val uvRow = uvStart + (y / 2) * uvRowStride
                val rowBase = y * width
                for (x in 0 until width) {
                    val yv = buf.get(yRow + x).toInt() and 0xFF
                    val uvBase = uvRow + (x / 2) * 2
                    val uvA = buf.get(uvBase).toInt() and 0xFF
                    val uvB = buf.get(uvBase + 1).toInt() and 0xFF
                    // 无法区分 NV12/NV21 时按 NV12（U 在前）处理：色偏可接受，几何不能错
                    pixels[rowBase + x] = yuvToArgb(yv, uvA, uvB)
                }
            }
        }

        // crop 裁剪（解码器常把宽高对齐到 16 的倍数）
        val useCrop = crop != null &&
            crop.width() in 1 until width + 1 &&
            crop.height() in 1 until height + 1 &&
            crop.left >= 0 && crop.top >= 0 &&
            crop.right <= width && crop.bottom <= height &&
            (crop.width() != width || crop.height() != height)

        if (!useCrop) {
            return Bitmap.createBitmap(pixels, width, height, Bitmap.Config.ARGB_8888)
        }
        val cw = crop!!.width()
        val ch = crop.height()
        val cropped = IntArray(cw * ch)
        for (y in 0 until ch) {
            System.arraycopy(pixels, (crop.top + y) * width + crop.left, cropped, y * cw, cw)
        }
        return Bitmap.createBitmap(cropped, cw, ch, Bitmap.Config.ARGB_8888)
    }

    /** BT.601 limited-range YUV → ARGB。 */
    private fun yuvToArgb(y: Int, u: Int, v: Int): Int {
        val c = (y - 16).coerceAtLeast(0)
        val d = u - 128
        val e = v - 128
        val r = ((298 * c + 409 * e + 128) shr 8).coerceIn(0, 255)
        val g = ((298 * c - 100 * d - 208 * e + 128) shr 8).coerceIn(0, 255)
        val b = ((298 * c + 516 * d + 128) shr 8).coerceIn(0, 255)
        return (0xFF shl 24) or (r shl 16) or (g shl 8) or b
    }

    /** 兜底路径：按固定步长抽帧（时间戳由步长给出，不是解码器真实时间戳）。 */
    private fun decodeWithRetriever() {
        val retriever = MediaMetadataRetriever()
        try {
            retriever.setDataSource(context, uri)
            val m = meta ?: readMeta() ?: return
            val durUs = m.durationUs
            if (durUs <= 0) {
                Log.e(TAG, "Retriever 兜底：拿不到时长，放弃")
                return
            }
            // 拿不到真实帧率时按 30 抽（与 PC 版 DEFAULT_VIDEO_FPS 一致）
            val fps = if (m.fpsHint > 0) m.fpsHint else 30.0
            val stepUs = (1_000_000.0 / fps.coerceIn(1.0, 240.0)).toLong()
            Log.i(TAG, "Retriever 兜底：时长 ${durUs}us，按 $fps fps 抽帧")
            val (dstW, dstH) = CapturePerformance.fit(m.width, m.height, maxEdge)
            val downsample = maxOf(m.width, m.height) > maxEdge
            if (downsample && android.os.Build.VERSION.SDK_INT < 27) {
                error("设备无法缩放此视频，请改用较小分辨率。")
            }
            var ts = 0L
            while (ts < durUs) {
                if (maxFrames > 0 && frameCount.get() >= maxFrames) break
                val bmp = if (downsample && android.os.Build.VERSION.SDK_INT >= 27) {
                    retriever.getScaledFrameAtTime(ts, MediaMetadataRetriever.OPTION_CLOSEST, dstW, dstH)
                } else retriever.getFrameAtTime(ts, MediaMetadataRetriever.OPTION_CLOSEST)
                if (bmp == null) {
                    error("无法读取视频帧")
                }
                onFrame(Frame(frameCount.get(), ts, bmp.rotated(m.rotationDegrees)))
                frameCount.incrementAndGet()
                ts += stepUs
            }
            Log.i(TAG, "Retriever 兜底完成：${frameCount.get()} 帧")
        } catch (e: Exception) {
            if (e is CancellationException) throw e
            throw IllegalStateException("视频抽帧失败，请换一个视频重试。", e)
        } finally {
            runCatching { retriever.release() }
        }
    }

    companion object {
        private const val TAG = "VideoFrameSource"
        private const val INPUT_TIMEOUT_US = 10_000L
        private const val OUTPUT_TIMEOUT_US = 10_000L
        private const val DECODE_TIMEOUT_MS = 180_000L
        private const val MAX_IDLE_SPINS = 300

        fun create(
            context: Context,
            uri: Uri,
            maxFrames: Int = 0,
            maxEdge: Int = 1920,
            onFrame: (Frame) -> Unit,
        ) = VideoFrameSource(context, uri, maxFrames, maxEdge, onFrame)
    }
}
