"""Phần khung cố định của cửa sổ game: thanh trên, menu trái, thẻ nhân vật bên phải, nhật ký."""

from __future__ import annotations

import time

from game.ui.widgets import Btn

NAV = (
    ("hub", "Khu vực"),
    ("char", "Nhân vật"),
    ("inv", "Túi đồ"),
    ("craft", "Chế tạo"),
    ("health", "Sức khỏe"),
    ("family", "Gia đình"),
    ("biz", "Kinh doanh"),
    ("settle", "Định cư"),
    ("team", "Đồng đội"),
    ("quests", "Nhiệm vụ"),
    ("news", "Tin tức, lịch sử"),
    ("map", "Bản đồ cả nước"),
    ("system", "Hệ thống"),
)


def date_line(state) -> str:
    from game import dates
    if not state.climate:
        return f"Lượt {state.turn}"
    c = state.climate
    return f"{dates.text(dates.today(state), weekday=True)} · {c.clock} · {c.phase_name.lower()}"


def wait_turns(app, turns: int, why: str = "") -> None:
    """Cho thời gian trôi từng lượt; dừng khi có kẻ địch, bị đánh, có chuyện."""
    from game import areas
    st = app.state
    hp = st.player.character.health
    done = 0
    for _ in range(turns):
        if st.game_over or getattr(st, "pending_event", None) is not None:
            break
        st.command("wait")
        done += 1
        if st.world and areas.in_combat(st):
            st.log("Có kẻ địch!")
            break
        if st.player.character.health < hp:
            break
    minutes = done * st.data.rules["world"]["minutes_per_turn"]
    if done and why:
        st.log(f"{why} {minutes // 60} giờ {minutes % 60} phút." if minutes >= 60 else f"{why} {minutes} phút.")


def top(app, W: int) -> None:
    pg, cv, st = app.pg, app.cv, app.state
    from game import areas
    r = pg.Rect(0, 0, W, 64)
    cv.rect(r, "top")
    cv.rect(pg.Rect(0, 60, W, 4), "top2")
    cv.text("VIỆT NAM", 18, 10, "title", 18, True)
    cv.text("1858 – 1975", 18, 34, (190, 210, 235), 13)
    x = 200
    cv.text(date_line(st), x, 10, "title", 16, True)
    sub = []
    if st.climate:
        sub.append(st.climate.weather["name"])
    if st.world:
        reg = st.region
        sub.append(f"{reg['name']} ({reg['province']})")
        sub.append(areas.current(st).name)
    elif st.map.name:
        sub.append(st.map.name)
    cv.text(" · ".join(sub), x, 35, (200, 220, 240), 14)
    if app.toast and time.monotonic() < app.toast_until:
        cv.text(app.toast, x + 560, 35, "warn", 14)
    fight = st.world and areas.in_combat(st)
    why = "đang giao tranh" if fight else ""
    btns = [Btn("Chờ 1 giờ", app.act(lambda: wait_turns(app, 12, "Bạn chờ")), not fight and not st.game_over, why),
            Btn("Nghỉ tới buổi sau", app.act(lambda: st.command("rest")), bool(st.climate) and not fight and not st.game_over, why),
            Btn("Sống qua ngày", app.act(lambda: _live(app)), bool(st.climate) and not fight and not st.game_over, why,
                kind="primary")]
    bx = W - 16
    for b in reversed(btns):
        bx -= b.width(cv)
        b.draw(cv, bx, 17)
        bx -= 8


def _live(app) -> None:
    from game.ui import modals
    app.modal(modals.live_options)


def nav(app, H: int) -> None:
    pg, cv, st = app.pg, app.cv, app.state
    cv.rect(pg.Rect(0, 64, 200, H - 64), "nav")
    y = 76
    badges = _badges(st)
    for key, label in NAV:
        r = pg.Rect(8, y, 184, 36)
        sel = app.view == key
        hov = cv.hover(r)
        if sel or hov:
            cv.rect(r, "selected" if sel else "panel2", 6)
        if sel:
            cv.rect(pg.Rect(8, y, 4, 36), "accent", 2)
        cv.text(label, 22, y + 9, "title" if sel else "text", 15, sel)
        b = badges.get(key)
        if b:
            text, col = b
            bw = cv.size_of(text, 12)[0] + 12
            br = pg.Rect(184 - bw, y + 9, bw, 19)
            cv.rect(br, col, 9)
            cv.text(text, br.x + 6, br.y + 2, "title", 12, True)
        cv.hit(r, (lambda k=key: app.go(k)), f"nav:{key}")
        y += 40


def _badges(st) -> dict:
    from game import areas
    out = {}
    c = st.player.character
    pts = c.attribute_points + c.skill_points + c.talent_points
    if pts:
        out["char"] = (f"+{pts}", "good")
    if st.world and areas.in_combat(st):
        out["hub"] = ("!", "bad")
    elif st.world and areas.people(st):
        out["hub"] = (str(len(areas.people(st))), "panel3")
    todo = len(st.wounds_treatable())
    if todo:
        out["health"] = (str(todo), "bad")
    if st.world:
        n = len(st.active_quests())
        if n:
            out["quests"] = (str(n), "panel3")
        if st.story_options():
            out["quests"] = ("!", "warn")
    if st.companions():
        out["team"] = (str(len(st.companions())), "panel3")
    return out


def side(app, W: int, H: int) -> None:
    pg, cv, st = app.pg, app.cv, app.state
    x0 = W - 300
    cv.rect(pg.Rect(x0, 64, 300, H - 64), "panel")
    c = st.player.character
    x, y, w = x0 + 18, 80, 264
    cv.text(c.name, x, y, "title", 20, True)
    y += 28
    from game import aging
    from game.sex import label as sex_label
    bits = [sex_label(st.data, getattr(c, "sex", "")) or ""]
    age = aging.age_of(st) if st.world and getattr(c, "birth", None) else None
    if age is not None:
        bits.append(f"{age} tuổi")
    bits.append(getattr(st, "background_name", "") or "")
    for line in cv.wrap(" · ".join(b for b in bits if b), w, 13):
        cv.text(line, x, y, "muted", 13)
        y += 17
    y += 6
    from game.progression import xp_for_level
    y = _bar(cv, x, y, w, "Máu", c.health, c.health_max, "hp")
    y = _bar(cv, x, y, w, "Resolve", c.resolve, c.resolve_max, "res")
    y = _bar(cv, x, y, w, f"Cấp {c.level}", c.xp, xp_for_level(st.data, c.level + 1), "xp")
    y += 4
    rows = [("Quan tiền", str(st.scrap), "item")]
    wpn = c.active_weapon()
    ammo = ""
    if c.weapon is not None and c.weapon.ammo and c.weapon.ammo != "self":
        ammo = f" ({st.ammo_left(st.player)} viên)"
    rows.append(("Cầm", wpn.name + ammo, "text"))
    rows.append(("Mặc", c.armor.name if c.armor else "không", "text"))
    if c.shield is not None:
        rows.append(("Khiên", c.shield.name, "text"))
    if st.vehicle is not None:
        rows.append(("Xe", f"{st.vehicle.name} ({st.vehicle.fuel_text()})", "text"))
    if st.rads:
        rows.append(("Lam chướng", str(st.rads), "warn"))
    for label, value, col in rows:
        cv.text(label, x, y, "muted", 13)
        wrapped = cv.wrap(value, w - 92, 14)
        for i, line in enumerate(wrapped):
            cv.text(line, x + 92, y + i * 18, col, 14)
        y += 18 * len(wrapped) + 2
    effects = _effects(st)
    if effects:
        y += 6
        cv.text("TRẠNG THÁI", x, y, "accent", 12, True)
        y += 18
        for text, col in effects[:6]:
            for line in cv.wrap(text, w, 13):
                cv.text(line, x, y, col, 13)
                y += 17
    if st.world:
        quests = sorted(st.active_quests(), key=lambda q: not q.story)[:4]
        if quests and y < H - 120:
            y += 6
            cv.text("NHIỆM VỤ", x, y, "accent", 12, True)
            y += 18
            for q in quests:
                if y > H - 60:
                    break
                for line in cv.wrap(("★ " if q.story else "• ") + q.title, w, 13)[:2]:
                    cv.text(line, x, y, "quest" if q.story else "text", 13)
                    y += 17
    team = st.companions()
    if team and y < H - 80:
        y += 6
        cv.text("ĐỒNG ĐỘI", x, y, "accent", 12, True)
        y += 18
        for a in team:
            if y > H - 40:
                break
            cv.text(f"{a.name}  {a.character.health}/{a.character.health_max}", x, y, "good", 13)
            y += 17
    from game import forensics
    track = forensics.track_line(st)
    if track and y < H - 40:
        y += 6
        for line in cv.wrap(track, w, 13)[:3]:
            cv.text(line, x, y, "quest", 13)
            y += 17


def _bar(cv, x, y, w, label, cur, top, col) -> int:
    pg = cv.pg
    cv.text(label, x, y, "muted", 13)
    cv.text(f"{cur}/{top}", x + w - cv.size_of(f"{cur}/{top}", 13)[0], y, "text", 13)
    r = pg.Rect(x, y + 18, w, 8)
    cv.rect(r, "panel3", 4)
    frac = 0 if top <= 0 else max(0.0, min(1.0, cur / top))
    if frac:
        cv.rect(pg.Rect(x, y + 18, max(4, int(w * frac)), 8), col, 4)
    return y + 32


def _effects(st) -> list[tuple[str, str]]:
    from game import wounds as wr
    out = []
    c = st.player.character
    if c.wounds:
        bleed = wr.bleeding(st.data, c)
        out.append((f"{len(c.wounds)} vết thương" + (", đang chảy máu" if bleed else ""), "bad"))
    for s in c.statuses:
        turns = f" ({s.turns_left} lượt)" if s.turns_left is not None else ""
        out.append((s.name + turns, "bad" if s.harmful else "good"))
    if c.addictions:
        out.append(("Nghiện " + ", ".join(a.item_name for a in c.addictions.values()), "bad"))
    return out


BAD_WORDS = ("mất ", "bị ", "chết", "gục", "trúng", "thù địch", "phục kích", "chảy máu", "kẻ địch", "đánh bạn")
GOOD_WORDS = ("được ", "hồi ", "lên cấp", "thành công", "cảm tình +", "lấy:", "nhận ")


def log_color(text: str) -> str:
    low = text.lower()
    if text.startswith("Có chuyện"):
        return "warn"
    if any(w in low for w in BAD_WORDS):
        return "bad"
    if any(w in low for w in GOOD_WORDS):
        return "good"
    return "text"


def log(app, rect) -> None:
    pg, cv, st = app.pg, app.cv, app.state
    cv.rect(rect, "panel")
    cv.rect(pg.Rect(rect.x, rect.y, rect.w, 1), "line")
    cv.text("NHẬT KÝ", rect.x + 22, rect.y + 8, "accent", 12, True)
    msgs = _collapse(st.messages)
    lh = 18
    inner_w = rect.w - 44
    lines: list[tuple[str, str]] = []
    for i, m in enumerate(msgs[-60:]):
        col = log_color(m)
        newest = i >= len(msgs[-60:]) - 3
        for part in cv.wrap(m, inner_w, 14):
            lines.append((part, col if newest else "muted" if col == "text" else col))
    room = (rect.h - 34) // lh
    app.log_scroll = min(app.log_scroll, max(0, len(lines) - room))
    end = len(lines) - app.log_scroll
    shown = lines[max(0, end - room):end]
    y = rect.y + 28
    for text, col in shown:
        cv.text(text, rect.x + 22, y, col, 14)
        y += lh


_LOG_CACHE: dict = {}


def _collapse(messages: list[str]) -> list[str]:
    key = (id(messages), len(messages), messages[-1] if messages else "")
    cached = _LOG_CACHE.get("k")
    if cached is not None and cached[0] == key:
        return cached[1]
    out: list[str] = []
    count = 1
    for m in messages:
        if out and m == out[-1].split(" ×")[0]:
            count += 1
            out[-1] = f"{m} ×{count}"
        else:
            count = 1
            out.append(m)
    _LOG_CACHE["k"] = (key, out)
    return out
