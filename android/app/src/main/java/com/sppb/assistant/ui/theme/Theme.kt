package com.sppb.assistant.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color

/**
 * 主题入口。深浅色都经过手工配平，**不**依赖 Material 动态取色（dynamicColor），
 * 因为动态取色会把主色变成用户壁纸色，破坏「达标 / 未达标」语义色的一致性。
 */

private val LightColors = lightColorScheme(
    primary = BrandGreen800,
    onPrimary = Color.White,
    primaryContainer = BrandGreen100,
    onPrimaryContainer = BrandGreen900,
    secondary = BrandGreen700,
    onSecondary = Color.White,
    secondaryContainer = BrandGreen50,
    onSecondaryContainer = BrandGreen900,
    tertiary = SemWarn,
    onTertiary = Color.White,
    background = SurfaceLight,
    onBackground = Ink900,
    surface = CardLight,
    onSurface = Ink900,
    surfaceVariant = BrandGreen50,
    onSurfaceVariant = Ink700,
    outline = Line300,
    outlineVariant = Line300,
    error = SemBad,
    onError = Color.White,
    errorContainer = SemBadBg,
    onErrorContainer = Color(0xFF410E0B),
)

private val DarkColors = darkColorScheme(
    primary = BrandGreen300,
    onPrimary = Color(0xFF00281B),
    primaryContainer = BrandGreen900,
    onPrimaryContainer = BrandGreen100,
    secondary = BrandGreen200,
    onSecondary = Color(0xFF00281B),
    secondaryContainer = BrandGreenDarkBg,
    onSecondaryContainer = BrandGreen200,
    tertiary = SemWarnDark,
    onTertiary = Color(0xFF3D2500),
    background = SurfaceDark,
    onBackground = InkOnDark,
    surface = CardDark,
    onSurface = InkOnDark,
    surfaceVariant = Color(0xFF16201D),
    onSurfaceVariant = InkOnDarkSecondary,
    outline = LineDark,
    outlineVariant = LineDark,
    error = SemBadDark,
    onError = Color(0xFF3B0A08),
    errorContainer = Color(0xFF5E1512),
    onErrorContainer = Color(0xFFFFDAD6),
)

/** 语义色三元组：达标 / 待观察 / 未达标，随主题切换。 */
data class SemanticColors(
    val good: Color,
    val goodBg: Color,
    val warn: Color,
    val warnBg: Color,
    val bad: Color,
    val badBg: Color,
    val overlayLine: Color,
    val overlayBad: Color,
    val previewBg: Color,
)

val LightSemantic = SemanticColors(
    good = SemGood, goodBg = SemGoodBg,
    warn = SemWarn, warnBg = SemWarnBg,
    bad = SemBad, badBg = SemBadBg,
    overlayLine = OverlayGood, overlayBad = OverlayBad, previewBg = PreviewBg,
)

val DarkSemantic = SemanticColors(
    good = SemGoodDark, goodBg = Color(0xFF12301F),
    warn = SemWarnDark, warnBg = Color(0xFF33240A),
    bad = SemBadDark, badBg = Color(0xFF3A1512),
    overlayLine = OverlayGood, overlayBad = OverlayBad, previewBg = PreviewBg,
)

val LocalSemanticColors = staticCompositionLocalOf { LightSemantic }

/** 当前是否深色主题（语义色访问器用）。 */
val semantic: SemanticColors
    @Composable get() = LocalSemanticColors.current

@Composable
fun SppbTheme(
    darkTheme: Boolean = isSystemInDarkTheme(),
    content: @Composable () -> Unit,
) {
    CompositionLocalProvider(
        LocalSemanticColors provides if (darkTheme) DarkSemantic else LightSemantic
    ) {
        MaterialTheme(
            colorScheme = if (darkTheme) DarkColors else LightColors,
            typography = SppbTypography,
            shapes = SppbShapes,
            content = content,
        )
    }
}
