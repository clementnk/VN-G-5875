# Việt Nam 1858–1975 (VN-G-5875 · Kingdom Pixel RPG)

Phiên bản **3.3.0**. Giao diện và cơ chế **Kingdom Two Crowns + tạo hình nhân vật Not Tonight**:
- **Túi tiền & Tiền tệ 4 bậc kiểu Kingdom Two Crowns:** `1 Kim cương = 5 Đồng vàng · 1 Đồng vàng = 5 Đồng bạc · 1 Đồng bạc = 10 Đồng đồng`. Bấm vào túi tiền góc trên phải (hoặc phím `1`–`4`) để xem số lượng từng loại tiền và chọn mệnh giá thả xu; nhấn `S` / `↓` để tung xu trả trực tiếp trên đường (thuê hộ vệ, dựng trại, thả xuống đất rồi nhặt lại). Nếu đưa mệnh giá dư (trên đường hoặc khi mua hàng ở thương nhân), đối phương tự **thối tiền lại** kèm hoạt họa xu xoay bay vào túi tiền!
- **Cơ chế Chỉ huy & Hộ vệ kiểu Kingdom Two Crowns:** Người chơi **không tự tấn công** mà thuê dân làng / người qua đường làm **hộ vệ** (tối đa 4 người) đi theo bảo vệ và chiến đấu thay mình; khác biệt nổi bật là có thể **nâng cấp hộ vệ** theo 3 nhánh (*Võ nghệ & Vũ khí*, *Giáp & Thể lực*, *Bản lĩnh*), chuyển vai *Cận chiến / Xạ thủ* và **thăng bậc từ Bậc I (Dân binh) → Bậc IV (Hộ vệ Tinh nhuệ)** với ngoại hình, vũ khí, giáp khiên và sức chiến đấu mạnh dần rõ rệt.
- **Đồ họa & Camera Kingdom Two Crowns × Not Tonight:** 7 bộ nền địa hình Việt Nam cuộn parallax khâu liền mạch, bờ kè đá-đất nổi 18px cuộn 1:1, 4 công trình kiến trúc Gemini tách nền, nhân vật dáng cao thanh mảnh *Not Tonight* hoạt họa 8 nhịp & ngựa chiến *Kingdom* phi 8 nhịp, mặt nước phản chiếu 76px trong trẻo, túi tiền vàng góc phải và bản đồ đường local có chú giải.

- **Đi ngang & tương tác trực tiếp kiểu Kingdom:** `A`/`D` (hoặc `←`/`→`, giữ `Shift` phi nhanh), bấm chuột lên đường/NPC/hòm đồ/xe cộ,
  nhấn `E`/`S`/`↓`/`Space` để nói chuyện, mua bán, dựng trại định cư, lục hòm, lên ngựa hay qua vùng kề bên; chuột phải vào NPC để xem chi tiết / tấn công.
- **5 ngăn kéo gọn (phím tắt):** `I` Hành trang (Túi đồ · Sức khỏe · Chỉ số · Chế đồ) · `T` Đoàn & Trại (Đồng đội · Định cư · Gia đình) ·
  `N` Thế sự (Nhiệm vụ · Phe phái · Lịch sử · Xếp hạng · Tin đồn · Nhật ký) · `M` Bản đồ 61 vùng · `Esc` Hệ thống (Lưu/thoát, cài đặt 30/60 FPS & hiệu ứng).
- **Giữ nguyên 100% thế giới sống:** A-Life 61 vùng, chính trị phe phái, dòng thời gian lịch sử 1858–1975 đổi được, danh nhân, tin đồn, tố giác tội phạm,
  luật xúc xắc Year Zero Engine và 80 vết thương 6 bộ phận.

## Cài đặt

```
python -m venv .venv
.venv\Scripts\python -m pip install -e .[dev]
```

## Lệnh hay dùng

```
.venv\Scripts\python -m game.play               # mở cửa sổ game, seed ngẫu nhiên (có ván đang lưu thì hỏi chơi tiếp)
.venv\Scripts\python -m game.play world 42      # thế giới với seed 42 (cùng seed thì cùng thế giới)
.venv\Scripts\python -m game.play ruins 5       # bản đồ vẽ tay trong data/maps
.venv\Scripts\python -m game.play world 42 --dev  # chế độ dev: nhân vật không chết, HP dừng ở 1
.venv\Scripts\python -m game.play --new         # bỏ qua màn "chơi tiếp", bắt đầu ván mới
.venv\Scripts\python -m game.play --selftest    # kiểm tra nhanh (dùng cho bản exe)
.venv\Scripts\python -m pytest                  # chạy toàn bộ test
.venv\Scripts\python -m pytest -m "not slow"    # bỏ qua test mô phỏng
.venv\Scripts\python -m game.data               # kiểm tra dữ liệu trong data/
```

## Cách chơi

- **Màn hình:** thanh trên có ngày giờ, thời tiết, vùng và khu đang đứng, cùng ba nút cho thời gian trôi: *Chờ 1 giờ*,
  *Nghỉ tới buổi sau*, *Sống qua ngày* (1 ngày, tuần, tháng, mùa). Menu bên trái mở các màn: Khu vực, Nhân vật, Túi đồ,
  Chế tạo, Sức khỏe, Gia đình, Kinh doanh, Định cư, Đồng đội, Nhiệm vụ, Tin tức và lịch sử, Bản đồ cả nước, Hệ thống.
  Bên phải là thẻ nhân vật (máu, Resolve, cấp, tiền, vũ khí, trạng thái, nhiệm vụ). Dưới cùng là nhật ký.
  Lăn chuột để cuộn, Esc để đóng cửa sổ nổi hoặc về màn Khu vực.
- **Khu vực:** mỗi vùng chia thành 9 khu (đồng lúa, xóm, rừng rậm, bến sông, chốt của các phe, khu định cư...). Bấm vào
  thẻ một khu là tới đó, tốn chừng 20 phút mỗi khu đi qua (đi xe nhanh hơn). Dọc đường có thể **bị phục kích**: rừng rậm,
  rừng đước, sườn núi, ban đêm, trời giông và vùng nguy hiểm dễ bị hơn; trong xóm, khu định cư thì an toàn hơn; Lén lút
  giỏi, đi xe, có đồng đội thì ít bị hơn. Khu nào có kẻ thù đang thấy thì thẻ viền đỏ.
- **Người trong khu:** mỗi người một dòng với nút *Nói chuyện* / *Mua bán* / *Bảng nhiệm vụ*, *Tấn công* (người trung lập
  phải xác nhận) và *Chi tiết* (xem kỹ, nhắm bộ phận, ném, mời về làm thuê). Người hấp hối: *Cứu* hoặc *Kết liễu*.
  Bạn tự đi vài bước tới sát người đó.
- **Đồ vật:** chỗ chứa, xác, đồ rơi, xe, manh mối, nơi bị ám, đồ tháo được (xe bò, chum vại, tủ, bụi tre...) hiện thành
  danh sách với nút *Lục*, *Nhặt*, *Lên xe*, *Xem xét*, *Làm lễ trừ tà*, *Tháo lấy đồ*, *Đập bể*. *Lùng sục khu này* để
  tìm ngách ẩn, *Phân tích dấu vết* để đọc chuyện vừa xảy ra quanh đây.
- **Giao tranh:** có kẻ địch thì màn Khu vực hiện bảng Giao tranh. Mỗi việc (bắn / đánh, nhắm bộ phận, ném, thuyết phục,
  thủ thế) tốn một lượt và kẻ địch cũng ra tay; đánh gần mà chưa tới thì bạn tự áp sát. *Bỏ chạy sang khu khác* phải tung
  Di chuyển, hỏng thì kẻ địch được đánh thêm.
- **Sự kiện mỗi ngày:** mỗi ngày có hai cơ hội (khoảng 9 giờ sáng và 7 giờ tối) xảy ra chuyện bất ngờ: người hành khất,
  kẻ móc túi, cướp chặn đường, thú dữ, mời rượu, đám cưới, hội vật, lính Tây khám xét, thu thuế thân, mật thám, truyền
  đơn, nạn đói năm 1945, lớp Bình dân học vụ, bắt lính, máy bay rà sát... tùy thời kỳ và nơi bạn đang đứng. Mỗi chuyện có
  vài cách xử: trả tiền, đưa đồ, tung kỹ năng, hoặc rút vũ khí. Sống qua ngày sẽ dừng lại khi có chuyện.
- **Đi xa:** *Sang vùng kề bên* ở cuối màn Khu vực, hoặc màn *Bản đồ cả nước* để đi nhanh qua nhiều vùng (ước thời gian,
  chuyện giữa đường, báo cáo chuyến đi).

## Thời kỳ, địa hình, đồ vật

- **Địa hình:** phố chợ, ruộng lúa, rừng trung du, núi rừng (vách đá vôi, rừng già, suối, ruộng bậc thang, bản nhà sàn),
  đồn điền cao su (từ 1905, trước đó là rừng chồi), rừng đước, thành lũy (Huế, Sơn Tây, Quảng Trị, Vĩnh Long: hào, tường
  thành, cổng bốn phía, dinh thự trong thành). Bản đồ vùng sinh theo năm: 1858 có xe bò, chum vại; từ 1910 có xe đạp,
  từ 1930 có xe hơi; năm có chiến tranh thì nhà sập, gạch vụn, lũy đất nhiều hơn.
- **Đồ theo thời kỳ:** súng kíp, hỏa mai, Minié, Chassepot, Gras, Lebel, súng lục 1892, Mousqueton, Arisaka, Sten, MAS-36,
  MAT-49, carbine M1, CKC, AK-47, M16; mác, giáo, kiếm, lưỡi lê, lựu đạn chày, bom ba càng; áo tơi, áo trấn thủ, quân phục
  kaki, mũ sắt. Hết thời thì kẻ địch và lính canh tự đổi sang món của thời kỳ đó.
- **Kẻ địch theo thời kỳ:** hổ, rắn hổ mang, gấu ngựa, thổ phỉ, cướp biển Tàu Ô (tới 1890), lính thủy quân Pháp (1858–1885),
  lính Tây thuộc địa, lính khố xanh, mật thám (1886–1945), lính Nhật (1940–1945), Bình Xuyên, lính Lê dương (1946–1954),
  kẻ đào ngũ, toán biệt kích (1960–1975).

## Sống qua ngày, tin tức, tố giác

- **Sống qua ngày:** 1 ngày, tuần, tháng hay mùa. Ngày trôi từ từ trên màn hình (cả mùa khoảng 20 giây), chuyện trong
  ngày hiện ra; bấm chuột để dừng. Tự dừng khi có người lạ, bị thương, hoặc có người mang tin lớn tới.
- **Tin tức:** chuyện lớn ở xa (sự kiện lịch sử, lịch sử rẽ hướng, chiến tranh giữa các phe) không tới tai bạn ngay mà lan
  dần từng vùng, nhanh hơn theo thời gian (ngựa trạm, báo chí, đài phát thanh). Lính trạm, người đưa thư, giao liên, mõ
  làng hay kẻ tung tin dạo mang tin tới; kẻ tung tin còn đồn cả chuyện sắp xảy ra. Màn lịch sử chỉ hiện tin bạn đã nghe.
- **Tố giác:** đánh người, giết người, trộm đồ, đập phá trong làng mà có người thấy thì họ chạy đi báo lính canh; lính canh
  cùng người báo tới chỗ đó tìm kẻ phạm tội. Bị bắt thì nộp phạt, đút lót, chịu tội (đòn roi thời Nguyễn, ngồi tù về sau)
  hoặc chống lại và bị truy nã. Vùng không có lính canh thì nhân chứng lên huyện báo quan. NPC cướp bóc, ẩu đả cũng bị bắt.
- **Tin đồn:** ai tận mắt thấy bạn làm gì sẽ kể lại; tin lan sang vùng khác, người đã nghe đối xử khác đi.
- **Kinh doanh và người làm thuê:** cửa hiệu, nhà thuốc, tiệm rèn, xưởng, nhà tập thể, tuyến hàng chở bằng đoàn xe thật.
  Người làm thuê là NPC thật (tên, tuổi, tay nghề 1–5, lòng trung thành, lương, chỗ ở), thuê từ người tìm việc mỗi ngày ở
  vùng đó hoặc mời thẳng người trong khu (nút Chi tiết), không giới hạn số người. Phải có giường cho họ (nhà tập thể, khu định cư).
  Trả đủ lương, thưởng, hỏi han thì họ trung thành và lên tay nghề; nợ lương, không chỗ ở thì ăn cắp, bỏ việc. Cửa hiệu
  có người trông giỏi thì đông khách, xưởng cần đủ thợ, mỗi người áp tải chỉ chở được ít hàng và có thể bỏ mạng dọc đường.
- **Phân tích dấu vết** (kỹ năng Quan sát, dựa vào WITS, talent Óc suy luận, xem xác thì cộng một nửa Chữa trị):
  nút Phân tích dấu vết ở màn Khu vực. Dấu chân, chỗ ẩu đả, vết máu, xác, chỗ bị lục, hiện trường phạm
  tội cho biết chuyện gì đã xảy ra; giỏi hơn thì biết bằng gì, khi nào, ai làm; giỏi nhất thì truy vết được người đó
  (thẻ nhân vật bên phải chỉ hướng) và tìm ra ngách ẩn, đồ đánh rơi, đồ chôn giấu. Mưa xoá dấu chân.

## Lưu và tải

Lưu/tải kiểu roguelike: Hệ thống → *Lưu và thoát*, hoặc đóng cửa sổ game; lần chạy sau được hỏi chơi tiếp.
Không có lưu giữa chừng hay tự lưu: file chỉ được ghi lúc thoát, nên lần sau chơi tiếp đúng chỗ đã thoát.
Hardcore: chết là file lưu bị xóa. Không Hardcore: bị hạ gục thì gượng dậy (mất đồ hoặc bị suy nhược) hoặc chấp nhận cái
chết. *Bỏ ván* cũng xóa file lưu. File lưu nằm ở `saves/current.sav` (không đưa lên git).

## File lưu sửa được

File lưu (`saves/current.sav`, bản exe: `current.sav` cạnh exe) là file chữ, mở bằng Notepad được.
Mục **NHÂN VẬT** ở đầu file là khối JSON gồm: tên, giới tính, cấp, kinh nghiệm, máu, tinh thần, chỉ số, kỹ năng, talent,
điểm chưa dùng, quan tiền, lam chướng, vật phẩm, cảm tình các phe. Kèm theo là hướng dẫn và danh sách tên gọi (`_danh_sách`).
Sửa số rồi lưu file: lần sau mở game, ván dùng số mới.
Số sai (không phải số, ngoài giới hạn, id không có trong game) thì bị bỏ qua và báo trong nhật ký. JSON hỏng thì giữ số cũ.
Phần **DỮ LIỆU VÁN** ở cuối file thì đừng sửa.

## Bản exe portable

```
powershell -ExecutionPolicy Bypass -File build_exe.ps1
```

Ra một file `dist\VN-G-5875.exe`, chép đi đâu cũng chạy, không cần cài Python. Nhấp đúp là mở cửa sổ game.
Ván lưu `current.sav`, thư mục `morgue` (bia mộ) và `crashlogs` (nhật ký lỗi nếu game văng) nằm ngay cạnh file exe.
Cửa sổ nên từ 1100×680 trở lên (kéo giãn được).

## Cấu trúc

| Đường dẫn | Nội dung |
|---|---|
| `game/dice.py` | Dice engine: tung pool, push, đối kháng (Phần 1) |
| `game/character.py` | Nhân vật: chỉ số, kỹ năng, trauma, Health/Resolve, thương tích (Phần 2) |
| `game/gear.py` | Vũ khí, giáp: hỏng theo bậc, sửa bằng Tech (Phần 3) |
| `game/combat.py` | Chiến đấu: tầm, tấn công, phòng thủ, bộ phận, kết liễu, trận 1v1 có AI (Phần 4) |
| `game/sim.py` | Mô phỏng nhiều trận để cân bằng: `python -m game.sim [số_trận] [seed]` |
| `game/play.py`, `game/ui/`, `assets/pixel/` | Cửa sổ game (pygame): cảnh pixel đi ngang kiểu Kingdom Two Crowns (`pixel_world.py`, `pixel_sprites.py`, `assets/pixel/`), khung quản lý (`app.py`, `panels.py`, `widgets.py`), màn Khu vực (`hub.py`), Nhân vật / Túi đồ / Chế tạo / Sức khỏe (`sheets.py`), Gia đình / Kinh doanh / Định cư / Đồng đội (`life.py`), Nhiệm vụ / Tin tức / Bản đồ / Hệ thống (`screens_world.py`), cửa sổ nổi (`modals.py`), tạo nhân vật (`start.py`) |
| `game/areas.py`, `data/areas.json` | Khu vực trong vùng: chia bản đồ thành 3×3 khu, đi lại bằng một cú bấm, phục kích dọc đường, giao tranh |
| `game/events.py` | Sự kiện ngẫu nhiên mỗi ngày (hai cơ hội mỗi ngày), lựa chọn, tung kỹ năng, kết quả |
| `game/world_map.py` | Bản đồ lưới: ô, đường ngắm, tầm nhìn, tìm đường (Phần 5) |
| `game/world.py` | Trạng thái game (bản đồ lưới chạy ngầm): lượt theo năng lượng/tốc độ, đánh, bắn, AI đuổi theo và lang thang (Phần 5) |
| `game/environment.py` | Môi trường thay đổi theo lượt: khí độc trôi theo gió, gió đổi hướng |
| `game/overworld.py` | Thế giới mở: lưới vùng, sinh vùng theo seed, gặp gỡ ngẫu nhiên (Phần 6) |
| `game/mapgen.py` | Sinh bản đồ theo địa hình và theo năm: phố, ruộng lúa, rừng, núi rừng, cao su, rừng đước, thành lũy (Phần 6) |
| `game/climate.py` | Đồng hồ ngày/đêm và thời tiết (Phần 6) |
| `game/loot.py` | Bảng loot có trọng số, đống đồ trên bản đồ (Phần 6) |
| `game/items.py` | Vật phẩm và trạng thái: thuốc, rượu và nha phiến gây nghiện, thuốc giải chướng, sách cộng chỉ số vĩnh viễn (Phần 7) |
| `game/data.py` | Nạp dữ liệu, kiểm tra schema và tham chiếu chéo (Phần 0) |
| `game/schemas/` | JSON schema cho từng file dữ liệu |
| `game/progression.py` | Tiến triển: XP, lên cấp, điểm chỉ số/kỹ năng, bảng talent có bậc (Phần 8) |
| `game/history.py` | Lịch sử: tiền sử 1838–1858, phe phái, chiến tranh, cổ vật, biên niên sử; cốt truyện chính có điểm không quay lại (Phần 9) |
| `game/vehicles.py` | Phương tiện theo thời kỳ (ngựa thồ, xe trâu, xe hơi, Jeep, Vespa) và nhiên liệu |
| `game/settlement.py` | Khu định cư: người dân, việc làm, kinh tế hằng ngày, đột kích, nâng cấp (Phần 10) |
| `game/containers.py`, `data/containers.json` | Chỗ chứa đồ lục dần: tủ, xe bò, chum vại, kiện hàng, ngách ẩn, hốc cây; xác kẻ địch cũng phải lục |
| `game/fast_travel.py`, `data/travel.json` | Đi nhanh từ màn Bản đồ cả nước: ước thời gian, sự kiện bất ngờ giữa đường, báo cáo chuyến đi |
| `game/cases.py`, `data/cases.json` | Nhiệm vụ điều tra: án đời thường (suy luận thủ phạm) và vụ tâm linh (chế đồ trừ tà); hồ sơ điều tra |
| `game/paths.py`, `wasteland.py`, `build_exe.ps1` | Đường dẫn file lưu (bản exe: cạnh exe), điểm vào và script đóng gói exe portable |
| `game/companions.py`, `data/companions.json` | Đồng đội có tính cách: thiện cảm, can đảm, bỏ chạy, ra lệnh, tự lên cấp, tự trang bị, tự chế, nhặt đồ |
| `game/origins.py`, `data/origins.json` | Nghề có thật theo thời kỳ, miền, giới tính, tuổi; nhân vật ngẫu nhiên |
| `game/sex.py`, `data/sex.json` | Giới tính sinh học Nam/Nữ: tên hợp giới, xưng hô "cậu"/"cô", từng loại NPC phản ứng khác nhau theo giới của người chơi |
| `game/workshop.py`, `data/workshop.json` | Phân rã đồ vật và vật dụng (cần dụng cụ) hoặc đập bể, đạn cho súng, công thức chế đạn và dụng cụ, ném đồ đang cầm |
| `game/rumors.py`, `data/rumors.json` | Tin đồn: người tận mắt thấy kể lại, lan sang vùng khác, đổi thiện cảm, kéo theo sự kiện; tên riêng và việc riêng của NPC |
| `game/save_stats.py` | Mục NHÂN VẬT trong file lưu: ghi chỉ số người chơi dạng chữ, đọc lại số đã sửa |
| `game/camps.py`, `data/camps.json` | Khu dân cư: người buôn đứng sạp (nút Mua bán), dân thường, lính an ninh; kẻ thù chung vào xóm thì dân chạy, lính và người gan dạ đánh |
| `game/crashlog.py` | Ghi crash log khi game văng |
| `game/save.py` | Lưu/tải (Phần 11): toàn bộ trạng thái kể cả RNG, không kèm dữ liệu data/; ghi an toàn qua file tạm |
| `game/morgue.py` | Bia mộ khi chết: tổng kết ván chơi, ghi vào `morgue/`, bảng điểm |
| `game/quests.py` | Nhiệm vụ lặp lại: tìm đồ, tiêu diệt, bảo vệ, hộ tống; sinh ngẫu nhiên và kiểm tra hợp lệ (Phần 9) |
| `game/examine.py`, `data/examine.json` | Xem kỹ đồ vật: nhân vật tả món đồ bằng lời của mình, rõ hay mù mờ tùy WITS |
| `game/crafting.py` | Chế tạo offline: liệt kê mọi món chế được từ nguyên liệu trong túi (vũ khí, giáp, khiên, thuốc, đồ ăn, chất kích thích, thuốc giải chướng) |
| `data/items.json` | Vật phẩm dùng được và nguyên liệu (tính chất: sắc, nặng, chắc, độc, dễ cháy...) |
| `data/history.json` | Chữ và luật sinh lịch sử: kiểu phe, tên, cổ vật, câu tả sự kiện, cốt truyện, kết thúc |
| `data/vehicles.json` | Phương tiện và nhiên liệu |
| `data/settlements.json` | Luật định cư và đồng đội: việc làm, nâng cấp, đột kích, giúp sức |
| `data/backgrounds.json` | 6 xuất thân chọn khi tạo nhân vật |
| `data/quests.json` | Khuôn nhiệm vụ: chữ, đồ cần tìm, địa điểm, người cần hộ tống, phần thưởng |
| `data/talents.json` | Bảng talent: gắn với chỉ số, có bậc theo cấp; cộng xúc xắc hoặc móc vào chữa thương, chế tạo, lục xác, tầm nhìn đêm... |
| `data/corpses.json`, `data/crafting.json` | Đồ lục được trên xác theo loại kẻ địch; công thức chế tạo (tên gốc từng dạng món, nguyên tố, chỉ số) |
| `data/regions.json`, `data/encounters.json`, `data/weather.json` | Các vùng (quận, huyện, tỉnh), bảng gặp gỡ theo ngày/đêm, các kiểu thời tiết |
| `data/` | Dữ liệu game: luật, kỹ năng, vũ khí, giáp, thiên bẩm, kẻ địch, loot, bảng thương tích |
| `game/news.py` | Tin tức đi bằng người: tin lan từng vùng theo thời kỳ, người đưa tin, mõ làng, kẻ tung tin dạo |
| `game/crime.py` | Tố giác tội phạm: nhân chứng báo lính canh, điều tra, bắt, phạt theo thời kỳ, truy nã |
| `game/eras.py` | Đồ theo thời kỳ: năm có món, món thay thế khi hết thời, tên theo thời kỳ |
| `game/rest.py` | Sống qua ngày: cho ngày trôi từng ngày, giao diện chờ cho thấy ngày tháng đổi |
| `game/workers.py` | Người làm thuê: thuê, chỗ ở, lương, trung thành, tay nghề, ăn cắp, bỏ việc, áp tải, có mặt trên bản đồ |
| `game/forensics.py` | Dấu vết trong vùng (dấu chân, ẩu đả, máu, lục đồ, phạm tội), kỹ năng Phân tích, truy vết, tìm đồ ẩn |
| `tests/` | Test bằng pytest |
