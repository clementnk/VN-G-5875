"""Mục NHÂN VẬT trong file lưu (save.py): chỉ số người chơi ở dạng chữ, sửa được bằng Notepad.

Lúc lưu, `stats_of` ghi ra thông tin của người chơi (tên, giới tính, cấp, kinh nghiệm, máu,
tinh thần, chỉ số, kỹ năng, talent, điểm chưa dùng, quan tiền, lam chướng, vật phẩm, cảm tình
các phe) kèm hướng dẫn và danh sách tên gọi. Lúc tải, `apply_stats` đọc lại mục đó và áp vào
ván: số nào đổi thì dùng số mới; số sai (không phải số, ngoài giới hạn, tên không có trong
game) thì bỏ qua và báo trong nhật ký, không làm hỏng ván.
"""

from __future__ import annotations

LIMITS = {"attribute": (0, 10), "skill": (0, 10), "level": (1, 99), "reputation": (-100, 100)}

GUIDE = ("Sửa các số bên dưới rồi lưu file (giữ đúng dấu ngoặc, dấu phẩy của JSON). Lần sau mở game, "
         "ván này dùng số mới. Chỉ số và kỹ năng từ 0 tới 10; cảm tình phe từ -100 tới 100; máu và tinh thần "
         "không vượt mức tối đa (máu_tối_đa, tinh_thần_tối_đa tính theo chỉ số, chỉ để xem). Thêm vật phẩm: ghi id (xem _danh_sách.vật_phẩm) "
         "và số lượng; số 0 là bỏ món đó. Đừng sửa phần DỮ LIỆU VÁN ở cuối file.")


def stats_of(state) -> dict:
    """Thông tin người chơi để ghi vào mục NHÂN VẬT."""
    from game.progression import ATTR_SHORT
    d = state.data
    c = state.player.character
    names = {
        "chỉ_số": {a: f"{ATTR_SHORT.get(a, a)}" for a in d.rules["attributes"]},
        "kỹ_năng": {k: v["name"] for k, v in d.skills.items()},
        "talent": {k: f"{v['name']} (tối đa bậc {len(v.get('ranks', [])) or 1})" for k, v in d.talents.items()},
        "giới_tính": {"male": "Nam", "female": "Nữ"},
        "vật_phẩm": {k: v["name"] for k, v in d.items.items()},
    }
    if state.world:
        names["phe"] = {fid: f.name for fid, f in state.world.history.factions.items()}
    return {
        "_hướng_dẫn": GUIDE,
        "tên": c.name,
        "giới_tính": getattr(c, "sex", ""),
        "cấp": c.level,
        "kinh_nghiệm": c.xp,
        "máu": c.health,
        "máu_tối_đa": c.health_max,
        "tinh_thần": c.resolve,
        "tinh_thần_tối_đa": c.resolve_max,
        "chỉ_số": {a: c.attributes.get(a, 0) for a in d.rules["attributes"]},
        "kỹ_năng": {k: c.skills.get(k, 0) for k in d.skills},
        "talent": dict(c.talents),
        "điểm_chưa_dùng": {"chỉ_số": c.attribute_points, "kỹ_năng": c.skill_points, "talent": c.talent_points},
        "phế_liệu": state.scrap,
        "phóng_xạ": state.rads,
        "vật_phẩm": {k: n for k, n in sorted(state.supplies.items()) if n > 0},
        "cảm_tình_phe": dict(state.reputation),
        "_danh_sách": names,
    }


def _int(v, lo=None, hi=None):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != int(v):
        raise ValueError("phải là số nguyên")
    v = int(v)
    if lo is not None and v < lo:
        raise ValueError(f"nhỏ nhất là {lo}")
    if hi is not None and v > hi:
        raise ValueError(f"lớn nhất là {hi}")
    return v


def apply_stats(state, stats: dict) -> tuple[list[str], list[str]]:
    """Áp mục NHÂN VẬT vào ván. Trả về (những gì đã đổi, những chỗ sai đã bỏ qua)."""
    d = state.data
    c = state.player.character
    changed: list[str] = []
    problems: list[str] = []
    if not isinstance(stats, dict):
        return changed, ["mục NHÂN VẬT không phải một khối JSON {...}"]

    def field(key, fn):
        if key not in stats:
            return
        try:
            fn(stats[key])
        except (ValueError, TypeError, AttributeError) as e:
            problems.append(f"{key}: {e}")

    def set_if(label, old, new, setter):
        if old != new:
            setter(new)
            changed.append(f"{label} {old} → {new}")

    def name(v):
        if not isinstance(v, str) or not v.strip() or len(v.strip()) > 24:
            raise ValueError("phải là chữ, 1 tới 24 ký tự")
        set_if("tên", c.name, v.strip(), lambda x: setattr(c, "name", x))

    def sex(v):
        if v == getattr(c, "sex", ""):
            return
        if v not in ("male", "female"):
            raise ValueError('ghi "male" (Nam) hoặc "female" (Nữ)')
        set_if("giới tính", getattr(c, "sex", ""), v, lambda x: setattr(c, "sex", x))

    def table(label, src: dict, known, lo, hi):
        if not isinstance(src, dict):
            raise ValueError("phải là một khối {...}")
        for k, v in src.items():
            if k not in known:
                problems.append(f"{label}.{k}: không có trong game")
                continue
            try:
                yield k, _int(v, lo, hi)
            except ValueError as e:
                problems.append(f"{label}.{k}: {e}")

    def attributes(v):
        for k, n in table("chỉ_số", v, d.rules["attributes"], *LIMITS["attribute"]):
            set_if(f"chỉ số {k}", c.attributes.get(k, 0), n, lambda x, k=k: c.attributes.__setitem__(k, x))

    def skills(v):
        for k, n in table("kỹ_năng", v, d.skills, *LIMITS["skill"]):
            set_if(f"kỹ năng {k}", c.skills.get(k, 0), n, lambda x, k=k: c.skills.__setitem__(k, x))

    def talents(v):
        if not isinstance(v, dict):
            raise ValueError("phải là một khối {...}")
        for k, n in v.items():
            if k not in d.talents:
                problems.append(f"talent.{k}: không có trong game")
                continue
            top = len(d.talents[k].get("ranks", [])) or 1
            try:
                n = _int(n, 0, top)
            except ValueError as e:
                problems.append(f"talent.{k}: {e}")
                continue
            old = c.talents.get(k, 0)
            if old != n:
                if n:
                    c.talents[k] = n
                else:
                    c.talents.pop(k, None)
                changed.append(f"talent {k} {old} → {n}")

    def points(v):
        if not isinstance(v, dict):
            raise ValueError("phải là một khối {...}")
        for key, attr in (("chỉ_số", "attribute_points"), ("kỹ_năng", "skill_points"), ("talent", "talent_points")):
            if key in v:
                try:
                    set_if(f"điểm {key}", getattr(c, attr), _int(v[key], 0, 99), lambda x, a=attr: setattr(c, a, x))
                except ValueError as e:
                    problems.append(f"điểm_chưa_dùng.{key}: {e}")

    def supplies(v):
        if not isinstance(v, dict):
            raise ValueError("phải là một khối {...}")
        for k, n in table("vật_phẩm", v, d.items, 0, 999):
            old = state.supplies.get(k, 0)
            if old != n:
                state.supplies[k] = n
                if not n:
                    del state.supplies[k]
                changed.append(f"vật phẩm {k} {old} → {n}")

    def reputation(v):
        for k, n in table("cảm_tình_phe", v, state.reputation, *LIMITS["reputation"]):
            set_if(f"cảm tình {k}", state.reputation.get(k, 0), n, lambda x, k=k: state.reputation.__setitem__(k, x))

    field("tên", name)
    field("giới_tính", sex)
    field("cấp", lambda v: set_if("cấp", c.level, _int(v, *LIMITS["level"]), lambda x: setattr(c, "level", x)))
    field("kinh_nghiệm", lambda v: set_if("kinh nghiệm", c.xp, _int(v, 0), lambda x: setattr(c, "xp", x)))
    field("chỉ_số", attributes)
    field("kỹ_năng", skills)
    field("talent", talents)
    field("điểm_chưa_dùng", points)
    # Máu, tinh thần: sau chỉ số (mức tối đa tính theo chỉ số), không vượt mức tối đa.
    field("máu", lambda v: set_if("máu", c.health, _int(v, 1, c.health_max), lambda x: setattr(c, "health", x)))
    field("tinh_thần", lambda v: set_if("tinh thần", c.resolve, _int(v, 1, c.resolve_max),
                                        lambda x: setattr(c, "resolve", x)))
    c.health, c.resolve = min(c.health, c.health_max), min(c.resolve, c.resolve_max)
    field("phế_liệu", lambda v: set_if("quan tiền", state.scrap, _int(v, 0, 99999), lambda x: setattr(state, "scrap", x)))
    field("phóng_xạ", lambda v: set_if("lam chướng", state.rads, _int(v, 0, 999), lambda x: setattr(state, "rads", x)))
    field("vật_phẩm", supplies)
    field("cảm_tình_phe", reputation)
    return changed, problems
