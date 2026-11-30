"""Cài đặt hình ảnh, hiệu ứng và giới hạn FPS (lưu tại settings.json).

Tối ưu riêng cho laptop đồ họa tích hợp như Intel Core i7-1255U / Intel Iris Xe (1920×1080):
- Luôn khóa trần FPS (30 hoặc 60 FPS), KHÔNG bao giờ chạy không giới hạn làm nóng VGA.
- Tự động hạ còn 15 FPS khi cửa sổ bị ẩn / thu nhỏ (`bg_throttle`).
- Hỗ trợ 3 mức sẵn (Thấp / Trung bình / Cao) cùng từng công tắc hiệu ứng chi tiết.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

FPS_OPTIONS = (30, 60)
WATER_OPTIONS = ("wave", "static", "off")
WATER_LABELS = {"wave": "Gợn sóng", "static": "Tĩnh (nhẹ)", "off": "Tắt"}
WEATHER_OPTIONS = ("full", "low", "off")
WEATHER_LABELS = {"full": "Đầy đủ", "low": "Nhẹ", "off": "Tắt"}
WINDOW_OPTIONS = ("auto", "1280x720", "1366x768", "1600x900", "fullscreen")
WINDOW_LABELS = {
    "auto": "Tự động",
    "1280x720": "1280×720",
    "1366x768": "1366×768",
    "1600x900": "1600×900",
    "fullscreen": "Toàn màn hình",
}

PRESETS: dict[str, dict] = {
    "low": {
        "fps_limit": 30,
        "vsync": True,
        "water_reflection": "off",
        "lighting": False,
        "weather_fx": "off",
        "combat_fx": False,
        "bg_throttle": True,
    },
    "medium": {
        "fps_limit": 60,
        "vsync": True,
        "water_reflection": "static",
        "lighting": True,
        "weather_fx": "low",
        "combat_fx": True,
        "bg_throttle": True,
    },
    "high": {
        "fps_limit": 60,
        "vsync": True,
        "water_reflection": "wave",
        "lighting": True,
        "weather_fx": "full",
        "combat_fx": True,
        "bg_throttle": True,
    },
}


@dataclass
class DisplaySettings:
    fps_limit: int = 60
    vsync: bool = True
    water_reflection: str = "wave"
    lighting: bool = True
    weather_fx: str = "full"
    combat_fx: bool = True
    window_mode: str = "auto"
    show_fps: bool = False
    bg_throttle: bool = True

    def sanitize(self) -> "DisplaySettings":
        if self.fps_limit not in FPS_OPTIONS:
            self.fps_limit = 60 if self.fps_limit > 45 else 30
        self.vsync = bool(self.vsync)
        if self.water_reflection not in WATER_OPTIONS:
            self.water_reflection = "wave"
        self.lighting = bool(self.lighting)
        if self.weather_fx not in WEATHER_OPTIONS:
            self.weather_fx = "full"
        self.combat_fx = bool(self.combat_fx)
        if self.window_mode not in WINDOW_OPTIONS:
            self.window_mode = "auto"
        self.show_fps = bool(self.show_fps)
        self.bg_throttle = bool(self.bg_throttle)
        return self

    def apply_preset(self, name: str) -> None:
        cfg = PRESETS.get(name)
        if not cfg:
            return
        for k, v in cfg.items():
            setattr(self, k, v)
        self.sanitize()

    def current_preset(self) -> str:
        for name, cfg in PRESETS.items():
            if all(getattr(self, k) == v for k, v in cfg.items()):
                return name
        return "custom"

    def resolve_size(self, display_w: int, display_h: int, min_w: int = 1100, min_h: int = 680) -> tuple[int, int]:
        if self.window_mode == "fullscreen" and display_w > 0 and display_h > 0:
            return (display_w, display_h)
        if "x" in self.window_mode:
            w_s, h_s = self.window_mode.split("x", 1)
            return (max(min_w, int(w_s)), max(min_h, int(h_s)))
        w = max(min_w, min(1440, display_w - 60)) if display_w > 0 else 1280
        h = max(min_h, min(860, display_h - 100)) if display_h > 0 else 760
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
