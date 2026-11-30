"""NPC lục đồ trên xác người chết (living.json mục `scavenge`).

Người đang rảnh (không đánh nhau, không phải trú mưa) thuộc các nhóm hay nhặt nhạnh (`who`:
nhặt rác, cướp, lữ khách, tị nạn, đột kích, tuần tra, truy sát) và người vô chủ thấy một cái
xác còn đồ trong `radius` ô thì đi tới lục: vũ khí / giáp tốt hơn của mình thì thay (đồ cũ bỏ
lại tại chỗ), còn lại (đạn, thuốc, quan tiền) cho vào túi riêng (`Actor.bag`). Người đó chết
thì túi rơi ra cùng xác. Người trong xóm, lính chốt, người của nhiệm vụ không lục xác.
Bạn chậm chân thì có khi xác chỉ còn trơ trọi.
"""

from __future__ import annotations

from game import alife
from game.gear import Armor, Weapon
from game.loot import Pile
from game.world_map import distance, has_los, next_step


def cfg(state) -> dict:
    return state.data.living["scavenge"]


def scavenger(state, e) -> bool:
    if "human" not in e.tags or "feral" in e.tags or e.camp or e.quest or e.exile or e.famous or e.base:
        return False
    if e.companion or e in state.allies or not e.active or e.dying:
        return False
    if e.squad:
        sq = alife.squad_by_id(state, e.squad)
        return sq is not None and sq.kind in cfg(state)["who"]
    return cfg(state)["unaffiliated"]


def corpses(state) -> list:
    """Xác còn đồ trên bản đồ."""
    return [c for c in state.enemies if not c.active and not c.dying and c.character.dead
            and c.pos in state.piles and not state.piles[c.pos].empty]


def scavenge(state, e) -> bool:
    """Lượt rảnh của `e`: thấy xác còn đồ gần đó thì tới lục. True nếu lượt này đã dùng."""
    if not state.world or not state.piles or not scavenger(state, e):
        return False
    radius = cfg(state)["radius"]
    near = sorted((c for c in corpses(state) if distance(c.pos, e.pos) <= radius
                   and has_los(state.map, e.pos, c.pos)), key=lambda c: (distance(c.pos, e.pos), c.pos))
    if not near:
        return False
    c = near[0]
    if e.pos == c.pos or distance(e.pos, c.pos) == 0:
        strip(state, e, c)
        return True
    if e in state.immobilized:
        return True
    blocked = {a.pos for a in state.actors if a.active and a is not e}
    step = next_step(state.map, e.pos, c.pos, blocked)
    if step is not None and state.map.walkable(*step) and state.active_actor_at(*step) is None:
        e.x, e.y = step
    return True


def _better_weapon(new, old) -> bool:
    if not isinstance(new, Weapon) or new.broken:
        return False
    return old is None or old.id == "fists" or old.broken or new.damage > old.damage


def _better_armor(new, old) -> bool:
    if not isinstance(new, Armor) or new.broken or getattr(new, "slot", "body") != "body":
        return False
    return old is None or old.broken or new.armor_value > old.armor_value


def strip(state, e, corpse) -> list[str]:
    """`e` lục xác `corpse`: lấy hết đồ dùng được. Trả về tên những thứ đã lấy."""
    from game import forensics
    forensics.looted(state, e, corpse)                   # dấu vết: ai đã lục xác
    corpse.looted_by = e.name
    pile = state.piles[corpse.pos]
    bag = e.__dict__.setdefault("bag", Pile())
    c = e.character
    took = []
    for g in list(pile.gear):
        if _better_weapon(g, c.weapon):
            pile.gear.remove(g)
            if c.weapon is not None and c.weapon.id != "fists":
                pile.gear.append(c.weapon)
            c.weapon = g
            took.append(g.name)
        elif _better_armor(g, c.armor):
            pile.gear.remove(g)
            if c.armor is not None:
                pile.gear.append(c.armor)
            c.armor = g
            took.append(g.name)
    for supply, n in list(pile.items.items()):
        if n <= 0:
            continue
        w = c.weapon
        if w is not None and supply.id == w.ammo:
            e.ammo += n                                  # đạn đúng loại: nạp luôn
        else:
            bag.items[supply] += n
        took.append(supply.name)
        del pile.items[supply]
    if pile.scrap:
        bag.scrap += pile.scrap
        took.append(f"{pile.scrap} quan tiền")
        pile.scrap = 0
    if pile.empty:
        del state.piles[corpse.pos]
    if took and e.pos in state.visible:
        what = ", ".join(took[:3]) + (" và vài thứ khác" if len(took) > 3 else "")
        state.log(cfg(state)["seen"].format(name=e.name, dead=corpse.name, what=what))
    return took


def drop_bag(e, pile: Pile) -> None:
    """Người lục xác chết: túi đồ đã lục rơi ra cùng xác."""
    bag = e.__dict__.pop("bag", None)
    if bag is not None:
        pile.merge(bag)
