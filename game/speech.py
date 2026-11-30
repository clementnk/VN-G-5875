"""Cách NPC xưng hô với người chơi.

- Đồng đội và người quen (đã nói chuyện tử tế, đã được cứu, người được hộ tống):
  gọi người chơi là "cậu", xưng "tôi".
- Người lạ: tùy thiện cảm. Thù địch thì "mày" / "tao". Trung lập thì tính thiện
  cảm = cảm tình của phe họ với người chơi + tính khí riêng của người đó (cố định
  theo tên, trong khoảng ±`temper`); từ `polite_min` trở lên thì "cậu" / "tôi",
  thấp hơn thì "mày" / "tao". Người nổi tiếng (famous.py) vốn tử tế: cộng thêm
  `famous_bonus` thiện cảm.

Giới tính (sex.py): gọi lịch sự là "cậu" với nam, "cô" với nữ; {ke} là "thằng kia" /
"con kia". Mỗi loại NPC có thể cộng/trừ thiện cảm tùy giới của người chơi (và của chính họ).

Câu thoại trong JSON dùng chỗ trống {toi} {Toi} {cau} {Cau} {ke} {Ke} (chữ hoa ở đầu câu),
cùng các chỗ trống khác như {name}. Xem `line`.
"""

from __future__ import annotations

import random
import zlib

from game import sex as sex_mod

POLITE = ("tôi", "cậu")
RUDE = ("tao", "mày")

# Câu mở đầu khi người lạ được hỏi chuyện, và câu kẻ thù gạt phắt đi.
TALK_GREET_POLITE = ["{Cau} hỏi gì thì hỏi nhanh, {toi} còn phải đi.", "Chào {cau}. Đường xa tới đây hả?",
                     "{Cau} không giống dân quanh đây. {Toi} nói cho mà nghe."]
TALK_GREET_RUDE = ["Nhìn cái gì? {Cau} muốn gì thì nói lẹ.", "{Toi} không quen {cau}. Hỏi một câu rồi biến.",
                   "Đứng xa ra. {Toi} nói vậy thôi đó."]
TALK_REFUSE = ["Câm miệng! {Toi} không nói chuyện với {cau}.", "Nói nữa {toi} bắn bỏ {cau}!",
               "{Cau} tưởng vài câu là {toi} tha à?"]


def capfirst(text: str) -> str:
    """Viết hoa chữ đầu, giữ nguyên phần còn lại (khác str.capitalize, không hạ chữ hoa của tên riêng)."""
    return text[:1].upper() + text[1:]


def _cfg(state) -> dict:
    return state.data.rules.get("speech", {"polite_min": 0, "temper": 25, "know_after_talk": True, "famous_bonus": 20})


def temper(state, actor) -> int:
    """Tính khí riêng của một người lạ: cố định theo tên, trong khoảng ±temper."""
    t = int(_cfg(state)["temper"])
    if t <= 0:
        return 0
    return zlib.crc32(actor.name.encode("utf-8")) % (2 * t + 1) - t


def goodwill(state, actor) -> int:
    """Thiện cảm của người này với người chơi (chỉ có nghĩa với người lạ)."""
    if state.hostile(actor):
        return -100
    if getattr(actor, "attitude", "") == "friendly":
        return 100
    rep = state.reputation.get(actor.faction, 0) if actor.faction else 0
    bonus = int(_cfg(state).get("famous_bonus", 0)) if getattr(actor, "famous", "") else 0
    from game import rumors
    return rep + temper(state, actor) + bonus + sex_mod.goodwill(state, actor) + rumors.goodwill(state, actor)


def familiar(actor) -> bool:
    return bool(actor.companion or getattr(actor, "acquainted", False) or getattr(actor, "attitude", "") == "friendly")


def polite(state, actor) -> bool:
    """Người này nói chuyện lịch sự với người chơi ("tôi" / "cậu"·"cô") hay không ("tao" / "mày")."""
    if familiar(actor):
        return True
    if state.hostile(actor):
        return False
    return goodwill(state, actor) >= int(_cfg(state)["polite_min"])


def _player_sexdef(state) -> dict | None:
    sx = sex_mod.player_sex(state)
    return state.data.sex["sexes"][sx] if state.data.sex and sx in sex_mod.SEXES else None


def pronouns(state, actor) -> tuple[str, str]:
    """(xưng, gọi người chơi): ("tôi", "cậu"/"cô") hoặc ("tao", "mày")."""
    if not polite(state, actor):
        return RUDE
    d = _player_sexdef(state)
    return (POLITE[0], d["polite"]) if d else POLITE


def words(state, actor) -> dict[str, str]:
    me, you = pronouns(state, actor)
    d = _player_sexdef(state)
    ke = d["rude_noun"] if d else "đứa kia"
    return {"toi": me, "Toi": me.capitalize(), "cau": you, "Cau": you.capitalize(), "ke": ke, "Ke": ke.capitalize()}


def line(state, actor, template: str, **kw) -> str:
    """Điền {toi}/{cau} (và các chỗ trống khác) theo cách người này xưng hô."""
    return template.format(name=actor.name, **words(state, actor), **kw)


def rng_line(state, actor, options: list[str]) -> str:
    """Chọn một câu cố định theo lượt và người nói (không làm lệch RNG của game)."""
    return random.Random(f"{actor.name}:{state.turn}:line").choice(options)


def say(state, actor, template: str, **kw) -> str:
    """Ghi câu nói vào nhật ký dạng: Tên: "câu nói"."""
    text = line(state, actor, template, **kw)
    state.log(f"{actor.name}: \"{text}\"")
    return text
