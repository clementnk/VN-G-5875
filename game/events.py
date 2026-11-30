"""Sự kiện ngẫu nhiên mỗi ngày (data/areas.json `daily`).

Mỗi ngày có hai cơ hội (`slots`, theo giờ trong ngày) để một chuyện bất ngờ xảy đến với
người chơi: người hành khất, kẻ móc túi, cướp chặn đường, lính khám xét, mời rượu, đám
cưới... Tới giờ của một cơ hội thì tung `chance`; trúng thì chọn một sự kiện hợp lúc này
(thời kỳ `years`, kiểu khu vực đang đứng `where`, ngày hay đêm `time`) theo `weight`.

Sự kiện chờ người chơi chọn (`GameState.pending_event`); giao diện hiện lên như một bức
thư cần trả lời. Mỗi lựa chọn có thể cần tiền (`cost`), cần một món đồ (`need_item`, bị
lấy đi), hoặc tung kỹ năng (`check`) rồi ra kết quả `success` / `fail`; không tung thì ra
`result`. Kết quả: tiền, đồ, máu, Resolve, kinh nghiệm, cảm tình với phe đang giữ vùng,
thời gian trôi (`wait` lượt), hoặc đánh nhau (`fight`: kẻ địch hiện ra ngay quanh bạn).

Mọi số ngẫu nhiên lấy từ seed thế giới + ngày + cơ hội nên lưu/tải rồi chơi lại vẫn như cũ.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from game.loot import weighted_choice


@dataclass
class Pending:
    event_id: str
    day: int
    slot: int


def cfg(state) -> dict:
    return state.data.areas["daily"]


def event_def(state, event_id: str) -> dict:
    return next(e for e in cfg(state)["events"] if e["id"] == event_id)


def _seed(state) -> int:
    return state.world.seed if getattr(state, "world", None) else 0


def _done(state) -> dict:
    if "event_slots" not in state.__dict__:
        state.event_slots = {}
    return state.event_slots


def eligible(state) -> list[dict]:
    from game import areas, dates
    year = dates.year(state)
    kind = areas.current(state).kind
    night = state.climate.phase == "night"
    out = []
    for e in cfg(state)["events"]:
        lo, hi = e.get("years", (0, 9999))
        if not lo <= year <= hi:
            continue
        if e.get("where") and kind not in e["where"]:
            continue
        t = e.get("time", "any")
        if (t == "night" and not night) or (t == "day" and night):
            continue
        out.append(e)
    return out


def roll(state, slot: int, day: int | None = None) -> bool:
    """Tung cơ hội số `slot` của ngày `day` (mặc định hôm nay). True nếu có chuyện."""
    day = state.climate.day if day is None else day
    done = _done(state)
    key = f"{day}:{slot}"
    if key in done:
        return False
    done[key] = True
    if len(done) > 64:                              # chỉ giữ dấu vài ngày gần đây
        for k in sorted(done, key=lambda k: int(k.split(":")[0]))[:-16]:
            del done[k]
    rng = random.Random(f"{_seed(state)}:daily:{day}:{slot}")
    if rng.random() >= cfg(state)["chance"]:
        return False
    pool = eligible(state)
    if not pool:
        return False
    ev = weighted_choice(pool, rng)
    state.pending_event = Pending(ev["id"], day, slot)
    state.log(f"Có chuyện: {ev['title']}.")
    return True


def check(state) -> bool:
    """Gọi mỗi lượt: tới giờ của cơ hội nào hôm nay mà chưa tung thì tung. True nếu có chuyện."""
    if not getattr(state, "world", None) or not state.climate or not state.player.active:
        return False
    if getattr(state, "pending_event", None) is not None:
        return False
    hour = state.climate.hour
    for i, h in enumerate(cfg(state)["slots"]):
        if hour >= h and roll(state, i):
            return True
    return False


def roll_day(state, day: int) -> bool:
    """Sống qua ngày: tung đủ mọi cơ hội của ngày `day` (dừng ở chuyện đầu tiên)."""
    if getattr(state, "pending_event", None) is not None:
        return True
    for i in range(len(cfg(state)["slots"])):
        if roll(state, i, day):
            return True
    return False


# --- lựa chọn -------------------------------------------------------------------------------

def current(state) -> dict | None:
    p = getattr(state, "pending_event", None)
    return event_def(state, p.event_id) if p is not None else None


def choice_block(state, ch: dict) -> str:
    """Lý do không chọn được lựa chọn này ("" = chọn được)."""
    if ch.get("cost") and state.scrap < ch["cost"]:
        return f"cần {ch['cost']} quan tiền"
    if ch.get("need_item") and state.supplies.get(ch["need_item"], 0) <= 0:
        return f"cần {state.data.items[ch['need_item']]['name']}"
    return ""


def choice_note(state, ch: dict) -> str:
    parts = []
    if ch.get("check"):
        skill = state.data.skills[ch["check"]["skill"]]["name"]
        mod = ch["check"].get("mod", 0)
        parts.append(f"tung {skill}" + (f" {mod:+d}" if mod else ""))
    if ch.get("need_item"):
        parts.append(f"mất 1 {state.data.items[ch['need_item']]['name']}")
    return ", ".join(parts)


def choose(state, index: int) -> list[str]:
    """Chọn lựa chọn số `index` của sự kiện đang chờ. Trả về các dòng kết quả."""
    ev = current(state)
    if ev is None or not 0 <= index < len(ev["choices"]):
        return []
    ch = ev["choices"][index]
    if choice_block(state, ch):
        return []
    p = state.pending_event
    state.pending_event = None
    if ch.get("cost"):
        state.scrap -= ch["cost"]
    if ch.get("need_item"):
        state.supplies[ch["need_item"]] -= 1
        if state.supplies[ch["need_item"]] <= 0:
            del state.supplies[ch["need_item"]]
    if ch.get("check"):
        ok = state.skill_roll(ch["check"]["skill"], ch["check"].get("mod", 0))
        out = ch["success" if ok else "fail"]
    else:
        out = ch["result"]
    lines = [out["text"]]
    lines += apply(state, out, random.Random(f"{_seed(state)}:daily:{p.day}:{p.slot}:{index}"))
    for line in lines:
        state.log(line)
    return lines


def apply(state, out: dict, rng: random.Random) -> list[str]:
    """Áp kết quả lên người chơi. Trả về các dòng mô tả thêm."""
    c = state.player.character
    lines = []
    n = out.get("scrap", 0)
    if n > 0:
        state.scrap += n
        lines.append(f"Được {n} quan tiền.")
    elif n < 0:
        lost = min(state.scrap, -n)
        state.scrap -= lost
        if lost:
            lines.append(f"Mất {lost} quan tiền.")
    for iid, k in out.get("items", {}).items():
        state.supplies[iid] += k
        lines.append(f"Được {state.data.items[iid]['name']}" + (f" x{k}" if k > 1 else "") + ".")
    hp = out.get("health", 0)
    if hp > 0:
        got = c.restore_health(hp)
        if got:
            lines.append(f"Hồi {got} máu.")
    elif hp < 0:
        c.take_damage(-hp, rng)
        lines.append(f"Mất {-hp} máu.")
        if not state.player.active and not state.death_cause:
            state.death_cause = "gặp nạn giữa đường"
    res = out.get("resolve", 0)
    if res > 0:
        got = c.restore_resolve(res)
        if got:
            lines.append(f"Hồi {got} Resolve.")
    elif res < 0:
        c.take_stress(-res, rng)
        lines.append(f"Mất {-res} Resolve.")
    if out.get("xp"):
        state.gain_xp(out["xp"], "sự kiện")
    if out.get("rep") and getattr(state, "world", None):
        owner = state.world.history.owner(state.region_id)
        if owner:
            state.change_reputation(owner, out["rep"], "chuyện xảy ra trong vùng")
    if out.get("fight"):
        spawn_fight(state, out["fight"], rng)
    if out.get("wait") and state.player.active:
        for _ in range(out["wait"]):
            if state.game_over or getattr(state, "pending_event", None):
                break
            state.command("wait")
    return lines


def spawn_fight(state, enemy_ids: list[str], rng: random.Random) -> list:
    """Kẻ địch hiện ra ngay quanh người chơi, đã thấy người chơi."""
    from game.overworld import place_group
    from game.world_map import distance
    me = state.player.pos
    occupied = {a.pos for a in state.actors if a.active}
    candidates = sorted(p for p in state.zone_cells if 2 <= distance(p, me) <= 4) or \
        sorted(p for p in state.zone_cells if distance(p, me) <= 8)
    spots = place_group(len(enemy_ids), candidates, state.zone_cells, occupied, rng)
    new = [state._make_enemy(eid, *p) for eid, p in zip(enemy_ids, spots)]
    g = state.new_group()
    for e in new:
        e.group = g
        e.last_seen_player = me
    state.enemies += new
    state.update_fov()
    return new
