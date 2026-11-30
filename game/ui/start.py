"""Mở đầu: chơi tiếp ván đang lưu, hoặc tạo thế giới và nhân vật mới (bấm chuột qua từng bước).

Các bước: (chơi tiếp?) → chọn vùng bắt đầu → Hardcore? → tuổi → giới tính →
chọn chỉ số (Stats) → đặt tên → vào game.
"""

from __future__ import annotations

import random

from game.ui.widgets import Banner, Btn, Buttons, Card, Cards, Gap, H, Input, KV, P, Page, Row

PARTS = (("bac", "Miền Bắc"), ("trung", "Miền Trung"), ("nam", "Miền Nam"))


class Flow:
    def __init__(self, app, new: bool = False, seed: int | None = None):
        from game import save as saves
        from game.data import load_game_data
        self.app = app
        self.data = app.data or load_game_data()
        app.data = self.data
        self.seed = seed if seed is not None else random.SystemRandom().randrange(10 ** 9)
        self.info = None if new else saves.save_info(app.save_path)
        if self.info is None and not new and app.save_path.exists():
            self.info = {"name": "(file lưu không đọc được)"}
        self.error = ""
        self.builder = None
        self.region = self.data.rules["world"]["start_region"]
        self.part = self.data.regions[self.region].get("part", "nam")
        self.hardcore = True
        from game import aging
        self.age = aging.clamp_age(self.data, None)
        self.sex = "male"
        self.attrs: dict[str, int] = {}
        self.rng = random.Random(random.SystemRandom().randrange(10 ** 9))
        self.step = "continue" if self.info else "world"
        self._init_stats()

    def _init_stats(self) -> None:
        """Khởi tạo bộ chỉ số cân bằng hợp lệ theo tuổi hiện tại."""
        from game import aging
        cc = aging.creation_rules(self.data, self.age)
        attrs_order = list(self.data.rules["attributes"])
        lo = self.data.rules["character_creation"]["attribute_min"]
        caps = cc["caps"]
        total = cc["attribute_total"]
        vals = {a: lo for a in attrs_order}
        rem = max(0, total - sum(vals.values()))
        idx = 0
        while rem > 0 and idx < 200:
            a = attrs_order[idx % len(attrs_order)]
            if vals[a] < caps[a]:
                vals[a] += 1
                rem -= 1
            idx += 1
        self.attrs = vals

    def _clamp_stats_to_age(self) -> None:
        from game import aging
        cc = aging.creation_rules(self.data, self.age)
        lo = self.data.rules["character_creation"]["attribute_min"]
        caps = cc["caps"]
        total = cc["attribute_total"]
        if not self.attrs:
            self._init_stats()
            return
        for a in list(self.attrs):
            self.attrs[a] = max(lo, min(caps[a], self.attrs[a]))
        # Cân chỉnh lại nếu vượt tổng điểm của độ tuổi mới
        while sum(self.attrs.values()) > total:
            hi_a = max(self.attrs, key=lambda k: self.attrs[k])
            if self.attrs[hi_a] <= lo:
                break
            self.attrs[hi_a] -= 1

    # --- điều hướng ---------------------------------------------------------------------

    def go(self, step: str) -> None:
        if step == "stats":
            self._clamp_stats_to_age()
        self.step = step
        self.app.set_focus("name" if step == "name" else "")

    BACK = {"world": "continue", "hardcore": "world", "age": "hardcore", "sex": "age",
            "stats": "sex", "name": "stats"}

    def back(self) -> None:
        prev = self.BACK.get(self.step)
        if prev == "continue" and not self.info:
            return
        if prev:
            self.go(prev)

    def enter(self) -> None:
        if self.step == "name":
            self.finish()

    def page(self) -> Page:
        return getattr(self, f"_{self.step}")()

    # --- các bước -----------------------------------------------------------------------

    def _continue(self) -> Page:
        from game import save as saves
        info = self.info
        pg = Page("Việt Nam 1858–1975", subtitle="Có một ván đang dở.")
        banner = self.app.pixel.atlas.banner() if hasattr(self.app, "pixel") else None
        if banner is not None:
            pg.add(Banner(banner, max_h=210))
        where = info.get("region") or info.get("map") or "?"
        rows = [("Nhân vật", f"{info.get('name', '?')} ({', '.join(x for x in (info.get('sex', ''), info.get('background', '')) if x)}), "
                             f"cấp {info.get('level', '?')}"),
                ("Đang ở", where + (f", ngày {info['day']} lúc {info['clock']}" if "day" in info else "")),
                ("Đã hạ", f"{info.get('kills', 0)} kẻ địch · lượt {info.get('turn', '?')}"),
                ("Lưu lúc", str(info.get("saved_at", "?")).replace("T", " ")
                 + (" · Hardcore" if info.get("hardcore", True) else " · không Hardcore"))]
        pg.add(KV(rows), Gap(8))

        def load():
            try:
                state = saves.load_game(self.app.save_path, self.data)
            except saves.SaveError as e:
                self.error = f"Không tải được: {e}. Bấm Ván mới để bắt đầu lại."
                return
            self.app.begin(state)

        def fresh():
            saves.delete_save(self.app.save_path)
            self.info = None
            self.go("world")
        pg.add(Buttons([Btn("Chơi tiếp", load, kind="primary"),
                        Btn("Ván mới (xóa ván đang lưu)", fresh, kind="danger"),
                        Btn("Thoát", self._quit)]))
        if self.error:
            pg.add(P(self.error, "bad"))
        return pg

    def _quit(self) -> None:
        self.app.running = False

    def _world(self) -> Page:
        from game.famous import place
        from game.history import HistoryBuilder, calendar_year
        if self.builder is None:
            self.builder = HistoryBuilder(self.data, self.seed, self.data.history["min_years"])
            for _ in self.builder.steps():
                pass
        sim = self.builder.sim
        pg = Page("Chọn nơi bắt đầu", subtitle=f"Ngày 1 tháng 9 năm 1858: tàu Pháp nổ súng ở cửa biển Đà Nẵng. "
                                               f"Thế giới số {self.seed}. Bạn sống ở đâu?")
        banner = self.app.pixel.atlas.banner() if hasattr(self.app, "pixel") else None
        if banner is not None:
            pg.add(Banner(banner, max_h=145))
        pg.add(Buttons([Btn(name, (lambda k=key: setattr(self, "part", k)), selected=key == self.part) for key, name in PARTS]
                       + [Btn("Ngẫu nhiên", self._random_region)]))
        owner = lambda rid: next((f for f in sim.factions.values() if f.alive and rid in f.regions), None)
        reg = self.data.regions[self.region]
        f = owner(self.region)
        year = calendar_year(self.data, sim.year)
        people = [p["name"] for p in (self.data.famous or {}).get("people", []) if place(p, year) == self.region]
        pg.add(H(f"Đã chọn: {reg['name']} ({reg['province']})", "accent"),
               P(reg["description"]),
               P(("Do " + f.name + " kiểm soát." if f else "Vô chủ.") + (" Nguy hiểm " + "!" * reg["danger"] if reg["danger"] else ""),
                 "muted"))
        if people:
            pg.add(P("Người nổi tiếng ở đây: " + ", ".join(people), "item"))
        pg.add(Buttons([Btn("Bắt đầu ở đây ▸", lambda: self.go("hardcore"), kind="primary")]))
        cards = []
        for r in sorted((r for r in self.data.regions.values() if r.get("part", "nam") == self.part),
                        key=lambda r: (r["y"], r["x"])):
            fo = owner(r["id"])
            cards.append(Card(r["name"], [(r["province"], "muted"), (fo.name if fo else "vô chủ", "text")],
                              (lambda rid=r["id"]: setattr(self, "region", rid)), selected=r["id"] == self.region,
                              badge="!" * r["danger"], badge_col="bad"))
        pg.add(H("Các vùng"), Cards(cards, cols=4, min_h=70))
        return pg

    def _random_region(self) -> None:
        self.region = self.rng.choice(sorted(self.data.regions))
        self.part = self.data.regions[self.region].get("part", "nam")

    def _hardcore(self) -> Page:
        pg = Page("Chế độ chơi", subtitle="Chọn một lần, không đổi được về sau.")

        def pick(hc):
            self.hardcore = hc
            self.go("age")
        pg.add(Cards([Card("Hardcore", [("Chết là hết. File lưu bị xóa ngay khi nhân vật chết, không tải lại được.", "bad")],
                           lambda: pick(True)),
                      Card("Không Hardcore", [("Bị hạ gục thì được gượng dậy sau vài giờ bất tỉnh, đổi lại mất một món đồ "
                                               "ngẫu nhiên hoặc bị suy nhược một thời gian.", "good")], lambda: pick(False))],
                     cols=2, min_h=110))
        pg.add(Buttons([Btn("← Chọn lại vùng", lambda: self.go("world"))]))
        return pg

    def _age(self) -> Page:
        from game import aging
        from game.progression import ATTR_SHORT
        d = self.data
        cc, band = aging.creation_rules(d, self.age), aging.band(d, self.age)
        pg = Page("Năm 1858. Bạn bao nhiêu tuổi?")

        def step(n):
            self.age = aging.clamp_age(d, self.age + n)
        pg.add(Buttons([Btn("−5", lambda: step(-5)), Btn("−1", lambda: step(-1)),
                        Btn(f"{self.age} tuổi · {band['name']}", None, selected=True),
                        Btn("+1", lambda: step(1)), Btn("+5", lambda: step(5))]))
        pg.add(KV([("Điểm chỉ số", str(cc["attribute_total"])), ("Điểm kỹ năng", str(cc["skill_points"])),
                   ("Trần chỉ số", "  ".join(f"{ATTR_SHORT[a]} ≤{v}" for a, v in cc["caps"].items())),
                   ("Talent tặng thêm", str(cc["talents"])), ("Uy tín ban đầu", f"{cc['reputation']:+d}"),
                   ("Hồi sức", f"×{band['heal_mult']:g}")]))
        pg.add(P("Trẻ thì khỏe, nhanh, hồi sức nhanh nhưng ít nghề, ít người biết tới. Có tuổi thì yếu sức hơn nhưng giỏi "
                 "nghề, khôn ngoan, được nể. Thời gian trôi thật: qua 40 tuổi, mỗi sinh nhật có thể yếu đi; quá 60 có thể "
                 "qua đời vì tuổi già, dòng tộc sẽ có người nối nghiệp.", "muted"))
        pg.add(Buttons([Btn("← Quay lại", self.back), Btn("Tiếp ▸", lambda: self.go("sex"), kind="primary")]))
        return pg

    def _sex(self) -> Page:
        from game.sex import SEXES, label
        pg = Page("Giới tính sinh học của bạn?")

        def pick(sx):
            self.sex = sx
            self.go("stats")
        pg.add(Cards([Card(label(self.data, sx), [], (lambda sx=sx: pick(sx)), selected=sx == self.sex) for sx in SEXES],
                     cols=2, min_h=60))
        pg.add(P("Chọn xong sẽ tới bước phân bổ chỉ số (Stats) và đặt tên nhân vật.", "muted"))
        pg.add(Buttons([Btn("← Quay lại", self.back)]))
        return pg

    def _stats(self) -> Page:
        from game import aging
        from game.progression import ATTR_SHORT
        d = self.data
        cc = aging.creation_rules(d, self.age)
        lo = d.rules["character_creation"]["attribute_min"]
        caps = cc["caps"]
        total = cc["attribute_total"]
        used = sum(self.attrs.values())
        rem = total - used
        hp = self.attrs.get("strength", 2) + self.attrs.get("agility", 2)
        res = self.attrs.get("wits", 2) + self.attrs.get("empathy", 2)
        pg = Page(
            "Phân bổ chỉ số nhân vật",
            subtitle=f"Điểm còn lại: {rem}/{total} · Máu tối đa: {hp} · Resolve: {res} · Phân bổ hết điểm rồi đặt tên để vào game.",
        )
        descs = {
            "strength": "Sức mạnh — tăng máu tối đa và sát thương đòn công kích [Q].",
            "agility": "Nhanh nhẹn — tăng máu tối đa, né tránh và tốc độ đánh.",
            "wits": "Trí tuệ — tăng Resolve, khả năng quan sát và hiệu quả kỹ năng.",
            "empathy": "Đồng cảm — tăng Resolve, sức mạnh hồi máu đồng đội [W] và thuyết phục.",
        }

        def adjust(attr: str, delta: int) -> None:
            cur = self.attrs[attr]
            nxt = cur + delta
            if delta > 0 and rem > 0 and nxt <= caps[attr]:
                self.attrs[attr] = nxt
            elif delta < 0 and nxt >= lo:
                self.attrs[attr] = nxt

        def randomize() -> None:
            attrs_order = list(d.rules["attributes"])
            vals = {a: lo for a in attrs_order}
            left = max(0, total - sum(vals.values()))
            while left > 0:
                choices = [a for a in attrs_order if vals[a] < caps[a]]
                if not choices:
                    break
                vals[self.rng.choice(choices)] += 1
                left -= 1
            self.attrs = vals

        for a in d.rules["attributes"]:
            val = self.attrs[a]
            cap = caps[a]
            pg.add(Row(
                f"{ATTR_SHORT[a]} ({val}/{cap})",
                [(descs.get(a, ""), "muted")],
                [
                    Btn("−", (lambda a=a: adjust(a, -1)), val > lo),
                    Btn("+", (lambda a=a: adjust(a, 1)), rem > 0 and val < cap, kind="primary" if rem > 0 and val < cap else ""),
                ],
            ))
        pg.add(Gap(6))
        pg.add(Buttons([
            Btn("Ngẫu nhiên", randomize),
            Btn("Tiếp ▸", lambda: self.go("name"), rem == 0, "Cần phân bổ hết điểm" if rem > 0 else "", kind="primary"),
            Btn("← Quay lại", self.back),
        ]))
        return pg

    def _name(self) -> Page:
        default = "Lữ khách"
        pg = Page("Tên bạn là gì?", subtitle=f"Để trống thì dùng tên {default}.")
        pg.add(Input("name", self.app.values, default, lambda: self.app.set_focus("name"),
                     self.app.focus == "name"))
        pg.add(Buttons([Btn("Bắt đầu", self.finish, kind="primary"), Btn("← Quay lại", self.back)]))
        return pg

    def finish(self) -> None:
        from game import aging
        from game.world import GameState
        self._clamp_stats_to_age()
        cc = aging.creation_rules(self.data, self.age)
        skill_cap = self.data.rules["character_creation"]["skill_max_at_creation"]
        # Tự động phân bổ điểm kỹ năng theo các chỉ số người chơi đã chọn (không cần chọn nghề!)
        ranked_skills = sorted(
            self.data.skills.items(),
            key=lambda kv: (-self.attrs.get(kv[1]["attribute"], 0), kv[0]),
        )
        skills: dict[str, int] = {}
        rem_sk = cc["skill_points"]
        idx = 0
        while rem_sk > 0 and ranked_skills and idx < 200:
            sid, _ = ranked_skills[idx % len(ranked_skills)]
            cur = skills.get(sid, 0)
            if cur < skill_cap:
                skills[sid] = cur + 1
                rem_sk -= 1
            idx += 1
        name = self.app.values.get("name", "").strip() or "Lữ khách"
        custom_bg = {
            "id": "custom",
            "name": "Lữ khách",
            "description": "",
            "attributes": dict(self.attrs),
            "skills": skills,
            "weapon": "dao_gam",
            "armor": "ao_vai",
            "items": {},
            "scrap": 40,
            "reputation": 0,
            "age": self.age,
            "sex": self.sex,
        }
        history = self.builder.finish(self.region) if self.builder else None
        state = GameState.new_world(self.data, self.seed, years=self.data.history["min_years"], background=custom_bg,
                                    name=name, start_region=self.region, history=history, hardcore=self.hardcore,
                                    sex=self.sex)
        self.app.begin(state)
