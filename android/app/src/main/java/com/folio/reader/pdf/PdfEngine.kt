package com.folio.reader.pdf

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.pdf.PdfRenderer
import android.net.Uri
import android.os.ParcelFileDescriptor
import android.provider.OpenableColumns
import android.util.LruCache
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.Closeable
import java.io.File
import java.io.FileOutputStream
import java.util.UUID
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

data class ImportedPdfResult(
    val filename: String,
    val thumbnailPath: String?,
    val pageCount: Int,
    val fileSize: Long,
)

data class PageSizePt(val width: Float, val height: Float) {
    val aspect: Float get() = (width / max(1f, height)).coerceIn(0.4f, 2.5f)
}

object PdfStorage {
    fun uploadsDir(context: Context): File = File(context.filesDir, "uploads").apply { mkdirs() }
    fun thumbsDir(context: Context): File = File(context.filesDir, "thumbs").apply { mkdirs() }

    fun resolveUpload(context: Context, filename: String): File = File(uploadsDir(context), File(filename).name)
    fun resolveThumb(context: Context, thumbPath: String?): File? {
        if (thumbPath.isNullOrBlank()) return null
        return File(thumbsDir(context), File(thumbPath).name)
    }

    fun suggestedTitleFromUri(context: Context, uri: Uri): String {
        var displayName: String? = null
        try {
            context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c ->
                if (c.moveToFirst()) displayName = c.getString(0)
            }
        } catch (_: Exception) {
        }
        val raw = (displayName ?: uri.lastPathSegment ?: "Untitled").substringAfterLast('/')
        return raw.removeSuffix(".pdf").removeSuffix(".PDF").replace('_', ' ').trim().ifEmpty { "Untitled" }
    }

    suspend fun importFromUri(context: Context, uri: Uri): Result<ImportedPdfResult> = withContext(Dispatchers.IO) {
        val fileId = UUID.randomUUID().toString().replace("-", "")
        val safeName = "$fileId.pdf"
        val destFile = File(uploadsDir(context), safeName)
        val tmpFile = File(uploadsDir(context), "$safeName.part")

        try {
            val input = context.contentResolver.openInputStream(uri)
                ?: return@withContext Result.failure(IllegalArgumentException("Could not open the selected file."))
            input.use { src ->
                FileOutputStream(tmpFile).use { dst ->
                    src.copyTo(dst)
                }
            }

            // Validate %PDF- magic bytes inside first 1024 bytes
            val header = ByteArray(min(1024L, tmpFile.length()).toInt())
            tmpFile.inputStream().use { it.read(header) }
            if (!header.decodeToString().contains("%PDF-")) {
                tmpFile.delete()
                return@withContext Result.failure(IllegalArgumentException("File does not appear to be a valid PDF."))
            }

            // Validate readability & encryption via native PdfRenderer
            val pfd = ParcelFileDescriptor.open(tmpFile, ParcelFileDescriptor.MODE_READ_ONLY)
            val renderer = try {
                PdfRenderer(pfd)
            } catch (_: SecurityException) {
                pfd.close()
                tmpFile.delete()
                return@withContext Result.failure(IllegalArgumentException("Password-protected PDFs are not supported yet."))
            } catch (_: Exception) {
                pfd.close()
                tmpFile.delete()
                return@withContext Result.failure(IllegalArgumentException("This PDF appears corrupted or unreadable."))
            }

            val pageCount: Int
            var thumbRel: String? = null
            try {
                pageCount = renderer.pageCount
                if (pageCount < 1) {
                    tmpFile.delete()
                    return@withContext Result.failure(IllegalArgumentException("This PDF contains no pages."))
                }
                // Generate cached Page 1 cover thumbnail PNG
                val thumbName = "$fileId.png"
                val thumbFile = File(thumbsDir(context), thumbName)
                if (renderFirstPageThumb(renderer, thumbFile)) {
                    thumbRel = "thumbs/$thumbName"
                }
            } finally {
                renderer.close()
                pfd.close()
            }

            if (destFile.exists()) destFile.delete()
            if (!tmpFile.renameTo(destFile)) {
                tmpFile.copyTo(destFile, overwrite = true)
                tmpFile.delete()
            }

            Result.success(
                ImportedPdfResult(
                    filename = safeName,
                    thumbnailPath = thumbRel,
                    pageCount = pageCount,
                    fileSize = destFile.length(),
                ),
            )
        } catch (e: Exception) {
            tmpFile.delete()
            destFile.delete()
            Result.failure(IllegalArgumentException(e.message ?: "Failed to import PDF."))
        }
    }

    private fun renderFirstPageThumb(renderer: PdfRenderer, outPng: File): Boolean {
        return try {
            renderer.openPage(0).use { page ->
                val maxW = 360f
                val maxH = 490f
                val scale = min(maxW / max(1, page.width), maxH / max(1, page.height)).coerceIn(0.25f, 3f)
                val w = max(1, (page.width * scale).roundToInt())
                val h = max(1, (page.height * scale).roundToInt())
                val bmp = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
                bmp.eraseColor(Color.WHITE)
                page.render(bmp, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY)
                val tmpPng = File(outPng.parentFile, "${outPng.name}.tmp")
                FileOutputStream(tmpPng).use { out ->
                    bmp.compress(Bitmap.CompressFormat.PNG, 92, out)
                }
                bmp.recycle()
                if (outPng.exists()) outPng.delete()
                tmpPng.renameTo(outPng)
            }
        } catch (_: Exception) {
            false
        }
    }
}

/**
 * Thread-safe wrapper over Android's native PdfRenderer with upfront page dimensions
 * and a bounded bitmap LRU cache for smooth, low-RAM reading on large books.
 */
class PdfSession(val pdfFile: File) : Closeable {
    private val lock = Any()
    private val pfd: ParcelFileDescriptor = ParcelFileDescriptor.open(pdfFile, ParcelFileDescriptor.MODE_READ_ONLY)
    private val renderer: PdfRenderer = PdfRenderer(pfd)

    @Volatile
    private var closed = false

    val pageCount: Int = max(1, renderer.pageCount)
    val pageSizes: List<PageSizePt>

    // Bounded ~36 MB bitmap LRU cache
    private val cacheBytes = min(40 * 1024 * 1024, (Runtime.getRuntime().maxMemory() / 6L).toInt().coerceAtLeast(16 * 1024 * 1024))
    private val bitmapCache = object : LruCache<String, Bitmap>(cacheBytes) {
        override fun sizeOf(key: String, value: Bitmap): Int = value.byteCount
    }

    init {
        val sizes = ArrayList<PageSizePt>(pageCount)
        synchronized(lock) {
            for (i in 0 until pageCount) {
                renderer.openPage(i).use { p ->
                    val w = if (p.width > 1) p.width.toFloat() else 612f
                    val h = if (p.height > 1) p.height.toFloat() else 792f
                    sizes.add(PageSizePt(w, h))
                }
            }
        }
        pageSizes = sizes
    }

    fun pageSize(pageNumber1Idx: Int): PageSizePt {
        val idx = (pageNumber1Idx - 1).coerceIn(0, pageCount - 1)
        return pageSizes[idx]
    }

    fun getCached(pageNumber1Idx: Int, targetWidthPx: Int): Bitmap? {
        val bucket = bucketWidth(targetWidthPx)
        return bitmapCache.get("${pageNumber1Idx}_$bucket")
    }

    suspend fun renderPage(pageNumber1Idx: Int, targetWidthPx: Int): Bitmap? = withContext(Dispatchers.IO) {
        val bucket = bucketWidth(targetWidthPx)
        val key = "${pageNumber1Idx}_$bucket"
        bitmapCache.get(key)?.let { return@withContext it }

        synchronized(lock) {
            if (closed) return@withContext null
            bitmapCache.get(key)?.let { return@withContext it }
            val idx = pageNumber1Idx - 1
            if (idx < 0 || idx >= pageCount) return@withContext null
            try {
                renderer.openPage(idx).use { page ->
                    val ratio = page.height.toFloat() / max(1f, page.width.toFloat())
                    val clampedW = bucket.coerceIn(120, 2200)
                    val clampedH = (clampedW * ratio).roundToInt().coerceIn(80, 3200)
                    val bmp = Bitmap.createBitmap(clampedW, clampedH, Bitmap.Config.ARGB_8888)
                    Canvas(bmp).drawColor(Color.WHITE)
                    page.render(bmp, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY)
                    bitmapCache.put(key, bmp)
                    bmp
                }
            } catch (_: Exception) {
                null
            }
        }
    }

    private fun bucketWidth(px: Int): Int {
        // Bucket widths to nearest 64px so minor resize jitter reuses cached bitmaps
        return ((max(120, px) + 32) / 64) * 64
    }

    override fun close() {
        synchronized(lock) {
            if (!closed) {
                closed = true
                bitmapCache.evictAll()
                try {
                    renderer.close()
                } catch (_: Exception) {
                }
                try {
                    pfd.close()
                } catch (_: Exception) {
                }
            }
        }
    }
}
