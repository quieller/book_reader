package com.folio.reader.ui

import android.graphics.Bitmap
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutHorizontally
import androidx.compose.animation.slideOutVertically
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.detectTransformGestures
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ColorFilter
import androidx.compose.ui.graphics.ColorMatrix
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.folio.reader.data.BookmarkRecord
import com.folio.reader.data.DocumentRecord
import com.folio.reader.pdf.PdfSession
import com.folio.reader.ui.components.FolioIcon
import com.folio.reader.ui.components.FolioIconKind
import com.folio.reader.ui.components.QuietSegmentedSwitch
import com.folio.reader.ui.theme.FolioSans
import com.folio.reader.ui.theme.FolioSerif
import com.folio.reader.ui.theme.readerPalette
import kotlinx.coroutines.FlowPreview
import kotlinx.coroutines.flow.debounce
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.launch
import kotlin.math.roundToInt

/**
 * Warm inversion matrix for comfortable Night reading:
 * turns bright #FFFFFF paper into warm charcoal #1D1B18 and pure #000000 text into soft cream #E4DFD5.
 */
private val WarmNightInvertFilter = ColorFilter.colorMatrix(
    ColorMatrix(
        floatArrayOf(
            -0.78f, 0f, 0f, 0f, 228f,
            0f, -0.77f, 0f, 0f, 223f,
            0f, 0f, -0.74f, 0f, 213f,
            0f, 0f, 0f, 1f, 0f,
        ),
    ),
)

@OptIn(FlowPreview::class)
@Composable
fun ReaderScreen(
    doc: DocumentRecord,
    session: PdfSession,
    otherDocs: List<DocumentRecord>,
    bookmarks: List<BookmarkRecord>,
    onBack: () -> Unit,
    onSwitchDoc: (Long) -> Unit,
    onSaveState: (page: Int, scrollRatio: Float, zoom: Float, viewMode: String, theme: String, nightInvert: Boolean) -> Unit,
    onCurrentPageChanged: (Int) -> Unit,
    onUserActivity: () -> Unit,
    onToggleBookmark: (Int) -> Unit,
    onUpdateBookmarkNote: (Int, String) -> Unit,
    onDeleteBookmark: (Long) -> Unit,
) {
    val scope = rememberCoroutineScope()
    val density = LocalDensity.current

    var themeKey by remember(doc.id) { mutableStateOf(doc.theme) }
    var nightInvert by remember(doc.id) { mutableStateOf(doc.nightInvert) }
    var viewMode by remember(doc.id) { mutableStateOf(doc.viewMode) }
    var zoom by remember(doc.id) { mutableFloatStateOf(doc.zoom.coerceIn(1f, 3.5f)) }
    var panOffset by remember(doc.id) { mutableStateOf(Offset.Zero) }
    var currentPage by remember(doc.id) { mutableIntStateOf(doc.currentPage.coerceIn(1, session.pageCount)) }
    var currentScrollRatio by remember(doc.id) { mutableFloatStateOf(doc.scrollRatio.coerceIn(0f, 1f)) }

    var chromeVisible by remember(doc.id) { mutableStateOf(true) }
    var showLeftDrawer by remember(doc.id) { mutableStateOf(false) }
    var showRightDrawer by remember(doc.id) { mutableStateOf(false) }
    var showNoteDialogForPage by remember(doc.id) { mutableStateOf<Int?>(null) }
    var pageInputText by remember(currentPage) { mutableStateOf(currentPage.toString()) }

    val palette = readerPalette(themeKey)
    val listState = rememberLazyListState()
    var restoredOnce by remember(doc.id) { mutableStateOf(false) }

    val isBookmarked by remember(bookmarks, currentPage) {
        derivedStateOf { bookmarks.any { it.pageNumber == currentPage } }
    }

    // Restore exact (page, scroll_ratio) once the LazyColumn has item layout info
    LaunchedEffect(doc.id, viewMode) {
        if (!restoredOnce) {
            val targetIdx = (currentPage - 1).coerceIn(0, session.pageCount - 1)
            val targetRatio = currentScrollRatio.coerceIn(0f, 1f)
            if (viewMode == "continuous") {
                listState.scrollToItem(targetIdx, 0)
                if (targetRatio > 0.002f) {
                    val itemInfo = listState.layoutInfo.visibleItemsInfo.firstOrNull { it.index == targetIdx }
                    val offsetPx = ((itemInfo?.size ?: 900) * targetRatio).roundToInt()
                    listState.scrollToItem(targetIdx, offsetPx)
                }
            }
            currentPage = targetIdx + 1
            currentScrollRatio = targetRatio
            restoredOnce = true
        }
    }

    // Track continuous scroll position & update currentPage + scroll_ratio
    LaunchedEffect(listState, viewMode, session.pageCount) {
        if (viewMode != "continuous") return@LaunchedEffect
        snapshotFlow {
            val first = listState.layoutInfo.visibleItemsInfo.firstOrNull()
            if (first == null) {
                currentPage to currentScrollRatio
            } else {
                val scrolledInItem = (-first.offset).coerceAtLeast(0)
                val ratio = (scrolledInItem.toFloat() / first.size.coerceAtLeast(1).toFloat()).coerceIn(0f, 1f)
                (first.index + 1) to ratio
            }
        }
            .distinctUntilChanged()
            .collect { (page, ratio) ->
                if (restoredOnce) {
                    onUserActivity()
                    if (page != currentPage) {
                        currentPage = page
                        onCurrentPageChanged(page)
                    }
                    currentScrollRatio = ratio
                }
            }
    }

    // 300ms debounced auto-save to SQLite
    LaunchedEffect(doc.id, themeKey, nightInvert, viewMode) {
        snapshotFlow { Triple(currentPage, currentScrollRatio, zoom) }
            .debounce(300L)
            .collect { (p, r, z) ->
                if (restoredOnce) {
                    onSaveState(p, r, z, viewMode, themeKey, nightInvert)
                }
            }
    }

    // Immediate synchronous save when leaving reader or switching docs
    DisposableEffect(doc.id) {
        onDispose {
            onSaveState(currentPage, currentScrollRatio, zoom, viewMode, themeKey, nightInvert)
        }
    }

    fun jumpToPage(page: Int, closeDrawers: Boolean = false) {
        val target = page.coerceIn(1, session.pageCount)
        onUserActivity()
        currentPage = target
        currentScrollRatio = 0f
        panOffset = Offset.Zero
        onCurrentPageChanged(target)
        if (viewMode == "continuous") {
            scope.launch { listState.scrollToItem(target - 1, 0) }
        }
        onSaveState(target, 0f, zoom, viewMode, themeKey, nightInvert)
        if (closeDrawers) {
            showLeftDrawer = false
            showRightDrawer = false
        }
    }

    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(palette.surround),
    ) {
        // Main PDF surface with tap-center to toggle chrome & pinch-to-zoom
        BoxWithConstraints(
            modifier = Modifier
                .fillMaxSize()
                .pointerInput(doc.id, viewMode) {
                    detectTapGestures(
                        onTap = {
                            onUserActivity()
                            if (showLeftDrawer || showRightDrawer) {
                                showLeftDrawer = false
                                showRightDrawer = false
                            } else {
                                chromeVisible = !chromeVisible
                            }
                        },
                        onDoubleTap = {
                            onUserActivity()
                            zoom = if (zoom > 1.05f) 1f else 1.8f
                            if (zoom <= 1.05f) panOffset = Offset.Zero
                        },
                    )
                }
                .pointerInput(doc.id) {
                    detectTransformGestures { _, pan, gestureZoom, _ ->
                        if (gestureZoom != 1f || zoom > 1.02f) {
                            onUserActivity()
                            val nextZoom = (zoom * gestureZoom).coerceIn(1f, 3.5f)
                            zoom = nextZoom
                            if (nextZoom <= 1.02f) {
                                panOffset = Offset.Zero
                            } else {
                                val maxPanX = (nextZoom - 1f) * size.width / 2f
                                val maxPanY = (nextZoom - 1f) * size.height / 2f
                                panOffset = Offset(
                                    (panOffset.x + pan.x).coerceIn(-maxPanX, maxPanX),
                                    (panOffset.y + pan.y).coerceIn(-maxPanY, maxPanY),
                                )
                            }
                        }
                    }
                },
        ) {
            val sideMargin = if (doc.category == "module") 4.dp else 12.dp
            val renderWidthPx = with(density) {
                val base = (maxWidth - sideMargin * 2).toPx()
                (base * zoom.coerceAtMost(2.2f)).roundToInt().coerceIn(320, 2200)
            }

            if (viewMode == "continuous") {
                LazyColumn(
                    state = listState,
                    contentPadding = PaddingValues(
                        start = sideMargin,
                        end = sideMargin,
                        top = 66.dp,
                        bottom = 78.dp,
                    ),
                    verticalArrangement = Arrangement.spacedBy(12.dp),
                    modifier = Modifier
                        .fillMaxSize()
                        .graphicsLayer {
                            scaleX = zoom
                            scaleY = zoom
                            translationX = panOffset.x
                            translationY = panOffset.y
                        },
                ) {
                    itemsIndexed(session.pageSizes, key = { idx, _ -> idx }) { idx, sz ->
                        PdfPageTile(
                            session = session,
                            pageNumber = idx + 1,
                            aspectRatio = sz.aspect,
                            targetWidthPx = renderWidthPx,
                            nightInvert = nightInvert,
                            borderColor = palette.chromeBorder,
                            placeholderTextColor = palette.subtle,
                        )
                    }
                }
            } else {
                // Single Page mode with previous/next touch zones
                val sz = session.pageSize(currentPage)
                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .padding(horizontal = sideMargin, vertical = 62.dp)
                        .graphicsLayer {
                            scaleX = zoom
                            scaleY = zoom
                            translationX = panOffset.x
                            translationY = panOffset.y
                        },
                    contentAlignment = Alignment.Center,
                ) {
                    PdfPageTile(
                        session = session,
                        pageNumber = currentPage,
                        aspectRatio = sz.aspect,
                        targetWidthPx = renderWidthPx,
                        nightInvert = nightInvert,
                        borderColor = palette.chromeBorder,
                        placeholderTextColor = palette.subtle,
                    )
                }
            }
        }

        // Top auto-hiding bar
        AnimatedVisibility(
            visible = chromeVisible,
            enter = slideInVertically { -it / 2 } + fadeIn(),
            exit = slideOutVertically { -it / 2 } + fadeOut(),
            modifier = Modifier.align(Alignment.TopCenter),
        ) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .background(palette.chromeBg)
                    .statusBarsPadding(),
            ) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(48.dp)
                        .padding(horizontal = 8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(4.dp),
                ) {
                    // Back to Library
                    Box(
                        modifier = Modifier
                            .size(36.dp)
                            .clip(RoundedCornerShape(4.dp))
                            .clickable { onBack() },
                        contentAlignment = Alignment.Center,
                    ) {
                        FolioIcon(FolioIconKind.ArrowLeft, tint = palette.ink, size = 18.dp)
                    }

                    // Left drawer (Bookmarks + Pages)
                    Box(
                        modifier = Modifier
                            .size(36.dp)
                            .clip(RoundedCornerShape(4.dp))
                            .clickable {
                                showRightDrawer = false
                                showLeftDrawer = !showLeftDrawer
                            },
                        contentAlignment = Alignment.Center,
                    ) {
                        FolioIcon(FolioIconKind.SidebarLeft, tint = palette.muted, size = 17.dp)
                    }

                    Text(
                        text = doc.title,
                        fontFamily = FolioSerif,
                        fontSize = 14.5.sp,
                        fontWeight = FontWeight.Medium,
                        color = palette.ink,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier
                            .weight(1f)
                            .padding(horizontal = 4.dp),
                    )

                    // View mode toggle
                    Box(
                        modifier = Modifier
                            .size(34.dp)
                            .clip(RoundedCornerShape(4.dp))
                            .clickable {
                                viewMode = if (viewMode == "continuous") "single" else "continuous"
                                zoom = 1f
                                panOffset = Offset.Zero
                                restoredOnce = false
                                onSaveState(currentPage, currentScrollRatio, zoom, viewMode, themeKey, nightInvert)
                            },
                        contentAlignment = Alignment.Center,
                    ) {
                        FolioIcon(
                            if (viewMode == "continuous") FolioIconKind.Continuous else FolioIconKind.SinglePage,
                            tint = palette.muted,
                            size = 16.dp,
                        )
                    }

                    // Invert PDF pages toggle
                    Box(
                        modifier = Modifier
                            .size(34.dp)
                            .clip(RoundedCornerShape(4.dp))
                            .clickable {
                                nightInvert = !nightInvert
                                onSaveState(currentPage, currentScrollRatio, zoom, viewMode, themeKey, nightInvert)
                            },
                        contentAlignment = Alignment.Center,
                    ) {
                        FolioIcon(
                            FolioIconKind.Invert,
                            tint = if (nightInvert) palette.accent else palette.muted,
                            size = 16.dp,
                        )
                    }

                    // Bookmark toggle
                    Box(
                        modifier = Modifier
                            .size(34.dp)
                            .clip(RoundedCornerShape(4.dp))
                            .clickable {
                                onToggleBookmark(currentPage)
                            },
                        contentAlignment = Alignment.Center,
                    ) {
                        FolioIcon(
                            FolioIconKind.Bookmark,
                            tint = if (isBookmarked) palette.accent else palette.muted,
                            filled = isBookmarked,
                            size = 16.dp,
                        )
                    }

                    // Quick Switcher
                    Box(
                        modifier = Modifier
                            .size(34.dp)
                            .clip(RoundedCornerShape(4.dp))
                            .clickable {
                                showLeftDrawer = false
                                showRightDrawer = !showRightDrawer
                            },
                        contentAlignment = Alignment.Center,
                    ) {
                        FolioIcon(FolioIconKind.Switcher, tint = palette.muted, size = 16.dp)
                    }
                }
                HorizontalDivider(thickness = 1.dp, color = palette.chromeBorder)
            }
        }

        // Bottom auto-hiding bar
        AnimatedVisibility(
            visible = chromeVisible,
            enter = slideInVertically { it / 2 } + fadeIn(),
            exit = slideOutVertically { it / 2 } + fadeOut(),
            modifier = Modifier.align(Alignment.BottomCenter),
        ) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .background(palette.chromeBg)
                    .navigationBarsPadding(),
            ) {
                HorizontalDivider(thickness = 1.dp, color = palette.chromeBorder)

                // Theme picker strip (Paper | White | Night) + optional bookmark note trigger
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 12.dp, vertical = 6.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                        listOf("paper" to "Paper", "white" to "White", "night" to "Night").forEach { (k, lbl) ->
                            val active = themeKey == k
                            Box(
                                modifier = Modifier
                                    .clip(RoundedCornerShape(3.dp))
                                    .background(if (active) palette.accent.copy(alpha = 0.14f) else Color.Transparent)
                                    .clickable {
                                        themeKey = k
                                        if (k != "night" && nightInvert) nightInvert = false
                                        onSaveState(currentPage, currentScrollRatio, zoom, viewMode, themeKey, nightInvert)
                                    }
                                    .padding(horizontal = 8.dp, vertical = 4.dp),
                            ) {
                                Text(
                                    lbl,
                                    fontSize = 11.5.sp,
                                    fontWeight = if (active) FontWeight.Medium else FontWeight.Normal,
                                    color = if (active) palette.accent else palette.muted,
                                )
                            }
                        }
                    }

                    if (isBookmarked) {
                        val hasNote = bookmarks.firstOrNull { it.pageNumber == currentPage }?.note?.isNotBlank() == true
                        Text(
                            text = if (hasNote) "Edit note" else "Add note",
                            fontSize = 11.5.sp,
                            color = palette.accent,
                            modifier = Modifier
                                .clip(RoundedCornerShape(3.dp))
                                .clickable { showNoteDialogForPage = currentPage }
                                .padding(horizontal = 8.dp, vertical = 4.dp),
                        )
                    } else if (zoom > 1.05f) {
                        Text(
                            text = "${(zoom * 100).roundToInt()}% · Reset",
                            fontSize = 11.sp,
                            color = palette.muted,
                            modifier = Modifier
                                .clip(RoundedCornerShape(3.dp))
                                .clickable {
                                    zoom = 1f
                                    panOffset = Offset.Zero
                                }
                                .padding(horizontal = 6.dp, vertical = 4.dp),
                        )
                    }
                }

                // Page jump + scrubber
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(start = 10.dp, end = 14.dp, bottom = 6.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    Box(
                        modifier = Modifier
                            .size(28.dp)
                            .clickable { jumpToPage(currentPage - 1) },
                        contentAlignment = Alignment.Center,
                    ) {
                        FolioIcon(FolioIconKind.ChevronLeft, tint = palette.muted, size = 15.dp)
                    }

                    BasicTextField(
                        value = pageInputText,
                        onValueChange = { pageInputText = it.filter { ch -> ch.isDigit() } },
                        singleLine = true,
                        keyboardOptions = KeyboardOptions(
                            keyboardType = KeyboardType.Number,
                            imeAction = ImeAction.Go,
                        ),
                        keyboardActions = KeyboardActions(
                            onGo = {
                                pageInputText.toIntOrNull()?.let { jumpToPage(it) }
                            },
                        ),
                        textStyle = TextStyle(
                            fontFamily = FolioSans,
                            fontSize = 12.sp,
                            color = palette.ink,
                            textAlign = TextAlign.Center,
                            fontFeatureSettings = "tnum",
                        ),
                        cursorBrush = SolidColor(palette.accent),
                        modifier = Modifier
                            .width(42.dp)
                            .clip(RoundedCornerShape(3.dp))
                            .background(palette.surface)
                            .border(1.dp, palette.chromeBorder, RoundedCornerShape(3.dp))
                            .padding(vertical = 4.dp),
                    )
                    Text(
                        "/ ${session.pageCount}",
                        fontSize = 12.sp,
                        color = palette.muted,
                        style = TextStyle(fontFeatureSettings = "tnum"),
                    )

                    Box(
                        modifier = Modifier
                            .size(28.dp)
                            .clickable { jumpToPage(currentPage + 1) },
                        contentAlignment = Alignment.Center,
                    ) {
                        FolioIcon(FolioIconKind.ChevronRight, tint = palette.muted, size = 15.dp)
                    }

                    Slider(
                        value = currentPage.toFloat(),
                        onValueChange = { v -> jumpToPage(v.roundToInt()) },
                        valueRange = 1f..session.pageCount.coerceAtLeast(1).toFloat(),
                        enabled = session.pageCount > 1,
                        colors = SliderDefaults.colors(
                            thumbColor = palette.accent,
                            activeTrackColor = palette.accent,
                            inactiveTrackColor = palette.chromeBorder,
                        ),
                        modifier = Modifier.weight(1f),
                    )
                }
            }
        }

        // Scrim behind drawers
        AnimatedVisibility(
            visible = showLeftDrawer || showRightDrawer,
            enter = fadeIn(),
            exit = fadeOut(),
        ) {
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .background(Color(0x6614120F))
                    .clickable(
                        interactionSource = remember { MutableInteractionSource() },
                        indication = null,
                    ) {
                        showLeftDrawer = false
                        showRightDrawer = false
                    },
            )
        }

        // Left Drawer: Bookmarks | Pages (lazy thumbnails)
        AnimatedVisibility(
            visible = showLeftDrawer,
            enter = slideInHorizontally { -it },
            exit = slideOutHorizontally { -it },
            modifier = Modifier.align(Alignment.CenterStart),
        ) {
            LeftDrawerPanel(
                palette = palette,
                session = session,
                bookmarks = bookmarks,
                currentPage = currentPage,
                nightInvert = nightInvert,
                onJump = { jumpToPage(it, closeDrawers = true) },
                onEditNote = { showNoteDialogForPage = it },
                onDeleteBookmark = onDeleteBookmark,
                onClose = { showLeftDrawer = false },
            )
        }

        // Right Drawer: Quick Switcher
        AnimatedVisibility(
            visible = showRightDrawer,
            enter = slideInHorizontally { it },
            exit = slideOutHorizontally { it },
            modifier = Modifier.align(Alignment.CenterEnd),
        ) {
            QuickSwitcherPanel(
                palette = palette,
                otherDocs = otherDocs,
                onSelect = { id ->
                    showRightDrawer = false
                    onSwitchDoc(id)
                },
                onClose = { showRightDrawer = false },
            )
        }
    }

    // Optional one-line bookmark note dialog
    showNoteDialogForPage?.let { pageNum ->
        val existing = bookmarks.firstOrNull { it.pageNumber == pageNum }?.note ?: ""
        var note by remember(pageNum) { mutableStateOf(existing) }
        AlertDialog(
            onDismissRequest = { showNoteDialogForPage = null },
            containerColor = palette.surface,
            title = {
                Text(
                    "Note for page $pageNum",
                    fontFamily = FolioSerif,
                    color = palette.ink,
                    fontSize = 17.sp,
                )
            },
            text = {
                OutlinedTextField(
                    value = note,
                    onValueChange = { note = it },
                    singleLine = true,
                    placeholder = { Text("Optional one-line note", color = palette.subtle) },
                    colors = OutlinedTextFieldDefaults.colors(
                        focusedTextColor = palette.ink,
                        unfocusedTextColor = palette.ink,
                        focusedBorderColor = palette.accent,
                        unfocusedBorderColor = palette.chromeBorder,
                        cursorColor = palette.accent,
                    ),
                )
            },
            confirmButton = {
                TextButton(onClick = {
                    onUpdateBookmarkNote(pageNum, note)
                    showNoteDialogForPage = null
                }) {
                    Text("Save", color = palette.accent, fontWeight = FontWeight.Medium)
                }
            },
            dismissButton = {
                TextButton(onClick = { showNoteDialogForPage = null }) {
                    Text("Cancel", color = palette.muted)
                }
            },
        )
    }
}

@Composable
private fun PdfPageTile(
    session: PdfSession,
    pageNumber: Int,
    aspectRatio: Float,
    targetWidthPx: Int,
    nightInvert: Boolean,
    borderColor: Color,
    placeholderTextColor: Color,
) {
    var bmp by remember(session, pageNumber, targetWidthPx) {
        mutableStateOf(session.getCached(pageNumber, targetWidthPx))
    }

    LaunchedEffect(session, pageNumber, targetWidthPx) {
        if (bmp == null) {
            bmp = session.renderPage(pageNumber, targetWidthPx)
        }
    }

    Box(
        modifier = Modifier
            .fillMaxWidth()
            .aspectRatio(aspectRatio)
            .background(if (nightInvert) Color(0xFF1C1A17) else Color.White)
            .border(1.dp, borderColor),
        contentAlignment = Alignment.Center,
    ) {
        val loaded = bmp
        if (loaded != null) {
            Image(
                bitmap = loaded.asImageBitmap(),
                contentDescription = "Page $pageNumber",
                contentScale = ContentScale.FillWidth,
                colorFilter = if (nightInvert) WarmNightInvertFilter else null,
                modifier = Modifier.fillMaxSize(),
            )
        } else {
            Text(
                text = "$pageNumber",
                fontSize = 12.sp,
                color = placeholderTextColor,
                style = TextStyle(fontFeatureSettings = "tnum"),
            )
        }
    }
}

@Composable
private fun LeftDrawerPanel(
    palette: com.folio.reader.ui.theme.ReaderPalette,
    session: PdfSession,
    bookmarks: List<BookmarkRecord>,
    currentPage: Int,
    nightInvert: Boolean,
    onJump: (Int) -> Unit,
    onEditNote: (Int) -> Unit,
    onDeleteBookmark: (Long) -> Unit,
    onClose: () -> Unit,
) {
    var tab by remember { mutableStateOf("bookmarks") }

    Column(
        modifier = Modifier
            .fillMaxHeight()
            .width(276.dp)
            .background(palette.chromeBg)
            .border(1.dp, palette.chromeBorder)
            .statusBarsPadding()
            .navigationBarsPadding(),
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 12.dp, vertical = 10.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            QuietSegmentedSwitch(
                options = listOf("bookmarks" to "Bookmarks", "pages" to "Pages"),
                selectedKey = tab,
                onSelect = { tab = it },
            )
            Box(
                modifier = Modifier
                    .size(28.dp)
                    .clickable { onClose() },
                contentAlignment = Alignment.Center,
            ) {
                FolioIcon(FolioIconKind.Close, tint = palette.muted, size = 15.dp)
            }
        }
        HorizontalDivider(color = palette.chromeBorder)

        if (tab == "bookmarks") {
            if (bookmarks.isEmpty()) {
                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .padding(24.dp),
                    contentAlignment = Alignment.Center,
                ) {
                    Text(
                        "No bookmarks yet.\nTap the ribbon icon to mark a page.",
                        fontFamily = FolioSerif,
                        fontStyle = FontStyle.Italic,
                        fontSize = 13.5.sp,
                        color = palette.muted,
                        textAlign = TextAlign.Center,
                    )
                }
            } else {
                LazyColumn(
                    modifier = Modifier.fillMaxSize(),
                    contentPadding = PaddingValues(10.dp),
                    verticalArrangement = Arrangement.spacedBy(4.dp),
                ) {
                    itemsIndexed(bookmarks, key = { _, bm -> bm.id }) { _, bm ->
                        Column(
                            modifier = Modifier
                                .fillMaxWidth()
                                .clickable { onJump(bm.pageNumber) }
                                .padding(horizontal = 8.dp, vertical = 8.dp),
                        ) {
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.SpaceBetween,
                            ) {
                                Text(
                                    "Page ${bm.pageNumber}",
                                    fontSize = 13.sp,
                                    fontWeight = FontWeight.Medium,
                                    color = if (bm.pageNumber == currentPage) palette.accent else palette.ink,
                                    style = TextStyle(fontFeatureSettings = "tnum"),
                                )
                                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                                    Text(
                                        "Note",
                                        fontSize = 11.sp,
                                        color = palette.muted,
                                        modifier = Modifier.clickable { onEditNote(bm.pageNumber) },
                                    )
                                    Box(modifier = Modifier.clickable { onDeleteBookmark(bm.id) }) {
                                        FolioIcon(FolioIconKind.Close, tint = palette.muted, size = 13.dp)
                                    }
                                }
                            }
                            if (bm.note.isNotBlank()) {
                                Spacer(modifier = Modifier.height(2.dp))
                                Text(bm.note, fontSize = 11.5.sp, color = palette.muted)
                            }
                        }
                        HorizontalDivider(color = palette.chromeBorder)
                    }
                }
            }
        } else {
            LazyColumn(
                modifier = Modifier.fillMaxSize(),
                contentPadding = PaddingValues(horizontal = 42.dp, vertical = 14.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                itemsIndexed(session.pageSizes, key = { idx, _ -> idx }) { idx, sz ->
                    val pno = idx + 1
                    val active = pno == currentPage
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clickable { onJump(pno) },
                        horizontalAlignment = Alignment.CenterHorizontally,
                    ) {
                        PdfPageTile(
                            session = session,
                            pageNumber = pno,
                            aspectRatio = sz.aspect,
                            targetWidthPx = 240,
                            nightInvert = nightInvert,
                            borderColor = if (active) palette.accent else palette.chromeBorder,
                            placeholderTextColor = palette.subtle,
                        )
                        Spacer(modifier = Modifier.height(4.dp))
                        Text(
                            "$pno",
                            fontSize = 11.sp,
                            fontWeight = if (active) FontWeight.SemiBold else FontWeight.Normal,
                            color = if (active) palette.accent else palette.muted,
                            style = TextStyle(fontFeatureSettings = "tnum"),
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun QuickSwitcherPanel(
    palette: com.folio.reader.ui.theme.ReaderPalette,
    otherDocs: List<DocumentRecord>,
    onSelect: (Long) -> Unit,
    onClose: () -> Unit,
) {
    Column(
        modifier = Modifier
            .fillMaxHeight()
            .width(276.dp)
            .background(palette.chromeBg)
            .border(1.dp, palette.chromeBorder)
            .statusBarsPadding()
            .navigationBarsPadding(),
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 14.dp, vertical = 12.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Text(
                "Quick Switch",
                fontFamily = FolioSerif,
                fontSize = 15.5.sp,
                fontWeight = FontWeight.Medium,
                color = palette.ink,
            )
            Box(
                modifier = Modifier
                    .size(28.dp)
                    .clickable { onClose() },
                contentAlignment = Alignment.Center,
            ) {
                FolioIcon(FolioIconKind.Close, tint = palette.muted, size = 15.dp)
            }
        }
        HorizontalDivider(color = palette.chromeBorder)

        if (otherDocs.isEmpty()) {
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .padding(24.dp),
                contentAlignment = Alignment.Center,
            ) {
                Text(
                    "No other PDFs on your shelf yet.",
                    fontFamily = FolioSerif,
                    fontStyle = FontStyle.Italic,
                    fontSize = 13.5.sp,
                    color = palette.muted,
                )
            }
        } else {
            LazyColumn(
                modifier = Modifier.fillMaxSize(),
                contentPadding = PaddingValues(8.dp),
                verticalArrangement = Arrangement.spacedBy(4.dp),
            ) {
                itemsIndexed(otherDocs, key = { _, d -> d.id }) { _, d ->
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(4.dp))
                            .clickable { onSelect(d.id) }
                            .padding(8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                    ) {
                        CoverThumbBox(
                            doc = d,
                            modifier = Modifier
                                .width(36.dp)
                                .height(48.dp),
                        )
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                d.title,
                                fontFamily = FolioSerif,
                                fontSize = 13.sp,
                                color = palette.ink,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                            )
                            val cat = if (d.category == "module") "Module" else "Book"
                            val meta = if (d.lastOpenedAt != null) "$cat · p. ${d.currentPage}/${d.pageCount}" else "$cat · ${d.pageCount}p"
                            Text(meta, fontSize = 11.sp, color = palette.muted, style = TextStyle(fontFeatureSettings = "tnum"))
                            if (d.lastOpenedAt != null) {
                                Spacer(modifier = Modifier.height(4.dp))
                                ThinProgressBar(d.progress, palette.chromeBorder, palette.accent)
                            }
                        }
                    }
                }
            }
        }
    }
}
