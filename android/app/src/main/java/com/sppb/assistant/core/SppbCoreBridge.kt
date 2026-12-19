package com.sppb.assistant.core

import android.content.Context
import android.util.Log
import com.chaquo.python.PyObject
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import com.sppb.assistant.data.CaptureArtifact
import org.json.JSONObject

/**
 * 调用 APK 内置 Python 的 `sppb_bridge`，落回核心层的真实分数。
 *
 * ## 为什么走 Chaquopy
 * `sppb_core/`（2161 行）是 PC 版与安卓共用的评分算法，只依赖 numpy 与标准库。
 * 用 Kotlin 重写约 1800 行、且难以保证 `np.percentile` 插值语义与 float64 末位
 * 行为逐位一致 —— 阈值附近会出现「差一点点就翻转」的假不一致。
 * 使用 Chaquopy 直接运行共用源码。Android 采用时间自适应入口，NumPy 版本可不同。
 *
 * 代价：每个 ABI 各带一份 Python 解释器 + numpy，包体明显变大
 *（见 `build.gradle.kts` 的 abiFilters 注释与 `docs/DELIVERY.md`）。
 *
 * ## 线程
 * [analyze] 是阻塞调用（numpy 向量运算，几百毫秒到数秒），**必须**在
 * `Dispatchers.IO` 里调。本类不做线程切换，由调用方负责。
 *
 * ## 失败语义
 * 任何异常都转成 [BridgeResult.Failure]，绝不把 Python 异常栈直接抛给 UI。
 * Python 侧顶层也有 try/except 兜底，所以这里通常拿到的是
 * `{"ok": false, "error": "..."}` 这样的结构化失败，而不是抛异常。
 */
object SppbCoreBridge {

    private const val TAG = "SppbCoreBridge"
    private const val MODULE = "sppb_bridge"

    /** Python 解释器只初始化一次；多线程并发调用由 Chaquopy 内部保证安全。 */
    @Volatile
    private var started = false

    /** 失败原因。用 sealed 让调用方必须显式处理两种情况。 */
    sealed interface BridgeResult {
        /** [json] 是 Python 返回的原始 JSON，结构与 `sppb_core.summary.SPPBReport.as_dict()` 一致。 */
        data class Success(val json: String) : BridgeResult

        /** [message] 是给人看的一句话；[detail] 是原始异常，只用于日志。 */
        data class Failure(val message: String, val detail: String? = null) : BridgeResult
    }

    /** 懒加载 Python 模块；失败时抛 IllegalStateException（由 [analyze] 捕获转 Failure）。 */
    private fun module(context: Context): PyObject {
        if (!started) {
            synchronized(this) {
                if (!started) {
                    if (!Python.isStarted()) {
                        Python.start(AndroidPlatform(context))
                    }
                    started = true
                }
            }
        }
        val py = Python.getInstance()
        return py.getModule(MODULE)
    }

    /**
     * 分析一次评估的全部录制。
     *
     * @param context 任意 Context（内部只用 applicationContext 级别的能力）
     * @param captures item → 采集产物。键必须是 `sts` / `balance` / `walk`。
     * @param subject 受试者标识（编号优先，其次姓名），原样写进报告
     * @return 成功时给出 `sppb_bridge.analyze()` 的 JSON 原文
     */
    fun analyze(
        context: Context,
        captures: Map<String, CaptureArtifact>,
        subject: String,
    ): BridgeResult {
        if (captures.isEmpty()) {
            return BridgeResult.Failure("没有采集到任何片段，无法评分")
        }

        // 只把 Python 需要的路径传过去；其余统计（帧数、检出数）Python 自己从 JSONL 数，
        // 避免两边各算一遍出现分歧。
        val paths = JSONObject()
        for ((kind, artifact) in captures) {
            paths.put(kind, artifact.jsonlPath)
        }

        // 步速标线：三个值都可能没有（用户没在拍摄页上标）。
        // 负数 = 没标定，Python 侧会退回按画面宽度比例的兜底线，
        // 并把「没有标定」写进报告 notes，不让人误以为是精确测量。
        val walk = captures["walk"]
        val walkDist = walk?.walkDistM ?: 0.0
        val walkA = walk?.walkPointA?.toDouble() ?: -1.0
        val walkB = walk?.walkPointB?.toDouble() ?: -1.0

        return try {
            val out = module(context).callAttr(
                "analyze",
                paths.toString(),
                subject,
                walkDist.toDouble(),
                walkA,
                walkB,
            ).toString()

            val obj = runCatching { JSONObject(out) }.getOrNull()
                ?: return BridgeResult.Failure("Python 返回的内容不是 JSON", out.take(500))

            if (obj.optBoolean("ok", false)) {
                val report = obj.optJSONObject("report")
                if (report == null) {
                    BridgeResult.Failure("Python 报告里没有 report 字段", out.take(500))
                } else {
                    Log.i(TAG, "analyze 成功：items=${report.optJSONArray("items")?.length() ?: 0}")
                    BridgeResult.Success(out)
                }
            } else {
                val msg = obj.optString("error", "").ifBlank { "评分失败，原因未知" }
                Log.w(TAG, "analyze 失败：$msg")
                BridgeResult.Failure(msg, obj.optString("traceback", "").takeIf { it.isNotBlank() })
            }
        } catch (t: Throwable) {
            // Chaquopy 起不来、numpy 缺失、模块导入失败都会走这里
            Log.e(TAG, "调用 Python 失败", t)
            BridgeResult.Failure(
                "评分引擎调用失败：${t.message ?: t.javaClass.simpleName}",
                Log.getStackTraceString(t),
            )
        }
    }

    /**
     * 自检：确认 APK 里的 Python 与 sppb_core 都活着。给「关于」页或调试面板用。
     * 返回形如 `{"python":"3.12.14","core":"1.0.0",...}` 的 JSON，失败时返回 null。
     */
    fun selfCheck(context: Context): String? = try {
        module(context).callAttr("version").toString()
    } catch (t: Throwable) {
        Log.e(TAG, "自检失败", t)
        null
    }
}
