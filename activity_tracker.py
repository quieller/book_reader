from __future__ import annotations

import time

from PySide6.QtCore import QObject, QTimer, Signal

from db import Database, local_today_str

IDLE_TIMEOUT_SECONDS = 120.0
PAGE_DWELL_SECONDS = 3.0
FLUSH_INTERVAL_SECONDS = 20.0
MAX_TICK_GAP_SECONDS = 5.0


class ActivityTracker(QObject):
    """Honest, idle-aware reading time and unique-page dwell tracker.

    Counts active seconds ONLY while:
      - the user is inside Reader View with a document open
      - the application window is focused/active and not minimized
      - user input (scroll, page turn, mouse move, keypress) happened within the last 120s

    Counts a page read at most once per (date, document_id, page_number) after
    remaining on that page for at least 3 active seconds.
    """

    log_flushed = Signal()

    def __init__(self, db: Database, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._db = db

        self._in_reader: bool = False
        self._window_active: bool = True
        self._doc_id: int | None = None
        self._doc_title: str = ""
        self._doc_category: str = "book"
        self._current_page: int = 1

        now = time.monotonic()
        self._last_input_ts: float = now
        self._last_tick_ts: float = now
        self._last_flush_ts: float = now

        self._session_date: str = local_today_str()
        self._pending_seconds: float = 0.0
        self._pending_pages: set[int] = set()
        self._page_dwell_seconds: float = 0.0
        self._page_recorded_for_dwell: bool = False

        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._on_tick)
        self._timer.start()

    # ------------------------------------------------------------------
    # State Hooks
    # ------------------------------------------------------------------
    def start_document(self, doc_id: int, title: str, category: str, page_number: int) -> None:
        self.flush()
        now = time.monotonic()
        self._doc_id = doc_id
        self._doc_title = title
        self._doc_category = category
        self._current_page = max(1, int(page_number))
        self._in_reader = True
        self._session_date = local_today_str()
        self._last_input_ts = now
        self._last_tick_ts = now
        self._last_flush_ts = now
        self._page_dwell_seconds = 0.0
        self._page_recorded_for_dwell = False

    def update_document_meta(self, doc_id: int, title: str, category: str) -> None:
        if self._doc_id == doc_id:
            self._doc_title = title
            self._doc_category = category

    def stop_document(self) -> None:
        self.flush()
        self._in_reader = False
        self._doc_id = None
        self._page_dwell_seconds = 0.0
        self._page_recorded_for_dwell = False

    def set_window_active(self, active: bool) -> None:
        if self._window_active == active:
            return
        if not active:
            self.flush()
        else:
            now = time.monotonic()
            self._last_tick_ts = now
            self._last_input_ts = now
        self._window_active = active

    def notify_user_input(self) -> None:
        self._last_input_ts = time.monotonic()

    def set_current_page(self, page_number: int) -> None:
        page_num = max(1, int(page_number))
        self.notify_user_input()
        if page_num != self._current_page:
            self._current_page = page_num
            self._page_dwell_seconds = 0.0
            self._page_recorded_for_dwell = False

    # ------------------------------------------------------------------
    # Tick & Flush Logic
    # ------------------------------------------------------------------
    def is_eligible(self, now: float | None = None) -> bool:
        if not (self._in_reader and self._window_active and self._doc_id is not None):
            return False
        ts = time.monotonic() if now is None else now
        return (ts - self._last_input_ts) <= IDLE_TIMEOUT_SECONDS

    def _on_tick(self) -> None:
        now = time.monotonic()
        dt = now - self._last_tick_ts
        self._last_tick_ts = now

        # Ignore huge gaps caused by OS sleep / hibernation / debugger pause
        if dt <= 0 or dt > MAX_TICK_GAP_SECONDS:
            return

        # Handle local midnight rollover cleanly
        today_str = local_today_str()
        if today_str != self._session_date:
            self.flush()
            self._session_date = today_str
            self._page_dwell_seconds = 0.0
            self._page_recorded_for_dwell = False

        if self.is_eligible(now):
            self._pending_seconds += dt
            if not self._page_recorded_for_dwell:
                self._page_dwell_seconds += dt
                if self._page_dwell_seconds >= PAGE_DWELL_SECONDS:
                    self._pending_pages.add(self._current_page)
                    self._page_recorded_for_dwell = True

        if (now - self._last_flush_ts) >= FLUSH_INTERVAL_SECONDS:
            self.flush()

    def flush(self) -> None:
        self._last_flush_ts = time.monotonic()
        if self._doc_id is None:
            self._pending_seconds = 0.0
            self._pending_pages.clear()
            return

        whole_seconds = int(self._pending_seconds)
        pages_to_flush = list(self._pending_pages)
        if whole_seconds <= 0 and not pages_to_flush:
            return

        # Keep fractional remainder so periodic flushes don't lose sub-second ticks
        self._pending_seconds -= whole_seconds
        self._pending_pages.clear()

        added_sec, added_pages = self._db.record_session_delta(
            date_str=self._session_date,
            document_id=self._doc_id,
            doc_title_snapshot=self._doc_title,
            category_snapshot=self._doc_category,
            delta_seconds=whole_seconds,
            new_page_numbers=pages_to_flush,
        )
        if added_sec > 0 or added_pages > 0:
            self.log_flushed.emit()

    def shutdown(self) -> None:
        self._timer.stop()
        self.flush()
