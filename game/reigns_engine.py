"""Bộ máy lõi game thẻ bài Reigns: Việt Nam 1858–1975.

- 4 trụ cột cân bằng (0..100, khởi đầu 50): Dân Tâm, Quân Lực, Ngân Khố, Chính Danh.
- Bất kỳ trụ cột nào chạm 0 hoặc 100 → kết thúc triều đại với sử kiện tương ứng, mở khóa kết cục, ghi vào Biên Niên Sử.
- Giữ vững 4 trụ cột vượt qua năm 1975 → Kết cục chiến thắng "Đất Nước Trọn Niềm Vui (1975)".
- Hệ thống kế nhiệm nối tiếp các triều đại, lưu/tải JSON tự động.
"""

from __future__ import annotations

import json
import random
from dataclasses import asdict, dataclass, field
from pathlib import Path

from game.reigns_data import Card, Choice, EndingDef, Era, ReignsData

SURNAMES = ("Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Võ", "Đặng", "Bùi", "Đỗ", "Phan", "Ngô", "Trương")
GIVEN_NAMES = ("Minh", "Quang", "Hùng", "Kiên", "Thái", "Tâm", "Đức", "Nghĩa", "Trí", "Dũng", "Liên", "Lan", "Hạnh", "Sơn")
PILLAR_IDS = ("people", "military", "treasury", "legitimacy")


@dataclass
class ReignRecord:
    reign_number: int
    ruler_name: str
    ruler_title: str
    start_year: int
    end_year: int
    turns: int
    ending_id: str
    ending_title: str
    victory: bool = False

    @property
    def years_ruled(self) -> int:
        return max(1, self.end_year - self.start_year)


@dataclass
class SwipeResult:
    side: str
    choice: Choice
    deltas: dict[str, int]
    ending: EndingDef | None
    era_changed: Era | None


class ReignsState:
    def __init__(self, data: ReignsData, seed: int | None = None):
        self.data = data
        self.seed = seed if seed is not None else random.randint(1, 999_999)
        self.rng = random.Random(self.seed)

        self.reign_number: int = 1
        self.ruler_name: str = ""
        self.ruler_title: str = ""
        self.start_year: int = 1858
        self.year: int = 1858
        self.turn: int = 0
        self.pillars: dict[str, int] = {pid: 50 for pid in PILLAR_IDS}
        self.flags: set[str] = set()
        self.used_unique: set[str] = set()
        self.recent_cards: list[str] = []
        self.queued_card_id: str = ""
        self.current_card: Card | None = None
        self.ending: EndingDef | None = None
        self.last_deltas: dict[str, int] = {}

        # Tiến trình xuyên suốt nhiều triều đại
        self.chronicle: list[ReignRecord] = []
        self.unlocked_endings: set[str] = set()
        self.best_years: int = 0
        self.best_turns: int = 0

        self._begin_reign(start_year=1858)

    @property
    def era(self) -> Era:
        return self.data.era_for_year(self.year)

    @property
    def game_over(self) -> bool:
        return self.ending is not None

    def _roll_ruler(self, era: Era) -> tuple[str, str]:
        name = f"{self.rng.choice(SURNAMES)} {self.rng.choice(GIVEN_NAMES)}"
        title = self.rng.choice(era.ruler_titles)
        return name, title

    def _begin_reign(self, start_year: int = 1858) -> None:
        self.start_year = max(1858, min(1970, start_year))
        self.year = self.start_year
        self.turn = 0
        self.pillars = {pid: 50 for pid in PILLAR_IDS}
        self.flags.clear()
        self.used_unique.clear()
        self.recent_cards.clear()
        self.queued_card_id = ""
        self.ending = None
        self.last_deltas = {}
        self.ruler_name, self.ruler_title = self._roll_ruler(self.era)
        self.current_card = self._draw_card()

    def next_successor(self) -> None:
        """Bắt đầu triều đại kế nhiệm sau khi kết thúc ván hiện tại."""
        self.reign_number += 1
        # Nếu vừa thắng 1975 hoặc đang ở cuối lịch sử thì khởi đầu lại từ 1858;
        # nếu thất bại giữa chừng, người kế nhiệm tiếp nối ở mốc kỷ nguyên phù hợp (hoặc 1858 nếu mới đầu).
        if self.ending is not None and self.ending.id == "victory_1975":
            nxt_year = 1858
        elif self.year >= 1965:
            nxt_year = 1858
        else:
            nxt_year = 1858
        self._begin_reign(start_year=nxt_year)

    def _card_eligible(self, card: Card, era_id: str) -> bool:
        if era_id not in card.eras:
            return False
        if card.unique and card.id in self.used_unique:
            return False
        if card.require_flags and not all(f in self.flags for f in card.require_flags):
            return False
        if card.forbid_flags and any(f in self.flags for f in card.forbid_flags):
            return False
        return True

    def _draw_card(self) -> Card:
        if self.queued_card_id and self.queued_card_id in self.data.cards_by_id:
            nxt = self.data.cards_by_id[self.queued_card_id]
            self.queued_card_id = ""
            if not (nxt.unique and nxt.id in self.used_unique):
                return nxt

        era_id = self.era.id
        pool = [c for c in self.data.cards if self._card_eligible(c, era_id)]
        if not pool:
            pool = [c for c in self.data.cards if era_id in c.eras] or list(self.data.cards)

        # Tránh lặp lại 6 thẻ vừa xuất hiện
        fresh = [c for c in pool if c.id not in self.recent_cards[-6:]]
        candidates = fresh if fresh else pool

        # Ưu tiên nhẹ thẻ có year_hint gần năm hiện tại
        weights: list[float] = []
        for c in candidates:
            w = float(max(1, c.weight))
            if c.year_hint is not None and abs(c.year_hint - self.year) <= 5:
                w *= 2.4
            weights.append(w)

        picked = self.rng.choices(candidates, weights=weights, k=1)[0]
        return picked

    def preview_dots(self, side: str) -> dict[str, int]:
        """Trả về mức độ ảnh hưởng (0: không, 1: nhỏ, 2: lớn) cho chấm chỉ báo phía trên 4 biểu tượng (kiểu Reigns)."""
        if self.current_card is None or self.game_over:
            return {pid: 0 for pid in PILLAR_IDS}
        choice = self.current_card.left if side == "left" else self.current_card.right
        out: dict[str, int] = {}
        for pid in PILLAR_IDS:
            val = abs(int(choice.effects.get(pid, 0)))
            out[pid] = 2 if val >= 15 else (1 if val > 0 else 0)
        return out

    def swipe(self, side: str) -> SwipeResult:
        """Thực hiện lựa chọn trái ('left') hoặc phải ('right')."""
        if self.game_over or self.current_card is None:
            raise RuntimeError("Không thể lật thẻ khi triều đại đã kết thúc.")
        if side not in ("left", "right"):
            raise ValueError(f"Hướng chọn không hợp lệ: {side}")

        card = self.current_card
        choice = card.left if side == "left" else card.right
        old_era = self.era

        if card.unique:
            self.used_unique.add(card.id)
        self.recent_cards.append(card.id)
        if len(self.recent_cards) > 16:
            self.recent_cards = self.recent_cards[-16:]

        deltas: dict[str, int] = {}
        for pid in PILLAR_IDS:
            d = int(choice.effects.get(pid, 0))
            if d != 0:
                before = self.pillars[pid]
                self.pillars[pid] = max(0, min(100, before + d))
                deltas[pid] = self.pillars[pid] - before
        self.last_deltas = deltas

        for fl in choice.set_flags:
            self.flags.add(fl)
        if choice.next_card:
            self.queued_card_id = choice.next_card

        self.turn += 1
        # Mỗi quyết định đẩy dòng lịch sử tiến 2–3 năm để đi trọn 1858 → 1975 trong ~45 lượt căng thẳng!
        self.year = min(1975, self.year + self.rng.choice((2, 2, 3)))

        ending = self._check_ending()
        era_changed = self.era if (ending is None and self.era.id != old_era.id) else None

        if ending is not None:
            self.ending = ending
            self.current_card = None
            self._record_reign(ending)
        else:
            self.current_card = self._draw_card()

        return SwipeResult(side=side, choice=choice, deltas=deltas, ending=ending, era_changed=era_changed)

    def _check_ending(self) -> EndingDef | None:
        for pid in PILLAR_IDS:
            v = self.pillars[pid]
            if v <= 0:
                return self.data.endings[f"{pid}_low"]
            if v >= 100:
                return self.data.endings[f"{pid}_high"]
        if self.year >= 1975:
            return self.data.endings["victory_1975"]
        return None

    def _record_reign(self, ending: EndingDef) -> None:
        rec = ReignRecord(
            reign_number=self.reign_number,
            ruler_name=self.ruler_name,
            ruler_title=self.ruler_title,
            start_year=self.start_year,
            end_year=self.year,
            turns=self.turn,
            ending_id=ending.id,
            ending_title=ending.title,
            victory=(ending.id == "victory_1975"),
        )
        self.chronicle.insert(0, rec)
        self.chronicle = self.chronicle[:25]
        self.unlocked_endings.add(ending.id)
        self.best_years = max(self.best_years, rec.years_ruled)
        self.best_turns = max(self.best_turns, rec.turns)

    def to_dict(self) -> dict:
        return {
            "version": 4,
            "seed": self.seed,
            "reign_number": self.reign_number,
            "ruler_name": self.ruler_name,
            "ruler_title": self.ruler_title,
            "start_year": self.start_year,
            "year": self.year,
            "turn": self.turn,
            "pillars": dict(self.pillars),
            "flags": sorted(self.flags),
            "used_unique": sorted(self.used_unique),
            "recent_cards": list(self.recent_cards),
            "queued_card_id": self.queued_card_id,
            "current_card_id": self.current_card.id if self.current_card else "",
            "ending_id": self.ending.id if self.ending else "",
            "chronicle": [asdict(r) for r in self.chronicle],
            "unlocked_endings": sorted(self.unlocked_endings),
            "best_years": self.best_years,
            "best_turns": self.best_turns,
        }

    def save(self, path: Path) -> bool:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
            return True
        except OSError:
            return False

    @classmethod
    def load(cls, path: Path, data: ReignsData) -> "ReignsState | None":
        if not path.exists():
            return None
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(raw, dict) or raw.get("version") != 4:
            return None
        st = cls(data, seed=int(raw.get("seed", 1)))
        st.reign_number = max(1, int(raw.get("reign_number", 1)))
        st.ruler_name = str(raw.get("ruler_name", st.ruler_name))
        st.ruler_title = str(raw.get("ruler_title", st.ruler_title))
        st.start_year = int(raw.get("start_year", 1858))
        st.year = int(raw.get("year", 1858))
        st.turn = int(raw.get("turn", 0))
        p_raw = raw.get("pillars", {})
        st.pillars = {pid: max(0, min(100, int(p_raw.get(pid, 50)))) for pid in PILLAR_IDS}
        st.flags = set(raw.get("flags", ()))
        st.used_unique = set(raw.get("used_unique", ()))
        st.recent_cards = list(raw.get("recent_cards", ()))
        st.queued_card_id = str(raw.get("queued_card_id", ""))
        eid = str(raw.get("ending_id", ""))
        st.ending = data.endings.get(eid) if eid else None
        cid = str(raw.get("current_card_id", ""))
        if st.ending is None:
            st.current_card = data.cards_by_id.get(cid) or st._draw_card()
        else:
            st.current_card = None
        st.chronicle = [ReignRecord(**r) for r in raw.get("chronicle", []) if isinstance(r, dict)]
        st.unlocked_endings = set(raw.get("unlocked_endings", ()))
        st.best_years = int(raw.get("best_years", 0))
        st.best_turns = int(raw.get("best_turns", 0))
        return st
