"""Quán rượu và bảng nhiệm vụ (living.json mục `tavern`).

Phần lớn các xóm (camps.py) có một quán rượu với nhân viên đứng quầy. Nói chuyện với nhân
viên quán thì mở bảng nhiệm vụ (`pending_board`). Mỗi ngày nhân viên dán `offers` tin mới,
lấy từ nhu cầu thật của thế giới quanh quán (trong `reach` vùng), theo thứ tự ưu tiên:

- tìm người mất tích: người của một nhóm A-life bị đánh tan rồi mất tích (`alife.Missing`).
  Tới vùng đó, tìm họ (đang bị thương, trốn một chỗ), nói chuyện để đưa họ về: họ trở về
  với nhóm cũ. Quá `missing_days` ngày không ai tới thì họ chết.
- tìm đồ mất: hàng của đoàn buôn bị cướp (`alife.Lost`), kẻ cướp còn canh quanh đó. Lấy lại
  thì phe chủ hàng quý bạn hơn.
- săn: một bầy thú / băng cướp có thật đang quấy phá gần đó. Chúng đi lại ngoài màn hình,
  nhiệm vụ chỉ đường tới chỗ chúng đang ở; hạ hết thì xong.
- truy nã: chỉ huy có hạng (ranking.py) của một nhóm thù địch; hạ được người đó thì xong.
- giao hàng: xóm đang thiếu một món (thuốc, gạo, xăng...), mang đủ số về đưa nhân viên quán.
- thiếu tin thật thì lấy việc chung của vùng (quests.generate_quest).

Nhiệm vụ của quán tính chung vào giới hạn nhiệm vụ đang làm, bỏ được qua Đài như mọi
nhiệm vụ khác.

Khách trong quán: trừ nhân viên, khách là người của các nhóm A-life đang nghỉ chân ở vùng này
(`choose_patrons`, trời mưa thì ghé nhiều hơn), mỗi nhóm một lý do thật lấy từ việc nó đang
làm (đi đâu, từ đâu tới, áp tải cho ai, trú mưa: `reason`). Nói chuyện thì họ kể lý do và
chuyện có thật của nhóm. Hai nhóm thù nhau ngồi chung quán thì không đánh ngay (trong quán có
luật ngầm), nhưng mỗi lượt có thể cự cãi thành ẩu đả (`brawl_turn`): thường là tay không,
đôi khi có kẻ rút vũ khí. Ẩu đả dừng khi có người gục hoặc sau `brawl_turns` lượt.
"""

from __future__ import annotations

from game.items import take as take_supply

import random

from game import alife, camps, ranking, regions, speech
from game.climate import today
from game.quests import Quest, generate_quest, make_quest
from game.speech import capfirst

TEMPLATES = ("rescue", "cargo", "hunt", "bounty", "deliver")


def cfg(state) -> dict:
    return state.data.living["tavern"]


def template_name(state, template: str) -> str:
    """Tên loại nhiệm vụ (khuôn của đài hoặc của quán)."""
    t = cfg(state)["templates"].get(template)
    if t:
        return t["name"]
    return next((t["name"] for t in state.data.quests["templates"] if t["id"] == template), template)


def is_staff(e) -> bool:
    return getattr(e, "role", "") == camps.TAVERN


def tavern_here(state) -> camps.Camp | None:
    camp = camps.here(state)
    return camp if camp is not None and camp.tavern else None


# --- phòng quán, khách --------------------------------------------------------------------------

def cells(state) -> list:
    """Các ô trong phòng quán ở vùng đang đứng (rỗng nếu vùng không có quán)."""
    camp = tavern_here(state)
    if camp is None or camp.tavern_pos is None:
        return []
    cache = alife._cache(state).setdefault("tavern", {})
    key = (state.region_id, camp.tavern_pos)
    if key not in cache:                                   # phòng quán không đổi: tính một lần
        room = cfg(state)["room"]
        x0, y0 = camp.tavern_pos
        cache[key] = sorted((x, y) for x in range(x0 - room, x0 + room + 1) for y in range(y0 - room, y0 + room + 1)
                            if (x, y) in state.zone_cells)
    return cache[key]


def inside(state, pos) -> bool:
    camp = tavern_here(state)
    if camp is None or camp.tavern_pos is None:
        return False
    from game.world_map import distance
    return distance(pos, camp.tavern_pos) <= cfg(state)["room"] and pos in state.zone_cells


def choose_patrons(state, sq, rng: random.Random) -> bool:
    """Nhóm đang nghỉ ở vùng có quán: có ghé quán không (trời xấu thì gần như chắc chắn)."""
    from game import weather_ai
    if not cells(state) or sq.kind == "beasts" or not cfg(state)["reasons"].get(sq.kind):
        return False
    chance = 1.0 if weather_ai.level(state) else cfg(state)["patron_chance"]
    sq.at_tavern = rng.random() < chance
    return sq.at_tavern


def patron_step(state, e) -> bool:
    """Khách quán: vào quán rồi ngồi đó (đôi khi đổi chỗ)."""
    room = cells(state)
    if not room:
        return False
    if e.pos not in set(room):
        return alife.step_down(state, e, alife.flow_field(state, "tavern", lambda: room))
    if state.world_rng.random() < 0.05:
        state.wander(e)
        if not inside(state, e.pos):
            e.x, e.y = min(room, key=lambda p: (abs(p[0] - e.x) + abs(p[1] - e.y), p))
    return True


def reason(state, sq) -> str:
    """Lý do thật vì sao nhóm này ghé quán."""
    from game import weather_ai
    c = cfg(state)
    regions = state.data.regions
    if weather_ai.level(state):
        return c["shelter_reason"].format(weather=weather_ai.weather(state)["name"].lower())
    return c["reasons"].get(sq.kind, "").format(
        faction=state.faction_name(sq.faction), dest=regions[sq.goal]["name"] if sq.goal in regions else "đâu đó",
        **{"from": regions[sq.came_from]["name"] if sq.came_from in regions else "xa lắm"})


def patron_talk(state, e) -> bool:
    """Nói chuyện với người của một nhóm A-life (trong quán hay ngoài đường): lý do, chuyện thật."""
    sq = alife.squad_by_id(state, e.squad)
    if sq is None:
        return False
    why = reason(state, sq)
    if not why:
        return False
    c = cfg(state)
    rng = random.Random(f"{state.world.seed}:{state.turn}:{e.name}:patron")
    speech.say(state, e, rng.choice(c["patron_lines"]), reason=why)
    gossip = [g for g in c["gossip"] if sq.kills or "{kills}" not in g]
    dest = state.data.regions[sq.goal]["name"] if sq.goal in state.data.regions else "đó"
    speech.say(state, e, rng.choice(gossip), kills=sq.kills, dest=dest)
    e.acquainted = True
    return True


def patrons(state) -> list:
    return [e for e in state.enemies if e.squad and e.active and not e.dying and inside(state, e.pos)]


def brawling(state) -> dict:
    return state.__dict__.setdefault("brawls", {})


def brawl_turn(state) -> None:
    """Hai nhóm thù nhau trong quán: có lúc cự cãi thành ẩu đả; ẩu đả thì có lúc dừng."""
    if not cells(state):
        return
    c = cfg(state)
    fights = brawling(state)
    calm = state.__dict__.setdefault("brawl_calm", {})        # nhóm vừa ẩu đả xong: hạ hoả một lúc
    for bid, b in list(fights.items()):
        people = [e for e in state.enemies if getattr(e, "brawl", "") == bid]
        down = any(not e.active for e in people)
        if down or state.turn - b["start"] >= c["brawl_turns"] or len({e.squad for e in people if e.active}) < 2:
            for e in people:
                e.brawl = ""
                calm[e.squad] = state.turn + 2 * c["brawl_turns"]
            del fights[bid]
            if any(e.pos in state.visible for e in people):
                state.log(c["brawl_end"])
    guests = patrons(state)
    groups: dict[str, list] = {}
    for e in guests:
        if not getattr(e, "brawl", "") and calm.get(e.squad, -1) < state.turn:
            groups.setdefault(e.squad, []).append(e)
    keys = sorted(groups)
    rng = random.Random(f"{state.world.seed}:{state.region_id}:{state.turn}:brawl")
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            sa = alife.side(state, groups[a][0])
            sb = alife.side(state, groups[b][0])
            if sa is None or sb is None or not alife.sides_hostile(state, sa, sb) or rng.random() >= c["brawl_chance"]:
                continue
            bid = f"b{state.turn}:{a}:{b}"
            blades = rng.random() < c["brawl_weapons"]
            fights[bid] = {"start": state.turn, "weapons": blades}
            for e in groups[a] + groups[b]:
                e.brawl = bid
            ea, eb = groups[a][0], groups[b][0]
            seen = ea.pos in state.visible or eb.pos in state.visible
            if seen:
                state.log(c["brawl_start"].format(a=ea.name, b=eb.name))
                if blades:
                    state.log(c["brawl_blades"].format(a=ea.name))
                staff = next((s for s in state.enemies if is_staff(s) and s.active), None)
                if staff is not None:
                    speech.say(state, staff, rng.choice(c["staff_brawl"]))
            state.make_noise(ea.pos, "melee")
            from game import crime
            crime.commit(state, "brawl", "gây ẩu đả trong quán", ea.pos, offender=ea, victim=eb)
            return                                         # mỗi lượt tối đa một vụ mới


def brawl_rule(state, a, b) -> bool | None:
    """Luật trong quán cho hai người thù nhau: cùng một vụ ẩu đả thì đánh (True); cả hai đang
    ngồi trong quán mà không ẩu đả thì không đánh (False); còn lại theo luật thường (None)."""
    ba, bb = getattr(a, "brawl", ""), getattr(b, "brawl", "")
    if ba and ba == bb:
        return True
    if inside(state, a.pos) and inside(state, b.pos):
        return False
    return None


def bare_hands(state, attacker, defender) -> bool:
    """Ẩu đả tay không (chưa ai rút vũ khí)."""
    bid = getattr(attacker, "brawl", "")
    return bool(bid) and bid == getattr(defender, "brawl", "") and not brawling(state).get(bid, {}).get("weapons")


# --- bảng nhiệm vụ -----------------------------------------------------------------------------

def board(state, region: str) -> list[Quest]:
    """Tin trên bảng của quán ở `region` hôm nay (sinh lại mỗi ngày)."""
    boards = state.__dict__.setdefault("boards", {})
    day = today(state)
    entry = boards.get(region)
    if entry is None or entry[0] != day:
        rng = random.Random(f"{state.world.seed}:tavern:{region}:{day}")
        entry = boards[region] = (day, generate(state, region, rng))
    return entry[1]


def _new_quest(state, template: str, region: str, rng: random.Random, giver: str, **names) -> Quest:
    t = cfg(state)["templates"][template]
    reg = state.data.regions[region]
    state.quest_counter += 1
    q = make_quest(state.data, f"q{state.quest_counter}", template, region, t, rng, giver=giver)
    names.setdefault("region", reg["name"])
    q.title = capfirst(t["title"].format(**names))
    q.text = t["text"].format(**names)
    return q


def _taken(state) -> tuple[set, set]:
    """Những gì đã có người nhận (khỏi đăng trùng): id nhóm / id tin."""
    active = state.active_quests()
    return {q.squad for q in active if q.squad}, {q.case_ref for q in active if q.case_ref}


def generate(state, region: str, rng: random.Random) -> list[Quest]:
    al = alife.get(state)
    c = cfg(state)
    camp = state.camps_map().get(region)
    giver = camp.tavern if camp else ""
    near = lambda r: regions.distance(state.data, r, region) <= c["reach"]
    squads, refs = _taken(state)
    found: list[Quest] = []
    for m in sorted(al.missing, key=lambda m: m.id):
        if near(m.region) and m.id not in refs:
            q = _new_quest(state, "rescue", m.region, rng, giver, person=m.member.name, squad=capfirst(m.squad_name),
                           day=m.day)
            q.person, q.enemy, q.case_ref, q.squad = m.member.name, m.member.kind, m.id, ""
            found.append(q)
    for lost in sorted(al.lost, key=lambda x: x.id):
        if near(lost.region) and lost.id not in refs:
            q = _new_quest(state, "cargo", lost.region, rng, giver, object=lost.what, squad=capfirst(lost.squad_name),
                           owner=state.faction_name(lost.owner))
            q.template, q.object_name, q.guards, q.case_ref = "fetch", lost.what, list(lost.guards), lost.id
            q.faction = lost.owner if lost.owner in state.world.history.factions and \
                state.world.history.factions[lost.owner].alive else ""
            found.append(q)
    for sq in sorted(al.squads, key=lambda s: s.id):
        if sq.id in squads or not sq.alive() or not near(sq.region):
            continue
        if sq.kind in ("beasts", "bandits"):
            q = _new_quest(state, "hunt", sq.region, rng, giver, squad=capfirst(alife.squad_name(state, sq)),
                           count=len(sq.alive()))
            q.squad, q.count = sq.id, len(sq.alive())
            found.append(q)
        elif sq.faction and state.faction_hostile(sq.faction) and len(sq.alive()) >= 2:
            rank = ranking.rank_of(state, f"squad:{sq.id}")
            if rank and rank <= c["bounty_rank"]:
                lead = sq.leader
                q = _new_quest(state, "bounty", sq.region, rng, giver, person=lead.name,
                               title=f"chỉ huy {alife.squad_name(state, sq)}", rank=ranking.fmt(rank))
                q.squad, q.person, q.count = sq.id, lead.name, 1
                q.reward_scrap += max(0, (c["bounty_rank"] - rank) // 200)
                found.append(q)
    rng.shuffle(found)
    offers = found[:c["offers"] - 1]
    if camp is not None:
        offers.append(_deliver(state, region, rng, giver))
    while len(offers) < c["offers"]:
        state.quest_counter += 1
        q = generate_quest(state.data, state.world, region, rng, f"q{state.quest_counter}")
        q.giver = giver
        offers.append(q)
    return offers


def _deliver(state, region: str, rng: random.Random, giver: str) -> Quest:
    from game import economy
    c = cfg(state)
    item = economy.scarcest(state, region, c["deliver_items"]) or rng.choice(c["deliver_items"])
    amount = rng.randint(*c["deliver_amount"])
    name = state.data.items[item]["name"]
    q = _new_quest(state, "deliver", region, rng, giver, item=name, amount=amount)
    q.item, q.count = item, amount
    q.reward_scrap += round(camps.base_price(state, item) * amount * c["deliver_markup"])
    return q


def accept(state, region: str, index: int) -> bool:
    offers = board(state, region)
    if not 0 <= index < len(offers):
        return False
    if state.quest_slots_full():
        return False
    state.give_quest(offers.pop(index))
    return True


# --- nói chuyện ------------------------------------------------------------------------------------

def staff_talk(state, e) -> bool:
    """Nhân viên quán: nhận hàng giao (nếu đủ), rồi mở bảng nhiệm vụ."""
    camp = camps.camp_of(state, e)
    if camp is None or not camp.tavern:
        return False
    for q in [q for q in state.active_quests() if q.template == "deliver" and q.region == camp.region]:
        if state.supplies.get(q.item, 0) >= q.count:
            take_supply(state.supplies, q.item, q.count)
            from game import economy
            m = economy.market(state, camp.region)
            if m is not None:
                m.stock[q.item] += q.count                 # hàng về tay xóm thật
            speech.say(state, e, cfg(state)["turn_in"])
            state.complete_quest(q)
    speech.say(state, e, speech.rng_line(state, e, cfg(state)["greet"]))
    state.pending_board = camp.region
    return True


def rescue_talk(state, e, q: Quest) -> bool:
    """Tìm thấy người mất tích: họ theo đường về với nhóm cũ."""
    al = alife.get(state)
    m = next((x for x in al.missing if x.id == q.case_ref), None)
    speech.say(state, e, "Trời ơi, cuối cùng cũng có người tới. Cảm ơn {cau}, {toi} về với anh em đây.")
    if m is not None:
        al.missing.remove(m)
        sq = alife.squad_by_id(state, m.squad)
        if sq is not None and sq.alive():
            sq.members.append(alife.Member(m.member.kind, m.member.name, m.member.sex))
    if e in state.enemies:
        state.enemies.remove(e)
    state.complete_quest(q)
    return True


def place_missing(state, q: Quest, pos) -> None:
    """Đặt người mất tích ở điểm nhiệm vụ: bị thương, trốn một chỗ, không đi đâu."""
    e = state._make_enemy(q.enemy, *pos)
    e.character.name, e.named = q.person, True
    e.quest, e.attitude, e.speed = q.id, "neutral", 0
    c = e.character
    c.health = max(1, c.health_max // 3)
    state.enemies.append(e)


def is_rescue(state, e) -> bool:
    q = state.quest_by_id(getattr(e, "quest", ""))
    return q is not None and q.status == "active" and q.template == "rescue"


# --- mỗi lượt -------------------------------------------------------------------------------------

def quest_turn(state, q: Quest) -> None:
    """Cập nhật nhiệm vụ của quán theo thế giới thật (gọi từ quests_turn)."""
    if q.template == "deliver":
        q.progress = min(q.count, state.supplies.get(q.item, 0))
    elif q.template in ("hunt", "bounty"):
        sq = alife.squad_by_id(state, q.squad)
        if q.template == "bounty":
            gone = sq is None or not any(m.alive and m.name == q.person for m in sq.members)
            q.progress = 1 if gone else 0
        else:
            left = len(sq.alive()) if sq is not None else 0
            q.progress = q.count - min(q.count, left)
            gone = left == 0
        if gone:
            state.complete_quest(q)
        elif sq is not None and sq.region != q.region:
            q.region = sq.region                         # lần theo: chúng đã đi chỗ khác


def expire(state) -> None:
    """Người mất tích quá lâu thì chết; hàng mất quá lâu thì thôi không ai tìm."""
    al = alife.get(state)
    day = today(state)
    days = cfg(state)["missing_days"]
    for m in [m for m in al.missing if day - m.day > days]:
        al.missing.remove(m)
        for q in state.active_quests():
            if q.template == "rescue" and q.case_ref == m.id and q.anchor is None:
                state.fail_quest(q, f"{m.member.name} đã chết vì không ai tới kịp")
    al.lost = [x for x in al.lost if day - x.day <= 2 * days]


def quest_done(state, q: Quest) -> None:
    """Xong một nhiệm vụ của quán: tin thật đã giải quyết thì gỡ khỏi danh sách."""
    if q.case_ref:
        al = alife.get(state)
        al.lost = [x for x in al.lost if x.id != q.case_ref]


def actor_died(state, e) -> None:
    q = state.quest_by_id(getattr(e, "quest", ""))
    if q is not None and q.status == "active" and q.template == "rescue":
        state.fail_quest(q, f"{q.person} đã chết")
