"""Mở đầu: chơi tiếp ván đang lưu, hoặc tạo thế giới và nhân vật mới (bấm chuột qua từng bước).

Các bước: (chơi tiếp?) → sinh lịch sử, chọn vùng bắt đầu → Hardcore? → tuổi → giới tính →
xuất thân (mẫu có sẵn, chọn nghề có thật, hoặc ngẫu nhiên) → tên → vào game.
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
        self.history = None
        self.region = self.data.rules["world"]["start_region"]
        self.part = self.data.regions[self.region].get("part", "nam")
        self.hardcore = True
        from game import aging
        self.age = aging.clamp_age(self.data, None)
        self.sex = "male"
        self.background = None
        self.occ = None
        self.origin = None
        self.rng = random.Random(random.SystemRandom().randrange(10 ** 9))
        self.step = "continue" if self.info else "world"

    # --- điều hướng ---------------------------------------------------------------------

    def go(self, step: str) -> None:
        self.step = step
        self.app.focus = "name" if step == "name" else ""

    BACK = {"world": "continue", "hardcore": "world", "age": "hardcore", "sex": "age", "background": "sex",
            "occupation": "background", "origin": "background", "name": "background"}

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
            self.go("background")
        pg.add(Cards([Card(label(self.data, sx), [], (lambda sx=sx: pick(sx)), selected=sx == self.sex) for sx in SEXES],
                     cols=2, min_h=60))
        pg.add(P("Xã hội năm 1858 đối xử với nam và nữ rất khác: có nghề chỉ đàn ông làm (lính, lý trưởng, thầy đồ), có nghề "
                 "chỉ đàn bà làm (bà mụ); kẻ cướp có thể coi thường phụ nữ mà sơ hở, người đi đường dè chừng đàn ông lạ.",
                 "muted"))
        pg.add(Buttons([Btn("← Quay lại", self.back)]))
        return pg

    def _background(self) -> Page:
        from game.origins import adapt_background
        from game.progression import ATTR_SHORT
        d = self.data
        pg = Page("Xuất thân", subtitle="Năm 1858, trước khi tiếng súng Tây vang lên, bạn sống bằng nghề gì?")
        pg.add(Buttons([Btn("Chọn trong các nghề có thật ở nơi bạn sống", lambda: self.go("occupation"), kind="primary"),
                        Btn("Ngẫu nhiên hoàn toàn", self._random_origin), Btn("← Quay lại", self.back)]))
        pg.add(H("Mẫu có sẵn"))
        for b0 in d.backgrounds.values():
            b = adapt_background(d, b0, self.age, self.sex)
            stats = " ".join(f"{ATTR_SHORT[a]} {v}" for a, v in b["attributes"].items())
            skills = ", ".join(f"{d.skills[k]['name']} {v}" for k, v in b["skills"].items())
            gear = f"{d.weapons[b['weapon']]['name']}, {d.armor[b['armor']]['name']}"

            def pick(b=b):
                b["person"] = "Bạn"
                self.background = b
                self.app.values["name"] = ""
                self.go("name")
            pg.add(Row(b["name"], [(b["description"], "text"), (f"{stats} · {skills} · {gear}", "muted")],
                       [Btn("Chọn", pick)]))
        return pg

    def _random_origin(self) -> None:
        self.occ = None
        self._make_origin()
        self.go("origin")

    def _make_origin(self) -> None:
        from game.origins import build, generate_origin
        part = self.data.regions[self.region].get("part", "nam")
        if self.occ:
            self.origin = build(self.data, self.occ, self.rng, self.sex, self.age)
        else:
            self.origin = generate_origin(self.data, self.rng, self.sex, self.age, 1858, part)

    def _occupation(self) -> Page:
        from game.origins import eligible
        d = self.data
        part = d.regions[self.region].get("part", "nam")
        occs = eligible(d, 1858, part, self.sex, self.age) or eligible(d, 1858, part, self.sex)
        where = dict(PARTS).get(part, "nơi bạn sống")
        pg = Page("Nghề nghiệp", subtitle=f"Các nghề có ở {where.lower()} vào lúc này, hợp tuổi và giới tính của bạn.")
        pg.add(Buttons([Btn("← Quay lại", self.back)]))

        def pick(o):
            self.occ = o
            self._make_origin()
            self.go("origin")
        for o in occs:
            pg.add(Row(o["name"], [(o["description"], "muted")], [Btn("Xem", (lambda o=o: pick(o)))]))
        return pg

    def _origin(self) -> Page:
        from game.progression import ATTR_SHORT
        from game.sex import label as sex_label
        d, o = self.data, self.origin
        stats = "  ".join(f"{ATTR_SHORT[a]} {v}" for a, v in o["attributes"].items())
        skills = ", ".join(f"{d.skills[k]['name']} {v}" for k, v in sorted(o["skills"].items(), key=lambda kv: -kv[1]))
        items = ", ".join(d.items[i]["name"] + (f" ×{n}" if n > 1 else "") for i, n in o["items"].items())
        gear = (f"{d.weapons[o['weapon']]['name']}, {d.armor[o['armor']]['name']}" + (f", {items}" if items else "")
                + (f", {o['scrap']} quan tiền" if o["scrap"] else ""))
        age = f" · {o['age']} tuổi" if o.get("age") else ""
        pg = Page(o["person"], subtitle=f"{sex_label(d, o.get('sex', ''))}{age} · {o['name']}")
        pg.add(P(o["description"]), KV([("Chỉ số", stats), ("Kỹ năng", skills), ("Mang theo", gear)]),
               P("Bước sau vẫn đổi tên được.", "muted"))

        def choose():
            self.background = o
            self.app.values["name"] = ""
            self.go("name")

        def again():
            self._make_origin()
        pg.add(Buttons([Btn("Chọn nhân vật này", choose, kind="primary"), Btn("Chia lại", again), Btn("← Quay lại", self.back)]))
        return pg

    def _name(self) -> Page:
        default = (self.background or {}).get("person", "Bạn")
        pg = Page("Tên bạn là gì?", subtitle=f"Để trống thì dùng tên {default}.")
        pg.add(Input("name", self.app.values, default, lambda: setattr(self.app, "focus", "name"),
                     self.app.focus == "name"))
        pg.add(Buttons([Btn("Bắt đầu", self.finish, kind="primary"), Btn("← Quay lại", self.back)]))
        return pg

    def finish(self) -> None:
        from game.world import GameState
        name = self.app.values.get("name", "").strip() or (self.background or {}).get("person", "Bạn")
        history = self.builder.finish(self.region) if self.builder else None
        state = GameState.new_world(self.data, self.seed, years=self.data.history["min_years"], background=self.background,
                                    name=name, start_region=self.region, history=history, hardcore=self.hardcore,
                                    sex=self.sex)
        self.app.begin(state)
