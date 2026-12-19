package com.sppb.assistant.ui

import android.app.ActivityManager
import android.app.Application
import android.os.SystemClock
import android.content.Context
import android.graphics.Bitmap
import android.net.Uri
import android.util.Log
import androidx.lifecycle.AndroidViewModel
import com.sppb.assistant.core.CapturePerformance
import com.sppb.assistant.core.CaptureStore
import com.sppb.assistant.core.DetectionTimeline
import com.sppb.assistant.core.PoseDetector
import com.sppb.assistant.core.PoseFrame
import com.sppb.assistant.core.VideoFrameSource
import com.sppb.assistant.ui.screens.capture.CapturePreparation
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import java.util.concurrent.Executors
import java.util.concurrent.CancellationException
import java.io.File

/** 检测、相机回调、导入和文件读写共用一个线程，避免时间戳和帧交错。 */
class CaptureViewModel(app: Application) : AndroidViewModel(app) {

    data class UiState(
        val cameraReady: Boolean = false,
        val recording: Boolean = false,
        val preparation: CapturePreparation? = null,
        val fps: Double = 0.0,
        val personCount: Int = 0,
        val avgConfidence: Double = 0.0,
        val framesTotal: Int = 0,
        val framesDetected: Int = 0,
        val elapsedSec: Double = 0.0,
        val delegate: String = "-",
        val statusText: String = "等待相机授权",
        val errorText: String? = null,
        val lastSummary: CaptureStore.Summary? = null,
        val videoProgress: String? = null,
        val sourceLabel: String = "camera",
        val importing: Boolean = false,
    )

    private val memory = app.getSystemService(ActivityManager::class.java)
    private val performance = CapturePerformance(CapturePerformance.limited(
        memory.isLowRamDevice, memory.memoryClass, Runtime.getRuntime().availableProcessors()
    ))
    val constrainedDevice get() = performance.constrained
    private val _state = MutableStateFlow(UiState())
    val state: StateFlow<UiState> = _state.asStateFlow()

    /** 当前帧的 33 点（给骨架叠加层画线用）；null = 未检出。 */
    @Volatile
    var overlayPoints: List<com.sppb.assistant.core.Landmark>? = null
        private set

    /** 叠加层需要知道检测图像的宽高比，才能把归一化坐标摆正。 */
    @Volatile
    var overlayWidth: Int = 0
        private set

    @Volatile
    var overlayHeight: Int = 0
        private set

    /**
     * 视频导入时最近一帧的原始画面（给界面当底图）。
     *
     * 不加这个的话，界面中间永远是 CameraX 的 PreviewView 相机流，
     * 而骨架画的是视频帧的坐标系 —— 两者毫不相干，骨架会「画在空气上」。
     * 相机路径不需要它（PreviewView 自己就在显示相机画面），故保持 null。
     */
    @Volatile
    var overlayBitmap: android.graphics.Bitmap? = null
        private set

    /** 骨架叠加层版本号：每换一帧 +1，Compose 据此重画。 */
    private val _overlayTick = MutableStateFlow(0)
    val overlayTick: StateFlow<Int> = _overlayTick.asStateFlow()

    val analysisExecutor = Executors.newSingleThreadExecutor()
    private var detector: PoseDetector? = null
    private val store = CaptureStore(app)
    private val clock = DetectionTimeline()
    private var firstTimestampMs: Long? = null
    private var fpsWindowStart = 0L
    private var fpsWindowFrames = 0
    private var recordedLines: Pair<Float, Float>? = null
    private var recordedDistance: Double? = null

    // 离开页面立即使旧任务失效，阻止上一段视频在下一项里回调。
    @Volatile private var session = 0L

    fun enterCapture() {
        val id = ++session
        clearOverlay()
        _state.value = UiState(statusText = "正在准备姿态检测…")
        analysisExecutor.execute {
            clock.changeSource()
            performance.reset()
            fpsWindowStart = 0
            fpsWindowFrames = 0
            try {
                val det = detector ?: PoseDetector(getApplication(), preferGpu = true).also { detector = it }
                if (session == id) _state.update {
                    it.copy(delegate = det.delegateName, statusText = "检测器就绪（${det.delegateName}）")
                }
            } catch (e: Throwable) {
                Log.e(TAG, "检测器初始化失败", e)
                if (session == id) _state.update {
                    it.copy(statusText = "无法启动姿态检测", errorText = "请确认设备支持 arm64，并检查模型文件。")
                }
            }
        }
    }

    fun leaveCapture() {
        session++
        clearOverlay()
        _state.value = UiState()
        if (!analysisExecutor.isShutdown) analysisExecutor.execute { runCatching { store.close() } }
    }

    private fun clearOverlay() {
        overlayBitmap = null
        overlayPoints = null
        overlayWidth = 0
        overlayHeight = 0
        _overlayTick.update { it + 1 }
    }

    fun onCameraReady() = _state.update { it.copy(cameraReady = true) }

    fun onCameraError(msg: String) = _state.update {
        it.copy(errorText = msg, cameraReady = false, preparation = null, statusText = "相机不可用")
    }

    fun prepareRecording(setup: CapturePreparation) {
        if (!setup.validSetup(overlayWidth)) return
        _state.update {
            if (!it.cameraReady || it.delegate == "-" || it.recording || it.importing || it.preparation != null) it
            else it.copy(preparation = setup, lastSummary = null, errorText = null, framesTotal = 0,
                framesDetected = 0, elapsedSec = 0.0, sourceLabel = "camera", statusText = "等待就位")
        }
    }

    fun cancelPreparation() = _state.update {
        if (it.preparation == null) it else it.copy(preparation = null, statusText = "准备已取消")
    }

    /** 与相机帧在同一分析线程。取消、切后台或离开页面后，旧帧不能再启动采集。 */
    private fun checkPreparation(
        expected: CapturePreparation,
        points: List<com.sppb.assistant.core.Landmark>?,
        width: Int, height: Int, timestampMs: Long, delegate: String,
    ) {
        val current = _state.value
        if (current.preparation !== expected || !current.cameraReady || current.importing || current.recording) return
        val next = expected.advance(points, width, height, timestampMs)
        if (next.seconds != 0) {
            _state.compareAndSet(current, current.copy(preparation = next,
                statusText = if (next.seconds == null) "等待就位" else "倒计时中，请保持姿势"))
            return
        }
        // 只有通过复核且用户未取消时，才能创建文件。首个写入的时间戳就是 0 秒。
        if (!_state.compareAndSet(current, current.copy(preparation = null, recording = true,
                statusText = "正在记录关键点"))) return
        store.start("camera", PoseDetector.MODEL_ASSET, delegate, 0.0, performance.writeCsv)
        fpsWindowStart = 0L
        fpsWindowFrames = 0
        firstTimestampMs = timestampMs
        recordedLines = next.lines
        recordedDistance = next.distance
    }

    fun stopRecording() {
        val id = session
        if (_state.value.importing) return
        analysisExecutor.execute {
            if (session != id || !store.recording) return@execute
            try {
                complete(id, store.stop(recordedLines?.first, recordedLines?.second, recordedDistance))
            } catch (e: Exception) {
                failed(id, "保存失败", e)
            }
        }
    }

    private fun complete(id: Long, summary: CaptureStore.Summary) {
        if (session != id) return
        check(summary.frames > 0) { "没有读到画面，请重试。" }
        check(summary.detected > 0) { "没有检测到人，请检查画面后重试。" }
        _state.update { it.copy(recording = false, importing = false, videoProgress = null,
            lastSummary = summary, framesTotal = summary.frames, framesDetected = summary.detected,
            elapsedSec = summary.durationSec, statusText = "采集完成") }
    }

    private fun failed(id: Long, message: String, e: Exception) {
        runCatching { store.close() }
        if (session != id) return
        Log.e(TAG, message, e)
        _state.update { it.copy(recording = false, importing = false, preparation = null, videoProgress = null,
            lastSummary = null, statusText = message, errorText = e.message ?: "请检查设备剩余空间后重试。") }
    }

    // Called before converting ImageProxy to a bitmap, on analysisExecutor only.
    fun shouldProcessCamera(timestampMs: Long): Boolean {
        val ui = _state.value
        return detector != null && ui.cameraReady && !ui.importing &&
            performance.acceptCamera(timestampMs, ui.recording)
    }

    fun onCameraFrame(bitmap: Bitmap, timestampMs: Long) {
        val id = session
        val det = detector ?: return
        if (_state.value.importing) return
        try {
            val pending = _state.value.preparation
            val started = SystemClock.elapsedRealtime()
            val width = bitmap.width
            val height = bitmap.height
            val pts = det.detect(bitmap, clock.next(timestampMs))
            performance.observe(SystemClock.elapsedRealtime() - started)
            if (session != id || _state.value.importing) return
            if (pending != null) {
                checkPreparation(pending, pts, width, height, timestampMs, det.delegateName)
            }
            if (session != id) return
            if (store.recording) {
                val start = checkNotNull(firstTimestampMs)
                store.append(PoseFrame(store.frameCount, (timestampMs - start) / 1000.0,
                    width, height, pts))
            }
            if (performance.drawOverlay(SystemClock.elapsedRealtime())) publish(pts, width, height)
            tickFps()
        } catch (e: Exception) {
            failed(id, "相机帧处理失败", e)
        }
    }

    fun importVideo(uri: Uri, maxFrames: Int = 0, walkDistance: Double? = null) {
        if (_state.value.recording || _state.value.importing || _state.value.preparation != null) return
        val id = session
        _state.update { it.copy(importing = true, sourceLabel = "video", errorText = null,
            lastSummary = null, framesTotal = 0, framesDetected = 0, elapsedSec = 0.0,
            statusText = "正在导入视频", videoProgress = "读取视频信息…") }
        analysisExecutor.execute {
            if (session != id) return@execute
            try {
                val det = checkNotNull(detector) { "姿态检测未就绪，请检查设备和模型。" }
                clock.changeSource()
                performance.reset()
                val source = VideoFrameSource.create(getApplication(), uri, maxFrames, performance.maxVideoEdge) { frame ->
                    if (session != id) throw CancellationException()
                    val width = frame.bitmap.width
                    val height = frame.bitmap.height
                    val draw = performance.drawOverlay(SystemClock.elapsedRealtime())
                    val pts = det.detect(frame.bitmap, clock.next(frame.timestampUs / 1000L), keepForPreview = draw)
                    if (session != id) throw CancellationException()
                    store.append(PoseFrame(frame.index, frame.timestampUs / 1_000_000.0, width, height, pts))
                    if (draw) {
                        overlayBitmap = frame.bitmap
                        publish(pts, width, height)
                    }
                    if (frame.index % 30 == 0) {
                        _state.update { it.copy(videoProgress = "已处理 ${frame.index + 1} 帧") }
                    }
                }
                val meta = checkNotNull(source.readMeta()) { "打不开这个视频，请更换文件。" }
                if (session != id) return@execute
                store.start("video", PoseDetector.MODEL_ASSET, det.delegateName, meta.fpsHint, performance.writeCsv)
                source.decode()
                // 导入的是另一个画面，不能套用之前相机预览上点过的标线。
                complete(id, store.stop(walkDistM = walkDistance))
            } catch (e: Exception) {
                failed(id, "视频导入失败", e)
            } finally {
                clock.changeSource()
                clearOverlay()
            }
        }
    }

    private fun publish(pts: List<com.sppb.assistant.core.Landmark>?, w: Int, h: Int) {
        overlayPoints = pts
        overlayWidth = w
        overlayHeight = h
        _overlayTick.update { it + 1 }
        val confidence = pts?.takeIf { it.isNotEmpty() }?.let { list ->
            list.sumOf { p -> p.visibility.toDouble() } / list.size
        } ?: 0.0
        _state.update {
            it.copy(
                delegate = detector?.delegateName ?: it.delegate,
                personCount = if (pts != null) 1 else 0,
                avgConfidence = confidence,
                framesTotal = if (store.recording) store.frameCount else it.framesTotal,
                framesDetected = if (store.recording) store.detectedCount else it.framesDetected,
                elapsedSec = if (store.recording) store.durationSec else it.elapsedSec,
            )
        }
    }

    private fun tickFps() {
        val now = SystemClock.elapsedRealtime()
        if (fpsWindowStart == 0L) { fpsWindowStart = now; fpsWindowFrames = 0; return }
        fpsWindowFrames++
        val dt = now - fpsWindowStart
        if (dt >= 500L) {
            val fps = (fpsWindowFrames - 1) * 1000.0 / dt
            fpsWindowStart = now
            fpsWindowFrames = 1
            _state.update { it.copy(fps = fps) }
        }
    }

    fun recentCaptures(context: Context): List<File> = CaptureStore.listCaptures(context)

    override fun onCleared() {
        super.onCleared()
        session++
        analysisExecutor.execute {
            runCatching { store.close() }
            detector?.close()
        }
        analysisExecutor.shutdown()
    }

    companion object {
        private const val TAG = "CaptureVM"
    }
}
