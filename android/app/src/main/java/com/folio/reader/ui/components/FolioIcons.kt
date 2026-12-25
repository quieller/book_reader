package com.folio.reader.ui.components

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.size
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp

enum class FolioIconKind {
    Plus,
    Search,
    More,
    ArrowLeft,
    Bookmark,
    SidebarLeft,
    Switcher,
    Continuous,
    SinglePage,
    Sun,
    Moon,
    Invert,
    Settings,
    Close,
    ChevronLeft,
    ChevronRight,
    ChevronDown,
}

@Composable
fun FolioIcon(
    kind: FolioIconKind,
    tint: Color,
    size: Dp = 18.dp,
    filled: Boolean = false,
    modifier: Modifier = Modifier,
) {
    Canvas(modifier = modifier.size(size)) {
        val u = this.size.minDimension / 24f
        val stroke = Stroke(width = 1.7f * u, cap = StrokeCap.Round, join = StrokeJoin.Round)
        fun pt(x: Float, y: Float) = Offset(x * u, y * u)

        when (kind) {
            FolioIconKind.Plus -> {
                drawLine(tint, pt(12f, 5f), pt(12f, 19f), stroke.width, stroke.cap)
                drawLine(tint, pt(5f, 12f), pt(19f, 12f), stroke.width, stroke.cap)
            }
            FolioIconKind.Search -> {
                drawCircle(tint, radius = 6.5f * u, center = pt(10.5f, 10.5f), style = stroke)
                drawLine(tint, pt(15.5f, 15.5f), pt(20f, 20f), stroke.width, stroke.cap)
            }
            FolioIconKind.More -> {
                drawCircle(tint, radius = 1.5f * u, center = pt(6f, 12f))
                drawCircle(tint, radius = 1.5f * u, center = pt(12f, 12f))
                drawCircle(tint, radius = 1.5f * u, center = pt(18f, 12f))
            }
            FolioIconKind.ArrowLeft -> {
                drawLine(tint, pt(19f, 12f), pt(5f, 12f), stroke.width, stroke.cap)
                val p = Path().apply {
                    moveTo(11f * u, 6f * u)
                    lineTo(5f * u, 12f * u)
                    lineTo(11f * u, 18f * u)
                }
                drawPath(p, tint, style = stroke)
            }
            FolioIconKind.Bookmark -> {
                val p = Path().apply {
                    moveTo(7f * u, 4f * u)
                    lineTo(17f * u, 4f * u)
                    lineTo(17f * u, 20f * u)
                    lineTo(12f * u, 16.2f * u)
                    lineTo(7f * u, 20f * u)
                    close()
                }
                if (filled) drawPath(p, tint)
                drawPath(p, tint, style = stroke)
            }
            FolioIconKind.SidebarLeft -> {
                drawRoundRect(tint, pt(3.5f, 4.5f), Size(17f * u, 15f * u), CornerRadius(2f * u), style = stroke)
                drawLine(tint, pt(9f, 4.5f), pt(9f, 19.5f), stroke.width, stroke.cap)
            }
            FolioIconKind.Switcher -> {
                drawRect(tint, pt(4.5f, 6.5f), Size(4f * u, 11f * u), style = stroke)
                drawRect(tint, pt(10.5f, 6.5f), Size(4f * u, 11f * u), style = stroke)
                drawLine(tint, pt(17f, 7f), pt(19.8f, 17f), stroke.width, stroke.cap)
            }
            FolioIconKind.Continuous -> {
                drawRoundRect(tint, pt(5f, 3.5f), Size(14f * u, 7f * u), CornerRadius(1.2f * u), style = stroke)
                drawRoundRect(tint, pt(5f, 13.5f), Size(14f * u, 7f * u), CornerRadius(1.2f * u), style = stroke)
            }
            FolioIconKind.SinglePage -> {
                drawRoundRect(tint, pt(5.5f, 3.5f), Size(13f * u, 17f * u), CornerRadius(1.5f * u), style = stroke)
                drawLine(tint, pt(8.5f, 8.5f), pt(15.5f, 8.5f), stroke.width, stroke.cap)
                drawLine(tint, pt(8.5f, 12f), pt(15.5f, 12f), stroke.width, stroke.cap)
                drawLine(tint, pt(8.5f, 15.5f), pt(13f, 15.5f), stroke.width, stroke.cap)
            }
            FolioIconKind.Sun -> {
                drawCircle(tint, radius = 4f * u, center = pt(12f, 12f), style = stroke)
                val rays = listOf(
                    pt(12f, 3f) to pt(12f, 5f),
                    pt(12f, 19f) to pt(12f, 21f),
                    pt(3f, 12f) to pt(5f, 12f),
                    pt(19f, 12f) to pt(21f, 12f),
                    pt(5.6f, 5.6f) to pt(7f, 7f),
                    pt(17f, 17f) to pt(18.4f, 18.4f),
                    pt(18.4f, 5.6f) to pt(17f, 7f),
                    pt(7f, 17f) to pt(5.6f, 18.4f),
                )
                rays.forEach { (a, b) -> drawLine(tint, a, b, stroke.width, stroke.cap) }
            }
            FolioIconKind.Moon -> {
                val p = Path().apply {
                    moveTo(19f * u, 14.3f * u)
                    cubicTo(17.7f * u, 18.2f * u, 13.7f * u, 20.4f * u, 9.8f * u, 19.6f * u)
                    cubicTo(5.8f * u, 18.7f * u, 3.2f * u, 15f * u, 4.1f * u, 11f * u)
                    cubicTo(4.7f * u, 7.9f * u, 7f * u, 5.5f * u, 9.9f * u, 4.8f * u)
                    cubicTo(8.5f * u, 8.2f * u, 9.9f * u, 12.1f * u, 13.3f * u, 13.7f * u)
                    cubicTo(15.1f * u, 14.6f * u, 17.2f * u, 14.8f * u, 19f * u, 14.3f * u)
                    close()
                }
                drawPath(p, tint, style = stroke)
            }
            FolioIconKind.Invert -> {
                drawCircle(tint, radius = 7.5f * u, center = pt(12f, 12f), style = stroke)
                drawArc(
                    color = tint,
                    startAngle = -90f,
                    sweepAngle = 180f,
                    useCenter = true,
                    topLeft = pt(4.5f, 4.5f),
                    size = Size(15f * u, 15f * u),
                )
            }
            FolioIconKind.Settings -> {
                drawCircle(tint, radius = 3f * u, center = pt(12f, 12f), style = stroke)
                val spokes = listOf(
                    pt(12f, 3.5f) to pt(12f, 5.8f),
                    pt(12f, 18.2f) to pt(12f, 20.5f),
                    pt(3.5f, 12f) to pt(5.8f, 12f),
                    pt(18.2f, 12f) to pt(20.5f, 12f),
                    pt(6f, 6f) to pt(7.6f, 7.6f),
                    pt(16.4f, 16.4f) to pt(18f, 18f),
                    pt(18f, 6f) to pt(16.4f, 7.6f),
                    pt(7.6f, 16.4f) to pt(6f, 18f),
                )
                spokes.forEach { (a, b) -> drawLine(tint, a, b, stroke.width, stroke.cap) }
            }
            FolioIconKind.Close -> {
                drawLine(tint, pt(6.5f, 6.5f), pt(17.5f, 17.5f), stroke.width, stroke.cap)
                drawLine(tint, pt(17.5f, 6.5f), pt(6.5f, 17.5f), stroke.width, stroke.cap)
            }
            FolioIconKind.ChevronLeft -> {
                val p = Path().apply {
                    moveTo(14.5f * u, 6.5f * u)
                    lineTo(9f * u, 12f * u)
                    lineTo(14.5f * u, 17.5f * u)
                }
                drawPath(p, tint, style = stroke)
            }
            FolioIconKind.ChevronRight -> {
                val p = Path().apply {
                    moveTo(9.5f * u, 6.5f * u)
                    lineTo(15f * u, 12f * u)
                    lineTo(9.5f * u, 17.5f * u)
                }
                drawPath(p, tint, style = stroke)
            }
            FolioIconKind.ChevronDown -> {
                val p = Path().apply {
                    moveTo(6.5f * u, 9.5f * u)
                    lineTo(12f * u, 15f * u)
                    lineTo(17.5f * u, 9.5f * u)
                }
                drawPath(p, tint, style = stroke)
            }
        }
    }
}
