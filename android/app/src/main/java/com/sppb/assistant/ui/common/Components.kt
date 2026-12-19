package com.sppb.assistant.ui.common

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.statusBars
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.sppb.assistant.ui.PlainLanguage
import com.sppb.assistant.ui.Tone
import com.sppb.assistant.ui.theme.Space
import com.sppb.assistant.ui.theme.SppbIcons
import com.sppb.assistant.ui.theme.Touch
import com.sppb.assistant.ui.theme.TypeTokens
import com.sppb.assistant.ui.theme.semantic

/**
 * 通用界面零件。原则：
 *  - 所有可点区域 ≥ 48dp（[Touch.Min]）；
 *  - 不用纯图标表达含义，图标永远配文字（[SppbIcon] 只是装饰）；
 *  - 语义色一律「底色 + 文字」，不靠颜色单独传意。
 */

// ---------------------------------------------------------------------------
// 页面骨架
// ---------------------------------------------------------------------------
@Composable
fun SppbScreen(
    title: String,
    onBack: (() -> Unit)? = null,
    subtitle: String? = null,
    actions: @Composable RowScope.() -> Unit = {},
    content: @Composable ColumnScope.() -> Unit,
) {
    // 边到边下必须自己吃状态栏高度，否则标题会被系统时间压住
    Surface(modifier = Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
        Column(Modifier.fillMaxSize()) {
            Column(
                Modifier
                    .fillMaxWidth()
                    .windowInsetsPadding(WindowInsets.statusBars)
            ) {
                TopBar(title = title, subtitle = subtitle, onBack = onBack, actions = actions)
            }
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = Space.Screen)
                    .navigationBarsPadding(),
                content = content,
            )
        }
    }
}

@Composable
fun TopBar(
    title: String,
    subtitle: String? = null,
    onBack: (() -> Unit)? = null,
    actions: @Composable RowScope.() -> Unit = {},
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .heightIn(min = 64.dp)
            .padding(start = if (onBack != null) 4.dp else Space.Screen, end = Space.S, top = Space.S, bottom = Space.S),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        if (onBack != null) {
            IconButton(onClick = onBack, modifier = Modifier.size(Touch.IconButton)) {
                Icon(SppbIcons.ArrowBack, contentDescription = "返回", tint = MaterialTheme.colorScheme.onBackground)
            }
        }
        Column(Modifier.weight(1f)) {
            Text(
                title,
                style = TypeTokens.TitleL,
                color = MaterialTheme.colorScheme.onBackground,
            )
            subtitle?.let {
                Text(it, style = TypeTokens.Caption, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
        Row(verticalAlignment = Alignment.CenterVertically, content = actions)
    }
}

// ---------------------------------------------------------------------------
// 卡片
// ---------------------------------------------------------------------------
@Composable
fun SppbCard(
    modifier: Modifier = Modifier,
    onClick: (() -> Unit)? = null,
    container: Color = MaterialTheme.colorScheme.surface,
    content: @Composable ColumnScope.() -> Unit,
) {
    if (onClick != null) {
        Surface(
            onClick = onClick,
            modifier = modifier.fillMaxWidth(),
            shape = MaterialTheme.shapes.large,
            color = container,
        ) {
            Column(Modifier.padding(Space.L), content = content)
        }
    } else {
        Surface(
            modifier = modifier.fillMaxWidth(),
            shape = MaterialTheme.shapes.large,
            color = container,
        ) {
            Column(Modifier.padding(Space.L), content = content)
        }
    }
}

/** 小节标题：左侧一条主色竖线，便于扫读。 */
@Composable
fun SectionTitle(text: String, modifier: Modifier = Modifier) {
    Row(modifier = modifier.padding(top = Space.M, bottom = Space.S), verticalAlignment = Alignment.CenterVertically) {
        Box(
            Modifier
                .size(width = 4.dp, height = 20.dp)
                .background(MaterialTheme.colorScheme.primary, RoundedCornerShape(2.dp))
        )
        Spacer(Modifier.width(Space.S))
        Text(text, style = TypeTokens.Title, color = MaterialTheme.colorScheme.onBackground)
    }
}

// ---------------------------------------------------------------------------
// 状态徽标（达标 / 待观察 / 未达标）
// ---------------------------------------------------------------------------
@Composable
fun ToneChip(text: String, tone: Tone, modifier: Modifier = Modifier) {
    val s = semantic
    val (bg, fg) = when (tone) {
        Tone.GOOD -> s.goodBg to s.good
        Tone.WARN -> s.warnBg to s.warn
        Tone.BAD -> s.badBg to s.bad
        Tone.MUTED, Tone.NEUTRAL -> MaterialTheme.colorScheme.surfaceVariant to MaterialTheme.colorScheme.onSurfaceVariant
    }
    Box(
        modifier = modifier
            .background(bg, RoundedCornerShape(999.dp))
            .padding(horizontal = 12.dp, vertical = 6.dp)
    ) {
        Text(text, style = TypeTokens.Label, color = fg, fontWeight = FontWeight.SemiBold, maxLines = 1)
    }
}

// ---------------------------------------------------------------------------
// 大号说明块（用户可读的长句）
// ---------------------------------------------------------------------------
enum class NoteKind { INFO, WARN, GOOD }

@Composable
fun NoteBox(
    text: String,
    modifier: Modifier = Modifier,
    kind: NoteKind = NoteKind.INFO,
    action: String? = null,
    onAction: (() -> Unit)? = null,
) {
    val s = semantic
    val bg: Color
    val fg: Color
    val icon: ImageVector
    when (kind) {
        NoteKind.INFO -> {
            bg = MaterialTheme.colorScheme.surfaceVariant
            fg = MaterialTheme.colorScheme.onSurfaceVariant
            icon = SppbIcons.Info
        }
        NoteKind.WARN -> {
            bg = s.warnBg
            fg = s.warn
            icon = SppbIcons.Warning
        }
        NoteKind.GOOD -> {
            bg = s.goodBg
            fg = s.good
            icon = SppbIcons.Check
        }
    }
    Row(
        modifier = modifier
            .fillMaxWidth()
            .background(bg, RoundedCornerShape(16.dp))
            .padding(Space.M),
        verticalAlignment = Alignment.Top,
    ) {
        Icon(icon, contentDescription = null, tint = fg, modifier = Modifier.size(22.dp))
        Spacer(Modifier.width(Space.S))
        Text(text, style = TypeTokens.Caption, color = fg, modifier = Modifier.weight(1f))
        if (action != null && onAction != null) {
            TextButton(onClick = onAction) {
                Text(action, style = TypeTokens.Label.copy(fontWeight = FontWeight.Bold), color = fg)
            }
        }
    }
}

/** 全局边界声明：每个页面底部都挂这一条（严格边界要求）。 */
@Composable
fun DisclaimerFooter(modifier: Modifier = Modifier) {
    Column(modifier = modifier.fillMaxWidth().padding(top = Space.M, bottom = Space.M)) {
        Text(
            PlainLanguage.DISCLAIMER,
            style = TypeTokens.Label,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        Spacer(Modifier.height(4.dp))
        Text(
            PlainLanguage.PRIVACY,
            style = TypeTokens.Label,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

/** 空状态：插画 + 一句解释 + 一个动作。 */
@Composable
fun EmptyState(
    illustration: @Composable () -> Unit,
    title: String,
    message: String,
    actionText: String? = null,
    onAction: (() -> Unit)? = null,
) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = Space.XXL),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        illustration()
        Spacer(Modifier.height(Space.L))
        Text(title, style = TypeTokens.TitleL, color = MaterialTheme.colorScheme.onBackground, textAlign = TextAlign.Center)
        Spacer(Modifier.height(Space.S))
        Text(
            message,
            style = TypeTokens.Body,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            textAlign = TextAlign.Center,
            modifier = Modifier.padding(horizontal = Space.M),
        )
        if (actionText != null && onAction != null) {
            Spacer(Modifier.height(Space.L))
            androidx.compose.material3.Button(
                onClick = onAction,
                modifier = Modifier.heightIn(min = Touch.Primary),
            ) { Text(actionText, style = TypeTokens.Body) }
        }
    }
}

// ---------------------------------------------------------------------------
// 分数环（结果页三项大字用）
// ---------------------------------------------------------------------------
@Composable
fun ScoreBadge(score: Int?, max: Int, modifier: Modifier = Modifier) {
    val tone = Tone.forScore(score, max)
    ToneChip(
        text = if (score == null) "未计分" else "$score / $max",
        tone = tone,
        modifier = modifier,
    )
}

/** 小图标 + 标题的行（列表项左侧）。 */
@Composable
fun IconTitleRow(
    icon: ImageVector,
    title: String,
    modifier: Modifier = Modifier,
    trailing: @Composable RowScope.() -> Unit = {},
) {
    Row(
        modifier = modifier.fillMaxWidth(),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(Space.S),
    ) {
        Icon(icon, contentDescription = null, tint = MaterialTheme.colorScheme.primary, modifier = Modifier.size(26.dp))
        Text(title, style = TypeTokens.Title, color = MaterialTheme.colorScheme.onSurface, modifier = Modifier.weight(1f))
        trailing()
    }
}
