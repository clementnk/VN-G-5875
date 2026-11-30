"""Hệ thống tiền tệ 4 bậc kiểu Kingdom Two Crowns tùy biến:

Quy ước tỷ giá cố định (đơn vị nền = 1 đồng đồng = 1 `scrap`):
- 1 đồng đồng (Đồng)      = 1
- 1 đồng bạc (Bạc)        = 10 đồng đồng
- 1 đồng vàng (Vàng)      = 5 đồng bạc  = 50 đồng đồng
- 1 kim cương (Kim cương) = 5 đồng vàng = 250 đồng đồng

Hỗ trợ tách mệnh giá chuẩn, tính tiền thối lại khi đưa dư (`make_change`),
và chuyển đổi sang danh sách hạt xu cho hiệu ứng tung xu / thối tiền.
"""

from __future__ import annotations

COPPER = 1
SILVER = 10
GOLD = 50       # 5 đồng bạc
DIAMOND = 250   # 5 đồng vàng

DENOMS: tuple[str, ...] = ("copper", "silver", "gold", "diamond")
DESC_DENOMS: tuple[str, ...] = ("diamond", "gold", "silver", "copper")

VALUES: dict[str, int] = {
    "copper": COPPER,
    "silver": SILVER,
    "gold": GOLD,
    "diamond": DIAMOND,
}

NAMES: dict[str, str] = {
    "copper": "đồng",
    "silver": "bạc",
    "gold": "vàng",
    "diamond": "kim cương",
}

TITLES: dict[str, str] = {
    "copper": "Đồng",
    "silver": "Bạc",
    "gold": "Vàng",
    "diamond": "Kim cương",
}

SHORT: dict[str, str] = {
    "copper": "Đ",
    "silver": "B",
    "gold": "V",
    "diamond": "KC",
}


def breakdown(amount: int) -> dict[str, int]:
    """Tách tổng số tiền (tính theo đồng đồng) thành 4 mệnh giá gọn nhất."""
    rem = max(0, int(amount))
    d, rem = divmod(rem, DIAMOND)
    g, rem = divmod(rem, GOLD)
    s, c = divmod(rem, SILVER)
    return {"diamond": d, "gold": g, "silver": s, "copper": c}


def value_of(counts: dict[str, int]) -> int:
    """Quy đổi số lượng từng mệnh giá về tổng đồng đồng."""
    return sum(max(0, int(counts.get(k, 0))) * VALUES[k] for k in DENOMS)


def make_change(paid: int, price: int) -> tuple[int, dict[str, int]]:
    """Tính tiền thối lại khi người mua đưa dư (`paid >= price`)."""
    if paid < price:
        raise ValueError(f"Số tiền đưa ({paid}) nhỏ hơn giá ({price}).")
    change = int(paid - price)
    return change, breakdown(change)


def tendered_for_denom(total_scrap: int, price: int, denom: str | None) -> int | None:
    """Tính số tiền đưa khi chọn trả bằng một mệnh giá cụ thể (đưa dư sẽ được thối lại).
    Trả về None nếu không đủ tiền trong túi."""
    if total_scrap < price:
        return None
    if not denom or denom not in VALUES:
        return price
    unit = VALUES[denom]
    # Số đồng tối thiểu của mệnh giá `denom` sao cho >= price
    count = (price + unit - 1) // unit
    need = count * unit
    if total_scrap >= need:
        return need
    # Nếu tổng túi vẫn >= price nhưng không đủ tròn bội số mệnh giá lớn, trả vừa đủ
    return price


def best_affordable_denom(total_scrap: int, preferred: str) -> str | None:
    """Chọn mệnh giá phù hợp để thả 1 xu từ túi: ưu tiên `preferred`, nếu không đủ hạ xuống bậc thấp hơn."""
    if total_scrap <= 0:
        return None
    if preferred in VALUES and total_scrap >= VALUES[preferred]:
        return preferred
    for d in DESC_DENOMS:
        if total_scrap >= VALUES[d]:
            return d
    return None


def fmt(amount: int, compact: bool = False) -> str:
    """Hiển thị số tiền theo 4 bậc dễ đọc (vd: `1 vàng 2 bạc 5 đồng` hoặc `1V 2B 5Đ`)."""
    n = max(0, int(amount))
    if n == 0:
        return "0Đ" if compact else "0 đồng"
    parts = breakdown(n)
    out = []
    for k in DESC_DENOMS:
        v = parts[k]
        if v > 0:
            out.append(f"{v}{SHORT[k]}" if compact else f"{v} {NAMES[k]}")
    return " ".join(out)


def coin_tokens(amount: int, max_coins: int = 12) -> list[str]:
    """Tạo danh sách các đồng xu riêng lẻ để chạy hiệu ứng vật lý tung xu / thối tiền."""
    parts = breakdown(amount)
    tokens: list[str] = []
    for k in DESC_DENOMS:
        for _ in range(parts[k]):
            if len(tokens) >= max_coins:
                return tokens
            tokens.append(k)
    return tokens
