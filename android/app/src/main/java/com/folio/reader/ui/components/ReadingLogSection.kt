package com.folio.reader.ui.components

import android.graphics.Paint
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.nativeCanvas
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.folio.reader.data.DayDetailRow
import com.folio.reader.data.FolioFormat
import com.folio.reader.data.HeatmapPayload
import com.folio.reader.ui.theme.FolioSerif
import com.folio.reader.ui.theme.LocalFolioColors

@Composable
fun QuietSegmentedSwitch(
    options: List<Pair<String, String>>,
    selectedKey: String,
    onSelect: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    val colors = LocalFolioColors.current
    Row(
        modifier = modifier,
        horizontalArrangement = Arrangement.spacedBy(2.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        options.forEach { (key, label) ->
            val active = key == selectedKey
            Box(
                modifier = Modifier
                    .clip(RoundedCornerShape(3.dp))
                    .background(if (active) colors.surfaceAlt else Color.Transparent)
                    .then(
                        if (active) {
                            Modifier.border(1.dp, colors.border, RoundedCornerShape(3.dp))
                        } else {
                            Modifier
                        },
                    )
                    .clickable { onSelect(key) }
                    .padding(horizontal = 8.dp, vertical = 4.dp),
            ) {
                Text(
                    text = label,
                    fontSize = 11.sp,
                    fontWeight = if (active) FontWeight.Medium else FontWeight.Normal,
                    color = if (active) colors.ink else colors.muted,
                )
            }
        }
    }
}

@Composable
fun ReadingLogSection(
    payload: HeatmapPayload,
    rangeKey: String,
    metricKey: String,
    selectedDate: String?,
    dayDetails: List<DayDetailRow>,
    onRangeChange: (String) -> Unit,
    onMetricChange: (String) -> Unit,
    onDateTap: (String?) -> Unit,
) {
    val colors = LocalFolioColors.current
    val density = LocalDensity.current

    Column(
        modifier = Modifier
            .fillMaxWidth()
            .padding(top = 18.dp, bottom = 20.dp),
    ) {
        // Heading + controls
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Text(
                text = "Reading Log",
                fontFamily = FolioSerif,
                fontSize = 17.sp,
                fontWeight = FontWeight.Medium,
                color = colors.ink,
            )
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                QuietSegmentedSwitch(
                    options = listOf("12w" to "12w", "26w" to "26w", "1y" to "1y"),
                    selectedKey = rangeKey,
                    onSelect = onRangeChange,
                )
                Box(
                    modifier = Modifier
                        .width(1.dp)
                        .height(14.dp)
                        .background(colors.border),
                )
                QuietSegmentedSwitch(
                    options = listOf("minutes" to "Min", "pages" to "Pages"),
                    selectedKey = metricKey,
                    onSelect = onMetricChange,
                )
            }
        }

        Spacer(modifier = Modifier.height(6.dp))

        // Plain factual summary stats
        val totalTxt = if (metricKey == "pages") {
            "${payload.totalPages} p."
        } else {
            FolioFormat.formatDuration(payload.totalSeconds)
        }
        Text(
            text = "Active days: ${payload.activeDays}  ·  Streak: ${payload.currentStreak}d  ·  Longest: ${payload.longestStreak}d  ·  Total: $totalTxt",
            fontSize = 11.5.sp,
            color = colors.muted,
            style = TextStyle(fontFeatureSettings = "tnum"),
        )

        Spacer(modifier = Modifier.height(12.dp))

        // Scrollable custom Canvas contribution grid
        val cellDp = 12.dp
        val gapDp = 3.dp
        val leftLabelDp = 28.dp
        val topLabelDp = 18.dp
        val cellPx = with(density) { cellDp.toPx() }
        val gapPx = with(density) { gapDp.toPx() }
        val stepPx = cellPx + gapPx
        val leftPx = with(density) { leftLabelDp.toPx() }
        val topPx = with(density) { topLabelDp.toPx() }
        val radiusPx = with(density) { 2.dp.toPx() }
        val totalW = leftLabelDp + cellDp * payload.weeks + gapDp * (payload.weeks - 1) + 4.dp
        val totalH = topLabelDp + cellDp * 7 + gapDp * 6 + 4.dp

        val labelPaint = remember(colors.subtle, density.density) {
            Paint(Paint.ANTI_ALIAS_FLAG).apply {
                color = colors.subtle.toArgb()
                textSize = with(density) { 9.5.sp.toPx() }
            }
        }

        val hScroll = rememberScrollState()
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .horizontalScroll(hScroll),
        ) {
            Canvas(
                modifier = Modifier
                    .width(totalW)
                    .height(totalH)
                    .pointerInput(payload.cells, selectedDate) {
                        detectTapGestures { offset ->
                            val lx = offset.x - leftPx
                            val ly = offset.y - topPx
                            if (lx < 0f || ly < 0f) return@detectTapGestures
                            val col = (lx / stepPx).toInt()
                            val row = (ly / stepPx).toInt()
                            if (col !in 0 until payload.weeks || row !in 0..6) return@detectTapGestures
                            if ((lx - col * stepPx) > cellPx || (ly - row * stepPx) > cellPx) return@detectTapGestures
                            val idx = col * 7 + row
                            val cell = payload.cells.getOrNull(idx) ?: return@detectTapGestures
                            if (cell.level < 0) return@detectTapGestures
                            onDateTap(if (cell.dateStr == selectedDate) null else cell.dateStr)
                        }
                    },
            ) {
                // Month labels
                var lastMonth = -1
                var lastX = -100f
                for (col in 0 until payload.weeks) {
                    val cell = payload.cells.getOrNull(col * 7) ?: break
                    if (cell.monthIndex != lastMonth) {
                        val skipPartial = col == 0 && payload.weeks > 1 &&
                            (payload.cells.getOrNull(7)?.monthIndex ?: cell.monthIndex) != cell.monthIndex
                        if (skipPartial) {
                            lastMonth = cell.monthIndex
                            continue
                        }
                        val x = leftPx + col * stepPx
                        if (x - lastX >= with(density) { 26.dp.toPx() }) {
                            drawContext.canvas.nativeCanvas.drawText(
                                FolioFormat.monthLabel(cell.monthIndex),
                                x,
                                topPx - with(density) { 5.dp.toPx() },
                                labelPaint,
                            )
                            lastX = x
                            lastMonth = cell.monthIndex
                        }
                    }
                }

                // Mon / Wed / Fri micro-labels
                listOf(0 to "Mon", 2 to "Wed", 4 to "Fri").forEach { (row, lbl) ->
                    val y = topPx + row * stepPx + cellPx * 0.78f
                    drawContext.canvas.nativeCanvas.drawText(lbl, 0f, y, labelPaint)
                }

                // Squares
                payload.cells.forEachIndexed { idx, cell ->
                    if (cell.level < 0) return@forEachIndexed
                    val col = idx / 7
                    val row = idx % 7
                    val x = leftPx + col * stepPx
                    val y = topPx + row * stepPx
                    val fill = colors.heatmapLevels[cell.level.coerceIn(0, 4)]
                    drawRoundRect(
                        color = fill,
                        topLeft = Offset(x, y),
                        size = Size(cellPx, cellPx),
                        cornerRadius = CornerRadius(radiusPx),
                    )
                    if (cell.level == 0) {
                        drawRoundRect(
                            color = colors.heatmapEmptyBorder,
                            topLeft = Offset(x + 0.5f, y + 0.5f),
                            size = Size(cellPx - 1f, cellPx - 1f),
                            cornerRadius = CornerRadius(radiusPx),
                            style = Stroke(1f),
                        )
                    }
                    if (cell.dateStr == selectedDate) {
                        drawRoundRect(
                            color = colors.ink,
                            topLeft = Offset(x - 1f, y - 1f),
                            size = Size(cellPx + 2f, cellPx + 2f),
                            cornerRadius = CornerRadius(radiusPx + 0.5f),
                            style = Stroke(with(density) { 1.3.dp.toPx() }),
                        )
                    }
                }
            }
        }

        Spacer(modifier = Modifier.height(8.dp))

        // Bottom row: pinned detail strip + Less -> More legend
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Box(modifier = Modifier.weight(1f)) {
                androidx.compose.animation.AnimatedVisibility(
                    visible = selectedDate != null,
                    enter = fadeIn(),
                    exit = fadeOut(),
                ) {
                    val pretty = selectedDate?.let { FolioFormat.prettyDate(it) } ?: ""
                    val text = if (dayDetails.isEmpty()) {
                        "$pretty — No reading logged"
                    } else {
                        val parts = dayDetails.joinToString(" · ") { row ->
                            val t = if (row.isDeleted) "${row.title} (removed)" else row.title
                            val d = FolioFormat.formatDuration(row.activeSeconds)
                            if (row.pagesRead > 0) "$t ($d · ${row.pagesRead}p)" else "$t ($d)"
                        }
                        "$pretty — $parts"
                    }
                    Text(
                        text = text,
                        fontSize = 11.5.sp,
                        color = colors.muted,
                        style = TextStyle(fontFeatureSettings = "tnum"),
                        modifier = Modifier.padding(end = 10.dp),
                    )
                }
            }

            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(3.dp),
            ) {
                Text("Less", fontSize = 10.sp, color = colors.subtle, modifier = Modifier.padding(end = 2.dp))
                colors.heatmapLevels.forEachIndexed { lvl, col ->
                    Box(
                        modifier = Modifier
                            .size(10.dp)
                            .clip(RoundedCornerShape(2.dp))
                            .background(col)
                            .then(
                                if (lvl == 0) {
                                    Modifier.border(1.dp, colors.heatmapEmptyBorder, RoundedCornerShape(2.dp))
                                } else {
                                    Modifier
                                },
                            ),
                    )
                }
                Text("More", fontSize = 10.sp, color = colors.subtle, modifier = Modifier.padding(start = 2.dp))
            }
        }
    }
}
