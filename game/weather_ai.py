"""NPC và thời tiết xấu (weather.json `shelter`, `gear`, `hazard`).

- `shelter` 1 (mưa rào): NPC đang rảnh đi tìm chỗ có mái (ô `roof`: trong nhà, quán rượu)
  mà trú, trừ khi có áo mưa hay giáp kín (`gear`). Thú vật không ngại mưa thường.
- `shelter` 2 (giông bão, mưa chướng khí): nguy hiểm tính mạng, ai không có đồ bảo hộ đều tìm
  chỗ trú, kể cả thú.
- Ai có việc gấp thì vẫn đi (`urgent`): đang săn bạn, toán truy sát / đột kích, người của
  nhiệm vụ, đồng đội và người được hộ tống (đi theo bạn), lính gác đang trực (trừ khi trời
  nguy hiểm mà không có đồ bảo hộ).
- Đã trú thì ở yên dưới mái tới khi trời tạnh. Không có chỗ trú nào gần thì nép tại chỗ.
- `hazard`: mỗi lượt, ai ở ngoài trời, không có đồ bảo hộ, không miễn nhiễm (`immune`: máy
  móc; mưa xạ: kẻ nhiễm lam chướng) đều có thể bị thương (`chance`, `damage`). Người gục thì hấp hối
  như mọi vết thương khác, không ai cứu thì chết; NPC khác có thể tới lục đồ (npc_loot.py).
  Người chơi cũng chịu giông bão (mưa xạ thì đã có lam chướng, `npc_only`), có lời cảnh báo
  khi thời tiết chuyển nguy hiểm.
Ngoài màn hình xem alife.py (nhóm dừng lại trú, đi giữa bão thì có thể mất người).
"""

from __future__ import annotations

import random

from game import alife


def weather(state) -> dict | None:
    return state.climate.weather if getattr(state, "climate", None) else None


def level(state) -> int:
    w = weather(state)
    return w.get("shelter", 0) if w else 0


def hazard(state) -> dict | None:
    w = weather(state)
    return w.get("hazard") if w else None


def outdoors(state, pos) -> bool:
    return not state.map.tile(*pos).roof


def _armor_ok(state, armor_id: str | None) -> bool:
    w = weather(state)
    return bool(w and armor_id and armor_id in w.get("gear", []))


def immune(state, tags) -> bool:
    hz = hazard(state)
    return bool(hz and set(tags) & set(hz.get("immune", [])))


def protected(state, a) -> bool:
    """Có đồ bảo hộ cho thời tiết này (áo mưa, giáp kín) hoặc miễn nhiễm."""
    armor = a.character.armor
    return (armor is not None and _armor_ok(state, armor.id)) or immune(state, a.tags)


def kind_protected(state, kind: str) -> bool:
    """Ngoài màn hình: người loại `kind` (enemies.json) mặc sẵn đồ bảo hộ / miễn nhiễm không."""
    e = state.data.enemies[kind]
    return _armor_ok(state, e.get("armor")) or immune(state, e["tags"])


def urgent(state, e) -> bool:
    """Có việc gấp, phải đi dù trời xấu."""
    if e.is_player or e in state.allies or e.quest:
        return True
    if e.last_seen_player is not None and state.hostile(e):
        return True
    if e.squad:
        sq = alife.squad_by_id(state, e.squad)
        if sq is not None and sq.kind in alife.cfg(state)["urgent"]:
            return True
    on_duty = getattr(e, "role", "") == "guard" or e.base_role in ("guard", "sniper", "dog")
    return on_duty and (level(state) < 2 or protected(state, e))


def needs_shelter(state, e) -> bool:
    lv = level(state)
    if not lv or not outdoors(state, e.pos) or urgent(state, e) or protected(state, e):
        return False
    return lv >= 2 or "human" in e.tags


def _roofs(state) -> list:
    return [p for p in state.zone_cells if state.map.tile(*p).roof and state.map.walkable(*p)]


def seek(state, e) -> bool:
    """Lượt rảnh của NPC: đang trú thì ở yên; cần trú thì đi về chỗ có mái gần nhất. True nếu
    lượt này đã dành cho việc trú mưa."""
    if not level(state) or not state.zone_cells:
        return False
    if not outdoors(state, e.pos):
        return not urgent(state, e) and not protected(state, e)     # đang trú: chờ tạnh
    if not needs_shelter(state, e):
        return False
    flow = alife.flow_field(state, "roof", lambda: _roofs(state))
    here = flow.get(e.pos)
    if here is None or here > 30:
        return True                                                 # không có chỗ trú gần: nép tại chỗ
    return alife.step_down(state, e, flow)


def hazard_turn(state) -> None:
    """Mỗi lượt: ai ở ngoài trời giữa thời tiết nguy hiểm mà không có đồ bảo hộ thì có thể bị thương."""
    hz = hazard(state)
    if not hz or not state.world:
        return
    for a in [*state.allies, *state.enemies]:
        if not a.active or not outdoors(state, a.pos) or protected(state, a):
            continue
        rng = random.Random(f"{state.world.seed}:{state.turn}:{a.x},{a.y}:hazard")
        if rng.random() >= hz["chance"]:
            continue
        if a.pos in state.visible:
            state.log(rng.choice(hz["text"]).format(name=a.name))
        state.hurt_npc(a, rng.randint(*hz["damage"]), hz["cause"], rng)
    p = state.player
    if hz.get("npc_only") or not p.active or not outdoors(state, p.pos) or protected(state, p):
        return
    rng = random.Random(f"{state.world.seed}:{state.turn}:player:hazard")
    if rng.random() < hz["chance"]:
        p.character.take_damage(rng.randint(*hz["damage"]), rng, injury_table=False)
        state.log(hz.get("player", hz["text"][0].format(name="bạn")))
        if not p.active and not state.death_cause:
            state.death_cause = hz["cause"]


def weather_changed(state) -> None:
    """Thời tiết vừa đổi sang loại nguy hiểm: cảnh báo người chơi."""
    hz = hazard(state)
    if hz and hz.get("warn"):
        state.log(hz["warn"])
