"""Màn Nhiệm vụ (tin ngoài chợ, cốt truyện, hồ sơ điều tra), Tin tức và lịch sử (phe, biên niên sử,
xếp hạng), Bản đồ cả nước (đi nhanh), Hệ thống (lưu, thoát, trợ giúp)."""

from __future__ import annotations

from game.ui.widgets import Btn, Buttons, H, KV, P, Page, Row

PARTS = (("bac", "Miền Bắc"), ("trung", "Miền Trung"), ("nam", "Miền Nam"))


def quest_where(st, q) -> str:
    """Chỉ đường tới mục tiêu nhiệm vụ."""
    from game import areas
    from game.overworld import direction_name
    target = q.target_region
    if st.region_id == target and q.anchor is not None:
        a = areas.at(st, q.anchor) if st.world else None
        return f"ở {a.name}" if a is not None else "ngay vùng này"
    if st.region_id == target:
        return "ngay vùng này"
    here, there = st.data.regions[st.region_id], st.data.regions[target]
    side = direction_name((here["x"], here["y"]), (there["x"], there["y"]))
    return f"ở {there['name']}, phía {side}"


# --- nhiệm vụ ---------------------------------------------------------------------------------

def quests(app) -> Page:
    from game.ui.modals import offer_row, quest_row
    st = app.state
    if not st.world:
        return Page("Nhiệm vụ", [P("Chỉ có trong thế giới mở.", "muted")])
    from game import dates
    story = st.world.history.story
    pg = Page("Nhiệm vụ", subtitle=f"{dates.text(dates.today(st))}")
    pg.add(H("Cốt truyện"))
    for q in [q for q in st.active_quests() if q.story]:
        pg.add(quest_row(app, q))
    options = st.story_options()
    if options:
        pg.add(P(st.data.history["story"]["choice"].format(relic=story.relic), "warn"))
        pg.add(Buttons([Btn(label, app.act(lambda key=key: st.command("story_choice", key)), kind="primary")
                        for key, label in options]))
    if story.step == "ended":
        pg.add(P(st.ending_text, "good"))
    active = st.side_quests()
    cap = st.data.quests["max_active"]
    pg.add(H("Đang làm", note=f"{len(active)}/{cap}"))
    if not active:
        pg.add(P("Chưa nhận nhiệm vụ nào.", "muted"))
    for i, q in enumerate(active):
        pg.add(quest_row(app, q, [Btn("Bỏ", app.act(lambda i=i: st.command("abandon_quest", i)), kind="danger")]))
    cases = st.investigations()
    if cases:
        pg.add(H("Hồ sơ điều tra"))
        for q in cases:
            kind = "tâm linh" if q.case.kind == "spirit" else "án đời thường"
            pg.add(Row(q.title, [(f"{kind} · {q.progress_text()}", "muted")],
                       [Btn("Mở hồ sơ", lambda q=q: app.modal(case(q)), kind="primary")]))
    pg.add(H("Tin ngoài chợ", note="người ta nhờ việc, có thưởng"))
    offers = st.radio_offers()
    if not offers:
        pg.add(P("Hết tin cho hôm nay, mai nghe lại.", "muted"))
    for i, q in enumerate(offers):
        pg.add(offer_row(app, q, app.act(lambda i=i: st.command("accept_quest", i))))
    done = [q for q in st.quests if q.status != "active"][-5:]
    if done:
        pg.add(H("Đã xong / thất bại"))
        for q in done:
            pg.add(P(("✓ " if q.status == "done" else "✗ ") + q.title, "good" if q.status == "done" else "bad"))
    return pg


def case(q):
    def build(app) -> Page:
        from game.cases import matches, spirit_candidates, suspect_text
        st = app.state
        c = q.case
        pg = Page(f"Hồ sơ: {q.title}", width=820)
        pg.add(P(q.text))
        what = "Dấu hiệu" if c.kind == "spirit" else "Manh mối"
        pg.add(H(f"{what} đã tìm", note=f"{c.found}/{len(c.clues)}"))
        for clue in c.clues:
            pg.add(P(("◊ " + clue.text) if clue.found else "◊ ??? chưa tìm thấy", "text" if clue.found else "muted"))
        if c.kind == "real":
            pg.add(H("Những người bị nghi"))
            for i, sus in enumerate(c.suspects):
                hit = matches(c, i)
                mark = f"khớp {hit}/{c.found}" if c.found else ""
                ok = q.status == "active"
                pg.add(Row(sus.name, [(suspect_text(st.data, c, sus), "text")],
                           [Btn("Buộc tội", lambda i=i: app.modal(_accuse(q, i)), ok, kind="danger")],
                           tag=f"{sus.role}" + (f" · {mark}" if mark else ""),
                           tag_col="good" if c.found and hit == c.found else "muted"))
        else:
            sp = st.data.cases["spirit"]
            pg.add(H(sp["lore_title"]))
            cand = set(spirit_candidates(st.data, c)) if c.found else set()
            for tid, t in sp["types"].items():
                signs = " · ".join(sp["sign_names"][x] for x in t["signs"])
                pg.add(Row(t["name"], [(t["about"], "muted"), (f"dấu hiệu: {signs}", "text"),
                                       (f"trừ bằng: {st.data.items[t['item']]['name']}", "quest")],
                           col="good" if tid in cand else "title"))
            if c.wrong_items:
                pg.add(P("Đã thử vô ích: " + ", ".join(st.data.items[i]["name"] for i in c.wrong_items), "bad"))
            pg.add(P("Chế đồ trừ tà ở màn Chế tạo, rồi tới nơi bị ám lúc đêm xuống và làm lễ (màn Khu vực).", "muted"))
        return pg
    return build


def _accuse(q, index):
    def build(app) -> Page:
        st = app.state
        who = q.case.suspects[index].name
        pg = Page(f"Buộc tội {who}?", width=520)

        def go():
            app.close_modal()
            st.command("accuse", q.id, index)
            app.after()
        pg.add(P("Không rút lại được. Sai thì vụ án thất bại."),
               Buttons([Btn("Chắc chắn", go, kind="danger"), Btn("Thôi", app.close_modal)]))
        return pg
    return build


# --- tin tức, lịch sử ---------------------------------------------------------------------

def attitude(st, fid: str) -> tuple[str, str]:
    rep = st.reputation.get(fid, 0)
    if st.faction_hostile(fid):
        return "thù địch", "bad"
    return ("thân thiện", "good") if rep >= 20 else ("trung lập", "muted")


NEWS_TABS = (("factions", "Các phe"), ("chronicle", "Biên niên sử"), ("ranking", "Bảng xếp hạng"), ("rumors", "Tin đồn về bạn"))


def news(app) -> Page:
    st = app.state
    if not st.world:
        return Page("Tin tức, lịch sử", [P("Chỉ có trong thế giới mở.", "muted")])
    from game.history import calendar_year
    h = st.world.history
    tab = app.params.get("tab", "factions")
    pg = Page("Tin tức, lịch sử",
              subtitle=f"Năm {calendar_year(st.data, h.years)}. Tin ở xa tới tai bạn chậm, qua người đưa tin, báo chí.")
    pg.add(Buttons([Btn(name, (lambda k=key: app.go("news", tab=k)), selected=key == tab) for key, name in NEWS_TABS]))
    if tab == "factions":
        _factions(st, pg)
    elif tab == "chronicle":
        from game import news as news_mod
        hidden = news_mod.hidden_events(st)
        events = [e for k, e in enumerate(h.events) if k not in hidden]
        pg.add(H("Biên niên sử", note=f"{len(events)} sự kiện bạn đã biết, mới nhất ở trên"))
        for e in reversed(events[-300:]):
            when = f"Ngày {e.day}" if getattr(e, "day", 0) else f"Năm {calendar_year(st.data, e.year)}"
            pg.add(Row(e.text, [], tag=when, col="text"))
    elif tab == "ranking":
        from game import ranking
        rows = ranking.table(st)
        me = next((i for i, r in enumerate(rows) if r.key == "player"), 0)
        pg.add(P(f"Hạng của bạn: {ranking.fmt(rows[me].rank)} ({len(rows)} người có tiếng; số càng nhỏ càng nguy hiểm).",
                 "accent"))
        shown = rows[:25] + ([None] + rows[max(25, me - 3):me + 4] if me >= 25 else [])
        for r in shown:
            if r is None:
                pg.add(P("...", "muted"))
                continue
            where = st.data.regions[r.region]["name"] if r.region in st.data.regions else ""
            pg.add(Row(f"{ranking.fmt(r.rank)}. {r.name}", [(f"{r.title}" + (f" · {where}" if where else ""), "muted")],
                       col="accent" if r.key == "player" else "title", selected=r.key == "player"))
    else:
        from game.ui.modals import rumors
        sub = rumors(app)
        pg.add(P(sub.subtitle, "muted"), *sub.blocks)
    return pg


def _factions(st, pg: Page) -> None:
    from game import politics
    h = st.world.history
    kinds = {k["id"]: k["name"] for k in st.data.history["faction_kinds"]}
    pg.add(H("Các phe"))
    for f in sorted(h.factions.values(), key=lambda f: (not f.alive, -f.strength)):
        if f.alive:
            label, col = attitude(st, f.id)
            home = st.data.regions[f.home]["name"]
            young = "mới nổi, " if getattr(f, "born_day", 0) and politics.nascent(st, f) else ""
            pg.add(Row(f.name, [(f"{kinds[f.kind]}, {young}sức {f.strength} · thủ lĩnh {f.leader} · gốc ở {home} · "
                                 f"{len(f.regions)} vùng", "muted")],
                       tag=f"{label} {st.reputation.get(f.id, 0):+d}", tag_col=col))
        else:
            pg.add(Row(f.name, [(f"{kinds[f.kind]}, bị xóa sổ năm {f.destroyed_year}", "muted")], col="muted"))
    shown = [x for x in politics.exiles(st, politics.ACTIVE_EXILE) if x.heard]
    if shown:
        pg.add(H("Thủ lĩnh lưu lạc"))
        for x in shown:
            where = st.data.regions[x.region]["name"]
            what = "đang nhờ bạn giúp" if x.status == "campaign" else "lần cuối nghe tin ở"
            pg.add(P(f"{x.leader} (thủ lĩnh cũ của {h.factions[x.faction].name}), {what} {where}"))


# --- bản đồ cả nước ---------------------------------------------------------------------------

def world_map(app) -> Page:
    from game import fast_travel
    st = app.state
    if not st.world:
        return Page("Bản đồ cả nước", [P("Chỉ có trong thế giới mở.", "muted")])
    here = st.data.regions[st.region_id]
    part = app.params.get("part", here.get("part", "nam"))
    pg = Page("Bản đồ cả nước", subtitle=f"Bạn đang ở {here['name']} ({here['province']}). Đi nhanh qua nhiều vùng: "
                                         f"thời gian trôi, dọc đường có thể gặp chuyện.")
    pg.add(Buttons([Btn(name, (lambda k=key: app.go("map", part=k)), selected=key == part) for key, name in PARTS]))
    h = st.world.history
    regions = sorted((r for r in st.data.regions.values() if r.get("part", "nam") == part), key=lambda r: (r["y"], r["x"]))
    for r in regions:
        owner = h.owner(r["id"])
        mine = r["id"] == st.region_id
        lines = [(r["description"], "muted")]
        info = f"tỉnh {r['province']}" + (f" · {st.faction_name(owner)}" if owner else " · vô chủ")
        btns = []
        if not mine:
            p = fast_travel.plan(st, r["id"])
            if p.ok:
                info += f" · {len(p.path) - 1} chặng, chừng {fast_travel.hours_text(p.hours)} ({p.mode})"
            btns.append(Btn("Đi tới", app.act(lambda rid=r["id"]: st.command("fast_travel", rid)), p.ok,
                            p.reason, kind="primary"))
        lines.insert(0, (info, "text"))
        pg.add(Row(r["name"], lines, btns, tag="bạn ở đây" if mine else ("nguy hiểm " + "!" * r["danger"]) if r["danger"] else "",
                   tag_col="accent" if mine else "bad", selected=mine))
    return pg


# --- hệ thống -----------------------------------------------------------------------------

def system(app) -> Page:
    from game.ui import modals
    st = app.state
    pg = Page("Hệ thống", subtitle="Kiểu roguelike: ván chỉ được lưu khi thoát.")
    pg.add(H("Ván chơi"))
    info = [("Chế độ", "Hardcore: chết là hết" if st.hardcore else "Không Hardcore: bị hạ gục thì gượng dậy được"),
            ("Lượt", str(st.turn)), ("Đã hạ", f"{st.kills} kẻ địch")]
    if st.world:
        info.append(("Seed thế giới", str(st.world.seed)))
    pg.add(KV(info))

    def save_quit():
        st.save_path = app.try_save()
        if st.save_path:
            app.result = st
            app.running = False
    pg.add(Buttons([Btn("Lưu và thoát", save_quit, kind="primary"),
                    Btn("Trợ giúp: cách chơi", lambda: app.modal(modals.help_page)),
                    Btn("Bỏ ván", lambda: app.modal(_abandon), kind="danger")]))
    pg.add(H("Tùy chọn chiến đấu"))
    pg.add(Buttons([Btn(f"Tự push khi trượt: {'BẬT' if st.auto_push else 'TẮT'}", app.act(lambda: st.command("push"))),
                    Btn(f"Tự chọn mục tiêu: {'BẬT' if st.auto_aim else 'TẮT'}", app.act(lambda: st.command("autoaim"))),
                    Btn(f"Chế độ dev (không chết): {'BẬT' if st.dev_mode else 'TẮT'}", app.act(lambda: st.command("dev")))]))
    pg.add(*_graphics_blocks(app))
    return pg


def _graphics_blocks(app) -> list:
    from game.ui.settings import (
        FPS_OPTIONS,
        WATER_LABELS,
        WATER_OPTIONS,
        WEATHER_LABELS,
        WEATHER_OPTIONS,
        WINDOW_LABELS,
        WINDOW_OPTIONS,
    )
    cfg = app.settings
    preset = cfg.current_preset()

    def set_preset(name: str):
        def run():
            cfg.apply_preset(name)
            app.apply_display(save=True, resize=False)
            app.say(f"Đã chọn mức đồ họa: {name.upper()} (khóa {cfg.fps_limit} FPS)")
        return run

    def cycle(attr: str, opts: tuple, resize: bool = False):
        def run():
            cur = getattr(cfg, attr)
            nxt = opts[(opts.index(cur) + 1) % len(opts)] if cur in opts else opts[0]
            setattr(cfg, attr, nxt)
            app.apply_display(save=True, resize=resize)
        return run

    def toggle(attr: str, resize: bool = False):
        def run():
            setattr(cfg, attr, not getattr(cfg, attr))
            app.apply_display(save=True, resize=resize)
        return run

    out = [
        H("Hình ảnh & Hiệu suất", note="luôn khóa trần FPS để giữ mát máy và GPU (tối ưu cho Intel Iris Xe / 1080p)"),
        Buttons([
            Btn("Mức Thấp (30 FPS · siêu mát)", set_preset("low"), selected=preset == "low"),
            Btn("Mức Trung bình (60 FPS · khuyên dùng)", set_preset("medium"), selected=preset == "medium"),
            Btn("Mức Cao (60 FPS · đầy đủ)", set_preset("high"), selected=preset == "high"),
        ]),
        Buttons([
            Btn(f"Giới hạn FPS: {cfg.fps_limit} FPS", cycle("fps_limit", FPS_OPTIONS)),
            Btn(f"VSync (chống xé hình): {'BẬT' if cfg.vsync else 'TẮT'}", toggle("vsync", resize=True)),
            Btn(f"Ẩn cửa sổ hạ 15 FPS: {'BẬT' if cfg.bg_throttle else 'TẮT'}", toggle("bg_throttle")),
            Btn(f"Hiện FPS: {'BẬT' if cfg.show_fps else 'TẮT'}", toggle("show_fps")),
        ]),
        Buttons([
            Btn(f"Phản chiếu mặt nước: {WATER_LABELS[cfg.water_reflection]}", cycle("water_reflection", WATER_OPTIONS)),
            Btn(f"Ánh sáng & đèn lồng: {'BẬT' if cfg.lighting else 'TẮT'}", toggle("lighting")),
            Btn(f"Thời tiết & đom đóm: {WEATHER_LABELS[cfg.weather_fx]}", cycle("weather_fx", WEATHER_OPTIONS)),
            Btn(f"Hiệu ứng giao tranh: {'BẬT' if cfg.combat_fx else 'TẮT'}", toggle("combat_fx")),
        ]),
        Buttons([
            Btn(f"Cửa sổ: {WINDOW_LABELS[cfg.window_mode]}", cycle("window_mode", WINDOW_OPTIONS, resize=True)),
        ]),
    ]
    return out


def _abandon(app) -> Page:
    st = app.state
    pg = Page("Bỏ ván?", width=520)

    def go():
        app.close_modal()
        st.command("quit")
        app.after()
    pg.add(P("Ghi bia mộ, xóa file lưu, không chơi lại được."),
           Buttons([Btn("Bỏ ván", go, kind="danger"), Btn("Thôi", app.close_modal)]))
    return pg
