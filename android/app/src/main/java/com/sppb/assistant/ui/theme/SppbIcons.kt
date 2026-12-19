package com.sppb.assistant.ui.theme

import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.graphics.vector.PathParser
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp

/**
 * 线性图标（Material Symbols 的 24dp 路径，CC BY 4.0）。
 *
 * 为什么不用 `material-icons-extended`：
 *   1) 那个包会往 APK 里塞上千个图标 ≈ 数 MB，本 app 只用十来个；
 *   2) 图标清单要跟着设计稿走，内联之后改起来是改一个文件。
 * 路径字符串由 PathParser 解析成 ImageVector，用法与 `Icons.Filled.X` 完全一致。
 */
object SppbIcons {
    private fun icon(name: String, pathData: String, size: Dp = 24.dp): ImageVector =
        routeIcon(name, pathData, size)

    /**
     * ImageVector.Builder 在 Compose BOM 2025.09 的 API 里，`addPath` 把「节点列表」
     * 和「PathData」拆成了两个参数（前者可省略）。这里显式传 `pathData =`，
     * 就不会被 Kotlin 当成位置参数去匹配 `List<PathNode>`。
     */
    private fun routeIcon(name: String, pathData: String, size: Dp): ImageVector {
        val nodes = PathParser().parsePathString(pathData).toNodes()
        return ImageVector.Builder(
            name = name,
            defaultWidth = size,
            defaultHeight = size,
            viewportWidth = 24f,
            viewportHeight = 24f,
        ).addPath(pathData = nodes, fill = androidx.compose.ui.graphics.SolidColor(Color.Black)).build()
    }

    private val cache = HashMap<String, ImageVector>()
    private fun cached(key: String, build: () -> ImageVector): ImageVector =
        cache.getOrPut(key, build)

    val Home: ImageVector get() = cached("home") { icon("home", "M10 20v-6h4v6h5v-8h3L12 3 2 12h3v8z") }
    val ArrowBack: ImageVector get() = cached("back") {
        icon("arrow_back", "M20 11H7.83l5.59-5.59L12 4l-8 8 8 8 1.41-1.41L7.83 13H20v-2z")
    }
    val ChevronRight: ImageVector get() = cached("chev") {
        icon("chevron_right", "M10 6L8.59 7.41 13.17 12l-4.58 4.59L10 18l6-6z")
    }
    val Camera: ImageVector get() = cached("camera") {
        icon("photo_camera", "M12 15.2a3.2 3.2 0 1 1 0-6.4 3.2 3.2 0 0 1 0 6.4zM9 2L7.17 4H4a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V6a2 2 0 0 0-2-2h-3.17L15 2H9zm3 15a5 5 0 1 1 0-10 5 5 0 0 1 0 10z")
    }
    val Video: ImageVector get() = cached("video") {
        icon("video_library", "M4 6H2v14a2 2 0 0 0 2 2h14v-2H4V6zm16-4H8a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V4a2 2 0 0 0-2-2zm-8 12.5v-9l6 4.5-6 4.5z")
    }
    val History: ImageVector get() = cached("history") {
        icon("history", "M13 3a9 9 0 0 0-9 9H1l3.89 3.89.07.14L9 12H6a7 7 0 1 1 7 7c-1.93 0-3.68-.79-4.94-2.06l-1.42 1.42A8.954 8.954 0 0 0 13 21a9 9 0 0 0 0-18zm-1 5v5l4.28 2.54.72-1.21-3.5-2.08V8H12z")
    }
    val Share: ImageVector get() = cached("share") {
        icon("share", "M18 16.08c-.76 0-1.44.3-1.96.77L8.91 12.7c.05-.23.09-.46.09-.7s-.04-.47-.09-.7l7.05-4.11c.54.5 1.25.81 2.04.81a3 3 0 1 0-3-3c0 .24.04.47.09.7L8.04 9.81A2.99 2.99 0 0 0 3 12a3 3 0 0 0 5.04 2.19l7.12 4.16c-.05.21-.08.43-.08.65a2.92 2.92 0 1 0 2.92-2.92z")
    }
    val Print: ImageVector get() = cached("print") {
        icon("print", "M19 8H5a3 3 0 0 0-3 3v6h4v4h12v-4h4v-6a3 3 0 0 0-3-3zm-3 11H8v-5h8v5zm3-7a1 1 0 1 1 0-2 1 1 0 0 1 0 2zm-1-9H6v4h12V3z")
    }
    val Check: ImageVector get() = cached("check") { icon("check", "M9 16.17L4.83 12l-1.42 1.41L9 19 21 7l-1.41-1.41z") }
    val Close: ImageVector get() = cached("close") {
        icon("close", "M19 6.41L17.59 5 12 10.59 6.41 5 5 6.41 10.59 12 5 17.59 6.41 19 12 13.41 17.59 19 19 17.59 13.41 12z")
    }
    val Info: ImageVector get() = cached("info") {
        icon("info", "M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zm1 15h-2v-6h2v6zm0-8h-2V7h2v2z")
    }
    val Warning: ImageVector get() = cached("warn") {
        icon("warning", "M1 21h22L12 2 1 21zm12-3h-2v-2h2v2zm0-4h-2v-4h2v4z")
    }
    val Person: ImageVector get() = cached("person") {
        icon("person", "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zm0 2c-2.67 0-8 1.34-8 4v2h16v-2c0-2.66-5.33-4-8-4z")
    }
    val Play: ImageVector get() = cached("play") { icon("play", "M8 5v14l11-7z") }
    val Stop: ImageVector get() = cached("stop") { icon("stop", "M6 6h12v12H6z") }
    val Edit: ImageVector get() = cached("edit") {
        icon("edit", "M3 17.25V21h3.75L17.81 9.94l-3.75-3.75L3 17.25zM20.71 7.04a1 1 0 0 0 0-1.41l-2.34-2.34a1 1 0 0 0-1.41 0l-1.83 1.83 3.75 3.75 1.83-1.83z")
    }
    val Chart: ImageVector get() = cached("chart") {
        icon("trending_up", "M16 6l2.29 2.29-4.88 4.88-4-4L2 16.59 3.41 18l6-6 4 4 6.3-6.29L22 12V6z")
    }
    val Delete: ImageVector get() = cached("delete") {
        icon("delete", "M6 19a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2V7H6v12zM19 4h-3.5l-1-1h-5l-1 1H5v2h14V4z")
    }
}

/**
 * 便捷图标：统一的尺寸与颜色，触控区由调用方用 [Modifier.size] 控制到 ≥48dp。
 * 走的是 Compose 标准 `Icon` 管线，ImageVector 会按 dp 正确缩放。
 */
@Composable
fun SppbIcon(
    vector: ImageVector,
    contentDescription: String?,
    modifier: Modifier = Modifier,
    tint: Color = androidx.compose.material3.LocalContentColor.current,
    size: Dp = 26.dp,
) {
    androidx.compose.material3.Icon(
        imageVector = vector,
        contentDescription = contentDescription,
        modifier = modifier.defaultMinSize(size, size),
        tint = tint,
    )
}
