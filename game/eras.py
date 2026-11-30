"""Thời kỳ của đồ vật: món nào có ở Việt Nam vào năm nào (trường `era` trong dữ liệu).

Vũ khí, giáp, vật phẩm, xe có thể ghi `"era": [năm đầu, năm cuối]`. Không ghi thì có
suốt 1858–1975 (dao, gậy, gạo, muối...). `[9999, 9999]` nghĩa là không bao giờ xuất hiện
trong bối cảnh lịch sử (chỉ giữ cho cơ chế và cho mod).

Năm hiện tại của ván đặt vào `data.runtime["year"]` (GameState làm mỗi ngày mới, xem
`world.GameState.day_hooks`). Bảng loot, hàng của người buôn, đồ khởi đầu theo nghề đều
lọc qua `available`: chưa tới năm thì chưa có, quá năm cuối thì không còn.
"""

from __future__ import annotations

FIRST_YEAR, LAST_YEAR = 1858, 1975


def current_year(data) -> int:
    rt = getattr(data, "runtime", None) or {}
    return rt.get("year") or FIRST_YEAR


def definition(data, kind: str, item_id: str) -> dict | None:
    """Định nghĩa của một món theo loại ("weapon", "armor", "item", "vehicle")."""
    table = {"weapon": data.weapons, "armor": data.armor, "item": data.items,
             "vehicle": getattr(data, "vehicles", None) or {}}.get(kind)
    if table is None:
        return None
    if isinstance(table, dict):
        return table.get(item_id)
    return next((v for v in table if v.get("id") == item_id), None)


def span(defn: dict | None) -> tuple[int, int]:
    if not defn or "era" not in defn:
        return FIRST_YEAR, LAST_YEAR
    lo, hi = defn["era"]
    return lo, hi


def available(defn: dict | None, year: int) -> bool:
    lo, hi = span(defn)
    return lo <= year <= hi


def has(data, kind: str, item_id: str, year: int | None = None) -> bool:
    """Món `item_id` loại `kind` có ở năm `year` (mặc định năm hiện tại của ván) không."""
    return available(definition(data, kind, item_id), current_year(data) if year is None else year)


def entry_ok(data, entry: dict, year: int | None = None) -> bool:
    """Một mục bảng loot (kind weapon/armor/item) có dùng được ở năm này không. Mục khác luôn được."""
    if entry.get("kind") in ("weapon", "armor", "item"):
        return has(data, entry["kind"], entry["id"], year)
    return True


def substitute(data, kind: str, item_id: str | None, year: int | None = None) -> str | None:
    """Món đúng thời kỳ thay cho `item_id` ("weapon" / "armor"): còn dùng được thì giữ nguyên;
    hết thời thì theo chuỗi `next` (súng Minié → Chassepot → Gras → Lebel → MAS-36 → CKC...),
    không có thì lấy món cùng nhóm (vũ khí: cùng loại, cùng tầm; giáp: cùng chỗ mặc) mới nhất
    của năm đó. Không có món nào hợp (khiên sau 1930...) thì trả về None (vũ khí: dao găm)."""
    if not item_id:
        return item_id
    year = current_year(data) if year is None else year
    d = definition(data, kind, item_id)
    if d is None or available(d, year):
        return item_id
    seen = {item_id}
    cur = d
    while cur.get("next") and cur["next"] not in seen:
        seen.add(cur["next"])
        cur = definition(data, kind, cur["next"])
        if cur is None:
            break
        if available(cur, year):
            return cur["id"]
    table = data.weapons if kind == "weapon" else data.armor
    if kind == "weapon":
        pool = [w for w in table.values() if w["category"] == d["category"] and w.get("range") == d.get("range")
                and w.get("origin") != "natural" and available(w, year)]
        pool = pool or [w for w in table.values() if w["category"] == d["category"] and w.get("origin") != "natural"
                        and available(w, year)]
    else:
        pool = [a for a in table.values() if a["slot"] == d["slot"] and available(a, year)]
    if not pool:
        return "dao_gam" if kind == "weapon" else None
    return max(pool, key=lambda x: (span(x)[0], x["id"]))["id"]


def era_name(defn: dict, year: int) -> str:
    """Tên theo thời kỳ (`era_names`: [[từ năm, tên], ...]) của một loại người, không có thì tên gốc."""
    name = defn.get("name", "")
    for start, n in sorted(defn.get("era_names", []), key=lambda x: x[0]):
        if year >= start:
            name = n
    return name
