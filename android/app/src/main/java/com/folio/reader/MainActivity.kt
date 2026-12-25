package com.folio.reader

import android.content.Intent
import android.net.Uri
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.Crossfade
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.lifecycleScope
import com.folio.reader.data.ActivityTracker
import com.folio.reader.data.BookmarkRecord
import com.folio.reader.data.DayDetailRow
import com.folio.reader.data.DocumentRecord
import com.folio.reader.data.FolioDatabase
import com.folio.reader.pdf.PdfSession
import com.folio.reader.pdf.PdfStorage
import com.folio.reader.ui.LibraryScreen
import com.folio.reader.ui.PendingImport
import com.folio.reader.ui.ReaderScreen
import com.folio.reader.ui.theme.DarkFolioColors
import com.folio.reader.ui.theme.LightFolioColors
import com.folio.reader.ui.theme.LocalFolioColors
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

class MainActivity : ComponentActivity() {
    private lateinit var db: FolioDatabase
    private lateinit var tracker: ActivityTracker
    private var incomingPdfUri by mutableStateOf<Uri?>(null)
    private var logRefreshTick by mutableStateOf(0)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        db = FolioDatabase(applicationContext)
        tracker = ActivityTracker(db, lifecycleScope) {
            logRefreshTick++
        }
        tracker.startLoop()

        if (intent?.action == Intent.ACTION_VIEW) {
            incomingPdfUri = intent.data
        }

        val initialDark = db.getSetting("app_theme", "dark") == "dark"
        updateEdgeToEdge(initialDark)

        setContent {
            val scope = rememberCoroutineScope()
            var isDark by remember { mutableStateOf(initialDark) }
            var activeTab by remember { mutableStateOf(db.getSetting("last_tab", "all")) }
            var sortKey by remember { mutableStateOf(db.getSetting("last_sort", "recent")) }
            var searchQuery by remember { mutableStateOf("") }
            var heatmapRange by remember { mutableStateOf(db.getSetting("heatmap_range", "26w")) }
            var heatmapMetric by remember { mutableStateOf(db.getSetting("heatmap_metric", "minutes")) }
            var selectedDate by remember { mutableStateOf<String?>(null) }

            var allDocs by remember { mutableStateOf(db.listDocuments("all", "", sortKey)) }
            var visibleDocs by remember { mutableStateOf(db.listDocuments(activeTab, searchQuery, sortKey)) }
            var mostRecent by remember { mutableStateOf(db.getMostRecentOpened()) }

            val weeks = when (heatmapRange) {
                "12w" -> 12
                "1y" -> 52
                else -> 26
            }
            var heatmap by remember { mutableStateOf(db.getHeatmapData(weeks, heatmapMetric)) }
            var dayDetails by remember { mutableStateOf<List<DayDetailRow>>(emptyList()) }

            var pendingUri by remember { mutableStateOf<Uri?>(null) }
            var pendingImport by remember { mutableStateOf<PendingImport?>(null) }
            var toastMsg by remember { mutableStateOf<String?>(null) }

            var activeDoc by remember { mutableStateOf<DocumentRecord?>(null) }
            var activeSession by remember { mutableStateOf<PdfSession?>(null) }
            var activeBookmarks by remember { mutableStateOf<List<BookmarkRecord>>(emptyList()) }

            fun showToast(msg: String) {
                toastMsg = msg
                scope.launch {
                    delay(2600L)
                    if (toastMsg == msg) toastMsg = null
                }
            }

            fun refreshLibrary() {
                allDocs = db.listDocuments("all", "", sortKey)
                visibleDocs = db.listDocuments(activeTab, searchQuery, sortKey)
                mostRecent = db.getMostRecentOpened()
                val w = when (heatmapRange) {
                    "12w" -> 12
                    "1y" -> 52
                    else -> 26
                }
                heatmap = db.getHeatmapData(w, heatmapMetric)
                dayDetails = selectedDate?.let { db.getDayDetails(it) } ?: emptyList()
            }

            fun closeReader() {
                tracker.stopDocument()
                activeSession?.close()
                activeSession = null
                activeDoc = null
                activeBookmarks = emptyList()
                refreshLibrary()
            }

            fun openDocument(docId: Long) {
                val doc = db.getDocument(docId) ?: run {
                    showToast("Document not found.")
                    return
                }
                val file = PdfStorage.resolveUpload(this@MainActivity, doc.filename)
                if (!file.exists()) {
                    showToast("PDF file is missing from app storage.")
                    return
                }
                scope.launch {
                    val newSession = withContext(Dispatchers.IO) {
                        try {
                            PdfSession(file)
                        } catch (_: Exception) {
                            null
                        }
                    }
                    if (newSession == null) {
                        showToast("Could not open this PDF.")
                        return@launch
                    }
                    tracker.stopDocument()
                    activeSession?.close()

                    val now = System.currentTimeMillis()
                    db.updateDocumentState(
                        docId = docId,
                        lastOpenedAt = now,
                        pageCount = newSession.pageCount,
                    )
                    val fresh = db.getDocument(docId) ?: doc
                    activeDoc = fresh
                    activeSession = newSession
                    activeBookmarks = db.listBookmarks(docId)
                    tracker.startDocument(fresh.id, fresh.title, fresh.category, fresh.currentPage)
                    tracker.setAppActive(true)
                }
            }

            // Refresh heatmap whenever background tracker flushes
            LaunchedEffect(logRefreshTick) {
                if (activeDoc == null) refreshLibrary()
            }

            // Handle ACTION_VIEW PDFs opened from Files/Downloads
            LaunchedEffect(incomingPdfUri) {
                val uri = incomingPdfUri ?: return@LaunchedEffect
                incomingPdfUri = null
                pendingUri = uri
                pendingImport = PendingImport(
                    suggestedTitle = PdfStorage.suggestedTitleFromUri(this@MainActivity, uri),
                )
                if (activeDoc != null) closeReader()
            }

            // Observe lifecycle for honest pause/resume tracking
            val lifecycleOwner = LocalLifecycleOwner.current
            DisposableEffect(lifecycleOwner) {
                val obs = LifecycleEventObserver { _, event ->
                    when (event) {
                        Lifecycle.Event.ON_RESUME -> tracker.setAppActive(true)
                        Lifecycle.Event.ON_PAUSE, Lifecycle.Event.ON_STOP -> tracker.setAppActive(false)
                        else -> Unit
                    }
                }
                lifecycleOwner.lifecycle.addObserver(obs)
                onDispose { lifecycleOwner.lifecycle.removeObserver(obs) }
            }

            // Native Android PDF picker
            val pdfPicker = rememberLauncherForActivityResult(
                contract = ActivityResultContracts.OpenDocument(),
            ) { uri: Uri? ->
                if (uri != null) {
                    pendingUri = uri
                    pendingImport = PendingImport(
                        suggestedTitle = PdfStorage.suggestedTitleFromUri(this@MainActivity, uri),
                    )
                }
            }

            // System back button returns to shelf or clears pinned day
            BackHandler(enabled = activeDoc != null || selectedDate != null) {
                if (activeDoc != null) {
                    closeReader()
                } else {
                    selectedDate = null
                    dayDetails = emptyList()
                }
            }

            CompositionLocalProvider(
                LocalFolioColors provides (if (isDark) DarkFolioColors else LightFolioColors),
            ) {
                Crossfade(targetState = activeDoc to activeSession, label = "screenFade") { (doc, session) ->
                    if (doc != null && session != null) {
                        ReaderScreen(
                            doc = doc,
                            session = session,
                            otherDocs = allDocs.filter { it.id != doc.id },
                            bookmarks = activeBookmarks,
                            onBack = { closeReader() },
                            onSwitchDoc = { openDocument(it) },
                            onSaveState = { p, r, z, vm, th, inv ->
                                db.updateDocumentState(
                                    docId = doc.id,
                                    currentPage = p,
                                    scrollRatio = r,
                                    zoom = z,
                                    viewMode = vm,
                                    theme = th,
                                    nightInvert = inv,
                                )
                            },
                            onCurrentPageChanged = { tracker.setCurrentPage(it) },
                            onUserActivity = { tracker.notifyUserInput() },
                            onToggleBookmark = { page ->
                                val added = db.toggleBookmark(doc.id, page)
                                activeBookmarks = db.listBookmarks(doc.id)
                                showToast(if (added) "Bookmarked page $page" else "Removed bookmark")
                            },
                            onUpdateBookmarkNote = { page, note ->
                                db.updateBookmarkNote(doc.id, page, note)
                                activeBookmarks = db.listBookmarks(doc.id)
                            },
                            onDeleteBookmark = { bmId ->
                                db.deleteBookmark(bmId)
                                activeBookmarks = db.listBookmarks(doc.id)
                            },
                        )
                    } else {
                        LibraryScreen(
                            allDocCount = allDocs.size,
                            docs = visibleDocs,
                            mostRecent = mostRecent,
                            activeTab = activeTab,
                            searchQuery = searchQuery,
                            sortKey = sortKey,
                            heatmap = heatmap,
                            heatmapRange = heatmapRange,
                            heatmapMetric = heatmapMetric,
                            selectedDate = selectedDate,
                            dayDetails = dayDetails,
                            pendingImport = pendingImport,
                            toastMessage = toastMsg,
                            isDark = isDark,
                            onTabChange = {
                                activeTab = it
                                db.setSetting("last_tab", it)
                                refreshLibrary()
                            },
                            onSearchChange = {
                                searchQuery = it
                                visibleDocs = db.listDocuments(activeTab, searchQuery, sortKey)
                            },
                            onSortChange = {
                                sortKey = it
                                db.setSetting("last_sort", it)
                                refreshLibrary()
                            },
                            onAddPdfClick = { pdfPicker.launch(arrayOf("application/pdf")) },
                            onConfirmImport = { title, cat ->
                                val uri = pendingUri ?: return@LibraryScreen
                                pendingImport = pendingImport?.copy(busy = true, error = null)
                                scope.launch {
                                    val result = PdfStorage.importFromUri(this@MainActivity, uri)
                                    result.onSuccess { imp ->
                                        db.addDocument(
                                            title = title,
                                            filename = imp.filename,
                                            thumbnailPath = imp.thumbnailPath,
                                            category = cat,
                                            pageCount = imp.pageCount,
                                            fileSize = imp.fileSize,
                                        )
                                        pendingUri = null
                                        pendingImport = null
                                        refreshLibrary()
                                        showToast("Added \"$title\"")
                                    }.onFailure { err ->
                                        pendingImport = pendingImport?.copy(
                                            busy = false,
                                            error = err.message ?: "Could not import PDF.",
                                        )
                                    }
                                }
                            },
                            onCancelImport = {
                                pendingUri = null
                                pendingImport = null
                            },
                            onOpenDoc = { openDocument(it) },
                            onRenameDoc = { id, newTitle ->
                                db.renameDocument(id, newTitle)
                                db.getDocument(id)?.let { tracker.updateDocumentMeta(id, it.title, it.category) }
                                refreshLibrary()
                            },
                            onSwitchDocType = { id, cat ->
                                db.setDocumentCategory(id, cat)
                                db.getDocument(id)?.let { tracker.updateDocumentMeta(id, it.title, it.category) }
                                refreshLibrary()
                                showToast("Switched to ${if (cat == "module") "Module" else "Book"}")
                            },
                            onResetProgress = { id ->
                                db.resetDocumentProgress(id)
                                refreshLibrary()
                                showToast("Progress reset (log kept)")
                            },
                            onDeleteDoc = { id ->
                                val deleted = db.deleteDocument(id)
                                if (deleted != null) {
                                    PdfStorage.resolveUpload(this@MainActivity, deleted.filename).delete()
                                    PdfStorage.resolveThumb(this@MainActivity, deleted.thumbnailPath)?.delete()
                                }
                                refreshLibrary()
                                showToast("Removed from shelf (log kept)")
                            },
                            onToggleDarkMode = {
                                val next = !isDark
                                isDark = next
                                db.setSetting("app_theme", if (next) "dark" else "light")
                                updateEdgeToEdge(next)
                            },
                            onResetLog = {
                                db.resetReadingLog()
                                selectedDate = null
                                dayDetails = emptyList()
                                refreshLibrary()
                                showToast("Reading Log cleared")
                            },
                            onHeatmapRangeChange = {
                                heatmapRange = it
                                db.setSetting("heatmap_range", it)
                                refreshLibrary()
                            },
                            onHeatmapMetricChange = {
                                heatmapMetric = it
                                db.setSetting("heatmap_metric", it)
                                refreshLibrary()
                            },
                            onDateTap = { dateStr ->
                                selectedDate = dateStr
                                dayDetails = dateStr?.let { db.getDayDetails(it) } ?: emptyList()
                            },
                        )
                    }
                }
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        if (intent.action == Intent.ACTION_VIEW) {
            incomingPdfUri = intent.data
        }
    }

    override fun onDestroy() {
        tracker.shutdown()
        db.close()
        super.onDestroy()
    }

    private fun updateEdgeToEdge(dark: Boolean) {
        val style = if (dark) {
            SystemBarStyle.dark(android.graphics.Color.TRANSPARENT)
        } else {
            SystemBarStyle.light(android.graphics.Color.TRANSPARENT, android.graphics.Color.TRANSPARENT)
        }
        enableEdgeToEdge(statusBarStyle = style, navigationBarStyle = style)
    }
}
