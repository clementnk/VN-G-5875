"""Cửa sổ nổi: sự kiện ngẫu nhiên, mua bán, bị bắt, người muốn đi theo, lục đồ, nhắm bắn,
Sống qua ngày, gượng dậy / nối dõi / bia mộ, và `check` để mở chúng đúng lúc.

Mỗi cửa sổ là một hàm `builder(app) -> Page`, được gọi lại mỗi khung hình nên luôn khớp
với trạng thái game. Hết chuyện để hỏi thì builder ném `Closed` và cửa sổ tự đóng.
"""

from __future__ import annotations

import time

from game import areas
from game.ui.app import Closed
from game.ui.widgets import Btn, Buttons, Gap, H, P, Page, Row


def _keyed(key: str, fn):
    fn.key = key
    return fn


def _open(app, builder) -> None:
    key = getattr(builder, "key", None)
    if key and any(getattr(m, "key", None) == key for m in app.modals):
        return
    app.modal(builder)


def notice(title: str, lines: list, key: str = "", button: str = "Tiếp tục", width: int = 640):
    """Cửa sổ báo tin: vài dòng chữ và một nút."""
    def build(app) -> Page:
        pg = Page(title, width=width, default=app.close_modal)
        for item in lines:
            text, col = (item, "text") if isinstance(item, str) else item
            pg.add(P(text, col))
        pg.add(Gap(6), Buttons([Btn(button, app.close_modal, kind="primary")]))
        return pg
    build.key = key
    return build


# --- mở cửa sổ khi game đang chờ ------------------------------------------------------------------

def check(app) -> None:
    st = app.state
    if st is None:
        return
    if st.game_over:
        _game_over(app)
        return
    if getattr(st, "pending_event", None) is not None:
        _open(app, _keyed("event", event))
    if st.pending_recruit is not None:
        _open(app, _keyed("recruit", recruit))
    if getattr(st, "pending_exile", None) is not None:
        _open(app, _keyed("exile", exile))
    if getattr(st, "pending_arrest", None) is not None:
        _open(app, _keyed("arrest", arrest))
    if getattr(st, "pending_board", None):
        region, st.pending_board = st.pending_board, None
        _open(app, board(region))
    if st.pending_trade is not None:
        e, st.pending_trade = st.pending_trade, None
        _open(app, trade(e))
    lines = st.__dict__.pop("analysis", None)
    if lines:
        _open(app, notice("Phân tích dấu vết", [(lines[0], "title")] + [f"• {x}" for x in lines[1:]]))
    if st.ending_text and not st.ending_shown:
        st.ending_shown = True
        _open(app, notice("Kết thúc", [st.ending_text, ("Bạn vẫn có thể tiếp tục sống ở vùng đất này.", "muted")]))
    if getattr(st, "pending_ending", False):
        from game import family
        st.pending_ending = False
        _open(app, notice("Ngày 30 tháng 4 năm 1975", family.summary_lines(st) + [("Bạn có thể chơi tiếp.", "muted")]))
    report = st.last_travel
    if report is not None and getattr(app, "_shown_travel", None) is not report:
        app._shown_travel = report
        _open(app, travel_report(report))


# --- sự kiện mỗi ngày --------------------------------------------------------------------------

def event(app) -> Page:
    from game import events
    st = app.state
    ev = events.current(st)
    if ev is None:
        raise Closed
    pg = Page(ev["title"], width=660, closable=False,
              subtitle=f"{areas.current(st).name} · {st.climate.clock}")
    pg.add(P(ev["text"]), Gap(8))
    for i, ch in enumerate(ev["choices"]):
        why = events.choice_block(st, ch)
        note = why or events.choice_note(st, ch)

        def pick(i=i):
            lines = events.choose(st, i)
            app.close_modal()
            app.modal(notice(ev["title"], lines))
            app.after()
        pg.add(Row(ch["text"], [(note, "bad" if why else "muted")] if note else [],
                   [Btn("Chọn", pick, not why, kind="primary")]))
    return pg


# --- người, nhắm bắn ------------------------------------------------------------------------------

def person(e):
    def build(app) -> Page:
        from game import companions as comp
        from game.ui import hub
        st = app.state
        if e not in st.enemies and e not in st.allies:
            raise Closed
        tag, col = hub.person_tag(st, e)
        pg = Page(e.name, width=680, subtitle=tag)
        for text, c in hub.person_lines(st, e, full=True):
            pg.add(P(text, c))
        pg.add(Gap(6))
        if not e.active and not e.dying:
            pg.add(P("Người này đã chết.", "bad"))
            return pg
        btns = []
        if e.dying:
            btns += hub.person_btns(app, e)
        elif e in st.allies:
            btns += hub.person_btns(app, e)
        else:
            if comp.can_hire_guard(st, e):
                cost = comp.hire_cost(st, e)
                limit = st.data.settlements["max_companions"]
                ok = len(st.companions()) < limit and st.scrap >= cost
                note = "" if ok else (f"Đã đủ {limit} hộ vệ" if len(st.companions()) >= limit else f"Cần {cost} quan")
                btns.append(Btn(f"Thuê làm hộ vệ ({cost} quan)", _then_close(app, lambda e=e: st.command("hire", e)),
                                ok, note, kind="primary" if ok else ""))
            if hub.can_talk(st, e):
                btns.append(Btn(hub.talk_label(st, e), _then_close(app, lambda: hub.do_talk(app, e)),
                                kind="primary" if not comp.can_hire_guard(st, e) else ""))
            btns += hub.attack_btns(app, e)
        pg.add(Buttons(btns))
        return pg
    return build


def _then_close(app, fn):
    def run():
        app.close_modal()
        fn()
        app.after()
    return run


AIM_PARTS = ("torso", "head", "arms", "legs")


def aim(e):
    def build(app) -> Page:
        from game.combat import body_part
        st = app.state
        if not e.active:
            raise Closed
        pg = Page(f"Nhắm vào {e.name}", width=520,
                  subtitle="Nhắm đầu khó trúng hơn nhưng đau hơn; nhắm tay làm rơi vũ khí, nhắm chân làm chậm.")
        btns = []
        for part in AIM_PARTS:
            name = body_part(st.player.character, part)["name"]
            label = name.capitalize() + (" (đang nhắm)" if part == st.aim_part else "")
            if st.hostile(e):
                fn = _then_close(app, lambda part=part: areas.strike(st, e, part))
            else:
                def fn(part=part):
                    app.close_modal()
                    app.modal(confirm_attack(e, part))
            btns.append(Btn(label, fn, kind="danger" if st.hostile(e) else ""))
        pg.add(Buttons(btns, cols=2))
        return pg
    return build


def confirm_attack(e, part=None, throw=False):
    def build(app) -> Page:
        st = app.state
        if not e.active:
            raise Closed
        pg = Page("Ra lệnh hộ vệ tấn công người trung lập?", width=560)
        pg.add(P(f"{e.name} đang trung lập. Ra lệnh cho hộ vệ đánh họ thì họ (và cả nhóm, cả xóm) sẽ thành kẻ thù, "
                 f"người thấy sẽ đồn đi khắp nơi, có khi chạy đi báo lính canh."),
               Gap(6),
               Buttons([Btn("Ra lệnh tấn công", _then_close(app, lambda: areas.command_attack(st, e)), kind="danger"),
                        Btn("Thôi", app.close_modal)]))
        return pg
    return build


# --- lục đồ, nhặt đồ -----------------------------------------------------------------------------

def search(pos):
    """Lục chỗ chứa / xác ở `pos`: tự đi tới, lục cho tới khi hết món (hoặc bị cắt ngang)."""
    state = {"started": False}

    def build(app) -> Page:
        st = app.state
        box = st.search_box(pos)
        if box is None:
            raise Closed
        if not state["started"]:
            state["started"] = True
            _dig(st, pos)
        entries, revealed, need = st.search_entries(pos)
        pg = Page(st.search_name(pos), width=640, subtitle=f"Bạn có {st.scrap} quan tiền, {len(st.inventory_entries())} món trong túi.")
        found = entries[:revealed]
        if not found:
            pg.add(P("Chưa thấy gì." if need else "Trống rỗng.", "muted"))
        for i, entry in enumerate(found):
            from game.ui.hub import _entry_label
            pg.add(Row(_entry_label(entry), [], [Btn("Lấy", app.act(lambda i=i: st.command("take", pos, [i])))]))
        btns = []
        if found:
            btns.append(Btn("Lấy hết", app.act(lambda: st.command("take", pos, None)), kind="primary"))
        if need:
            btns.append(Btn("Lục tiếp", app.act(lambda: _dig(st, pos)), note="còn đồ chưa tìm thấy"))
            pg.add(P("Còn chỗ chưa lục.", "muted"))
        btns.append(Btn("Xong", app.close_modal))
        pg.add(Gap(4), Buttons(btns))
        return pg
    return build


def _dig(st, pos) -> None:
    """Tới cạnh chỗ chứa rồi lục từng lượt cho tới khi hiện hết món; dừng khi có kẻ địch / bị đánh."""
    if not areas.approach(st, pos, 1):
        return
    threats = {id(e) for e in areas.foes(st)}
    hp = st.player.character.health
    for _ in range(200):
        _, _, need = st.search_entries(pos)
        if not need or st.game_over:
            return
        if not st.command("search", pos):
            return
        if {id(e) for e in areas.foes(st)} - threats:
            st.log("Bạn dừng lục: có kẻ địch!")
            return
        if st.player.character.health < hp:
            st.log("Bạn dừng lục: bị tấn công!")
            return


def pickup(pos):
    def build(app) -> Page:
        st = app.state
        pile = st.piles.get(pos)
        if pile is None or pile.empty:
            raise Closed
        pg = Page("Đồ rơi trên đất", width=600)
        entries = st.pile_entries(pos)
        from game.ui.hub import _entry_label

        def take(picks):
            if areas.approach(st, pos, 0):
                st.command("loot", picks)
        for i, entry in enumerate(entries):
            pg.add(Row(_entry_label(entry), [], [Btn("Lấy", app.act(lambda i=i: take([i])))]))
        pg.add(Buttons([Btn("Lấy hết", app.act(lambda: take(None)), kind="primary"), Btn("Thôi", app.close_modal)]))
        return pg
    return build


def ritual(app) -> Page:
    st = app.state
    items = st.ritual_items()
    pg = Page("Làm lễ trừ tà", width=560)
    if not items:
        pg.add(P(st.data.cases["spirit"]["no_item"], "muted"), Buttons([Btn("Đóng", app.close_modal)]))
        return pg
    pg.add(P("Dùng món nào để làm lễ?"))
    for iid in items:
        pg.add(Row(st.item_def(iid)["name"], [f"còn {st.supplies[iid]}"],
                   [Btn("Dùng", _then_close(app, lambda iid=iid: st.command("ritual", iid)), kind="primary")]))
    return pg


# --- mua bán, bảng nhiệm vụ -----------------------------------------------------------------------

def trade(e):
    pay_state = {"denom": ""}  # "" = vừa đủ | "copper" | "silver" | "gold" | "diamond"

    def build(app) -> Page:
        from game import camps, currency
        st = app.state
        why = camps.can_trade(st, e)
        if why:
            raise Closed
        wares = sorted(e.stock or {}, key=lambda i: st.item_def(i)["name"])
        mine = sorted((i for i, n in st.supplies.items() if n > 0), key=lambda i: st.item_def(i)["name"])
        off = camps.discount(st, e)
        pg = Page(
            f"Mua bán với {e.name}", width=860,
            subtitle=f"Túi tiền: {currency.fmt(st.scrap)} · Vốn người bán: {currency.fmt(e.purse)} · "
                     f"Giảm giá: {round(off * 100)}% (1 KC = 5 Vàng · 1 Vàng = 5 Bạc · 1 Bạc = 10 Đồng)",
        )
        # Bộ chọn mệnh giá đưa tiền (nếu đưa dư người bán tự thối lại thành tiền lẻ + hiệu ứng xu!)
        cur_d = pay_state["denom"]
        opts = [
            ("", "Trả vừa đủ"),
            ("copper", "Đưa Đồng (1)"),
            ("silver", "Đưa Bạc (10)"),
            ("gold", "Đưa Vàng (50)"),
            ("diamond", "Đưa Kim cương (250)"),
        ]
        pg.add(Buttons([
            Btn(lbl, (lambda d=d: pay_state.__setitem__("denom", d)), selected=cur_d == d)
            for d, lbl in opts
        ]))
        pg.add(H("Hàng của người buôn"))
        if not wares:
            pg.add(P("Sạp hết hàng. Mai quay lại.", "muted"))
        for iid in wares:
            price = camps.buy_price(st, e, iid)
            d = st.item_def(iid)
            tend = currency.tendered_for_denom(st.scrap, price, cur_d or None)
            can_buy = tend is not None and st.scrap >= price
            extra_note = ""
            if can_buy and tend is not None and tend > price:
                extra_note = f"Đưa {currency.fmt(tend, True)} → thối lại {currency.fmt(tend - price, True)}"
            desc_lines = [(d.get("description", ""), "muted")]
            if extra_note:
                desc_lines.append((extra_note, "item"))
            pg.add(Row(
                d["name"], desc_lines,
                [Btn(f"Mua {currency.fmt(price, True)}",
                     app.act(lambda iid=iid, t=tend: camps.buy(st, e, iid, tendered=t)),
                     can_buy)],
                tag=f"còn {e.stock[iid]}",
            ))
        pg.add(H("Đồ của bạn"))
        if not mine:
            pg.add(P("Bạn không có gì để bán.", "muted"))
        for iid in mine:
            price = camps.sell_price(st, e, iid)
            pg.add(Row(st.item_def(iid)["name"], [],
                       [Btn(f"Bán +{currency.fmt(price, True)}", app.act(lambda iid=iid: camps.sell(st, e, iid)), price <= e.purse)],
                       tag=f"có {st.supplies[iid]}"))
        for m in st.messages[-2:]:
            pg.add(P(m, "item" if "thối lại" in m else "muted", "small"))
        return pg
    build.key = f"trade:{id(e)}"
    return build


def quest_row(app, q, btns=None) -> Row:
    from game.ui.screens_world import quest_where
    giver = getattr(q, "giver", "") or (app.state.faction_name(q.faction) if q.faction else "")
    lines = [(q.text, "text"), (f"{q.progress_text()} · {quest_where(app.state, q)}", "muted")]
    return Row(q.title, lines, btns or [], tag=giver, tag_col="accent", accent="quest" if q.story else "")


def offer_row(app, q, take) -> Row:
    from game import tavern
    from game.ui.screens_world import quest_where
    st = app.state
    giver = getattr(q, "giver", "") or (st.faction_name(q.faction) if q.faction else "")
    lines = [(q.text, "text"),
             (f"{tavern.template_name(st, q.template)} · thưởng {q.reward_scrap} quan tiền, {q.reward_xp} XP · "
              f"{quest_where(st, q)}", "muted")]
    full = st.quest_slots_full(log=False)
    return Row(q.title, lines, [Btn("Nhận", take, not full, "đã đủ việc" if full else "", kind="primary")],
               tag=giver, tag_col="accent")


def board(region):
    def build(app) -> Page:
        from game import tavern
        st = app.state
        camp = st.camps_map().get(region)
        name = camp.tavern if camp else "quán"
        active = st.side_quests()
        cap = st.data.quests["max_active"]
        pg = Page(f"Bảng nhiệm vụ · {name}", width=820, subtitle=f"Đang làm {len(active)}/{cap} việc")
        mine = [q for q in active if getattr(q, "giver", "") == name]
        if mine:
            pg.add(H("Việc của quán bạn đang làm"))
            for q in mine:
                pg.add(quest_row(app, q))
        pg.add(H("Tin dán hôm nay"))
        offers = tavern.board(st, region)
        if not offers:
            pg.add(P("Bảng hết tin, mai quay lại.", "muted"))
        for i, q in enumerate(offers):
            pg.add(offer_row(app, q, app.act(lambda i=i: st.command("board_accept", region, i))))
        return pg
    build.key = f"board:{region}"
    return build


# --- người muốn đi theo, thủ lĩnh lưu lạc, bị bắt -------------------------------------------------

def recruit(app) -> Page:
    st = app.state
    e = st.pending_recruit
    if e is None:
        raise Closed
    pg = Page("Đồng đội mới?", width=560, closable=False)
    pg.add(P(f"{e.name} muốn đi theo bạn làm đồng đội."),
           P(f"Đồng đội đánh cùng bạn và cộng xúc xắc khi giúp kỹ năng ({len(st.companions())}/"
             f"{st.data.settlements['max_companions']} người).", "muted"),
           Gap(6),
           Buttons([Btn("Đồng ý", app.act(lambda: st.command("recruit", True)), kind="primary"),
                    Btn("Từ chối", app.act(lambda: st.command("recruit", False)))]))
    return pg


def exile(app) -> Page:
    from game import politics
    st = app.state
    e = getattr(st, "pending_exile", None)
    if e is None:
        raise Closed
    ex = politics.exile_by_id(st, e.exile)
    h = st.world.history
    f = h.factions[ex.faction]
    occ = h.owner(ex.home)
    home = st.data.regions[ex.home]["name"]
    pg = Page("Thủ lĩnh lưu lạc", width=640, closable=False)
    pg.add(P(f"{ex.leader}, thủ lĩnh cũ của {f.name}, nhờ bạn giúp lấy lại {home}."))
    if occ:
        pg.add(P(f"{h.factions[occ].name} đang chiếm {home} (sức mạnh {h.factions[occ].strength}).", "muted"),
               P("Kế hoạch, mỗi bước đánh thật vào phe chiếm đất:"))
        for i, step in enumerate(("Cắt đường tiếp tế: họ yếu đi.", f"Khởi nghĩa ở vùng cạnh {home}: {f.name} sống lại.",
                                  f"Hạ chỉ huy ở {home}: lấy lại đất gốc."), 1):
            pg.add(P(f"{i}. {step}", "muted" if i <= ex.stage else "text", indent=12))
        pg.add(P(f"{h.factions[occ].name} sẽ coi bạn là kẻ thù.", "bad"))
    else:
        pg.add(P(f"{home} giờ bỏ trống: chỉ cần gật đầu là họ về được.", "muted"))
    pg.add(Gap(6), Buttons([Btn("Nhận lời", app.act(lambda: st.command("exile_answer", True)), kind="primary"),
                            Btn("Từ chối", app.act(lambda: st.command("exile_answer", False)))]))
    return pg


def arrest(app) -> Page:
    from game import crime
    st = app.state
    g = getattr(st, "pending_arrest", None)
    if g is None or not st.player.active:
        raise Closed
    c = crime._arrest_crime(st, g)
    pg = Page("Bị bắt", width=640, closable=False)
    pg.add(P(f"{g.name} chặn bạn lại: tội {c.text if c else 'bị truy nã'}."),
           P(f"Tiền trong túi: {st.scrap} quan tiền.", "muted"), Gap(6))
    for key, text, ok in crime.options(st):
        pg.add(Row(text, [], [Btn("Chọn", app.act(lambda key=key: _arrest_choice(app, key)), ok, kind="primary")]))
    return pg


def _arrest_choice(app, key: str) -> None:
    from game import crime
    st = app.state
    g = st.pending_arrest
    if key == "submit" and crime.punishment(st, g)[0] == "tu":
        how, n = crime.punishment(st, g)
        st.pending_arrest = None
        st.log(crime._line(st, "jailed", g, n=n, jail=crime.era(st)["jail"]))
        start_live(app, n, quiet=True, done=lambda: crime._settle(st, crime._arrest_crime(st, g)))
        return
    st.command("arrest", key)


# --- Sống qua ngày --------------------------------------------------------------------------------

def live_options(app) -> Page:
    from game import dates, rest
    st = app.state
    pg = Page("Sống qua ngày", width=560,
              subtitle=f"Hôm nay {dates.text(dates.today(st), weekday=True)}. Thời gian trôi nhanh; có chuyện thì tự dừng.")
    why = rest.blocked(st)
    if why:
        pg.add(P(why, "bad"), Buttons([Btn("Đóng", app.close_modal)]))
        return pg
    btns = []
    for days, name in rest.options(st):
        def go(days=days):
            app.close_modal()
            start_live(app, days)
        btns.append(Btn(f"{name} ({days} ngày)", go, kind="primary"))
    pg.add(Buttons(btns, cols=2))
    return pg


class LiveTask:
    """Cho ngày trôi từ từ (rest.pace giây mỗi ngày) trong một cửa sổ nổi; bấm chuột / phím để dừng."""

    def __init__(self, app, days: int, quiet: bool = False, done=None):
        from game import rest
        self.app, self.days, self.quiet, self.done = app, days, quiet, done
        self.report = rest.begin(app.state, days, quiet)
        self.wait = rest.pace(app.state, days) if not app.headless else 0.0
        self.last = 0.0
        self.finished = False

    def __iter__(self):
        return self

    def __next__(self):
        from game import rest
        if self.finished:
            raise StopIteration
        now = time.monotonic()
        if now - self.last < self.wait:
            return None
        self.last = now
        if not rest.step(self.app.state, self.report):
            self._finish()
            raise StopIteration
        return None

    def cancel(self) -> None:
        if not self.finished:
            self.report.stop = "Bạn dừng lại, không để ngày trôi thêm nữa."
            self.report.done = True
            self._finish()
            self.app.task = None
            self.app.after()

    def _finish(self) -> None:
        from game import rest
        self.finished = True
        rest.finish(self.app.state, self.report)
        self.app.close_modal()
        if self.done is not None:
            self.done()
        r = self.report
        lines = [ln for ln in self.app.state.messages[-(len(r.lines) + 2):]]
        self.app.modal(notice("Ngồi tù" if self.quiet else "Sống qua ngày", lines or ["Ngày tháng êm đềm trôi qua."]))

    def page(self, app) -> Page:
        from game import dates, rest
        st = app.state
        if self.finished:
            raise Closed
        today = dates.today(st)
        pg = Page("Ngồi tù" if self.quiet else "Sống qua ngày", width=620, closable=False)
        pg.add(H(f"Ngày {self.report.days}/{self.days}: {dates.text(today, weekday=True)}"))
        if st.climate:
            pg.add(P(f"{dates.season(today, north=rest._north(st))}, {st.climate.weather['name'].lower()}", "muted"))
        lines = rest.recent(st, self.report) or ["Ngày tháng êm đềm trôi qua..."]
        for m in lines:
            pg.add(P(m))
        pg.add(Gap(6), P("Bấm chuột hoặc phím bất kỳ để dừng.", "muted", "small"))
        return pg


def start_live(app, days: int, quiet: bool = False, done=None) -> None:
    task = LiveTask(app, days, quiet, done)
    if task.report.done:                      # bị chặn ngay từ đầu
        task.finished = True
        app.after()
        return
    app.modal(task.page)
    app.task = task
    if app.headless:                          # test: chạy một mạch
        while app.task is task:
            app._tick_task()


# --- đi nhanh ---------------------------------------------------------------------------------------

def travel_report(report):
    def build(app) -> Page:
        from game import dates
        from game.fast_travel import hours_text
        st = app.state
        regions = st.data.regions
        pg = Page("Báo cáo chuyến đi" if not report.event else "Có chuyện trên đường", width=640,
                  default=app.close_modal)
        if report.event:
            pg.add(P(report.event_text), Gap(4),
                   P(f"Bạn mới đi được {hours_text(report.minutes / 60)}, đang ở {regions[report.stop_region]['name']}. "
                     f"Chuyến đi tới {regions[report.dest]['name']} phải tạm dừng.", "muted"))
        elif not report.arrived:
            pg.add(P("Bạn không thể đi tiếp.", "bad"))
        else:
            via = report.path[1:-1]
            pg.add(P(f"Từ {regions[report.origin]['name']} tới {regions[report.dest]['name']}"
                     + (f", qua {', '.join(regions[r]['name'] for r in via)}" if via else "") + "."),
                   P(f"Mất {hours_text(report.minutes / 60)} (dự kiến {hours_text(report.planned_hours)}): {report.pace}."),
                   P(f"Bây giờ là {dates.text(dates.today(st))}, {st.climate.clock} ({st.climate.phase_name.lower()}).",
                     "muted"),
                   P("Được: " + (", ".join(report.gained) if report.gained else "không có gì"), "good"),
                   P("Mất: " + (", ".join(report.lost) if report.lost else "không mất gì"), "bad" if report.lost else "muted"))
            for n in report.notes:
                pg.add(P(n, "muted"))
        pg.add(Gap(6), Buttons([Btn("Tiếp tục", app.close_modal, kind="primary")]))
        return pg
    build.key = "travel"
    return build


# --- chợ, tin đồn -------------------------------------------------------------------------------------

def market(app) -> Page:
    from game import economy, regions
    st = app.state
    m = economy.market(st)
    pg = Page(f"Giá chợ · {st.region['name']}", width=820)
    if m is None:
        pg.add(P("Ở đây không có chợ.", "muted"))
        return pg
    near = regions.neighbors(st.data, st.region_id)[:3]
    pg.subtitle = (f"Dân {m.population:.0f} người · tiền trong dân {m.cash:.0f} quan tiền · đồ cũ còn {m.ruins}. "
                   f"So giá với: {', '.join(st.data.regions[r]['name'] for r in near)}.")
    goods = sorted(set(m.stock) | set(st.data.economy["consumption"]),
                   key=lambda i: (-m.shortage.get(i, 0.0), st.data.items[i]["name"]))
    rows = []
    for iid in goods:
        short = m.shortage.get(iid, 0.0)
        mark = "THIẾU" if short > 0.5 else "ít" if short > 0.2 else ""
        other = " · ".join(f"{st.data.regions[r]['name']} {economy.price(st, iid, r)}" for r in near)
        rows.append(Row(st.data.items[iid]["name"], [(f"có {m.stock.get(iid, 0)} · vùng bên: {other}", "muted")],
                        tag=f"giá {economy.price(st, iid)}" + (f" · {mark}" if mark else ""),
                        tag_col="bad" if short > 0.5 else "accent"))
    pg.add(*rows)
    return pg


def rumors(app) -> Page:
    from game import rumors as rm
    st = app.state
    pg = Page("Tin đồn về bạn", width=700,
              subtitle="Ai tận mắt thấy bạn làm gì sẽ kể lại; tin lan dần sang vùng bên cạnh. Người đã nghe thì đối xử "
                       "với bạn khác đi, có khi có người tìm tới.")
    heard = rm.heard(st)
    if not heard:
        pg.add(P("Bạn chưa nghe ai kể chuyện gì về mình.", "muted"))
    for r in heard:
        good = st.data.rumors["deeds"][r.deed]["goodwill"] > 0
        pg.add(P(f"Người ta kể {r.who} {r.text} (ngày {r.day}; đã lan tới {len(r.known)} vùng).", "good" if good else "bad"))
    return pg


# --- hết ván ------------------------------------------------------------------------------------------

def _game_over(app) -> None:
    from game.downed import is_downed
    st = app.state
    if any(getattr(m, "key", "").startswith("over:") for m in app.modals):
        return
    app.modals.clear()
    if is_downed(st) and not st.hardcore and not st.quit:
        app.modal(_keyed("over:downed", downed))
        return
    from game import family
    if not st.quit and not st.won and st.world and family.heirs(st):
        app.modal(_keyed("over:heir", succession))
        return
    _death(app)


def downed(app) -> Page:
    st = app.state
    pg = Page("Bị hạ gục", width=600, closable=False)
    pg.add(P(f"{st.player.character.name} {st.death_cause or 'bị hạ gục'}.", "bad"), Gap(6))

    def revive():
        from game.downed import revive as do_revive
        report = do_revive(st)
        app.modals.clear()
        app.modal(notice("Gượng dậy", report.lines))
        app.after()

    def accept():
        app.modals.clear()
        st.hardcore = True
        _game_over(app)
    pg.add(Row("Gượng dậy", ["Bất tỉnh vài giờ, mất một món đồ ngẫu nhiên hoặc bị suy nhược một thời gian."],
               [Btn("Gượng dậy", revive, kind="primary")]),
           Row("Chấp nhận cái chết", ["Ghi bia mộ, xóa file lưu."], [Btn("Chấp nhận", accept, kind="danger")]))
    return pg


def succession(app) -> Page:
    from game import family
    st = app.state
    hs = family.heirs(st)
    pg = Page("Nối dõi", width=600, closable=False)
    pg.add(P(f"{st.player.character.name} {st.death_cause or 'đã qua đời'}.", "bad"), P("Ai sẽ gánh vác dòng họ?"), Gap(4))
    for k in hs:
        def pick(k=k):
            family.succeed(st, k.id)
            app.modals.clear()
            app.after()
        mark = "người đã chọn" if family.get(st).heir == k.id else ""
        pg.add(Row(f"{k.name}, {family.age(st, k)} tuổi", [mark] if mark else [], [Btn("Chọn", pick, kind="primary")]))
    return pg


def _death(app) -> None:
    from game import save as saves
    from game.morgue import morgue_text, write_morgue
    st = app.state
    saves.delete_save(app.save_path)          # chết hoặc bỏ ván là hết, không tải lại được
    try:
        path = str(write_morgue(st))
    except OSError:
        path = ""
    st.morgue_path = path
    text = morgue_text(st)

    def build(app) -> Page:
        title = "Bia mộ" if not st.player.active else "Tổng kết"
        pg = Page(title, width=760, closable=False)
        pg.add(Buttons([Btn("Thoát game", lambda: _exit(app), kind="primary")]))
        for line in text.splitlines():
            pg.add(P(line, "title" if line.startswith("===") else "text"))
        if path:
            pg.add(P(f"Đã ghi bia mộ: {path}", "muted"))
        return pg
    app.modal(_keyed("over:death", build))


def _exit(app) -> None:
    app.result = app.state
    app.running = False


# --- trợ giúp --------------------------------------------------------------------------------------

HELP = [
    ("Đi ngang & Tương tác (Kingdom Two Crowns)", [
        "Dùng phím A / D (hoặc ← / →, giữ Shift để chạy / phi ngựa) hoặc bấm chuột thẳng lên con đường để đi qua các khu vực trong vùng.",
        "Tới gần dân làng, thương nhân, quán trọ, hòm đồ, bãi dựng trại, ngựa/xe hay cột ranh giới vùng rồi nhấn E / S / ↓ / Space (hoặc bấm trực tiếp) để tương tác.",
        "Bấm chuột phải vào bất kỳ NPC nào để xem chi tiết, đánh giá thực lực hoặc tấn công.",
        "Dải chấm nhỏ góc trên trái là các khu trong vùng (vàng: nơi bạn đứng, đỏ: có kẻ địch). Bấm thẳng vào chấm để đi nhanh.",
    ]),
    ("Giao tranh & Thế giới sống (A-Life)", [
        "Gặp kẻ địch, thanh Giao tranh nổi lên ngay đáy màn hình: Bắn / Đánh, Nhắm bộ phận (Đầu/Tay/Chân), Ném, Thuyết phục, Thủ thế hoặc Bỏ chạy.",
        "Thế giới chạy mô phỏng A-Life xuyên suốt 61 vùng Việt Nam (1858–1975): phe phái đánh chiếm nhau, lịch sử đổi được nếu đủ ảnh hưởng, nhân chứng tố giác tội phạm, tin đồn và tin tức lan truyền thật.",
    ]),
    ("5 ngăn kéo gọn (phím tắt)", [
        "I — Hành trang: Túi đồ, Sức khỏe (80 vết thương), Chỉ số & Kỹ năng, Chế đồ.",
        "T — Đoàn & Trại: Đồng đội đi theo, Khu định cư (dựng trại, xây tường, phân việc), Gia đình & Nối dõi.",
        "N — Thế sự: Nhiệm vụ & điều tra, Phe phái, Biên niên sử 1858–1975, Xếp hạng thế giới, Tin đồn và Nhật ký.",
        "M — Bản đồ cả nước: đi nhanh qua 61 vùng từ Bắc vào Nam.",
        "Esc — Đóng cửa sổ / mở Hệ thống (Lưu & thoát, Cài đặt Hình ảnh & khóa 30/60 FPS).",
    ]),
]


def help_page(app) -> Page:
    pg = Page("Trợ giúp", width=820, default=app.close_modal)
    for title, paras in HELP:
        pg.add(H(title))
        for p in paras:
            pg.add(P(p))
    return pg
