"""Màn Gia đình, Khu định cư và Đồng đội (gộp trong ngăn kéo Đoàn & Trại kiểu Kingdom)."""

from __future__ import annotations

from game.loot import gear_label
from game.ui.widgets import Btn, Buttons, Gap, H, KV, P, Page, Row


def _n(fn, *args):
    return lambda: fn(*args)


# --- gia đình ---------------------------------------------------------------------------------

def family(app) -> Page:
    from game import family as fam_mod
    st = app.state
    if not st.world:
        return Page("Gia đình", [P("Chỉ có trong thế giới mở.", "muted")])
    fam = fam_mod.get(st)
    home = st.data.regions.get(fam.home, {}).get("name", "?")
    pg = Page("Gia đình, dòng tộc", subtitle=f"Họ {fam.surname} · đời thứ {fam.generation} · quê nhà {home}")
    pg.add(H("Vợ chồng"))
    sp = fam_mod.spouses(st)
    if not sp:
        pg.add(P("Chưa lập gia đình.", "muted"))
    for k in sp:
        role = "Vợ lẽ" if k.role == "concubine" else "Vợ" if k.sex == "female" else "Chồng"
        pg.add(Row(f"{role}: {k.name}", [(f"{fam_mod.age(st, k)} tuổi · {k.note}", "muted")]))
    why = fam_mod.can_marry(st)
    pg.add(Buttons([Btn("Nhờ bà mối se duyên", lambda: app.modal(_matchmaker), not why, why)]))
    if fam.due_day:
        pg.add(P("Trong nhà đang có người mang thai.", "good"))
    pg.add(H("Con cái"))
    kids = fam_mod.children(st)
    if not kids:
        pg.add(P("Chưa có con.", "muted"))
    schools = list(fam_mod.schools(st).items())
    for k in kids:
        school = ", ".join(f"{fam_mod.schools(st)[s]['name']} {n}" for s, n in k.schooling.items()) or "chưa đi học"
        heir = fam.heir == k.id
        btns = [Btn(f"Học {s['name']} ({s['cost']} quan)", app.act(_n(lambda kid, sid: st.log(fam_mod.educate(st, kid, sid)),
                                                                       k.id, sid)), st.scrap >= s["cost"])
                for sid, s in schools]
        if k in fam_mod.heirs(st) and not heir:
            btns.append(Btn("Chọn nối dõi", app.act(_n(lambda kid: st.log(fam_mod.choose_heir(st, kid)), k.id))))
        pg.add(Row(f"{k.note.capitalize()}: {k.name}", [(f"{fam_mod.age(st, k)} tuổi · {school}", "muted")], btns,
                   tag="★ nối dõi" if heir else "", tag_col="warn"))
    return pg


def _matchmaker(app) -> Page:
    from game import family as fam_mod
    st = app.state
    pg = Page("Bà mối giới thiệu", width=700)
    why = fam_mod.can_marry(st)
    if why:
        pg.add(P(why, "bad"))
        return pg
    cands = st.__dict__.setdefault("_match_cands", {}).get(st.climate.day)
    if cands is None:
        cands = fam_mod.candidates(st)
        st._match_cands = {st.climate.day: cands}
    for c in cands:
        def wed(c=c):
            app.close_modal()
            fam_mod.marry(st, c)
            st._match_cands = {}
            app.after()
        cost = fam_mod.dowry(st, c)
        pg.add(Row(f"{c['name']}, {c['age']} tuổi", [(c["note"], "muted")],
                   [Btn(f"Cưới (lễ {cost} quan)", wed, st.scrap >= cost, kind="primary")]))
    return pg


# --- định cư ---------------------------------------------------------------------------------

def settlement(app) -> Page:
    from game import settlement as st_mod
    st = app.state
    r = st.data.settlements
    if not st.world:
        return Page("Khu định cư", [P("Chỉ lập được khu định cư trong thế giới mở.", "muted")])
    s = st.settlement_here()
    settle = lambda *a: app.act(lambda: st.command("settle", *a))
    if s is None:
        pg = Page("Khu định cư", subtitle=f"Vùng {st.region['name']} chưa có khu định cư của bạn.")
        pg.add(P(f"Dựng trại ngay khu đang đứng tốn {r['found_cost']} quan tiền (đang có {st.scrap}), mất 1 lượt. "
                 f"{r['start_settlers']} người sẽ tới ở. Khu định cư: {len(st.settlements)}/{r['max_settlements']}."),
               Buttons([Btn("Dựng trại ở đây", app.act(lambda: st.command("found")), st.scrap >= r["found_cost"],
                            kind="primary")]))
        if st.settlements:
            pg.add(H("Khu định cư ở vùng khác"))
            for other in st.settlements:
                pg.add(Row(other.name, [(f"ở {st.data.regions[other.region]['name']} · {other.population} người · "
                                         f"{other.food} thức ăn · {other.materials} vật liệu", "muted")]))
        return pg
    cap, bed = st_mod.storage(st.data, s), st_mod.beds(st.data, s)
    pg = Page(s.name, subtitle=f"Dân {s.population}/{bed} · thức ăn {s.food}/{cap} · vật liệu {s.materials}/{cap} · "
                               f"phòng thủ {s.defense}")
    pg.add(P(f"Mỗi người ăn {r['food_per_person']} thức ăn/ngày. Dư {r['growth_food_per_person']} phần/người và còn chỗ ở "
             f"thì có người mới tới. Thiếu ăn thì có người bỏ đi.", "muted"))
    pg.add(H("Người dân"))
    for i, p in enumerate(s.settlers):
        job = r["jobs"][p.job]
        skill = f"{st.data.skills[job['skill']]['name']} {p.skills.get(job['skill'], 0)}" if job["skill"] else ""
        pg.add(Row(p.name, [(f"đang làm: {job['name']}" + (f" · {skill}" if skill else ""), "muted")],
                   [Btn("Đổi việc", settle("job", i)), Btn("Rủ đi theo", settle("recruit", i))]))
    pg.add(H("Xây dựng", note="tốn vật liệu"))
    for kind in ("beds", "storage", "walls"):
        u = r["upgrades"][kind]
        lv = s.levels[kind]
        full = lv >= u["max"]
        pg.add(Row(f"{u['name']} {lv}/{u['max']}", [(u["text"], "muted")],
                   [Btn("Tối đa" if full else f"Xây ({u['cost']} vật liệu)", settle("upgrade", kind),
                        not full and s.materials >= u["cost"])]))
    pg.add(H("Kho"))
    pg.add(Buttons([Btn(f"Gửi 5 quan tiền (có {st.scrap})", settle("deposit", 5), st.scrap >= 5),
                    Btn("Rút 5 vật liệu", settle("withdraw", 5), s.materials >= 5),
                    Btn("Gửi đồ ăn", settle("food"))]))
    comps = st.companions()
    pg.add(H("Đồng đội", note=f"{len(comps)}/{r['max_companions']}"))
    for a in comps:
        pg.add(P(f"{a.name}: máu {a.character.health}/{a.character.health_max}"))
    if comps:
        pg.add(Buttons([Btn("Để đồng đội ở lại khu định cư", settle("dismiss"))]))
    if s.history:
        pg.add(H("Gần đây"))
        for h in s.history[-6:]:
            pg.add(P(h, "muted"))
    return pg


# --- đồng đội -------------------------------------------------------------------------------

def give_options(st) -> list[tuple[str, object, str]]:
    out = [("gear", i, gear_label(g)) for i, g in enumerate(st.inventory)]
    out += [("item", iid, f"{st.item_def(iid)['name']} (còn {n})") for iid, n in sorted(st.supplies.items())
            if n > 0 and st.item_def(iid).get("kind") not in ("quest", "prewar")]
    return out


def take_options(st, a) -> list[tuple[str, object, str]]:
    m = a.mind
    out = [("gear", i, gear_label(g)) for i, g in enumerate(m.inventory)]
    out += [("item", iid, f"{st.item_def(iid)['name']} (có {n})") for iid, n in sorted(m.supplies.items()) if n > 0]
    if m.scrap:
        out.append(("scrap", 0, f"{m.scrap} quan tiền"))
    return out


def team(app) -> Page:
    from game import areas, companions as comp
    from game.progression import ATTR_SHORT, xp_for_level
    st = app.state
    members = st.companions()
    limit = st.data.settlements["max_companions"]
    pg = Page("Đoàn hộ vệ", subtitle=f"Hộ vệ: {len(members)}/{limit} · Tiền hiện có: {st.scrap} quan · Bạn không tự đánh, hộ vệ chiến đấu và bảo vệ bạn.")
    if not members:
        pg.add(P("Bạn chưa có hộ vệ nào đi theo! Hãy đi lại gần dân làng / người qua đường trên đường đi và nhấn [E] để thuê hộ vệ bảo vệ mình, hoặc rủ người ở Khu định cư.", "warn"))
    else:
        index = max(0, min(app.params.get("i", 0), len(members) - 1))
        a = members[index]
        m, c = a.mind, a.character
        pg.add(Buttons([
            Btn(f"{t.name} ({comp.tier_name(t)})", (lambda i=i: app.go("team", i=i)), selected=i == index)
            for i, t in enumerate(members)
        ]))
        tier = comp.tier_of(a)
        role_lbl = comp.ROLE_CLASS_NAMES.get(comp.role_class_of(a), "Cận chiến")
        atk_b = comp.attack_bonus(st, a)
        rows = [
            ("Bậc & Vai trò", f"★ {comp.tier_name(a)} (Bậc {tier}/4) · {role_lbl} · +{atk_b} xúc xắc đánh", "item"),
        ]
        if m is not None:
            about = "; ".join(st.data.companions["traits"][t]["about"] for t in m.traits)
            rows += [("Tính cách", f"{comp.trait_names(st, m)} ({about})"),
                     ("Thái độ với bạn", f"{comp.affinity_word(st, m)} ({m.affinity:+d})", "good" if m.affinity >= 10 else "bad"),
                     ("Tinh thần", f"{comp.courage_word(m)} ({m.courage})", "bad" if m.fleeing or m.courage < 40 else "text"),
                     ("Cấp độ", f"{m.level} (XP {m.xp}/{xp_for_level(st.data, m.level + 1)})")]
        rows += [("Máu / Resolve", f"{c.health}/{c.health_max} · {c.resolve}/{c.resolve_max}"),
                 ("Chỉ số", "  ".join(f"{ATTR_SHORT[k]} {c.effective_attribute(k)}" for k in st.data.rules["attributes"])),
                 ("Kỹ năng", ", ".join(f"{st.data.skills[k]['name']} {v}" for k, v in c.skills.items() if v > 0) or "chưa có"),
                 ("Trang bị", ", ".join(g.name for g in (c.weapon, c.armor, c.shield) if g is not None) or "tay không")]
        if m is not None:
            stuff = [gear_label(g) for g in m.inventory] + [f"{st.item_def(i)['name']} ×{n}" for i, n in m.supplies.items() if n > 0]
            if m.scrap:
                stuff.append(f"{m.scrap} quan tiền")
            rows.append(("Túi riêng", ", ".join(stuff) or "trống"))
        pg.add(KV(rows, 140))

        if m is not None:
            pg.add(H("Nâng cấp hộ vệ", note=f"đang có {st.scrap} quan tiền"))
            for kind, info in comp.UPGRADE_INFO.items():
                lv = comp.upgrade_level(a, kind)
                cost = comp.upgrade_cost(a, kind)
                why = comp.upgrade_block_reason(st, a, kind)
                btn_lbl = "Tối đa" if cost is None else f"Nâng cấp ({cost} quan)"
                pg.add(Row(
                    f"{info['name']} · Cấp {lv}/5",
                    [(info["desc"], "muted")],
                    [Btn(btn_lbl, app.act(_n(lambda idx, k: st.command("upgrade_companion", idx, k), index, kind)),
                         not why, why, kind="primary" if not why else "")],
                ))
            # Thăng bậc hộ vệ (Bậc 1 -> 4, đổi ngoại hình & cộng xúc xắc đánh!)
            p_cost = comp.upgrade_cost(a, "promote")
            p_why = comp.upgrade_block_reason(st, a, "promote")
            next_tier = comp.TIER_NAMES.get(tier + 1, "Tối đa")
            p_btn = "Đã bậc tối đa" if p_cost is None else f"Thăng lên {next_tier} ({p_cost} quan)"
            pg.add(Row(
                f"★ Thăng bậc hộ vệ · Hiện tại: {comp.tier_name(a)} ({tier}/4)",
                [("Mỗi bậc cộng +1 xúc xắc tấn công, rèn giáp/vũ khí tinh xảo và đổi tạo hình hộ vệ.", "item")],
                [Btn(p_btn, app.act(_n(lambda idx: st.command("upgrade_companion", idx, "promote"), index)),
                     not p_why, p_why, kind="primary" if not p_why else "")],
            ))
            # Băng bó, đổi vai Cận chiến/Xạ thủ, cho nghỉ
            h_why = comp.upgrade_block_reason(st, a, "heal")
            sw_why = comp.upgrade_block_reason(st, a, "switch_role")
            other_role = "Xạ thủ" if comp.role_class_of(a) == "vanguard" else "Cận chiến"
            pg.add(Buttons([
                Btn(f"Băng bó +4 HP ({comp.HEAL_COST} quan)",
                    app.act(_n(lambda idx: st.command("upgrade_companion", idx, "heal"), index)),
                    not h_why, h_why),
                Btn(f"Đổi vai → {other_role} ({comp.SWITCH_ROLE_COST} quan)",
                    app.act(_n(lambda idx: st.command("upgrade_companion", idx, "switch_role"), index)),
                    not sw_why, sw_why),
                Btn("Cho nghỉ việc",
                    app.act(_n(lambda idx: st.command("dismiss_companion", idx), index)),
                    kind="danger"),
            ]))

            pg.add(H("Ra lệnh chiến đấu"))
            pg.add(Buttons([Btn(name, app.act(_n(lambda k: st.command("order", index, k), key)), selected=m.order == key)
                            for key, name in comp.ORDERS.items()]))
            pg.add(H("Đưa trang bị & vật phẩm cho hộ vệ"))
            give = give_options(st)
            if not give:
                pg.add(P("Bạn không có gì để đưa.", "muted"))
            pg.add(Buttons([Btn(label, app.act(_n(lambda k, r: st.command("give", index, k, r), kind, ref)))
                            for kind, ref, label in give[:30]]))
            pg.add(H("Lấy đồ của hộ vệ"))
            take = take_options(st, a)
            if not take:
                pg.add(P("Túi của họ trống.", "muted"))
            pg.add(Buttons([Btn(label, app.act(_n(lambda k, r: st.command("take_back", index, k, r), kind, ref)))
                            for kind, ref, label in take[:30]]))

    # Danh sách nhanh người có thể thuê ngay tại khu vực đang đứng
    if st.world and len(members) < limit and not areas.in_combat(st):
        here = areas.current(st)
        cands = [e for e in areas.people(st, here) if comp.can_hire_guard(st, e)]
        if cands:
            pg.add(H("Có thể thuê làm hộ vệ ở quanh đây", note=f"còn {limit - len(members)} chỗ"))
            for e in cands[:6]:
                cost = comp.hire_cost(st, e)
                ok = st.scrap >= cost
                pg.add(Row(
                    e.name,
                    [(f"Máu {e.character.health}/{e.character.health_max} · Vũ khí: {e.character.active_weapon().name}", "muted")],
                    [Btn(f"Thuê hộ vệ ({cost} quan)", app.act(lambda e=e: st.command("hire", e)),
                         ok, "" if ok else f"Cần {cost} quan", kind="primary" if ok else "")],
                ))
    return pg
