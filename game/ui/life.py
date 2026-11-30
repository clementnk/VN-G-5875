"""Màn Gia đình, Kinh doanh (cơ sở, người làm thuê, tuyến hàng), Định cư, Đồng đội."""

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


# --- kinh doanh -----------------------------------------------------------------------------

def open_options(st) -> list[tuple[str, str, str, int]]:
    """Các loại cơ sở mở được ở vùng đang đứng: (loại, xưởng, tên, giá)."""
    from game import business, camps
    c = business.cfg(st)
    out = []
    camp = camps.here(st)
    if st.settlement_here() is not None or (camp is not None and not camp.angry):
        for kind in ("shop", "clinic", "repair", "dorm"):
            k = c["kinds"][kind]
            out.append((kind, "", k["name"], k["cost"]))
    biome = st.data.regions[st.region_id]["biome"] if st.region_id else ""
    for fid, f in sorted(st.data.economy["facilities"].items()):
        if biome in f["biomes"]:
            out.append(("factory", fid, f["name"], f["build"]))
    return out


def business(app) -> Page:
    from game import business as biz, workers
    st = app.state
    if not st.world:
        return Page("Kinh doanh", [P("Chỉ có trong thế giới mở.", "muted")])
    bid = app.params.get("b")
    if bid:
        b = biz.by_id(st, bid)
        if b is not None:
            return _business_detail(app, b)
    co = biz.get(st)
    t = biz.tier(st)
    staff = workers.all_workers(st)
    homeless = sum(1 for x in staff if not x.home)
    pg = Page("Kinh doanh", subtitle=f"{co.name or 'Chưa có cơ sở nào'}" + (f" · {t['name']}" if t else "")
              + f" · tài sản {biz.value(st):.0f} quan tiền · {len(staff)} người làm, lương {sum(x.wage for x in staff)} quan/ngày"
              + (f" · {homeless} người chưa có chỗ ở!" if homeless else ""))
    pg.add(H("Cơ sở của bạn"))
    if not co.businesses:
        pg.add(P("Mở cửa hàng, phòng khám, tiệm sửa đồ ở một xóm, hoặc xây xưởng đúng địa hình.", "muted"))
    for b in co.businesses:
        where = st.data.regions[b.region]["name"]
        stock = sum(b.stock.values())
        lines = [(f"ở {where} · két {b.till:.0f} · hôm qua {b.profit:+.0f} · bán/làm {b.sold} · kho {stock}"
                  + (f" · {workers.beds(st, b.region)} giường" if b.kind == "dorm" else f" · {len(workers.at(st, b))} người làm"),
                  "muted")]
        note = b.note
        if b.route:
            to = biz.by_id(st, b.route["to"])
            note = (note + " · " if note else "") + f"tuyến hàng tới {to.name if to else '?'} mỗi {b.route['every']} ngày"
        if note:
            lines.append((note, "text"))
        pg.add(Row(b.name, lines, [Btn("Quản lý", lambda bid=b.id: app.go("biz", b=bid), kind="primary")]))
    pg.add(H("Mở cơ sở ở vùng này"))
    opts = open_options(st)
    if not opts:
        pg.add(P("Vùng này không mở được gì: cần xóm, khu định cư hoặc địa hình hợp xưởng.", "muted"))
    for kind, fac, name, cost in opts:
        pg.add(Row(name, [(f"giá {cost} quan tiền", "muted")],
                   [Btn("Mở", app.act(_n(lambda k, f: st.command("biz", "open", k, f), kind, fac)), st.scrap >= cost)]))
    return pg


def _business_detail(app, b) -> Page:
    from game import business as biz, economy, workers
    st = app.state
    crew = workers.at(st, b)
    here = b.region == st.region_id
    pg = Page(b.name, subtitle=f"két {b.till:.0f} quan tiền · {len(crew)} người làm, lương {sum(x.wage for x in crew)} quan/ngày"
              + ("" if here else f" · bạn đang ở xa ({st.data.regions[b.region]['name']}): chỉ đổi lương, việc, tuyến hàng được"))
    biz_cmd = lambda *a: app.act(lambda: st.command("biz", *a))
    pg.add(Buttons([Btn("← Các cơ sở", lambda: app.go("biz")),
                    Btn("Rút tiền trong két", biz_cmd("collect", b.id), here and b.till > 0),
                    Btn("Nạp 10 quan vào két", biz_cmd("fund", b.id, 10), st.scrap >= 10),
                    Btn("Đóng cửa cơ sở", lambda: app.modal(_confirm_close(b)), kind="danger")]))
    pg.add(H("Kho hàng"))
    if not b.stock:
        pg.add(P("Kho trống.", "muted"))
    for iid, n in sorted(b.stock.items()):
        pg.add(Row(f"{st.data.items[iid]['name']} ×{n}", [],
                   [Btn("Lấy 1", biz_cmd("withdraw", b.id, iid, 1), here),
                    Btn("Lấy hết", biz_cmd("withdraw", b.id, iid, n), here)]))
    items = sorted(i for i, n in st.supplies.items() if n > 0 and i in st.data.items)
    if items:
        pg.add(H("Gửi hàng từ túi vào kho"))
        for iid in items:
            pg.add(Row(f"{st.data.items[iid]['name']} ×{st.supplies[iid]}",
                       [(f"giá chợ {economy.price(st, iid, b.region)}", "muted")],
                       [Btn("Gửi 1", biz_cmd("deposit", b.id, iid, 1), here),
                        Btn("Gửi hết", biz_cmd("deposit", b.id, iid, st.supplies[iid]), here)]))
    pg.add(H("Người làm ở đây"))
    if not crew:
        pg.add(P("Chưa có ai.", "muted"))
    for x in crew:
        pg.add(Row(x.name, [(f"{workers.ROLE_NAMES[x.role]} · tay nghề {x.skill} ({workers._skill_word(x.skill)}) · "
                             f"{workers.loyalty_word(x.loyalty)} ({x.loyalty:.0f}) · lương {x.wage}"
                             + (" · đang áp tải" if x.trip else "") + ("" if x.home else " · CHƯA CÓ CHỖ Ở"),
                             "muted" if x.home else "bad")],
                   [Btn("Đối xử", lambda wid=x.id: app.modal(_worker(b, wid)))]))
    if here:
        pool = workers.candidates(st, b.region)
        free = workers.beds(st, b.region) - sum(1 for x in workers.all_workers(st) if x.region == b.region and x.home)
        pg.add(H("Người tìm việc hôm nay", note=f"giường còn trống ở vùng: {free}"))
        if not pool:
            pg.add(P("Hôm nay không có ai tìm việc ở đây.", "muted"))
        for i, x in enumerate(pool):
            pg.add(Row(f"{x.name}, {x.age} tuổi",
                       [(f"tay nghề {x.skill} ({workers._skill_word(x.skill)}) · trung thành {x.loyalty:.0f} · "
                         f"đòi lương {x.wage} quan/ngày", "muted")],
                       [Btn("Thuê", biz_cmd("hire", b.id, i), kind="primary")]))
    pg.add(H("Tuyến hàng", note="đoàn xe thuê người áp tải, có thể bị cướp"))
    others = [o for o in biz.get(st).businesses if o is not b]
    btns = [Btn(f"Chở tới {o.name}", biz_cmd("route", b.id, o.id, sorted(b.stock)),
                selected=bool(b.route) and b.route.get("to") == o.id) for o in others]
    if b.route:
        btns.append(Btn("Bỏ tuyến hàng", biz_cmd("route", b.id, "", [])))
    pg.add(Buttons(btns) if btns else P("Cần ít nhất hai cơ sở.", "muted"))
    return pg


def _confirm_close(b):
    def build(app) -> Page:
        st = app.state
        pg = Page(f"Đóng cửa {b.name}?", width=520)

        def close():
            app.close_modal()
            st.command("biz", "close", b.id)
            app.go("biz")
        pg.add(P("Không mở lại được, hàng trong kho và người làm sẽ mất."),
               Buttons([Btn("Đóng cửa", close, kind="danger"), Btn("Thôi", app.close_modal)]))
        return pg
    return build


def _worker(b, wid):
    def build(app) -> Page:
        from game import business as biz, workers
        from game.ui.app import Closed
        st = app.state
        x = workers.by_id(st, wid)
        if x is None:
            raise Closed
        cmd = lambda *a: app.act(lambda: st.command("biz", *a))
        pg = Page(x.name, width=680, subtitle=f"{x.age} tuổi, {workers.ROLE_NAMES[x.role]}")
        pg.add(KV([("Tay nghề", f"{x.skill}/5 ({workers._skill_word(x.skill)})"),
                   ("Trung thành", f"{x.loyalty:.0f}/100 ({workers.loyalty_word(x.loyalty)})"),
                   ("Lương", f"{x.wage} quan/ngày (xứng đáng: {workers.fair_wage(st, x.skill)})"),
                   ("Đã làm", f"{x.days} ngày"),
                   ("Chỗ ở", "có" if x.home else "chưa có: mở nhà tập thể hoặc khu định cư cùng vùng", "text" if x.home else "bad")]
                  + ([("Nợ lương", f"{x.unpaid} ngày", "bad")] if x.unpaid else [])))
        bonus = x.wage * workers.cfg(st)["bonus_days"]
        pg.add(Buttons([Btn(f"Thưởng {bonus} quan", cmd("bonus", wid), st.scrap >= bonus, note="phải có mặt"),
                        Btn("Tăng lương 1", cmd("wage", wid, 1)), Btn("Giảm lương 1", cmd("wage", wid, -1))]))
        pg.add(H("Giao việc"))
        pg.add(Buttons([Btn(workers.ROLE_NAMES[r], cmd("role", wid, r), selected=x.role == r)
                        for r in ("staff", "craft", "crew")]))
        others = [o for o in biz.get(st).businesses if o is not b and o.region == b.region and o.kind != "dorm"]
        if others:
            pg.add(H("Chuyển sang"))
            pg.add(Buttons([Btn(o.name, cmd("move", wid, o.id)) for o in others]))

        def fire():
            app.close_modal()
            st.command("biz", "fire", wid)
        pg.add(Gap(6), Buttons([Btn("Cho nghỉ việc", fire, kind="danger")]))
        return pg
    return build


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
    from game import companions as comp
    from game.progression import ATTR_SHORT, xp_for_level
    st = app.state
    members = st.companions()
    if not members:
        return Page("Đồng đội", [P("Bạn chưa có đồng đội. Cứu người hấp hối hoặc rủ người ở khu định cư.", "muted")])
    index = max(0, min(app.params.get("i", 0), len(members) - 1))
    a = members[index]
    m, c = a.mind, a.character
    pg = Page("Đồng đội")
    pg.add(Buttons([Btn(t.name, (lambda i=i: app.go("team", i=i)), selected=i == index) for i, t in enumerate(members)]))
    rows = []
    if m is not None:
        about = "; ".join(st.data.companions["traits"][t]["about"] for t in m.traits)
        rows += [("Tính cách", f"{comp.trait_names(st, m)} ({about})"),
                 ("Thái độ với bạn", f"{comp.affinity_word(st, m)} ({m.affinity:+d})", "good" if m.affinity >= 10 else "bad"),
                 ("Tinh thần", f"{comp.courage_word(m)} ({m.courage})", "bad" if m.fleeing or m.courage < 40 else "text"),
                 ("Cấp", f"{m.level} (XP {m.xp}/{xp_for_level(st.data, m.level + 1)})")]
    rows += [("Máu / Resolve", f"{c.health}/{c.health_max} · {c.resolve}/{c.resolve_max}"),
             ("Chỉ số", "  ".join(f"{ATTR_SHORT[k]} {c.effective_attribute(k)}" for k in st.data.rules["attributes"])),
             ("Kỹ năng", ", ".join(f"{st.data.skills[k]['name']} {v}" for k, v in c.skills.items() if v > 0) or "chưa có"),
             ("Đang dùng", ", ".join(g.name for g in (c.weapon, c.armor, c.shield) if g is not None) or "tay không")]
    if m is not None:
        stuff = [gear_label(g) for g in m.inventory] + [f"{st.item_def(i)['name']} ×{n}" for i, n in m.supplies.items() if n > 0]
        if m.scrap:
            stuff.append(f"{m.scrap} quan tiền")
        rows.append(("Túi", ", ".join(stuff) or "trống"))
    pg.add(KV(rows, 140))
    if m is not None:
        pg.add(H("Ra lệnh"))
        pg.add(Buttons([Btn(name, app.act(_n(lambda k: st.command("order", index, k), key)), selected=m.order == key)
                        for key, name in comp.ORDERS.items()]))
        pg.add(H("Đưa đồ cho họ"))
        give = give_options(st)
        if not give:
            pg.add(P("Bạn không có gì để đưa.", "muted"))
        pg.add(Buttons([Btn(label, app.act(_n(lambda k, r: st.command("give", index, k, r), kind, ref)))
                        for kind, ref, label in give[:30]]))
        pg.add(H("Lấy đồ của họ"))
        take = take_options(st, a)
        if not take:
            pg.add(P("Túi của họ trống.", "muted"))
        pg.add(Buttons([Btn(label, app.act(_n(lambda k, r: st.command("take_back", index, k, r), kind, ref)))
                        for kind, ref, label in take[:30]]))
    return pg
