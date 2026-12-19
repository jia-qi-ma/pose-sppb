package com.sppb.assistant.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.height
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.sppb.assistant.data.AssessmentRecord
import com.sppb.assistant.data.CaptureArtifact
import com.sppb.assistant.nav.NavKey
import com.sppb.assistant.nav.NavState
import com.sppb.assistant.ui.common.SppbScreen
import com.sppb.assistant.ui.screens.AboutScreen
import com.sppb.assistant.ui.screens.HistoryScreen
import com.sppb.assistant.ui.screens.HomeScreen
import com.sppb.assistant.ui.screens.ReportScreen
import com.sppb.assistant.ui.screens.ResultScreen
import com.sppb.assistant.ui.screens.SubjectScreen
import com.sppb.assistant.ui.screens.capture.CaptureGuideScreen
import com.sppb.assistant.ui.screens.capture.CaptureScreen
import com.sppb.assistant.ui.theme.TypeTokens

/**
 * 页面装配中心：把 [NavState] 的栈顶映射成具体页面。
 * 加页面只需改两处（[NavKey] + 这里），其它页面代码不动。
 */
@Composable
fun AppRoot(
    nav: NavState,
    assessment: AssessmentViewModel,
    captureVm: CaptureViewModel,
) {
    val back: () -> Unit = { if (nav.canGoBack) nav.pop() else Unit }

    when (val key = nav.current) {
        NavKey.Home -> HomeScreen(
            assessment = assessment,
            onStartSubject = { nav.push(NavKey.Subject()) },
            onHistory = { nav.push(NavKey.History) },
            onOpenRecord = { id -> nav.push(NavKey.Result(id)) },
            onAbout = { nav.push(NavKey.About) },
            onQuickCapture = { item ->
                if (assessment.state.value.subject.code.isBlank()) nav.push(NavKey.Subject(item))
                else nav.push(NavKey.Guide(item))
            },
        )

        is NavKey.Subject -> SubjectScreen(
            firstItem = key.firstItem,
            assessment = assessment,
            onBack = back,
            onNext = { item -> nav.replaceTop(NavKey.Guide(item)) },
        )

        NavKey.History -> HistoryScreen(
            assessment = assessment,
            onBack = back,
            onOpenRecord = { id -> nav.push(NavKey.Result(id)) },
            onStartNew = { nav.popToHome(); nav.push(NavKey.Subject()) },
        )

        NavKey.About -> AboutScreen(onBack = back)

        is NavKey.Guide -> CaptureGuideScreen(
            item = key.item,
            assessment = assessment,
            onBack = back,
            onStartCapture = { nav.push(NavKey.Capture(key.item)) },
            onDoneAll = { nav.popToHome() },
        )

        is NavKey.Capture -> CaptureScreen(
            vm = captureVm,
            item = key.item,
            onExit = { if (nav.canGoBack) nav.pop() },
            onCaptured = { summary ->
                assessment.attachCapture(
                    CaptureArtifact(
                        item = key.item,
                        jsonlPath = summary.jsonlPath ?: "",
                        csvPath = summary.csvPath,
                        durationSec = summary.durationSec,
                        frames = summary.frames,
                        detected = summary.detected,
                        // 标线全部来自用户在拍摄页上的实际点击；没标就是 null，
                        // 后端会退回比例兜底并在报告里写明「没有标定」。
                        walkDistM = summary.walkDistM,
                        walkPointA = summary.walkPointA,
                        walkPointB = summary.walkPointB,
                    )
                )
                // 采集完成 → 回引导页（引导页会显示「已拍过」），可以接着拍下一项
                if (nav.canGoBack) nav.pop()
            },
        )

        is NavKey.Result -> ResultRoute(
            recordId = key.recordId,
            assessment = assessment,
            onBack = back,
            onReport = { id -> nav.push(NavKey.Report(id)) },
            onHome = { nav.popToHome() },
            onRetest = { item ->
                nav.popToHome()
                // 只有本次结果允许沿用其他两段，旧历史与示例不能混入当前受试者。
                if (assessment.state.value.finishedRecordId == key.recordId) {
                    nav.push(NavKey.Guide(item))
                } else {
                    nav.push(NavKey.Subject(item))
                }
            },
        )

        is NavKey.Report -> ReportRoute(
            recordId = key.recordId,
            assessment = assessment,
            onBack = back,
        )
    }
}

@Composable
private fun ResultRoute(
    recordId: String,
    assessment: AssessmentViewModel,
    onBack: () -> Unit,
    onReport: (String) -> Unit,
    onHome: () -> Unit,
    onRetest: (String) -> Unit,
) {
    val record = rememberRecord(assessment, recordId)
    if (record == null) {
        MissingRecord(onBack)
        return
    }
    ResultScreen(
        record = record,
        repoHint = assessment.repoInfo?.hint,
        onBack = onBack,
        onReport = { onReport(record.id) },
        onHome = onHome,
        onRetest = onRetest,
    )
}

@Composable
private fun ReportRoute(
    recordId: String,
    assessment: AssessmentViewModel,
    onBack: () -> Unit,
) {
    val record = rememberRecord(assessment, recordId)
    if (record == null) {
        MissingRecord(onBack)
        return
    }
    ReportScreen(record = record, onBack = onBack)
}

@Composable
private fun rememberRecord(assessment: AssessmentViewModel, id: String): AssessmentRecord? {
    val list by assessment.repository.records.collectAsState()
    return list.firstOrNull { it.id == id }
}

@Composable
private fun MissingRecord(onBack: () -> Unit) {
    SppbScreen(title = "记录", onBack = onBack) {
        Column(Modifier, verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Spacer(Modifier.height(32.dp))
            Text("还没有这条记录，可能已经被删除了。", style = TypeTokens.Body)
        }
    }
}
