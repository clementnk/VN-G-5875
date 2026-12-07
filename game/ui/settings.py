"""Cài đặt hiển thị gọn nhẹ cho giao diện Reigns (lưu tại settings.json)."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

FPS_OPTIONS = (30, 60)
WINDOW_OPTIONS = ("auto", "1280x720", "1366x768", "1600x900", "fullscreen")
WINDOW_LABELS = {
    "auto": "Tự động",
    "1280x720": "1280×720",
    "1366x768": "1366×768",
    "1600x900": "1600×900",
    "fullscreen": "Toàn màn hình",
}


@dataclass
class DisplaySettings:
    fps_limit: int = 60
    vsync: bool = True
    window_mode: str = "auto"
    show_backdrop: bool = True
    show_fps: bool = False
    bg_throttle: bool = True

    def sanitize(self) -> "DisplaySettings":
        if self.fps_limit not in FPS_OPTIONS:
            self.fps_limit = 60 if self.fps_limit > 45 else 30
        self.vsync = bool(self.vsync)
        if self.window_mode not in WINDOW_OPTIONS:
            self.window_mode = "auto"
        self.show_backdrop = bool(self.show_backdrop)
        self.show_fps = bool(self.show_fps)
        self.bg_throttle = bool(self.bg_throttle)
        return self

    def resolve_size(self, display_w: int, display_h: int, min_w: int = 960, min_h: int = 660) -> tuple[int, int]:
        if self.window_mode == "fullscreen" and display_w > 0 and display_h > 0:
            return (display_w, display_h)
        if "x" in self.window_mode:
            w_s, h_s = self.window_mode.split("x", 1)
            return (max(min_w, int(w_s)), max(min_h, int(h_s)))
        w = max(min_w, min(1280, display_w - 80)) if display_w > 0 else 1120
        h = max(min_h, min(820, display_h - 100)) if display_h > 0 else 760
        return (w, h)

    @classmethod
    def load(cls, path: Path) -> "DisplaySettings":
        if not path.exists():
            return cls()
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        if not isinstance(raw, dict):
            return cls()
        valid = {k: raw[k] for k in cls.__dataclass_fields__ if k in raw}
        return cls(**valid).sanitize()

    def save(self, path: Path) -> bool:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(asdict(self.sanitize()), ensure_ascii=False, indent=2), encoding="utf-8")
            return True
        except OSError:
            return False
