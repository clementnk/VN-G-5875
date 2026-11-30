"""Sống qua ngày: cho thời gian trôi nhiều ngày (rules.json `live`).

Một đời người trong game dài vài chục năm, không thể chơi từng lượt 5 phút. Lệnh này
cho người chơi sống bình thường ở chỗ đang đứng 1 ngày, 1 tuần, 1 tháng hoặc 1 mùa:

- Mỗi ngày chạy đủ việc của ngày mới (`GameState.day_hooks`): ruộng, chợ, tiệm, phe phái,
  tin tức, tin đồn, vết thương, sinh nhật... và A-life chạy theo nhịp `tick_minutes` của nó.
- Người chơi hồi sức theo tuổi (aging.heal_mult), trạng thái thuốc hết dần.
- Không chạy từng lượt trên bản đồ vùng, nên kẻ địch trên màn hình không đi.
- Giao diện cho ngày trôi từ từ (`day_seconds` mỗi ngày, ngắn nhất `min_seconds` cho cả quãng):
  thấy ngày tháng đổi, chuyện trong ngày hiện ra, nhấn phím bất kỳ là dừng (`begin`/`step`/`finish`).

Tự dừng sớm khi có chuyện:
- gặp sự kiện quanh chỗ ở (bảng `events` của travel.json, xác suất theo mức nguy hiểm
  của vùng): người, thú, đồ bỏ lại... được dựng ngay quanh người chơi;
- người đưa tin ghé qua mang tin lớn (news.live_check), nếu `stop_on_big_news`;
- có kẻ địch lọt vào tầm nhìn, người chơi mất máu, hoặc qua đời (kể cả vì tuổi già).

Ngồi tù (crime.py) dùng chung cách cho thời gian trôi này nhưng `quiet`: không gặp chuyện,
không dừng vì tin tức.

Mọi số ngẫu nhiên lấy từ seed thế giới + ngày nên lưu/tải rồi làm lại vẫn ra như nhau.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from game import dates
from game.climate import MINUTES_PER_DAY

KEEP_PREFIXES = ("Tin tức", "Hôm nay bạn", "Tuổi tác", "Thương tích đã lành", "Bạn trút", "Con ", "Vợ ", "Chồng ")


@dataclass
class LiveReport:
    asked: int
    days: int = 0
    stop: str = ""                      # vì sao dừng sớm ("" = sống đủ số ngày)
    event: str = ""
    lines: list[str] = field(default_factory=list)   # chuyện đáng kể trong lúc sống qua
    quiet: bool = False
    start: object = None
    log_mark: int = 0
    done: bool = False


def cfg(state) -> dict:
    return state.data.rules["live"]


def options(state) -> list[tuple[int, str]]:
    """Các lựa chọn (số ngày, tên) cho menu."""
    return [(o["days"], o["name"]) for o in cfg(state)["options"]]


def blocked(state) -> str:
    """Lý do không sống qua ngày được ("" = được)."""
    if not getattr(state, "climate", None):
        return "Ở đây không có ngày tháng để trôi."
    if state.game_over:
        return "Ván đã kết thúc."
    if state.visible_enemies():
        return "Không thể yên ổn qua ngày khi có kẻ địch ở gần."
    c = state.player.character
    if c.dying or not state.player.active:
        return "Bạn đang nguy kịch, không thể bỏ mặc thời gian trôi."
    from game import crime
    if crime.investigating_player(state) or getattr(state, "pending_arrest", None) is not None:
        return "Người ta đang đi báo quan về bạn. Yên ổn sao được lúc này."
    return ""


def pace(state, days: int) -> float:
    """Số giây giao diện chờ cho mỗi ngày (cả quãng ít nhất `min_seconds`, nhiều nhất `max_seconds`)."""
    c = cfg(state)
    total = min(c["max_seconds"], max(c["min_seconds"], c["day_seconds"] * days))
    return total / max(1, days)


def begin(state, days: int, quiet: bool = False) -> LiveReport:
    """Bắt đầu sống qua `days` ngày. Bị chặn thì báo cáo có `stop` và `done`."""
    report = LiveReport(days, quiet=quiet)
    why = "" if quiet else blocked(state)
    if why:
        report.stop, report.done = why, True
        state.log(why)
        return report
    report.start = dates.today(state)
    report.log_mark = len(state.messages)
    state.big_news = ""
    state.__dict__["_news_lines"] = []
    return report


def step(state, report: LiveReport) -> bool:
    """Sống thêm một ngày. Trả về False khi đã xong (đủ ngày hoặc dừng sớm)."""
    if report.done:
        return False
    if report.days >= report.asked:
        report.done = True
        return False
    from game import alife, news
    from game.aging import heal_mult
    from game.fast_travel import _stage_event
    from game.items import tick_statuses
    from game.loot import weighted_choice
    c, w, live_cfg = state.player.character, state.data.rules["world"], cfg(state)
    turns_per_day = MINUTES_PER_DAY // w["minutes_per_turn"]
    tick = max(w["minutes_per_turn"], state.data.living["alife"]["tick_minutes"]
               if getattr(state.data, "living", None) and "alife" in state.data.living else 120)
    rng = random.Random(f"{state.world.seed if state.world else 0}:live:{state.climate.day}")
    hp = c.health
    day = state.climate.day
    steps = MINUTES_PER_DAY // tick
    for _ in range(steps):                            # cả một ngày: từng nhịp A-life, thời tiết đổi theo chuỗi
        state.climate.minutes += tick
        state.turn += tick // w["minutes_per_turn"]
        state.climate.turns_in_weather += tick // w["minutes_per_turn"]
        if state.climate.turns_in_weather >= w["weather_change_every"]:
            state.climate.turns_in_weather = 0
            state.climate.weather_id = state.climate.next_weather(rng)
        if state.climate.day != day:
            day = state.climate.day
            state.day_hooks()
        alife.turn(state)
    state.climate.minutes += MINUTES_PER_DAY - steps * tick
    for _ in range(turns_per_day):
        tick_statuses(c)
    per_day = max(1, round(turns_per_day / w["regen_every"] * heal_mult(state)))
    c.restore_health(per_day)
    c.restore_resolve(per_day)
    report.days += 1
    if not state.player.active or c.dead:
        return _stop(report, state.death_cause or "Bạn không qua khỏi.")
    if report.quiet:
        state.big_news = ""
        return _more(report)
    if c.health < hp:
        return _stop(report, "Bạn bị thương trong lúc sống qua ngày.")
    if state.world:
        came = news.live_check(state)                 # người đưa tin ghé qua mang tin mới
        if came and live_cfg["stop_on_big_news"]:
            return _stop(report, came)
    if state.big_news and live_cfg["stop_on_big_news"]:
        return _stop(report, "Có tin lớn: " + state.big_news)
    if state.world:
        from game import events
        if events.roll_day(state, state.climate.day - 1):   # hai cơ hội có chuyện của ngày vừa sống
            ev = events.current(state)
            return _stop(report, f"Có chuyện: {ev['title']}.")
    danger = state.region.get("danger", 0) if state.world else 0
    if rng.random() < live_cfg["event_chance"] + live_cfg["event_per_danger"] * danger:
        ev = weighted_choice(state.data.travel["events"], rng)
        report.event = ev["id"]
        _stage_event(state, ev["id"], rng)
        return _stop(report, rng.choice(ev["texts"]).format(region=state.region["name"]))
    if state.visible_enemies():
        return _stop(report, "Có người lạ xuất hiện quanh chỗ bạn ở.")
    return _more(report)


def _stop(report: LiveReport, why: str) -> bool:
    report.stop, report.done = why, True
    return False


def _more(report: LiveReport) -> bool:
    if report.days >= report.asked:
        report.done = True
        return False
    return True


def recent(state, report: LiveReport, n: int = 6) -> list[str]:
    """Chuyện đáng kể từ lúc bắt đầu (cho giao diện hiện trong lúc ngày trôi)."""
    news_lines = set(state.__dict__.get("_news_lines", []))
    return [m for m in state.messages[report.log_mark:] if m.startswith(KEEP_PREFIXES) or m in news_lines][-n:]


def finish(state, report: LiveReport) -> LiveReport:
    """Dọn nhật ký (chỉ giữ chuyện đáng kể) và ghi một dòng tổng kết."""
    if report.start is None:
        return report
    report.done = True
    report.lines = recent(state, report, 8)
    del state.messages[report.log_mark:]
    end = dates.today(state)
    if report.quiet:
        head = f"{report.days} ngày trôi qua, hôm nay {dates.short(end)}."
    else:
        head = (f"Bạn sống qua {report.days} ngày, từ {dates.short(report.start)} tới {dates.short(end)} "
                f"({dates.season(end, north=_north(state))}).")
    state.log(head, *report.lines)
    if report.stop:
        state.log(report.stop)
    state.big_news = ""
    state.__dict__["_news_lines"] = []
    state.update_fov()
    report.start = None
    return report


def live(state, days: int, quiet: bool = False) -> LiveReport:
    """Sống qua `days` ngày ở chỗ đang đứng (một mạch, không chờ). Trả về báo cáo."""
    report = begin(state, days, quiet)
    while step(state, report):
        pass
    return finish(state, report)


def _north(state) -> bool:
    r = state.region if state.world else {}
    return r.get("part", "") == "bac"
