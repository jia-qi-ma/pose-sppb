package com.sppb.assistant.core

import android.content.Context
import android.graphics.Bitmap
import android.util.Log
import com.google.mediapipe.framework.image.BitmapImageBuilder
import com.google.mediapipe.framework.image.MPImage
import com.google.mediapipe.tasks.components.containers.NormalizedLandmark
import com.google.mediapipe.tasks.core.BaseOptions
import com.google.mediapipe.tasks.core.Delegate
import com.google.mediapipe.tasks.vision.core.RunningMode
import com.google.mediapipe.tasks.vision.poselandmarker.PoseLandmarker
import java.io.File

/**
 * MediaPipe PoseLandmarker 包装 —— 对应 PC 版 analyze_video.py:62-70 / live_pose.py:51-60。
 *
 * 检测参数**照抄 PC**（docs/ANDROID-PORT-APPENDIX.md §1）：
 *   RunningMode.VIDEO、numPoses=1、
 *   minPoseDetectionConfidence=0.5、minPosePresenceConfidence=0.5、minTrackingConfidence=0.5。
 *
 * delegate：按任务要求「GPU 优先、失败回落 CPU」。注意 docs/ANDROID-PORT.md §3.3 的提醒：
 * GPU delegate 在部分机型上精度/速度不稳定，且与 PC(CPU) 结果可能有差异，
 * 后续做一致性验收时若发现漂移，把 [preferGpu] 关掉即可回到纯 CPU。
 */
class PoseDetector(
    context: Context,
    private val preferGpu: Boolean = true,
) : AutoCloseable {

    private val appContext = context.applicationContext
    private var landmarker: PoseLandmarker? = null

    /** 实际生效的 delegate，名义值 "GPU" / "CPU"。 */
    var delegateName: String = "CPU"
        private set

    /** 模型在磁盘上的绝对路径（从 assets 复制到 cacheDir，见 paths.py 同款规避）。 */
    val modelPath: String = ensureModelFile(appContext)

    init {
        landmarker = create(preferGpu) ?: create(false)
        require(landmarker != null) { "PoseLandmarker 创建失败：GPU 与 CPU delegate 都不可用" }
    }

    private fun create(useGpu: Boolean): PoseLandmarker? = try {
        val base = BaseOptions.builder()
            .setModelAssetPath(modelPath)
            .setDelegate(if (useGpu) Delegate.GPU else Delegate.CPU)
            .build()
        val opts = PoseLandmarker.PoseLandmarkerOptions.builder()
            .setBaseOptions(base)
            .setRunningMode(RunningMode.VIDEO)
            .setNumPoses(1)
            .setMinPoseDetectionConfidence(0.5f)
            .setMinPosePresenceConfidence(0.5f)
            .setMinTrackingConfidence(0.5f)
            .build()
        PoseLandmarker.createFromOptions(appContext, opts).also {
            delegateName = if (useGpu) "GPU" else "CPU"
            Log.i(TAG, "PoseLandmarker 就绪，delegate=$delegateName")
        }
    } catch (e: Throwable) {
        Log.w(TAG, "delegate=${if (useGpu) "GPU" else "CPU"} 创建失败：${e.message}")
        null
    }

    /**
     * 对一帧做检测。**调用方必须保证时间戳严格递增**（RunningMode.VIDEO 的要求）。
     *
     * @param bitmap 已转正的帧
     * @param timestampMs 时间戳，毫秒
     */
    fun detect(bitmap: Bitmap, timestampMs: Long, keepForPreview: Boolean = false): List<Landmark>? {
        val lm = landmarker ?: return null
        val image: MPImage = BitmapImageBuilder(bitmap).build()
        val result = try {
            lm.detectForVideo(image, timestampMs)
        } catch (e: Exception) {
            if (delegateName != "GPU") throw e
            // Rebuild once on the same analysis thread if a driver fails after initialization.
            Log.w(TAG, "GPU 检测失败，改用 CPU 重试本帧", e)
            runCatching { lm.close() }
            val fallback = checkNotNull(create(false)) { "无法切换到 CPU，请退出后重试。" }
            landmarker = fallback
            fallback.detectForVideo(image, timestampMs)
        } finally {
            // MPImage.close recycles its backing bitmap. Never recycle a displayed video frame.
            if (!keepForPreview) image.close()
        }
        // 与 PC 一致：只取 result.pose_landmarks[0]（numPoses=1）
        val raw: List<NormalizedLandmark> = result.landmarks().firstOrNull() ?: return null
        if (raw.size < LandmarkIndex.NUM_LANDMARKS) return null
        val out = ArrayList<Landmark>(LandmarkIndex.NUM_LANDMARKS)
        for (i in 0 until LandmarkIndex.NUM_LANDMARKS) {
            val p = raw[i]
            // 刻意不读 p.z()：单目 z 不可信，本项目只用 2D。
            out.add(Landmark(p.x(), p.y(), p.visibility().orElse(1f)))
        }
        return out
    }

    override fun close() {
        try {
            landmarker?.close()
        } catch (_: Exception) {
        }
        landmarker = null
    }

    companion object {
        private const val TAG = "PoseDetector"
        const val MODEL_ASSET = "pose_landmarker_lite.task"

        /**
         * assets → cacheDir 复制后返回绝对路径。
         * 与 PC 版 paths.py 同理：MediaPipe 的 native 层对非 ASCII / 压缩包内路径不友好。
         */
        fun ensureModelFile(context: Context): String {
            val dst = File(context.cacheDir, MODEL_ASSET)
            if (!dst.exists() || dst.length() <= 0L) {
                context.assets.open(MODEL_ASSET).use { input ->
                    dst.outputStream().use { output -> input.copyTo(output) }
                }
                Log.i(TAG, "模型已复制到 ${dst.absolutePath}（${dst.length()} B）")
            }
            return dst.absolutePath
        }
    }
}
