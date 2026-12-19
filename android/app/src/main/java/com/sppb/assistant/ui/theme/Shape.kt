package com.sppb.assistant.ui.theme

import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Shapes
import androidx.compose.runtime.Composable
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp

/**
 * 设计令牌 · 圆角与间距（见 android/docs/DESIGN.md §4）。
 *
 * 圆角偏大（16/20dp）是为了让卡片边界更柔和，但不超过 24dp，
 * 避免老年人把「胶囊形」误读成按钮。
 */
object Radius {
    val Card: Dp = 20.dp
    val Chip: Dp = 14.dp
    val Button: Dp = 16.dp
    val Sheet: Dp = 28.dp
    val Thumb: Dp = 8.dp
}

val SppbShapes = Shapes(
    extraSmall = RoundedCornerShape(8.dp),
    small = RoundedCornerShape(Radius.Chip),
    medium = RoundedCornerShape(Radius.Button),
    large = RoundedCornerShape(Radius.Card),
    extraLarge = RoundedCornerShape(Radius.Sheet),
)

/** 8dp 栅格：间距只允许取这几档。 */
object Space {
    val XS: Dp = 4.dp
    val S: Dp = 8.dp
    val M: Dp = 12.dp
    val L: Dp = 16.dp
    val XL: Dp = 24.dp
    val XXL: Dp = 32.dp
    /** 页面左右留白：手机竖屏下 20dp，兼顾「不挤」和「不浪费一屏」。 */
    val Screen: Dp = 20.dp
    /** 页面底部留白：至少这么高，保证最后一条不被手势条压住。 */
    val BottomInset: Dp = 32.dp
}

/** 触控区下限：48dp（Material 建议值），重要按钮实际用 56dp。 */
object Touch {
    val Min: Dp = 48.dp
    val Primary: Dp = 58.dp
    val IconButton: Dp = 52.dp
}

/** 常用尺寸组合：一次拿到「左右留白 + 底部留白」。 */
@Composable
fun screenPadding(): androidx.compose.foundation.layout.PaddingValues =
    androidx.compose.foundation.layout.PaddingValues(
        start = Space.Screen, end = Space.Screen,
        top = Space.S, bottom = Space.BottomInset,
    )
