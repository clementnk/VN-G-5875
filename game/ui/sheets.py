"""Màn Nhân vật (tiêu điểm), Túi đồ (cầm, mặc, dùng, xem kỹ, phân rã), Chế tạo, Sức khỏe."""

from __future__ import annotations

from game.gear import Weapon
from game.loot import gear_label
from game.progression import (ATTR_SHORT, attribute_block, next_rank, skill_block, talent_block, talent_rank,
                              xp_for_level)
from game.ui.widgets import Btn, Buttons, Gap, H, KV, P, Page, Row

TABS = (("attribute", "Chỉ số"), ("skill", "Kỹ năng"), ("talent", "Talent"))


def _tabs(app, current: str) -> Buttons:
    return Buttons([Btn(name, (lambda k=key: app.go("bag", tab="char", sub=k)), selected=key == current)
                    for key, name in TABS])


def character(app) -> Page:
    from game import aging
    from game.sex import label as sex_label
    st = app.state
    c = st.player.character
    tab = app.params.get("sub", "attribute")
    if tab not in ("attribute", "skill", "talent"):
        tab = "attribute"
    pg = Page("Nhân vật", subtitle=f"{c.name} · {sex_label(st.data, getattr(c, 'sex', ''))} · {st.background_name}")
    info = [("Cấp", f"{c.level} (XP {c.xp}/{xp_for_level(st.data, c.level + 1)})"),
            ("Máu", f"{c.health}/{c.health_max}"), ("Resolve", f"{c.resolve}/{c.resolve_max}"),
            ("Xúc xắc giáp", str(c.armor_dice)),
            ("Điểm chưa dùng", f"{c.attribute_points} chỉ số · {c.skill_points} kỹ năng · {c.talent_points} talent",
             "good" if c.attribute_points + c.skill_points + c.talent_points else "text")]
    if st.world and getattr(c, "birth", None):
        info.insert(0, ("Tuổi", f"{aging.age_of(st)} ({aging.band(st.data, aging.age_of(st))['name']})"))
    if c.addictions:
        info.append(("Nghiện", ", ".join(a.item_name for a in c.addictions.values()), "bad"))
    pg.add(KV(info), Gap(6), _tabs(app, tab))
    data = st.data
    spend = lambda kind, key: app.act(lambda: st.command("spend", kind, key))
    if tab == "attribute":
        cap = data.rules["items"]["permanent_attribute_max"]
        for a in data.rules["attributes"]:
            base, now = c.base_attribute(a), c.effective_attribute(a)
            block = attribute_block(c, a)
            note = f"hiện tại {now}" if now != base else ""
            pg.add(Row(f"{ATTR_SHORT.get(a, a)}  {c.attributes[a]}/{cap}", [(note, "bad" if now < base else "good")] if note else [],
                       [Btn("+1", spend("attribute", a), block is None, block or "")]))
        pg.add(P("STR, AGI cộng vào máu tối đa; WITS, EMP cộng vào Resolve tối đa. Talent cần chỉ số đủ cao mới mở được.",
                 "muted"))
    elif tab == "skill":
        cap = data.rules["items"]["permanent_skill_max"]
        for sid, sk in data.skills.items():
            block = skill_block(c, sid)
            pg.add(Row(f"{sk['name']}  {c.skills.get(sid, 0)}/{cap}",
                       [(f"dựa vào {ATTR_SHORT[sk['attribute']]} · tung {c.effective_skill(sid)} xúc xắc"
                         + (f" · {sk['description']}" if sk.get("description") else ""), "muted")],
                       [Btn("+1", spend("skill", sid), block is None, block or "")]))
    else:
        attrs = data.rules["attributes"]
        order = sorted(data.talents, key=lambda t: (attrs.index(data.talents[t]["attribute"]),
                                                    data.talents[t]["requires"], t))
        current = None
        for tid in order:
            t = data.talents[tid]
            if t["attribute"] != current:
                current = t["attribute"]
                pg.add(H(ATTR_SHORT[current]))
            r, total = talent_rank(c, tid), len(t["ranks"])
            nxt = next_rank(c, tid)
            block = talent_block(c, tid)
            info = nxt["description"] if nxt else t["ranks"][-1]["description"]
            req = "" if nxt is None else f"cần {ATTR_SHORT[t['attribute']]} {t['requires']}, cấp {nxt['level']}"
            pg.add(Row(f"{t['name']}  {r}/{total}", [(info, "text")] + ([(req, "muted")] if req else []),
                       [Btn("Mở" if nxt else "Đã tối đa", spend("talent", tid), block is None and nxt is not None,
                            block or "")], col="item" if r else "title"))
    return pg


# --- túi đồ --------------------------------------------------------------------------------

INV_GROUPS = (
    ("weapon", "Vũ khí"), ("armor", "Giáp và khiên"), ("ammo", "Đạn"), ("medicine", "Thuốc"),
    ("chem", "Rượu, thuốc lào, nha phiến"), ("radmed", "Thuốc giải chướng"), ("collectible", "Sách"),
    ("tool", "Dụng cụ"), ("ritual", "Đồ trừ tà"), ("prewar", "Đồ xưa"), ("other", "Khác"),
)


def gear_info(g) -> str:
    if isinstance(g, Weapon):
        band = {"melee": "cận chiến", "near": "gần", "far": "xa"}.get(g.range, g.range)
        info = f"vũ khí, sát thương {g.damage}, tầm {band}"
    else:
        info = ("khiên" if g.slot == "shield" else "giáp") + (f", trừ {g.agility_penalty} AGI" if g.agility_penalty else "")
    if g.broken:
        info += ", HỎNG"
    elif g.max_rating:
        info += f", độ bền {g.rating}/{g.max_rating}"
    return info


def _group(st, kind, ref) -> str:
    if kind == "gear":
        return "weapon" if isinstance(st.inventory[ref], Weapon) else "armor"
    k = st.item_def(ref)["kind"]
    return k if k in dict(INV_GROUPS) else "other"


def inventory(app) -> Page:
    from game import areas, currency
    st = app.state
    c = st.player.character
    fight = st.world and areas.in_combat(st)
    pg = Page("Túi đồ", subtitle=f"Túi tiền: {currency.fmt(st.scrap)} · rã trang bị đổi lấy tiền ngẫu nhiên"
                                 + (" (đang giao tranh!)" if fight else ""))
    pg.add(H("Đang dùng"))
    for label, g in (("Tay cầm", c.weapon), ("Thân", c.armor), ("Tay trái", c.shield)):
        if g is None or g.id == "fists":
            pg.add(Row(f"{label}: trống", []))
            continue
        ammo = ""
        if isinstance(g, Weapon) and g.ammo and g.ammo != "self":
            ammo = f" · còn {st.ammo_left(st.player)} viên {st.item_def(g.ammo)['name'].lower()}" if g.ammo in st.data.items else ""
        pg.add(Row(f"{label}: {gear_label(g)}", [(gear_info(g) + ammo, "muted")],
                   [Btn("Xem kỹ", lambda g=g: app.modal(examine(g)))]))
    entries = st.inventory_entries()
    if not entries:
        pg.add(P("Túi trống. Lục xác, chỗ chứa, đồ rơi để có thêm trang bị và tiền.", "muted"))
    group = None
    for kind, ref in entries:
        g = _group(st, kind, ref)
        if g != group:
            group = g
            pg.add(H(dict(INV_GROUPS)[g]))
        if kind == "gear":
            item = st.inventory[ref]
            name, lines = gear_label(item), [(gear_info(item), "muted")]
            btns = [Btn("Cầm" if isinstance(item, Weapon) else "Mặc",
                        app.act(lambda ref=ref: st.command("equip", ref)), kind="primary"),
                    Btn("Rã lấy tiền", app.act(lambda ref=ref: st.command("dismantle", ref))),
                    Btn("Xem kỹ", lambda item=item: app.modal(examine(item)))]
        else:
            d = st.item_def(ref)
            n = st.supplies[ref]
            name = d["name"] + (f" ×{n}" if n > 1 else "")
            lines = [(d.get("description", ""), "muted")]
            usable = d["kind"] not in ("material", "ammo", "tool")
            btns = [Btn("Dùng", app.act(lambda ref=ref: st.command("use", ref)), usable, kind="primary") if usable else None,
                    Btn("Xem kỹ", lambda ref=ref: app.modal(examine(ref)))]
        pg.add(Row(name, lines, btns))
    return pg


def examine(thing):
    def build(app):
        st = app.state
        exam = st.examine(thing)
        pg = Page(exam.title, width=640, subtitle=f"Bạn {st.data.examine['level_names'][exam.level]} đồ vật (dựa vào WITS).",
                  default=app.close_modal)
        for para in exam.lines:
            pg.add(P(para, "muted" if exam.level == "low" else "text"))
        return pg
    return build


# --- sức khỏe ------------------------------------------------------------------------------

def health(app) -> Page:
    from game import wounds as wr
    st = app.state
    c = st.player.character
    data = st.data
    names = wr.rules(data)["severity_names"]
    pg = Page("Sức khỏe", subtitle=f"Máu {c.health}/{c.health_max} · Resolve {c.resolve}/{c.resolve_max} · "
                                   f"chảy máu: {'!' * wr.bleeding(data, c) or 'không'}")
    todo = st.wounds_treatable()
    pg.add(H("Vết thương"))
    if not c.wounds:
        pg.add(P("Bạn không có vết thương nào.", "muted"))
    for loc in wr.rules(data)["locations"]:
        for w in [w for w in c.wounds if w.location == loc]:
            d = wr.wound_def(data, w)
            fx = wr.fx_text(data, d["fx"])
            lines = []
            if w in todo:
                missing = wr.missing_items(data, w, st.supplies)
                need = ", ".join(f"{n} {st.item_def(i)['name']}" for i, n in d["treat"]["items"].items()) or "không cần đồ"
                lines.append((f"cần: {need} · {d['treat']['turns']} lượt · độ khó {d['treat']['diff']:+d}",
                              "bad" if missing else "good"))
                btns = [Btn("Chữa", app.act(lambda i=todo.index(w): st.command("treat", i)), not missing,
                            "thiếu đồ" if missing else "", kind="primary")]
            else:
                lines.append((f"đang lành, còn {w.days_left} ngày" if w.days_left > 0 else "đang lành", "good"))
                btns = []
            if fx:
                lines.append((f"ảnh hưởng: {fx}", "muted"))
            pg.add(Row(f"{wr.location_name(data, loc).capitalize()}: {d['name']}", lines, btns,
                       tag=names[d["sev"]] + (" · chảy máu" if d["bleed"] and not w.clotted else ""),
                       tag_col="bad" if d["bleed"] and not w.clotted else "muted"))
    if c.scars:
        pg.add(H("Di chứng vĩnh viễn"))
        for s in c.scars:
            fx = wr.fx_text(data, s.fx)
            pg.add(P(f"{s.name} ({wr.location_name(data, s.location)})" + (f": {fx}" if fx else "")))
    if c.statuses or c.addictions or st.rads:
        pg.add(H("Trạng thái"))
        for s in c.statuses:
            turns = f", còn {s.turns_left} lượt" if s.turns_left is not None else ""
            pg.add(P(s.name + turns, "bad" if s.harmful else "good"))
        for a in c.addictions.values():
            pg.add(P(f"Nghiện {a.item_name}", "bad"))
        if st.rads:
            pg.add(P(f"Lam chướng ngấm trong người: {st.rads}. Uống ký ninh, thuốc sắc thường sơn để giải.", "warn"))
    meds = [(iid, n) for iid, n in sorted(st.supplies.items()) if n > 0 and st.item_def(iid)["kind"] in ("medicine", "radmed")]
    if meds:
        pg.add(H("Thuốc trong túi"))
        for iid, n in meds:
            d = st.item_def(iid)
            pg.add(Row(f"{d['name']} ×{n}", [(d.get("description", ""), "muted")],
                       [Btn("Dùng", app.act(lambda iid=iid: st.command("use", iid)), kind="primary")]))
    return pg
