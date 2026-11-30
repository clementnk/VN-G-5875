"""Đồng hồ ngày/đêm và thời tiết (Phần 6).

Mỗi lượt của người chơi là `minutes_per_turn` phút. Một ngày chia 4 buổi:
- bình minh 05:00–07:00 và chạng vạng 17:00–19:00: nhìn xa `dusk_fov_radius`
- ban ngày 07:00–17:00: nhìn xa `fov_radius`
- ban đêm 19:00–05:00: nhìn xa `night_fov_radius` (đuốc), kẻ địch cũng
  thấy kém hơn, nhưng gặp gỡ nhiều hơn (`night_encounter_mult`).
Bảng gặp gỡ chỉ phân biệt "day" và "night": bình minh/chạng vạng tính là ngày.

Thời tiết đổi mỗi `weather_change_every` lượt theo bảng `next` (trọng số)
trong weather.json, giống chuỗi Markov. Thời tiết làm giảm tầm nhìn, có thể
mưa (vẽ hạt mưa), rửa bớt khí độc, hoặc mưa chướng khí.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from game.data import GameData
from game.loot import weighted_choice

PHASES = [  # (giờ bắt đầu, id, tên)
    (0, "night", "Đêm"),
    (5, "dawn", "Bình minh"),
    (7, "day", "Ban ngày"),
    (17, "dusk", "Chạng vạng"),
    (19, "night", "Đêm"),
]
MINUTES_PER_DAY = 24 * 60
DAWN, DAY, DUSK, NIGHT = 5 * 60, 7 * 60, 17 * 60, 19 * 60  # phút trong ngày
SKY_ICON = {"day": "☼", "dawn": "☼", "dusk": "☼", "night": "☾"}


@dataclass
class Climate:
    data: GameData
    minutes: int = -1         # phút kể từ 00:00 ngày 1; -1 = giờ xuất phát trong rules
    weather_id: str = ""
    turns_in_weather: int = 0

    def __post_init__(self) -> None:
        w = self.data.rules["world"]
        if self.minutes < 0:
            self.minutes = w["start_hour"] * 60
        if not self.weather_id:
            self.weather_id = w["start_weather"]

    # --- thời gian ----------------------------------------------------------

    @property
    def day(self) -> int:
        return self.minutes // MINUTES_PER_DAY + 1

    @property
    def hour(self) -> int:
        return self.minutes % MINUTES_PER_DAY // 60

    @property
    def clock(self) -> str:
        m = self.minutes % MINUTES_PER_DAY
        return f"{m // 60:02d}:{m % 60:02d}"

    def _phase(self) -> tuple[int, str, str]:
        return [p for p in PHASES if p[0] <= self.hour][-1]

    @property
    def phase(self) -> str:
        """'dawn', 'day', 'dusk' hoặc 'night'."""
        return self._phase()[1]

    @property
    def phase_name(self) -> str:
        return self._phase()[2]

    @property
    def is_night(self) -> bool:
        return self.phase == "night"

    @property
    def light(self) -> int:
        """Độ sáng trời (%) khi vẽ: ban ngày 100, ban đêm `night_light`, bình
        minh/chạng vạng sáng/tối dần theo từng phút."""
        dark = self.data.rules["world"]["night_light"]
        m = self.minutes % MINUTES_PER_DAY
        if DAY <= m < DUSK:
            return 100
        if DAWN <= m < DAY:
            k = (m - DAWN) / (DAY - DAWN)
        elif DUSK <= m < NIGHT:
            k = 1 - (m - DUSK) / (NIGHT - DUSK)
        else:
            return dark
        return round(dark + (100 - dark) * k)

    @property
    def sky_icon(self) -> str:
        return SKY_ICON[self.phase]

    # --- thời tiết ----------------------------------------------------------

    @property
    def weather(self) -> dict:
        return self.data.weather[self.weather_id]

    def fov_radius(self) -> int:
        w = self.data.rules["world"]
        base = {"day": w["fov_radius"], "dawn": w["dusk_fov_radius"], "dusk": w["dusk_fov_radius"],
                "night": w["night_fov_radius"]}[self.phase]
        return max(w["min_fov_radius"], base + self.weather["fov_modifier"])

    def enemy_sight_radius(self) -> int:
        w = self.data.rules["world"]
        day, night = w["enemy_sight_radius"], w["night_enemy_sight_radius"]
        base = {"day": day, "dawn": (day + night) // 2, "dusk": (day + night) // 2, "night": night}[self.phase]
        return max(w["min_fov_radius"], base + self.weather["fov_modifier"])

    def encounter_mult(self) -> float:
        night = self.data.rules["world"]["night_encounter_mult"] if self.is_night else 1.0
        return night * self.weather["encounter_mult"]

    def next_weather(self, rng: random.Random) -> str:
        options = list(self.weather["next"].items())
        return weighted_choice(options, rng, weight=lambda kv: kv[1])[0]

    def tick(self, rng: random.Random) -> list[str]:
        """Trôi một lượt. Trả về các tin nhắn (đổi buổi, đổi thời tiết)."""
        msgs = []
        before = self.phase
        self.minutes += self.data.rules["world"]["minutes_per_turn"]
        if self.phase != before:
            msgs.append({
                "dawn": "Trời hửng sáng.", "day": "Mặt trời đã lên cao.",
                "dusk": "Chiều tà, bóng tối kéo tới.", "night": "Màn đêm buông xuống. Bạn bật đuốc.",
            }[self.phase])
        self.turns_in_weather += 1
        if self.turns_in_weather >= self.data.rules["world"]["weather_change_every"]:
            self.turns_in_weather = 0
            new = self.next_weather(rng)
            if new != self.weather_id:
                self.weather_id = new
                msgs.append(f"Thời tiết đổi: {self.weather['name'].lower()}.")
        return msgs


def today(state) -> int:
    """Ngày hiện tại trong game của một ván (0 với bản đồ vẽ tay, không có đồng hồ)."""
    return state.climate.day if getattr(state, "climate", None) else 0
