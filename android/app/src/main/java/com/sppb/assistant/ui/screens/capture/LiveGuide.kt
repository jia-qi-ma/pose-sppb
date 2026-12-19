package com.sppb.assistant.ui.screens.capture

import com.sppb.assistant.core.Landmark
import com.sppb.assistant.core.LandmarkIndex
import kotlin.math.abs
import kotlin.math.atan2
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min

/**
 * 拍摄时的实时引导。**纯数学 + 纯数据**，不依赖 Android，可单测。
 *
 * 输入：一帧的关键点（`List<Landmark>?`，y 已归一化到 0..1）
 * 输出：[Guidance] —— 用户看到的两三行提示 + 计时环要用的状态。
 *
 * 五条判断（都按「温和、可执行」包装成文案）：
 *  1. 人是否完整入画（脚/头有没有被切断）；
 *  2. 距离：以画面中人体高度占比估算远近；
 *  3. 角度：肩宽 / 髋宽 与 躯干长度的比例，判断正面 / 侧面 / 斜 30 度；
 *  4. 脚是否拍清（平衡用）：以脚的像素跨度估算；
 *  5. 关键点可信度（可见性均值）。
 *
 * 已知限制：单目 2D 关键点做不了精确测距，这里的「距离合适」是**构图判断**，
 * 不是测量学结论；文案里用「离得有点近」而不是「2.7 米」。
 */
object LiveGuide {

    /** 目标：人体高度占画面高度的比例（全身入镜）。 */
    private const val BODY_H_MIN = 0.55f
    private const val BODY_H_MAX = 0.92f

    /** 双脚总跨度（像素）低于这个数就说明脚拍小了。 */
    const val FOOT_PX_MIN = 80f

    /** 可见性低于这个值的关键点不参与判断。 */
    private const val VIS_OK = 0.5f

    private const val L_EYE = 2
    private const val R_EAR = 8

    /** 测量结果。 */
    data class Measures(
        val bodyHeightRatio: Float,      // 人体高度 / 画面高度
        val headY: Float,                // 头顶（鼻子）y，越小越靠上
        val footY: Float,                // 最低脚部 y
        val footSpanPx: Float,           // 双脚在画面里的横向跨度（像素）
        val shoulderWidthPx: Float,
        val hipWidthPx: Float,
        val torsoPx: Float,
        val trunkLeanFromVerticalDeg: Float,
        val ankleVis: Float,
        val peakVis: Float,
    ) {
        /** 由正视/侧视比例推断「身体相对镜头转了多少度」。0 = 正对，90 = 完全侧面。 */
        fun facingDeg(): Float {
            if (torsoPx <= 1f) return 0f
            val shoulderRatio = shoulderWidthPx / torsoPx
            val hipRatio = hipWidthPx / torsoPx
            // 正对：肩宽/躯干 ≈ 0.85~1.1；侧对：≈ 0.15~0.35。取两者较大值更稳。
            val r = max(shoulderRatio, hipRatio)
            val deg = (1f - r / 1.0f).coerceIn(0f, 1f) * 90f
            return deg
        }
    }

    fun measure(points: List<Landmark>?, width: Int, height: Int): Measures? {
        if (points == null || points.size < LandmarkIndex.NUM_LANDMARKS || width <= 0 || height <= 0) return null
        val vis = { i: Int -> points[i].visibility }

        // 人体上下界：鼻子（最低兜底到眼睛/耳）到最低脚部点
        val headIdx = listOf(LandmarkIndex.NOSE, L_EYE, R_EAR).firstOrNull { vis(it) >= VIS_OK } ?: return null
        val footIdx = LandmarkIndex.FOOT_ALL.filter { vis(it) >= VIS_OK }
        if (footIdx.isEmpty() && vis(LandmarkIndex.L_ANKLE) < VIS_OK && vis(LandmarkIndex.R_ANKLE) < VIS_OK) return null

        val topY = points[headIdx].y
        val bottomY = (footIdx.ifEmpty {
            listOf(LandmarkIndex.L_ANKLE, LandmarkIndex.R_ANKLE)
        }).maxOf { points[it].y }

        val bodyH = (bottomY - topY).coerceAtLeast(0.001f)
        val torso = hypot(
            points[LandmarkIndex.L_SHOULDER].x - points[LandmarkIndex.L_HIP].x,
            points[LandmarkIndex.L_SHOULDER].y - points[LandmarkIndex.L_HIP].y,
        )

        val lFoot = points[LandmarkIndex.L_FOOT_INDEX]
        val rFoot = points[LandmarkIndex.R_FOOT_INDEX]
        val lHeel = points[LandmarkIndex.L_HEEL]
        val rHeel = points[LandmarkIndex.R_HEEL]
        // 脚跨度：左右脚最外侧点的距离（像素）。侧拍时前后脚会沿 x 拉开。
        val footSpanNorm = if (vis(LandmarkIndex.L_FOOT_INDEX) >= VIS_OK && vis(LandmarkIndex.R_FOOT_INDEX) >= VIS_OK) {
            hypot(lFoot.x - rFoot.x, lFoot.y - rFoot.y)
        } else {
            hypot(lHeel.x - rHeel.x, lHeel.y - rHeel.y)
        }

        val shoulderW = abs(points[LandmarkIndex.L_SHOULDER].x - points[LandmarkIndex.R_SHOULDER].x)
        val hipW = abs(points[LandmarkIndex.L_HIP].x - points[LandmarkIndex.R_HIP].x)
        val lean = Math.toDegrees(
            atan2(
                (points[LandmarkIndex.L_HIP].x - points[LandmarkIndex.L_SHOULDER].x).toDouble(),
                (points[LandmarkIndex.L_HIP].y - points[LandmarkIndex.L_SHOULDER].y).toDouble(),
            )
        ).toFloat().let { abs(it) }

        val keyIdx = listOf(
            LandmarkIndex.L_SHOULDER, LandmarkIndex.R_SHOULDER,
            LandmarkIndex.L_HIP, LandmarkIndex.R_HIP,
            LandmarkIndex.L_KNEE, LandmarkIndex.R_KNEE,
            LandmarkIndex.L_ANKLE, LandmarkIndex.R_ANKLE,
        )
        val avgVis = keyIdx.map { vis(it) }.average().toFloat()

        return Measures(
            bodyHeightRatio = bodyH,

            headY = topY,
            footY = bottomY,
            footSpanPx = footSpanNorm * max(width, height).toFloat(),
            shoulderWidthPx = shoulderW * width,
            hipWidthPx = hipW * width,
            torsoPx = torso * height,
            trunkLeanFromVerticalDeg = lean,
            ankleVis = min(vis(LandmarkIndex.L_ANKLE), vis(LandmarkIndex.R_ANKLE)),
            peakVis = avgVis,
        )
    }

    enum class Level { OK, TIP, BLOCK }

    data class Hint(val text: String, val level: Level)

    data class Guidance(
        val hints: List<Hint>,
        val personFound: Boolean,
        val bodyHeightRatio: Float,
        val facingDeg: Float,
        val footPx: Float,
        /** 平衡项：当前是否检测到「站住了」（躯干基本不动 + 脚都可见） */
        val steady: Boolean,
        val confidence: Float,
    ) {
        val top: Hint get() = hints.firstOrNull() ?: Hint("", Level.OK)
        val hasBlocker: Boolean get() = hints.any { it.level == Level.BLOCK }
    }

    /**
     * @param item 当前测的项（sts / balance / walk）
     * @param walkLinesReady 步速标线是否已经标定
     */
    fun evaluate(
        points: List<Landmark>?,
        width: Int,
        height: Int,
        item: String,
        walkLinesReady: Boolean = true,
        prevSteady: Boolean = false,
    ): Guidance {
        val m = measure(points, width, height)
        if (m == null) {
            return Guidance(
                hints = listOf(
                    Hint("还没有找到人，请让头部和双脚都进入画面。", Level.BLOCK),
                ),
                personFound = false,
                bodyHeightRatio = 0f,
                facingDeg = 0f,
                footPx = 0f,
                steady = false,
                confidence = 0f,
            )
        }

        val hints = mutableListOf<Hint>()

        // 1) 完整入画
        if (m.headY < 0.04f) hints += Hint("头顶快出画面了，请把手机稍微往上抬一点。", Level.BLOCK)
        if (m.footY > 0.97f) hints += Hint("脚被画面切掉了，请往后退一点，或把手机往下压一点。", Level.BLOCK)

        // 2) 距离 / 大小
        if (m.bodyHeightRatio < BODY_H_MIN) {
            hints += Hint("人有点小，请走近一些，让全身占到画面的一大半。", Level.TIP)
        } else if (m.bodyHeightRatio > BODY_H_MAX) {
            hints += Hint("离得太近了，请往后退一点，保证全身都在画面里。", Level.TIP)
        }

        // 3) 角度
        val facing = m.facingDeg()
        if (item == "sts") {
            if (facing > 35f) hints += Hint("现在偏侧面了，请转到受试者正前方来拍。", Level.TIP)
        } else if (item == "balance") {
            if (facing < 25f) hints += Hint("现在是正对着拍，看不清前后脚。请挪到侧面偏 30 度的位置。", Level.BLOCK)
            else if (facing > 75f) hints += Hint("太侧了，会看不清身体。稍微往回转到偏 30 度左右。", Level.TIP)
        }

        // 4) 脚
        if (item == "balance" && m.footSpanPx < FOOT_PX_MIN) {
            hints += Hint("脚拍得偏小，请把镜头压低一些、靠近一点，让鞋看得更清楚。", Level.TIP)
        }

        // 5) 关键点质量
        if (m.peakVis < 0.6f) hints += Hint("光线偏暗或背影太杂乱，画面里有点看不清，找个亮一点的地方会更稳。", Level.TIP)

        // 6) 步速标线
        if (item == "walk" && !walkLinesReady) {
            hints += Hint("请在预览画面内依次标记起点和终点。", Level.BLOCK)
        }

        // 7) 都 OK 时给一条正向确认，让使用者知道可以开始了
        if (hints.isEmpty()) {
            hints += Hint(
                when (item) {
                    "sts" -> "全身已入镜，请确认椅子也在画面中。"
                    "balance" -> "拍摄角度合适，双脚清晰可见。"
                    else -> "已检测到人，请确认整个步行区域都在画面中。"
                },
                Level.OK,
            )
        }

        return Guidance(
            hints = hints.sortedByDescending { it.level == Level.BLOCK }.take(3),
            personFound = true,
            bodyHeightRatio = m.bodyHeightRatio,
            facingDeg = facing,
            footPx = m.footSpanPx,
            steady = prevSteady,
            confidence = m.peakVis,
        )
    }

    /** 给界面显示用的角度短标签。 */
    fun facingLabel(deg: Float): String = when {
        deg < 20f -> "正面"
        deg < 45f -> "斜 ${deg.toInt()}°"
        deg < 70f -> "侧偏 ${deg.toInt()}°"
        else -> "接近侧面"
    }
}
