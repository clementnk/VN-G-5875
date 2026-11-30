"""Nơi game ghi file của người chơi (ván lưu, bia mộ).

Chạy từ mã nguồn: trong thư mục repo (`saves/`, `morgue/`). Chạy bản exe
portable (đóng gói bằng PyInstaller, `sys.frozen`): ngay cạnh file exe, để cả
thư mục mang đi đâu cũng chơi tiếp được. Dữ liệu chỉ đọc (data/, schemas) thì
PyInstaller giải nén vào thư mục tạm, không liên quan tới đây.
"""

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
    """Bản exe: file lưu nằm ngay cạnh exe. Mã nguồn: thư mục saves/ trong repo."""
    return app_dir() if frozen() else REPO_DIR / "saves"


def morgue_dir() -> Path:
    return app_dir() / "morgue"


def assets_dir() -> Path:
    """Thư mục tài nguyên chỉ đọc (ảnh pixel art...): đi cùng mã nguồn / giải nén bởi PyInstaller."""
    return REPO_DIR / "assets"


def settings_path() -> Path:
    """File cấu hình đồ họa / FPS của người chơi (cạnh exe hoặc trong saves/)."""
    return save_dir() / "settings.json"
