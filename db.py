from __future__ import annotations

import sqlite3
import threading
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import paths


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def local_today() -> date:
    return datetime.now().astimezone().date()


def local_today_str() -> str:
    return local_today().isoformat()


def parse_iso_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def format_relative_time(iso_str: str | None) -> str:
    dt = parse_iso_datetime(iso_str)
    if dt is None:
        return "Not opened"
    delta = datetime.now(timezone.utc) - dt.astimezone(timezone.utc)
    seconds = max(0, int(delta.total_seconds()))
    if seconds < 45:
        return "Just now"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes}m ago"
    hours = minutes // 60
    if hours < 24:
        return f"{hours}h ago"
    days = hours // 24
    if days == 1:
        return "Yesterday"
    if days < 30:
        return f"{days}d ago"
    months = days // 30
    if months < 12:
        return f"{months}mo ago"
    years = days // 365
    return f"{years}y ago"


def format_duration(seconds: int) -> str:
    seconds = max(0, int(seconds))
    total_minutes = seconds // 60
    if total_minutes == 0:
        return "<1m" if seconds > 0 else "0m"
    hours = total_minutes // 60
    mins = total_minutes % 60
    if hours == 0:
        return f"{mins}m"
    if mins == 0:
        return f"{hours}h"
    return f"{hours}h {mins}m"


def compute_progress(doc: dict[str, Any]) -> float:
    """Return reading progress in [0.0, 1.0]."""
    if not doc.get("last_opened_at"):
        return 0.0
    page_count = max(1, int(doc.get("page_count") or 1))
    current_page = max(1, min(page_count, int(doc.get("current_page") or 1)))
    scroll_ratio = max(0.0, min(1.0, float(doc.get("scroll_ratio") or 0.0)))
    raw = ((current_page - 1) + scroll_ratio) / page_count
    return max(0.0, min(1.0, raw))


def intensity_level(active_seconds: int, pages_read: int, metric: str = "minutes") -> int:
    """Fixed buckets for consistent visual meaning over time.
    A day is only active (Level 1+) once active_seconds >= 60.
    """
    if active_seconds < 60:
        return 0
    if metric == "pages":
        if pages_read <= 0:
            return 0
        if pages_read <= 9:
            return 1
        if pages_read <= 24:
            return 2
        if pages_read <= 49:
            return 3
        return 4
    # minutes mode
    minutes = active_seconds // 60
    if minutes < 1:
        return 0
    if minutes <= 14:
        return 1
    if minutes <= 29:
        return 2
    if minutes <= 59:
        return 3
    return 4


@dataclass
class DaySummary:
    date_str: str
    active_seconds: int
    pages_read: int
    level: int


class Database:
    def __init__(self, path: Path | None = None) -> None:
        self._path = Path(path) if path is not None else paths.db_path()
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self._path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def _init_schema(self) -> None:
        with self._lock:
            cur = self._conn.cursor()
            cur.execute("PRAGMA foreign_keys = ON;")
            cur.execute("PRAGMA journal_mode = WAL;")
            cur.executescript(
                """
                CREATE TABLE IF NOT EXISTS documents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    filename TEXT NOT NULL UNIQUE,
                    thumbnail_path TEXT,
                    category TEXT NOT NULL DEFAULT 'book' CHECK (category IN ('book', 'module')),
                    page_count INTEGER NOT NULL DEFAULT 1,
                    current_page INTEGER NOT NULL DEFAULT 1,
                    scroll_ratio REAL NOT NULL DEFAULT 0.0,
                    zoom REAL NOT NULL DEFAULT 1.0,
                    fit_mode TEXT NOT NULL DEFAULT 'fit_column',
                    view_mode TEXT NOT NULL DEFAULT 'continuous',
                    theme TEXT NOT NULL DEFAULT 'paper',
                    night_invert INTEGER NOT NULL DEFAULT 0,
                    file_size INTEGER NOT NULL DEFAULT 0,
                    added_at TEXT NOT NULL,
                    last_opened_at TEXT
                );

                CREATE TABLE IF NOT EXISTS bookmarks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                    page_number INTEGER NOT NULL,
                    note TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    UNIQUE(document_id, page_number)
                );

                CREATE TABLE IF NOT EXISTS reading_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    date TEXT NOT NULL,
                    document_id INTEGER REFERENCES documents(id) ON DELETE SET NULL,
                    doc_title_snapshot TEXT NOT NULL,
                    category_snapshot TEXT NOT NULL CHECK (category_snapshot IN ('book', 'module')),
                    active_seconds INTEGER NOT NULL DEFAULT 0,
                    pages_read INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                );

                CREATE UNIQUE INDEX IF NOT EXISTS idx_sessions_date_doc
                    ON reading_sessions(date, document_id)
                    WHERE document_id IS NOT NULL;

                CREATE INDEX IF NOT EXISTS idx_sessions_date
                    ON reading_sessions(date);

                CREATE TABLE IF NOT EXISTS read_pages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    date TEXT NOT NULL,
                    document_id INTEGER REFERENCES documents(id) ON DELETE SET NULL,
                    page_number INTEGER NOT NULL
                );

                CREATE UNIQUE INDEX IF NOT EXISTS idx_read_pages_unique
                    ON read_pages(date, document_id, page_number)
                    WHERE document_id IS NOT NULL;

                CREATE INDEX IF NOT EXISTS idx_read_pages_date
                    ON read_pages(date);

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )
            self._conn.commit()

    # ------------------------------------------------------------------
    # Settings
    # ------------------------------------------------------------------
    def get_setting(self, key: str, default: str = "") -> str:
        with self._lock:
            row = self._conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
            return str(row["value"]) if row is not None else default

    def set_setting(self, key: str, value: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, str(value)),
            )
            self._conn.commit()

    def get_bool_setting(self, key: str, default: bool = False) -> bool:
        val = self.get_setting(key, "1" if default else "0")
        return val in ("1", "true", "True", "yes")

    # ------------------------------------------------------------------
    # Documents
    # ------------------------------------------------------------------
    @staticmethod
    def category_defaults(category: str) -> dict[str, Any]:
        if category == "module":
            return {
                "fit_mode": "fit_width",
                "view_mode": "continuous",
                "theme": "white",
                "zoom": 1.0,
                "night_invert": 0,
            }
        return {
            "fit_mode": "fit_column",
            "view_mode": "continuous",
            "theme": "paper",
            "zoom": 1.0,
            "night_invert": 0,
        }

    def add_document(
        self,
        *,
        title: str,
        filename: str,
        thumbnail_path: str | None,
        category: str,
        page_count: int,
        file_size: int,
    ) -> dict[str, Any]:
        cat = "module" if category == "module" else "book"
        defaults = self.category_defaults(cat)
        now = utc_now_iso()
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO documents (
                    title, filename, thumbnail_path, category, page_count,
                    current_page, scroll_ratio, zoom, fit_mode, view_mode,
                    theme, night_invert, file_size, added_at, last_opened_at
                ) VALUES (?, ?, ?, ?, ?, 1, 0.0, ?, ?, ?, ?, ?, ?, ?, NULL)
                """,
                (
                    title.strip() or "Untitled",
                    filename,
                    thumbnail_path,
                    cat,
                    max(1, int(page_count)),
                    defaults["zoom"],
                    defaults["fit_mode"],
                    defaults["view_mode"],
                    defaults["theme"],
                    defaults["night_invert"],
                    int(file_size),
                    now,
                ),
            )
            self._conn.commit()
            return self.get_document(int(cur.lastrowid))  # type: ignore[return-value]

    def get_document(self, doc_id: int) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
            return dict(row) if row is not None else None

    def list_documents(
        self,
        *,
        category: str = "all",
        search: str = "",
        sort_by: str = "recent",
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if category in ("book", "module"):
            clauses.append("category = ?")
            params.append(category)
        if search.strip():
            clauses.append("LOWER(title) LIKE ?")
            params.append(f"%{search.strip().lower()}%")

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._lock:
            rows = self._conn.execute(f"SELECT * FROM documents {where_sql}", params).fetchall()
        docs = [dict(r) for r in rows]

        if sort_by == "title":
            docs.sort(key=lambda d: d["title"].casefold())
        elif sort_by == "progress":
            docs.sort(key=lambda d: (-compute_progress(d), d["title"].casefold()))
        elif sort_by == "added":
            docs.sort(key=lambda d: (d["added_at"] or "", d["id"]), reverse=True)
        else:  # recently read
            docs.sort(
                key=lambda d: (
                    1 if d.get("last_opened_at") else 0,
                    d.get("last_opened_at") or "",
                    d.get("added_at") or "",
                ),
                reverse=True,
            )
        return docs

    def get_most_recent_opened(self) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM documents WHERE last_opened_at IS NOT NULL "
                "ORDER BY last_opened_at DESC, id DESC LIMIT 1"
            ).fetchone()
            return dict(row) if row is not None else None

    def rename_document(self, doc_id: int, new_title: str) -> None:
        clean = new_title.strip()
        if not clean:
            return
        with self._lock:
            self._conn.execute("UPDATE documents SET title = ? WHERE id = ?", (clean, doc_id))
            self._conn.commit()

    def set_document_category(self, doc_id: int, category: str) -> None:
        cat = "module" if category == "module" else "book"
        with self._lock:
            self._conn.execute("UPDATE documents SET category = ? WHERE id = ?", (cat, doc_id))
            self._conn.commit()

    def update_document_state(
        self,
        doc_id: int,
        *,
        current_page: int | None = None,
        scroll_ratio: float | None = None,
        zoom: float | None = None,
        fit_mode: str | None = None,
        view_mode: str | None = None,
        theme: str | None = None,
        night_invert: bool | int | None = None,
        last_opened_at: str | None = None,
        page_count: int | None = None,
    ) -> None:
        updates: list[str] = []
        params: list[Any] = []
        if current_page is not None:
            updates.append("current_page = ?")
            params.append(max(1, int(current_page)))
        if scroll_ratio is not None:
            updates.append("scroll_ratio = ?")
            params.append(max(0.0, min(1.0, float(scroll_ratio))))
        if zoom is not None:
            updates.append("zoom = ?")
            params.append(max(0.25, min(4.0, float(zoom))))
        if fit_mode is not None:
            updates.append("fit_mode = ?")
            params.append(str(fit_mode))
        if view_mode is not None:
            updates.append("view_mode = ?")
            params.append(str(view_mode))
        if theme is not None:
            updates.append("theme = ?")
            params.append(str(theme))
        if night_invert is not None:
            updates.append("night_invert = ?")
            params.append(1 if night_invert else 0)
        if last_opened_at is not None:
            updates.append("last_opened_at = ?")
            params.append(str(last_opened_at))
        if page_count is not None:
            updates.append("page_count = ?")
            params.append(max(1, int(page_count)))
        if not updates:
            return
        params.append(doc_id)
        with self._lock:
            self._conn.execute(
                f"UPDATE documents SET {', '.join(updates)} WHERE id = ?",
                params,
            )
            self._conn.commit()

    def reset_document_progress(self, doc_id: int) -> None:
        """Reset reading position without touching reading_sessions or read_pages."""
        with self._lock:
            self._conn.execute(
                "UPDATE documents SET current_page = 1, scroll_ratio = 0.0, last_opened_at = NULL WHERE id = ?",
                (doc_id,),
            )
            self._conn.commit()

    def delete_document(self, doc_id: int) -> dict[str, Any] | None:
        """Delete document while preserving reading log squares via ON DELETE SET NULL."""
        with self._lock:
            row = self._conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
            if row is None:
                return None
            doc = dict(row)
            # Keep title/category snapshots fresh before setting FK to NULL
            self._conn.execute(
                "UPDATE reading_sessions SET doc_title_snapshot = ?, category_snapshot = ? WHERE document_id = ?",
                (doc["title"], doc["category"], doc_id),
            )
            self._conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
            self._conn.commit()
            return doc

    # ------------------------------------------------------------------
    # Bookmarks
    # ------------------------------------------------------------------
    def list_bookmarks(self, doc_id: int) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM bookmarks WHERE document_id = ? ORDER BY page_number ASC",
                (doc_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_bookmark(self, doc_id: int, page_number: int) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM bookmarks WHERE document_id = ? AND page_number = ?",
                (doc_id, int(page_number)),
            ).fetchone()
            return dict(row) if row is not None else None

    def toggle_bookmark(self, doc_id: int, page_number: int, note: str = "") -> bool:
        """Toggle bookmark on page_number. Returns True if now bookmarked, False if removed."""
        with self._lock:
            existing = self._conn.execute(
                "SELECT id FROM bookmarks WHERE document_id = ? AND page_number = ?",
                (doc_id, int(page_number)),
            ).fetchone()
            if existing is not None:
                self._conn.execute("DELETE FROM bookmarks WHERE id = ?", (existing["id"],))
                self._conn.commit()
                return False
            self._conn.execute(
                "INSERT INTO bookmarks (document_id, page_number, note, created_at) VALUES (?, ?, ?, ?)",
                (doc_id, int(page_number), note.strip(), utc_now_iso()),
            )
            self._conn.commit()
            return True

    def update_bookmark_note(self, doc_id: int, page_number: int, note: str) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE bookmarks SET note = ? WHERE document_id = ? AND page_number = ?",
                (note.strip(), doc_id, int(page_number)),
            )
            self._conn.commit()

    def delete_bookmark(self, bookmark_id: int) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM bookmarks WHERE id = ?", (bookmark_id,))
            self._conn.commit()

    # ------------------------------------------------------------------
    # Reading Log & Honest Activity Persistence
    # ------------------------------------------------------------------
    def record_session_delta(
        self,
        *,
        date_str: str,
        document_id: int,
        doc_title_snapshot: str,
        category_snapshot: str,
        delta_seconds: int = 0,
        new_page_numbers: list[int] | None = None,
    ) -> tuple[int, int]:
        """Atomically record active seconds and deduplicated pages read for a day & document.

        Returns (added_seconds, newly_counted_pages).
        """
        added_sec = max(0, int(delta_seconds))
        cat = "module" if category_snapshot == "module" else "book"
        pages = sorted({int(p) for p in (new_page_numbers or []) if int(p) >= 1})
        if added_sec == 0 and not pages:
            return (0, 0)

        now = utc_now_iso()
        with self._lock:
            # Guard in case document was just deleted concurrently
            exists = self._conn.execute(
                "SELECT id FROM documents WHERE id = ?",
                (document_id,),
            ).fetchone()
            if exists is None:
                return (0, 0)

            newly_counted = 0
            for page_num in pages:
                cur = self._conn.execute(
                    "INSERT OR IGNORE INTO read_pages (date, document_id, page_number) VALUES (?, ?, ?)",
                    (date_str, document_id, page_num),
                )
                if cur.rowcount > 0:
                    newly_counted += 1

            if added_sec > 0 or newly_counted > 0:
                self._conn.execute(
                    """
                    INSERT INTO reading_sessions (
                        date, document_id, doc_title_snapshot, category_snapshot,
                        active_seconds, pages_read, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(date, document_id) WHERE document_id IS NOT NULL
                    DO UPDATE SET
                        doc_title_snapshot = excluded.doc_title_snapshot,
                        category_snapshot = excluded.category_snapshot,
                        active_seconds = reading_sessions.active_seconds + excluded.active_seconds,
                        pages_read = reading_sessions.pages_read + excluded.pages_read,
                        updated_at = excluded.updated_at
                    """,
                    (date_str, document_id, doc_title_snapshot, cat, added_sec, newly_counted, now),
                )
            self._conn.commit()
            return (added_sec, newly_counted)

    def reset_reading_log(self) -> None:
        """Explicit user action only — clears reading_sessions and read_pages."""
        with self._lock:
            self._conn.execute("DELETE FROM reading_sessions")
            self._conn.execute("DELETE FROM read_pages")
            self._conn.commit()

    def get_heatmap_data(
        self,
        *,
        weeks: int = 26,
        metric: str = "minutes",
        end_date: date | None = None,
    ) -> dict[str, Any]:
        today = end_date or local_today()
        # Grid rows are Mon(0)..Sun(6). End column is the week containing `today`.
        days_since_monday = today.weekday()
        current_week_monday = today - timedelta(days=days_since_monday)
        start_monday = current_week_monday - timedelta(weeks=weeks - 1)
        start_str = start_monday.isoformat()
        end_str = today.isoformat()

        with self._lock:
            range_rows = self._conn.execute(
                """
                SELECT date, SUM(active_seconds) AS sec, SUM(pages_read) AS pgs
                FROM reading_sessions
                WHERE date >= ? AND date <= ?
                GROUP BY date
                """,
                (start_str, end_str),
            ).fetchall()

            all_rows = self._conn.execute(
                """
                SELECT date, SUM(active_seconds) AS sec, SUM(pages_read) AS pgs
                FROM reading_sessions
                GROUP BY date
                ORDER BY date ASC
                """
            ).fetchall()

        by_date: dict[str, tuple[int, int]] = {
            str(r["date"]): (int(r["sec"] or 0), int(r["pgs"] or 0))
            for r in range_rows
        }

        cells: list[DaySummary] = []
        cursor = start_monday
        end_sunday = current_week_monday + timedelta(days=6)
        range_active_days = 0
        range_total_seconds = 0
        range_total_pages = 0

        while cursor <= end_sunday:
            d_str = cursor.isoformat()
            if cursor <= today:
                sec, pgs = by_date.get(d_str, (0, 0))
                lvl = intensity_level(sec, pgs, metric)
                if sec >= 60:
                    range_active_days += 1
                range_total_seconds += sec
                range_total_pages += pgs
            else:
                sec, pgs, lvl = 0, 0, -1  # future day placeholder
            cells.append(DaySummary(d_str, sec, pgs, lvl))
            cursor += timedelta(days=1)

        # Streaks computed across full history (days with active_seconds >= 60)
        active_dates: set[date] = set()
        for r in all_rows:
            if int(r["sec"] or 0) >= 60:
                try:
                    active_dates.add(date.fromisoformat(str(r["date"])))
                except ValueError:
                    pass

        longest_streak = 0
        if active_dates:
            sorted_dates = sorted(active_dates)
            run = 1
            longest_streak = 1
            for prev_d, curr_d in zip(sorted_dates, sorted_dates[1:]):
                if (curr_d - prev_d).days == 1:
                    run += 1
                    if run > longest_streak:
                        longest_streak = run
                else:
                    run = 1

        current_streak = 0
        check_day = today
        if check_day not in active_dates:
            check_day = today - timedelta(days=1)
        while check_day in active_dates:
            current_streak += 1
            check_day -= timedelta(days=1)

        return {
            "start_monday": start_monday,
            "today": today,
            "weeks": weeks,
            "metric": metric,
            "cells": cells,
            "active_days": range_active_days,
            "current_streak": current_streak,
            "longest_streak": longest_streak,
            "total_seconds": range_total_seconds,
            "total_pages": range_total_pages,
        }

    def get_day_details(self, date_str: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT
                    document_id,
                    COALESCE(d.title, rs.doc_title_snapshot) AS title,
                    COALESCE(d.category, rs.category_snapshot) AS category,
                    rs.active_seconds,
                    rs.pages_read,
                    CASE WHEN d.id IS NULL THEN 1 ELSE 0 END AS is_deleted
                FROM reading_sessions rs
                LEFT JOIN documents d ON d.id = rs.document_id
                WHERE rs.date = ?
                ORDER BY rs.active_seconds DESC, rs.pages_read DESC, rs.id ASC
                """,
                (date_str,),
            ).fetchall()
            return [dict(r) for r in rows]
