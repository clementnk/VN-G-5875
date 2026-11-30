"""5 ngăn kéo gọn phong cách Kingdom Two Crowns phủ trực tiếp lên thế giới pixel toàn màn hình.

Thay thế 13 màn bảng biểu Football Manager cũ bằng 5 cửa sổ gộp mạch lạc:
- `bag`    ([I] Hành trang): Túi đồ · Sức khỏe · Chỉ số · Chế đồ
- `camp`   ([T] Đoàn & Trại): Đồng đội · Khu định cư · Gia đình
- `world`  ([N] Thế sự): Nhiệm vụ · Phe phái · Lịch sử · Xếp hạng · Tin đồn · Nhật ký
- `map`    ([M] Bản đồ cả nước): 61 vùng Việt Nam & đi nhanh
- `system` ([Esc] Hệ thống): Lưu/thoát · Đồ họa & FPS · Chiến đấu · Trợ giúp
"""

from __future__ import annotations

from game.ui.widgets import Btn, Buttons, Gap, H, P, Page

DRAWERS = ("bag", "camp", "world", "map", "system")

# Bí danh tương thích cho mọi nút nội bộ (app.go("inv"), app.go("team"), app.go("settle")...)
ALIASES: dict[str, tuple[str, dict]] = {
    "inv": ("bag", {"tab": "inv"}),
    "health": ("bag", {"tab": "health"}),
    "char": ("bag", {"tab": "char"}),
    "craft": ("bag", {"tab": "craft"}),
    "team": ("camp", {"tab": "team"}),
    "settle": ("camp", {"tab": "settle"}),
    "family": ("camp", {"tab": "family"}),
    "quests": ("world", {"tab": "quests"}),
    "news": ("world", {"tab": "factions"}),
}


def resolve(view: str, params: dict) -> tuple[str, dict]:
    if view in ALIASES:
        target, defaults = ALIASES[view]
        merged = dict(defaults)
        merged.update(params)
        return target, merged
    return view, params


def _tabbed(app, title: str, view: str, tabs: tuple[tuple[str, str], ...], default: str, builders: dict) -> Page:
    tab = app.params.get("tab", default)
    if tab not in builders:
        tab = default
    inner: Page = builders[tab](app)
    pg = Page(title, subtitle=inner.subtitle)
    pg.add(Buttons([
        Btn(label, (lambda k=key: app.go(view, tab=k)), selected=tab == key)
        for key, label in tabs
    ]))
    pg.add(Gap(4))
    pg.add(*inner.blocks)
    return pg


def _bag(app) -> Page:
    from game.ui import sheets
    tabs = (("inv", "Túi đồ"), ("health", "Sức khỏe"), ("char", "Chỉ số & Kỹ năng"), ("craft", "Chế đồ"))
    builders = {"inv": sheets.inventory, "health": sheets.health, "char": sheets.character, "craft": sheets.craft}
    return _tabbed(app, "Hành trang & Nhân vật", "bag", tabs, "inv", builders)


def _camp(app) -> Page:
    from game.ui import life
    tabs = (("team", "Đồng đội"), ("settle", "Khu định cư"), ("family", "Gia đình"))
    builders = {"team": life.team, "settle": life.settlement, "family": life.family}
    return _tabbed(app, "Đoàn tùy tùng & Trại", "camp", tabs, "team", builders)


def _log_page(app) -> Page:
    from game.ui.panels import log_color
    st = app.state
    pg = Page("Nhật ký hành trình", subtitle="Các sự kiện gần đây trên đường đi.")
    msgs = list(reversed(st.messages[-80:]))
    if not msgs:
        pg.add(P("Chưa có ghi chép nào.", "muted"))
    for m in msgs:
        pg.add(P("• " + m, log_color(m), "small"))
    return pg


def _world(app) -> Page:
    from game.ui import screens_world
    tabs = (
        ("quests", "Nhiệm vụ"),
        ("factions", "Phe phái"),
        ("chronicle", "Lịch sử"),
        ("ranking", "Xếp hạng"),
        ("rumors", "Tin đồn"),
        ("log", "Nhật ký"),
    )

    def news_sub(sub_tab: str):
        def run(a):
            old = a.params
            a.params = {"tab": sub_tab}
            try:
                p = screens_world.news(a)
                # Bỏ hàng nút tab trùng của screens_world.news để dùng thanh tab chung gọn gàng
                if p.blocks and isinstance(p.blocks[0], Buttons):
                    p.blocks = p.blocks[1:]
                return p
            finally:
                a.params = old
        return run

    builders = {
        "quests": screens_world.quests,
        "factions": news_sub("factions"),
        "chronicle": news_sub("chronicle"),
        "ranking": news_sub("ranking"),
        "rumors": news_sub("rumors"),
        "log": _log_page,
    }
    return _tabbed(app, "Thế sự · Chính trị & Lịch sử", "world", tabs, "quests", builders)


def build(app, view: str) -> Page:
    from game.ui import screens_world
    table = {
        "bag": _bag,
        "camp": _camp,
        "world": _world,
        "map": screens_world.world_map,
        "system": screens_world.system,
    }
    fn = table.get(view)
    if fn is None:
        return Page("?", [P(f"Không có màn '{view}'.")])
    return fn(app)
