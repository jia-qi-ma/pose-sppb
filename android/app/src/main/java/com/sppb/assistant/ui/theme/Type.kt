package com.sppb.assistant.ui.theme

import androidx.compose.material3.Typography
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp

/**
 * 设计令牌 · 字号阶梯（见 android/docs/DESIGN.md §3）。
 *
 * 基线：正文 [TypeTokens.Body] = 18sp，比 Material 默认 16sp 大一档；
 * 行高一律 ≥ 1.45 倍，方便远距离阅读。
 * 使用者在系统设置里调大字号时，本 app 全部跟随 sp 缩放，不写死 dp 文字。
 */
object TypeTokens {
    val Display = TextStyle(fontSize = 40.sp, lineHeight = 48.sp, fontWeight = FontWeight.Bold)
    val TitleXL = TextStyle(fontSize = 30.sp, lineHeight = 38.sp, fontWeight = FontWeight.Bold)
    val TitleL = TextStyle(fontSize = 25.sp, lineHeight = 32.sp, fontWeight = FontWeight.Bold)
    val Title = TextStyle(fontSize = 21.sp, lineHeight = 28.sp, fontWeight = FontWeight.SemiBold)
    val Body = TextStyle(fontSize = 18.sp, lineHeight = 27.sp, fontWeight = FontWeight.Normal)
    val BodyStrong = TextStyle(fontSize = 18.sp, lineHeight = 27.sp, fontWeight = FontWeight.SemiBold)
    val Caption = TextStyle(fontSize = 16.sp, lineHeight = 24.sp, fontWeight = FontWeight.Normal)
    val Label = TextStyle(fontSize = 15.sp, lineHeight = 20.sp, fontWeight = FontWeight.Medium)
    /** 数字读数：用于分数、计时，字宽稳定不跳动。 */
    val NumberXL = TextStyle(fontSize = 44.sp, lineHeight = 50.sp, fontWeight = FontWeight.Bold)
    val Number = TextStyle(fontSize = 24.sp, lineHeight = 30.sp, fontWeight = FontWeight.SemiBold)
}

val SppbTypography = Typography(
    displayLarge = TypeTokens.Display,
    displayMedium = TypeTokens.TitleXL,
    headlineLarge = TypeTokens.TitleXL.copy(fontSize = 28.sp),
    headlineMedium = TypeTokens.TitleL,
    headlineSmall = TypeTokens.Title,
    titleLarge = TypeTokens.Title,
    titleMedium = TypeTokens.BodyStrong,
    titleSmall = TypeTokens.Label,
    bodyLarge = TypeTokens.Body,
    bodyMedium = TypeTokens.Caption,
    bodySmall = TypeTokens.Label,
    labelLarge = TypeTokens.Label.copy(fontSize = 16.sp, lineHeight = 22.sp),
    labelMedium = TypeTokens.Label,
    labelSmall = TypeTokens.Label.copy(fontSize = 14.sp, lineHeight = 18.sp),
)
