"""Trình nạp & lưu đệm bộ 14 chân dung tranh vẽ tay phong cách Studio Ghibli (`assets/portraits/*.jpg`)."""

from __future__ import annotations

from game.paths import assets_dir

PORTRAIT_THEMES: dict[str, str] = {
    "king": "king.jpg",
    "mandarin": "mandarin.jpg",
    "general": "general.jpg",
    "rebel": "rebel.jpg",
    "scholar": "scholar.jpg",
    "peasant": "peasant.jpg",
    "merchant": "merchant.jpg",
    "healer": "healer.jpg",
    "woman": "woman.jpg",
    "colonial": "colonial.jpg",
    "warlord": "warlord.jpg",
    "artisan": "artisan.jpg",
    "spy": "spy.jpg",
    "hero": "hero.jpg",
}


class PortraitBank:
    """Nạp ảnh chân dung Studio Ghibli từ `assets/portraits/` và lưu đệm theo kích thước."""

    def __init__(self, pg):
        self.pg = pg
        self._raw: dict[str, object] = {}
        self._cache: dict[tuple[str, int], object] = {}

    def get(self, kind: str, size: int = 220):
        k = kind if kind in PORTRAIT_THEMES else "scholar"
        key = (k, size)
        surf = self._cache.get(key)
        if surf is not None:
            return surf
        base = self._raw.get(k)
        if base is None:
            p = assets_dir() / "portraits" / PORTRAIT_THEMES[k]
            if p.exists():
                base = self.pg.image.load(str(p))
            else:
                base = self.pg.Surface((size, size))
                base.fill((228, 214, 188))
            self._raw[k] = base
        surf = self.pg.transform.smoothscale(base, (size, size))
        self._cache[key] = surf
        return surf
