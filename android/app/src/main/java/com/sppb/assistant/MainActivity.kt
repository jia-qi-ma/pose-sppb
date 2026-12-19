package com.sppb.assistant

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.ui.platform.LocalView
import androidx.core.view.WindowCompat
import com.sppb.assistant.nav.NavKey
import com.sppb.assistant.nav.rememberNavState
import com.sppb.assistant.ui.AppRoot
import com.sppb.assistant.ui.AssessmentViewModel
import com.sppb.assistant.ui.CaptureViewModel
import com.sppb.assistant.ui.theme.SppbTheme

/**
 * 单 Activity + 自管导航栈。
 *
 * - [CaptureViewModel]：相机/关键点采集链路（保持原样，未改动）；
 * - [AssessmentViewModel]：受试者信息 + 三项产物 + 结果仓库。
 *
 * 物理返回键先交给导航栈；栈底时交回系统（退出）。
 */
class MainActivity : ComponentActivity() {
    private val captureVm: CaptureViewModel by viewModels()
    private val assessmentVm: AssessmentViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // 边到边：只在启动页做一次，避免返回栈里反复调用造成闪烁。
        // 系统栏全透明，内容各自吃 insets（SppbScreen 顶栏 / 拍摄页顶部条）。
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.auto(android.graphics.Color.TRANSPARENT, android.graphics.Color.TRANSPARENT),
            navigationBarStyle = SystemBarStyle.auto(android.graphics.Color.TRANSPARENT, android.graphics.Color.TRANSPARENT),
        )
        setContent {
            SppbTheme {
                App()
            }
        }
    }

    @Composable
    private fun App() {
        val nav = rememberNavState()
        // 状态栏图标颜色跟随当前页面：浅色页面用深色图标；拍摄页是深底，用浅色图标。
        val view = LocalView.current
        val darkPage = nav.current is NavKey.Capture || androidx.compose.foundation.isSystemInDarkTheme()
        DisposableEffect(darkPage) {
            val window = (view.context as? android.app.Activity)?.window
            if (window != null) {
                WindowCompat.getInsetsController(window, view).run {
                    isAppearanceLightStatusBars = !darkPage
                    isAppearanceLightNavigationBars = !darkPage
                }
            }
            onDispose { }
        }
        BackHandler(enabled = nav.canGoBack) { nav.pop() }
        AppRoot(nav = nav, assessment = assessmentVm, captureVm = captureVm)
    }
}
