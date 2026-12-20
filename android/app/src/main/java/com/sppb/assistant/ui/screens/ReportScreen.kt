package com.sppb.assistant.ui.screens

import android.content.Context
import android.content.Intent
import android.graphics.Canvas
import android.widget.Toast
import java.io.OutputStream
import android.graphics.Paint
import android.graphics.pdf.PdfDocument
import android.os.Bundle
import android.os.CancellationSignal
import android.os.ParcelFileDescriptor
import android.print.PageRange
import android.print.PrintAttributes
import android.print.PrintDocumentAdapter
import android.print.PrintDocumentInfo
import android.print.PrintManager
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.core.content.FileProvider
import com.sppb.assistant.data.AssessmentRecord
import com.sppb.assistant.data.fromFirstRise
import com.sppb.assistant.data.ITEM_CN
import com.sppb.assistant.data.SppbJson
import com.sppb.assistant.data.ITEM_ORDER
import com.sppb.assistant.ui.MetricLine
import com.sppb.assistant.ui.PlainLanguage
import com.sppb.assistant.ui.ProblemItem
import com.sppb.assistant.ui.Tone
import com.sppb.assistant.ui.common.DisclaimerFooter
import com.sppb.assistant.ui.common.SppbCard
import com.sppb.assistant.ui.common.SppbScreen
import com.sppb.assistant.ui.theme.Space
import com.sppb.assistant.ui.theme.Touch
import com.sppb.assistant.ui.theme.TypeTokens
import com.sppb.assistant.ui.theme.semantic
import java.io.File
import java.io.FileOutputStream

/**
 * 报告页：与 PC 版 PDF 报告「同等信息量」的移动端版式。
 *
 * 信息项对齐 CORE-MODULE.md 的 SPPBReport：
 *  受试者 / 日期 / 总分(0-12) / 已测项 / 每项得分与区间 / 每项关键指标 /
 *  拍摄质量（检出率、脚大小等）/ 问题项白话说明 / 边界声明。
 *
 * 导出能力（系统原生，不引库）：
 *  - **分享**：把同样的内容画成 A4 PDF（[PdfDocument]），通过 FileProvider 发 `ACTION_SEND`；
 *  - **打印**：同一个 PDF 交给 [PrintManager]，用 [PrintDocumentAdapter] 直接把字节写进
 *    print spooler —— 这样打印出来和分享出去的是**同一份文件**，不会两套版式各自漂移。
 */
@Composable
fun ReportScreen(record: AssessmentRecord, onBack: () -> Unit) {
    val context = LocalContext.current
    val report = record.report

    SppbScreen(title = "评估报告", onBack = onBack, subtitle = "${record.displayName} · ${record.date}") {
        Column(
            Modifier
                .fillMaxWidth()
                .verticalScroll(rememberScrollState())
                .padding(bottom = Space.XXL),
            verticalArrangement = Arrangement.spacedBy(Space.L),
        ) {
            // ══════════ 报告主体（屏幕版）══════════
            SppbCard {
                Column(verticalArrangement = Arrangement.spacedBy(Space.M)) {
                    Text("功能评估记录", style = TypeTokens.TitleL.copy(fontWeight = FontWeight.Bold))
                    Text(PlainLanguage.DISCLAIMER, style = TypeTokens.Caption, color = MaterialTheme.colorScheme.onSurfaceVariant)

                    HLine()
                    // 抬头信息表
                    KeyValue("受试者", record.displayName)
                    KeyValue("编号", record.subjectCode.ifBlank { "—" })
                    KeyValue("评估日期", record.date)
                    KeyValue("已测项目", report.testedItems.joinToString("、") { ITEM_CN[it] ?: it }.ifBlank { "无" })
                    KeyValue("记录编号", record.id)

                    HLine()
                    Row(Modifier.fillMaxWidth()) {
                        Column(Modifier.weight(1f)) {
                            Text("总分", style = TypeTokens.Caption, color = MaterialTheme.colorScheme.onSurfaceVariant)
                            Text(
                                "${report.total} / ${record.displayFull}",
                                style = TypeTokens.TitleXL.copy(fontWeight = FontWeight.Bold),
                                color = toneColor(Tone.forScore(report.total, record.displayFull)),
                            )
                        }
                        Column(Modifier.weight(1f)) {
                            Text("区间", style = TypeTokens.Caption, color = MaterialTheme.colorScheme.onSurfaceVariant)
                            Text(
                                PlainLanguage.totalBand(report.total, report.testedItems.size),
                                style = TypeTokens.BodyStrong,
                            )
                        }
                    }
                    Text(PlainLanguage.totalExplain(report), style = TypeTokens.Caption, color = MaterialTheme.colorScheme.onSurfaceVariant)

                    HLine()
                    // 三项明细表
                    Row(Modifier.fillMaxWidth()) {
                        Text("项目", style = TypeTokens.Caption, color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.weight(1.2f))
                        Text("得分", style = TypeTokens.Caption, color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.width(64.dp))
                        Text("关键数据", style = TypeTokens.Caption, color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.weight(2f))
                    }
                    ITEM_ORDER.forEach { item ->
                        val o = report.item(item)
                        Row(Modifier.fillMaxWidth().padding(vertical = Space.XS)) {
                            Text(ITEM_CN[item] ?: item, style = TypeTokens.Body, modifier = Modifier.weight(1.2f))
                            Text(
                                when {
                                    o == null -> "未测"
                                    !o.scored -> "跳过"
                                    else -> "${o.score}/${o.max}"
                                },
                                style = TypeTokens.BodyStrong,
                                modifier = Modifier.width(64.dp),
                            )
                            Text(
                                when {
                                    o == null -> "—"
                                    !o.scored -> o.error ?: "未完成"
                                    else -> keyLine(item, o)
                                },
                                style = TypeTokens.Caption,
                                modifier = Modifier.weight(2f),
                            )
                        }
                    }

                    HLine()
                    Text("拍摄质量", style = TypeTokens.BodyStrong)
                    report.quality.values.forEach { q ->
                        Text(
                            "· ${ITEM_CN[q.kind] ?: q.kind}：${q.level}" +
                                if (q.issues.isEmpty()) "（未发现明显问题）" else "（${q.issues.joinToString("；")}）",
                            style = TypeTokens.Caption,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                    if (report.quality.isEmpty()) {
                        Text("· 暂无质量记录", style = TypeTokens.Caption, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }

                    val problems = PlainLanguage.problems(report)
                    if (problems.isNotEmpty()) {
                        HLine()
                        Text("需要留意的地方", style = TypeTokens.BodyStrong)
                        problems.forEach { p ->
                            Text("· ${p.title}：${p.reason} ${p.advice}", style = TypeTokens.Caption, color = MaterialTheme.colorScheme.onSurface)
                        }
                    }

                    if (report.notes.isNotEmpty()) {
                        HLine()
                        Text("备注", style = TypeTokens.BodyStrong)
                        report.notes.forEach {
                            Text("· $it", style = TypeTokens.Caption, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                    }

                    HLine()
                    Text(
                        "本报告由手机端自动生成，数据仅保存在本机，未上传网络。" +
                            "分数来自自动估计，请核对动作、计时和拍摄质量。本报告仅供辅助记录。",
                        style = TypeTokens.Caption,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }

            // ══════════ 导出 ══════════
            Button(
                onClick = { exportReport(context) { sharePdf(context, record) } },
                modifier = Modifier.fillMaxWidth().height(Touch.Primary),
                shape = RoundedCornerShape(com.sppb.assistant.ui.theme.Radius.Button),
            ) {
                Text("分享 PDF 报告", style = TypeTokens.Title)
            }
            OutlinedButton(
                onClick = { exportReport(context) { printPdf(context, record) } },
                modifier = Modifier.fillMaxWidth().height(Touch.Primary),
                shape = RoundedCornerShape(com.sppb.assistant.ui.theme.Radius.Button),
            ) {
                Text("打印", style = TypeTokens.Title, color = MaterialTheme.colorScheme.primary)
            }

            DisclaimerFooter()
        }
    }
}

@Composable
private fun HLine() {
    Box(
        Modifier
            .fillMaxWidth()
            .height(1.dp)
            .background(MaterialTheme.colorScheme.outlineVariant)
    )
}

@Composable
private fun KeyValue(k: String, v: String) {
    Row(Modifier.fillMaxWidth()) {
        Text(k, style = TypeTokens.Caption, color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.width(80.dp))
        Text(v, style = TypeTokens.Body)
    }
}

/** 一行关键数据（报告表用，纯文本，便于打印）。 */
private fun keyLine(item: String, o: com.sppb.assistant.data.ItemOutcomeDto): String = when (item) {
    com.sppb.assistant.data.ITEM_STS -> {
        val d = SppbJson.parseSts(o.detailRaw)
        if (d.totalSeconds == null) "—" else
            if (d.fromFirstRise) "首次起身至第 5 次站直 · ${PlainLanguage.fmt2(d.totalSeconds)} 秒"
            else "旧版首次至第 5 次站直 · ${PlainLanguage.fmt2(d.totalSeconds)} 秒"
    }
    com.sppb.assistant.data.ITEM_BALANCE -> {
        val d = SppbJson.parseBalance(o.detailRaw)
        if (d.poses.isEmpty()) "—" else d.poses.joinToString(" / ") {
            "${it.poseCn} ${PlainLanguage.fmt1(it.holdSeconds ?: 0.0)}s"
        }
    }
    else -> {
        val d = SppbJson.parseWalk(o.detailRaw)
        if (d.duration == null) "—" else
            "${PlainLanguage.fmt2(d.duration)} 秒 · ${PlainLanguage.fmt2(d.speed ?: 0.0)} 米/秒 · " +
                "${PlainLanguage.fmt1(d.line.distM)} 米"
    }
}

// ═════════════════════════════════════════════════════════════
// PDF 导出（A4，纯 android.graphics，无第三方库）
// ═════════════════════════════════════════════════════════════

private const val A4_W = 595  // pt (72dpi)
private const val A4_H = 842

private inline fun exportReport(context: Context, action: () -> Unit) {
    try {
        action()
    } catch (e: Exception) {
        android.util.Log.e("Report", "无法导出报告", e)
        Toast.makeText(context, "无法导出报告，请检查存储空间和系统分享或打印服务。", Toast.LENGTH_LONG).show()
    }
}

private data class ReportPdf(val file: File, val pageCount: Int)

private fun buildPdf(context: Context, record: AssessmentRecord): ReportPdf {
    val dir = File(context.cacheDir, "reports").apply { mkdirs() }
    // 不用姓名和编号拼文件路径，同一天重复测评也各有自己的 PDF。
    val safeId = record.id.replace(Regex("[^A-Za-z0-9_-]"), "_").take(80)
    val file = File(dir, "SPPB_$safeId.pdf")
    val count = FileOutputStream(file).use { writeReportPdf(record, it) }
    return ReportPdf(file, count)
}

/** 在页脚之前分页。打印时按系统给定的从 0 开始的页码范围输出。 */
private fun writeReportPdf(
    record: AssessmentRecord,
    output: OutputStream,
    ranges: Array<out PageRange> = arrayOf(PageRange.ALL_PAGES),
): Int {
    val doc = PdfDocument()
    try {
        val count = drawReportPages(doc, record, ranges)
        doc.writeTo(output)
        return count
    } finally {
        doc.close()
    }
}

private fun drawReportPages(doc: PdfDocument, record: AssessmentRecord, ranges: Array<out PageRange>): Int {
    val report = record.report
    var pageNumber = 1
    fun startPage(): PdfDocument.Page? =
        if (ranges.any { (pageNumber - 1) in it.start..it.end })
            doc.startPage(PdfDocument.PageInfo.Builder(A4_W, A4_H, pageNumber).create())
        else null
    var page = startPage()
    var c = page?.canvas ?: Canvas()
    var y = 56f
    val left = 48f
    val right = A4_W - 48f
    val w = right - left

    val title = Paint().apply { textSize = 20f; isFakeBoldText = true; color = 0xFF101614.toInt() }
    val h2 = Paint().apply { textSize = 13f; isFakeBoldText = true; color = 0xFF101614.toInt() }
    val body = Paint().apply { textSize = 11f; color = 0xFF3B4642.toInt() }
    val small = Paint().apply { textSize = 9f; color = 0xFF5F6B67.toInt() }
    val line = Paint().apply { color = 0xFFC8D2CE.toInt(); strokeWidth = 0.8f }

    val footerY = A4_H - 64f
    val accent = Paint(h2).apply { color = 0xFF0F6B4F.toInt() }
    fun finishPage() {
        val current = page ?: return
        c.drawLine(left, footerY - 14f, right, footerY - 14f, line)
        var fy = footerY
        for (seg in wrap(PlainLanguage.DISCLAIMER, small, w - 52f)) {
            c.drawText(seg, left, fy, small)
            fy += 13f
        }
        c.drawText("第 $pageNumber 页", right - 36f, footerY, small)
        doc.finishPage(current)
    }

    fun reserve(height: Float) {
        if (y + height <= footerY - 23f) return
        finishPage()
        pageNumber++
        page = startPage()
        c = page?.canvas ?: Canvas()
        y = 49f
        c.drawText("功能评估报告 · 续页", left, y, accent)
        c.drawText("记录编号  ${record.id}", left + 190f, y, small)
        y += 30f
    }

    fun text(t: String, p: Paint, gap: Float = 16f) {
        for (seg in wrap(t, p, w)) {
            reserve(if (p === h2) gap + 24f else gap)
            c.drawText(seg, left, y, if (p === h2) accent else p)
            y += gap
        }
    }

    fun rule() {
        if (y + 62f > footerY - 23f) {
            reserve(62f)
            return
        }
        y += 4f
        c.drawLine(left, y, right, y, line)
        y += 21f
    }

    // 标题
    c.drawText(if (record.isSample) "功能评估报告（示例）" else "功能评估报告", left, y + 4f, title)
    y += 26f
    c.drawText("起坐、平衡与步速   /   本机生成", left, y, small)
    y += 20f
    rule()

    // 抬头
    text("受试者：${record.displayName}", body)
    text("编号：${record.subjectCode.ifBlank { "—" }}", body)
    text("评估日期：${record.date}", body)
    text("已测项目：${report.testedItems.joinToString("、") { ITEM_CN[it] ?: it }.ifBlank { "无" }}", body)
    text("记录编号：${record.id}", small)
    rule()

    // 总分
    c.drawText("${report.total} / ${record.displayFull}", left, y + 8f, Paint(title).apply { textSize = 28f })
    y += 34f
    c.drawText("总分区间：${PlainLanguage.totalBand(report.total, report.testedItems.size)}", left, y, body)
    y += body.textSize + 6f
    text(PlainLanguage.totalExplain(report), small)
    y += 4f
    rule()

    // 明细
    text("各项明细", h2, 20f)
    ITEM_ORDER.forEach { item ->
        val o = report.item(item)
        val score = when {
            o == null -> "未测"
            !o.scored -> "跳过（${o.error ?: "未完成"}）"
            else -> "${o.score}/${o.max}  ${bandLine(item, o.score ?: 0)}"
        }
        text("${ITEM_CN[item] ?: item}：$score", body)
        if (o != null && o.scored) {
            text("    " + keyLine(item, o), small, 14f)
        }
    }
    rule()

    // 质量
    text("拍摄质量", h2, 20f)
    if (report.quality.isEmpty()) {
        text("暂无质量记录。", small, 14f)
    } else {
        report.quality.values.forEach { q ->
            text("${ITEM_CN[q.kind] ?: q.kind}：${q.level}" + if (q.issues.isEmpty()) "" else " — ${q.issues.joinToString("；")}", small, 14f)
        }
    }
    rule()

    // 问题项
    val problems = PlainLanguage.problems(report)
    text("需要留意的地方", h2, 20f)
    if (problems.isEmpty()) {
        text("本次没有需要特别说明的地方。", small, 14f)
    } else {
        problems.forEach { p ->
            reserve(34f)
            text("· ${p.title}：${p.reason}", small, 14f)
            text("  建议：${p.advice}", small, 16f)
        }
    }
    if (report.notes.isNotEmpty()) {
        y += 2f
        text("备注", h2, 18f)
        report.notes.forEach { text("· $it", small, 14f) }
    }

    finishPage()
    return pageNumber
}

private fun bandLine(item: String, score: Int): String = when (item) {
    "sts" -> PlainLanguage.stsBand(score)
    "balance" -> PlainLanguage.balanceBand(score)
    else -> PlainLanguage.walkBand(score)
}

/** 简易折行：按字符宽度累计，遇到空格优先断行。 */
private fun wrap(text: String, paint: Paint, maxWidth: Float): List<String> {
    if (text.isEmpty()) return listOf("")
    val out = ArrayList<String>()
    var start = 0
    while (start < text.length) {
        var end = start
        var lastBreak = -1
        var width = 0f
        while (end < text.length) {
            val w = paint.measureText(text, end, end + 1)
            if (width + w > maxWidth) break
            width += w
            if (text[end] == ' ' || text[end] == '；') lastBreak = end
            end++
        }
        if (end >= text.length) {
            out.add(text.substring(start))
            break
        }
        val cut = if (lastBreak > start) lastBreak + 1 else end
        out.add(text.substring(start, cut))
        start = cut
    }
    return out
}

/** 系统分享：发 PDF 文件。 */
private fun sharePdf(context: Context, record: AssessmentRecord) {
    val f = buildPdf(context, record).file
    val uri = FileProvider.getUriForFile(context, "${context.packageName}.fileprovider", f)
    val intent = Intent(Intent.ACTION_SEND).apply {
        type = "application/pdf"
        putExtra(Intent.EXTRA_STREAM, uri)
        putExtra(Intent.EXTRA_SUBJECT, "功能评估报告 ${record.displayName} ${record.date}")
        addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
    }
    context.startActivity(Intent.createChooser(intent, "分享评估报告"))
}

/** 系统打印：把同一份 PDF 直接交给打印服务。 */
private fun printPdf(context: Context, record: AssessmentRecord) {
    if (!context.packageManager.hasSystemFeature(android.content.pm.PackageManager.FEATURE_PRINTING)) {
        Toast.makeText(context, "系统打印服务不可用，可尝试分享 PDF 报告。", Toast.LENGTH_LONG).show()
        return
    }
    val pdf = buildPdf(context, record)
    val pm = context.getSystemService(Context.PRINT_SERVICE) as PrintManager
    val jobName = "功能评估报告_${record.subjectCode.ifBlank { "report" }}"
    val adapter = object : PrintDocumentAdapter() {
        override fun onLayout(
            oldAttributes: PrintAttributes?,
            newAttributes: PrintAttributes?,
            cancellationSignal: CancellationSignal?,
            callback: LayoutResultCallback,
            extras: Bundle?,
        ) {
            if (cancellationSignal?.isCanceled == true) {
                callback.onLayoutCancelled()
                return
            }
            val info = PrintDocumentInfo.Builder("$jobName.pdf")
                .setContentType(PrintDocumentInfo.CONTENT_TYPE_DOCUMENT)
                .setPageCount(pdf.pageCount)
                .build()
            callback.onLayoutFinished(info, oldAttributes != newAttributes)
        }

        override fun onWrite(
            pages: Array<out PageRange>?,
            destination: ParcelFileDescriptor,
            cancellationSignal: CancellationSignal?,
            callback: WriteResultCallback,
        ) {
            try {
                if (cancellationSignal?.isCanceled == true) {
                    callback.onWriteCancelled()
                    return
                }
                val selected = pages ?: arrayOf(PageRange.ALL_PAGES)
                FileOutputStream(destination.fileDescriptor).use { out ->
                    if (selected.any { it == PageRange.ALL_PAGES }) {
                        pdf.file.inputStream().use { it.copyTo(out) }
                    } else {
                        writeReportPdf(record, out, selected)
                    }
                }
                if (cancellationSignal?.isCanceled == true) callback.onWriteCancelled()
                else callback.onWriteFinished(selected)
            } catch (e: Exception) {
                callback.onWriteFailed(e.message)
            }
        }
    }
    pm.print(jobName, adapter, PrintAttributes.Builder().setMediaSize(PrintAttributes.MediaSize.ISO_A4).build())
}
