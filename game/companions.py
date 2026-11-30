"""Đồng đội có tính cách (data/companions.json).

Mỗi đồng đội có một `Mind`:

- **Tính cách**: hai nét (gan dạ, nhút nhát, tốt bụng, tham lam, liều lĩnh, cẩn
  trọng, mê tín, thực dụng). Nét quyết định can đảm gốc, thích/ghét việc gì,
  nâng chỉ số gì khi lên cấp, có tham đồ hay mê chế đồ không.
- **Thiện cảm** (-100..100) với người chơi: đổi theo việc người chơi làm (cứu
  hay giết người hấp hối, đánh người trung lập, lục xác, làm lễ trừ tà, tặng đồ,
  nghỉ ngơi...). Thấp quá thì bỏ đi; cao thì trung thành, đánh hăng hơn.
- **Can đảm** hiện tại: đổi theo trận đánh (thắng thì vững dạ, đồng đội gục thì
  nao núng), theo đêm tối, nơi bị ám, rồi dần trở về mức gốc. Khi nỗi sợ (kẻ địch
  mạnh trong tầm mắt, mất máu, đứng một mình xa người chơi, đêm tối với người sợ
  tối) lớn hơn can đảm thì bỏ chạy; bình tĩnh lại thì quay về. Người gan dạ dù
  máu me vẫn xông lên.
- **Lệnh** (màn Đồng đội): đi theo, đứng chờ, đánh mục tiêu của bạn, phòng thủ, tự do
  chiến đấu, đi lục chỗ chứa gần nhất. Thiện cảm thấp hoặc đang sợ thì có khi từ
  chối.
- **Tự lo**: có túi đồ riêng; lúc yên ổn thì tự dùng thuốc khi bị thương, tự
  chọn vũ khí/giáp hợp với mình nhất, nhặt đồ rơi quanh đó (người tham thì nhặt
  hết), người biết Kỹ thuật thì tự chế đồ từ nguyên liệu mình có. Lên cấp thì tự
  nâng chỉ số theo ý mình.
"""

from __future__ import annotations

from game.items import take as take_supply

import random
from collections import Counter
from dataclasses import dataclass, field

from game import speech
from game.gear import Armor, Weapon
from game.world_map import DIRECTIONS_8, distance, has_los, next_step

ORDERS = {
    "follow": "Đi theo",
    "wait": "Đứng chờ",
    "attack": "Đánh mục tiêu của bạn",
    "defend": "Phòng thủ quanh bạn",
    "aggressive": "Tự do chiến đấu",
    "scavenge": "Đi lục đồ",
}
ORDER_KEYS = list(ORDERS)


@dataclass
class Mind:
    traits: list[str]
    base_courage: int
    courage: int
    affinity: int = 10
    level: int = 1
    xp: int = 0
    order: str = "follow"
    wait_pos: tuple[int, int] | None = None
    fleeing: bool = False
    inventory: list = field(default_factory=list)          # vũ khí, giáp
    supplies: Counter = field(default_factory=Counter)      # id vật phẩm -> số lượng
    scrap: int = 0
    loyal: bool = False
    last_react: int = -999
    scavenge_target: tuple[int, int] | None = None
    scavenge_progress: int = 0
    managed: int = 0


def cfg(state) -> dict:
    return state.data.companions


def make_mind(state, actor, rng: random.Random) -> Mind:
    """Tính cách ngẫu nhiên: hai nét không mâu thuẫn nhau."""
    c = cfg(state)
    ids = sorted(c["traits"])
    first = rng.choice(ids)
    bad = {b for a, b in c["conflicts"] if a == first} | {a for a, b in c["conflicts"] if b == first} | {first}
    second = rng.choice([t for t in ids if t not in bad])
    base = max(5, min(95, c["base_courage"] + sum(c["traits"][t]["courage"] for t in (first, second))))
    mind = Mind([first, second], base, base)
    actor.mind = mind
    return mind


def trait_names(state, mind: Mind) -> str:
    return ", ".join(cfg(state)["traits"][t]["name"] for t in mind.traits)


def has(state, mind: Mind, flag: str) -> bool:
    return any(cfg(state)["traits"][t].get(flag) for t in mind.traits)


def affinity_word(state, mind: Mind) -> str:
    a = mind.affinity
    c = cfg(state)
    if a <= c["affinity_leave"]:
        return "căm ghét"
    return "trung thành" if mind.loyal else ("bực bội" if a < -30 else "dè dặt" if a < 10 else
                                              "thân thiện" if a < 35 else "quý mến")


def courage_word(mind: Mind) -> str:
    if mind.fleeing:
        return "HOẢNG LOẠN"
    v = mind.courage
    return "run sợ" if v < 30 else "lo lắng" if v < 50 else "vững vàng" if v < 70 else "hăng máu"


def _say(state, actor, key: str) -> None:
    lines = cfg(state)["lines"][key]
    line = lines if isinstance(lines, str) else random.Random(f"{actor.name}:{state.turn}:{key}").choice(lines)
    state.log(speech.line(state, actor, line))


# --- sự kiện: thiện cảm và can đảm --------------------------------------------------

def event(state, name: str) -> None:
    """Người chơi vừa làm gì đó (hoặc chuyện gì đó xảy ra): mỗi đồng đội phản ứng theo tính cách."""
    for a in list(state.companions()):
        event_one(state, a, name)


def event_one(state, a, name: str) -> None:
    """Một đồng đội phản ứng với chuyện vừa xảy ra: thiện cảm theo tính cách, can đảm theo sự kiện."""
    c = cfg(state)
    m = a.mind
    if m is None:
        return
    delta = sum(c["traits"][t]["likes"].get(name, 0) + c["traits"][t]["dislikes"].get(name, 0) for t in m.traits)
    m.courage = max(0, min(100, m.courage + c["courage_events"].get(name, 0)))
    if not delta:
        return
    m.affinity = max(-100, min(100, m.affinity + delta))
    if abs(delta) >= 2 and state.turn - m.last_react >= c["react_gap"]:
        m.last_react = state.turn
        _say(state, a, "like" if delta > 0 else "dislike")
    if not m.loyal and m.affinity >= c["affinity_loyal"]:
        m.loyal = True
        _say(state, a, "loyal")
    if m.affinity <= c["affinity_leave"] and a in state.allies:
        leave(state, a)


def leave(state, a) -> None:
    """Đồng đội bỏ đi: thành người trung lập, mang theo đồ của mình."""
    _say(state, a, "leave")
    state.allies.remove(a)
    a.companion, a.attitude, a.color = False, "neutral", "muted"
    a.home = a.pos
    state.enemies.append(a)


def attack_bonus(state, a) -> int:
    """Chỉ huy của người chơi và lòng trung thành cộng xúc xắc khi đồng đội đánh."""
    bonus = state.skill("lead") // int(state.fx("lead_dice_per"))
    if a.mind is not None and a.mind.loyal:
        bonus += 1
    return bonus


def fear(state, a) -> int:
    """Nỗi sợ lúc này: kẻ địch mạnh trong tầm mắt, mất máu, đứng xa người chơi, đêm tối."""
    c = cfg(state)["fear"]
    m = a.mind
    threat = sum(state.data.enemies[e.kind]["threat"] if e.kind else 2 for e in state.enemies
                 if e.active and state.hostile(e) and distance(e.pos, a.pos) <= c["sight"])
    if not threat:
        return 0
    ch = a.character
    value = threat * c["per_threat"] + round((1 - ch.health / max(1, ch.health_max)) * c["hurt"])
    if distance(a.pos, state.player.pos) > 4:
        value += c["alone"]
    if state.climate and state.climate.is_night:
        value += sum(cfg(state)["traits"][t].get("night_fear", 0) for t in m.traits)
    return value


def courage_now(state, a) -> int:
    m = a.mind
    return m.courage + int(state.fx("lead_courage_per_level")) * state.skill("lead") + (10 if m.loyal else 0)


# --- mỗi lượt -------------------------------------------------------------------------

def turn(state, a) -> bool:
    """Lượt của một đồng đội có tính cách. Trả về True nếu đã làm gì đó (đánh, chạy, lục)."""
    m = a.mind
    c = cfg(state)
    if state.turn % c["courage_drift_every"] == 0 and m.courage != m.base_courage:
        m.courage += 1 if m.courage < m.base_courage else -1
    f, brave = fear(state, a), courage_now(state, a)
    if not m.fleeing and f > brave:
        m.fleeing = True
        _say(state, a, "flee")
        event(state, "flee")
    elif m.fleeing and f < brave - c["fear"]["calm_margin"]:
        m.fleeing = False
        _say(state, a, "calm")
    if m.fleeing:
        return _flee(state, a)
    ch = a.character
    if f and ch.health <= ch.health_max // 3 and brave >= 70 and state.turn - m.last_react >= c["react_gap"]:
        m.last_react = state.turn
        _say(state, a, "brave")
    if m.order == "scavenge":
        return _scavenge(state, a)
    if m.order == "wait":
        return _attack_from(state, a, max_dist=12, move=False)
    if m.order == "attack" and state._target_valid():
        return _hunt(state, a, state.target)
    if m.order == "defend":
        near = [e for e in state.enemies if e.active and state.hostile(e)
                and (distance(e.pos, state.player.pos) <= 3 or distance(e.pos, a.pos) <= 2)]
        return _attack_list(state, a, near)
    acted = state._companion_attack(a)
    if not acted and not state.visible_enemies():
        manage(state, a)
    return acted


def wants_to_follow(a) -> bool:
    m = a.mind
    return m is None or (not m.fleeing and m.order not in ("wait", "scavenge"))


def _flee(state, a) -> bool:
    foes = [e for e in state.enemies if e.active and state.hostile(e)]
    if not foes:
        return False
    best, score = None, -1
    blocked = {x.pos for x in state.actors if x.active and x is not a}
    for dx, dy in DIRECTIONS_8:
        p = (a.x + dx, a.y + dy)
        if not state.map.walkable(*p) or p in blocked:
            continue
        d = min(distance(p, e.pos) for e in foes)
        if d > score:
            best, score = p, d
    if best is not None and score >= min(distance(a.pos, e.pos) for e in foes):
        a.x, a.y = best
    return True


def _attack_list(state, a, targets) -> bool:
    for e in sorted(targets, key=lambda e: distance(e.pos, a.pos)):
        option = state.attack_option(a, e)
        if option is not None:
            state.attack(a, e, *option)
            return True
    return False


def _attack_from(state, a, max_dist: int, move: bool) -> bool:
    targets = [e for e in state.enemies if e.active and state.hostile(e) and distance(e.pos, a.pos) <= max_dist]
    return _attack_list(state, a, targets)


def _hunt(state, a, target) -> bool:
    if _attack_list(state, a, [target]):
        return True
    blocked = {x.pos for x in state.actors if x.active and x is not a}
    step = next_step(state.map, a.pos, target.pos, blocked)
    if step is not None and state.active_actor_at(*step) is None and state.map.walkable(*step):
        a.x, a.y = step
    return True


# --- lệnh ------------------------------------------------------------------------------

def give_order(state, a, order: str) -> bool:
    """Ra lệnh. Đang hoảng thì không nghe lệnh đánh; thiện cảm thấp thì có khi từ chối."""
    m = a.mind
    rng = random.Random(f"{a.name}:{state.turn}:{order}")
    refuse = (order in ("attack", "aggressive") and (m.fleeing or fear(state, a) > courage_now(state, a))) or \
             (not m.loyal and m.affinity < -30 and order != "follow" and rng.random() < 0.5)
    if refuse:
        _say(state, a, "refuse")
        return False
    m.order = order
    m.wait_pos = a.pos if order == "wait" else None
    if order == "scavenge":
        m.scavenge_target, m.scavenge_progress = _pick_container(state, a), 0
        if m.scavenge_target is None:
            speech.say(state, a, "Quanh đây chẳng còn gì để lục đâu {cau}.")
            m.order = "follow"
            return False
    _say(state, a, "obey")
    return True


def _pick_container(state, a):
    r = cfg(state)["scavenge_radius"]
    cands = [b for b in state.containers.values() if b.found and distance(b.pos, a.pos) <= r
             and (not b.opened or not b.pile.empty)]
    return min(cands, key=lambda b: distance(b.pos, a.pos)).pos if cands else None


def _scavenge(state, a) -> bool:
    from game.containers import entry_list, entry_turns
    m = a.mind
    box = state.containers.get(m.scavenge_target) if m.scavenge_target else None
    if box is None:
        m.order = "follow"
        return False
    if state.visible_enemies():                      # có địch: bỏ dở, quay về đánh
        m.order = "follow"
        state.log(f"{a.name} bỏ dở việc lục đồ vì có kẻ địch.")
        return state._companion_attack(a)
    if max(abs(box.x - a.x), abs(box.y - a.y)) > 1:
        blocked = {x.pos for x in state.actors if x.active and x is not a}
        step = next_step(state.map, a.pos, box.pos, blocked | {box.pos})
        if step is not None and step != box.pos and state.active_actor_at(*step) is None and state.map.walkable(*step):
            a.x, a.y = step
        else:
            spots = [(box.x + dx, box.y + dy) for dx, dy in DIRECTIONS_8]
            spots = [p for p in spots if state.map.walkable(*p) and state.active_actor_at(*p) is None]
            if spots:
                goal = min(spots, key=lambda p: distance(p, a.pos))
                step = next_step(state.map, a.pos, goal, blocked)
                if step is not None and state.active_actor_at(*step) is None and state.map.walkable(*step):
                    a.x, a.y = step
        return True
    entries = entry_list(box.fill(state.data))
    ch = a.character
    if box.revealed < len(entries):
        m.scavenge_progress += 1
        need = entry_turns(state.data, box.kind, entries[box.revealed], ch.effective_attribute("wits"),
                           ch.effective_skill("force"))
        if m.scavenge_progress >= need:
            box.revealed += 1
            m.scavenge_progress = 0
        return True
    taken = take_pile(state, a, box.pile, everything=True)
    box.revealed = 0
    name = state.data.containers["kinds"][box.kind]["name"].lower()
    state.log(f"{a.name} lục xong {name}: " + (", ".join(taken) if taken else "chẳng có gì") + ".")
    m.order, m.scavenge_target = "follow", None
    event(state, "loot_container")
    return True


# --- tự lo: thuốc, trang bị, nhặt đồ, chế đồ ----------------------------------------------

def take_pile(state, a, pile, everything: bool) -> list[str]:
    """Đồng đội lấy đồ từ đống đồ: hết (lệnh lục, hay tính tham) hoặc chỉ thứ hữu ích."""
    from game.loot import gear_label
    m = a.mind
    taken = []
    for g in list(pile.gear):
        if everything or _gear_score(state, a, g) > _gear_score(state, a, _current(a, g)):
            pile.gear.remove(g)
            m.inventory.append(g)
            taken.append(gear_label(g))
    for s, n in list(pile.items.items()):
        kind = state.item_def(s.id).get("kind")
        if n > 0 and (everything or kind in ("medicine", "material", "chem")):
            pile.items.pop(s)
            m.supplies[s.id] += n
            taken.append(s.name + (f" x{n}" if n > 1 else ""))
    if pile.scrap and (everything or has(state, m, "greedy")):
        m.scrap += pile.scrap
        taken.append(f"{pile.scrap} quan tiền")
        pile.scrap = 0
    return taken


def _current(a, g):
    ch = a.character
    if isinstance(g, Weapon):
        return ch.weapon
    return ch.shield if getattr(g, "slot", "body") == "shield" else ch.armor


def _gear_score(state, a, g) -> float:
    """Món này hợp với người này cỡ nào: vũ khí theo chỉ số + kỹ năng + sát thương; giáp theo
    xúc xắc giáp trừ phần làm chậm (người thích nhanh nhẹn ghét giáp nặng)."""
    if g is None or not g.usable:
        return -1
    ch, m = a.character, a.mind
    prefs = {p for t in m.traits for p in cfg(state)["traits"][t]["prefers"]}
    if isinstance(g, Weapon):
        if g.category == "natural":
            return 0
        attr = ch.skill_attribute(g.skill)
        score = ch.effective_attribute(attr) + ch.effective_skill(g.skill) + g.gear_bonus + 1.5 * g.damage
        return score + (1.5 if g.skill in prefs else 0) + (0.5 if g.range == "far" and "can_trong" in m.traits else 0)
    penalty = 1.5 if "agility" in prefs else 0.7
    return g.armor_value - penalty * getattr(g, "agility_penalty", 0) + (0.5 if "can_trong" in m.traits else 0)


def best_equipment(state, a) -> list[str]:
    """Tự chọn vũ khí, giáp, khiên hợp nhất trong số đang dùng và trong túi."""
    ch, m = a.character, a.mind
    changed = []
    for slot in ("weapon", "armor", "shield"):
        current = getattr(ch, slot)
        pool = [g for g in m.inventory if (isinstance(g, Weapon) if slot == "weapon" else
                                           isinstance(g, Armor) and (g.slot == "shield") == (slot == "shield"))]
        best = max(pool, key=lambda g: _gear_score(state, a, g), default=None)
        if best is not None and _gear_score(state, a, best) > _gear_score(state, a, current) + 0.4:
            m.inventory.remove(best)
            if current is not None and getattr(current, "id", "") != "fists":
                m.inventory.append(current)
            setattr(ch, slot, best)
            changed.append(best.name)
    return changed


def _use_medicine(state, a) -> str | None:
    from game.items import use_item
    ch, m = a.character, a.mind
    if ch.health > ch.health_max // 2:
        return None
    meds = [i for i, n in m.supplies.items() if n > 0 and state.item_def(i).get("kind") == "medicine"]
    if not meds:
        return None
    iid = meds[0]
    out = use_item(ch, state.item_def(iid), state.rng, 0)
    if not out.used:
        return None
    take_supply(m.supplies, iid)
    return state.item_def(iid)["name"]


def _loot_nearby(state, a) -> list[str]:
    """Nhặt đồ nằm trên đất quanh đó (không đụng vào xác, chỗ chứa: phải ra lệnh)."""
    r = cfg(state)["loot_radius"]
    greedy = has(state, a.mind, "greedy")
    out = []
    for pos, pile in list(state.piles.items()):
        if distance(pos, a.pos) > r or state.corpse_at(pos) is not None or pile.empty:
            continue
        if not has_los(state.map, a.pos, pos):
            continue
        out += take_pile(state, a, pile, everything=greedy)
        if pile.empty:
            del state.piles[pos]
    return out


def _craft(state, a) -> str | None:
    """Người biết Kỹ thuật (hoặc mê chế đồ) tự chế món tốt hơn đồ đang dùng từ nguyên liệu của mình."""
    from game.crafting import SCRAP, build_item, craftable
    ch, m = a.character, a.mind
    if ch.effective_skill("tech") < 1 and not has(state, m, "tinker"):
        return None
    avail = Counter({i: n for i, n in m.supplies.items() if n > 0 and state.item_def(i).get("kind") == "material"})
    if m.scrap:
        avail[SCRAP] = m.scrap
    if not avail:
        return None
    for plan in craftable(state.data, avail):
        if plan.form not in ("melee", "gun", "bow", "armor", "shield"):
            continue
        made, _ = build_item(state.data, plan, f"comp_{a.name}_{state.turn}", state.rng, ch.pool("tech"))
        if not isinstance(made, (Weapon, Armor)) or _gear_score(state, a, made) <= _gear_score(state, a, _current(a, made)) + 0.4:
            continue
        for mid, n in plan.parts.items():
            if mid == SCRAP:
                m.scrap -= n
            else:
                take_supply(m.supplies, mid, n)
        m.inventory.append(made)
        return made.name
    return None


def manage(state, a) -> None:
    """Lúc yên ổn, cứ vài lượt đồng đội tự lo cho mình."""
    m = a.mind
    m.managed += 1
    if m.managed % cfg(state)["manage_every"]:
        return
    med = _use_medicine(state, a)
    if med:
        state.log(f"{a.name} tự băng bó bằng {med}.")
    got = _loot_nearby(state, a)
    if got:
        state.log(f"{a.name} nhặt: {', '.join(got)}.")
    made = _craft(state, a)
    if made:
        state.log(f"{a.name} ngồi xuống loay hoay một lúc, chế được {made}.")
    changed = best_equipment(state, a)
    if changed:
        state.log(f"{a.name} đổi sang dùng {', '.join(changed)}.")


# --- lên cấp -----------------------------------------------------------------------------

def gain_xp(state, a, amount: int) -> None:
    from game.progression import xp_for_level
    m = a.mind
    if m is None or amount <= 0:
        return
    m.xp += amount
    while m.xp >= xp_for_level(state.data, m.level + 1):
        m.level += 1
        state.log(f"{a.name} lên cấp {m.level}: " + level_up(state, a) + ".")


def level_up(state, a) -> str:
    """Tự nâng chỉ số theo tính cách: +1 chỉ số ưa thích, +2 kỹ năng (ưa thích và vũ khí đang dùng)."""
    from game.progression import ATTR_SHORT
    ch, m = a.character, a.mind
    cap = state.data.rules["items"]["permanent_attribute_max"]
    skill_cap = state.data.rules["items"]["permanent_skill_max"]
    prefs = [p for t in m.traits for p in cfg(state)["traits"][t]["prefers"]]
    attrs = [p for p in prefs if p in ch.attributes] + list(state.data.rules["attributes"])
    done = []
    for attr in attrs:
        if ch.attributes[attr] < cap:
            old_h, old_r = ch.health_max, ch.resolve_max
            ch.attributes[attr] += 1
            ch.health += ch.health_max - old_h
            ch.resolve += ch.resolve_max - old_r
            done.append(f"+1 {ATTR_SHORT[attr]}")
            break
    weapon_skill = ch.active_weapon().skill
    skills = [p for p in prefs if p in state.data.skills] + [weapon_skill] + list(state.data.skills)
    raised = 0
    for sk in skills:
        if raised >= 2:
            break
        if ch.skills.get(sk, 0) < skill_cap:
            ch.skills[sk] = ch.skills.get(sk, 0) + 1
            done.append(f"+1 {state.data.skills[sk]['name']}")
            raised += 1
    return ", ".join(done) or "đã ở mức cao nhất"


def drop_belongings(state, a) -> None:
    """Đồng đội chết: đồ trong túi rơi ra tại chỗ."""
    from game.items import Supply
    from game.loot import Pile
    m = a.mind
    if m is None:
        return
    pile = state.piles.setdefault(a.pos, Pile())
    pile.gear += m.inventory
    pile.scrap += m.scrap
    for iid, n in m.supplies.items():
        if n > 0:
            pile.items[Supply.from_def(state.item_def(iid))] += n
    m.inventory, m.supplies, m.scrap = [], Counter(), 0
