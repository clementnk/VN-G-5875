"""Màn Khu vực: các mảng của vùng (bấm để đi tới), người và đồ vật trong mảng đang đứng,
giao tranh khi có kẻ địch, đường sang vùng kề bên."""

from __future__ import annotations

from game import areas, camps
from game.ui.widgets import Btn, Buttons, Card, Cards, Gap, H, P, Page, Row
from game.world_map import distance

ROLE_NAMES = {camps.MERCHANT: "người buôn", camps.GUARD: "lính canh", camps.RESIDENT: "dân trong xóm",
              camps.TAVERN: "người làm quán"}


def page(app) -> Page:
    st = app.state
    if not st.world:
        return _plain(app)
    here = areas.current(st)
    region = st.region
    owner = st.world.history.owner(st.region_id)
    sub = region["description"]
    if owner:
        sub += f" Vùng này do {st.faction_name(owner)} kiểm soát."
    pg = Page(here.name, subtitle=sub)
    if areas.in_combat(st):
        pg.add(*combat_blocks(app))
    # Đưa Người trong khu lên ngay sau Giao tranh để tương tác nhanh dưới khung cảnh pixel
    pg.add(*people_blocks(app, here))
    pg.add(H("Các khu trong vùng", note="đi ngang A/D hoặc bấm thẳng vào một khu; đi đường có thể bị phục kích"))
    pg.add(Cards(area_cards(app), cols=areas.grid(st)[0], min_h=56))
    pg.add(*things_blocks(app, here))
    pg.add(*misc_blocks(app, here))
    pg.add(*road_blocks(app))
    return pg


def _plain(app) -> Page:
    """Bản đồ vẽ tay (không có thế giới mở): chỉ có giao tranh và người quanh đây."""
    st = app.state
    pg = Page(st.map.name or "Vùng đất lạ")
    if areas.foes(st):
        pg.add(*combat_blocks(app))
    pg.add(*people_blocks(app, None))
    return pg


# --- các khu ---------------------------------------------------------------------------------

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


def can_hire(st, e) -> bool:
    """Người trung lập mời về làm thuê được (không phải người buôn, lính, người nổi tiếng...)."""
    from game.rumors import is_person
    return (e.active and is_person(e) and not st.hostile(e) and e not in st.allies and not getattr(e, "worker", "")
            and getattr(e, "role", "") not in ("merchant", "guard", "tavern") and not e.famous and not e.squad
            and not e.quest)


def do_talk(app, e) -> None:
    st = app.state
    if not e.active:
        return
    if areas.approach_actor(st, e, 1) and e.active:
        st.command("talk", e.pos)


def attack_btns(app, e, short: bool = False) -> list[Btn]:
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
    from game import companions as comp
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
        note = "" if ok else (f"Đã đủ {limit} hộ vệ" if len(st.companions()) >= limit else f"Cần {cost} quan")
        btns.append(Btn(f"Thuê hộ vệ ({cost} quan)", app.act(lambda e=e: st.command("hire", e)),
                        ok, note, kind="primary" if ok else ""))
    if can_talk(st, e):
        btns.append(Btn(talk_label(st, e), app.act(lambda: do_talk(app, e)),
                        kind="primary" if (not st.hostile(e) and not comp.can_hire_guard(st, e)) else ""))
    btns += attack_btns(app, e, short=True)
    btns.append(Btn("Chi tiết", lambda: app.modal(modals.person(e))))
    return btns


def people_blocks(app, here) -> list:
    st = app.state
    ppl = areas.people(st, here) if here is not None else [e for e in st.enemies if e.active and e.pos in st.visible]
    fighting = set(areas.foes(st)) if areas.in_combat(st) else set()
    ppl = [e for e in ppl if e not in fighting]
    out = [H("Người trong khu", note=f"{len(ppl)} người" if ppl else "")]
    if not ppl:
        out.append(P("Quanh đây vắng tanh.", "muted"))
        return out
    ppl.sort(key=lambda e: (e not in st.allies, not e.dying, getattr(e, "role", "") != camps.MERCHANT,
                            distance(st.player.pos, e.pos)))
    for e in ppl:
        tag, col = person_tag(st, e)
        out.append(Row(e.name, person_lines(st, e), person_btns(app, e), tag=tag, tag_col=col,
                       accent="bad" if st.hostile(e) else "good" if e in st.allies else ""))
    return out


# --- giao tranh -------------------------------------------------------------------------------

def combat_blocks(app) -> list:
    st = app.state
    foes = areas.foes(st)
    guards = st.companions()
    out = [H("Giao tranh!", "bad", "h2", note=f"{len(foes)} kẻ địch · {len(guards)} hộ vệ đang bảo vệ bạn")]
    if guards:
        g_txt = ", ".join(f"{g.name} ({g.character.health}/{g.character.health_max} HP)" for g in guards)
        out.append(P(f"Bạn chỉ huy từ phía sau — hộ vệ sẽ chiến đấu thay bạn: {g_txt}.", "good"))
    else:
        out.append(P("Bạn chưa có hộ vệ nào! Không thể tự tấn công — hãy bỏ chạy hoặc thuyết phục kẻ địch.", "bad"))
    for e in foes:
        tag, col = person_tag(st, e)
        btns = attack_btns(app, e)
        if can_talk(st, e):
            btns.append(Btn("Thuyết phục", app.act(lambda e=e: do_talk(app, e))))
        out.append(Row(e.name, person_lines(st, e, True), btns, tag=tag, tag_col=col, accent="bad"))
    out.append(Buttons([
        Btn("Thủ thế, chờ một lượt", app.act(lambda: st.command("wait"))),
        Btn("Dùng thuốc, đổi vũ khí", lambda: app.go("inv")),
        Btn("Bỏ chạy sang khu khác", app.act(lambda: _flee(st)), note="tung Di chuyển"),
    ]))
    out.append(Gap(6))
    return out


def _part_name(st) -> str:
    from game.combat import body_part
    return body_part(st.player.character, st.aim_part)["name"]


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


# --- đồ vật ---------------------------------------------------------------------------------

def things_blocks(app, here) -> list:
    from game.ui import modals
    st = app.state
    rows = []
    for box in areas.boxes(st, here):
        name = st.search_name(box.pos)
        status = _box_status(st, box.pos)
        rows.append(Row(name, [(status, "muted")],
                        [Btn("Lục", lambda p=box.pos: app.modal(modals.search(p)), not st.search_done(box.pos)
                             or not st.search_box(box.pos).pile.empty)]))
    for e in areas.corpses(st, here):
        box = st.search_box(e.pos)
        if box is None:
            continue
        done = st.search_done(e.pos) and box.pile.empty
        rows.append(Row(f"Xác {e.name}", [("Đã lục sạch." if done else "Còn đồ trên người.", "muted")],
                        [Btn("Lục xác", lambda p=e.pos: app.modal(modals.search(p)), not done)]))
    for p in areas.piles(st, here):
        rows.append(Row("Đồ rơi trên đất", [(st.piles[p].describe(), "muted")],
                        [Btn("Nhặt", lambda p=p: app.modal(modals.pickup(p)))]))
    for v in st.vehicles:
        if here.contains(v.pos) and v is not st.vehicle:
            rows.append(Row(v.name, [(v.fuel_text(), "muted")],
                            [Btn("Lên xe", app.act(lambda v=v: _board(st, v)))]))
    clue = _clue_here(st, here)
    if clue is not None:
        rows.append(Row("Có gì đó đáng để ý", [("Manh mối của vụ đang điều tra.", "quest")],
                        [Btn("Xem xét", app.act(lambda: areas.approach(st, clue, 1) and st.command("clue")))]))
    haunt = _haunt_here(st, here)
    if haunt is not None:
        rows.append(Row(haunt.case.place.capitalize(), [("Nơi bị ám. Làm lễ lúc đêm xuống.", "quest")],
                        [Btn("Làm lễ trừ tà", lambda: _ritual(app, haunt.anchor))]))
    rows += salvage_rows(app, here)
    if not rows:
        return []
    return [H("Đồ vật, chỗ chứa")] + rows


def _box_status(st, pos) -> str:
    box = st.search_box(pos)
    if not box.opened:
        return "Chưa lục."
    entries, revealed, need = st.search_entries(pos)
    if need:
        return "Lục dở, còn đồ chưa tìm thấy."
    if box.pile.empty:
        return "Đã lục sạch."
    return "Còn: " + ", ".join(_entry_label(e) for e in entries[:revealed]) + "."


def _entry_label(entry) -> str:
    from game.loot import gear_label
    kind, ref = entry
    if kind == "gear":
        return gear_label(ref)
    if kind == "scrap":
        return f"{ref} quan tiền"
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


_SALVAGE_CACHE: dict = {}


def salvage_spots(st, here) -> list[tuple[str, dict, tuple]]:
    """Đồ vật tháo được trong khu, gộp theo loại: (tên, công thức, ô gần nhất)."""
    from game import workshop
    key = (id(st), st.region_id, st.turn, here.index)
    hit = _SALVAGE_CACHE.get("k")
    if hit is not None and hit[0] == key:
        return hit[1]
    x0, y0, x1, y1 = here.rect
    groups: dict[str, list] = {}
    me = st.player.pos
    for x in range(x0, x1):
        for y in range(y0, y1):
            r = workshop.object_recipe(st, (x, y))
            if r is None or st.active_actor_at(x, y) is not None:
                continue
            if not any((x + dx, y + dy) in here.cells for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
                continue
            groups.setdefault(r["name"], []).append(((x, y), r))
    out = []
    for name, spots in sorted(groups.items()):
        pos, r = min(spots, key=lambda s: (distance(me, s[0]), s[0]))
        out.append((name[:1].upper() + name[1:] + (f" ({len(spots)})" if len(spots) > 1 else ""), r, pos))
    _SALVAGE_CACHE["k"] = (key, out)
    return out


def salvage_rows(app, here) -> list:
    from game import workshop
    st = app.state
    rows = []
    for name, r, pos in salvage_spots(st, here)[:8]:
        ok = workshop.way(st, r["needs"]) is not None
        btns = [Btn("Tháo lấy đồ", app.act(lambda p=pos: _salvage(st, p, False)), ok,
                    "" if ok else workshop.needs_text(st, r["needs"]))]
        if "smash" in r:
            btns.append(Btn("Đập bể", app.act(lambda p=pos: _salvage(st, p, True))))
        note = f"{r['turns']} lượt" + ("" if ok else f" · {workshop.needs_text(st, r['needs'])}")
        rows.append(Row(name, [(note, "muted")], btns))
    return rows


def _salvage(st, pos, smash: bool) -> None:
    if areas.approach(st, pos, 1):
        st.command("salvage", pos, smash)


# --- việc khác --------------------------------------------------------------------------------

def misc_blocks(app, here) -> list:
    from game import economy
    from game.ui import modals
    st = app.state
    fight = areas.in_combat(st)
    btns = [Btn("Lùng sục khu này", app.act(lambda: areas.scout(st)), not fight, "tìm chỗ chứa ẩn"),
            Btn("Phân tích dấu vết", app.act(lambda: st.command("analyze")))]
    if st.vehicle is not None:
        btns.append(Btn(f"Xuống xe ({st.vehicle.name})", app.act(lambda: st.command("interact"))))
    if economy.market(st) is not None:
        btns.append(Btn("Giá chợ trong vùng", lambda: app.modal(modals.market)))
    from game import rumors
    if rumors.heard(st):
        btns.append(Btn(f"Tin đồn về bạn ({len(rumors.heard(st))})", lambda: app.modal(modals.rumors)))
    if st.settlement_here() is not None:
        btns.append(Btn("Khu định cư của bạn", lambda: app.go("settle")))
    return [H("Việc khác"), Buttons(btns)]


def road_blocks(app) -> list:
    st = app.state
    from game.overworld import DIRECTION_NAMES
    nbs = areas.neighbors(st)
    if not nbs:
        return []
    fight = areas.in_combat(st)
    btns = []
    for d, nb in nbs:
        side = DIRECTION_NAMES[d]
        btns.append(Btn(f"{nb['name']} ({side})", app.act(lambda d=d: areas.leave(st, *d)),
                        note=f"nguy hiểm {'!' * nb['danger']}" if nb["danger"] else ""))
    out = [H("Sang vùng kề bên", note="đi bộ chừng một giờ" + (" · đang giao tranh: phải thoát được" if fight else ""))]
    out.append(Buttons(btns))
    out.append(Buttons([Btn("Đi xa: bản đồ cả nước", lambda: app.go("map"))]))
    return out
