from __future__ import annotations

import sys
from pathlib import Path

_override_data_dir: Path | None = None


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def app_dir() -> Path:
    """Writable directory alongside the script or frozen executable."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def bundle_dir() -> Path:
    """Read-only bundle root containing packaged assets when frozen."""
    if is_frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass).resolve()
    return app_dir()


def assets_dir() -> Path:
    bundled = bundle_dir() / "assets"
    if bundled.exists():
        return bundled
    return app_dir() / "assets"


def fonts_dir() -> Path:
    return assets_dir() / "fonts"


def set_data_dir_override(path: Path | None) -> None:
    """Optional override used by tests or isolated runs."""
    global _override_data_dir
    _override_data_dir = Path(path).resolve() if path is not None else None


def data_dir() -> Path:
    if _override_data_dir is not None:
        return _override_data_dir
    return app_dir() / "data"


def uploads_dir() -> Path:
    return data_dir() / "uploads"


def thumbs_dir() -> Path:
    return data_dir() / "thumbs"


def db_path() -> Path:
    return data_dir() / "library.db"


def ensure_runtime_dirs() -> None:
    data_dir().mkdir(parents=True, exist_ok=True)
    uploads_dir().mkdir(parents=True, exist_ok=True)
    thumbs_dir().mkdir(parents=True, exist_ok=True)


def resolve_upload(filename: str) -> Path:
    safe_name = Path(filename).name
    return uploads_dir() / safe_name


def resolve_thumb(thumbnail_path: str | None) -> Path | None:
    if not thumbnail_path:
        return None
    p = Path(thumbnail_path)
    if p.is_absolute():
        return p
    # Expected format: "thumbs/<uuid>.png" or "<uuid>.png"
    safe_name = p.name
    return thumbs_dir() / safe_name
