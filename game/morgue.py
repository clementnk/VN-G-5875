"""Bia mộ (morgue): tổng kết một lần chơi khi nhân vật chết hoặc người chơi thoát.

Kiểu roguelike: chết là hết (permadeath). Khi ván kết thúc, `morgue_text`
viết bản tổng kết: ai, xuất thân gì, sống bao lâu, chết vì đâu, đạt cấp mấy,
hạ bao nhiêu kẻ địch, đi qua những vùng nào, cốt truyện tới đâu, quan hệ với
các phe, và vài dòng nhật ký cuối. `write_morgue` ghi nó vào thư mục
`morgue/` và thêm một dòng vào bảng điểm `morgue/scores.txt`.
"""

from __future__ import annotations

import datetime
import re
from pathlib import Path

from game.paths import morgue_dir

MORGUE_DIR = morgue_dir()   # bản exe: thư mục morgue cạnh file exe
STORY_LABELS = {"clue": "đang tìm manh mối", "relic": "đang đi giành cổ vật", "choice": "đang giữ cổ vật, chưa quyết",
                "final": "đang ở trận cuối", "ended": "đã đi tới kết thúc"}


def score(state) -> int:
    """Điểm của một ván: XP, số vùng đã tới, số kẻ địch đã hạ, cốt truyện."""
    c = state.player.character
    regions = len(state.zones) + 1
    story = 0
    if state.world:
        story = ["clue", "relic", "choice", "final", "ended"].index(state.world.history.story.step) * 25
    return c.xp + 5 * regions + 2 * state.kills + story


def morgue_text(state) -> str:
    c = state.player.character
    lines = []
    status = "Còn sống" if state.player.active else "ĐÃ CHẾT"
    from game.sex import label as sex_label
    who = ", ".join(x for x in (sex_label(state.data, getattr(c, "sex", "")), state.background_name) if x)
    lines.append(f"=== {c.name} ({who}) · {status} ===")
    if getattr(state, "dev_used", False):
        lines.append("Ván này có bật chế độ dev (không chết được), điểm chỉ để tham khảo.")
    if state.world:
        from game.history import calendar_year
        lines.append(f"Thế giới: seed {state.world.seed}, năm {calendar_year(state.data, state.world.years)} "
                     f"({state.world.years} năm sau {state.data.history['war_name']}).")
        lines.append(f"Sống {state.turn} lượt, tới ngày {state.climate.day} lúc {state.climate.clock}.")
    else:
        lines.append(f"Bản đồ: {state.map.name}. Sống {state.turn} lượt.")
    if not state.player.active:
        lines.append(f"Chết: {state.death_cause or 'không rõ'}, ở {state.region['name'] if state.region else state.map.name}.")
    lines.append(f"Cấp {c.level}, {c.xp} XP. Hạ {state.kills} kẻ địch. Điểm: {score(state)}.")
    if state.world:
        names = [state.data.regions[r]["name"] for r in [*state.zones, state.region_id]]
        lines.append(f"Đã tới {len(names)} vùng: {', '.join(dict.fromkeys(names))}.")
        h = state.world.history
        lines.append(f"Cốt truyện: {STORY_LABELS[h.story.step]} ({h.story.relic}).")
        if state.ending_text:
            lines.append("Kết thúc: " + state.ending_text)
        lines.append("Các phe:")
        for f in h.alive():
            lines.append(f"  {f.name}: cảm tình {state.reputation.get(f.id, 0):+d}")
    done = [q.title for q in state.quests if q.status == "done"]
    if done:
        lines.append(f"Nhiệm vụ hoàn thành ({len(done)}): " + "; ".join(done[:10]))
    from game.progression import ATTR_SHORT
    stats = [f"{ATTR_SHORT.get(a, a)} {c.attributes[a]}" for a in state.data.rules["attributes"]]
    lines.append("Chỉ số: " + ", ".join(stats))
    if c.talents:
        lines.append("Talent: " + ", ".join(f"{state.data.talents[t]['name']} {r}" for t, r in c.talents.items()))
    lines.append("")
    lines.append("Nhật ký cuối:")
    lines += ["  " + m.strip() for m in state.messages[-12:]]
    return "\n".join(lines) + "\n"


def write_morgue(state, directory: Path = MORGUE_DIR) -> Path:
    """Ghi bia mộ ra file, thêm một dòng vào bảng điểm. Trả về đường dẫn file."""
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    name = re.sub(r"[^\w-]+", "_", state.player.character.name).strip("_") or "nhan_vat"
    path = directory / f"{stamp}_{name}.txt"
    path.write_text(morgue_text(state), encoding="utf-8")
    c = state.player.character
    outcome = "chết: " + (state.death_cause or "không rõ") if not state.player.active else "còn sống"
    with open(directory / "scores.txt", "a", encoding="utf-8") as f:
        dev = " [dev]" if getattr(state, "dev_used", False) else ""
        f.write(f"{score(state):>6}  {c.name} ({state.background_name}), cấp {c.level}, {state.turn} lượt, {outcome}{dev}\n")
    return path


def top_scores(directory: Path = MORGUE_DIR, n: int = 10) -> list[str]:
    path = directory / "scores.txt"
    if not path.exists():
        return []
    rows = [line.rstrip("\n") for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return sorted(rows, key=lambda r: -int(r.split()[0]))[:n]
