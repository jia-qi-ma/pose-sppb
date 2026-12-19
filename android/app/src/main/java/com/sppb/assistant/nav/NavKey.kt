package com.sppb.assistant.nav

/**
 * 页面身份。用「类型 + 参数」标识一个页面：
 * `NavKey.Subject`、`NavKey.Guide("sts")`、`NavKey.Result("real-...")`。
 * 参数参与 equals/hashCode，同一卡片反复点进去不会把栈顶重复压满。
 */
sealed class NavKey {
    data object Home : NavKey()
    data class Subject(val firstItem: String = com.sppb.assistant.data.ITEM_STS) : NavKey()
    data object History : NavKey()
    data object About : NavKey()
    data class Guide(val item: String) : NavKey()
    data class Capture(val item: String) : NavKey()
    data class Result(val recordId: String) : NavKey()
    data class Report(val recordId: String) : NavKey()
}
