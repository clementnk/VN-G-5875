"""Các hàm trợ giúp chung cho tương tác nhân vật, khu vực và đồ vật (dùng bởi pixel_world & modals)."""

from __future__ import annotations

from game import areas, camps
from game.ui.widgets import Btn, Card
from game.world_map import distance

ROLE_NAMES = {camps.MERCHANT: "người buôn", camps.GUARD: "lính canh", camps.RESIDENT: "dân trong xóm",
              camps.TAVERN: "người làm quán"}


# --- các khu (dùng cho bản đồ khu vực & kiểm thử) ----------------------------------------------

def area_cards(app) -> list[Card]:
    st = app.state
    here = areas.current(st)
    out = []
    for a in areas.areas(st):
        if a.blocked:
            out.append(Card(a.name, ["Không có lối đặt chân."], enabled=False))
            continue
        ppl = areas.people(st, a)
        lines = []
        if a.features:
            text = ", ".join(a.features)
            lines.append((text[:1].upper() + text[1:], "item"))
        seen_foes = [e for e in ppl if e.active and st.hostile(e) and (e.pos in st.visible or e.last_seen_player)]
        others = [e for e in ppl if e not in seen_foes and e not in st.allies]
        if others:
            lines.append((_crowd(st, others), "muted"))
        if seen_foes:
            lines.append((f"Có {len(seen_foes)} kẻ thù!", "bad"))
        if a.index == here.index:
            out.append(Card(a.name, lines or ["Vắng người."], selected=True, badge="bạn ở đây", badge_col="accent"))
            continue
        turns = areas.travel_turns(st, here, a)
        minutes = turns * st.data.rules["world"]["minutes_per_turn"]
        risk = areas.ambush_chance(st, a)
        badge = f"{minutes} phút"
        if risk >= 0.15:
            badge += " · nguy hiểm"
        out.append(Card(a.name, lines or ["Vắng người."], app.act(lambda i=a.index: areas.enter(st, i)),
                        badge=badge, badge_col="bad" if risk >= 0.15 else "muted",
                        accent="bad" if seen_foes else ""))
    return out


def _crowd(st, people) -> str:
    kinds: dict[str, int] = {}
    for e in people:
        key = ROLE_NAMES.get(getattr(e, "role", ""), "") or (
            "người" if "human" in e.tags else "thú")
        kinds[key] = kinds.get(key, 0) + 1
    parts = [f"{n} {k}" for k, n in sorted(kinds.items(), key=lambda kv: -kv[1])]
    return ", ".join(parts)


# --- người ---------------------------------------------------------------------------------------

def person_tag(st, e) -> tuple[str, str]:
    if e in st.allies:
        return ("đồng đội" if e.companion else "đang hộ tống"), "good"
    if e.dying:
        return "đang hấp hối", "bad"
    role = ROLE_NAMES.get(getattr(e, "role", ""), "")
    if st.hostile(e):
        return ("thù địch" + (f" · {role}" if role else "")), "bad"
    if e.attitude == "friendly":
        return "biết ơn bạn", "good"
    if getattr(e, "famous", ""):
        return "người nổi tiếng", "quest"
    if getattr(e, "worker", ""):
        return "người làm của bạn", "good"
    return (role or ("trung lập" if not e.faction else st.faction_name(e.faction))), "muted"


def person_lines(st, e, full: bool = False) -> list[tuple[str, str]]:
    c = e.character
    lines = []
    from game import rumors
    doing = rumors.activity(st, e) if "human" in e.tags else ""
    hp = f"Máu {c.health}/{c.health_max}"
    if e.dying:
        hp = f"Còn chừng {e.dying} lượt nữa là tắt thở"
    seen = "" if e.pos in st.visible else " · khuất tầm nhìn"
    lines.append((f"{hp} · {areas.band_text(st, e)}{seen}" + (f" · {doing}" if doing else ""), "muted"))
    if full or st.hostile(e):
        gear = ", ".join(g.name for g in (c.weapon, c.armor, c.shield) if g is not None)
        lines.append((f"Trang bị: {gear or 'không có'}", "muted"))
    if full:
        if getattr(e, "famous", ""):
            from game.famous import describe
            lines.append((describe(st, e), "text"))
        if e.faction:
            lines.append((f"Thuộc {st.faction_name(e.faction)}.", "muted"))
        if getattr(e, "exile", ""):
            from game import politics
            lines.append((politics.describe(st, e), "text"))
        from game import ranking
        rank = ranking.label(st, e)
        if rank:
            lines.append((rank, "warn"))
        if c.wounds:
            from game import wounds as wr
            names = ", ".join(wr.describe(st.data, w) for w in c.wounds[-3:])
            lines.append((f"Vết thương: {names}", "bad"))
        mood = "đã thấy bạn" if e.last_seen_player is not None else "chưa để ý tới bạn"
        if st.hostile(e):
            lines.append((f"Kẻ thù, {mood}.", "bad"))
    return lines


def talk_label(st, e) -> str:
    from game import tavern
    if st.hostile(e):
        return "Thuyết phục thôi đánh"
    if getattr(e, "role", "") == camps.MERCHANT:
        return "Mua bán"
    if tavern.is_staff(e):
        return "Bảng nhiệm vụ"
    if tavern.is_rescue(st, e):
        return f"Đưa {e.name} về"
    return "Nói chuyện"


def can_talk(st, e) -> bool:
    from game import tavern
    return "human" in e.tags and "feral" not in e.tags and e.active and (not e.quest or tavern.is_rescue(st, e))


def do_talk(app, e) -> None:
    st = app.state
    if not e.active:
        return
    if areas.approach_actor(st, e, 1) and e.active:
        st.command("talk", e.pos)


def attack_btns(app, e) -> list[Btn]:
    """Cơ chế Kingdom Two Crowns: người chơi KHÔNG tự đánh, chỉ ra lệnh cho hộ vệ tấn công."""
    from game.ui import modals
    st = app.state
    hostile = st.hostile(e)
    guards = st.companions()
    verb = "Ra lệnh hộ vệ đánh" if hostile else "Ra lệnh đánh"

    def order_hit():
        if hostile:
            return app.act(lambda: areas.command_attack(st, e))
        return lambda: app.modal(modals.confirm_attack(e))

    return [Btn(verb, order_hit(), bool(guards), "" if guards else "Cần thuê hộ vệ mới tấn công được",
                kind="danger" if hostile else "")]


def person_btns(app, e) -> list[Btn]:
    from game import companions as comp, currency
    from game.ui import modals
    st = app.state
    btns = []
    if e.dying:
        btns.append(Btn("Cứu", app.act(lambda: areas.approach(st, e.pos, 1) and st.command("spare", e.pos)),
                        kind="primary"))
        return btns
    if e in st.allies:
        if e.companion:
            btns.append(Btn("Nâng cấp & Ra lệnh", lambda: app.go("team")))
        return btns
    if comp.can_hire_guard(st, e):
        cost = comp.hire_cost(st, e)
        limit = st.data.settlements["max_companions"]
        ok = len(st.companions()) < limit and st.scrap >= cost
        note = "" if ok else (f"Đã đủ {limit} hộ vệ" if len(st.companions()) >= limit else f"Cần {currency.fmt(cost, True)}")
        btns.append(Btn(f"Thuê hộ vệ ({currency.fmt(cost, True)})", app.act(lambda e=e: st.command("hire", e)),
                        ok, note, kind="primary" if ok else ""))
    if can_talk(st, e):
        btns.append(Btn(talk_label(st, e), app.act(lambda: do_talk(app, e)),
                        kind="primary" if (not st.hostile(e) and not comp.can_hire_guard(st, e)) else ""))
    btns += attack_btns(app, e)
    btns.append(Btn("Chi tiết", lambda: app.modal(modals.person(e))))
    return btns


def _flee(st) -> None:
    here = areas.current(st)
    options = [a for a in areas.areas(st) if not a.blocked and a.index != here.index]
    if not options:
        st.log("Không còn đường nào để chạy!")
        return
    foes = areas.foes(st)
    best = max(options, key=lambda a: (min((distance(a.anchor, e.pos) for e in foes), default=99),
                                       -areas.steps_between(here, a)))
    areas.enter(st, best.index)


# --- đồ vật & sự kiện trong khu ----------------------------------------------------------------

def _entry_label(entry) -> str:
    from game import currency
    from game.loot import gear_label
    kind, ref = entry
    if kind == "gear":
        return gear_label(ref)
    if kind == "scrap":
        return currency.fmt(ref)
    return ref.name


def _board(st, v) -> None:
    if areas.approach(st, v.pos, 1):
        st.command("interact")


def _clue_here(st, here):
    for q in st.investigations():
        if q.region != st.region_id:
            continue
        for c in q.case.clues:
            if c.pos and not c.found and here.contains(c.pos):
                return c.pos
    return None


def _haunt_here(st, here):
    for q in st.investigations():
        if q.case.kind == "spirit" and q.region == st.region_id and q.anchor is not None and here.contains(q.anchor):
            return q
    return None


def _ritual(app, anchor) -> None:
    from game.ui import modals
    st = app.state
    if not areas.approach(st, anchor, 1):
        app.after()
        return
    app.modal(modals.ritual)
