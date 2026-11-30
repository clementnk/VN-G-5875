"""Bị hạ gục khi không chơi Hardcore.

Lúc tạo thế giới, người chơi chọn có chơi Hardcore không (`GameState.hardcore`):
- Hardcore: chết là hết, file lưu bị xóa (như roguelike cổ điển).
- Không Hardcore: máu về 0 thì nhân vật bị hạ gục; người chơi chọn chấp nhận cái chết
  (giao diện), hoặc gượng dậy (`revive`): tỉnh lại sau một quãng thời gian ngẫu
  nhiên, bị mất một món đồ ngẫu nhiên hoặc bị suy nhược trong một số lượt đếm ngược.
  Kẻ địch quanh đó tưởng bạn đã chết nên bỏ đi.

Luật ở rules.json mục `revive`.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from game.items import Status, add_status, tick_statuses, take as take_supply
from game.world_map import distance


@dataclass
class ReviveReport:
    hours: int
    lost: str = ""                 # tên món bị mất; rỗng nếu bị suy nhược thay vì mất đồ
    debuff_turns: int = 0
    lines: list[str] = field(default_factory=list)


def is_downed(state) -> bool:
    """Nhân vật vừa gục (máu về 0), không phải thoát game hay thắng, và không phải chết ngay
    vì vết thương chí mạng (vỡ sọ, đứt đầu...): những cái chết đó không gượng dậy được."""
    c = state.player.character
    return (not state.player.active and not state.quit and not state.won
            and not getattr(c, "killed_outright", False))


def _lootable(state) -> list[tuple[str, object]]:
    """Những thứ có thể bị lấy mất: đồ trong túi (không phải đồ đang dùng), vật phẩm, quan tiền."""
    out: list[tuple[str, object]] = [("gear", i) for i in range(len(state.inventory))]
    out += [("item", iid) for iid, n in sorted(state.supplies.items()) if n > 0]
    if state.scrap > 0:
        out.append(("scrap", None))
    return out


def _take(state, what: str, key) -> str:
    if what == "gear":
        g = state.inventory.pop(key)
        return g.name
    if what == "item":
        take_supply(state.supplies, key)
        return state.item_def(key)["name"]
    lost = max(1, state.scrap // 2)
    state.scrap -= lost
    return f"{lost} quan tiền"


def revive(state, rng: random.Random | None = None) -> ReviveReport:
    """Gượng dậy sau khi bị hạ gục. Trả về báo cáo để hiện cho người chơi."""
    cfg = state.data.rules["revive"]
    rng = rng or random.Random(f"{state.world.seed if state.world else 0}:{state.turn}:revive:{state.revives}")
    c = state.player.character
    hours = rng.randint(*cfg["hours"])
    report = ReviveReport(hours)

    # thời gian trôi qua khi còn bất tỉnh
    turns = hours * 60 // state.data.rules["world"]["minutes_per_turn"]
    for _ in range(turns):
        tick_statuses(c)
        if state.climate:
            state.climate_turn()
        state.turn += 1
    c.dead = False
    c.dying = False
    from game import wounds
    wounds.stabilize_all(state.data, c)       # máu đã tự đông, nhưng vết thương vẫn phải chữa
    c.health = max(1, round(c.health_max * cfg["health_frac"]))
    c.resolve = max(1, round(c.resolve_max * cfg["resolve_frac"]))
    state.death_cause = ""
    state.revives += 1

    # kẻ địch tưởng bạn đã chết: quên bạn, kẻ ở gần bỏ về chỗ cũ
    me = state.player.pos
    taken = {a.pos for a in state.actors if a.active}
    for e in state.enemies:
        if not e.active or not state.hostile(e):
            continue
        e.last_seen_player = None
        if distance(e.pos, me) <= cfg["enemy_leave_radius"] and e.home not in taken \
                and distance(e.home, me) > distance(e.pos, me):
            taken.discard(e.pos)
            e.x, e.y = e.home
            taken.add(e.home)
    state.target = None

    # cái giá phải trả: mất một món đồ, hoặc suy nhược một thời gian
    loot = _lootable(state)
    if loot and rng.random() < cfg["item_loss_chance"]:
        what, key = rng.choice(loot)
        report.lost = _take(state, what, key)
        report.lines.append(f"Ai đó đã lục người bạn lúc bạn bất tỉnh: mất {report.lost}.")
    else:
        report.debuff_turns = rng.randint(*cfg["debuff_turns"])
        add_status(c.statuses, Status("revive_weak", cfg["debuff_name"], dict(cfg["debuff"]),
                                      report.debuff_turns, harmful=True))
        report.lines.append(f"Bạn bị {cfg['debuff_name'].lower()} trong {report.debuff_turns} lượt "
                            f"({debuff_text(state, cfg['debuff'])}).")
    clock = state.climate.clock if state.climate else ""
    report.lines.insert(0, f"Bạn bất tỉnh {hours} giờ rồi gượng dậy" + (f" lúc {clock}." if clock else "."))
    report.lines.append(f"Máu {c.health}/{c.health_max}, Resolve {c.resolve}/{c.resolve_max}.")
    for line in report.lines:
        state.log(line)
    state.update_fov()
    return report


def debuff_text(state, mods: dict[str, int]) -> str:
    from game.progression import ATTR_SHORT
    return ", ".join(f"{ATTR_SHORT.get(k.split(':', 1)[-1], k)} {v:+d}" for k, v in mods.items())
