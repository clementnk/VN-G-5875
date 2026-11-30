"""Tin tức đi bằng người (living.json `news`).

Chuyện lớn xảy ra ở đâu đó trong nước (sự kiện lịch sử thật, lịch sử rẽ hướng vì người chơi,
chiến tranh giữa các phe, người nổi tiếng qua đời...) không tới tai người chơi ngay. Tin bắt
đầu từ nơi xảy ra (`origin`), rồi mỗi ngày lan sang các vùng bên cạnh, nhanh hay chậm tùy thời
kỳ (`spread`: ngựa trạm, rồi báo chí và điện tín, rồi đài phát thanh).

Tin đã tới vùng người chơi đang ở thì người chơi biết qua người:
- người đưa tin (`messengers` theo thời kỳ: lính trạm, người đưa thư, giao liên, người đưa
  tin) từ mép bản đồ tìm tới tận nơi đọc tin; xóm có người thì mõ làng rao tin;
- kẻ tung tin dạo (`gossip`): kể lại tin, có khi kèm lời đồn về chuyện sắp xảy ra
  (timeline.upcoming), đó là cách biết trước mà ra tay đổi lịch sử;
- người trong vùng kể lại khi bạn nói chuyện với họ (`talk_line`).
Đang Sống qua ngày (rest.py) thì người đưa tin ghé qua chỗ bạn ở (`live_check`), và việc sống
qua ngày dừng lại để bạn đọc tin.

Chuyện xảy ra ngay trong `news_radius` vùng quanh bạn thì bạn biết liền (politics.chronicle).
Biên niên sử (màn lịch sử) chỉ hiện những tin bạn đã nghe (`hidden_events`).
Mọi số ngẫu nhiên lấy từ seed thế giới + ngày / lượt, nên lưu rồi tải lại vẫn ra như nhau.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from game import regions
from game.climate import today
from game.world_map import distance


@dataclass
class News:
    id: int
    text: str
    day: int
    regions: set[str] = field(default_factory=set)   # các vùng tin đã lan tới
    heard: bool = False
    event: int = -1              # vị trí trong biên niên sử (history.events), -1 = không có
    prefix: str = ""             # "1/9/1858: " (ngày xảy ra) hay "Tin tức: "


def cfg(state) -> dict:
    return state.data.living["news"]


def items(state) -> list[News]:
    if "news" not in state.__dict__:
        state.news = []
    return state.news


def _year(state) -> int:
    from game.eras import current_year
    return current_year(state.data)


def _by_year(table: list, year: int):
    """[[từ năm, giá trị], ...] -> giá trị của năm `year`."""
    out = table[0][1]
    for start, value in sorted(table, key=lambda x: x[0]):
        if year >= start:
            out = value
    return out


def capital(state) -> str:
    """Nơi phát tin khi không rõ chuyện xảy ra ở đâu: kinh đô / thủ phủ của thời kỳ."""
    rid = _by_year(cfg(state)["capital"], _year(state))
    return rid if rid in state.data.regions else next(iter(state.data.regions))


def publish(state, text: str, origin=(), event: int = -1, prefix: str = "") -> News:
    """Một tin lớn vừa xảy ra ở `origin` (các id vùng). Người chơi chưa biết."""
    regs = {r for r in origin if r in state.data.regions} or {capital(state)}
    n = News(len(items(state)) + 1, text, today(state), regs, event=event, prefix=prefix)
    items(state).append(n)
    if getattr(state, "turn", 0) == 0:               # chuyện xảy ra đúng lúc vào ván: ai cũng đã biết
        hear(state, [n])
    return n


def pending_here(state) -> list[News]:
    """Tin đã lan tới vùng này mà người chơi chưa nghe (cũ trước)."""
    rid = state.region_id
    return [n for n in items(state) if not n.heard and rid in n.regions] if rid else []


def hidden_events(state) -> set[int]:
    """Vị trí trong biên niên sử của những tin người chơi chưa nghe (màn lịch sử bỏ qua)."""
    return {n.event for n in items(state) if not n.heard and n.event >= 0}


def hear(state, news: list[News], via: str = "") -> None:
    """Người chơi nghe các tin `news` (ghi nhật ký; Sống qua ngày dừng lại vì tin lớn)."""
    for n in news:
        if n.heard:
            continue
        n.heard = True
        line = (f"{via}: " if via else "Tin tức: ") + f"{n.prefix}{n.text}"
        state.log(line)
        state.__dict__.setdefault("_news_lines", []).append(line)    # rest.py giữ lại các dòng này
        state.big_news = n.text


def new_day(state) -> None:
    """Qua ngày mới: tin lan sang vùng bên cạnh; quá `max_days` thì cả nước đều biết."""
    if not getattr(state, "world", None) or not items(state):
        return
    c = cfg(state)
    day = today(state)
    chance = _by_year(c["spread"], _year(state))
    everywhere = set(state.data.regions)
    for n in items(state):
        if len(n.regions) == len(everywhere):
            continue
        if day - n.day >= c["max_days"]:
            n.regions = set(everywhere)
            continue
        rng = random.Random(f"{state.world.seed}:news:{n.id}:{day}")
        for rid in sorted(n.regions):
            for nb in regions.neighbors(state.data, rid):
                if nb not in n.regions and rng.random() < chance:
                    n.regions.add(nb)
    keep = c["keep"]
    if len(items(state)) > keep:                     # giữ danh sách gọn: bỏ tin đã nghe, cũ nhất
        heard = [n for n in items(state) if n.heard]
        drop = {id(n) for n in heard[:len(items(state)) - keep]}
        state.news = [n for n in items(state) if id(n) not in drop]


def _messenger_kind(state) -> tuple[str, str]:
    """(tên người đưa tin, câu mở đầu) theo thời kỳ."""
    m = _by_year(cfg(state)["messengers"], _year(state))
    return m["name"], m["line"]


def _upcoming_hint(state, rng: random.Random) -> str:
    """Lời đồn về một chuyện sắp xảy ra trong năm tới (kẻ tung tin dạo)."""
    from game import dates, timeline
    if not getattr(state, "world", None):
        return ""
    soon = []
    now = dates.today(state)
    for e in timeline.upcoming(state, 3):
        d = dates.parse(e["date"])
        if d is not None and 0 <= (d - now).days <= cfg(state)["hint_days"]:
            soon.append(e)
    if not soon or rng.random() >= cfg(state)["hint_chance"]:
        return ""
    e = soon[0]
    return rng.choice(cfg(state)["hint_lines"]).format(text=e["text"][:1].lower() + e["text"][1:])


def zone_turn(state) -> bool:
    """Mỗi lượt trên bản đồ vùng: có tin mới tới vùng mà chưa ai báo thì cho người mang tin tới.
    Trả về True nếu vừa có người được cử đi."""
    if not getattr(state, "world", None) or not state.player.active:
        return False
    news = pending_here(state)
    if not news:
        return False
    if any(getattr(e, "news_ids", None) and e.active for e in state.enemies):
        return False                                  # đã có người đang mang tin tới
    c = cfg(state)
    if state.turn - state.__dict__.get("_news_turn", -10 ** 6) < c["cooldown_turns"]:
        return False
    rng = random.Random(f"{state.world.seed}:{state.region_id}:{state.turn}:news")
    if rng.random() >= c["chance_per_turn"]:
        return False
    state._news_turn = state.turn
    return send(state, news, rng)


def send(state, news: list[News], rng: random.Random) -> bool:
    """Cử người mang `news` tới chỗ người chơi: mõ làng (xóm có người), người đưa tin, hoặc kẻ tung tin."""
    from game import camps
    c = cfg(state)
    camp = camps.here(state)
    crier = None
    if camp is not None and not camp.angry:
        locals_ = [e for e in camps.members(state, camp) if e.role == camps.RESIDENT and not e.dying]
        crier = rng.choice(locals_) if locals_ and rng.random() < c["crier_chance"] else None
    gossip = crier is None and rng.random() < c["gossip_chance"]
    if crier is not None:
        e = crier
        e.news_via = c["crier"].format(name=e.name)
    else:
        from game.rumors import _spawn_spot
        spot = _spawn_spot(state, rng)
        if spot is None:
            return False
        e = state._make_enemy("nguoi_dua_tin" if not gossip else "lu_khach", *spot)
        name, line = _messenger_kind(state)
        if gossip:
            e.character.name = f"{c['gossip_name']} {e.character.name.split()[-1]}"
            e.news_via = c["gossip_line"].format(name=e.character.name)
            e.news_hint = _upcoming_hint(state, rng)
        else:
            e.news_via = line.format(name=e.character.name)
        e.named, e.faction, e.group = True, "", state.new_group()
        e.attitude = "neutral"
        state.enemies.append(e)
        if e.pos in state.visible or distance(e.pos, state.player.pos) <= state.fov_radius() + 4:
            state.log(c["coming"].format(name=e.character.name))
    e.news_ids = [n.id for n in news[-c["per_visit"]:]]
    e.called = c["walk_turns"]
    return True


def arrived(state, actor) -> None:
    """Người mang tin đã tới cạnh bạn: đọc tin (call.approach gọi)."""
    ids = set(getattr(actor, "news_ids", ()) or ())
    actor.news_ids = []
    news = [n for n in items(state) if n.id in ids and not n.heard]
    via = getattr(actor, "news_via", "") or f"{actor.name} kể"
    if news:
        hear(state, news, via)
    hint = getattr(actor, "news_hint", "")
    if hint:
        actor.news_hint = ""
        state.log(f"{actor.name} ghé tai nói nhỏ: \"{hint}\"")
    actor.acquainted = True


def talk_line(state, actor) -> bool:
    """Nói chuyện với người trong vùng: họ biết tin nào đã tới đây từ hôm qua thì kể lại."""
    if not getattr(state, "world", None):
        return False
    day = today(state)
    news = [n for n in pending_here(state) if day - n.day >= 1 or len(n.regions) > 1]
    if not news:
        return False
    from game import speech
    speech.say(state, actor, rng_choice(state, actor, cfg(state)["talk"]))
    hear(state, news[-cfg(state)["per_visit"]:], f"{actor.name} kể")
    return True


def rng_choice(state, actor, lines: list[str]) -> str:
    rng = random.Random(f"{actor.name}:{state.turn}:news_talk")
    return rng.choice(lines)


def live_check(state) -> str:
    """Đang Sống qua ngày: có tin tới vùng thì người đưa tin ghé qua chỗ bạn ở. Trả về câu báo
    ("" nếu không có tin), rest.py dừng lại."""
    news = pending_here(state)
    if not news:
        return ""
    rng = random.Random(f"{state.world.seed}:{state.region_id}:{today(state)}:live_news")
    name, line = _messenger_kind(state)
    via = line.format(name=name)
    hear(state, news[-cfg(state)["per_visit"]:], via)
    for n in news:                                   # tin cũ hơn mấy tin vừa đọc: coi như đã nghe kể lại
        n.heard = True
    hint = _upcoming_hint(state, rng)
    if hint:
        line = f"Người ta còn xì xào: \"{hint}\""
        state.log(line)
        state.__dict__.setdefault("_news_lines", []).append(line)
    return cfg(state)["live_stop"].format(name=name)
