package com.sppb.assistant.ui

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import com.sppb.assistant.data.AnalyzeRequest
import com.sppb.assistant.data.AssessmentRecord
import com.sppb.assistant.data.CaptureArtifact
import com.sppb.assistant.data.ITEM_BALANCE
import com.sppb.assistant.data.ITEM_STS
import com.sppb.assistant.data.ITEM_WALK
import com.sppb.assistant.data.LocalReportRepository
import com.sppb.assistant.data.ReportRepository
import com.sppb.assistant.data.SubjectInfo
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * 全 app 共享的「一评估周期」状态：受试者信息 + 三项采集产物。
 *
 * 生命周期与 Activity 相同：受试者填一次，三项采集各自返回，
 * 最后一起交给 [ReportRepository.analyzeCapture] 出结果。
 */
class AssessmentViewModel(app: Application) : AndroidViewModel(app) {

    data class UiState(
        val subject: SubjectInfo = SubjectInfo(
            name = "",
            code = "",
            date = SimpleDateFormat("yyyy-MM-dd", Locale.US).format(Date()),
        ),
        val captures: Map<String, CaptureArtifact> = emptyMap(),
        val analyzing: Boolean = false,
        val analyzeError: String? = null,
        /** 分析完成后的记录 id，交给导航跳结果页。 */
        val finishedRecordId: String? = null,
    ) {
        fun done(item: String): Boolean = captures.containsKey(item)
        val doneCount: Int get() = captures.keys.count { it in ALL_ITEMS }
    }

    private val _state = MutableStateFlow(UiState())
    val state: StateFlow<UiState> = _state.asStateFlow()

    val repository: ReportRepository = LocalReportRepository(app)
    val repoInfo get() = (repository as? LocalReportRepository)?.info

    fun setSubject(info: SubjectInfo) = _state.update { UiState(subject = info) }

    /** 采集页收尾时调用：登记一项的产物。 */
    fun attachCapture(artifact: CaptureArtifact) = _state.update {
        it.copy(captures = it.captures + (artifact.item to artifact), analyzeError = null, finishedRecordId = null)
    }

    fun removeCapture(item: String) = _state.update { it.copy(captures = it.captures - item, finishedRecordId = null) }

    fun resetAll() = _state.update { UiState() }

    /** 只有写入成功才导航到详情，失败时保留本次采集。 */
    fun analyze(onDone: (String) -> Unit) {
        val s = _state.value
        if (s.captures.isEmpty()) {
            _state.update { it.copy(analyzeError = "还没有采集到任何片段，先拍一段吧。") }
            return
        }
        if (s.analyzing) return
        s.finishedRecordId?.let { onDone(it); return }
        _state.update { it.copy(analyzing = true, analyzeError = null) }
        viewModelScope.launch {
            try {
                val record: AssessmentRecord = repository.analyzeCapture(
                    AnalyzeRequest(subject = s.subject, captures = s.captures)
                )
                _state.update { it.copy(analyzing = false, finishedRecordId = record.id) }
                onDone(record.id)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                _state.update { it.copy(analyzing = false, analyzeError = "分析失败：${e.message}") }
            }
        }
    }

    fun consumeFinished() = _state.update { it.copy(finishedRecordId = null) }

    companion object {
        val ALL_ITEMS = listOf(ITEM_STS, ITEM_BALANCE, ITEM_WALK)
    }
}
