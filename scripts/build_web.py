"""Xuất dữ liệu bộ thẻ Reigns (65+ thẻ) và hình nền sang thư mục `docs/` để chạy trực tiếp trên điện thoại qua GitHub Pages."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from game.reigns_data import load_reigns_data


def build_web() -> Path:
    docs = ROOT / "docs"
    assets_out = docs / "assets"
    assets_out.mkdir(parents=True, exist_ok=True)

    # 1. Sao chép ảnh nền lịch sử & bộ 14 chân dung Studio Ghibli sang docs/assets/
    src_assets = ROOT / "assets" / "pixel"
    for png in src_assets.glob("*.png"):
        shutil.copy2(png, assets_out / png.name)
    portraits_out = assets_out / "portraits"
    portraits_out.mkdir(parents=True, exist_ok=True)
    for jpg in (ROOT / "assets" / "portraits").glob("*.jpg"):
        shutil.copy2(jpg, portraits_out / jpg.name)

    # 2. Xuất toàn bộ dữ liệu Reigns (kỷ nguyên, 4 trụ cột, 9 kết cục, 65 thẻ bài) sang docs/game_data.json
    data = load_reigns_data()
    payload = {
        "eras": [
            {
                "id": e.id,
                "name": e.name,
                "start_year": e.start_year,
                "end_year": e.end_year,
                "backdrop": f"assets/{e.backdrop}",
                "accent": list(e.accent),
                "ruler_titles": list(e.ruler_titles),
            }
            for e in data.eras
        ],
        "pillars": [
            {"id": p.id, "name": p.name, "short": p.short, "color": list(p.color)}
            for p in data.pillars
        ],
        "endings": {
            eid: {"id": ed.id, "title": ed.title, "portrait": ed.portrait, "text": ed.text}
            for eid, ed in data.endings.items()
        },
        "cards": [
            {
                "id": c.id,
                "eras": list(c.eras),
                "speaker": c.speaker,
                "role": c.role,
                "portrait": c.portrait,
                "text": c.text,
                "left": {
                    "label": c.left.label,
                    "effects": c.left.effects,
                    "set_flags": list(c.left.set_flags),
                    "next_card": c.left.next_card,
                },
                "right": {
                    "label": c.right.label,
                    "effects": c.right.effects,
                    "set_flags": list(c.right.set_flags),
                    "next_card": c.right.next_card,
                },
                "require_flags": list(c.require_flags),
                "forbid_flags": list(c.forbid_flags),
                "weight": c.weight,
                "unique": c.unique,
                "year_hint": c.year_hint,
            }
            for c in data.cards
        ],
    }
    out_json = docs / "game_data.json"
    out_json.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    # Tạo thêm bản nhúng JS để mở trực tiếp file:// hay mọi trình duyệt đều chạy ngay không bị lỗi CORS
    out_js = docs / "game_data.js"
    out_js.write_text(f"window.VN_REIGNS_DATA = {out_json.read_text(encoding='utf-8')};\n", encoding="utf-8")
    print(f"Built web bundle in {docs}: {len(data.cards)} cards, {len(list(assets_out.glob('*.png')))} images")
    return docs


if __name__ == "__main__":
    build_web()
