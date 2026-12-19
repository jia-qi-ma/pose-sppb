package com.sppb.assistant.nav

import androidx.compose.runtime.Composable
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.remember

/**
 * 极简导航栈。**不用 navigation-compose**：本 app 只有 8 个页面、
 * 参数只有一个字符串，引一个额外依赖（还要防它的 lifecycle 版本冲突）
 * 不划算；页面也不需要深链。
 *
 * 若将来出现「多窗口恢复 / 深链 / 跨模块跳转」的需求，替换本文件即可，
 * 页面代码（它们只依赖 [NavKey] 与回调）一行都不用改。
 *
 * 实现用 [mutableStateListOf]：入栈 / 出栈都会触发重组，且栈内容可安全遍历。
 */
class NavState internal constructor(initial: NavKey) {
    private val stack = mutableStateListOf<NavKey>(initial)

    val current: NavKey get() = stack.last()
    val canGoBack: Boolean get() = stack.size > 1
    val size: Int get() = stack.size

    fun push(key: NavKey) {
        if (stack.last() == key) return
        stack.add(key)
    }

    /** 出栈；已经到栈底返回 false（由调用方决定是否退出 Activity）。 */
    fun pop(): Boolean {
        if (!canGoBack) return false
        stack.removeAt(stack.size - 1)
        return true
    }

    /** 用新页面**替换**栈顶（拍照完成 → 结果页，避免返回又回到采集页）。 */
    fun replaceTop(key: NavKey) {
        stack[stack.size - 1] = key
    }

    /** 回到首页并清空中间页。 */
    fun popToHome() {
        while (stack.size > 1) stack.removeAt(stack.size - 1)
    }
}

@Composable
fun rememberNavState(initial: NavKey = NavKey.Home): NavState =
    remember { NavState(initial) }
