"""Lưới vùng (data/regions.json): khoảng cách và vùng kề, dùng chung cho lịch sử, phe phái,
A-life, quán rượu và nhiệm vụ. Mỗi vùng là một ô (x, y); hai vùng kề nhau khi cách 1 ô
(tính cả đường chéo, khoảng cách Chebyshev)."""

from __future__ import annotations

_NEIGHBORS: dict[tuple[int, str], list[str]] = {}


def _pos(data, r) -> dict:
    return data.regions[r] if isinstance(r, str) else r


def distance(data, a, b) -> int:
    """Khoảng cách giữa hai vùng (id hoặc dict trong regions.json)."""
    ra, rb = _pos(data, a), _pos(data, b)
    return max(abs(ra["x"] - rb["x"]), abs(ra["y"] - rb["y"]))


def neighbors(data, rid: str) -> list[str]:
    """Các vùng kề `rid` (8 hướng), xếp theo id. Có lưu đệm theo bộ dữ liệu."""
    key = (id(data.regions), rid)
    out = _NEIGHBORS.get(key)
    if out is None:
        out = _NEIGHBORS[key] = sorted(o for o in data.regions if o != rid and distance(data, o, rid) == 1)
    return out
