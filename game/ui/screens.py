"""Các màn chính theo menu bên trái: `build(app, tên)` trả về Page của màn đó."""

from __future__ import annotations

from game.ui.widgets import P, Page


def build(app, view: str) -> Page:
    from game.ui import hub, life, screens_world, sheets
    table = {
        "hub": hub.page,
        "char": sheets.character,
        "inv": sheets.inventory,
        "craft": sheets.craft,
        "health": sheets.health,
        "family": life.family,
        "biz": life.business,
        "settle": life.settlement,
        "team": life.team,
        "quests": screens_world.quests,
        "news": screens_world.news,
        "map": screens_world.world_map,
        "system": screens_world.system,
    }
    fn = table.get(view)
    if fn is None:
        return Page("?", [P(f"Không có màn '{view}'.")])
    return fn(app)
