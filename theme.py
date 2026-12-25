from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

import paths

# ---------------------------------------------------------------------------
# Design Tokens — Quiet Editorial Paper Archive (Light & Dark)
# ---------------------------------------------------------------------------
BG_SHELF = "#F5F2EB"
BG_SURFACE = "#FDFCF9"
BG_SURFACE_ALT = "#EFEBE2"
BG_INPUT = "#FAF8F3"
BORDER_HAIRLINE = "#E1DBD0"
BORDER_STRONG = "#CBC2B3"
INK_PRIMARY = "#1E1C19"
INK_MUTED = "#6D685E"
INK_SUBTLE = "#8F8A7E"

ACCENT = "#9A4329"
ACCENT_HOVER = "#81351F"
ACCENT_SOFT = "#EFE2DB"
DANGER = "#8E2F23"
DANGER_HOVER = "#74251B"

# Heatmap 5-step warm terracotta ramp (matches paper palette)
HEATMAP_LEVELS = (
    "#EAE5DA",  # Level 0 (empty)
    "#E6C9BC",  # Level 1
    "#D0967F",  # Level 2
    "#B46245",  # Level 3
    "#9A4329",  # Level 4
)
HEATMAP_EMPTY_BORDER = QColor(30, 28, 25, 16)  # ~rgba(30,28,25,0.06)

_LIGHT_TOKENS = {
    "BG_SHELF": "#F5F2EB",
    "BG_SURFACE": "#FDFCF9",
    "BG_SURFACE_ALT": "#EFEBE2",
    "BG_INPUT": "#FAF8F3",
    "BORDER_HAIRLINE": "#E1DBD0",
    "BORDER_STRONG": "#CBC2B3",
    "INK_PRIMARY": "#1E1C19",
    "INK_MUTED": "#6D685E",
    "INK_SUBTLE": "#8F8A7E",
    "ACCENT": "#9A4329",
    "ACCENT_HOVER": "#81351F",
    "ACCENT_SOFT": "#EFE2DB",
    "DANGER": "#8E2F23",
    "DANGER_HOVER": "#74251B",
    "HEATMAP_LEVELS": ("#EAE5DA", "#E6C9BC", "#D0967F", "#B46245", "#9A4329"),
    "HEATMAP_EMPTY_BORDER": QColor(30, 28, 25, 16),
}

_DARK_TOKENS = {
    "BG_SHELF": "#181614",
    "BG_SURFACE": "#211E1B",
    "BG_SURFACE_ALT": "#2A2622",
    "BG_INPUT": "#1D1B18",
    "BORDER_HAIRLINE": "#332E29",
    "BORDER_STRONG": "#48413A",
    "INK_PRIMARY": "#EAE5DC",
    "INK_MUTED": "#A39B8F",
    "INK_SUBTLE": "#7A7368",
    "ACCENT": "#C86D4F",
    "ACCENT_HOVER": "#D97F60",
    "ACCENT_SOFT": "#3D2820",
    "DANGER": "#C95A4B",
    "DANGER_HOVER": "#DA6E5F",
    "HEATMAP_LEVELS": ("#24211E", "#4A2F26", "#744233", "#A0563E", "#C86D4F"),
    "HEATMAP_EMPTY_BORDER": QColor(234, 229, 220, 18),
}

_dark_mode: bool = False


def is_dark_mode() -> bool:
    return _dark_mode


def set_dark_mode(enabled: bool) -> None:
    """Switch global shelf/chrome design tokens between light paper and warm dark."""
    global _dark_mode
    global BG_SHELF, BG_SURFACE, BG_SURFACE_ALT, BG_INPUT
    global BORDER_HAIRLINE, BORDER_STRONG, INK_PRIMARY, INK_MUTED, INK_SUBTLE
    global ACCENT, ACCENT_HOVER, ACCENT_SOFT, DANGER, DANGER_HOVER
    global HEATMAP_LEVELS, HEATMAP_EMPTY_BORDER

    _dark_mode = bool(enabled)
    t = _DARK_TOKENS if _dark_mode else _LIGHT_TOKENS
    BG_SHELF = t["BG_SHELF"]
    BG_SURFACE = t["BG_SURFACE"]
    BG_SURFACE_ALT = t["BG_SURFACE_ALT"]
    BG_INPUT = t["BG_INPUT"]
    BORDER_HAIRLINE = t["BORDER_HAIRLINE"]
    BORDER_STRONG = t["BORDER_STRONG"]
    INK_PRIMARY = t["INK_PRIMARY"]
    INK_MUTED = t["INK_MUTED"]
    INK_SUBTLE = t["INK_SUBTLE"]
    ACCENT = t["ACCENT"]
    ACCENT_HOVER = t["ACCENT_HOVER"]
    ACCENT_SOFT = t["ACCENT_SOFT"]
    DANGER = t["DANGER"]
    DANGER_HOVER = t["DANGER_HOVER"]
    HEATMAP_LEVELS = t["HEATMAP_LEVELS"]
    HEATMAP_EMPTY_BORDER = t["HEATMAP_EMPTY_BORDER"]


HEATMAP_CELL_RADIUS = 2
HEATMAP_CELL_GAP = 3

SHELF_MAX_WIDTH = 1120

MOTION_FAST = 160
MOTION_NORMAL = 230
MOTION_SLOW = 300


@dataclass(frozen=True)
class ReaderTheme:
    key: str
    label: str
    surround: str
    chrome_bg: str
    chrome_border: str
    ink: str
    muted: str
    subtle: str
    accent: str
    surface: str
    shadow_alpha: int


READER_THEMES: dict[str, ReaderTheme] = {
    "paper": ReaderTheme(
        key="paper",
        label="Paper",
        surround="#F6F2E9",
        chrome_bg="#FAF7F0",
        chrome_border="#E3DDD1",
        ink="#1E1C19",
        muted="#6D685E",
        subtle="#8F8A7E",
        accent="#9A4329",
        surface="#FDFCF9",
        shadow_alpha=24,
    ),
    "white": ReaderTheme(
        key="white",
        label="White",
        surround="#FFFFFF",
        chrome_bg="#FAFAF8",
        chrome_border="#E5E3DE",
        ink="#1E1C19",
        muted="#69665F",
        subtle="#8D8A82",
        accent="#9A4329",
        surface="#FFFFFF",
        shadow_alpha=20,
    ),
    "night": ReaderTheme(
        key="night",
        label="Night",
        surround="#171614",
        chrome_bg="#1F1D1A",
        chrome_border="#322F2A",
        ink="#EAE5DC",
        muted="#9F988C",
        subtle="#757066",
        accent="#C86D4F",
        surface="#23211D",
        shadow_alpha=120,
    ),
}


def get_reader_theme(key: str) -> ReaderTheme:
    return READER_THEMES.get(key, READER_THEMES["paper"])


# ---------------------------------------------------------------------------
# Fonts
# ---------------------------------------------------------------------------
_serif_family: str = "Georgia"
_sans_family: str = "Segoe UI"
_fonts_loaded: bool = False


def load_fonts() -> tuple[str, str]:
    """Load optional bundled fonts from assets/fonts/, falling back cleanly."""
    global _serif_family, _sans_family, _fonts_loaded
    if _fonts_loaded:
        return _serif_family, _sans_family

    loaded_families: list[str] = []
    fdir = paths.fonts_dir()
    if fdir.exists():
        for ext in ("*.ttf", "*.otf", "*.ttc"):
            for font_path in sorted(fdir.glob(ext)):
                font_id = QFontDatabase.addApplicationFont(str(font_path))
                if font_id >= 0:
                    loaded_families.extend(QFontDatabase.applicationFontFamilies(font_id))

    all_families = set(QFontDatabase.families()) | set(loaded_families)

    for candidate in ("Newsreader", "Newsreader 14pt", "Newsreader Optical Size", "Georgia", "Times New Roman"):
        if candidate in all_families:
            _serif_family = candidate
            break

    for candidate in ("DM Sans", "Segoe UI", "Inter", "Arial"):
        if candidate in all_families:
            _sans_family = candidate
            break

    _fonts_loaded = True
    return _serif_family, _sans_family


def serif_family() -> str:
    return _serif_family


def sans_family() -> str:
    return _sans_family


def make_font(
    *,
    serif: bool = False,
    size_px: int = 13,
    weight: QFont.Weight = QFont.Weight.Normal,
    tabular: bool = False,
    italic: bool = False,
    letter_spacing: float = 0.0,
) -> QFont:
    font = QFont(_serif_family if serif else _sans_family)
    font.setPixelSize(size_px)
    font.setWeight(weight)
    font.setItalic(italic)
    font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    if letter_spacing:
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, letter_spacing)
    if tabular:
        # Enable OpenType tabular lining numerals (tnum) when available in Qt 6.7+
        try:
            tag = QFont.Tag.fromString("tnum")
            if tag is not None:
                font.setFeature(tag, 1)
        except (AttributeError, TypeError):
            pass
    return font


# ---------------------------------------------------------------------------
# Minimal 1.5px Stroke SVG Icons (inline, zero external files required)
# ---------------------------------------------------------------------------
_SVG_PATHS: dict[str, str] = {
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="M20 20l-3.8-3.8"/>',
    "more": '<circle cx="6" cy="12" r="1.2" fill="{c}" stroke="none"/>'
            '<circle cx="12" cy="12" r="1.2" fill="{c}" stroke="none"/>'
            '<circle cx="18" cy="12" r="1.2" fill="{c}" stroke="none"/>',
    "arrow_left": '<path d="M19 12H5M11 6l-6 6 6 6"/>',
    "bookmark": '<path d="M7 4h10a1 1 0 0 1 1 1v15l-6-3.8L6 20V5a1 1 0 0 1 1-1z"/>',
    "bookmark_filled": '<path d="M7 4h10a1 1 0 0 1 1 1v15l-6-3.8L6 20V5a1 1 0 0 1 1-1z" fill="{c}"/>',
    "sidebar_left": '<rect x="3.5" y="4.5" width="17" height="15" rx="2"/><path d="M9 4.5v15"/>',
    "switcher": '<path d="M4.5 6.5h4v11h-4zM10.5 6.5h4v11h-4zM16.5 7.5l3 10"/>',
    "zoom_in": '<circle cx="11" cy="11" r="6.5"/><path d="M19.5 19.5l-3.8-3.8M11 8v6M8 11h6"/>',
    "zoom_out": '<circle cx="11" cy="11" r="6.5"/><path d="M19.5 19.5l-3.8-3.8M8 11h6"/>',
    "minus": '<path d="M6 12h12"/>',
    "fit_width": '<path d="M4 6v12M20 6v12M7.5 12h9M10 9.5L7.5 12l2.5 2.5M14 9.5l2.5 2.5L14 14.5"/>',
    "fit_page": '<rect x="5" y="4" width="14" height="16" rx="1.5"/><path d="M9 8.5V7h1.5M15 8.5V7h-1.5M9 15.5V17h1.5M15 15.5V17h-1.5"/>',
    "continuous": '<rect x="5" y="3.5" width="14" height="7" rx="1.2"/><rect x="5" y="13.5" width="14" height="7" rx="1.2"/>',
    "single_page": '<rect x="5.5" y="3.5" width="13" height="17" rx="1.5"/><path d="M8.5 8h7M8.5 11.5h7M8.5 15h4.5"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6l1.4 1.4M17 17l1.4 1.4M18.4 5.6L17 7M7 17l-1.4 1.4"/>',
    "moon": '<path d="M19.5 14.2A7.5 7.5 0 1 1 9.8 4.5a6 6 0 0 0 9.7 9.7z"/>',
    "invert": '<circle cx="12" cy="12" r="7.5"/><path d="M12 4.5a7.5 7.5 0 0 1 0 15z" fill="{c}" stroke="none"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="M12 3.5v2M12 18.5v2M3.5 12h2M18.5 12h2M6 6l1.4 1.4M16.6 16.6L18 18M18 6l-1.4 1.4M7.4 16.6L6 18"/>',
    "close": '<path d="M6.5 6.5l11 11M17.5 6.5l-11 11"/>',
    "chevron_down": '<path d="M6.5 9.5l5.5 5.5 5.5-5.5"/>',
    "chevron_up": '<path d="M6.5 14.5l5.5-5.5 5.5 5.5"/>',
    "chevron_left": '<path d="M14.5 6.5L9 12l5.5 5.5"/>',
    "chevron_right": '<path d="M9.5 6.5L15 12l-5.5 5.5"/>',
    "folder": '<path d="M3.5 7a1.5 1.5 0 0 1 1.5-1.5h4.2l2 2H19a1.5 1.5 0 0 1 1.5 1.5v8.5A1.5 1.5 0 0 1 19 19H5a1.5 1.5 0 0 1-1.5-1.5z"/>',
    "trash": '<path d="M5 7h14M9.5 7V5h5v2M7 7l1 12.5a1 1 0 0 0 1 .9h6a1 1 0 0 0 1-.9L17 7"/>',
    "edit": '<path d="M4.5 19.5h3.5L18.6 8.9a1.8 1.8 0 0 0 0-2.5l-1-1a1.8 1.8 0 0 0-2.5 0L4.5 16z"/>',
    "swap": '<path d="M7 8h11M15 5l3 3-3 3M17 16H6M9 13l-3 3 3 3"/>',
    "reset": '<path d="M5.5 12a6.5 6.5 0 1 1 1.9 4.6M5.5 12V7.5M5.5 12H10"/>',
    "check": '<path d="M5.5 12.5l4.2 4.2L18.5 7.5"/>',
    "upload": '<path d="M12 16V5M7.5 9.5L12 5l4.5 4.5M5 19h14"/>',
    "focus": '<path d="M4.5 9V5.5a1 1 0 0 1 1-1H9M15 4.5h3.5a1 1 0 0 1 1 1V9M19.5 15v3.5a1 1 0 0 1-1 1H15M9 19.5H5.5a1 1 0 0 1-1-1V15"/>',
    "book": '<path d="M5 5a1.5 1.5 0 0 1 1.5-1.5H19v15H6.5A1.5 1.5 0 0 0 5 20zM5 18.5h14"/>',
    "module": '<rect x="4" y="5" width="16" height="14" rx="1.5"/><path d="M8 9.5h8M8 13h5"/>',
}


def _render_svg_pixmap(name: str, color: str, logical_size: int, dpr: float) -> QPixmap:
    inner = _SVG_PATHS[name].replace("{c}", color)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        f'fill="none" stroke="{color}" stroke-width="1.55" '
        f'stroke-linecap="round" stroke-linejoin="round">{inner}</svg>'
    )
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    px = max(1, int(round(logical_size * dpr)))
    pm = QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    renderer.render(painter, QRectF(0, 0, px, px))
    painter.end()
    pm.setDevicePixelRatio(dpr)
    return pm


@lru_cache(maxsize=256)
def svg_icon(name: str, color: str = INK_PRIMARY, size: int = 16) -> QIcon:
    icon = QIcon()
    for dpr in (1.0, 2.0):
        icon.addPixmap(_render_svg_pixmap(name, color, size, dpr))
    return icon


def svg_pixmap(name: str, color: str = INK_PRIMARY, size: int = 16, dpr: float = 2.0) -> QPixmap:
    return _render_svg_pixmap(name, color, size, dpr)


def build_app_qss() -> str:
    sans = _sans_family
    sb_handle = "rgba(234, 229, 220, 0.18)" if _dark_mode else "rgba(30, 28, 25, 0.18)"
    sb_hover = "rgba(234, 229, 220, 0.34)" if _dark_mode else "rgba(30, 28, 25, 0.34)"
    return f"""
QWidget {{
    font-family: "{sans}", "Segoe UI", sans-serif;
    color: {INK_PRIMARY};
    background-color: transparent;
}}
QMainWindow {{
    background-color: {BG_SHELF};
}}
QToolTip {{
    background-color: {BG_SURFACE};
    color: {INK_PRIMARY};
    border: 1px solid {BORDER_STRONG};
    border-radius: 3px;
    padding: 5px 8px;
    font-size: 12px;
}}
QLineEdit, QPlainTextEdit {{
    background-color: {BG_SURFACE};
    color: {INK_PRIMARY};
    border: 1px solid {BORDER_HAIRLINE};
    border-radius: 4px;
    padding: 5px 9px;
    selection-background-color: {ACCENT_SOFT};
    selection-color: {INK_PRIMARY};
}}
QLineEdit:focus, QPlainTextEdit:focus {{
    border-color: {BORDER_STRONG};
}}
QComboBox {{
    background-color: transparent;
    color: {INK_MUTED};
    border: 1px solid transparent;
    border-radius: 4px;
    padding: 4px 20px 4px 8px;
    font-size: 12px;
}}
QComboBox:hover {{
    color: {INK_PRIMARY};
    background-color: {BG_SURFACE_ALT};
}}
QComboBox::drop-down {{
    border: none;
    width: 16px;
}}
QComboBox::down-arrow {{
    width: 0px;
    height: 0px;
}}
QComboBox QAbstractItemView {{
    background-color: {BG_SURFACE};
    color: {INK_PRIMARY};
    border: 1px solid {BORDER_STRONG};
    border-radius: 4px;
    padding: 4px;
    outline: none;
    selection-background-color: {BG_SURFACE_ALT};
    selection-color: {INK_PRIMARY};
}}
QMenu {{
    background-color: {BG_SURFACE};
    color: {INK_PRIMARY};
    border: 1px solid {BORDER_STRONG};
    border-radius: 4px;
    padding: 4px;
}}
QMenu::item {{
    padding: 6px 14px;
    border-radius: 3px;
    font-size: 12px;
}}
QMenu::item:selected {{
    background-color: {BG_SURFACE_ALT};
    color: {INK_PRIMARY};
}}
QMenu::separator {{
    height: 1px;
    background-color: {BORDER_HAIRLINE};
    margin: 4px 8px;
}}
QScrollArea {{
    border: none;
    background: transparent;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 9px;
    margin: 2px 1px 2px 1px;
}}
QScrollBar::handle:vertical {{
    background: {sb_handle};
    border-radius: 3px;
    min-height: 28px;
}}
QScrollBar::handle:vertical:hover {{
    background: {sb_hover};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
    height: 0px;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 9px;
    margin: 1px 2px 1px 2px;
}}
QScrollBar::handle:horizontal {{
    background: {sb_handle};
    border-radius: 3px;
    min-width: 28px;
}}
QScrollBar::handle:horizontal:hover {{
    background: {sb_hover};
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
    background: transparent;
    width: 0px;
}}
QPushButton {{
    background: transparent;
    color: {INK_PRIMARY};
    border: 1px solid transparent;
    border-radius: 4px;
    padding: 5px 10px;
    font-size: 12px;
}}
QPushButton:hover {{
    background-color: {BG_SURFACE_ALT};
}}
QPushButton[variant="primary"] {{
    background-color: {ACCENT};
    color: #FDFCF9;
    border: 1px solid {ACCENT};
    padding: 6px 14px;
    font-weight: 500;
}}
QPushButton[variant="primary"]:hover {{
    background-color: {ACCENT_HOVER};
    border-color: {ACCENT_HOVER};
}}
QPushButton[variant="outline"] {{
    background-color: {BG_SURFACE};
    color: {INK_PRIMARY};
    border: 1px solid {BORDER_HAIRLINE};
    padding: 5px 12px;
}}
QPushButton[variant="outline"]:hover {{
    border-color: {BORDER_STRONG};
    background-color: {BG_SURFACE_ALT};
}}
QPushButton[variant="danger"] {{
    background-color: {DANGER};
    color: #FDFCF9;
    border: 1px solid {DANGER};
    padding: 5px 12px;
    font-weight: 500;
}}
QPushButton[variant="danger"]:hover {{
    background-color: {DANGER_HOVER};
}}
QPushButton[variant="ghost"] {{
    color: {INK_MUTED};
    padding: 4px 8px;
}}
QPushButton[variant="ghost"]:hover {{
    color: {INK_PRIMARY};
    background-color: {BG_SURFACE_ALT};
}}
QPushButton[variant="icon"] {{
    padding: 5px;
    border-radius: 4px;
}}
QPushButton[variant="icon"]:hover {{
    background-color: {BG_SURFACE_ALT};
}}
"""


def build_reader_scrollbar_qss(theme: ReaderTheme) -> str:
    if theme.key == "night":
        handle = "rgba(234, 229, 220, 0.20)"
        handle_hover = "rgba(234, 229, 220, 0.36)"
    else:
        handle = "rgba(30, 28, 25, 0.18)"
        handle_hover = "rgba(30, 28, 25, 0.34)"
    return f"""
QScrollBar:vertical {{
    background: transparent;
    width: 9px;
    margin: 2px 1px;
}}
QScrollBar::handle:vertical {{
    background: {handle};
    border-radius: 3px;
    min-height: 30px;
}}
QScrollBar::handle:vertical:hover {{
    background: {handle_hover};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
    height: 0px;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 9px;
    margin: 1px 2px;
}}
QScrollBar::handle:horizontal {{
    background: {handle};
    border-radius: 3px;
    min-width: 30px;
}}
QScrollBar::handle:horizontal:hover {{
    background: {handle_hover};
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
    background: transparent;
    width: 0px;
}}
"""
