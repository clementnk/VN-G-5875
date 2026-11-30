"""Cốt truyện rẽ hướng khi phe trong cốt truyện sụp đổ (politics.py gọi `faction_fell`).

Phe nào cũng có thể bị xóa sổ, kể cả hai phe của cốt truyện chính. Khi đó cốt truyện
không chết mà đổi đường, luôn còn lối đi tiếp:

- Đang tìm manh mối / đang giành cổ vật:
  - phe giữ cổ vật sụp đổ: phe thắng cướp luôn cổ vật (đem về vùng gốc của họ), hoặc nếu
    phe tự tan rã thì cổ vật thất lạc trong đổ nát ở một vùng ngẫu nhiên;
  - phe đối địch sụp đổ: phe ghét phe giữ cổ vật nhất lên làm đối thủ mới.
- Đang cầm cổ vật, chưa quyết: phe sụp đổ được thay bằng phe khác trong các lựa chọn.
- Trận cuối:
  - đứng về một phe: kẻ thù sụp đổ thì bạn thắng luôn; phe bạn bảo vệ sụp đổ thì cổ vật
    lại về tay bạn và bạn phải quyết lần nữa;
  - giữ cổ vật cho mình: phe phải hạ sụp đổ thì bạn thắng luôn;
  - phá hủy cổ vật: cả hai phe đều sụp thì không còn ai truy sát bạn nữa.
Không còn phe nào phù hợp thì một phe mới nổi lên làm đối thủ (politics.found_faction).
"""

from __future__ import annotations

import random

from game import politics
from game.climate import today
from game.history import _pair


def _say(state, text: str) -> None:
    politics.chronicle(state, "story_turn", text, big=True, prefix="Cốt truyện đổi hướng: ")


def _rng(state, tag: str) -> random.Random:
    return random.Random(f"{state.world.seed}:story_turn:{tag}:{today(state)}:{len(state.world.history.events)}")


def _strongest(h, exclude: set[str]):
    alive = sorted((f for f in h.alive() if f.id not in exclude), key=lambda f: (-f.strength, f.id))
    return alive[0] if alive else None


def _worst_rival(h, of: str):
    alive = sorted((f for f in h.alive() if f.id != of), key=lambda f: (h.relation(of, f.id), f.id))
    return alive[0] if alive else None


def ensure_sides(state) -> None:
    """Hai phe của cốt truyện luôn còn sống và khác nhau (thiếu thì có phe mới nổi lên)."""
    h = state.world.history
    s = h.story
    if not h.factions[s.ally].alive:
        f = _strongest(h, {s.enemy}) or politics.found_faction(state, _rng(state, "ally"))
        s.ally = f.id
    if s.holder and s.holder != s.ally:
        s.holder = s.ally if h.factions[s.ally].alive else ""
    if not h.factions[s.enemy].alive or s.enemy == s.ally:
        f = _worst_rival(h, s.ally)
        if f is None:
            f = politics.found_faction(state, _rng(state, "enemy"))
            h.relations[_pair(f.id, s.ally)] = -60
        s.enemy = f.id


def _name(state, fid: str) -> str:
    return state.world.history.factions[fid].name


def faction_fell(state, f, by) -> None:
    """Phe `f` vừa sụp đổ (bởi `by`, có thể None)."""
    if not state.world:
        return
    h = state.world.history
    s = h.story
    if s.step == "ended" or f.id not in (s.ally, s.enemy):
        return
    relic = s.relic
    if s.step in ("clue", "relic"):
        if f.id == s.ally and s.holder == f.id:
            if by is not None and by.alive:
                s.holder = s.ally = by.id
                s.relic_region = by.home
                if s.enemy == by.id:
                    s.enemy = f.id                 # tạm, ensure_sides chọn đối thủ mới
                text = f"{by.name} cướp được {relic} từ tay {f.name} và đem về {state.data.regions[by.home]['name']}."
            else:
                s.holder = ""
                s.relic_region = _rng(state, "lost").choice(sorted(state.data.regions))
                text = f"{f.name} tan rã, {relic} thất lạc đâu đó ở {state.data.regions[s.relic_region]['name']}."
        elif f.id == s.ally:
            text = f"{f.name} sụp đổ. Cuộc tranh giành {relic} giờ có kẻ khác dẫn đầu."
        else:
            text = f"{f.name} sụp đổ. Một đối thủ mới nhòm ngó {relic}."
        ensure_sides(state)
        text += f" Giờ là {_name(state, s.ally)} đối đầu {_name(state, s.enemy)}."
        _say(state, text)
        if s.step == "relic":
            _move_relic_quest(state)
        return
    if s.step == "choice":
        ensure_sides(state)
        _say(state, f"{f.name} sụp đổ. Bạn vẫn giữ {relic}; giờ lựa chọn là giữa {_name(state, s.ally)} "
                    f"và {_name(state, s.enemy)}.")
        return
    # trận cuối
    q = state.quest_by_id("story_final")
    kind = "side" if s.choice.startswith("side") else s.choice
    if q is None or q.status != "active":
        return
    if kind in ("side", "keep") and f.id == s.enemy:
        _say(state, f"{f.name} sụp đổ trước cả khi trận cuối kết thúc.")
        state.complete_quest(q)
    elif kind == "side" and f.id == s.ally:
        q.status = "failed"
        state.log(f"THẤT BẠI: {q.title}. {f.name} đã sụp đổ.")
        s.step, s.choice = "choice", ""
        ensure_sides(state)
        _say(state, f"{f.name}, phe bạn bảo vệ, đã sụp đổ. {relic} lại về tay bạn; bạn phải quyết lần nữa "
                    f"(mở Đài): {_name(state, s.ally)} hay {_name(state, s.enemy)}.")
    elif kind == "destroy" and not (h.factions[s.ally].alive or h.factions[s.enemy].alive):
        _say(state, "Cả hai phe truy sát bạn đều đã sụp đổ.")
        state.complete_quest(q)


def _move_relic_quest(state) -> None:
    """Cổ vật đổi chỗ / đổi chủ: nhiệm vụ giành cổ vật đổi theo (đồ cũ biến mất, đặt lại ở vùng mới)."""
    q = state.quest_by_id("story_relic")
    if q is None or q.status != "active":
        return
    h = state.world.history
    s = h.story
    sd = state.data.history["story"]
    region = state.data.regions[s.relic_region]
    if q.anchor is not None:
        for piles in [state.piles] + [z.piles for z in state.zones.values()]:
            for pile in piles.values():
                for key in [k for k in pile.items if getattr(k, "id", "") == q.item_id]:
                    del pile.items[key]
    q.region, q.anchor = s.relic_region, None
    q.enemy_faction = s.holder
    if s.holder:
        q.text = sd["relic_text_held"].format(relic=s.relic, holder=_name(state, s.holder), region=region["name"])
        q.guards = state._faction_members(s.holder, 3, _rng(state, "guards"))
    else:
        q.text = sd["relic_text_lost"].format(relic=s.relic, region=region["name"])
        q.guards = [m["enemy"] for e in state.data.encounters[region["encounters"]]["entries"] for m in e["group"]][:2]
    state.log(f"Cốt truyện: {q.title}. {q.text}")
    state._quest_setup(q)
