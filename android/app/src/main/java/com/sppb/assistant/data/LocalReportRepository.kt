package com.sppb.assistant.data

import android.content.Context
import android.util.AtomicFile
import android.util.Log
import com.sppb.assistant.core.SppbCoreBridge
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** 本机评估历史。示例只在没有存档时供预览，评分和保存都只使用本次采集。 */
class LocalReportRepository(private val appContext: Context) : ReportRepository {

    private val dir = File(appContext.filesDir, "assessments").apply { mkdirs() }
    private val file = AtomicFile(File(dir, "records.json"))

    private val _records = MutableStateFlow<List<AssessmentRecord>>(emptyList())
    override val records: StateFlow<List<AssessmentRecord>> = _records.asStateFlow()

    val info: RepositoryInfo
        get() = if (_records.value.any { !it.isSample }) {
            RepositoryInfo("本机记录", true, "本次采集的关键点，由本机离线评分。")
        } else {
            RepositoryInfo("示例", false, "示例视频的评分仅供预览，不计入本机历史。")
        }

    init {
        // 首次创建时尽量立刻填上（refresh 是 suspend，这里用同步版本兜底，保证首帧不空）
        runCatching { synchronized(historyLock) { _records.value = loadBlocking() } }
            .onFailure { Log.e(TAG, "初始化历史失败", it) }
    }

    override suspend fun refresh() = withContext(Dispatchers.IO) {
        synchronized(historyLock) { _records.value = loadBlocking() }
    }

    private fun loadBlocking(): List<AssessmentRecord> =
        readSaved().sortedByDescending { it.savedAtMs }.ifEmpty { listOfNotNull(buildSampleRecord()) }

    override suspend fun save(record: AssessmentRecord) = withContext(Dispatchers.IO) {
        require(record.id.startsWith(ID_REAL)) { "示例不能写入评估历史" }
        synchronized(historyLock) {
            val current = readSaved().filterNot { it.id == record.id } + record
            writeSaved(current)
            _records.value = current.sortedByDescending { it.savedAtMs }
        }
    }

    override suspend fun delete(id: String) = withContext(Dispatchers.IO) {
        if (!id.startsWith(ID_REAL)) return@withContext
        synchronized(historyLock) {
            writeSaved(readSaved().filterNot { it.id == id })
            _records.value = loadBlocking()
        }
    }

    override suspend fun get(id: String): AssessmentRecord? =
        _records.value.firstOrNull { it.id == id }

    override suspend fun latest(): AssessmentRecord? = _records.value.firstOrNull()

    /** 成功返回的 ID 必须能从历史中查到。失败交给首页提示，保留采集供重试。 */
    override suspend fun analyzeCapture(req: AnalyzeRequest): AssessmentRecord = withContext(Dispatchers.IO) {
        val createdAt = nowIso()

        val bridge = SppbCoreBridge.analyze(
            context = appContext,
            captures = req.captures,
            subject = req.subject.code.ifBlank { req.subject.name },
        )

        val report = when (bridge) {
            is SppbCoreBridge.BridgeResult.Success ->
                SppbJson.parseAnalysis(bridge.json, req.captures.keys).copy(createdAt = createdAt)
            is SppbCoreBridge.BridgeResult.Failure -> error(bridge.message)
        }

        val record = AssessmentRecord(
            id = "$ID_REAL${System.currentTimeMillis()}",
            subjectName = req.subject.name,
            subjectCode = req.subject.code,
            date = req.subject.date.ifBlank { createdAt.take(10) },
            testedItems = report.testedItems,
            report = report.copy(notes = report.notes + buildCaptureNotes(req)),
            savedAtMs = System.currentTimeMillis(),
        )

        save(record)
        Log.i(
            TAG,
            "analyzeCapture 完成：${req.captures.keys} → ${record.id} " +
                "total=${report.total}/${report.full}",
        )
        record
    }

    private fun buildCaptureNotes(req: AnalyzeRequest): List<String> {
        if (req.captures.isEmpty()) return listOf("本次没有采集到可用片段。")
        val names = req.captures.keys.joinToString("、") { ITEM_CN_SHORT[it] ?: it }
        val detail = req.captures.values.filter { it.frames > 0 }.joinToString("、") {
            "${ITEM_CN_SHORT[it.item] ?: it.item} ${it.frames} 帧（检出 ${it.detected}）"
        }
        return listOf("本次采集：" + detail.ifBlank { names } + "。")
    }

    private fun readSampleJson(): JSONObject? = runCatching {
        val text = appContext.assets.open(SAMPLE_ASSET).bufferedReader(Charsets.UTF_8).use { it.readText() }
        JSONObject(text)
    }.onFailure { Log.e(TAG, "读不到 $SAMPLE_ASSET", it) }.getOrNull()

    /** 示例使用固定标识，刷新列表时已打开的详情仍然可查。 */
    private fun buildSampleRecord(): AssessmentRecord? {
        val sample = readSampleJson() ?: return null
        val report = buildSampleReport(sample)
        if (report.testedItems.isEmpty()) return null
        val now = System.currentTimeMillis()
        return AssessmentRecord(
            id = "${ID_SAMPLE}01",
            subjectName = "示例评估（仅供预览）",
            subjectCode = "SAMPLE-01",
            date = isoToDate(report.createdAt).ifBlank { dateOf(now) },
            testedItems = report.testedItems,
            report = report,
            savedAtMs = now,
        )
    }

    /**
     * 取 assets 里某一项的 JSON 原文。
     *
     * 历史坑：以前直接 `s.getJSONObject("sts")`，一旦这一项被存成字符串
     * （脚本生成时 json.dumps 过一次，或手工贴成 "…"），getJSONObject 会抛异常，
     * 整个 buildSampleReport 静默失败 → 退回占位记录，趋势图里那一项就「没点」。
     * 现在两种形态都接受：对象直接 toString，字符串原样用。
     */
    private fun sectionText(s: JSONObject, key: String): String? {
        if (!s.has(key) || s.isNull(key)) return null
        return when (val v = s.opt(key)) {
            is JSONObject -> v.toString()
            is String -> v.takeIf { it.isNotBlank() }
            else -> null
        }
    }

    private fun buildSampleReport(s: JSONObject): SppbReportDto {
        val items = ArrayList<ItemOutcomeDto>()

        // 起坐
        val stsRaw = sectionText(s, "sts")
        val sts = SppbJson.parseSts(stsRaw)
        if (stsRaw != null && sts.score != null) {
            items += ItemOutcomeDto(
                item = ITEM_STS, nameCn = ITEM_CN.getValue(ITEM_STS), scored = true,
                score = sts.score, max = 4, detailRaw = stsRaw,
            )
        } else {
            items += ItemOutcomeDto(ITEM_STS, ITEM_CN.getValue(ITEM_STS), false, error = "没找到稳定的坐姿段")
        }

        // 平衡
        val balRaw = sectionText(s, "balance")
        val bal = SppbJson.parseBalance(balRaw)
        if (balRaw != null && bal.score != null) {
            items += ItemOutcomeDto(
                item = ITEM_BALANCE, nameCn = ITEM_CN.getValue(ITEM_BALANCE), scored = true,
                score = bal.score, max = 4, detailRaw = balRaw,
            )
        } else {
            items += ItemOutcomeDto(ITEM_BALANCE, ITEM_CN.getValue(ITEM_BALANCE), false, error = "没找到三姿势的完整片段")
        }

        // 步速
        val walkRaw = sectionText(s, "walk")
        val walk = SppbJson.parseWalk(walkRaw)
        if (walkRaw != null && walk.score != null) {
            items += ItemOutcomeDto(
                item = ITEM_WALK, nameCn = ITEM_CN.getValue(ITEM_WALK), scored = true,
                score = walk.score, max = 4, detailRaw = walkRaw,
            )
        } else {
            items += ItemOutcomeDto(ITEM_WALK, ITEM_CN.getValue(ITEM_WALK), false, error = "髋部没有越过步速标线")
        }

        val quality = LinkedHashMap<String, QualityDto>()
        for ((key, item) in listOf("balance" to ITEM_BALANCE, "sts" to ITEM_STS, "walk" to ITEM_WALK)) {
            val q = s.optJSONObject("quality_$key") ?: continue
            quality[item] = SppbJson.parseReport(
                JSONObject().put("quality", JSONObject().put(key, q))
            ).quality[key] ?: QualityDto()
        }

        val tested = items.filter { it.scored }.map { it.item }
        val total = items.filter { it.scored }.sumOf { it.score ?: 0 }

        return SppbReportDto(
            subject = "SAMPLE-01",
            createdAt = nowIso(),
            total = total,
            full = 4 * tested.size,
            maxTheory = 12,
            testedItems = tested,
            items = items,
            quality = quality,
            notes = listOf(
                "示例使用虚构数据，不计入本机历史。",
                "样例只用于界面演示，不代表任何受试者。",
            ),
        )
    }

    // 读取损坏的历史时禁止用空列表覆盖原文件。写入失败时保留上次完整版本。
    private fun readSaved(): List<AssessmentRecord> {
        if (!file.baseFile.exists() && !File(file.baseFile.path + ".bak").exists()) return emptyList()
        try {
            val arr = JSONArray(file.openRead().bufferedReader(Charsets.UTF_8).use { it.readText() })
            return (0 until arr.length()).map { i ->
                requireNotNull(parseRecord(arr.getJSONObject(i))) { "第 ${i + 1} 条记录不完整" }
            }
        } catch (e: Exception) {
            throw IllegalStateException("无法读取本机历史，已保留原文件。请检查存储空间和历史文件。", e)
        }
    }

    private fun writeSaved(list: List<AssessmentRecord>) {
        val bytes = JSONArray(list.map(::toRecordJson)).toString().toByteArray(Charsets.UTF_8)
        try {
            val out = file.startWrite()
            try {
                out.write(bytes)
                file.finishWrite(out)
            } catch (e: Exception) {
                file.failWrite(out)
                throw e
            }
        } catch (e: Exception) {
            throw IllegalStateException("保存失败，请检查设备剩余空间后重试。", e)
        }
    }

    private fun toRecordJson(r: AssessmentRecord): JSONObject = JSONObject().apply {
        put("id", r.id)
        put("subjectName", r.subjectName)
        put("subjectCode", r.subjectCode)
        put("date", r.date)
        put("testedItems", JSONArray(r.testedItems))
        put("savedAtMs", r.savedAtMs)
        put("report", SppbJson.toJson(r.report))
    }

    private fun parseRecord(o: JSONObject): AssessmentRecord? {
        val rep = o.optJSONObject("report") ?: return null
        val tested = ArrayList<String>()
        o.optJSONArray("testedItems")?.let { a -> for (i in 0 until a.length()) tested += a.optString(i) }
        return AssessmentRecord(
            id = o.optString("id", ""),
            subjectName = o.optString("subjectName", ""),
            subjectCode = o.optString("subjectCode", ""),
            date = o.optString("date", ""),
            testedItems = tested,
            report = SppbJson.parseReport(rep),
            savedAtMs = o.optLong("savedAtMs", 0L),
        )
    }

    companion object {
        private const val TAG = "LocalRepo"
        const val SAMPLE_ASSET = "sample_results.json"
        const val ID_REAL = "real-"
        const val ID_SAMPLE = "sample-"
        private val historyLock = Any()

        fun nowIso(): String =
            SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss", Locale.US).format(Date())

        fun dateOf(ms: Long): String =
            SimpleDateFormat("yyyy-MM-dd", Locale.US).format(Date(ms))

        fun isoToDate(iso: String): String = iso.take(10)
    }
}
