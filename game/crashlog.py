"""Ghi nhật ký lỗi khi game văng (crash).

Khi có lỗi không bắt được, `write_crashlog` ghi một file
`crashlogs/crash-<ngày-giờ>.txt` cạnh file exe (chạy từ mã nguồn: trong repo)
gồm: phiên bản Python, hệ điều hành, tham số dòng lệnh, toàn bộ traceback, và
nếu ván đang chạy thì thêm seed, số năm, vùng, lượt, nhân vật, vài dòng nhật ký
cuối. Gửi file này kèm khi báo lỗi.
"""

from __future__ import annotations

import datetime
import platform
import sys
import traceback
from pathlib import Path

from game.paths import app_dir

CURRENT_STATE = None   # giao diện (ui/app.py) gán ván đang chơi vào đây để crash log đọc được


def crash_dir() -> Path:
    return app_dir() / "crashlogs"


def crash_text(exc: BaseException) -> str:
    from game import __version__
    lines = [f"Wasteland ASCII {__version__} crash log, {datetime.datetime.now().isoformat(timespec='seconds')}",
             f"Python {sys.version.split()[0]} · {platform.platform()} · exe={bool(getattr(sys, 'frozen', False))}",
             f"Tham số: {sys.argv[1:]}", "", "Traceback:"]
    lines += "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)).splitlines()
    s = CURRENT_STATE
    if s is not None:
        try:
            c = s.player.character
            lines += ["", "Ván đang chơi:",
                      f"  seed {s.world.seed if s.world else '-'}, {s.world.years if s.world else '-'} năm, "
                      f"vùng {s.region_id}, lượt {s.turn}",
                      f"  {c.name} ({s.background_name}) cấp {c.level}, máu {c.health}/{c.health_max}, "
                      f"vị trí {s.player.pos}, đồng đội {len(s.companions())}",
                      "  Nhật ký cuối:"] + [f"    {m}" for m in s.messages[-15:]]
        except Exception as e:  # crash log không được tự văng
            lines.append(f"  (không đọc được trạng thái ván: {e!r})")
    return "\n".join(lines) + "\n"


def write_crashlog(exc: BaseException, directory: Path | None = None) -> Path | None:
    """Ghi crash log, trả về đường dẫn (None nếu không ghi được)."""
    directory = Path(directory or crash_dir())
    try:
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"crash-{datetime.datetime.now().strftime('%Y%m%d-%H%M%S')}.txt"
        path.write_text(crash_text(exc), encoding="utf-8")
        return path
    except OSError:
        return None
