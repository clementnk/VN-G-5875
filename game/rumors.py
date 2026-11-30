"""Tin đồn và đời sống của NPC (data/rumors.json).

- Mỗi người trên bản đồ (người, không phải thú, máy, người hoá dại) có tên riêng, nghề, và việc
  đang làm (`activity`): ban ngày theo nghề, ban đêm thì ngủ, ngồi quanh đống lửa...
- Bạn làm điều gì đáng kể (`deed`: giết người trung lập, kết liễu người hấp hối, cứu người, đánh
  đuổi kẻ thù giúp xóm, lục trộm đồ trong xóm, đập phá, làm xong nhiệm vụ, cho đồ...) mà có người
  tận mắt thấy (trong tầm nhìn, không bị che) thì thành một tin đồn. Không ai thấy thì không ai biết.
- Tin đồn lan: người trong cùng vùng nghe được với tỉ lệ `know_chance` (dân trong xóm nhiều hơn),
  mỗi ngày lan sang vùng bên cạnh với tỉ lệ `neighbor_chance`; quá `max_age_days` thì người ta quên.
- Người đã nghe thì thiện cảm với bạn đổi theo (`goodwill`, dùng ở speech.goodwill: xưng hô, có chịu
  lại khi được gọi, giá mua bán...), và khi nói chuyện có thể nhắc lại chuyện đó (bạn nghe được tin
  đồn về mình, xem ở menu bản thân).
- Chuyện cũ kéo theo sự kiện (`events`): người nhà nạn nhân tìm tới báo thù, kẻ săn tiền thưởng,
  người được cứu nhờ người mang quà tới cảm ơn, người nghe danh tới tặng đồ, người tìm tới tố cáo.
"""

from __future__ import annotations

from game.climate import today

import random
import zlib
from dataclasses import dataclass, field

from game.world_map import Point, distance, has_los


@dataclass
class Rumor:
    id: int
    deed: str
    text: str                    # "giết Lữ khách Tâm ở Củ Chi" (không có chủ ngữ)
    who: str                     # người kể gọi bạn là gì: tên (nếu quen) hoặc "một gã lạ mặt"
    victim: str
    region: str
    day: int
    turn: int
    witnesses: list[str] = field(default_factory=list)
    known: set[str] = field(default_factory=set)       # các vùng đã có người biết
    heard: bool = False                                # người chơi đã nghe người ta kể lại
    event_done: bool = False


CRIMES = ("kill_neutral", "kill_famous", "execute", "attack_neutral", "theft", "vandal")


def _is_crime(state, kind: str, victim, pos) -> bool:
    """Đập phá chỉ là tội khi phá đồ trong làng; kết liễu chỉ là tội khi người đó không phải kẻ cướp."""
    if kind in ("vandal", "theft"):
        from game import camps
        camp = camps.here(state)
        return camp is not None and camp.contains(pos)
    if kind == "execute":
        return victim is not None and (bool(getattr(victim, "camp", "")) or victim.attitude in ("neutral", "friendly")
                                       or bool(getattr(victim, "famous", "")))
    return True


def cfg(state) -> dict:
    return state.data.rumors


def all_rumors(state) -> list[Rumor]:
    if "rumors" not in state.__dict__:
        state.rumors = []
    return state.rumors


def is_person(actor) -> bool:
    return "human" in actor.tags and "feral" not in actor.tags


# --- đời sống NPC ----------------------------------------------------------------------------

def setup_person(state, actor) -> None:
    """Gán tên riêng (theo giới tính) cho người chưa có tên riêng. Gọi lúc sinh NPC."""
    if not is_person(actor) or getattr(actor, "named", False) or actor.is_player:
        return
    rng = random.Random(f"{actor.kind}:{actor.x},{actor.y}:{getattr(state, 'turn', 0)}:"
                        f"{len(getattr(state, 'enemies', []))}:person")
    c = actor.character
    if not getattr(c, "sex", ""):
        c.sex = state.data.enemies.get(actor.kind, {}).get("sex") or (     # lính Tây, lính lệ: chỉ đàn ông
            "female" if rng.random() < state.data.sex["npc_female_chance"] else "male")
    given = rng.choice(state.data.sex["sexes"][c.sex]["given"])
    defn = state.data.enemies.get(actor.kind, {})
    from game.eras import current_year, era_name
    if c.name in (defn.get("name"), era_name(defn, current_year(state.data))):
        c.name = f"{c.name} {given}"
    actor.named = True


def _life_entry(state, actor) -> dict | None:
    """{"text", "pose"} của việc người này đang làm (cố định theo tên, đổi theo ngày/đêm)."""
    life = cfg(state)["life"]
    night = bool(state.climate and state.climate.is_night)
    key = "linh_an_ninh" if (getattr(actor, "role", "") == "guard" or actor.kind == "linh_an_ninh") else \
        actor.kind if actor.kind in life else "dan_cu"
    options = life["night"] if night and key != "linh_an_ninh" and not getattr(actor, "called", 0) else life[key]
    h = zlib.crc32(f"{actor.name}:{today(state)}:{night}".encode("utf-8"))
    return options[h % len(options)]


def activity(state, actor) -> str:
    """Việc người này đang làm (cố định theo tên, đổi theo ngày/đêm)."""
    if not is_person(actor) or actor.is_player or actor.companion:
        return ""
    if getattr(actor, "worker", ""):
        from game import workers
        return workers.activity(state, actor)
    if state.hostile(actor) and actor.last_seen_player is not None \
            and not (getattr(actor, "role", "") == "guard" or actor.kind == "linh_an_ninh"):
        return "đang nhắm vào bạn"
    if getattr(actor, "panic", 0) > 0:
        return "đang hoảng sợ, tìm chỗ trốn"
    return _life_entry(state, actor)["text"]


def witnesses(state, pos: Point, exclude=()) -> list:
    """Những người tận mắt thấy chỗ `pos` lúc này (trong tầm nhìn, không bị che)."""
    sight = state.enemy_sight_radius()
    out = []
    for e in state.enemies:
        if e in exclude or not e.active or e.dying or not is_person(e):
            continue
        if distance(e.pos, pos) <= sight and has_los(state.map, e.pos, pos):
            out.append(e)
    return out


def _who(state, seen_by) -> str:
    w = cfg(state)["who"]
    if any(getattr(e, "acquainted", False) for e in seen_by):
        return w["known"].format(name=state.player.character.name)
    return w.get(getattr(state.player.character, "sex", ""), w[""])


def deed(state, kind: str, victim=None, pos: Point | None = None, what: str = "") -> Rumor | None:
    """Ghi một việc người chơi vừa làm. Có người thấy thì thành tin đồn; trả về tin đồn đó."""
    d = cfg(state)["deeds"].get(kind)
    if d is None or not state.world:
        return None
    pos = pos or state.player.pos
    if kind in CRIMES and _is_crime(state, kind, victim, pos):   # chuyện phạm pháp: người thấy đi báo quan (crime.py)
        from game import crime
        region = state.region or {}
        crime.commit(state, kind, d["text"].format(victim=victim.name if victim is not None else "",
                                                   place=region.get("name", "đâu đó"), what=what).split(" ở ")[0],
                     pos, victim=victim)
    seen_by = witnesses(state, pos, exclude=(victim,) if victim is not None else ())
    if victim is not None and victim.active and is_person(victim) and not state.hostile(victim):
        seen_by.append(victim)                         # người được cứu / bị đánh mà còn sống thì tự kể
    if not seen_by:
        return None
    region = state.region or {}
    vname = victim.name if victim is not None else ""
    text = d["text"].format(victim=vname, place=region.get("name", "đâu đó"), what=what)
    rumors = all_rumors(state)
    r = Rumor(len(rumors) + 1, kind, text, _who(state, seen_by), vname, state.region_id, today(state), state.turn,
              [e.name for e in seen_by], {state.region_id})
    rumors.append(r)
    return r


# --- ai biết chuyện gì -----------------------------------------------------------------------

def knows(state, actor, r: Rumor) -> bool:
    if actor.name in r.witnesses:
        return True
    if state.region_id not in r.known or not is_person(actor) or actor.is_player:
        return False
    s = cfg(state)["spread"]
    chance = s["know_chance"] + (s["camp_bonus"] if getattr(actor, "camp", "") else 0)
    h = zlib.crc32(f"{actor.name}:{r.id}:knows".encode("utf-8")) % 1000
    return h < chance * 1000


def known_by(state, actor) -> list[Rumor]:
    if not is_person(actor) or actor.is_player or actor.companion:
        return []
    return [r for r in all_rumors(state) if knows(state, actor, r)]


def goodwill(state, actor) -> int:
    """Thiện cảm cộng/trừ vì những chuyện người này đã nghe về bạn."""
    rumors = known_by(state, actor)
    if not rumors:
        return 0
    deeds = cfg(state)["deeds"]
    cap = cfg(state)["spread"]["goodwill_cap"]
    return max(-cap, min(cap, sum(deeds[r.deed]["goodwill"] for r in rumors)))


def heat(state) -> int:
    return sum(cfg(state)["deeds"][r.deed]["heat"] for r in all_rumors(state) if cfg(state)["deeds"][r.deed]["goodwill"] < 0)


# --- lan truyền ------------------------------------------------------------------------------

def new_day(state) -> None:
    """Qua ngày mới: tin đồn lan sang vùng bên cạnh; tin quá cũ thì người ta quên."""
    if not state.world:
        return
    s = cfg(state)["spread"]
    day = today(state)
    kept = []
    for r in all_rumors(state):
        if day - r.day > s["max_age_days"]:
            continue
        rng = random.Random(f"{state.world.seed}:{r.id}:{day}:spread")
        for rid in sorted(r.known):
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nb = state.world.neighbor(rid, dx, dy)
                if nb is not None and rng.random() < s["neighbor_chance"]:
                    nid = next(k for k, v in state.data.regions.items() if v is nb)
                    r.known.add(nid)
        kept.append(r)
    state.rumors = kept


# --- nói chuyện --------------------------------------------------------------------------------

def talk_line(state, actor) -> str | None:
    """Người này kể lại một chuyện về bạn (nếu biết và chưa kể). Bạn nghe được tin đồn đó."""
    told = actor.__dict__.setdefault("told", [])
    for r in known_by(state, actor):
        if r.id in told:
            continue
        told.append(r.id)
        r.heard = True
        from game import speech
        key = "good" if cfg(state)["deeds"][r.deed]["goodwill"] > 0 else "bad"
        line = speech.rng_line(state, actor, cfg(state)["talk"][key])
        return speech.say(state, actor, line.replace("{deed}", r.text))
    return None


def heard(state) -> list[Rumor]:
    """Tin đồn về bạn mà bạn đã nghe người ta kể (menu bản thân)."""
    return [r for r in all_rumors(state) if r.heard]


# --- sự kiện vì chuyện cũ -----------------------------------------------------------------------

def maybe_event(state) -> bool:
    """Mỗi lượt có một chút khả năng chuyện cũ (đã lan tới vùng này) kéo theo người tìm tới."""
    ev = cfg(state)["events"]
    if not state.world or state.turn - getattr(state, "_rumor_event_turn", -10 ** 6) < ev["cooldown_turns"]:
        return False
    pending = [r for r in all_rumors(state) if not r.event_done and state.region_id in r.known
               and state.turn - r.turn > 20]
    if not pending:
        return False
    rng = random.Random(f"{state.world.seed}:{state.turn}:rumor_event")
    if rng.random() >= ev["chance_per_turn"] * len(pending):
        return False
    r = rng.choice(pending)
    kinds = [k for k in cfg(state)["deeds"][r.deed]["events"] if heat(state) >= ev[k].get("min_heat", 0)]
    if not kinds:
        r.event_done = True
        return False
    return start_event(state, r, rng.choice(kinds), rng)


def _spawn_spot(state, rng: random.Random) -> Point | None:
    far = state.fov_radius() + 2
    cells = [p for p in sorted(state.zone_cells) if distance(p, state.player.pos) >= far
             and state.map.walkable(*p) and state.active_actor_at(*p) is None]
    return rng.choice(cells) if cells else None


def start_event(state, r: Rumor, kind: str, rng: random.Random | None = None) -> bool:
    """Cho người tìm tới vì tin đồn `r`: báo thù / săn tiền thưởng (thù địch, lần tới chỗ bạn),
    cảm ơn / nghe danh (mang quà tới), tố cáo (tới nói thẳng rồi đi)."""
    ev = cfg(state)["events"][kind]
    rng = rng or random.Random(f"{r.id}:{kind}")
    spot = _spawn_spot(state, rng)
    if spot is None:
        return False
    r.event_done = True
    state._rumor_event_turn = state.turn
    group = state.new_group()
    n = rng.randint(*ev["count"])
    made = []
    for i in range(n):
        p = spot if i == 0 else next(((spot[0] + dx, spot[1] + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                                      if state.map.walkable(spot[0] + dx, spot[1] + dy)
                                      and state.active_actor_at(spot[0] + dx, spot[1] + dy) is None), None)
        if p is None:
            break
        e = state._make_enemy(ev["kind"], *p)
        e.character.name = ev["name"].format(victim=r.victim or "người ta")
        e.named = True
        e.faction, e.group = "", group
        e.rumor_line = ev["line"].replace("{victim}", r.victim or "người ta").replace("{deed}", r.text)
        if ev.get("hostile"):
            e.attitude = ""
            e.last_seen_player = state.player.pos
        else:
            e.attitude = "neutral"
            e.called = 80
            e.gift = bool(ev.get("gift"))
        state.enemies.append(e)
        made.append(e)
    if not made:
        return False
    state.log("Có người tìm tới vì chuyện cũ..." if ev.get("hostile") else "Có ai đó đang đi về phía bạn.")
    return True


def arrived(state, actor) -> None:
    """Người tìm tới vì tin đồn đã tới cạnh bạn: nói câu của mình, tặng quà nếu có."""
    from game import speech
    line = getattr(actor, "rumor_line", "")
    if line:
        speech.say(state, actor, line)
        actor.rumor_line = ""
    if getattr(actor, "gift", False):
        actor.gift = False
        g = cfg(state)["gifts"]
        rng = random.Random(f"{actor.name}:{state.turn}:gift")
        if rng.random() < 0.5:
            n = rng.randint(*g["scrap"])
            state.scrap += n
            state.log(f"{actor.name} đưa bạn {n} quan tiền.")
        else:
            iid = rng.choice(g["items"])
            state.supplies[iid] += 1
            state.log(f"{actor.name} đưa bạn {state.item_def(iid)['name']}.")
    actor.acquainted = True
