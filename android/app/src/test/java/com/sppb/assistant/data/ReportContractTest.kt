package com.sppb.assistant.data

import com.sppb.assistant.ui.PlainLanguage
import com.sppb.assistant.ui.screens.trendRecords
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test

class ReportContractTest {
    private val zero = """{"report":{"total":0,"full":4,"tested_items":["balance"],
        "items":[{"item":"balance","scored":true,"score":0,"max":4},
                 {"item":"walk","scored":false,"error":"没有越线"}]}}"""

    @Test fun zeroIsARealScoreAndSkippedItemsAreNotZero() {
        val report = SppbJson.parseAnalysis(zero, setOf("balance", "walk"))
        val restored = SppbJson.parseReport(SppbJson.toJson(report))
        assertEquals(0, restored.item("balance")?.score)
        assertNull(restored.item("walk")?.score)
        assertEquals("没有越线", restored.item("walk")?.error)
        assertEquals(4, AssessmentRecord("real-1", "", "A", "", report = restored).displayFull)
        assertFalse(PlainLanguage.totalBand(0, 1).contains("12"))
        assertTrue(PlainLanguage.totalBand(10, 3).contains("12"))
    }

    @Test fun invalidReportsNeverBecomeRecords() {
        listOf("{}", """{"report":{}}""", zero.replace("score\":0", "score\":5"),
            zero.replace("score\":0", "score\":null"), zero.replace("full\":4", "full\":12"),
            zero.replace("total\":0", "total\":4")).forEach { text ->
            assertTrue(text, runCatching { SppbJson.parseAnalysis(text, setOf("balance", "walk")) }.isFailure)
        }
        assertThrows(IllegalArgumentException::class.java) { SppbJson.parseAnalysis(zero, setOf("sts")) }
    }

    @Test fun timeIntervalsExcludePreparationAndSumToReportedDuration() {
        val sts = SppbJson.parseSts("""{"total_seconds":10.963,"rep_times":[5.965,8.497,11.13,13.929,16.928]}""")
        assertEquals(4, sts.repSeconds.size)
        assertEquals(sts.totalSeconds!!, sts.repSeconds.sum(), 1e-6)
    }

    @Test fun detailsAndQualitySurviveHistoryReload() {
        val data = JSONObject(zero).getJSONObject("report")
        data.getJSONArray("items").getJSONObject(0).put("detail", JSONObject("""{"total_possible":3,"score":0}"""))
        data.put("quality", JSONObject("""{"walk":{"ok":false,"issues":["检出率偏低"],"metrics":{"detect_ratio":0.47}}}"""))
        val restored = SppbJson.parseReport(SppbJson.toJson(SppbJson.parseReport(data)))
        assertEquals(4, SppbJson.parseBalance(restored.item("balance")!!.detailRaw).totalPossible)
        assertEquals(0.47, restored.quality.getValue("walk").detectRatio!!, 1e-6)
        assertEquals(listOf("检出率偏低"), restored.quality.getValue("walk").issues)
    }

    @Test fun historyNeverConnectsDifferentPeopleOrAnonymousRecords() {
        fun record(t: Long, code: String) = AssessmentRecord("real-$t", "", code, "", report = SppbReportDto(), savedAtMs = t)
        val entries = listOf(record(3, "A"), record(1, "A"), record(2, "B"))
        assertEquals(listOf(1L, 3L), trendRecords(entries).map { it.savedAtMs })
        val anonymous = entries + record(4, "") + record(5, "")
        assertEquals(listOf(5L), trendRecords(anonymous).map { it.savedAtMs })
        assertTrue(trendRecords(emptyList()).isEmpty())
    }
}
