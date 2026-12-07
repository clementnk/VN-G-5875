"""Đường dẫn lưu dữ liệu người chơi và tài nguyên chỉ đọc (chạy từ mã nguồn hoặc bản exe portable)."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent


def frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def app_dir() -> Path:
    """Thư mục chứa file exe (bản portable) hoặc thư mục repo (chạy từ mã nguồn)."""
    return Path(sys.executable).resolve().parent if frozen() else REPO_DIR


def save_dir() -> Path:
    """Bản exe: lưu cạnh exe. Mã nguồn: lưu trong thư mục saves/ của repo."""
    return app_dir() if frozen() else REPO_DIR / "saves"


def data_dir() -> Path:
    """Thư mục dữ liệu JSON chỉ đọc."""
    return REPO_DIR / "data"


def assets_dir() -> Path:
    """Thư mục hình ảnh chỉ đọc."""
    return REPO_DIR / "assets"


def save_file_path() -> Path:
    return save_dir() / "reigns_save.json"


def settings_path() -> Path:
    return save_dir() / "settings.json"
