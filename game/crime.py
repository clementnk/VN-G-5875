"""Tố giác tội phạm (living.json `crime`).

Ai làm chuyện phạm pháp (người chơi, đồng đội của người chơi, hay NPC) mà có người tận mắt
thấy thì người đó đi báo quan:

1. `commit`: ghi một vụ (giết người, đánh người, trộm đồ trong xóm, đập phá; NPC cướp, ẩu đả).
   Lính canh thấy tận mắt thì ra tay ngay. Không thì vài nhân chứng gần nhất (`reporters`)
   chạy đi báo: tới chỗ lính canh gần nhất trong vùng (`step`, stage "find").
2. Tới nơi, người báo kể lại (câu theo thời kỳ), lính canh đi cùng người báo tới chỗ xảy ra
   chuyện (stage "lead"), dò tìm kẻ phạm tội trong `search_turns` lượt.
3. Thấy kẻ phạm tội:
   - là NPC: đuổi bắt; tới sát thì kẻ đó có thể chịu trói (`surrender_chance`, bị giải đi),
     không thì đánh nhau tới khi kẻ đó gục;
   - là người chơi: lính canh tới sát và đòi bắt (`state.pending_arrest`, giao diện hỏi):
     nộp phạt, đút lót (tung Thuyết phục), chịu tội (đòn roi hay ngồi tù, theo thời kỳ),
     hoặc chống lại (cả xóm coi bạn là kẻ thù, bị truy nã).
4. Không tìm thấy ai, hay vùng không có lính canh (nhân chứng chạy ra khỏi vùng đi báo quan
   trên huyện), thì kẻ phạm tội bị truy nã ở vùng đó (`wanted`, `wanted_days` ngày): lính
   canh trong vùng nhận ra là tới bắt.

Thời kỳ đổi tên lính, người cầm quyền, mức phạt, chuyện đút lót, hình phạt (`eras`):
lính lệ và quan huyện (1858), tuần đinh và sở cẩm (1885), tự vệ và ủy ban (1945), dân vệ /
dân quân và cảnh sát quận / ủy ban xã (1955, khác nhau giữa hai miền).
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from game.climate import today
from game.world_map import Point, distance, has_los, next_step


@dataclass
class Crime:
    id: int
    kind: str
    text: str                    # "giết Lữ khách Tâm" (không có chủ ngữ)
    pos: Point
    region: str
    turn: int
    severity: int
    by_player: bool = False
    offender: object = None      # Actor (NPC) hoặc None khi là người chơi
    status: str = "reported"     # reported -> investigating -> closed
    searched: int = 0
    reporters: list = field(default_factory=list)
    guards: list = field(default_factory=list)


def cfg(state) -> dict:
    return state.data.living["crime"]


def crimes(state) -> list[Crime]:
    if "crimes" not in state.__dict__:
        state.crimes = []
    return state.crimes


def wanted(state) -> dict:
    """Vùng -> {"until": ngày hết truy nã, "text": tội, "severity": mức}."""
    if "wanted" not in state.__dict__:
        state.wanted = {}
    return state.wanted


# --- thời kỳ -------------------------------------------------------------------------------------

def era(state, region_id: str | None = None) -> dict:
    """Cách cầm quyền của năm đang chơi ở vùng `region_id` (miền Bắc / Nam khác nhau sau 1954)."""
    from game.eras import current_year
    year = current_year(state.data)
    out: dict = {}
    for e in sorted(cfg(state)["eras"], key=lambda e: e["from"]):
        if year >= e["from"]:
            out = dict(e)
    part = state.data.regions.get(region_id or getattr(state, "region_id", "") or "", {}).get("part", "")
    north = out.pop("north", None)
    if north and part == "bac":
        out.update(north)
    return out


def guard_title(state, region_id: str | None = None) -> str:
    return era(state, region_id)["guard"]


# --- ai là ai ------------------------------------------------------------------------------------

def is_guard(e) -> bool:
    return getattr(e, "role", "") == "guard" or e.kind == "linh_an_ninh"


def _person(e) -> bool:
    from game.rumors import is_person
    return is_person(e)


def _civilian(state, e) -> bool:
    """Người thường có thể đi báo quan: người, trung lập, không phải lính, không đang hấp hối."""
    return (e.active and not e.dying and _person(e) and not e.companion and not is_guard(e)
            and not state.hostile(e) and "soldier" not in e.tags and not getattr(e, "squad", "")
            and not getattr(e, "news_ids", None))


def _guards(state) -> list:
    return [e for e in state.enemies if e.active and not e.dying and is_guard(e)]


def _say(state, e, text: str) -> None:
    if e.pos in state.visible or distance(e.pos, state.player.pos) <= 10:
        state.log(f"{e.name}: \"{text}\"")


def _line(state, key: str, e, **kw) -> str:
    e_ = era(state)
    lines = e_.get("lines", {}).get(key) or cfg(state)["lines"][key]
    rng = random.Random(f"{e.name}:{state.turn}:{key}")
    words = {k: v for k, v in {**e_, **kw}.items() if isinstance(v, (str, int))}
    words.update({k[:1].upper() + k[1:]: str(v)[:1].upper() + str(v)[1:] for k, v in list(words.items())})
    text = rng.choice(lines).format_map(_Blank(words))
    return text[:1].upper() + text[1:]


class _Blank(dict):
    def __missing__(self, key):
        return ""


# --- ghi một vụ ------------------------------------------------------------------------------------

def commit(state, kind: str, text: str, pos: Point | None = None, offender=None, victim=None) -> Crime | None:
    """Có người vừa phạm tội `kind` ("giết ...", "đánh ...") ở `pos`. `offender` None = người chơi
    (hoặc đồng đội của người chơi). Có người thấy thì thành một vụ; trả về vụ đó."""
    if not getattr(state, "world", None) or kind not in cfg(state)["severity"]:
        return None
    from game.rumors import witnesses
    pos = pos or (offender.pos if offender is not None else state.player.pos)
    skip = tuple(x for x in (offender, victim) if x is not None)
    seen = witnesses(state, pos, exclude=skip)
    if victim is not None and victim.active and not victim.dying and _person(victim) and victim not in seen:
        seen.append(victim)
    by_player = offender is None
    guards_saw = [g for g in seen if is_guard(g) and g is not offender]
    civilians = [w for w in seen if _civilian(state, w) and w is not offender]
    if not guards_saw and not civilians:
        return None
    for c in crimes(state):                          # cùng kẻ, cùng chỗ, chưa xong: gộp vào vụ cũ
        if c.status != "closed" and c.by_player == by_player and c.offender is offender \
                and distance(c.pos, pos) <= 3 and state.turn - c.turn <= 30:
            c.severity = max(c.severity, cfg(state)["severity"][kind])
            c.text = text if cfg(state)["severity"][kind] >= c.severity else c.text
            return c
    crime = Crime(len(crimes(state)) + 1, kind, text, pos, state.region_id, state.turn,
                  cfg(state)["severity"][kind], by_player, offender)
    crimes(state).append(crime)
    from game import forensics
    forensics.crime_scene(state, crime)              # hiện trường: phân tích ra được ai làm
    who = _offender_name(state, crime)
    if guards_saw:
        for g in guards_saw:
            _respond(state, g, crime)
        _say(state, guards_saw[0], _line(state, "guard_saw", guards_saw[0], who=who, crime=text))
        crime.status = "investigating"
        return crime
    picks = sorted(civilians, key=lambda w: (distance(w.pos, pos), w.name))[:cfg(state)["reporters"]]
    for w in picks:
        w.report, w.report_stage = crime.id, "find"
        w.called = 0
        crime.reporters.append(w)
        if w.pos in state.visible:
            state.log(_line(state, "runs_to_report", w, name=w.name))
    return crime


def _offender_name(state, crime: Crime) -> str:
    if crime.by_player:
        from game.rumors import _who
        return _who(state, crime.reporters or [])
    return crime.offender.name if crime.offender is not None else "kẻ lạ"


def _respond(state, g, crime: Crime) -> None:
    g.responding = crime.id
    if g not in crime.guards:
        crime.guards.append(g)


def by_id(state, cid) -> Crime | None:
    return next((c for c in crimes(state) if c.id == cid), None)


# --- lượt của người báo và lính canh ------------------------------------------------------------------

def busy(e) -> bool:
    return bool(getattr(e, "report", 0) or getattr(e, "responding", 0))


def _step(state, e, goal: Point) -> bool:
    if e in state.immobilized:
        return True
    blocked = {a.pos for a in state.actors if a.active and a is not e}
    step = next_step(state.map, e.pos, goal, blocked)
    if step is not None and state.active_actor_at(*step) is None and state.map.walkable(*step):
        e.x, e.y = step
        return True
    return False


def _offender_pos(state, crime: Crime) -> Point | None:
    if crime.by_player:
        return state.player.pos if state.player.active else None
    o = crime.offender
    return o.pos if o is not None and o.active and o in state.enemies else None


def _sees(state, e, p: Point) -> bool:
    return distance(e.pos, p) <= state.enemy_sight_radius() and has_los(state.map, e.pos, p)


def act(state, e) -> bool:
    """Lượt của một người đang đi báo quan hoặc lính canh đang lo một vụ. True = đã xử lý lượt."""
    if getattr(e, "report", 0):
        return _reporter_turn(state, e)
    if getattr(e, "responding", 0):
        return _guard_turn(state, e)
    return False


def _done(e) -> None:
    e.report, e.report_stage, e.responding = 0, "", 0


def _reporter_turn(state, e) -> bool:
    crime = by_id(state, e.report)
    if crime is None or crime.status == "closed":
        _done(e)
        return False
    if e.report_stage == "lead":                     # dẫn lính canh tới chỗ xảy ra chuyện
        if distance(e.pos, crime.pos) > 2:
            _step(state, e, crime.pos)
        else:
            p = _offender_pos(state, crime)
            if p is not None and _sees(state, e, p) and not getattr(e, "pointed", False):
                e.pointed = True
                _say(state, e, _line(state, "point", e))
        return True
    guards = _guards(state)
    if guards:
        g = min(guards, key=lambda x: (distance(x.pos, e.pos), x.name))
        if distance(g.pos, e.pos) <= 1:
            _say(state, e, _line(state, "report", e, who=_offender_name(state, crime), crime=crime.text))
            _respond(state, g, crime)
            e.report_stage = "lead"
            crime.status = "investigating"
            _say(state, g, _line(state, "guard_go", g))
            return True
        _step(state, e, g.pos)
        return True
    # không có lính canh trong vùng: chạy ra khỏi vùng, lên huyện báo quan
    edge = _nearest_edge(state, e.pos)
    if e.pos == edge or not _step(state, e, edge):
        if e.pos in state.visible:
            state.log(_line(state, "left_to_report", e, name=e.name))
        crime.reporters = [r for r in crime.reporters if r is not e]
        state.enemies.remove(e)
        if not crime.reporters and crime.status != "investigating":
            close(state, crime, "fled")
    return True


def _nearest_edge(state, p: Point) -> Point:
    w, h = state.map.width, state.map.height
    cands = [(0, p[1]), (w - 1, p[1]), (p[0], 0), (p[0], h - 1)]
    cands = [c for c in cands if state.map.walkable(*c)] or [c for c in sorted(state.zone_cells)
                                                             if c[0] in (0, w - 1) or c[1] in (0, h - 1)]
    return min(cands, key=lambda c: (distance(c, p), c)) if cands else p


def _guard_turn(state, g) -> bool:
    crime = by_id(state, g.responding)
    if crime is None or crime.status == "closed":
        _done(g)
        return False
    p = _offender_pos(state, crime)
    if p is None:                                     # kẻ phạm tội đã gục / đi mất
        close(state, crime, "gone")
        return False
    if _sees(state, g, p):
        crime.status = "investigating"
        if crime.by_player:
            if getattr(state, "pending_arrest", None) is None and distance(g.pos, p) <= 1:
                if not getattr(g, "shouted_arrest", False):
                    g.shouted_arrest = True
                    _say(state, g, _line(state, "arrest", g, crime=crime.text))
                state.pending_arrest = g                 # giao diện hỏi: nộp phạt / đút lót / chịu tội / chống lại
                return True
            if not getattr(g, "shouted_stop", False):
                g.shouted_stop = True
                _say(state, g, _line(state, "stop", g))
            _step(state, g, p)
            return True
        o = crime.offender
        if distance(g.pos, p) <= 1:
            rng = random.Random(f"{state.world.seed}:{crime.id}:{state.turn}:surrender")
            if not getattr(o, "resisting", False) and rng.random() < cfg(state)["surrender_chance"]:
                _say(state, g, _line(state, "npc_arrest", g, name=o.name))
                if o in state.enemies:
                    state.enemies.remove(o)
                close(state, crime, "arrested")
                return True
            o.resisting = True
            option = state.attack_option(g, o)
            if option is not None:
                state.attack(g, o, *option)
                return True
        option = state.attack_option(g, o) if getattr(o, "resisting", False) else None
        if option is not None:
            state.attack(g, o, *option)
        else:
            _step(state, g, p)
        return True
    if distance(g.pos, crime.pos) > 1:
        _step(state, g, crime.pos)
        return True
    crime.searched += 1                              # tới nơi mà không thấy ai: dò quanh một lúc
    if crime.searched >= cfg(state)["search_turns"]:
        close(state, crime, "lost")
        return False
    state.wander(g)
    return True


def close(state, crime: Crime, why: str) -> None:
    """Khép vụ. Người chơi chạy thoát (lost / fled) thì bị truy nã ở vùng này."""
    if crime.status == "closed":
        return
    crime.status = "closed"
    for x in crime.reporters + crime.guards:
        _done(x)
        x.pointed = x.shouted_stop = x.shouted_arrest = False
    if crime.by_player and why in ("lost", "fled", "resisted"):
        mark_wanted(state, crime.region, crime.text, crime.severity)


def mark_wanted(state, region: str, text: str, severity: int) -> None:
    w = wanted(state)
    old = w.get(region)
    until = today(state) + cfg(state)["wanted_days"] * max(1, severity)
    if old is None or old["until"] < until:
        w[region] = {"until": until, "text": text, "severity": max(severity, old["severity"] if old else 0)}
    if region == state.region_id:
        state.log(_line(state, "wanted", state.player, region=state.data.regions[region]["name"]))


def is_wanted(state, region: str | None = None) -> bool:
    w = wanted(state).get(region or state.region_id)
    return bool(w) and w["until"] >= today(state)


def zone_turn(state) -> None:
    """Đầu lượt: đang bị truy nã ở vùng này mà lính canh thấy bạn thì họ tới bắt."""
    if not is_wanted(state) or not state.player.active:
        return
    w = wanted(state)[state.region_id]
    for g in _guards(state):
        if busy(g) or state.hostile(g):
            continue
        if _sees(state, g, state.player.pos):
            c = Crime(len(crimes(state)) + 1, "wanted", w["text"], state.player.pos, state.region_id, state.turn,
                      w["severity"], True, None, "investigating")
            crimes(state).append(c)
            _respond(state, g, c)
            _say(state, g, _line(state, "recognize", g))
            return


def leave_zone(state) -> None:
    """Rời vùng khi còn vụ chưa xong mà người chơi là kẻ phạm tội: bị truy nã ở vùng đó."""
    for c in crimes(state):
        if c.status != "closed" and c.region == state.region_id:
            if c.by_player:
                close(state, c, "fled")
            else:
                close(state, c, "gone")
    state.crimes = []
    state.pending_arrest = None


def new_day(state) -> None:
    day = today(state)
    for rid in [r for r, w in wanted(state).items() if w["until"] < day]:
        del wanted(state)[rid]


def investigating_player(state) -> bool:
    """Có vụ của người chơi đang được báo hay điều tra (Sống qua ngày không được)."""
    return any(c.status != "closed" and c.by_player for c in crimes(state))


# --- bị bắt -----------------------------------------------------------------------------------------

def fine(state, guard=None) -> int:
    c = _arrest_crime(state, guard)
    sev = c.severity if c else 1
    return max(1, round(cfg(state)["fine_per_severity"] * sev * era(state).get("fine_mult", 1.0)))


def bribe_cost(state, guard=None) -> int:
    return max(1, round(fine(state, guard) * cfg(state)["bribe_cost"]))


def punishment(state, guard=None) -> tuple[str, int]:
    """(cách chịu tội, số): ("roi", số roi) hoặc ("tu", số ngày ngồi tù) theo thời kỳ."""
    c = _arrest_crime(state, guard)
    sev = c.severity if c else 1
    e = era(state)
    if e.get("punish") == "roi":
        return "roi", cfg(state)["lashes_per_severity"] * sev
    return "tu", cfg(state)["jail_days_per_severity"] * sev


def _arrest_crime(state, guard=None) -> Crime | None:
    g = guard or getattr(state, "pending_arrest", None)
    return by_id(state, getattr(g, "responding", 0)) if g is not None else None


def options(state) -> list[tuple[str, str, bool]]:
    """Các lựa chọn khi bị bắt: (khoá, chữ, làm được không)."""
    e = era(state)
    f, b = fine(state), bribe_cost(state)
    how, n = punishment(state)
    pun = f"chịu {n} roi giữa đình" if how == "roi" else f"ngồi {e['jail']} {n} ngày"
    return [("fine", f"Nộp phạt {f} quan tiền", state.scrap >= f),
            ("bribe", f"Đút lót {b} quan tiền cho {e['address']} (tung Thuyết phục)", state.scrap >= b and e.get("bribe", 0) > 0),
            ("submit", f"Chịu tội: {pun}", True),
            ("resist", "Chống lại, bỏ chạy", True)]


def resolve_arrest(state, choice: str) -> bool:
    """Người chơi chọn cách xử khi bị bắt (`GameState.command("arrest", choice)`)."""
    g = getattr(state, "pending_arrest", None)
    if g is None:
        return False
    crime = _arrest_crime(state, g)
    e = era(state)
    allowed = {k for k, _, ok in options(state) if ok}
    if choice not in allowed:
        state.log("Không làm vậy được." if choice in ("fine", "bribe") else f"Không có cách '{choice}'.")
        return False
    state.pending_arrest = None
    if choice == "fine" and state.scrap >= fine(state, g):
        n = fine(state, g)
        state.scrap -= n
        state.log(_line(state, "paid", g, n=n))
        _settle(state, crime)
        return True
    if choice == "bribe" and state.scrap >= bribe_cost(state, g) and e.get("bribe", 0) > 0:
        n = bribe_cost(state, g)
        state.scrap -= n
        rng = random.Random(f"{state.world.seed}:{state.turn}:bribe")
        ok = rng.random() < e["bribe"] and state.skill_roll("persuade")
        if ok:
            state.log(_line(state, "bribed", g, n=n))
            _settle(state, crime)
        else:
            state.log(_line(state, "bribe_failed", g, n=n))
            state.pending_arrest = g                  # vẫn bị giữ, phải chọn lại
        return True
    if choice == "submit":
        how, n = punishment(state, g)
        if how == "roi":
            c = state.player.character
            hurt = min(c.health - 1, max(1, n // cfg(state)["lashes_per_health"]))
            c.health -= max(0, hurt)
            state.log(_line(state, "lashed", g, n=n))
        else:
            state.log(_line(state, "jailed", g, n=n, jail=e["jail"]))
            jail(state, n)
        _settle(state, crime)
        return True
    # chống lại (resist): lính canh và cả xóm coi bạn là kẻ thù, bị truy nã
    g.grudge = True
    g.last_seen_player = state.player.pos
    from game import camps
    camp = camps.camp_of(state, g)
    if camp is not None:
        camp.angry, camp.alarmed, camp.last_threat = True, True, state.turn
    _say(state, g, _line(state, "resist", g))
    if crime is not None:
        close(state, crime, "resisted")
    else:
        mark_wanted(state, state.region_id, "chống người thi hành công vụ", 2)
    return True


def _settle(state, crime: Crime | None) -> None:
    """Đã chịu phạt: vụ khép lại, hết bị truy nã ở vùng này, người trong xóm bớt giận."""
    if crime is not None:
        close(state, crime, "settled")
    wanted(state).pop(state.region_id, None)
    for e in state.enemies:
        if getattr(e, "grudge", False) and getattr(e, "camp", "") == state.region_id:
            e.grudge = False


def jail(state, days: int) -> None:
    """Ngồi tù `days` ngày: thời gian trôi như Sống qua ngày, không gặp chuyện gì."""
    from game import rest
    state.__dict__["_jailed"] = True
    try:
        rest.live(state, days, quiet=True)
    finally:
        state.__dict__["_jailed"] = False


# --- NPC phạm tội ------------------------------------------------------------------------------------

def npc_attack(state, attacker, defender) -> None:
    """NPC đánh người thường (cướp, ẩu đả...): người thấy thì đi báo quan."""
    if attacker.is_player or attacker in state.allies or not _person(defender) or defender.is_player:
        return
    if is_guard(attacker) or busy(attacker) or "soldier" in attacker.tags or not _person(attacker):
        return
    if not (getattr(defender, "camp", "") or defender.attitude == "neutral"):
        return
    done = attacker.__dict__.setdefault("crimes_on", [])
    if id(defender) in done:
        return
    done.append(id(defender))
    commit(state, "npc_attack", f"đánh {defender.name}", attacker.pos, offender=attacker, victim=defender)
