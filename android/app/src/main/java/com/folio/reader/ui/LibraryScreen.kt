package com.folio.reader.ui

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.animateDpAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.folio.reader.data.DayDetailRow
import com.folio.reader.data.DocumentRecord
import com.folio.reader.data.FolioFormat
import com.folio.reader.data.HeatmapPayload
import com.folio.reader.pdf.PdfStorage
import com.folio.reader.ui.components.FolioIcon
import com.folio.reader.ui.components.FolioIconKind
import com.folio.reader.ui.components.QuietSegmentedSwitch
import com.folio.reader.ui.components.ReadingLogSection
import com.folio.reader.ui.theme.FolioSans
import com.folio.reader.ui.theme.FolioSerif
import com.folio.reader.ui.theme.LocalFolioColors
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

data class PendingImport(
    val suggestedTitle: String,
    val error: String? = null,
    val busy: Boolean = false,
)

@Composable
fun LibraryScreen(
    allDocCount: Int,
    docs: List<DocumentRecord>,
    mostRecent: DocumentRecord?,
    activeTab: String,
    searchQuery: String,
    sortKey: String,
    heatmap: HeatmapPayload,
    heatmapRange: String,
    heatmapMetric: String,
    selectedDate: String?,
    dayDetails: List<DayDetailRow>,
    pendingImport: PendingImport?,
    toastMessage: String?,
    isDark: Boolean,
    onTabChange: (String) -> Unit,
    onSearchChange: (String) -> Unit,
    onSortChange: (String) -> Unit,
    onAddPdfClick: () -> Unit,
    onConfirmImport: (String, String) -> Unit,
    onCancelImport: () -> Unit,
    onOpenDoc: (Long) -> Unit,
    onRenameDoc: (Long, String) -> Unit,
    onSwitchDocType: (Long, String) -> Unit,
    onResetProgress: (Long) -> Unit,
    onDeleteDoc: (Long) -> Unit,
    onToggleDarkMode: () -> Unit,
    onResetLog: () -> Unit,
    onHeatmapRangeChange: (String) -> Unit,
    onHeatmapMetricChange: (String) -> Unit,
    onDateTap: (String?) -> Unit,
) {
    val colors = LocalFolioColors.current
    var showSettingsMenu by remember { mutableStateOf(false) }
    var showResetLogConfirm by remember { mutableStateOf(false) }
    var showSortMenu by remember { mutableStateOf(false) }

    var renameTarget by remember { mutableStateOf<DocumentRecord?>(null) }
    var resetTarget by remember { mutableStateOf<DocumentRecord?>(null) }
    var deleteTarget by remember { mutableStateOf<DocumentRecord?>(null) }

    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(colors.bgShelf)
            .statusBarsPadding()
            .navigationBarsPadding(),
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 18.dp),
        ) {
            Spacer(modifier = Modifier.height(14.dp))

            // 1. Minimal header
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    text = "Folio",
                    fontFamily = FolioSerif,
                    fontSize = 25.sp,
                    fontWeight = FontWeight.Medium,
                    color = colors.ink,
                )
                Spacer(modifier = Modifier.weight(1f))

                // Add PDF button
                Row(
                    modifier = Modifier
                        .clip(RoundedCornerShape(4.dp))
                        .background(colors.surface)
                        .border(1.dp, colors.border, RoundedCornerShape(4.dp))
                        .clickable { onAddPdfClick() }
                        .padding(horizontal = 11.dp, vertical = 7.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(5.dp),
                ) {
                    FolioIcon(FolioIconKind.Plus, tint = colors.ink, size = 14.dp)
                    Text("Add PDF", fontSize = 12.sp, fontWeight = FontWeight.Medium, color = colors.ink)
                }

                Spacer(modifier = Modifier.width(6.dp))

                // Dark / Light toggle
                Box(
                    modifier = Modifier
                        .size(34.dp)
                        .clip(RoundedCornerShape(4.dp))
                        .clickable { onToggleDarkMode() },
                    contentAlignment = Alignment.Center,
                ) {
                    FolioIcon(
                        if (isDark) FolioIconKind.Sun else FolioIconKind.Moon,
                        tint = colors.muted,
                        size = 17.dp,
                    )
                }

                // Settings menu
                Box {
                    Box(
                        modifier = Modifier
                            .size(34.dp)
                            .clip(RoundedCornerShape(4.dp))
                            .clickable { showSettingsMenu = true },
                        contentAlignment = Alignment.Center,
                    ) {
                        FolioIcon(FolioIconKind.Settings, tint = colors.muted, size = 17.dp)
                    }
                    DropdownMenu(
                        expanded = showSettingsMenu,
                        onDismissRequest = { showSettingsMenu = false },
                        containerColor = colors.surface,
                    ) {
                        DropdownMenuItem(
                            text = { Text("Reset Reading Log…", color = colors.danger, fontSize = 13.sp) },
                            onClick = {
                                showSettingsMenu = false
                                showResetLogConfirm = true
                            },
                        )
                    }
                }
            }

            Spacer(modifier = Modifier.height(14.dp))

            // 2. Inline import prompt (shown when a PDF is picked)
            AnimatedVisibility(visible = pendingImport != null) {
                pendingImport?.let { imp ->
                    ImportPromptCard(
                        pending = imp,
                        onConfirm = onConfirmImport,
                        onCancel = onCancelImport,
                    )
                    Spacer(modifier = Modifier.height(14.dp))
                }
            }

            // 3. Quiet "Continue Reading" strip
            if (mostRecent != null) {
                ContinueReadingStrip(doc = mostRecent, onResume = { onOpenDoc(mostRecent.id) })
                Spacer(modifier = Modifier.height(16.dp))
            }

            // 4. Tabs (All | Books | Modules) + Sort
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                listOf("all" to "All", "book" to "Books", "module" to "Modules").forEach { (key, label) ->
                    val active = key == activeTab
                    Column(
                        modifier = Modifier
                            .padding(end = 20.dp)
                            .clickable { onTabChange(key) },
                        horizontalAlignment = Alignment.CenterHorizontally,
                    ) {
                        Text(
                            text = label,
                            fontSize = 13.sp,
                            fontWeight = FontWeight.Medium,
                            color = if (active) colors.ink else colors.muted,
                            modifier = Modifier.padding(vertical = 7.dp),
                        )
                        val barW by animateDpAsState(
                            targetValue = if (active) 28.dp else 0.dp,
                            animationSpec = tween(180),
                            label = "tabUnderline",
                        )
                        Box(
                            modifier = Modifier
                                .height(2.dp)
                                .width(barW)
                                .background(colors.accent),
                        )
                    }
                }
                Spacer(modifier = Modifier.weight(1f))
                Box {
                    Row(
                        modifier = Modifier
                            .clip(RoundedCornerShape(4.dp))
                            .clickable { showSortMenu = true }
                            .padding(horizontal = 6.dp, vertical = 6.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(3.dp),
                    ) {
                        val sortLabel = when (sortKey) {
                            "title" -> "Title"
                            "progress" -> "Progress"
                            "added" -> "Added"
                            else -> "Recent"
                        }
                        Text(sortLabel, fontSize = 12.sp, color = colors.muted)
                        FolioIcon(FolioIconKind.ChevronDown, tint = colors.muted, size = 12.dp)
                    }
                    DropdownMenu(
                        expanded = showSortMenu,
                        onDismissRequest = { showSortMenu = false },
                        containerColor = colors.surface,
                    ) {
                        listOf(
                            "recent" to "Recently Read",
                            "title" to "Title",
                            "progress" to "Progress",
                            "added" to "Added",
                        ).forEach { (k, lbl) ->
                            DropdownMenuItem(
                                text = {
                                    Text(
                                        lbl,
                                        fontSize = 13.sp,
                                        color = if (k == sortKey) colors.accent else colors.ink,
                                    )
                                },
                                onClick = {
                                    showSortMenu = false
                                    onSortChange(k)
                                },
                            )
                        }
                    }
                }
            }

            HorizontalDivider(thickness = 1.dp, color = colors.border)

            Spacer(modifier = Modifier.height(10.dp))

            // Compact filter field (only when there are docs)
            if (allDocCount > 0) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(4.dp))
                        .background(colors.surface)
                        .border(1.dp, colors.border, RoundedCornerShape(4.dp))
                        .padding(horizontal = 10.dp, vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    FolioIcon(FolioIconKind.Search, tint = colors.subtle, size = 14.dp)
                    Box(modifier = Modifier.weight(1f)) {
                        if (searchQuery.isEmpty()) {
                            Text("Filter titles…", fontSize = 12.5.sp, color = colors.subtle)
                        }
                        BasicTextField(
                            value = searchQuery,
                            onValueChange = onSearchChange,
                            singleLine = true,
                            textStyle = TextStyle(
                                fontFamily = FolioSans,
                                fontSize = 12.5.sp,
                                color = colors.ink,
                            ),
                            cursorBrush = SolidColor(colors.accent),
                            modifier = Modifier.fillMaxWidth(),
                        )
                    }
                    if (searchQuery.isNotEmpty()) {
                        Box(modifier = Modifier.clickable { onSearchChange("") }) {
                            FolioIcon(FolioIconKind.Close, tint = colors.muted, size = 14.dp)
                        }
                    }
                }
                Spacer(modifier = Modifier.height(16.dp))
            }

            // 5. Shelf grid / calm empty state
            when {
                allDocCount == 0 -> {
                    EmptyShelfCard(onClick = onAddPdfClick)
                }
                docs.isEmpty() -> {
                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(vertical = 38.dp),
                        contentAlignment = Alignment.Center,
                    ) {
                        Text(
                            text = "No items match this filter.",
                            fontFamily = FolioSerif,
                            fontStyle = FontStyle.Italic,
                            fontSize = 15.sp,
                            color = colors.muted,
                        )
                    }
                }
                else -> {
                    BoxWithConstraints(modifier = Modifier.fillMaxWidth()) {
                        val cols = if (maxWidth >= 600.dp) 3 else 2
                        val gap = 16.dp
                        val rows = docs.chunked(cols)
                        Column(verticalArrangement = Arrangement.spacedBy(20.dp)) {
                            rows.forEach { rowDocs ->
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.spacedBy(gap),
                                ) {
                                    rowDocs.forEach { doc ->
                                        CoverCardItem(
                                            doc = doc,
                                            modifier = Modifier.weight(1f),
                                            onOpen = { onOpenDoc(doc.id) },
                                            onRename = { renameTarget = doc },
                                            onSwitchType = {
                                                val next = if (doc.category == "book") "module" else "book"
                                                onSwitchDocType(doc.id, next)
                                            },
                                            onReset = { resetTarget = doc },
                                            onDelete = { deleteTarget = doc },
                                        )
                                    }
                                    repeat(cols - rowDocs.size) {
                                        Spacer(modifier = Modifier.weight(1f))
                                    }
                                }
                            }
                        }
                    }
                }
            }

            Spacer(modifier = Modifier.height(22.dp))
            HorizontalDivider(thickness = 1.dp, color = colors.border)

            // 6. Calm Reading Log heatmap
            ReadingLogSection(
                payload = heatmap,
                rangeKey = heatmapRange,
                metricKey = heatmapMetric,
                selectedDate = selectedDate,
                dayDetails = dayDetails,
                onRangeChange = onHeatmapRangeChange,
                onMetricChange = onHeatmapMetricChange,
                onDateTap = onDateTap,
            )

            Spacer(modifier = Modifier.height(28.dp))
        }

        // Transient bottom toast
        AnimatedVisibility(
            visible = !toastMessage.isNullOrBlank(),
            modifier = Modifier
                .align(Alignment.BottomCenter)
                .padding(bottom = 20.dp),
        ) {
            Box(
                modifier = Modifier
                    .clip(RoundedCornerShape(4.dp))
                    .background(colors.surface)
                    .border(1.dp, colors.borderStrong, RoundedCornerShape(4.dp))
                    .padding(horizontal = 14.dp, vertical = 8.dp),
            ) {
                Text(toastMessage ?: "", fontSize = 12.sp, color = colors.ink)
            }
        }
    }

    // Rename dialog
    renameTarget?.let { doc ->
        var text by remember(doc.id) { mutableStateOf(doc.title) }
        AlertDialog(
            onDismissRequest = { renameTarget = null },
            containerColor = colors.surface,
            title = { Text("Rename title", fontFamily = FolioSerif, color = colors.ink, fontSize = 18.sp) },
            text = {
                OutlinedTextField(
                    value = text,
                    onValueChange = { text = it },
                    singleLine = true,
                    colors = OutlinedTextFieldDefaults.colors(
                        focusedTextColor = colors.ink,
                        unfocusedTextColor = colors.ink,
                        focusedBorderColor = colors.accent,
                        unfocusedBorderColor = colors.borderStrong,
                        cursorColor = colors.accent,
                    ),
                )
            },
            confirmButton = {
                TextButton(
                    onClick = {
                        val clean = text.trim()
                        if (clean.isNotEmpty()) {
                            onRenameDoc(doc.id, clean)
                            renameTarget = null
                        }
                    },
                ) {
                    Text("Save", color = colors.accent, fontWeight = FontWeight.Medium)
                }
            },
            dismissButton = {
                TextButton(onClick = { renameTarget = null }) {
                    Text("Cancel", color = colors.muted)
                }
            },
        )
    }

    // Reset progress confirmation
    resetTarget?.let { doc ->
        AlertDialog(
            onDismissRequest = { resetTarget = null },
            containerColor = colors.surface,
            title = { Text("Reset reading progress?", fontFamily = FolioSerif, color = colors.ink, fontSize = 18.sp) },
            text = {
                Text(
                    "Returns \"${doc.title}\" to page 1. Past Reading Log squares stay intact.",
                    color = colors.muted,
                    fontSize = 13.sp,
                )
            },
            confirmButton = {
                TextButton(onClick = {
                    onResetProgress(doc.id)
                    resetTarget = null
                }) {
                    Text("Reset", color = colors.accent, fontWeight = FontWeight.Medium)
                }
            },
            dismissButton = {
                TextButton(onClick = { resetTarget = null }) {
                    Text("Cancel", color = colors.muted)
                }
            },
        )
    }

    // Delete confirmation
    deleteTarget?.let { doc ->
        AlertDialog(
            onDismissRequest = { deleteTarget = null },
            containerColor = colors.surface,
            title = { Text("Remove \"${doc.title}\"?", fontFamily = FolioSerif, color = colors.ink, fontSize = 18.sp) },
            text = {
                Text(
                    "Deletes the app's copy of this PDF. Past Reading Log history is preserved.",
                    color = colors.muted,
                    fontSize = 13.sp,
                )
            },
            confirmButton = {
                TextButton(onClick = {
                    onDeleteDoc(doc.id)
                    deleteTarget = null
                }) {
                    Text("Delete", color = colors.danger, fontWeight = FontWeight.Medium)
                }
            },
            dismissButton = {
                TextButton(onClick = { deleteTarget = null }) {
                    Text("Cancel", color = colors.muted)
                }
            },
        )
    }

    // Reset Reading Log confirmation
    if (showResetLogConfirm) {
        AlertDialog(
            onDismissRequest = { showResetLogConfirm = false },
            containerColor = colors.surface,
            title = { Text("Clear all Reading Log history?", fontFamily = FolioSerif, color = colors.ink, fontSize = 18.sp) },
            text = {
                Text(
                    "Removes all daily activity squares and page counts. Your PDFs and book positions stay intact.",
                    color = colors.muted,
                    fontSize = 13.sp,
                )
            },
            confirmButton = {
                TextButton(onClick = {
                    showResetLogConfirm = false
                    onResetLog()
                }) {
                    Text("Reset log", color = colors.danger, fontWeight = FontWeight.Medium)
                }
            },
            dismissButton = {
                TextButton(onClick = { showResetLogConfirm = false }) {
                    Text("Cancel", color = colors.muted)
                }
            },
        )
    }
}

@Composable
private fun ImportPromptCard(
    pending: PendingImport,
    onConfirm: (String, String) -> Unit,
    onCancel: () -> Unit,
) {
    val colors = LocalFolioColors.current
    var title by remember(pending.suggestedTitle) { mutableStateOf(pending.suggestedTitle) }
    var category by remember(pending.suggestedTitle) { mutableStateOf("book") }

    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(5.dp))
            .background(colors.surface)
            .border(1.dp, colors.borderStrong, RoundedCornerShape(5.dp))
            .padding(14.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Text("Add to shelf", fontFamily = FolioSerif, fontSize = 15.sp, fontWeight = FontWeight.Medium, color = colors.ink)
            QuietSegmentedSwitch(
                options = listOf("book" to "Book", "module" to "Module"),
                selectedKey = category,
                onSelect = { category = it },
            )
        }

        BasicTextField(
            value = title,
            onValueChange = { title = it },
            singleLine = true,
            enabled = !pending.busy,
            textStyle = TextStyle(fontFamily = FolioSans, fontSize = 13.5.sp, color = colors.ink),
            cursorBrush = SolidColor(colors.accent),
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(4.dp))
                .background(colors.bgShelf)
                .border(1.dp, colors.border, RoundedCornerShape(4.dp))
                .padding(horizontal = 10.dp, vertical = 9.dp),
        )

        if (!pending.error.isNullOrBlank()) {
            Text(pending.error, fontSize = 11.5.sp, color = colors.danger)
        }

        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.End,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            TextButton(onClick = onCancel, enabled = !pending.busy) {
                Text("Cancel", color = colors.muted, fontSize = 12.5.sp)
            }
            Spacer(modifier = Modifier.width(6.dp))
            Box(
                modifier = Modifier
                    .clip(RoundedCornerShape(4.dp))
                    .background(if (pending.busy) colors.borderStrong else colors.accent)
                    .clickable(enabled = !pending.busy && title.isNotBlank()) {
                        onConfirm(title.trim(), category)
                    }
                    .padding(horizontal = 16.dp, vertical = 8.dp),
            ) {
                Text(
                    if (pending.busy) "Adding…" else "Add",
                    fontSize = 12.5.sp,
                    fontWeight = FontWeight.Medium,
                    color = Color(0xFFFDFCF9),
                )
            }
        }
    }
}

@Composable
private fun EmptyShelfCard(onClick: () -> Unit) {
    val colors = LocalFolioColors.current
    Box(
        modifier = Modifier
            .fillMaxWidth()
            .height(172.dp)
            .clip(RoundedCornerShape(5.dp))
            .background(colors.surface.copy(alpha = 0.6f))
            .drawWithContent {
                drawContent()
                drawRoundRect(
                    color = colors.borderStrong,
                    style = Stroke(
                        width = 1.3.dp.toPx(),
                        pathEffect = PathEffect.dashPathEffect(floatArrayOf(14f, 10f)),
                    ),
                    cornerRadius = androidx.compose.ui.geometry.CornerRadius(5.dp.toPx()),
                )
            }
            .clickable { onClick() },
        contentAlignment = Alignment.Center,
    ) {
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            Text(
                text = "Tap to add a PDF to your shelf",
                fontFamily = FolioSerif,
                fontSize = 16.sp,
                color = colors.ink,
            )
            Spacer(modifier = Modifier.height(4.dp))
            Text(
                text = "Books and lecture modules are stored locally",
                fontSize = 12.sp,
                color = colors.muted,
            )
        }
    }
}

@Composable
fun CoverThumbBox(
    doc: DocumentRecord,
    modifier: Modifier = Modifier,
) {
    val context = LocalContext.current
    val colors = LocalFolioColors.current
    var bmp by remember(doc.thumbnailPath) { mutableStateOf<Bitmap?>(null) }

    LaunchedEffect(doc.thumbnailPath) {
        bmp = withContext(Dispatchers.IO) {
            val file = PdfStorage.resolveThumb(context, doc.thumbnailPath)
            if (file != null && file.exists()) BitmapFactory.decodeFile(file.absolutePath) else null
        }
    }

    val shape = RoundedCornerShape(3.5.dp)
    Box(
        modifier = modifier
            .clip(shape)
            .background(if (bmp != null) Color.White else colors.surfaceAlt)
            .border(1.dp, colors.coverBorder, shape)
            .drawWithContent {
                drawContent()
                // Subtle physical spine edge shadow
                val spineW = minOf(10.dp.toPx(), size.width * 0.09f)
                drawRect(
                    brush = Brush.horizontalGradient(
                        0f to Color(0x281E1C19),
                        0.4f to Color(0x0A1E1C19),
                        0.65f to Color(0x14FFFFFF),
                        1f to Color.Transparent,
                        startX = 0f,
                        endX = spineW,
                    ),
                    topLeft = Offset.Zero,
                    size = Size(spineW, size.height),
                )
            },
        contentAlignment = Alignment.TopStart,
    ) {
        val loaded = bmp
        if (loaded != null) {
            Image(
                bitmap = loaded.asImageBitmap(),
                contentDescription = doc.title,
                contentScale = ContentScale.Crop,
                modifier = Modifier.fillMaxSize(),
            )
        } else {
            Text(
                text = doc.title,
                fontFamily = FolioSerif,
                fontSize = 11.5.sp,
                color = colors.muted,
                maxLines = 4,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier.padding(10.dp),
            )
        }
    }
}

@Composable
private fun ContinueReadingStrip(
    doc: DocumentRecord,
    onResume: () -> Unit,
) {
    val colors = LocalFolioColors.current
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(5.dp))
            .background(colors.surface)
            .border(1.dp, colors.border, RoundedCornerShape(5.dp))
            .clickable { onResume() }
            .padding(12.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        CoverThumbBox(
            doc = doc,
            modifier = Modifier
                .width(50.dp)
                .height(68.dp),
        )
        Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
            Text(
                text = "CONTINUE READING",
                fontSize = 9.5.sp,
                fontWeight = FontWeight.SemiBold,
                letterSpacing = 1.sp,
                color = colors.subtle,
            )
            Text(
                text = doc.title,
                fontFamily = FolioSerif,
                fontSize = 16.sp,
                fontWeight = FontWeight.Medium,
                color = colors.ink,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
            val cat = if (doc.category == "module") "Module" else "Book"
            val rel = FolioFormat.formatRelativeTime(doc.lastOpenedAt)
            Text(
                text = "$cat · p. ${doc.currentPage} / ${doc.pageCount} · $rel",
                fontSize = 11.5.sp,
                color = colors.muted,
                style = TextStyle(fontFeatureSettings = "tnum"),
            )
            Spacer(modifier = Modifier.height(2.dp))
            ThinProgressBar(progress = doc.progress, track = colors.border, fill = colors.accent)
        }
    }
}

@Composable
private fun CoverCardItem(
    doc: DocumentRecord,
    modifier: Modifier = Modifier,
    onOpen: () -> Unit,
    onRename: () -> Unit,
    onSwitchType: () -> Unit,
    onReset: () -> Unit,
    onDelete: () -> Unit,
) {
    val colors = LocalFolioColors.current
    var menuOpen by remember { mutableStateOf(false) }

    Column(
        modifier = modifier.clickable { onOpen() },
    ) {
        Box(modifier = Modifier.fillMaxWidth()) {
            val aspect = if (doc.category == "module") 4f / 3f else 0.72f
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(206.dp),
                contentAlignment = Alignment.BottomCenter,
            ) {
                CoverThumbBox(
                    doc = doc,
                    modifier = if (doc.category == "module") {
                        Modifier
                            .fillMaxWidth()
                            .aspectRatio(aspect)
                    } else {
                        Modifier
                            .height(204.dp)
                            .aspectRatio(aspect)
                    },
                )
            }

            // Quiet overflow menu trigger
            Box(
                modifier = Modifier
                    .align(Alignment.TopEnd)
                    .padding(6.dp),
            ) {
                Box(
                    modifier = Modifier
                        .size(26.dp)
                        .clip(RoundedCornerShape(4.dp))
                        .background(colors.surface.copy(alpha = 0.88f))
                        .border(1.dp, colors.borderStrong, RoundedCornerShape(4.dp))
                        .clickable { menuOpen = true },
                    contentAlignment = Alignment.Center,
                ) {
                    FolioIcon(FolioIconKind.More, tint = colors.ink, size = 14.dp)
                }
                DropdownMenu(
                    expanded = menuOpen,
                    onDismissRequest = { menuOpen = false },
                    containerColor = colors.surface,
                ) {
                    DropdownMenuItem(
                        text = { Text("Rename", fontSize = 13.sp, color = colors.ink) },
                        onClick = { menuOpen = false; onRename() },
                    )
                    DropdownMenuItem(
                        text = {
                            val lbl = if (doc.category == "book") "Switch to Module" else "Switch to Book"
                            Text(lbl, fontSize = 13.sp, color = colors.ink)
                        },
                        onClick = { menuOpen = false; onSwitchType() },
                    )
                    DropdownMenuItem(
                        text = { Text("Reset progress", fontSize = 13.sp, color = colors.ink) },
                        onClick = { menuOpen = false; onReset() },
                    )
                    HorizontalDivider(color = colors.border)
                    DropdownMenuItem(
                        text = { Text("Delete", fontSize = 13.sp, color = colors.danger) },
                        onClick = { menuOpen = false; onDelete() },
                    )
                }
            }
        }

        Spacer(modifier = Modifier.height(8.dp))
        Text(
            text = doc.title,
            fontFamily = FolioSerif,
            fontSize = 13.5.sp,
            fontWeight = FontWeight.Medium,
            color = colors.ink,
            maxLines = 2,
            overflow = TextOverflow.Ellipsis,
        )
        Spacer(modifier = Modifier.height(2.dp))
        val cat = if (doc.category == "module") "Module" else "Book"
        val meta = if (doc.lastOpenedAt != null) "$cat · p. ${doc.currentPage} / ${doc.pageCount}" else "$cat · ${doc.pageCount} p."
        Text(meta, fontSize = 11.sp, color = colors.muted, style = TextStyle(fontFeatureSettings = "tnum"))

        if (doc.lastOpenedAt != null) {
            Spacer(modifier = Modifier.height(5.dp))
            ThinProgressBar(progress = doc.progress, track = colors.border, fill = colors.accent)
        }
    }
}

@Composable
fun ThinProgressBar(
    progress: Float,
    track: Color,
    fill: Color,
    modifier: Modifier = Modifier,
) {
    val clamped = progress.coerceIn(0f, 1f)
    Box(
        modifier = modifier
            .fillMaxWidth()
            .height(2.dp)
            .clip(RoundedCornerShape(1.dp))
            .background(track),
    ) {
        if (clamped > 0.002f) {
            Box(
                modifier = Modifier
                    .fillMaxWidth(clamped.coerceAtLeast(0.03f))
                    .height(2.dp)
                    .clip(RoundedCornerShape(1.dp))
                    .background(fill),
            )
        }
    }
}
