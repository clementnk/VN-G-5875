"""Phân rã và đập bể (data/workshop.json).

Mọi thứ đều phân rã được: đồ vật trong môi trường (xe bò, chum vại, kiện hàng, tủ, cửa, vách tre,
vách gỗ, cây, bụi tre, gạch đá vụn, xác xe hơi) và đồ trong túi (vũ khí, giáp, vật phẩm).

- Tháo (salvage): cần dụng cụ làm được các việc trong `needs` (vặn, cạy, cắt, cưa, chặt, đập).
  Dụng cụ là vật phẩm loại `tool` trong túi (`uses`), hoặc vũ khí đang cầm / trong túi
  (`weapon_tools`: dao để cắt, rựa để chặt, tuýp thép để cạy...). Tung Kỹ thuật: thành công thì
  được thêm `bonus_on_success` món; hỏng thì mỗi món chỉ giữ được với tỉ lệ `fail_keep`.
- Đập bể (smash): không cần dụng cụ (vật to như xe bò, vách tre, cây khô thì cần thứ gì đó để
  đập: `smash`), nhanh hơn, ồn (kẻ địch nghe thấy), nhưng mỗi món chỉ thu hồi với tỉ lệ
  `keep_chance` (+`tool_bonus` nếu có đồ để đập). Đồ vật bị phá thì ô thành `into`.
- Mất nhiều lượt (`turns`); kẻ địch xuất hiện hay bị đánh thì bỏ dở, không mất gì.
"""

from __future__ import annotations

from game.items import take as take_supply

import random
from collections import Counter

from game.world_map import Point, distance


def cfg(state) -> dict:
    return state.data.workshop


def cap_name(state, cap: str) -> str:
    return cfg(state)["capabilities"].get(cap, cap)


# --- dụng cụ ---------------------------------------------------------------------------------

def capabilities(state) -> dict[str, str]:
    """Việc người chơi làm được lúc này -> tên món dụng cụ (để báo 'dùng ... để ...')."""
    w = cfg(state)
    out: dict[str, str] = {}
    held = state.player.character.weapon
    for g in [held, *state.inventory]:
        if g is None:
            continue
        for cap in w["weapon_tools"].get(getattr(g, "id", ""), []):
            out.setdefault(cap, g.name)
    for iid, n in state.supplies.items():
        if n > 0:
            for cap in state.item_def(iid).get("uses", []):
                out.setdefault(cap, state.item_def(iid)["name"])
    return out


def way(state, needs: list[list[str]]) -> list[str] | None:
    """Cách làm đầu tiên đủ dụng cụ (danh sách việc), None nếu không cách nào làm được."""
    caps = capabilities(state)
    for group in needs:
        if all(c in caps for c in group):
            return group
    return None


def needs_text(state, needs: list[list[str]]) -> str:
    """'cần đồ để vặn và cạy' hoặc 'cần đồ để chặt, hoặc cưa'."""
    opts = [" và ".join(cap_name(state, c) for c in g) for g in needs if g]
    return ("cần đồ để " + ", hoặc ".join(opts)) if opts else "làm tay không"


# --- công thức ------------------------------------------------------------------------------

def object_recipe(state, pos: Point) -> dict | None:
    if not state.map.in_bounds(*pos):
        return None
    return cfg(state)["objects"].get(state.map.tile(*pos).id)


def gear_recipe(state, g) -> dict | None:
    w = cfg(state)["gear"]
    if g.id in w["by_id"]:
        return w["by_id"][g.id]
    from game.gear import Weapon
    if isinstance(g, Weapon):
        cat = "melee" if g.category in ("thrown",) else g.category
        return w["weapon"].get(cat)
    return w["armor"]


def item_recipe(state, iid: str) -> dict | None:
    w = cfg(state)["items"]
    if iid in w["by_id"]:
        return w["by_id"][iid]
    return w["kind"].get(state.item_def(iid).get("kind", ""))


def can_smash_object(state, pos: Point) -> tuple[bool, str]:
    r = object_recipe(state, pos)
    if r is None or "smash" not in r:
        return False, "không đập bể được"
    need = r["smash"]
    if need and not way(state, [need]):
        return False, needs_text(state, [need])
    return True, ""


# --- làm việc nhiều lượt ----------------------------------------------------------------------

def _work(state, turns: int, what: str) -> bool:
    """Làm `turns` lượt (lượt cuối do command() tính). Bỏ dở nếu có kẻ địch mới hay bị đánh."""
    seen = {id(e) for e in state.visible_enemies()}
    hp = state.player.character.health
    for _ in range(max(0, turns - 1)):
        state.end_turn()
        if state.game_over:
            return False
        if {id(e) for e in state.visible_enemies()} - seen:
            state.log(f"Kẻ địch xuất hiện! Bạn bỏ dở việc {what}.")
            return False
        if state.player.character.health < hp:
            state.log(f"Bị tấn công! Bạn bỏ dở việc {what}.")
            return False
    return True


def _roll_yield(state, recipe: dict, smash: bool, rng: random.Random) -> Counter:
    w = cfg(state)
    got = Counter()
    for iid, (lo, hi) in recipe["yield"].items():
        got[iid] = rng.randint(lo, hi)
    if smash:
        keep = w["smash"]["keep_chance"] + (w["smash"]["tool_bonus"] if "dap" in capabilities(state) else 0)
        got = Counter({i: sum(rng.random() < keep for _ in range(n)) for i, n in got.items()})
    else:
        from game.dice import roll
        c = state.player.character
        skill = w["salvage"]["skill"]
        if roll(c.pool(skill, modifier=state.help_dice(skill)), state.rng).success:
            pool = [i for i, (lo, hi) in recipe["yield"].items() if hi > 0]
            if pool:
                got[rng.choice(pool)] += w["salvage"]["bonus_on_success"]
        else:
            got = Counter({i: sum(rng.random() < w["salvage"]["fail_keep"] for _ in range(n)) for i, n in got.items()})
    return +got


def _gain(state, got: Counter) -> str:
    for iid, n in got.items():
        state.supplies[iid] += n
    return ", ".join(f"{state.item_def(i)['name']} x{n}" if n > 1 else state.item_def(i)["name"]
                     for i, n in sorted(got.items())) or "chẳng thu được gì"


# --- đồ vật trong môi trường -------------------------------------------------------------------

def object_check(state, pos: Point, smash: bool) -> str | None:
    """Lý do không phân rã/đập được đồ vật ở `pos` (None = được)."""
    if distance(state.player.pos, pos) > 1:
        return "Phải đứng cạnh mới làm được."
    r = object_recipe(state, pos)
    if r is None:
        return "Thứ này không phân rã được."
    if state.active_actor_at(*pos) is not None:
        return "Có người đang đứng đó."
    box = state.containers.get(pos)
    if box is not None and not box.found:              # ngách giấu đồ chưa ai thấy: lộ ra khi tháo
        box.found = True
        return f"Bạn phát hiện có chỗ giấu đồ trong {r['name']}! Lục trước đã."
    if box is not None and (not state.search_done(pos) or not box.pile.empty):
        return f"Lục hết đồ trong {r['name']} trước đã."
    if smash:
        ok, why = can_smash_object(state, pos)
        return None if ok else f"Không đập được {r['name']}: {why}."
    if way(state, r["needs"]) is None:
        return f"Muốn tháo {r['name']}, {needs_text(state, r['needs'])}."
    return None


def salvage_object(state, pos: Point, smash: bool = False) -> bool:
    """Tháo (hoặc đập bể) đồ vật cạnh bên. Tốn nhiều lượt; xong thì ô thành `into`."""
    why = object_check(state, pos, smash)
    if why:
        state.log(why)
        return False
    r = object_recipe(state, pos)
    w = cfg(state)
    turns = max(1, round(r["turns"] * (w["smash"]["turns_mult"] if smash else 1)))
    group = way(state, [r["smash"]] if smash and r.get("smash") else r["needs"]) or []
    tools = sorted({capabilities(state)[c] for c in group})
    verb = "đập bể" if smash else "tháo"
    state.log(f"Bạn bắt đầu {verb} {r['name']}" + (f" bằng {', '.join(tools)}" if tools else "") + f" ({turns} lượt).")
    if not _work(state, turns, f"{verb} {r['name']}"):
        return True
    rng = random.Random(f"{state.world.seed if state.world else 0}:{state.turn}:{pos}:salvage")
    got = _roll_yield(state, r, smash, rng)
    from game.world_map import Tile
    state.map.set_tile(*pos, Tile.from_data(state.data.tiles[r["into"]]))
    state.containers.pop(pos, None)
    if smash:
        state.alert_enemies(pos, w["smash"]["noise"])
        state.make_noise(pos, w["smash"]["noise"])
    state.log(f"Bạn {verb} xong {r['name']}: {_gain(state, got)}.")
    from game import rumors
    rumors.deed(state, "vandal" if smash else "salvage", pos=pos, what=r["name"])
    state.update_fov()
    return True


# --- đồ trong túi -------------------------------------------------------------------------------

def bag_entries(state) -> list[tuple[str, object, dict]]:
    """Đồ trong túi phân rã được: ('held', vũ khí đang cầm) / ('gear', chỉ số) / ('item', id), kèm công thức."""
    out = []
    held = state.player.character.weapon
    if held is not None and held.id != "fists":
        r = gear_recipe(state, held)
        if r:
            out.append(("held", held, r))
    for i, g in enumerate(state.inventory):
        r = gear_recipe(state, g)
        if r:
            out.append(("gear", i, r))
    for iid, n in sorted(state.supplies.items(), key=lambda kv: state.item_def(kv[0])["name"]):
        if n <= 0 or iid not in state.data.items:
            continue
        r = item_recipe(state, iid)
        if r:
            out.append(("item", iid, r))
    return out


def entry_name(state, kind: str, ref) -> str:
    if kind == "held":
        return f"{ref.name} (đang cầm)"
    if kind == "gear":
        return state.inventory[ref].name
    return state.item_def(ref)["name"]


def salvage_bag(state, kind: str, ref, smash: bool = False) -> bool:
    """Phân rã (hoặc đập bể) một món trong túi / đang cầm."""
    entries = {(k, r if k != "held" else "held"): rec for k, r, rec in bag_entries(state)}
    key = (kind, ref if kind != "held" else "held")
    if key not in entries:
        state.log("Không có món đó để phân rã.")
        return False
    r = entries[key]
    if kind == "held":
        ref = state.player.character.weapon
    name = entry_name(state, kind, ref)
    if not smash and way(state, r["needs"]) is None:
        state.log(f"Muốn tháo {name}, {needs_text(state, r['needs'])}.")
        return False
    w = cfg(state)
    turns = max(1, round(r["turns"] * (w["smash"]["turns_mult"] if smash else 1)))
    verb = "đập bể" if smash else "tháo"
    if not _work(state, turns, f"{verb} {name}"):
        return True
    if kind == "held":
        state.player.character.weapon = None
    elif kind == "gear":
        state.inventory.pop(ref)
    else:
        take_supply(state.supplies, ref)
    rng = random.Random(f"{state.world.seed if state.world else 0}:{state.turn}:{name}:salvage")
    got = _roll_yield(state, r, smash, rng)
    if smash:
        state.make_noise(state.player.pos, w["smash"]["noise"])
    state.log(f"Bạn {verb} {name}: {_gain(state, got)}.")
    return True
