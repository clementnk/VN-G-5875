"""Ghi nhật ký lỗi khi game gặp sự cố không lường trước."""

from __future__ import annotations

import datetime
import platform
import sys
import traceback
from pathlib import Path

from game.paths import app_dir

CURRENT_STATE = None


def crash_dir() -> Path:
    return app_dir() / "crashlogs"


def crash_text(exc: BaseException) -> str:
    from game import __version__
    lines = [
        f"VN-G-5875 {__version__} crash log, {datetime.datetime.now().isoformat(timespec='seconds')}",
        f"Python {sys.version.split()[0]} · {platform.platform()} · exe={bool(getattr(sys, 'frozen', False))}",
        f"Tham số: {sys.argv[1:]}",
        "",
        "Traceback:",
    ]
    lines += "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)).splitlines()
    s = CURRENT_STATE
    if s is not None:
        try:
            lines += [
                "",
                "Ván đang chơi:",
                f"  Triều đại #{s.reign_number} · {s.ruler_name} · Năm {s.year} · Lượt {s.turn}",
                f"  Chỉ số: {s.pillars}",
                f"  Thẻ hiện tại: {s.current_card.id if s.current_card else '-'}",
            ]
        except Exception as e:
            lines.append(f"  (không đọc được trạng thái: {e!r})")
    return "\n".join(lines) + "\n"


def write_crashlog(exc: BaseException, directory: Path | None = None) -> Path | None:
    directory = Path(directory or crash_dir())
    try:
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"crash-{datetime.datetime.now().strftime('%Y%m%d-%H%M%S')}.txt"
        path.write_text(crash_text(exc), encoding="utf-8")
        return path
    except OSError:
        return None
