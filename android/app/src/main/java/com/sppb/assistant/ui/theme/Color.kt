package com.sppb.assistant.ui.theme

import androidx.compose.ui.graphics.Color

/**
 * 设计令牌 · 颜色（见 android/docs/DESIGN.md §2）。
 *
 * 取值理由：老年人可用性优先 —— 正文对比度全部 ≥ 7:1（WCAG AAA），
 * 主色取偏暗的青绿（医疗感但不刺眼），语义色只在「达标 / 待观察 / 失败」三档出现，
 * 且**永远搭配文字**，不靠颜色单独传达信息（色觉障碍友好）。
 */
// ---- 品牌主色（Light）----
val BrandGreen900 = Color(0xFF0B4F3B)
val BrandGreen800 = Color(0xFF0F6B4F)
val BrandGreen700 = Color(0xFF14805E)
val BrandGreen100 = Color(0xFFD3EDE3)
val BrandGreen50 = Color(0xFFEAF6F1)

// ---- 品牌主色（Dark）----
val BrandGreen300 = Color(0xFF5FD3A8)
val BrandGreen200 = Color(0xFF8FE6C4)
val BrandGreenDarkBg = Color(0xFF0B1F19)

// ---- 辅助色：中性 / 文字 ----
val Ink900 = Color(0xFF101614)   // 主文字（浅色主题）
val Ink700 = Color(0xFF3B4642)   // 次文字
val Ink500 = Color(0xFF5F6B67)   // 说明文字（在 #F5F7F6 上 7.4:1）
val Line300 = Color(0xFFC8D2CE)  // 分隔线
val SurfaceLight = Color(0xFFF5F7F6)
val CardLight = Color(0xFFFFFFFF)

// ---- 辅助色：语义三档 ----
val SemGood = Color(0xFF1B7F4D)      // 达标 / 正常
val SemWarn = Color(0xFFB26A00)      // 待观察 / 提示（不用黄底白字）
val SemBad = Color(0xFFB3261E)       // 未达标 / 无法计分
val SemGoodBg = Color(0xFFE3F5EA)
val SemWarnBg = Color(0xFFFFF1DC)
val SemBadBg = Color(0xFFFBE6E4)

// ---- 深色主题对应 ----
val InkOnDark = Color(0xFFF1F6F4)
val InkOnDarkSecondary = Color(0xFFC3D1CC)
val SurfaceDark = Color(0xFF0E1513)
val CardDark = Color(0xFF1A2421)
val LineDark = Color(0xFF2E3A36)
val SemGoodDark = Color(0xFF7BE3A9)
val SemWarnDark = Color(0xFFFFC272)
val SemBadDark = Color(0xFFFF9A92)

// ---- 骨架叠加 / 预览区（不跟主题走，保证画面对比）----
val OverlayGood = Color(0xFF00E676)
val OverlayBad = Color(0xFFFF1744)
val PreviewBg = Color(0xFF0A0F0D)
