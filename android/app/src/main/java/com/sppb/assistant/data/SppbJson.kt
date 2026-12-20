package com.sppb.assistant.data

import org.json.JSONArray
import org.json.JSONObject

/**
 * `sppb_core.summary.SPPBReport.as_dict()` 的解析器 —— **接真数据的唯一入口**。
 *
 * 容错口径：
 *  - 缺字段 → 用默认值，不抛异常（宁可少显示，也不能白屏）；
 *  - `"NaN"` / `"Infinity"` / `"-Infinity"` → `null`（核心层的非有限数序列化约定）；
 *  - `items` 既接受数组（核心层现状），也接受对象（万一将来改成 map）。
 */
object SppbJson {

    /** 只对新评分严格校验，读取旧存档仍使用兼容的 parseReport。 */
    fun parseAnalysis(raw: String, captured: Set<String>): SppbReportDto {
        val node = JSONObject(raw).optJSONObject("report") ?: error("评分引擎没有返回报告。")
        val report = parseReport(node)
        val scored = report.items.filter { it.scored }
        require(scored.isNotEmpty()) { "没有可计分的项目，请检查拍摄内容后重试。" }
        val keys = scored.map { it.item }.toSet()
        require(keys.size == scored.size && report.items.distinctBy { it.item }.size == report.items.size &&
            keys == report.testedItems.toSet() && keys.size == report.testedItems.size &&
            scored.all { it.item in captured && it.item in ITEM_ORDER && it.score != null && it.score in 0..4 && it.max == 4 } &&
            report.total == scored.sumOf { requireNotNull(it.score) } && report.full == scored.size * 4
        ) { "评分结果与采集项目不一致，未写入历史。请重试。" }
        return report
    }

    fun parseReport(raw: String): SppbReportDto = parseReport(JSONObject(raw))

    fun parseReport(o: JSONObject): SppbReportDto {
        val items = ArrayList<ItemOutcomeDto>()
        val itemsNode = o.opt("items")
        when (itemsNode) {
            is JSONArray -> for (i in 0 until itemsNode.length()) {
                itemsNode.optJSONObject(i)?.let { items += parseItem(it) }
            }
            is JSONObject -> for (key in itemsNode.keys()) {
                itemsNode.optJSONObject(key)?.let {
                    items += parseItem(it, fallbackItem = key)
                }
            }
        }

        val quality = LinkedHashMap<String, QualityDto>()
        o.optJSONObject("quality")?.let { q ->
            for (k in q.keys()) q.optJSONObject(k)?.let { quality[k] = parseQuality(k, it) }
        }

        val tested = ArrayList<String>()
        o.optJSONArray("tested_items")?.let { arr ->
            for (i in 0 until arr.length()) arr.optString(i).takeIf { it.isNotBlank() }?.let { tested += it }
        }

        val notes = ArrayList<String>()
        o.optJSONArray("notes")?.let { arr ->
            for (i in 0 until arr.length()) arr.optString(i).takeIf { it.isNotBlank() }?.let { notes += it }
        }

        return SppbReportDto(
            subject = o.optString("subject", ""),
            createdAt = o.optString("created_at", ""),
            total = o.optInt("total", items.filter { it.scored }.sumOf { it.score ?: 0 }),
            full = o.optInt("full", 4 * items.count { it.scored }),
            maxTheory = o.optInt("max_theory", 12),
            testedItems = if (tested.isNotEmpty()) tested
            else items.filter { it.scored }.map { it.item },
            items = items,
            quality = quality,
            notes = notes,
            stability = parseStability(o.optJSONObject("stability")),
        )
    }

    private fun parseItem(o: JSONObject, fallbackItem: String? = null): ItemOutcomeDto {
        val item = o.optString("item", fallbackItem ?: "")
        val scored = o.optBoolean("scored", o.has("score"))
        val detail = o.opt("detail")
        return ItemOutcomeDto(
            item = item,
            nameCn = itemName(item, o.optString("name_cn").takeUnless { o.isNull("name_cn") }),
            scored = scored,
            score = if (scored) o.optIntOrNull("score") else null,
            max = o.optIntOrNull("max"),
            error = if (scored) null else o.optString("error", "未知原因"),
            detailRaw = when (detail) {
                is JSONObject -> detail.toString()
                is String -> detail
                else -> null
            },
        )
    }

    private fun parseQuality(kind: String, o: JSONObject): QualityDto {
        val issues = ArrayList<String>()
        o.optJSONArray("issues")?.let { arr ->
            for (i in 0 until arr.length()) arr.optString(i).takeIf { it.isNotBlank() }?.let { issues += it }
        }
        val m = o.optJSONObject("metrics")
        return QualityDto(
            kind = o.optString("kind", kind),
            level = o.optString("level", ""),
            ok = o.optBoolean("ok", issues.isEmpty()),
            issues = issues,
            cycles = o.optIntOrNull("cycles") ?: m?.optIntOrNull("cycles"),
            detectRatio = m?.optDoubleOrNull("detect_ratio"),
            bodyH = m?.optDoubleOrNull("body_h"),
            footPx = m?.optDoubleOrNull("foot_px"),
            ankleVis = m?.optDoubleOrNull("ankle_vis"),
            fps = m?.optDoubleOrNull("fps") ?: o.optDoubleOrNull("fps"),
        )
    }

    private fun parseStability(o: JSONObject?): StabilityDto? {
        if (o == null) return null
        return StabilityDto(
            rmsX = o.optDoubleOrNull("rms_x") ?: o.optDoubleOrNull("sway_rms_x"),
            rmsY = o.optDoubleOrNull("rms_y") ?: o.optDoubleOrNull("sway_rms_y"),
            spanX = o.optDoubleOrNull("span_x") ?: o.optDoubleOrNull("sway_span_x"),
            spanY = o.optDoubleOrNull("span_y") ?: o.optDoubleOrNull("sway_span_y"),
            area = o.optDoubleOrNull("area") ?: o.optDoubleOrNull("sway_area"),
            steps = o.optIntOrNull("steps"),
        )
    }

    // ---- 三项 detail ----
    fun parseSts(raw: String?): StsDetailDto {
        if (raw.isNullOrBlank()) return StsDetailDto()
        val o = runCatching { JSONObject(raw) }.getOrNull() ?: return StsDetailDto()
        val repTimes = ArrayList<Double>()
        o.optJSONArray("rep_times")?.let { arr ->
            for (i in 0 until arr.length()) arr.optDoubleOrNull(i)?.let { repTimes += it }
        }
        // 第一次站直的时刻包含开拍后的准备时间，不是一次动作的耗时。
        val repSeconds = repTimes.zipWithNext { a, b -> b - a }
        return StsDetailDto(
            timing = o.optString("timing").takeIf { it.isNotBlank() },
            onset = o.optDoubleOrNull("onset"),
            upright = o.optDoubleOrNull("upright"),
            totalSeconds = o.optDoubleOrNull("total_seconds"),
            score = o.optIntOrNull("score"),
            standCount = o.optIntOrNull("stand_count"),
            repTimes = repTimes,
            repSeconds = repSeconds,
            fps = o.optDoubleOrNull("fps"),
        )
    }

    fun parseBalance(raw: String?): BalanceDetailDto {
        if (raw.isNullOrBlank()) return BalanceDetailDto()
        val o = runCatching { JSONObject(raw) }.getOrNull() ?: return BalanceDetailDto()
        val poses = ArrayList<BalancePoseDto>()
        o.optJSONArray("detail")?.let { arr ->
            for (i in 0 until arr.length()) {
                val p = arr.optJSONObject(i) ?: continue
                val pose = p.optString("pose", "")
                poses += BalancePoseDto(
                    pose = pose,
                    poseCn = p.optString("pose_cn", poseCn(pose)),
                    holdSeconds = p.optDoubleOrNull("hold_seconds"),
                    score = p.optIntOrNull("score"),
                    note = p.optString("note").takeUnless { p.isNull("note") },
                )
            }
        }
        // 口径对齐：sppb_core 的 balance detail 中 total_possible=3 表示「3 个姿势档」，
        // 而 SPPB 官方平衡项满分为 4 分（并排 +1、半足距 +1、全足距 +2）。
        // 这里只在安卓解析层统一换算为 4 分制，不改动 sppb_core 原始契约。
        val rawPossible = o.optIntOrNull("total_possible")
        val normalizedPossible = if (rawPossible == 3) 4 else (rawPossible ?: 4)
        return BalanceDetailDto(
            score = o.optIntOrNull("score"),
            totalPossible = normalizedPossible,
            poses = poses,
            fps = o.optDoubleOrNull("fps"),
        )
    }

    fun parseWalk(raw: String?): WalkDetailDto {
        if (raw.isNullOrBlank()) return WalkDetailDto()
        val o = runCatching { JSONObject(raw) }.getOrNull() ?: return WalkDetailDto()
        val l = o.optJSONObject("lines")
        return WalkDetailDto(
            duration = o.optDoubleOrNull("duration"),
            speed = o.optDoubleOrNull("speed"),
            score = o.optIntOrNull("score"),
            tFrom = o.optDoubleOrNull("t_from"),
            tTo = o.optDoubleOrNull("t_to"),
            frames = o.optIntOrNull("frames"),
            line = WalkLineDto(
                xFrom = l?.optDoubleOrNull("x_from") ?: 0.0,
                xTo = l?.optDoubleOrNull("x_to") ?: 0.0,
                distM = l?.optDoubleOrNull("dist_m") ?: 4.0,
            ),
        )
    }

    fun poseCn(pose: String): String = when (pose) {
        "feet-together" -> "并排"
        "semi-tandem" -> "半足距"
        "tandem" -> "全足距"
        else -> pose
    }

    // ---- 写回（本机历史存储用；接真数据时也靠它把 DTO 还原成 JSON）----
    fun toJson(r: SppbReportDto): JSONObject = JSONObject().apply {
        put("subject", r.subject)
        put("created_at", r.createdAt)
        put("total", r.total)
        put("full", r.full)
        put("max_theory", r.maxTheory)
        put("tested_items", JSONArray(r.testedItems))
        put("items", JSONArray().apply {
            for (it0 in r.items) put(JSONObject().apply {
                put("item", it0.item)
                put("name_cn", it0.nameCn)
                put("scored", it0.scored)
                if (it0.scored) {
                    put("score", it0.score ?: 0)
                    put("max", it0.max ?: 4)
                } else {
                    put("error", it0.error ?: "未知原因")
                }
                it0.detailRaw?.let { raw ->
                    runCatching { put("detail", JSONObject(raw)) }
                }
            })
        })
        put("quality", JSONObject().apply {
            for ((k, q) in r.quality) put(k, JSONObject().apply {
                put("kind", q.kind); put("level", q.level); put("ok", q.ok)
                put("issues", JSONArray(q.issues))
                q.cycles?.let { put("cycles", it) }
                put("metrics", JSONObject().apply {
                    q.detectRatio?.let { put("detect_ratio", it) }
                    q.bodyH?.let { put("body_h", it) }
                    q.footPx?.let { put("foot_px", it) }
                    q.ankleVis?.let { put("ankle_vis", it) }
                    q.fps?.let { put("fps", it) }
                })
            })
        })
        put("notes", JSONArray(r.notes))
        put("stability", r.stability?.let { s ->
            JSONObject().apply {
                s.rmsX?.let { put("rms_x", it) }
                s.rmsY?.let { put("rms_y", it) }
                s.spanX?.let { put("span_x", it) }
                s.spanY?.let { put("span_y", it) }
                s.area?.let { put("area", it) }
                s.steps?.let { put("steps", it) }
            }
        } ?: JSONObject.NULL)
    }
}

// ---------------------------------------------------------------------------
// org.json 的取值小工具（optDouble 把 "NaN" 解析成 NaN，这里统一成 null）
// ---------------------------------------------------------------------------
internal fun JSONObject.optDoubleOrNull(key: String): Double? {
    if (!has(key) || isNull(key)) return null
    return when (val v = opt(key)) {
        is Number -> v.toDouble().takeIf { it.isFinite() }
        is String -> v.toDoubleOrNull()?.takeIf { it.isFinite() }
        else -> null
    }
}

internal fun JSONArray.optDoubleOrNull(index: Int): Double? {
    if (index < 0 || index >= length()) return null
    return when (val v = opt(index)) {
        is Number -> v.toDouble().takeIf { it.isFinite() }
        is String -> v.toDoubleOrNull()?.takeIf { it.isFinite() }
        else -> null
    }
}

internal fun JSONObject.optIntOrNull(key: String): Int? {
    if (!has(key) || isNull(key)) return null
    return when (val v = opt(key)) {
        is Number -> v.toInt()
        is String -> v.toIntOrNull()
        else -> null
    }
}
