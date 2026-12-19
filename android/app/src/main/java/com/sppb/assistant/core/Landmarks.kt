package com.sppb.assistant.core

import org.json.JSONObject

/**
 * 关键点数据契约 —— 与 PC 版 `sppb_core/landmarks.py` 逐项对齐。
 *
 * 对齐要点（照抄 PC 版 docstring，不做"顺手优化"）：
 *  - 33 个点，编号即 MediaPipe PoseLandmarker / BlazePose 顺序；
 *  - x / y 是**相对该帧图像宽高**的归一化坐标，原点左上、y 向下；
 *  - **取值可以超出 [0, 1]**（关键点掉到画面外时会出现 1.05、1.2 这类值），
 *    下游必须自己判断合理性，不能假设 0 <= v <= 1；
 *  - visibility 0~1。
 *
 * **z 不可信**：单目估出的 z 是相对量，没有绝对尺度、抖动远大于 x/y。
 * 本项目只使用 2D (x, y)，z 一律不参与任何判定与计分。
 * 因此本文件**没有 z 字段**，转换时也刻意不读 MediaPipe 的 z()。
 */
object LandmarkIndex {
    const val NOSE = 0
    const val L_SHOULDER = 11
    const val R_SHOULDER = 12
    const val L_ELBOW = 13
    const val R_ELBOW = 14
    const val L_WRIST = 15
    const val R_WRIST = 16
    const val L_HIP = 23
    const val R_HIP = 24
    const val L_KNEE = 25
    const val R_KNEE = 26
    const val L_ANKLE = 27
    const val R_ANKLE = 28
    const val L_HEEL = 29
    const val R_HEEL = 30
    const val L_FOOT_INDEX = 31
    const val R_FOOT_INDEX = 32

    const val NUM_LANDMARKS = 33

    /** 脚部「取最低点」候选点，对应 PC 版 FOOT_ALL。 */
    val FOOT_ALL = intArrayOf(L_ANKLE, R_ANKLE, L_HEEL, R_HEEL, L_FOOT_INDEX, R_FOOT_INDEX)
    val FOOT_LEFT = intArrayOf(L_ANKLE, L_HEEL, L_FOOT_INDEX)
    val FOOT_RIGHT = intArrayOf(R_ANKLE, R_HEEL, R_FOOT_INDEX)

    /** count_sts.py:28 —— 归一化 y 超过这个值视为检测器抽风。 */
    const val HIP_Y_VALID_MAX = 1.05

    /** 33 点骨架连线表，照抄 live_pose.py:20-28。 */
    val CONNECTIONS = arrayOf(
        intArrayOf(0, 1), intArrayOf(1, 2), intArrayOf(2, 3), intArrayOf(3, 7),
        intArrayOf(0, 4), intArrayOf(4, 5), intArrayOf(5, 6), intArrayOf(6, 8),
        intArrayOf(9, 10),
        intArrayOf(11, 12), intArrayOf(11, 13), intArrayOf(13, 15), intArrayOf(15, 17),
        intArrayOf(15, 19), intArrayOf(17, 19),
        intArrayOf(12, 14), intArrayOf(14, 16), intArrayOf(16, 18), intArrayOf(16, 20),
        intArrayOf(18, 20),
        intArrayOf(11, 23), intArrayOf(12, 24), intArrayOf(23, 24),
        intArrayOf(23, 25), intArrayOf(25, 27), intArrayOf(27, 29), intArrayOf(29, 31),
        intArrayOf(27, 31),
        intArrayOf(24, 26), intArrayOf(26, 28), intArrayOf(28, 30), intArrayOf(30, 32),
        intArrayOf(28, 32),
    )

    /** live_pose.py:35-44 —— visibility < 0.5 的连线不画。 */
    const val VIS_DRAW_TH = 0.5f
}

/** 单个关键点：归一化 2D 坐标 + 可见度（无 z，见文件头说明）。 */
data class Landmark(val x: Float, val y: Float, val visibility: Float = 1f) {
    /** 换算成像素坐标（对应 PC 版 Landmark.scaled）。 */
    fun scaled(w: Int, h: Int): Pair<Float, Float> = x * w to y * h
}

/**
 * 一帧的检测结果。
 *
 * @param frame 帧序号（从 0 起，按采集顺序递增）
 * @param t     时间戳，秒
 * @param width/height 送进检测器的**已转正**图像宽高（关键点归一化的分母）
 * @param points 检出时 33 个点；未检出时为 null（对应 PC CSV 的"整行留空"）
 */
data class PoseFrame(
    val frame: Int,
    val t: Double,
    val width: Int,
    val height: Int,
    val points: List<Landmark>?,
) {
    val detected: Boolean get() = points != null

    /** 髋部中点归一化 y；左右髋都需在 (0, HIP_Y_VALID_MAX) 内，否则 null。 */
    val hipMidY: Double?
        get() {
            val p = points ?: return null
            val lh = p[LandmarkIndex.L_HIP].y
            val rh = p[LandmarkIndex.R_HIP].y
            return if (lh > 0f && lh < LandmarkIndex.HIP_Y_VALID_MAX &&
                rh > 0f && rh < LandmarkIndex.HIP_Y_VALID_MAX
            ) (lh + rh) / 2.0 else null
        }
}

/** 序列化为 JSON 的行格式 —— 与 PC CSV 契约同字段名。 */
object KeypointJson {

    const val FORMAT_VERSION = "sppb-keypoints/1"

    /**
     * 一行 JSONL。
     *
     * 字段名与 analyze_video.py 的 CSV 表头一一对应：
     *   frame, t, w, h, p0_x, p0_y, p0_v, ..., p32_x, p32_y, p32_v
     * 未检出帧只写 frame / t / w / h（其余字段缺失，语义同 PC 的"整行留空"）。
     *
     * 数值精度与 PC 一致：x/y 保留 5 位小数，v 保留 3 位小数。
     */
    fun toJsonLine(f: PoseFrame): String {
        val o = JSONObject()
        o.put("frame", f.frame)
        o.put("t", round(f.t, 3))
        o.put("w", f.width)
        o.put("h", f.height)
        o.put("detected", f.detected)
        val pts = f.points
        if (pts != null) {
            for (i in 0 until LandmarkIndex.NUM_LANDMARKS) {
                val p = pts[i]
                o.put("p${i}_x", round(p.x.toDouble(), 5))
                o.put("p${i}_y", round(p.y.toDouble(), 5))
                o.put("p${i}_v", round(p.visibility.toDouble(), 3))
            }
        }
        return o.toString()
    }

    /** 采集文件第一行的元信息（JSONL 每行自解释，元信息单独一行）。 */
    fun header(source: String, model: String, delegate: String, fpsHint: Double): String {
        val o = JSONObject()
        o.put("format", FORMAT_VERSION)
        o.put("source", source)
        o.put("model", model)
        o.put("delegate", delegate)
        o.put("num_landmarks", LandmarkIndex.NUM_LANDMARKS)
        o.put("coord", "normalized-2d, origin=top-left, may exceed [0,1]")
        o.put("z", "not stored: monocular z is unreliable, project uses 2D only")
        o.put("fps_hint", round(fpsHint, 3))
        return o.toString()
    }

    /** 反序列化一行（调试 / 后续接 Python 核心模块时用）。 */
    fun fromJsonLine(line: String): PoseFrame? {
        val o = try { JSONObject(line) } catch (e: Exception) { return null }
        if (!o.has("frame") || !o.has("t")) return null
        val frame = o.optInt("frame", -1)
        val t = o.optDouble("t", Double.NaN)
        if (frame < 0 || t.isNaN()) return null
        val w = o.optInt("w", 0)
        val h = o.optInt("h", 0)
        if (!o.optBoolean("detected", false)) return PoseFrame(frame, t, w, h, null)
        val pts = ArrayList<Landmark>(LandmarkIndex.NUM_LANDMARKS)
        for (i in 0 until LandmarkIndex.NUM_LANDMARKS) {
            if (!o.has("p${i}_x")) return null
            pts.add(
                Landmark(
                    o.optDouble("p${i}_x", 0.0).toFloat(),
                    o.optDouble("p${i}_y", 0.0).toFloat(),
                    o.optDouble("p${i}_v", 1.0).toFloat(),
                )
            )
        }
        return PoseFrame(frame, t, w, h, pts)
    }

    private fun round(v: Double, digits: Int): Double {
        var f = 1.0
        repeat(digits) { f *= 10.0 }
        return Math.round(v * f) / f
    }
}

/** 与 analyze_video.py 表头完全一致的 CSV（方便直接喂给 PC 版算法做一致性比对）。 */
object KeypointCsv {
    fun header(): String {
        val sb = StringBuilder("frame,t")
        for (i in 0 until LandmarkIndex.NUM_LANDMARKS) sb.append(",p${i}_x,p${i}_y,p${i}_v")
        sb.append(",elbow_l,elbow_r,knee_l,knee_r,hip_l,hip_r")
        return sb.toString()
    }

    /** 角度列与 analyze_video.calc_angle 同式（只 2D）；三点退化时留空。 */
    fun row(f: PoseFrame): String {
        val sb = StringBuilder()
        sb.append(f.frame).append(',').append(trim(f.t, 3))
        val pts = f.points
        if (pts == null) {
            repeat(LandmarkIndex.NUM_LANDMARKS * 3 + 6) { sb.append(',') }
            return sb.toString()
        }
        for (p in pts) {
            sb.append(',').append(trim(p.x.toDouble(), 5))
                .append(',').append(trim(p.y.toDouble(), 5))
                .append(',').append(trim(p.visibility.toDouble(), 3))
        }
        val px = FloatArray(LandmarkIndex.NUM_LANDMARKS)
        val py = FloatArray(LandmarkIndex.NUM_LANDMARKS)
        for (i in pts.indices) {
            px[i] = pts[i].x * f.width
            py[i] = pts[i].y * f.height
        }
        val pairs = arrayOf(
            intArrayOf(11, 13, 15), intArrayOf(12, 14, 16),
            intArrayOf(23, 25, 27), intArrayOf(24, 26, 28),
            intArrayOf(11, 23, 25), intArrayOf(12, 24, 26),
        )
        for ((i, p) in pairs.withIndex()) {
            val a = angle3(px[p[0]], py[p[0]], px[p[1]], py[p[1]], px[p[2]], py[p[2]])
            sb.append(',')
            if (!a.isNaN()) sb.append(trim(a, 2))
        }
        return sb.toString()
    }

    /** 与 sppb_core.landmarks.angle3 同式：DEGENERATE_LEN = 1e-6，否则 acos 裁剪到 [-1,1]。 */
    fun angle3(ax: Float, ay: Float, bx: Float, by: Float, cx: Float, cy: Float): Double {
        val bax = (ax - bx).toDouble(); val bay = (ay - by).toDouble()
        val bcx = (cx - bx).toDouble(); val bcy = (cy - by).toDouble()
        val den = Math.hypot(bax, bay) * Math.hypot(bcx, bcy)
        if (den < 1e-6) return Double.NaN
        val cos = ((bax * bcx + bay * bcy) / den).coerceIn(-1.0, 1.0)
        return Math.toDegrees(Math.acos(cos))
    }

    private fun trim(v: Double, digits: Int): String {
        var f = 1.0
        repeat(digits) { f *= 10.0 }
        val r = Math.round(v * f) / f
        return if (r == r.toLong().toDouble()) r.toLong().toString() else r.toString()
    }
}
