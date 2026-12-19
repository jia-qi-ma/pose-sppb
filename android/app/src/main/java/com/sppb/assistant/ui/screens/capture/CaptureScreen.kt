package com.sppb.assistant.ui.screens.capture

import android.Manifest
import android.content.pm.PackageManager
import android.net.Uri
import android.media.AudioManager
import android.media.ToneGenerator
import android.util.Log
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.Preview
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.foundation.layout.only
import androidx.compose.foundation.layout.WindowInsetsSides
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBars
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.platform.LocalWindowInfo
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.unit.sp
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.draw.clip
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.sppb.assistant.core.CaptureStore
import com.sppb.assistant.core.logDeviceInfo
import com.sppb.assistant.core.toUprightBitmap
import com.sppb.assistant.ui.CaptureViewModel
import com.sppb.assistant.ui.PoseOverlay
import com.sppb.assistant.ui.theme.Radius
import com.sppb.assistant.ui.theme.Space
import com.sppb.assistant.ui.theme.SppbIcons
import com.sppb.assistant.ui.theme.Touch
import com.sppb.assistant.ui.theme.TypeTokens
import com.sppb.assistant.ui.theme.semantic

/**
 * 拍摄引导页（原 `ui/CaptureScreen.kt` 改造而来）。
 *
 * **保留**：CameraX 绑定链路、FIT_CENTER 与 [PoseOverlay] 的坐标口径、
 * 视频导入替代底图的逻辑、`vm.onCameraFrame` 的调用方式、以及页面末尾的
 * 「调试信息」（原页面的指标行改收纳进折叠区，功能一项没删）。
 *
 * **新增**：
 *  - 竖屏全屏取景 + 骨架叠加 + 底部控制区（单手可达）；
 *  - 实时引导提示（[LiveGuide]，温和文案，最多三条）；
 *  - 计时环（[TimerRing]，平衡项按 10 秒一圈分段）；
 *  - 步速标线：在预览上点两下定义地面两条线，并核对实际线距（[WalkCalibration]）；
 *  - 采集完成 → 回调 [onCaptured]，交回上层登记产物。
 */
/**
 * 取景框底色。
 *
 * 曾经是纯黑：结果「预览区被布局压成一条」和「相机还没出第一帧」在屏幕上长得
 * 一模一样，白白排查了很久。现在用一块可辨识的深青色，占位正确与否肉眼可分。
 * 改成主题色/浅色都不会影响相机画面（PreviewView 自己会盖满整个区域）。
 */
private val VIEWPORT_DIAG_BG = Color(0xFF14201D)

@Composable
fun CaptureScreen(
    vm: CaptureViewModel,
    item: String,
    onExit: () -> Unit,
    onCaptured: (CaptureStore.Summary) -> Unit,
) {
    val spec = remember(item) { CaptureSpecs.of(item) }
    val state by vm.state.collectAsState()
    val overlayTick by vm.overlayTick.collectAsState()
    val context = LocalContext.current
    val lifecycleOwner = LocalLifecycleOwner.current

    var hasCameraPermission by remember {
        mutableStateOf(
            ContextCompat.checkSelfPermission(context, Manifest.permission.CAMERA) ==
                PackageManager.PERMISSION_GRANTED
        )
    }
    val permissionLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { granted -> hasCameraPermission = granted }

    var walk by remember(item) { mutableStateOf(WalkCalibration()) }
    val videoPicker = rememberLauncherForActivityResult(
        ActivityResultContracts.OpenDocument()
    ) { uri: Uri? ->
        if (uri != null) {
            walk = walk.copy(points = emptyList())
            vm.importVideo(uri, walkDistance = walk.distanceM.takeIf { item == "walk" })
        }
    }

    LaunchedEffect(Unit) {
        logDeviceInfo()
        if (!hasCameraPermission) permissionLauncher.launch(Manifest.permission.CAMERA)
    }

    DisposableEffect(vm, item, lifecycleOwner) {
        vm.enterCapture()
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_PAUSE) vm.cancelPreparation()
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose {
            lifecycleOwner.lifecycle.removeObserver(observer)
            vm.leaveCapture()
        }
    }
    LaunchedEffect(state.lastSummary) {
        state.lastSummary?.let(onCaptured)
    }

    var useFrontCamera by remember { mutableStateOf(false) }
    var hasBothCameras by remember { mutableStateOf(false) }
    val mirrorX = useFrontCamera && !state.importing
    val lines = if (item == "walk") walk.toNormX(mirrorX) else null
    val setup = remember(item, lines, walk.distanceM) {
        CapturePreparation(item, lines, walk.distanceM.takeIf { item == "walk" })
    }
    val linesReady = setup.validSetup(vm.overlayWidth)
    val pending = state.preparation
    val countdown = pending?.seconds
    val cameraBusy = pending != null || state.recording
    val view = LocalView.current
    val focusManager = androidx.compose.ui.platform.LocalFocusManager.current
    if (cameraBusy) {
        DisposableEffect(view) {
            val wasOn = view.keepScreenOn
            view.keepScreenOn = true
            onDispose { view.keepScreenOn = wasOn }
        }
        StartTones(countdown, state.recording)
    }

    // ── 实时引导提示 ─────────────────────────────────────────
    val guidance = remember(overlayTick, linesReady, item) {
        LiveGuide.evaluate(
            points = vm.overlayPoints,
            width = vm.overlayWidth,
            height = vm.overlayHeight,
            item = item,
            walkLinesReady = item != "walk" || linesReady,
        )
    }
    val density = LocalDensity.current
    val barsTop = with(density) { WindowInsets.statusBars.getTop(this).toDp() }
    val barsBottom = with(density) { WindowInsets.navigationBars.getBottom(this).toDp() }
    val windowSize = LocalWindowInfo.current.containerSize
    val panelLimit = with(density) { windowSize.height.toDp() * 0.54f }

    // ── 相机 ─────────────────────────────────────────────────
    // FIT_CENTER：画面完整放进容器、多出部分留黑边。
    // 必须与 PoseOverlay 的坐标映射口径一致（那边用 minOf 做题、算 offX/offY），
    // 否则骨架会飘到黑边和按钮上去。PreviewView 默认是 FILL_CENTER（裁切填满），
    // 与叠加层不是同一套变换，2026-12-04 实机就是这么错位的。
    val previewView = remember {
        PreviewView(context).apply {
            scaleType = PreviewView.ScaleType.FIT_CENTER
            implementationMode = PreviewView.ImplementationMode.COMPATIBLE
        }
    }
    // CameraX 绑定：权限就绪后启动预览 + ImageAnalysis 逐帧回调。
    // 默认后置摄像头（真机 SPPB 拍摄默认机位），支持手动切换前后镜头，目标镜头不可用时自动回落。
    DisposableEffect(hasCameraPermission, lifecycleOwner, useFrontCamera) {
        if (!hasCameraPermission) {
            onDispose { }
        } else {
            val disposed = java.util.concurrent.atomic.AtomicBoolean(false)
            var boundProvider: ProcessCameraProvider? = null
            val future = ProcessCameraProvider.getInstance(context)
            future.addListener(
                {
                    if (disposed.get()) return@addListener
                    try {
                        val provider = future.get()
                        boundProvider = provider
                        val hasBack = provider.hasCamera(CameraSelector.DEFAULT_BACK_CAMERA)
                        val hasFront = provider.hasCamera(CameraSelector.DEFAULT_FRONT_CAMERA)
                        hasBothCameras = hasBack && hasFront
                        val selector = when {
                            useFrontCamera && hasFront -> CameraSelector.DEFAULT_FRONT_CAMERA
                            !useFrontCamera && hasBack -> CameraSelector.DEFAULT_BACK_CAMERA
                            hasBack -> {
                                useFrontCamera = false
                                CameraSelector.DEFAULT_BACK_CAMERA
                            }
                            hasFront -> {
                                useFrontCamera = true
                                CameraSelector.DEFAULT_FRONT_CAMERA
                            }
                            else -> {
                                vm.onCameraError("未检测到可用摄像头")
                                return@addListener
                            }
                        }
                        val preview = Preview.Builder().build().also {
                            it.setSurfaceProvider(previewView.surfaceProvider)
                        }
                        val analysis = ImageAnalysis.Builder()
                            .setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST)
                            .setOutputImageFormat(ImageAnalysis.OUTPUT_IMAGE_FORMAT_RGBA_8888)
                            .build()
                            .also { ia ->
                                ia.setAnalyzer(vm.analysisExecutor) { imageProxy ->
                                    try {
                                        val ms = imageProxy.imageInfo.timestamp / 1_000_000L
                                        if (disposed.get() || !vm.shouldProcessCamera(ms)) return@setAnalyzer
                                        vm.onCameraFrame(imageProxy.toUprightBitmap(), ms)
                                    } catch (t: Throwable) {
                                        Log.w("CaptureScreen", "相机帧处理异常：${t.message}")
                                    } finally {
                                        imageProxy.close()
                                    }
                                }
                            }
                        provider.unbindAll()
                        provider.bindToLifecycle(lifecycleOwner, selector, preview, analysis)
                        vm.onCameraReady()
                    } catch (e: Throwable) {
                        Log.e("CaptureScreen", "相机启动失败", e)
                        vm.onCameraError("相机启动失败：${e.message ?: e.javaClass.simpleName}")
                    }
                },
                ContextCompat.getMainExecutor(context),
            )
            onDispose {
                disposed.set(true)
                try {
                    boundProvider?.unbindAll()
                } catch (_: Throwable) {
                }
            }
        }
    }

    var showDebug by remember { mutableStateOf(false) }

    Box(Modifier.fillMaxSize().background(semantic.previewBg)) {
        Column(Modifier.fillMaxSize()) {
            // ══════════ 顶部信息条══════════
            Row(
                Modifier
                    .fillMaxWidth()
                    .background(Color(0xB310201B))
                    .padding(top = barsTop)
                    .padding(horizontal = Space.M, vertical = Space.S),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                RoundIcon(SppbIcons.Close, "退出拍摄", onClick = onExit)
                Spacer(Modifier.width(Space.M))
                Column(Modifier.weight(1f)) {
                    Text(spec.title, style = TypeTokens.Title, color = Color.White)
                    Text(
                        if (state.importing) "正在分析导入的视频"
                        else if (state.recording) "正在记录 · ${"%.1f".format(state.elapsedSec)} 秒"
                        else if (countdown != null) "保持姿势，听到长音再开始"
                        else if (pending != null) "等待就位 · 还未计时"
                        else if (!hasCameraPermission) "未授权相机，可导入视频"
                        else if (state.errorText != null && !state.cameraReady) "相机不可用，可导入视频"
                        else if (state.cameraReady && item == "walk" && !linesReady) "先标起终点，再点开始测试"
                        else if (state.cameraReady) "先点开始，就位后倒数 ${CapturePreparation.COUNTDOWN_SECONDS} 秒"
                        else "正在准备相机…",
                        style = TypeTokens.Caption,
                        color = if (state.recording) semantic.overlayLine else Color(0xFFB8C4C0),
                    )
                }
                TimerRing(
                    seconds = state.elapsedSec.toFloat(),
                    countdown = countdown,
                    preparing = pending != null,
                    active = state.recording || state.importing,
                    phases = if (item == "balance") spec.phases else null,
                    phaseIndex = balancePhaseIndex(state.elapsedSec.toDouble(), spec.phases),
                    modifier = Modifier.size(60.dp),
                )
            }

            // ══════════ 取景画面══════════
            Box(
                Modifier
                    .fillMaxWidth()
                    .weight(1f)
                    .padding(horizontal = Space.S)
                    .clip(RoundedCornerShape(Radius.Card))
                    // 底色不用纯黑：黑屏排查里「纯黑」既可能是区域被压成 0，也可能是
                    // PreviewView 在等第一帧，两者无法区分。换成可辨识的深色实底，
                    // 一眼就能看出取景框到底占了多大一块。
                    .background(VIEWPORT_DIAG_BG),
            ) {
                CaptureViewport(
                    vm = vm,
                    overlayTick = overlayTick,
                    hasCameraPermission = hasCameraPermission,
                    previewView = previewView,
                    mirrorX = mirrorX,
                    importing = state.importing,
                    item = item,
                    walk = walk,
                    onWalkTap = { p, canvasSize ->
                        if (!cameraBusy && !state.importing && vm.overlayWidth > 0) {
                            walk = walk.tap(p, canvasSize, vm.overlayWidth, vm.overlayHeight)
                        }
                    },
                )
                // 后置拍摄可听提示音，前置拍摄也能在几米外看清倒数。
                val justStarted = state.recording && state.elapsedSec < 1.2
                if (pending != null || justStarted) {
                    val message = when {
                        justStarted -> "开始"
                        countdown != null -> countdown.toString()
                        pending?.waitingForStartLine == true -> "请到起点"
                        guidance.hasBlocker -> "请就位"
                        item == "sts" -> "请坐稳"
                        else -> "请站稳"
                    }
                    Text(
                        text = message,
                        style = if (countdown != null) TypeTokens.NumberXL.copy(fontSize = 88.sp, lineHeight = 100.sp)
                            else TypeTokens.Display,
                        color = Color.White,
                        modifier = Modifier.align(Alignment.Center)
                            .background(if (justStarted) Color(0xED08664B) else Color(0xCE10201B), RoundedCornerShape(Radius.Card))
                            .padding(horizontal = 30.dp, vertical = 10.dp),
                    )
                }
            }

            // ══════════ 实时引导与控制区══════════
            Column(
                Modifier
                    .fillMaxWidth()
                    .heightIn(max = panelLimit)
                    .background(Color(0xFF10201B), RoundedCornerShape(topStart = Radius.Card, topEnd = Radius.Card))
                    .padding(top = Space.S)
                    .padding(bottom = barsBottom)
                    .verticalScroll(rememberScrollState()),
            ) {

                Column(
                    Modifier.padding(horizontal = Space.M, vertical = Space.S),
                    verticalArrangement = Arrangement.spacedBy(Space.S),
                ) {
                    if (item == "walk" && !state.importing && !cameraBusy) {
                        WalkCalibrationBar(
                            walk = walk,
                            mirrorX = mirrorX,
                            cameraAvailable = hasCameraPermission && state.cameraReady,
                            linesReady = linesReady,
                            onReset = { walk = walk.copy(points = emptyList()) },
                            onKnownDistance = { d -> walk = walk.withDistance(d) },
                        )
                    }

                    // 可以先点按钮再走进画面。机位和人体条件由分析线程持续复核。
                    val canPrepare = hasCameraPermission && state.cameraReady && state.delegate != "-" &&
                        linesReady && !state.importing

                    Button(
                        onClick = {
                            when {
                                state.recording -> vm.stopRecording()
                                pending != null -> vm.cancelPreparation()
                                else -> {
                                    focusManager.clearFocus()
                                    showDebug = false
                                    vm.prepareRecording(setup)
                                }
                            }
                        },
                        enabled = (canPrepare || cameraBusy) && !state.importing,
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(Touch.Primary),
                        shape = RoundedCornerShape(Radius.Button),
                        colors = ButtonDefaults.buttonColors(
                            containerColor = when {
                                state.recording -> semantic.bad
                                pending != null -> Color(0xFF85510A)
                                else -> semantic.good
                            },
                            contentColor = Color.White,
                        ),
                    ) {
                        if (cameraBusy) {
                            Box(Modifier.size(18.dp).background(Color.White, RoundedCornerShape(3.dp)))
                        } else {
                            ImageVectorIcon(SppbIcons.Play)
                        }
                        Spacer(Modifier.width(Space.M))
                        Text(when {
                            state.recording -> "停止并保存"
                            pending != null -> "取消准备"
                            else -> "开始测试"
                        }, style = TypeTokens.Title)
                    }

                    Row(horizontalArrangement = Arrangement.spacedBy(Space.S)) {
                        OutlinedButton(
                            onClick = { videoPicker.launch(arrayOf("video/*")) },
                            enabled = !cameraBusy && !state.importing &&
                                (item != "walk" || walk.distanceM in 0.5..20.0),
                            modifier = Modifier.weight(1f).heightIn(min = Touch.Min),
                            shape = RoundedCornerShape(Radius.Button),
                        ) {
                            Text("导入视频", style = TypeTokens.Label, color = Color(0xFFD7E4DF))
                        }
                        if (hasBothCameras) {
                            OutlinedButton(
                                onClick = { walk = walk.copy(points = emptyList()); useFrontCamera = !useFrontCamera },
                                enabled = !cameraBusy && !state.importing,
                                modifier = Modifier.weight(1f).heightIn(min = Touch.Min),
                                shape = RoundedCornerShape(Radius.Button),
                            ) {
                                Text(
                                    if (useFrontCamera) "切后置" else "切前置",
                                    style = TypeTokens.Label,
                                    color = Color(0xFFD7E4DF),
                                )
                            }
                        }
                        OutlinedButton(
                            onClick = onExit,
                            modifier = Modifier.weight(1f).heightIn(min = Touch.Min),
                            shape = RoundedCornerShape(Radius.Button),
                        ) {
                            Text("退出", style = TypeTokens.Label, color = Color(0xFFD7E4DF))
                        }
                    }

                    if (state.errorText != null && !cameraBusy) {
                        Text(state.errorText.orEmpty(), style = TypeTokens.Caption, color = semantic.overlayBad)
                    } else if (hasCameraPermission && !state.importing) {
                        when {
                            pending?.waitingForStartLine == true -> Text(
                                "请让髋部位于蓝色起点线外侧，听到长音再出发。", style = TypeTokens.Body, color = Color.White)
                            pending != null && !guidance.hasBlocker -> Text(
                                when (item) {
                                    "sts" -> "请坐稳并抱胸，听到长音再起立。"
                                    "balance" -> "请先并排站稳，听到长音开始计时。"
                                    else -> "请在起点站稳，听到长音再出发。"
                                }, style = TypeTokens.Body, color = Color.White)
                            else -> GuidanceStrip(guidance)
                        }
                    }
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(
                            terse(state.statusText),
                            style = TypeTokens.Caption,
                            color = Color(0xFF8FA39D),
                            modifier = Modifier.weight(1f),
                        )
                        TextButton(
                            onClick = { showDebug = !showDebug },
                            enabled = pending == null,
                            modifier = Modifier.heightIn(min = Touch.Min),
                        ) {
                            Text(
                                if (showDebug) "收起调试" else "调试信息",
                                style = TypeTokens.Caption,
                                color = Color(0xFF8FA39D),
                            )
                        }
                    }
                    state.videoProgress?.let {
                        Text(it, style = TypeTokens.Caption, color = Color(0xFF8FD9D0))
                    }
                }
            }

        }

        // ══════════ 调试信息（弹出式，盖在最上层）══════════
        if (showDebug && pending == null) {
            Column(
                Modifier
                    .fillMaxWidth()
                    .align(Alignment.Center)
                    .padding(horizontal = Space.L)
                    .background(Color(0xF210201B), RoundedCornerShape(Radius.Card))
                    .padding(Space.M),
            ) {
                DebugPanel(state = state, constrained = vm.constrainedDevice)
            }
        }
    }
}

// ─────────────────────────────────────────────────────────────

/** 无需麦克风或联网。使用媒体音量，静音或音频设备不可用时仍显示大字。 */
@Composable
private fun StartTones(seconds: Int?, recording: Boolean) {
    val tone = remember { runCatching { ToneGenerator(AudioManager.STREAM_MUSIC, 80) }.getOrNull() }
    DisposableEffect(tone) {
        onDispose { tone?.release() }
    }
    LaunchedEffect(seconds, recording) {
        runCatching {
            when {
                recording -> tone?.startTone(ToneGenerator.TONE_DTMF_B, 550)
                seconds != null -> tone?.startTone(ToneGenerator.TONE_DTMF_1, 110)
                else -> tone?.stopTone()
            }
        }
    }
}

@Composable
private fun CaptureViewport(
    vm: CaptureViewModel,
    overlayTick: Int,
    hasCameraPermission: Boolean,
    previewView: PreviewView,
    mirrorX: Boolean,
    importing: Boolean,
    item: String,
    walk: WalkCalibration,
    onWalkTap: (Offset, Size) -> Unit,
) {
    // 不用 remember 缓存：相机帧到位后要让 Compose 真的重排一次，
    // 否则系统栏内边距这类「首帧为 0」的值会一直停在 0。
    val frameBmp = vm.overlayBitmap
    if (frameBmp != null) {
        Image(
            bitmap = frameBmp.asImageBitmap(),
            contentDescription = "视频帧",
            contentScale = ContentScale.Fit,
            modifier = Modifier.fillMaxSize(),
        )
    } else if (hasCameraPermission) {
        // 给 AndroidView 一个非纯黑的底色：这样「容器被压扁成 0/极窄」和
        // 「有区域但没摄像头画面」能一眼区分——黑屏排查史里这两件事混淆过很久。
        AndroidView(
            factory = { previewView },
            modifier = Modifier
                .fillMaxSize()
                .background(VIEWPORT_DIAG_BG),
        )
    } else {
        Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
            Text("需要相机权限才能拍摄", color = Color.White, style = TypeTokens.Body)
        }
    }

    // 骨架叠加（overlayTick 变化时重画）
    val pts = remember(overlayTick) { vm.overlayPoints }
    PoseOverlay(
        points = pts,
        srcWidth = vm.overlayWidth,
        srcHeight = vm.overlayHeight,
        modifier = Modifier.fillMaxSize(),
        mirrorX = mirrorX,
    )

    // 步速标线：点两下定义两条地面线
    if (item == "walk" && !importing) {
        val latestTap by rememberUpdatedState(onWalkTap)
        Canvas(
            Modifier
                .fillMaxSize()
                .pointerInput(Unit) {
                    // PointerInputScope.size 就是这块 Canvas 的像素尺寸，
                    // 正好是标线坐标所在的那个坐标系，不必再从绘制回调里往外传。
                    detectTapGestures(onTap = { latestTap(it, Size(size.width.toFloat(), size.height.toFloat())) })
                }
        ) {
            val markers = walk.project(size, vm.overlayWidth, vm.overlayHeight)
            markers.forEachIndexed { i, p ->
                val color = if (i == 0) Color(0xFF29B6F6) else Color(0xFFFFA726)
                // 评分比较髋中点 x，标线必须竖直贯穿画面。
                drawLine(
                    color = color,
                    start = Offset(p.x, 0f),
                    end = Offset(p.x, size.height),
                    strokeWidth = 6f,
                )
                drawCircle(color = color, radius = 16f, center = p)
                drawCircle(color = Color.White, radius = 8f, center = p)
            }
            if (markers.size == 2) {
                val a = markers[0]
                val b = markers[1]
                drawLine(
                    color = Color(0xFFB9F6CA),
                    start = a,
                    end = b,
                    strokeWidth = 4f,
                )
            }
        }
    }
}

// ─────────────────────────────────────────────────────────────
// 引导提示条
// ─────────────────────────────────────────────────────────────

@Composable
private fun GuidanceStrip(g: LiveGuide.Guidance) {
    val s = semantic
    val top = g.top
    val (bg, fg) = when (top.level) {
        LiveGuide.Level.OK -> Color(0xFF14301F) to s.overlayLine
        LiveGuide.Level.TIP -> Color(0xFF2E2410) to Color(0xFFFFC46B)
        LiveGuide.Level.BLOCK -> Color(0xFF331413) to Color(0xFFFF9A92)
    }
    Column(
        Modifier
            .fillMaxWidth()
            .padding(horizontal = Space.M, vertical = Space.XS)
            .background(bg, RoundedCornerShape(Radius.Chip))
            .padding(horizontal = Space.M, vertical = Space.M),
        verticalArrangement = Arrangement.spacedBy(Space.XS),
    ) {
        g.hints.forEachIndexed { i, h ->
            Row(verticalAlignment = Alignment.Top) {
                Box(
                    Modifier
                        .padding(top = 7.dp)
                        .size(8.dp)
                        .background(fg, CircleShape)
                )
                Spacer(Modifier.width(Space.S))
                Text(
                    h.text,
                    style = if (i == 0) TypeTokens.Body.copy(fontWeight = FontWeight.SemiBold) else TypeTokens.Caption,
                    color = if (i == 0) fg else fg.copy(alpha = 0.82f),
                )
            }
        }
        if (g.personFound) {
            Row(horizontalArrangement = Arrangement.spacedBy(Space.L)) {
                MiniStat("身体占画面", "${(g.bodyHeightRatio * 100).toInt()}%")
                MiniStat("朝向", LiveGuide.facingLabel(g.facingDeg))
                MiniStat("脚", "${g.footPx.toInt()}px")
            }
        }
    }
}

@Composable
private fun MiniStat(label: String, value: String) {
    Row {
        Text("$label ", style = TypeTokens.Caption, color = Color(0xFF8FA39D))
        Text(value, style = TypeTokens.Caption.copy(fontWeight = FontWeight.SemiBold), color = Color(0xFFD7E4DF))
    }
}

// ─────────────────────────────────────────────────────────────
// 步速标线（触屏友好版）
// ─────────────────────────────────────────────────────────────

/** 起终点按预览图横坐标标记，线距独立输入。 */
@Composable
private fun WalkCalibrationBar(
    walk: WalkCalibration,
    mirrorX: Boolean,
    cameraAvailable: Boolean,
    linesReady: Boolean,
    onReset: () -> Unit,
    onKnownDistance: (Double) -> Unit,
) {
    var distText by remember { mutableStateOf(walk.distanceM.toString()) }
    Column(
        Modifier
            .fillMaxWidth()
            .padding(horizontal = Space.M, vertical = Space.XS),
        verticalArrangement = Arrangement.spacedBy(Space.S),
    ) {
        Text(
            when {
                walk.distanceM !in 0.5..20.0 -> "请输入 0.5 至 20 米之间的实际线距。"
                !cameraAvailable -> "导入视频按画面比例估算起终点，请核对线距。"
                walk.points.isEmpty() -> if (mirrorX) "① 前置镜像：请点左侧起点，向右走" else "① 请点右侧起点，向左走"
                walk.points.size == 1 -> "② 再点一下「终点线」的地面位置"
                !linesReady -> "标线太近、方向相反或在画面外，请重新标记。"
                else -> "已标好起点和终点，请核对线距。"
            },
            style = TypeTokens.Caption,
            color = Color(0xFFD7E4DF),
        )
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(Space.S)) {
            Text("地面线距", style = TypeTokens.Caption, color = Color(0xFF8FA39D))
            androidx.compose.material3.OutlinedTextField(
                value = distText,
                onValueChange = { t ->
                    distText = t.filter { c -> c.isDigit() || c == '.' }.take(5)
                    onKnownDistance(distText.toDoubleOrNull() ?: 0.0)
                },
                singleLine = true,
                textStyle = TypeTokens.Body.copy(color = Color.White),
                modifier = Modifier
                    .width(96.dp)
                    .heightIn(min = Touch.Min),
                suffix = { Text("米", style = TypeTokens.Caption) },
            )
            if (cameraAvailable) TextButton(onClick = onReset, modifier = Modifier.heightIn(min = Touch.Min)) {
                Text("重新标记", style = TypeTokens.Label, color = Color(0xFF8FD9D0))
            }
        }
    }
}

data class WalkCalibration(
    // 只保存取景画面内的相对位置。计时环、引导文字或控制区变化时画布会重新布局。
    val points: List<Offset> = emptyList(),
    val distanceM: Double = 4.0,
) {
    private fun viewport(canvas: Size, srcW: Int, srcH: Int): androidx.compose.ui.geometry.Rect? {
        if (srcW <= 0 || srcH <= 0 || canvas.width <= 0f || canvas.height <= 0f) return null
        val scale = minOf(canvas.width / srcW, canvas.height / srcH)
        val w = srcW * scale
        val h = srcH * scale
        val left = (canvas.width - w) / 2f
        val top = (canvas.height - h) / 2f
        return androidx.compose.ui.geometry.Rect(left, top, left + w, top + h)
    }

    fun tap(p: Offset, canvas: Size, srcW: Int, srcH: Int): WalkCalibration {
        val view = viewport(canvas, srcW, srcH) ?: return this
        val x = (p.x - view.left) / view.width
        val y = (p.y - view.top) / view.height
        if (x !in 0f..1f || y !in 0f..1f) return this
        val point = Offset(x, y)
        return copy(points = if (points.size >= 2) listOf(point) else points + point)
    }

    fun project(canvas: Size, srcW: Int, srcH: Int): List<Offset> {
        val view = viewport(canvas, srcW, srcH) ?: return emptyList()
        return points.map { Offset(view.left + it.x * view.width, view.top + it.y * view.height) }
    }

    fun withDistance(d: Double): WalkCalibration = copy(distanceM = d)

    // 前置摄像头只有显示层镜像，评分用未镜像的原图。
    fun toNormX(mirrorX: Boolean = false): Pair<Float, Float>? {
        if (points.size != 2) return null
        fun sourceX(p: Offset) = if (mirrorX) 1f - p.x else p.x
        return sourceX(points[0]) to sourceX(points[1])
    }
}

// ─────────────────────────────────────────────────────────────
// 调试面板（原采集调试页的信息收纳）
// ─────────────────────────────────────────────────────────────

@Composable
private fun DebugPanel(state: CaptureViewModel.UiState, constrained: Boolean) {
    Column(
        Modifier
            .fillMaxWidth()
            .background(Color(0xFF1B2B26), RoundedCornerShape(12.dp))
            .padding(Space.M),
        verticalArrangement = Arrangement.spacedBy(Space.XS),
    ) {
        Row(horizontalArrangement = Arrangement.spacedBy(Space.L)) {
            MiniStat("FPS", if (state.importing) "—" else "%.1f".format(state.fps))
            MiniStat("人数", state.personCount.toString())
            MiniStat("置信度", "%.2f".format(state.avgConfidence))
            MiniStat("delegate", state.delegate)
        }
        Text(
            "帧 ${state.framesTotal}（检出 ${state.framesDetected}）",
            style = TypeTokens.Caption,
            color = Color(0xFF8FA39D),
        )
        Text(if (constrained) "轻量模式 · 仅存 JSONL · 导入最长边 1280" else "标准模式 · JSONL 和 CSV",
            style = TypeTokens.Caption, color = Color(0xFFD7E4DF))
        // 只展示当前采集结果。
        state.lastSummary?.let { s ->
            Text("关键点帧数：${s.frames}（检出 ${s.detected}，${"%.1f".format(s.detectRate * 100)}%）", style = TypeTokens.Caption, color = Color(0xFFD7E4DF))
            Text("时长：${"%.2f".format(s.durationSec)} 秒", style = TypeTokens.Caption, color = Color(0xFFD7E4DF))
            Text("JSONL：${s.jsonlPath}", style = TypeTokens.Caption, color = Color(0xFF90A4AE))
            Text("CSV：${s.csvPath}", style = TypeTokens.Caption, color = Color(0xFF90A4AE))
        }
        Text(
            "本页只产出关键点序列，打分在结果页。z 不存储：本项目只用 2D。",
            style = TypeTokens.Caption,
            color = Color(0xFF78909C),
        )
    }
}

// ─────────────────────────────────────────────────────────────
// 小件
// ─────────────────────────────────────────────────────────────

@Composable
private fun RoundIcon(
    vector: androidx.compose.ui.graphics.vector.ImageVector,
    label: String,
    onClick: () -> Unit,
) {
    Box(
        Modifier
            .size(Touch.IconButton)
            .clip(CircleShape)
            .background(Color(0x33000000))
            .clickable(onClick = onClick)
            .semantics { contentDescription = label },
        contentAlignment = Alignment.Center,
    ) {
        ImageVectorIcon(vector, tint = Color.White, size = 24.dp)
    }
}

@Composable
private fun ImageVectorIcon(
    vector: androidx.compose.ui.graphics.vector.ImageVector,
    tint: Color = Color.White,
    size: androidx.compose.ui.unit.Dp = 24.dp,
) {
    androidx.compose.material3.Icon(
        imageVector = vector,
        contentDescription = null,
        tint = tint,
        modifier = Modifier.size(size),
    )
}

/** 状态文案去掉英文/技术词，只留人能读的那半句。 */
private fun terse(s: String): String {
    val t = s.trim()
    if (t.isEmpty()) return "准备就绪"
    return if (t.length > 60) t.take(60) + "…" else t
}

/** 平衡项：按总时长推算当前是第几个姿势（每个 10 秒）。 */
private fun balancePhaseIndex(elapsedSec: Double, phases: List<CaptureSpec.Phase>): Int {
    if (phases.isEmpty()) return 0
    var t = elapsedSec
    for ((i, p) in phases.withIndex()) {
        if (t < p.seconds) return i
        t -= p.seconds
    }
    return phases.lastIndex
}
