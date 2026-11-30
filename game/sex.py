"""Giới tính sinh học (Nam / Nữ) của người chơi và NPC, và cách NPC phản ứng (data/sex.json).

- Người chơi chọn Nam hoặc Nữ khi tạo nhân vật (`Character.sex`). Nhân vật ngẫu nhiên có
  giới tính ngẫu nhiên và tên hợp giới (đệm "Văn" / "Thị"...).
- NPC là người (tag `human`, trừ người hoá dại) có giới tính riêng, gán lần đầu cần tới,
  cố định theo seed + vùng + chỗ sinh ra. Thú, máy móc, người hoá dại: không có (`""`).
- Xưng hô (speech.py): người lịch sự gọi người chơi nam là "cậu", nữ là "cô"; câu của kẻ
  thù có chỗ trống {ke} = "thằng kia" / "con kia".
- Mỗi loại NPC có luật riêng trong `reactions` (theo id trong enemies.json, hoặc "famous"):
  mỗi luật khớp theo giới của người chơi (`player`) và có thể cả giới của NPC (`npc`);
  các luật khớp được cộng dồn:
    goodwill       cộng vào thiện cảm (quyết định xưng hô lịch sự hay không)
    persuade       cộng/trừ xúc xắc khi thuyết phục kẻ thù thôi đánh
    underestimate  khinh địch: đòn đầu tiên người chơi đánh nó được thêm bấy nhiêu xúc xắc
    lines          câu nói khi nó mới thấy người chơi (nói một lần)
"""

from __future__ import annotations

import random

MALE, FEMALE = "male", "female"
SEXES = (MALE, FEMALE)


def cfg(data) -> dict:
    return data.sex


def label(data, sex: str) -> str:
    """'Nam' / 'Nữ' (rỗng nếu chưa có giới tính)."""
    return cfg(data)["sexes"][sex]["name"] if sex in SEXES else ""


def random_sex(rng: random.Random) -> str:
    return rng.choice(SEXES)


def random_name(data, rng: random.Random, sex: str) -> str:
    """Họ + tên đệm + tên hợp với giới tính. Họ lấy từ history.json."""
    s = cfg(data)["sexes"][sex if sex in SEXES else MALE]
    return f"{rng.choice(data.history['surnames'])} {rng.choice(s['middle'])} {rng.choice(s['given'])}"


def short_name(data, rng: random.Random, sex: str) -> str:
    """Họ + tên (cho người dân định cư)."""
    s = cfg(data)["sexes"][sex if sex in SEXES else MALE]
    return f"{rng.choice(data.history['surnames'])} {rng.choice(s['given'])}"


def has_sex(actor) -> bool:
    """Chỉ người mới có giới tính trong game (không tính người hoá dại, thú, máy)."""
    return actor.is_player or ("human" in actor.tags and "feral" not in actor.tags)


def of(state, actor) -> str:
    """Giới tính của một actor; NPC chưa có thì gán (cố định theo seed, vùng, chỗ sinh ra)."""
    c = actor.character
    sex = getattr(c, "sex", "")
    if sex or not has_sex(actor):
        return sex
    seed = state.world.seed if state.world else 0
    fixed = state.data.enemies.get(actor.kind, {}).get("sex")      # lính Tây, lính lệ năm 1858: chỉ đàn ông
    if fixed:
        c.sex = fixed
        return c.sex
    rng = random.Random(f"{seed}:{state.region_id}:{actor.kind}:{actor.home}:{actor.name}:sex")
    c.sex = FEMALE if rng.random() < cfg(state.data)["npc_female_chance"] else MALE
    return c.sex


def player_sex(state) -> str:
    return getattr(state.player.character, "sex", "")


def _rules_for(state, actor) -> list[dict]:
    reactions = cfg(state.data)["reactions"]
    key = "famous" if getattr(actor, "famous", "") else actor.kind
    return reactions.get(key, {}).get("rules", [])


def matching(state, actor) -> list[dict]:
    """Các luật phản ứng khớp giới của người chơi (và của NPC nếu luật có ghi)."""
    me = player_sex(state)
    if not me or actor.is_player or actor.companion or not has_sex(actor):
        return []
    out = []
    for r in _rules_for(state, actor):
        if r["player"] != me:
            continue
        if "npc" in r and r["npc"] != of(state, actor):
            continue
        out.append(r)
    return out


def effect(state, actor, key: str) -> int:
    return sum(int(r.get(key, 0)) for r in matching(state, actor))


def goodwill(state, actor) -> int:
    return effect(state, actor, "goodwill")


def persuade(state, actor) -> int:
    return effect(state, actor, "persuade")


def underestimate(state, actor) -> int:
    """Xúc xắc thêm cho đòn đầu của người chơi nếu NPC này còn khinh địch."""
    if getattr(actor, "sized_up", False):
        return 0
    return effect(state, actor, "underestimate")


def remark(state, actor) -> str | None:
    """Câu NPC nói khi mới thấy người chơi (chỉ một lần mỗi người). Trả về câu đã nói."""
    if getattr(actor, "remarked", False):
        return None
    actor.remarked = True
    lines = [ln for r in matching(state, actor) for ln in r.get("lines", [])]
    if not lines:
        return None
    from game import speech
    return speech.say(state, actor, speech.rng_line(state, actor, lines))
