package com.folio.reader.ui.theme

import androidx.compose.runtime.Immutable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontFamily

@Immutable
data class FolioColors(
    val isDark: Boolean,
    val bgShelf: Color,
    val surface: Color,
    val surfaceAlt: Color,
    val border: Color,
    val borderStrong: Color,
    val ink: Color,
    val muted: Color,
    val subtle: Color,
    val accent: Color,
    val accentHover: Color,
    val accentSoft: Color,
    val danger: Color,
    val heatmapLevels: List<Color>,
    val heatmapEmptyBorder: Color,
    val coverBorder: Color,
    val coverBorderHover: Color,
)

val LightFolioColors = FolioColors(
    isDark = false,
    bgShelf = Color(0xFFF5F2EB),
    surface = Color(0xFFFDFCF9),
    surfaceAlt = Color(0xFFEFEBE2),
    border = Color(0xFFE1DBD0),
    borderStrong = Color(0xFFCBC2B3),
    ink = Color(0xFF1E1C19),
    muted = Color(0xFF6D685E),
    subtle = Color(0xFF8F8A7E),
    accent = Color(0xFF9A4329),
    accentHover = Color(0xFF81351F),
    accentSoft = Color(0xFFEFE2DB),
    danger = Color(0xFF8E2F23),
    heatmapLevels = listOf(
        Color(0xFFEAE5DA),
        Color(0xFFE6C9BC),
        Color(0xFFD0967F),
        Color(0xFFB46245),
        Color(0xFF9A4329),
    ),
    heatmapEmptyBorder = Color(0x121E1C19),
    coverBorder = Color(0xFFD5CEC1),
    coverBorderHover = Color(0xFFB9AF9F),
)

val DarkFolioColors = FolioColors(
    isDark = true,
    bgShelf = Color(0xFF181614),
    surface = Color(0xFF211E1B),
    surfaceAlt = Color(0xFF2A2622),
    border = Color(0xFF332E29),
    borderStrong = Color(0xFF48413A),
    ink = Color(0xFFEAE5DC),
    muted = Color(0xFFA39B8F),
    subtle = Color(0xFF7A7368),
    accent = Color(0xFFC86D4F),
    accentHover = Color(0xFFD97F60),
    accentSoft = Color(0xFF3D2820),
    danger = Color(0xFFC95A4B),
    heatmapLevels = listOf(
        Color(0xFF24211E),
        Color(0xFF4A2F26),
        Color(0xFF744233),
        Color(0xFFA0563E),
        Color(0xFFC86D4F),
    ),
    heatmapEmptyBorder = Color(0x14EAE5DC),
    coverBorder = Color(0xFF3E3832),
    coverBorderHover = Color(0xFF5A5248),
)

@Immutable
data class ReaderPalette(
    val key: String,
    val label: String,
    val surround: Color,
    val chromeBg: Color,
    val chromeBorder: Color,
    val ink: Color,
    val muted: Color,
    val subtle: Color,
    val accent: Color,
    val surface: Color,
)

val ReaderPalettes = mapOf(
    "paper" to ReaderPalette(
        key = "paper",
        label = "Paper",
        surround = Color(0xFFF6F2E9),
        chromeBg = Color(0xFFFAF7F0),
        chromeBorder = Color(0xFFE3DDD1),
        ink = Color(0xFF1E1C19),
        muted = Color(0xFF6D685E),
        subtle = Color(0xFF8F8A7E),
        accent = Color(0xFF9A4329),
        surface = Color(0xFFFDFCF9),
    ),
    "white" to ReaderPalette(
        key = "white",
        label = "White",
        surround = Color(0xFFFFFFFF),
        chromeBg = Color(0xFFFAFAF8),
        chromeBorder = Color(0xFFE5E3DE),
        ink = Color(0xFF1E1C19),
        muted = Color(0xFF69665F),
        subtle = Color(0xFF8D8A82),
        accent = Color(0xFF9A4329),
        surface = Color(0xFFFFFFFF),
    ),
    "night" to ReaderPalette(
        key = "night",
        label = "Night",
        surround = Color(0xFF171614),
        chromeBg = Color(0xFF1F1D1A),
        chromeBorder = Color(0xFF322F2A),
        ink = Color(0xFFEAE5DC),
        muted = Color(0xFF9F988C),
        subtle = Color(0xFF757066),
        accent = Color(0xFFC86D4F),
        surface = Color(0xFF23211D),
    ),
)

fun readerPalette(key: String): ReaderPalette = ReaderPalettes[key] ?: ReaderPalettes.getValue("paper")

val FolioSerif = FontFamily.Serif
val FolioSans = FontFamily.SansSerif

val LocalFolioColors = staticCompositionLocalOf { DarkFolioColors }
