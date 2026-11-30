# Kế hoạch code game ASCII (luật Year Zero Engine)

> **Đổi bối cảnh từ v1.0.0 (2026-11-27):** game không còn là hậu tận thế 2026. Bối cảnh là Việt Nam từ 1/9/1858 tới 30/4/1975 theo `doc-brief/Vietnam_Historical_Encyclopedia_1858_1975.docx`. Bản hậu tận thế cũ còn trong git (v0.7.0, commit `9f08a69`). Phần dưới đây là kế hoạch gốc; xem mục 7 phiên 11 cho bối cảnh mới.

Tài liệu này ghi lại cách chia việc code và cách kiểm tra từng phần. Mỗi lần quay lại làm, đọc file này trước, xem bảng **Tiến độ** để biết làm gì tiếp.

- Ngày lập: 2026-11-23
- Thư mục code dự kiến: `D:\CLAUDE AI\fo4ascii`
- Ngôn ngữ: Python, giao diện cửa sổ pygame (chữ, bấm chuột; trước v2.0.0 là terminal `blessed`), test bằng `pytest`

## 1. Tóm tắt tài liệu trong repo

| File | Nội dung | Vai trò khi code |
|---|---|---|
| `fallout4/Fallout_ASCII_MYZ.docx` | Bỏ S.P.E.C.I.A.L./V.A.T.S., chuyển sang luật xúc xắc Year Zero Engine | **Bản thiết kế chính** |
| `fallout4/Fallout4_Day_Du_ASCII.docx` | Dữ liệu Fallout 4: perk, chem, vũ khí, kẻ địch, nhiệm vụ, đánh giá random | Dùng mục 18 (phần nào nên random) và ý tưởng bảng cờ |
| `fallout4/Fallout4_Chi_Tiet_ASCII.docx` | Bản nháp của file "Đầy Đủ" | Đã bị thay thế |
| `fallout4/Fallout4_Tong_Hop.docx` | Tóm tắt Fallout 4 từ trí nhớ | Chỉ tham khảo bối cảnh |

## 2. Các quyết định đã chốt

1. **Dùng luật Year Zero Engine** theo file MYZ, không dùng S.P.E.C.I.A.L./perk/V.A.T.S.
   *Cập nhật 2026-11-24 (2):* cốt truyện, phe, điểm không quay lại, kết thúc sinh ngẫu nhiên mỗi lần chơi từ lịch sử mô phỏng (người chơi chọn năm bắt đầu, ít nhất 20 năm sau chiến tranh), thay cho "giữ cố định" ở mục 2.4. Có thêm phương tiện và giáp trợ lực cần năng lượng.
   *Cập nhật 2026-11-24:* tiến triển dùng điểm chỉ số/kỹ năng mỗi cấp và bảng talent mở khoá kiểu Fallout 4 (người chơi yêu cầu). Talent tự đặt tên, không chép perk của Fallout 4. Không có đột biến ngẫu nhiên khi lên cấp.
2. **Số liệu còn "cần kiểm tra"** (12 kỹ năng, công thức Health/Resolve, chỉ số vũ khí và giáp, 25 mutation): tự đặt số, ghi vào JSON, cân bằng bằng mô phỏng. Không chờ tra sách.
3. **Nội dung tự tạo.** Không dùng tên nhân vật, đồng đội, phe, nhiệm vụ, địa danh, tên perk hay vũ khí của Fallout 4. Giữ cấu trúc: phe phái, nhiệm vụ lặp lại, định cư, bảng cờ dẫn tới kết thúc, nhưng đặt tên và cốt truyện riêng.
4. **Nên random:** chỉ số lúc tạo nhân vật, mutation khi lên cấp, nhiệm vụ lặp lại, loot, độ bền và chỉ số trang bị, kẻ địch mạnh, sự kiện thế giới, thời tiết, ngày/đêm.
   **Giữ cố định:** cốt truyện chính, phe thù địch, điểm không quay lại, kết thúc. Những phần này đọc từ bảng cờ.

## 3. Nguyên tắc chung

- Tách logic game khỏi giao diện. Logic không gọi `print`/`curses`.
- Truyền RNG có seed vào mọi hàm random. Không gọi `random` toàn cục.
- Dữ liệu game nằm trong file JSON, không viết cứng trong code.
- Chỉ làm phần tiếp theo khi test của phần hiện tại đã qua.

## 4. Chia phần và cách kiểm tra

### Phần 0. Chốt thiết kế và khung dữ liệu
- **Làm:** viết JSON schema và file dữ liệu mẫu cho kỹ năng, vũ khí, giáp, mutation, kẻ địch, bảng loot, bảng trauma, bảng Broken. Tự đặt các số còn thiếu.
- **Kiểm tra:** mọi file JSON hợp lệ theo schema; mọi tham chiếu id đều trỏ tới mục tồn tại.

### Phần 1. Dice engine
- **Làm:** tung pool gồm xúc xắc vàng (chỉ số), xanh (kỹ năng), đen (trang bị); đếm số con 6 và số con 1 theo màu; push một lần; tung đối kháng.
- **Kiểm tra:**
  - Seed cố định cho kết quả lặp lại được.
  - Push chỉ tung lại xúc xắc không ra 1 hoặc 6, và chỉ được push một lần.
  - Con 1 trên xúc xắc vàng khi push gây trauma; con 1 trên xúc xắc đen làm trang bị giảm một bậc.
  - Mô phỏng 100.000 lần phải khớp bảng xác suất có ít nhất một con 6 (sai số dưới 0,5%):

    | Số xúc xắc | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
    |---|---|---|---|---|---|---|---|---|---|---|
    | Xác suất | 16.7% | 30.6% | 42.1% | 51.8% | 59.8% | 66.5% | 72.1% | 76.7% | 80.6% | 83.8% |

### Phần 2. Nhân vật
- **Làm:** 4 chỉ số STR, AGI, WITS, EMP (mỗi chỉ số tối đa 4, tổng 14 khi tạo); kỹ năng; Health và Resolve; trauma; trạng thái Broken.
- **Kiểm tra:** tạo nhân vật sai luật thì bị từ chối; trauma làm giảm chỉ số tạm thời rồi hồi lại đúng; về 0 thì chuyển sang Broken.

### Phần 3. Trang bị
- **Làm:** vũ khí có Weapon Damage, Gear Bonus, Range, Special; giáp có Armor Value; sửa chữa bằng kỹ năng Tech.
- **Kiểm tra:** ép xúc xắc đen ra 1 thì Gear Bonus giảm đúng một bậc; Gear Bonus về 0 thì không dùng được cho tới khi sửa; sửa thành công thì hồi đúng bậc.

### Phần 4. Chiến đấu
- **Làm:** thứ tự lượt; mỗi lượt di chuyển và một hành động; tấn công bằng Fight hoặc Shoot cộng xúc xắc vũ khí; mỗi con 6 thêm cộng 1 sát thương; giáp tung xúc xắc đen để giảm sát thương; khiên chặn trước giáp; cover chỉ chặn tầm xa và có thể bị phá; chọn bộ phận (đầu, thân, tay, chân); kết liễu nhân vật đang Broken.
- **Kiểm tra:** test từng kịch bản với xúc xắc định sẵn. Mô phỏng trận 1v1 hàng nghìn lần để đo tỉ lệ thắng và số lượt trung bình, dùng để cân bằng số liệu.
- **Mốc:** xong phần này là chơi thử được trận 1v1 dạng text.

### Phần 5. Bản đồ, render ASCII, input
- **Làm:** lưới ô, va chạm, tầm nhìn, HUD, vòng lặp game.
- **Kiểm tra:** so sánh khung hình render với file mẫu (snapshot test); test di chuyển và va chạm; chơi thử bằng tay.

### Phần 6. Thế giới random
- **Làm:** gặp gỡ ngẫu nhiên mỗi bước; bảng loot có trọng số; ngày/đêm; thời tiết; vùng phóng xạ.
- **Kiểm tra:** với seed cố định, tần suất thực tế khớp trọng số khai báo; cùng seed thì sinh ra cùng thế giới.

### Phần 7. Vật phẩm và trạng thái
- **Làm:** thuốc hồi trauma; chem cộng xúc xắc có nguy cơ nghiện; thuốc giảm phóng xạ; vật phẩm sưu tầm cộng chỉ số vĩnh viễn.
- **Kiểm tra:** thời hạn hiệu ứng tính theo lượt; xác suất nghiện đúng; hiệu ứng cộng dồn và hết hạn đúng.

### Phần 8. Tiến triển
- **Làm:** lên cấp nhận mutation ngẫu nhiên; chọn talent.
- **Kiểm tra:** không nhận trùng mutation; pool luôn còn mục hợp lệ; cùng seed thì cùng kết quả.

### Phần 9. Nhiệm vụ
- **Làm trước:** 4 khuôn nhiệm vụ lặp lại (lấy đồ, giết, bảo vệ, hộ tống), điền địa điểm và kẻ địch ngẫu nhiên.
- **Làm sau:** cốt truyện chính dùng bảng cờ; quan hệ phe; điểm không quay lại; nhiều kết thúc.
- **Kiểm tra:**
  - Nhiệm vụ lặp lại: sinh 1000 nhiệm vụ, tất cả đều hợp lệ.
  - Cốt truyện: test máy trạng thái; phe đã thù địch thì nhiệm vụ của phe đó thất bại; mọi kết thúc đều tới được; không có trạng thái kẹt.

### Phần 10. Đồng đội và định cư
- **Làm:** đồng đội cộng xúc xắc khi giúp kỹ năng; định cư sản xuất tài nguyên (vật liệu, lương thực, phòng thủ) theo số dân; giao việc bằng Tech hoặc Survival.
- **Kiểm tra:** mô phỏng kinh tế N lượt: tài nguyên không âm, không tăng vô hạn.

### Phần 11. Lưu và tải game
- **Làm:** ghi toàn bộ trạng thái kèm seed.
- **Kiểm tra:** lưu rồi tải lại phải giống hệt trạng thái ban đầu; chạy lại cùng chuỗi input phải cho cùng kết quả.

## 5. Tiến độ

Thứ tự làm: 0 → 1 → 2 → 3 → 4 → 5 → 6 → 7 → 8 → 9 → 10 → 11.

| Phần | Trạng thái | Ghi chú |
|---|---|---|
| 0. Thiết kế + dữ liệu | **Xong** (2026-11-23) | `game/data.py`, `game/schemas/`, `data/`. 27 test. Mutation mới có 15/25 |
| 1. Dice engine | **Xong** (2026-11-23) | `game/dice.py`. 44 test, gồm mô phỏng 100k lần khớp bảng xác suất |
| 2. Nhân vật | **Xong** (2026-11-23) | `game/character.py`. 42 test |
| 3. Trang bị | **Xong** (2026-11-23) | `game/gear.py`. 15 test |
| 4. Chiến đấu | **Xong** (2026-11-23) | `game/combat.py`, `game/sim.py`, `game/duel_cli.py`. 55 test |
| 5. Bản đồ + render | **Xong** (2026-11-23), chờ chơi thử bằng tay | `game/world_map.py`, `game/world.py`, `game/render.py`, `game/ui_terminal.py`, `game/play.py`, `data/tiles.json`, `data/maps/`. Làm thêm: thế giới sống theo lượt (`game/environment.py`) và đồ hoạ kiểu Qud bước 1 (`data/palette.json`). Tổng 294 test |
| 6. Thế giới random | **Xong** (2026-11-23), chờ chơi thử bằng tay | Bối cảnh TP.HCM và tỉnh lân cận. `game/overworld.py`, `game/mapgen.py`, `game/climate.py`, `game/loot.py`, `data/regions.json`, `data/encounters.json`, `data/weather.json`. Tổng 409 test |
| 7. Vật phẩm + trạng thái | **Xong** (2026-11-24), chờ chơi thử bằng tay | `game/items.py`, `data/items.json` (17 vật phẩm), mục `items` trong `rules.json`. Tổng 447 test |
| 8. Tiến triển | **Xong** (2026-11-24), chờ chơi thử bằng tay | `game/progression.py`, `data/talents.json` (17 talent có bậc), điểm chỉ số/kỹ năng/talent mỗi cấp, mục `progression` trong `rules.json`. Tổng 511 test |
| 9. Nhiệm vụ | **Xong** (2026-11-24), chờ chơi thử bằng tay | Nhiệm vụ lặp lại (`game/quests.py`) + lịch sử, phe, cốt truyện sinh ngẫu nhiên mỗi lần chơi (`game/history.py`, `data/history.json`). Thêm: phương tiện, giáp trợ lực, trạm sạc (`game/vehicles.py`). Tổng 567 test |
| 10. Đồng đội + định cư | **Xong** (2026-11-24), chờ chơi thử bằng tay | `game/settlement.py`, `data/settlements.json`, phím `S`. Kèm rà soát roguelike: hồi phục, xuất thân, bia mộ (`game/morgue.py`). Tổng 618 test |
| 11. Lưu/tải | **Xong** (2026-11-25), chờ chơi thử bằng tay | `game/save.py`, `q` rồi `s` lưu, tự lưu khi sang vùng và mỗi 100 lượt, chết thì xóa. Tổng 796 test (gồm chỗ chứa đồ, đi nhanh, điều tra) |

| 12. Bối cảnh 1858–1975 | **Xong phần lõi** (2026-11-27, phiên 11) | Lịch thật (`game/dates.py`), tuổi (`game/aging.py`), Sống qua ngày (`game/rest.py`), đồ theo thời kỳ (`game/eras.py`), nghề có thật (`data/origins.json`), cả nước 61 vùng, phe có thật + dòng thời gian (`game/timeline.py`), nhân vật lịch sử (`data/famous.json`), dòng tộc (`game/family.py`). Tổng 1234 test |
| 13. Thời kỳ, tin tức, tố giác | **Xong** (2026-11-27, phiên 12, v1.1.0) | Dọn hết đồ hậu tận thế (giáp trợ lực, pin, trạm sạc, súng điện, khu công nghiệp), địa hình núi rừng / rừng / thành lũy, đồ, kẻ địch, nghề cho mọi thời kỳ (`eras.substitute`), Sống qua ngày cho ngày trôi từ từ, tin tức đi bằng người (`game/news.py`), tố giác tội phạm (`game/crime.py`), trang phục và ô đất theo thời kỳ. Tổng 1261 test |
| 14. Chắn đường, phân tích dấu vết | **Xong** (2026-11-27, phiên 12 tiếp, v1.2.0) | Nhờ người chắn đường tránh sang bên (`game/aside.py`), đọc dấu vết bằng kỹ năng Quan sát (gộp Do thám và Phân tích, vẫn 12 kỹ năng), dấu vết và truy vết, tìm đồ ẩn (`game/forensics.py`), talent Óc suy luận. Tổng 1275 test |
| 15. Người làm thuê | **Xong** (2026-11-27, phiên 12 tiếp, v1.2.0) | Người làm thuê là NPC thật (`game/workers.py`): tay nghề, trung thành, lương, chỗ ở (nhà tập thể), áp tải tuyến hàng. Tổng 1285 test |
| 16. Lối chơi chữ kiểu quản lý | **Xong** (2026-11-28, phiên 13, v2.0.0) | Bỏ đi từng ô, sprite, âm thanh, terminal. Vùng chia 3×3 khu (`game/areas.py`, `data/areas.json`), bấm khu là tới, đi đường có thể bị phục kích; mỗi ngày hai cơ hội có sự kiện ngẫu nhiên (`game/events.py`, 26 sự kiện); giao diện pygame bấm chuột kiểu Football Manager (`game/ui/`). Tổng 1071 test |

**Việc tiếp theo** (xem mục 7 phiên 13):
1. Chơi thử bằng tay giao diện mới (cửa sổ từ 1100×680): đi lại giữa các khu, bị phục kích, xử sự kiện mỗi ngày, mua bán, sống qua ngày.
2. Cân bằng: tỉ lệ phục kích (`areas.json areas.ambush_*`, `kind_mult`), tỉ lệ sự kiện mỗi ngày (`daily.chance`), thêm sự kiện cho từng thời kỳ.
3. Dựng lại bản exe trên Windows (`build_exe.ps1`): bản exe cũ trong `release/` đã bỏ vì không còn đúng lối chơi.

Việc cũ (phiên 12):
1. Chơi thử bằng tay một đời người (tạo nhân vật, cưới vợ, Sống qua ngày vài năm, nối dõi), thử bị bắt, bị truy nã, đọc tin.
2. Màn lịch sử: hiện các sự kiện sắp tới và tiến độ "đổi lịch sử" (`timeline.resist_progress`); kẻ tung tin dạo đã đồn trước được.
3. Cân bằng: tốc độ lan tin (`living.json news.spread`), mức phạt, số ngày truy nã, tỉ lệ đút lót (`living.json crime`).
4. Lính canh trong xóm năm 1858 có khi là nữ (giới tính lấy từ kế hoạch xóm): xem có nên giới hạn theo thời kỳ.
5. Phân tích dấu vết: nối với vụ điều tra (cases.py) để manh mối cũng đọc được bằng Phân tích; tự đi theo dấu chân.

Việc cũ (bối cảnh hậu tận thế):
1. Chơi thử bằng tay trong Windows Terminal, cửa sổ từ 100×34 (nhỏ nhất 80×24): `.venv\Scripts\python -m game.play world 42`. Thử lưu (`q` → `s`), chạy lại và chơi tiếp, bỏ ván (`q` → `X`).
2. Cân bằng sau khi chơi thử: tỉ lệ gặp gỡ, số nhóm địch, phóng xạ (`rules.json` mục `world`, `regions.json`), tỉ lệ rơi đồ (`loot_tables.json`), thuốc/chem (`items.json`), tốc độ lên cấp (`rules.json` mục `progression`).
3. Commit phần 11 và đồ hoạ khi người chơi đồng ý.
4. Đồ hoạ bước 2 và 3 (cửa sổ tcod, hình ô vẽ riêng): làm khi nào muốn.

Mọi phần 0 tới 11 của kế hoạch đã xong.

## 6. Quyết định kỹ thuật khi code

- Ngôn ngữ: Python 3, test bằng `pytest`, môi trường ảo `.venv`.
- Giao diện terminal dùng `blessed` thay cho `curses` (2026-11-23): `windows-curses` chưa có bản cho Python 3.15. `blessed` viết bằng Python thuần, chạy trên Windows/macOS/Linux. Phần render nên tách sau một lớp nhỏ để test được mà không cần terminal thật.
- Con 1 chỉ gây hậu quả **sau khi push** (luật gốc YZE): mỗi con 1 trên xúc xắc vàng gây 1 trauma, mỗi con 1 trên xúc xắc đen làm trang bị hỏng 1 bậc. Con 1 lúc tung đầu được giữ lại và vẫn tính khi push.
- Đối kháng: hòa thì bên phòng thủ thắng.
- Health tối đa = STR + AGI; Resolve tối đa = WITS + EMP (ghi trong `data/rules.json`, đổi được).
- 12 kỹ năng tự đặt, mỗi chỉ số 3 kỹ năng: STR (fight, endure, force), AGI (shoot, move, sneak), WITS (scout, tech, survival), EMP (persuade, heal, lead).
- Giáp chỉ có Armor Value (số xúc xắc đen khi bị đánh) và agility_penalty; bỏ Gear Bonus của giáp vì tài liệu không rõ nghĩa.
- Vũ khí cận chiến (melee, natural) dùng `fight` và tầm `melee`; còn lại dùng `shoot`.
- Bảng thương tích tung d6: `physical` khi Health về 0, `mental` khi Resolve về 0.
- Schema nằm trong `game/schemas/` (là luật của code); dữ liệu chỉnh tay nằm trong `data/`.
- Trauma chỉ làm giảm chỉ số tạm thời (không trừ Health/Resolve), tối đa bằng chỉ số gốc. Health và Resolve chỉ bị trừ bởi sát thương và stress.
- Broken: Health = 0 (thể chất, tung bảng `physical`) hoặc Resolve = 0 (tinh thần, tung bảng `mental`). Chỉ tung bảng lúc vừa chạm 0; bị đánh tiếp khi đang 0 thì không tung lại (kết liễu để Phần 4 xử lý).
- Thương tích `lethal` đặt cờ `dying`; cờ tự tắt khi thương tích đó lành. Cứu bằng Chữa trị để Phần 4/7 làm.
- Health/Resolve tối đa tính từ chỉ số gốc cộng mutation, không bị trauma hay phạt giáp làm giảm.
- Tạo nhân vật: tổng chỉ số đúng 14, mỗi chỉ số 1–4; tổng điểm kỹ năng đúng 10, mỗi kỹ năng 0–3.
- Không cầm vũ khí thì đánh bằng `fists` (fight, sát thương 1, không xúc xắc đen).
- Trang bị hỏng một bậc mỗi con 1 trên xúc xắc đen sau push; về 0 thì hỏng hẳn, không dùng được. Món bậc gốc 0 không bao giờ hỏng.
- Giáp đang mặc trừ AGI hiệu dụng theo `agility_penalty`, kể cả khi giáp đã hỏng. Giáp hỏng không cho xúc xắc đen, nhưng giáp tự nhiên từ mutation vẫn tính.
- Sửa đồ: tung WITS + Tech, mỗi con 6 hồi 1 bậc; được chọn push khi thất bại, hậu quả push áp vào WITS.
- Chiến đấu dùng 3 nấc tầm `melee`/`near`/`far` chung cho cả trận 1v1 (tạm thời, cho tới khi có bản đồ ở Phần 5). Mỗi lượt di chuyển 1 nấc rồi làm 1 hành động; di chuyển miễn phí, chưa cần tung Move.
- Vũ khí cận chiến chỉ đánh ở `melee`. Vũ khí tầm xa đánh được tới tầm của nó; bắn ở `melee` bị -1 xúc xắc.
- Thứ tự lượt mỗi vòng: xáo ngẫu nhiên (thay cho rút bài).
- Thứ tự phòng thủ: cover (chỉ với đòn tầm xa) -> khiên -> giáp. Mỗi con 6 chặn 1 sát thương; mỗi con 1 trên xúc xắc đen làm lớp đó mất 1 bậc (không cần push). Sát thương về 0 thì dừng, lớp sau không tung.
- Giáp tự nhiên (mutation) tung như xúc xắc xanh nên không bao giờ hỏng.
- Xuyên giáp chia đôi số xúc xắc giáp (không ảnh hưởng khiên và cover).
- Khiên là đồ `slot: "shield"` trong `armor.json`, cũng trừ AGI theo `agility_penalty`.
- Bộ phận (trong `rules.combat.body_parts`): thân 0/+0; đầu -2 xúc xắc/+2 sát thương; tay -1/+0, trúng thì vũ khí địch hỏng 1 bậc; chân -1/+0, trúng thì địch không di chuyển được ở lượt kế. Hiệu ứng chỉ áp khi có sát thương lọt qua.
- Kết liễu: đánh trúng mục tiêu đang Broken (Health hoặc Resolve = 0) thì mục tiêu chết.
- Nhân vật Broken hoặc chết không hành động được; trận 1v1 kết thúc khi một bên không hành động được. Quá `max_rounds` (100) thì hòa.
- AI: tiến/lùi về tầm ưa thích của vũ khí (cận chiến -> `melee`, tầm xa -> `near`), đánh vào thân, push khi trượt nếu chỉ số đang dùng còn >= 2. Vũ khí hỏng thì đánh tay không.
- Chưa làm: các special khác ngoài `armor_piercing` (burn, blast, full_auto, spread, silent, stun); rút lui khỏi cận chiến bằng Move; stress trong chiến đấu; cứu người đang `dying` (để Phần 7).

### Ghi chú cân bằng (Phần 4)

Lệnh `python -m game.sim 500 1` (người chơi STR 4 AGI 4 WITS 3 EMP 3) cho kết quả:
- Súng lục + áo da: thắng 100% chuột phát sáng, 94% kẻ nhặt rác, 51% thủ lĩnh băng cướp, 80% drone, 16% gã khổng lồ.
- Súng trường + giáp sắt: thắng 80% thủ lĩnh, 41% gã khổng lồ.
- Trận rất ngắn (trung bình 2–3 vòng): luật YZE vốn chết nhanh.
- Đồ có bậc 1 (súng lục chắp vá, áo vải) hỏng hẳn chỉ sau một con 1 khi push; giáp mất bậc khá thường xuyên. Cần xem lại khi có vòng lặp nhặt đồ và sửa đồ.
- Phần 5 dùng bản đồ lưới, đi 8 hướng, khoảng cách Chebyshev. Mỗi lượt người chơi làm **một** việc (đi 1 ô, đánh/bắn, hoặc chờ) theo kiểu roguelike, khác với "di chuyển + hành động" của trận 1v1 ở Phần 4. Đổi mục tiêu, đổi bộ phận nhắm, bật/tắt push không tốn lượt.
- Tầm chiến đấu lấy từ khoảng cách ô (`rules.combat.band_max_distance`): 1 = melee, 2–6 = near, 7–12 = far. Đòn đánh cần đường ngắm (ô ở giữa phải trong suốt).
- Đâm vào kẻ địch là tấn công bằng vũ khí đang cầm (súng ở tầm melee bị -1 xúc xắc). Phím `f` bắn mục tiêu, tự chọn kẻ địch gần nhất nếu chưa có mục tiêu.
- Người chơi không có lệnh push từng lần; thay bằng chế độ "tự push khi trượt" bật/tắt bằng phím `p`.
- Cover lấy từ ô kẻ bị bắn đang đứng (`tiles.json` trường `cover`, vd. đống đổ nát = 1). Cover bị phá hết thì ô biến thành nền đất.
- Tầm nhìn: bán kính 8 (`rules.world.fov_radius`), đường Bresenham; tường cạnh ô nền đang thấy cũng được hiện. Ô đã khám phá mà không thấy nữa vẽ màu xanh đậm. Kẻ địch chỉ hiện khi đang thấy.
- AI trên bản đồ: thấy người chơi (bán kính 7, có đường ngắm) thì nhớ vị trí; đánh được thì đánh, không thì đi theo đường ngắn nhất (BFS) tới người chơi hoặc chỗ thấy lần cuối; tới nơi không thấy ai thì mất dấu. Kẻ địch chưa phát hiện người chơi thì đi lang thang quanh chỗ sinh (`wander_chance`, `wander_radius`).
- Thế giới sống theo lượt (kiểu Caves of Qud), thêm ngày 2026-11-23: thời gian chỉ trôi khi người chơi hành động. Mỗi hành động tốn `action_cost` (100) năng lượng; kẻ địch cộng năng lượng bằng `speed` trong `enemies.json` (chó hoang 150, drone 125, chuột 120, người 100, gã khổng lồ 75) và hành động mỗi khi đủ 100. Sau kẻ địch là lượt môi trường (`game/environment.py`): ô có `emits: "gas"` (nước độc) bốc khí, khí trôi theo gió, loang và loãng dần, không xuyên tường; khí đặc (≥ `harm_density`) có thể làm mất 1 máu, trừ kẻ có tag `irradiated`/`machine`. Ô có `anim` (nước) đổi ký tự theo lượt. AI lang thang và môi trường dùng RNG riêng (`world_rng`), không tiêu số của RNG xúc xắc.
- Kẻ địch Broken coi như đã bị hạ: vẽ `%`, không chắn đường, không đánh tiếp được (loot để Phần 6).
- Thắng khi bản đồ có kẻ địch và tất cả đã bị hạ; thua khi người chơi Broken.
- Bản đồ là JSON trong `data/maps/`: `rows` vẽ bằng ký tự ô, `@` là điểm xuất phát, chữ thường là điểm sinh kẻ địch (khai báo trong `spawns`). Ký tự `@`, chữ thường và khoảng trắng không được dùng cho ô.
- Đồ hoạ kiểu Caves of Qud, bước 1 (trong terminal), thêm ngày 2026-11-23: mỗi ô có màu chữ và màu nền riêng, lấy từ `data/palette.json` (màu RGB đặt tên + vai trò như `player`, `memory`, `target_bg`). Ô trong `tiles.json` có thể có `variants` (ký tự) và `colors` (màu) chọn theo vị trí ô, cố định qua mỗi lần vẽ, và `bg` (màu nền). Kẻ địch có `color` riêng. Cửa sổ rộng >= 70 cột thì có bảng bên phải (thanh HP/RES, vũ khí, mục tiêu, kẻ địch đang thấy); hẹp hơn thì giữ 2 dòng trạng thái. Thêm ô cỏ dại `"` và cây chết `T`. Khí độc chỉ dùng `░ ▒` để không trùng tường `▓ █`. Bước 2 (cửa sổ đồ hoạ bằng tcod) và bước 3 (hình ô vẽ riêng, tô 2 màu) chưa làm.
- `render()` là hàm thuần trả về khung hình (ký tự + màu chữ + màu nền), test bằng snapshot `tests/snapshots/`. Đặt `UPDATE_SNAPSHOTS=1` để ghi lại file mẫu khi cố ý đổi giao diện. `ui_terminal.py` chỉ đổi phím thành lệnh và tô màu.
- Chạy game ngoài terminal thật (vd. chuyển hướng đầu vào) thì game báo lỗi và thoát, thay vì vẽ lại liên tục.
- Hiệu ứng chiến đấu (thêm ngày 2026-11-23): mỗi đòn đánh ghi một `AttackEvent` vào `GameState.events` (xoá đầu mỗi lệnh). `game/effects.py` đổi sự kiện thành các khung phủ lên bản đồ; `render(..., overlay)` vẽ, `ui_terminal.play_effects` phát, nhấn phím để bỏ qua.

### Phần 6: thế giới random (2026-11-23)

- **Bối cảnh:** TP.HCM và các tỉnh lân cận, nhiều năm sau "Ngày Tàn Lửa" (sự kiện tự đặt, không nói rõ nguyên nhân). Dùng địa danh thật, mọi thứ khác (kẻ địch, phe, cốt truyện) tự tạo. Không dùng sự kiện lịch sử thật làm nguồn phóng xạ: Biên Hòa nhiễm xạ vì "kho hoá chất vỡ trong Ngày Tàn Lửa".
- **Lưới vùng** (`data/regions.json`), mỗi vùng một ô (x, y); đi ra mép bản đồ là sang vùng kề bên (cả 4 hướng; đi chéo ở góc thì thử từng trục). Không có vùng bên đó thì bị chặn, không tốn lượt.
  ```
  y\x  0           1             2             3
  0    Củ Chi      Hóc Môn*      Thủ Dầu Một   Biên Hòa
  1    Bình Chánh  Tân Sơn Nhất  Quận 1        Thủ Đức
  2    Bến Lức     Chợ Lớn       Nhà Bè        Nhơn Trạch
  3                              Cần Giờ
  ```
  (* = nơi xuất phát, `rules.world.start_region`). Mỗi vùng có địa hình (`biome`), mức nguy hiểm 1–5, phóng xạ nền, tỉ lệ gặp gỡ, bảng gặp gỡ, bảng loot cho thùng đồ.
- **Sinh bản đồ** (`game/mapgen.py`), mỗi vùng 64×32 ô (`zone_size`), 6 địa hình: `urban` (lưới đường, nhà ống có cửa, xác xe máy, nhà sập), `urban_open` (thưa, đường rộng), `industrial` (nhà xưởng vách tôn, bãi công-te-nơ, hồ hoá chất, vùng nhiễm xạ), `rice` (ruộng, bờ ruộng, kênh có cầu, xóm nhà tôn, bụi tre), `rubber` (cây cao su thẳng hàng, khoảng trống), `mangrove` (cellular automata: lạch nước, bùn, cây đước). Bản đồ không có tường bao; luôn đào lối đi từ giữa ra giữa 4 mép. Kẻ địch, đồ và điểm tới chỉ đặt ở ô nối được với giữa bản đồ.
- **Cùng seed thì cùng thế giới:** bản đồ, thùng đồ và nhóm địch ban đầu của mỗi vùng sinh từ `Random(f"{seed}:{region_id}")`, nên thứ tự ghé vùng không làm đổi vùng. Gặp gỡ, thời tiết, loot khi hạ địch dùng `Random(f"{seed}:world")`; xúc xắc chiến đấu dùng `Random(seed)`. Vùng đã ghé được giữ nguyên (`ZoneState`) để quay lại.
- **Nhóm địch ban đầu:** 1 + danger nhóm, đứng cách điểm xuất phát ít nhất 14 ô, chưa phát hiện người chơi (lang thang).
- **Gặp gỡ mỗi lượt:** xác suất = `encounter_rate` của vùng × hệ số đêm (`night_encounter_mult` 1,5) × hệ số thời tiết. Nhóm xuất hiện ngoài tầm nhìn, cách 9–18 ô (`encounter_distance`); 50% (`encounter_hunt_chance`) nhóm đã đánh hơi thấy người chơi và kéo tới, có tin nhắn "Có tiếng động ở phía ...". Không sinh thêm khi đã có `max_active_enemies` (10) kẻ địch còn sống. Bảng `encounters.json` có trọng số, mỗi mục là một nhóm (vd. thủ lĩnh + quái xế) và cờ `time` any/day/night.
- **Ngày/đêm** (`game/climate.py`): mỗi lượt 1 phút, bắt đầu 06:00 ngày 1. Bình minh 05–07 và chạng vạng 17–19 nhìn xa 6; ban ngày 8; đêm 19–05 nhìn xa 4 (đèn pin). Tầm nhìn kẻ địch cũng giảm theo (7 / 6 / 5). Bảng gặp gỡ coi bình minh/chạng vạng là ngày. Khi vẽ, ô nền xa người chơi hơn 1 ô bị tối đi (75% lúc chạng vạng, 50% ban đêm).
- **Thời tiết** (`data/weather.json`): nắng gắt, nhiều mây, mưa rào, giông bão, sương khói, mưa phóng xạ. Cứ 40 lượt (`weather_change_every`) tung bảng `next` (trọng số, kiểu chuỗi Markov). Thời tiết trừ tầm nhìn (không dưới `min_fov_radius` 3), đổi tỉ lệ gặp gỡ, mưa rửa khí độc (`gas_decay_bonus`), mưa phóng xạ cộng phóng xạ khi ở ngoài trời. Hạt mưa vẽ trên ô ngoài trời, nghiêng theo gió.
- **Phóng xạ:** mức phóng xạ của ô = ô nóng nhất trong vòng 1 ô (đất nhiễm xạ 3, thùng phế thải 2) + phóng xạ nền của vùng + mưa phóng xạ (hai mục sau chỉ tính khi không có mái, ô `roof` như sàn nhà). Mỗi mức có 5% (`rad_gain_chance`) cho 1 điểm xạ; cứ 10 điểm (`rads_per_damage`) mất 1 máu. Kẻ địch không bị phóng xạ. Thuốc giảm xạ để Phần 7.
- **Loot:** bảng có trọng số (`loot_tables.json`), tung `rolls` lần. Đồ rơi ra có độ bền ngẫu nhiên từ 1 tới mức tối đa. Kẻ địch gục (do đòn đánh hoặc khí độc) rơi đồ theo bảng của nó thành đống đồ (`Pile`) trên ô; mỗi vùng có 2–4 thùng đồ (ưu tiên trong nhà) theo bảng loot của vùng. Ký hiệu `)` có vũ khí, `[` có giáp, `$` chỉ có phế liệu.
- **Túi đồ:** phím `g` nhặt cả đống dưới chân (tốn lượt); phím `i` mở túi, nhấn chữ cái để cầm/mặc (tốn lượt), món đang dùng cất lại vào túi. Phế liệu chỉ đếm số (dùng cho chế tạo/sửa đồ sau này).
- **Kẻ địch mới:** quái xế `q` (băng xe máy, gậy ống thép), người hoá dại `z` (nhiễm xạ), dơi quỷ `v` (ra đêm, nhanh), cá sấu đột biến `a` (Cần Giờ, Nhơn Trạch). Kẻ địch có `glyph` để sinh ngẫu nhiên. Vũ khí mới: dao rựa, hàm cá sấu.
- **Ô mới:** mặt đường, sàn nhà (có mái), xác xe máy (che 1), vách tôn, công-te-nơ, ruộng lúa, bờ ruộng, nước kênh, cây cao su, bụi tre, cây đước, bùn lầy, đất nhiễm xạ, thùng phế thải. `tiles.json` có thêm `roof` và `radiation`.
- **Bản đồ vẽ tay** (vd. `ruins`) vẫn chơi được như cũ: không có ngày/đêm, thời tiết, gặp gỡ; thắng khi dọn sạch địch. Thế giới mở không có điều kiện thắng (chờ Phần 9).
- `python -m game.play` mặc định vào thế giới mở với seed ngẫu nhiên và in seed khi thoát.

## 7. Nhật ký làm việc

### 2026-11-28 (phiên 13): lối chơi chữ kiểu quản lý, khu vực, phục kích, sự kiện mỗi ngày (v2.0.0)

- **Bỏ đi từng ô:** người chơi không thấy bản đồ lưới nữa. Bản đồ vùng (64×32 ô, vẫn chạy ngầm để giữ đúng luật tầm bắn,
  tầm nhìn, xóm, chốt, chỗ chứa) chia lưới 3×3 khu (`game/areas.py`, `data/areas.json`). Tên khu theo loại ô chiếm nhiều chỗ
  nhất (đồng lúa, rừng rậm, dãy phố, bến sông, đồn điền cao su...) hoặc theo xóm / quán / chốt / khu định cư; khu gần như
  không có chỗ đặt chân thì không vào được. Bấm khu là tới (`areas.enter`): tốn `turns_per_step` lượt mỗi mảng đi qua (đi
  xe nhanh gấp đôi). Dọc đường có thể bị **phục kích** (`ambush_chance`: nền + mức nguy hiểm vùng, nhân theo kiểu khu, đêm,
  thời tiết, trừ theo Lén lút, đi xe, có đồng đội): một nhóm kẻ địch của vùng hiện ra quanh bạn và đã thấy bạn. Đang giao
  tranh mà bỏ đi thì tung Di chuyển, hỏng thì kẻ địch được đánh thêm. Sang vùng kề bên (`areas.leave`) cũng có thể bị phục
  kích lúc tới. Kẻ địch lạ không còn tự hiện ra mỗi lượt (`encounter_turn` chỉ còn người tìm tới vì tin đồn).
- **Sự kiện mỗi ngày** (`game/events.py`, `areas.json daily`): hai cơ hội mỗi ngày (9 giờ, 19 giờ), mỗi cơ hội `chance`;
  26 sự kiện theo thời kỳ, kiểu khu, ngày/đêm (hành khất, móc túi, cướp chặn đường, thú dữ, mời rượu, đám cưới, đấu vật,
  lính Tây khám xét, thuế thân, mật thám, truyền đơn, nạn đói 1945, Bình dân học vụ, tản cư, bắt lính, máy bay rà
  sát...). Mỗi lựa chọn có thể cần tiền, cần đồ, tung kỹ năng; kết quả: tiền, đồ, máu, Resolve, XP, cảm tình phe giữ vùng,
  thời gian trôi, hoặc đánh nhau. Nghỉ, Sống qua ngày dừng lại khi có chuyện. Kiểm tra dữ liệu: `data._check_areas`.
- **Giao diện mới** (`game/ui/`, pygame, bấm chuột): thanh trên (ngày giờ, thời tiết, Chờ 1 giờ / Nghỉ / Sống qua ngày),
  menu trái 13 màn (Khu vực, Nhân vật, Túi đồ, Chế tạo, Sức khỏe, Gia đình, Kinh doanh, Định cư, Đồng đội, Nhiệm vụ, Tin
  tức và lịch sử, Bản đồ cả nước, Hệ thống), thẻ nhân vật bên phải, nhật ký dưới. Màn Khu vực: lưới thẻ các khu, người
  trong khu (Nói chuyện / Mua bán / Tấn công / Chi tiết), đồ vật (lục, nhặt, tháo, đập), bảng Giao tranh khi có kẻ địch
  (đánh, nhắm bộ phận, ném, thuyết phục, thủ thế, bỏ chạy), đường sang vùng kề bên. Cửa sổ nổi cho sự kiện, mua bán, bảng
  nhiệm vụ của quán, bị bắt, người muốn đi theo, thủ lĩnh lưu lạc, lục đồ, Sống qua ngày, gượng dậy / nối dõi / bia mộ.
  Tạo nhân vật cũng bằng nút bấm (`game/ui/start.py`). `App(headless=True)` chạy không cần màn hình để test.
- **Lược bỏ:** `render.py`, `ui_terminal.py`, `gfx.py`, `figures.py`, `anim.py`, `effects.py`, `zoom.py`, `tilegen.py`,
  `mods.py`, `audio.py`, `sfx_gen.py`, `map_view.py`, `genesis.py`, `business_view.py`, `interact.py`, `call.py` (gọi
  lớn / vẫy tay), `aside.py` (nhờ tránh đường), `duel_cli.py`, `tools/make_sprites.py`, `data/sprites.json`,
  `data/geo.json`, `data/palette.json`, bản exe cũ và các file .bat trong `release/`. Phụ thuộc `blessed` bỏ, `pygame-ce`
  thành bắt buộc. Câu nhắc trong game không còn nói tới phím, con trỏ.
- Sửa lỗi phát hiện khi bấm thử ngẫu nhiên hàng nghìn lần: kẻ địch đã thấy bạn nhưng khuất tầm nhìn thì nút Bắn không làm
  gì; nay bạn tự lần tới gần.
- Tests: 1071 qua (thêm `test_areas.py`, `test_events.py`, `test_ui.py`; bỏ test của phần giao diện cũ).

Mỗi phiên ghi lại: đã làm gì, trạng thái commit, việc dở dang. Mới nhất ở trên.

### 2026-11-27 (phiên 12, tiếp 2): người làm thuê là NPC thật, gộp kỹ năng còn 12 (v1.2.0)

- **Kỹ năng:** gộp Do thám và Phân tích thành **Quan sát** (id `scout`), đủ 12 kỹ năng, 3 mỗi chỉ số. Đọc dấu vết tung
  WITS + Quan sát; talent Óc suy luận đổi thành perk `analyze_dice`.
- **Người làm thuê** (`game/workers.py`, `economy.json business.workers`): bỏ con số "người trông", thay bằng `Worker`
  (tên, tuổi, tay nghề 1–5, trung thành 0–100, lương, chỗ ở, việc: staff / craft / crew). Thuê từ người tìm việc mỗi ngày
  của vùng (`candidates`, theo dân số) hoặc mời người trung lập trên bản đồ (`hire_actor`, bảng tương tác "Mời về làm
  thuê"); không giới hạn số người. Cơ sở mới `dorm` (nhà tập thể, 8 giường, 1 quan/ngày); khu định cư cũng có giường.
  Mỗi ngày (`workers.day`, gọi đầu `business.day`): trả lương từ két (tiền về chợ của vùng), nợ lương / ngủ đường giảm
  trung thành, quá hạn thì bỏ việc; lương so với mức xứng đáng làm trung thành tăng / giảm; làm lâu lên tay nghề; trung
  thành thấp thì ăn cắp tiền két, hàng kho, quá thấp thì bỏ đi. Đối xử: thưởng, tăng / giảm lương, hỏi han (nói chuyện,
  mỗi ngày một lần), giao việc, chuyển cơ sở, sa thải; người áp tải chết hay bạn đánh người làm thì ai cũng sợ.
  Sức làm = tay nghề × (0,5 + trung thành / 200): cửa hiệu nhân phần khách (`shop_boost`), nhà thuốc / tiệm rèn giới hạn
  số khách (`service_capacity`, bạn có mặt thì tự tiếp thêm), xưởng chạy ca theo tỉ lệ sức thợ (`factory_share`; xưởng
  của bạn không còn tự trả lương dân), tuyến hàng chở `crew_capacity` món mỗi người áp tải, người áp tải đi theo đoàn xe
  thật, chết dọc đường thì mất người. Người làm thuê đứng quanh xóm / khu định cư trên bản đồ (`sync_zone`).
  Ván cũ: số "người trông" cũ đổi thành người làm thật lúc tải (đã thử với file lưu v1.1.0).
- Tests: 1285 qua (2 test màu render như trước).

### 2026-11-27 (phiên 12, tiếp): nhờ tránh đường, phân tích dấu vết

- **Chắn đường** (`game/aside.py`, `living.json aside`): đi vào người trung lập thì giao diện hỏi (`ui_terminal.bump_menu`):
  nhờ tránh đường (lệnh `ask_aside`), nói chuyện, tấn công (vẫn phải xác nhận). Khả năng chịu theo thiện cảm, Thuyết phục,
  quen biết; người buôn, lính gác, nhân viên quán khó hơn; bị từ chối nhiều lần thì càng khó. Chịu thì họ bước sang ô
  bên cạnh (không chắn hướng đi tiếp) và bạn bước tới; hết chỗ thì đổi chỗ. Người vừa nhường đường đứng yên `stay_turns` lượt.
  Bảng tương tác trên người trung lập cũng có "Nhờ tránh đường".
- **Phân tích dấu vết** (`game/forensics.py`, `living.json forensics`): kỹ năng Do thám đổi tên thành Quan sát (id vẫn
  `scout`) và gánh luôn việc đọc dấu vết (đã thử thêm kỹ năng Phân tích riêng rồi gộp lại cho gọn 12 kỹ năng); talent
  `oc_suy_luan` (perk `analyze_dice`). Mỗi vùng ghi dấu chân NPC (trừ trên đường, nước, trong nhà), chỗ ẩu đả, vết máu, chỗ lục xác, hiện trường
  phạm tội; cũ thì mất, mưa xoá dấu chân nhanh gấp `rain_mult`. Lệnh `analyze` (con trỏ lên ô trong 2 ô, hoặc lên chính
  mình: bán kính 2): tung WITS + Quan sát + Óc suy luận (+ nửa Chữa trị khi có xác), cộng mức hiểu có sẵn (`insight`).
  Mức 1: chuyện gì; 2: bằng gì, khi nào, mấy người, nam nữ, lộ ngách ẩn; 3: ai làm, truy vết (`tracking`: dòng ở thanh
  bên, dấu chân tô trên bản đồ), đồ đánh rơi, đồ chôn giấu (mỗi ô một lần). Xác ghi `died_turn`, `looted_by`.
- Tests: 1275 qua (2 test màu render như trước).

### 2026-11-27 (phiên 12): dọn bối cảnh cũ, địa hình và đồ theo thời kỳ, tin tức, tố giác (v1.1.0)

- **Dọn hậu tận thế:** bỏ hẳn giáp trợ lực, khối năng lượng, trạm sạc, súng điện (loại `energy`), địa hình khu công nghiệp,
  xác máy, dị nhân; đổi tên ô và chỗ chứa (xác xe máy thành xe đạp hỏng, công-te-nơ thành kiện hàng, thùng phuy thành gốc cây
  mục, vách tôn thành vách tre trát đất); vụ án, nhiệm vụ, xem đồ, thiên bẩm (mutations), talent, thời tiết, chữ trong code.
- **Địa hình theo năm** (`mapgen.generate_rows(..., year)`): thêm `mountain` (vách đá, cây rừng, suối, ruộng bậc thang, nhà sàn),
  `forest`, `citadel` (hào, tường thành, cổng, pháo đài góc; không đào đường xuyên tường). Cao su trước 1905 là rừng chồi.
  Đồ ngoài phố: xe bò, chum vại; xe đạp từ 1910, xe hơi từ 1930; năm chiến tranh (`mapgen.WARS`) thì nhà sập, lũy đất.
  13 vùng núi, 2 vùng rừng, 4 thành lũy (Huế, Sơn Tây, Quảng Trị, Vĩnh Long). Ô mới: rock, jungle_tree, stream, terrace,
  plank_wall, citadel_wall, moat, gate, yard, cart, jars, earthwork.
- **Đồ, địch, nghề theo thời kỳ:** `eras.substitute` (chuỗi `next` ở vũ khí/giáp, không có thì cùng nhóm mới nhất), dùng cho
  kẻ địch, lính chốt; `era_names` đổi tên (lính lệ → tuần đinh → tự vệ → dân vệ). Thêm 16 vũ khí, 4 giáp, 11 vật phẩm,
  13 kẻ địch (hổ, rắn, gấu, thổ phỉ, cướp biển Tàu Ô, lính Tây, khố xanh, mật thám, lính Nhật, Lê dương, Bình Xuyên, kẻ đào
  ngũ, biệt kích), người đưa tin; bảng gặp gỡ lọc theo năm; xe Jeep, Vespa; đồn điền cao su có `era`.
- **Sống qua ngày** (`rest.begin/step/finish`): giao diện cho từng ngày trôi `day_seconds` (cả quãng 1,5–20 giây), hiện ngày
  tháng, chuyện trong ngày, phím bất kỳ là dừng. Tính toán khoảng 18 ms/ngày.
- **Tin tức** (`game/news.py`, `living.json news`): tin lớn ở ngoài `news_radius` không báo ngay mà lan từng vùng (tốc độ theo
  thời kỳ); lính trạm / người đưa thư / giao liên / người đưa tin, mõ làng, kẻ tung tin dạo (đồn trước sự kiện sắp tới) mang
  tới; người trong vùng kể khi nói chuyện; Sống qua ngày dừng khi người đưa tin ghé. Biên niên sử ẩn tin chưa nghe.
  Sự kiện lịch sử bắt đầu ở nơi xảy ra (`timeline.places`). Tin xảy ra lúc vào ván thì biết ngay.
- **Tố giác** (`game/crime.py`, `living.json crime`): nhân chứng chạy tới lính canh gần nhất, kể lại, dẫn lính tới chỗ xảy ra;
  lính thấy tận mắt thì ra tay ngay. Người chơi bị bắt: nộp phạt, đút lót (tung Thuyết phục), chịu tội (roi thời Nguyễn, ngồi tù
  sau 1885, `crime.jail`), chống lại (cả xóm thù, truy nã). NPC phạm tội (cướp đánh dân, ẩu đả trong quán): chịu trói hoặc bị
  đánh gục. Không có lính canh: nhân chứng rời vùng lên huyện báo quan, bị truy nã. Đánh người trong xóm không còn làm cả xóm
  biết ngay (trừ khi lính canh thấy); người bị đánh thì giận riêng (`grudge`). Thời kỳ đổi tên lính, người cầm quyền, nhà lao,
  mức phạt, đút lót (miền Bắc sau 1954 khác).
- **Hình ảnh:** mũ mới (nón chóp, khăn đóng, kê-pi, mũ nồi, mũ sắt, mũ phớt), dải khố, giáo, kiếm; trang phục theo thời kỳ
  (`figures.ERA_LOOKS`, sprite `a:kind@năm`); sprite cho 11 loại người, 3 thú, ngựa thồ, xe trâu, Jeep, Vespa, 12 ô mới, ô theo
  thời kỳ (`render.ERA_TILES`: đường 1930, tường 1900).
- **Sửa lỗi:** tải ván không đặt lại năm (đồ sai thời kỳ tới ngày hôm sau); tủ trong nhà nhỏ bịt lối tới nhau.
- File lưu v1.0.0 vẫn tải được (đã thử). Tests: 1261 qua (2 test màu của render chỉ lỗi khi không có terminal màu, như trước).

### 2026-11-27 (phiên 11): đổi bối cảnh sang Việt Nam 1858–1975 (v1.0.0)

Theo `doc-brief/Vietnam_Historical_Encyclopedia_1858_1975.docx` và quyết định của người chơi: luôn bắt đầu 1/9/1858;
có hôn nhân, con cái, nối dõi; lịch sử đổi được nhưng rất khó; cả nước Bắc vào Nam; bỏ thảm sát Mỹ Lai; nhân vật lớn
có xuất hiện nhưng rất khó gặp; có phe nhỏ, gia tộc đối thủ. Làm trong worktree `worktree-lich-su-1858` (chưa merge
vào `main`, chưa push: chờ người chơi). Nhánh gồm cả phần phiên 10 chưa commit trước đó.

- **Lịch, tuổi:** `game/dates.py` (ngày 1 = 1/9/1858), `game/aging.py` + `rules.json` `age` (18–60 tuổi; trẻ: 15 điểm
  chỉ số, 7 kỹ năng, trần STR/AGI 5; có tuổi: 12 điểm chỉ số, 15 kỹ năng, trần WITS/EMP 5, thêm talent, uy tín; sau 40
  tuổi sinh nhật có thể yếu đi, sau 60 có thể chết già). Thanh bên hiện ngày/tháng/năm và tuổi.
- **Sống qua ngày:** `game/rest.py` + `rules.json` `live`, menu `l` trên chính mình: 1 ngày / tuần / tháng / mùa, chạy
  theo ngày (`GameState.day_hooks`), tự dừng khi gặp chuyện, có tin lớn, bị thương.
- **Đồ theo thời kỳ:** trường `era` ở vũ khí, giáp, vật phẩm, xe; `game/eras.py`; loot và hàng trong làng lọc theo năm
  (`data.runtime["year"]`). Vũ khí: súng kíp, hỏa mai, nỏ, Minié, Chassepot, Gras, Lebel, MAS-36, MAT-49, AK-47, M16...
  Id cũ đã đổi tên trong toàn bộ data/code/test (script đổi id có ranh giới từ).
- **Bỏ hậu tận thế:** phóng xạ thành *lam chướng* (sốt rét, khí độc rừng; ký ninh, thường sơn), đèn pin thành đuốc,
  phế liệu thành *quan tiền*, kẻ địch (chuột cống, chó dại, giặc cỏ, lính thủy quân Pháp, hảo hán giang hồ, lính lệ...),
  ngựa thồ / xe trâu ăn cỏ gạo (`fuels.fodder`), xe hơi từ 1910, không còn trạm sạc.
- **Nghề:** 39 nghề có `era`, `parts` (bac/trung/nam), `sex`, `age`; 6 xuất thân có sẵn (Lính thú, Thợ rèn, Thầy lang,
  Kẻ buôn lậu, Phường săn, Lính trạm) tự chia lại điểm theo tuổi (`origins.adapt_background`). Luồng tạo nhân vật:
  sinh thế giới → Hardcore → Tuổi → Giới tính → Xuất thân (`o` chọn nghề, `r` ngẫu nhiên) → Tên. Bỏ màn hỏi số năm.
- **Bản đồ:** 61 vùng cả nước (`regions.json` có `part`), `geo.json` bờ biển, biên giới, sông, `insets` theo miền; bản đồ
  tổng/màn sinh thế giới chọn vùng bằng `REGION_KEYS` và ↑↓, minimap 5 hàng.
- **Lịch sử:** `history.json` có `historical_factions` (25 phe), `relations`, `timeline` (59 sự kiện 1858–1975);
  tiền sử 20 năm (1838–1858). `game/timeline.py` chạy sự kiện đúng ngày; `resist` cho phép đổi lịch sử khi phe bị hại
  đủ mạnh, người chơi đủ uy tín và đã giúp họ đủ nhiều lần (`Faction.aided`); sự kiện có `after` bị bỏ theo. Phe có thật
  (`Faction.historical`) không bị chính trị ngẫu nhiên xóa sổ hay cướp đất của nhau, hồi dần về sức mạnh gốc.
- **Nhân vật lịch sử:** `famous.json` 24 người, sống đúng năm, đúng nơi (`places`), phải có uy tín với phe của họ và may
  mắn (`meet`) mới gặp.
- **Dòng tộc:** `game/family.py` + `rules.json` `family`, menu `f`: mai mối ở làng, sính lễ, vợ lẽ trước 1959, có mang,
  sinh nở, chết yểu, học chữ/võ/nghề, chọn người nối dõi; chết thì người con từ 16 tuổi nối dõi (giao diện
  `succession_menu`), hết người thì tuyệt tự. Kiểu phe `clan` (Họ Trần...). 30/4/1975 hiện bảng tổng kết.
- **Hiệu năng:** cả nước nhiều chợ nên buôn gánh 3 ngày một chuyến (`peddlers.every_days`), bảng giá đầu ngày.
- Tests: 1234 qua (2 test màu của render chỉ lỗi khi không có terminal màu, như trước).

### 2026-11-27 (phiên 10, tiếp 4): kinh tế thật, hậu cần, NPC buôn bán, kinh doanh của người chơi

**CHƯA commit.** 1163 test qua (thêm `tests/test_economy.py`, 21 test). pyflakes sạch. Cấu hình `data/economy.json` (+ schema, kiểm tra chéo mã vật phẩm và địa hình).

- **Chợ mỗi vùng** (`game/economy.py`, `GameState.economy`): dân số (theo độ nguy hiểm), tiền của dân + người buôn, hàng tồn, mức thiếu, trữ lượng phế tích. Mỗi ngày (`new_day`, chạy bù khi đi nhanh / nghỉ lâu): xưởng làm việc → dân tiêu thụ → dân đói thì chuyển sang vùng kề bên có gạo → các phe nuôi quân, thu thuế, chi tiêu → buôn gánh giữa vùng kề nhau → nhóm A-life ăn uống, mua bán → người buôn bày lại hàng.
- **Không có hàng tự sinh**: xưởng theo địa hình (ruộng lúa, vườn thuốc, vườn cao su, ruộng muối, bãi săn, bãi phế liệu đào phế tích cạn dần, lò bào chế, phòng thí nghiệm, xưởng thuốc súng, xưởng nạp đạn và lò rèn dùng chính công thức của workshop.json, trạm sạc). Xưởng chế biến mua đủ nguyên liệu ở chợ rồi mới làm, thiếu thì nghỉ; hàng ế thì nghỉ. Người buôn trong xóm bày đúng hàng chợ đang có (sạp có thể trống), vốn là tiền chợ; mua bán với bạn đổi hàng và tiền của chợ. Giá theo cung cầu (tồn kho so với nhu cầu, mức thiếu), dân giàu mua sắm nhiều hơn (trừ gạo, muối).
- **Tiền không tự sinh**: lương công nhân về dân, lãi xưởng dân về dân, lãi xưởng của phe và thuế về ngân khố, phe chi lại cho lính đồn trú và các vùng mình giữ; phe sụp đổ thì kho bạc về phe thắng (hoặc dân hôi của); nhóm mới lấy tiền từ ngân khố / chợ quê. Mô phỏng 3 seed × 200 ngày: tổng tiền ổn định (hơi giảm do hao hụt thật), hàng có trần, dân 400–520, 1–4 / 13 vùng thiếu gạo (vùng xa, vùng chiến tranh).
- **NPC buôn bán, hậu cần** (`game/trade.py`): nhóm A-life có `purse`, `cargo`, phải ăn gạo (đói thì có người bỏ nhóm); lính được phe trả lương; nhặt rác đào phế tích rồi bán; thợ săn thắng bầy thú có thịt, da để bán; cướp xóa sổ nhóm khác thì lấy hết hàng và tiền; nhóm đói mua gạo của nhóm thừa gạo cùng vùng; đoàn buôn tìm món chênh giá nhất trong vòng 3 vùng không thù địch, mua đầy xe, đi bán, nộp thuế cho phe (gạo cũng là hàng buôn, giữ lại phần ăn đường).
- **Kinh doanh của người chơi** (`game/business.py`, `game/business_view.py`, x lên chính bạn → e; giá chợ → p): cửa hàng (dân, nhóm A-life, xưởng mua ở cửa hàng của bạn theo phần hàng bày so với chợ), phòng khám (tốn băng gạc mỗi ca), tiệm sửa đồ (tốn ống thép), xưởng (đúng địa hình, nguyên liệu trong kho hoặc mua ở chợ). Thuê sạp, lương người trông (không người trông thì đóng cửa khi bạn đi vắng), nửa tiền mở là vốn lưu động, nợ 5 ngày liền thì vỡ nợ. Tuyến hàng: đoàn xe thật (A-life loại `company`, thuê người áp tải) chở hàng giữa hai cơ sở, bị cướp thì mất. Lấy hàng / rút tiền phải đứng ở đúng vùng. Bậc: Hộ kinh doanh → Công ty (3 cơ sở, mua nguyên liệu rẻ 10%) → Tập đoàn (8 cơ sở, 3 vùng, rẻ 20%); giá trị tài sản cộng vào xếp hạng.
- Quán rượu: tin giao hàng lấy món đang thiếu nhất ở chợ; hàng giao vào chợ thật.
- Lỗi đã sửa trong lúc làm: tiền tự sinh (thu nhập mỗi vùng của phe), tiền kẹt trong ngân khố phe đã chết và trong tiền dự trữ xưởng, dân đói biến mất thay vì đi nơi khác, xưởng phế liệu không bao giờ nghỉ, đoàn buôn không chở gạo. Chi phí: 4 ms mỗi ngày kinh tế, tốc độ mỗi lượt không đổi.

### 2026-11-27 (phiên 10, tiếp 3): khách trong quán, NPC trú mưa, chết vì thời tiết, lục xác

**CHƯA commit.** 1142 test qua (thêm `tests/test_weather_life.py`, 12 test). pyflakes sạch, không còn đoạn trùng ≥ 5 dòng.

- **Rà soát thời tiết**: thời tiết chung cả thế giới, đổi kiểu Markov mỗi 40 lượt, chạy đúng; trước đây chỉ tác động lên người chơi, NPC không biết trời mưa, giông bão không gây hại gì. Thêm vào `weather.json` (schema cập nhật): `shelter` (1 nên trú: mưa rào; 2 phải trú: giông, mưa xạ), `gear` (giáp cho phép đi lại: áo mưa Rando che mưa và mưa xạ; giáp CSCĐ, giáp trợ lực che giông), `hazard` (xác suất mỗi lượt, sát thương, miễn nhiễm: máy; mưa xạ: kẻ nhiễm xạ, lời kể, lời cảnh báo, nguyên nhân chết).
- **NPC trú mưa** (`game/weather_ai.py`): người rảnh đi về chỗ có mái gần nhất (ô `roof`, bản đồ khoảng cách `alife.flow_field` dùng chung), trú tới khi tạnh; không có chỗ thì nép tại chỗ. Việc gấp vẫn đi (`urgent`): đang săn bạn, toán truy sát / đột kích, người của nhiệm vụ, đồng đội, lính đang trực (trừ trời nguy hiểm mà không có đồ). Thú chỉ trú khi trời nguy hiểm. Người trong xóm cũng vào nhà.
- **Chết vì thời tiết**: ai ở ngoài trời không có đồ bảo hộ có thể bị thương mỗi lượt; người gục thì hấp hối (cứu được), thú chết luôn (`GameState.hurt_npc`, dùng chung với chảy máu). Người chơi chịu giông bão, có cảnh báo khi thời tiết chuyển nguy hiểm. Ngoài màn hình: nhóm dừng lại trú, nhóm có việc gấp đi giữa bão thì người không đồ bảo hộ có thể chết (`weather_risk`), xác (`alife.Body`) nằm lại, nhóm nhặt nhạnh đi ngang thì lục, bạn tới vùng thì thấy xác (`place_bodies`).
- **NPC lục xác** (`game/npc_loot.py`): người rảnh của các nhóm nhặt rác / cướp / lữ khách / tị nạn / đột kích / tuần tra / truy sát và người vô chủ thấy xác còn đồ trong 8 ô thì tới lục: vũ khí / giáp tốt hơn thì thay, còn lại vào túi riêng (`Actor.bag`), chết thì túi rơi ra.
- **Khách trong quán** (`tavern.py`): quanh quầy là phòng có mái (bán kính 2, sàn trong nhà, cũng là chỗ trú mưa). Khách là người của các nhóm A-life đang nghỉ ở vùng (`choose_patrons`, trời xấu thì gần như chắc ghé; thêm loại nhóm `travelers` 1–2 lữ khách), lý do thật theo việc của nhóm (đi đâu, từ đâu, áp tải cho ai, trú mưa: `reason`), nói chuyện thì kể lý do + chuyện thật; nhìn vào thì thấy "Khách quán: ...". Nhóm nghỉ trước mặt bạn giờ biết lên đường lại (trước đây đứng mãi). Hai nhóm thù nhau trong quán không đánh ngay (`brawl_rule`) nhưng mỗi lượt có thể ẩu đả (`brawl_chance`), thường tay không, 25% rút vũ khí; dừng khi có người gục hoặc sau 25 lượt, rồi hạ hoả một lúc mới có thể đánh tiếp.
- Tối ưu: phòng quán lưu đệm, danh sách người có thể đụng độ lập một lần mỗi lượt, bỏ qua dò kẻ thù khi trong vùng không có hai phe thù nhau. 1500 lượt / 3 seed: trời quang 0,8 / 0,9 / 4,4 ms; mưa, bão 3,2–4,3 ms (nhiều NPC dừng lại trong vùng hơn).

### 2026-11-27 (phiên 10, tiếp 2): quán rượu, gộp code trùng, tối ưu

**CHƯA commit.** 1130 test qua. Thêm `tests/test_tavern.py` (8 test), `tests/helpers.py`.

- **Quán rượu** (`game/tavern.py`, living.json `tavern`): 75% số xóm có quán; nhân viên quán (vai `camps.TAVERN`, đứng quầy như người buôn, RNG riêng nên các xóm cũ không đổi). Nói chuyện → nộp hàng giao (nếu đủ) rồi mở bảng nhiệm vụ (`pending_board`, `render.board_frame`, lệnh `board_accept`). Mỗi ngày 4 tin, lấy từ nhu cầu thật trong 3 vùng quanh quán: người mất tích sau trận A-life (`alife.Missing`, khuôn `rescue`: người bị thương trốn ở điểm nhiệm vụ, nói chuyện là đưa về nhóm cũ; 10 ngày không ai tới thì chết), hàng đoàn buôn bị cướp (`alife.Lost` → `fetch` có kẻ cướp canh, phe chủ hàng quý bạn), săn bầy thú / băng cướp có thật (`hunt`, nhiệm vụ đi theo vùng nhóm đang ở), truy nã chỉ huy có hạng của nhóm thù địch (`bounty`), giao hàng cho xóm (`deliver`), thiếu tin thì lấy việc chung của vùng. `Quest` thêm `giver`, `squad`, `item`, `case_ref`.
- **Gộp code trùng**:
  - `game/regions.py`: khoảng cách và vùng kề (trước có ở history, politics, quests, alife);
  - `climate.today()`: ngày hiện tại (trước có ở politics, bases, rumors, camps);
  - `speech.capfirst()`: viết hoa chữ đầu;
  - `items.take()`: trừ vật phẩm, hết thì xoá (19 chỗ);
  - `quests.make_quest()`: tính thưởng nhiệm vụ (đài, quán, thủ lĩnh lưu lạc);
  - `politics.chronicle()`: ghi biên niên sử + báo tin (phe phái, A-life, cốt truyện, người nổi tiếng);
  - `politics.members()`: kiểu người của phe;
  - `GameState.give_quest`, `quest_slots_full`, `free_cells`, `spawn_special` (người nổi tiếng và thủ lĩnh lưu lạc dùng chung);
  - `map_view.region_legend()`: bảng vùng hai cột (bản đồ tổng + màn sinh thế giới);
  - `mods.sprite_size()`: cỡ sprite (gfx dùng lại);
  - `render._offer_rows()`: danh sách tin (đài + bảng quán);
  - test: `tests/helpers.py` (`veteran`, `rookie`, `open_world`, `frame_text`).
  - Dọn import / biến thừa (pyflakes sạch cả `game/` lẫn `tests/`). `pylint duplicate-code` không còn đoạn trùng ≥ 5 dòng.
- **Tối ưu**: `GameMap` lưu sẵn cỡ bản đồ (`_w`, `_h`, `__setstate__` cho ván lưu cũ), `walkable`/`transparent` so trực tiếp; `Character.can_act` không qua property; `active_actor_at` so toạ độ trước; A-life lưu đệm phe theo lượt, chỉ mục nhóm, ô mép, bản đồ khoảng cách (để ngoài GameState trong `alife._CACHES`, không vào file lưu). 1500 lượt / 3 seed: 0,7 / 0,8 / 3,5 ms mỗi lượt (trước khi tối ưu 1,0 / 2,8 / 5,8; bản gốc trước phiên 10: 0,7 / 0,8 / 4,9).

### 2026-11-27 (phiên 10, tiếp): cốt truyện rẽ hướng, A-life, chốt tự rút kinh nghiệm, xếp hạng

**CHƯA commit.** 1122 test qua (thêm `tests/test_living.py` 19 test, test cốt truyện rẽ hướng trong `tests/test_politics.py`). Cấu hình mới: `data/living.json` (+ `game/schemas/living.schema.json`, `GameData.living`).

- **Cốt truyện rẽ hướng** (`game/story_paths.py`): bỏ bảo vệ phe cốt truyện, phe nào cũng sụp được. Phe giữ cổ vật sụp: phe thắng cướp cổ vật (về vùng gốc của họ) hoặc cổ vật thất lạc ở vùng ngẫu nhiên; nhiệm vụ giành cổ vật đổi vùng, đổi lính canh, đồ cũ biến mất. Phe đối địch sụp: phe ghét phe kia nhất thay vào; không còn ai thì một phe mới nổi lên làm đối thủ. Trận cuối: kẻ thù sụp thì thắng luôn; phe mình bảo vệ sụp thì cổ vật về tay bạn, quay lại bước quyết định. `story_problems` bỏ qua phe chết khi cốt truyện đã xong.
- **A-life** (`game/alife.py`): quần thể 12 nhóm (`Squad`, lưu `GameState.alife`), 9 loại: tuần tra, đoàn buôn, đột kích, truy sát, thợ săn, nhặt rác, cướp vô chủ, bầy thú, tị nạn. Cứ 120 phút trong game một nhịp: nghỉ / đi sang vùng kề theo đích, tới đích làm việc (đoàn buôn: phe mạnh thêm qua `politics.support`; đột kích: đánh phe bị nhắm, thắng thì phe đó yếu đi, có khi mất vùng, chốt ghi "bị tập kích"). Nhóm thù nhau cùng vùng đánh nhau ngoài màn hình (thương vong thật, mất chỉ huy thì người khác lên thay hoặc tan rã, phe thiệt quân thì yếu đi qua `politics.faction_losses`). Phe mất: nhóm thành tàn quân vô chủ. Trong vùng bạn đứng, nhóm hiện thành actor (`Actor.squad`, `squad_slot`), đi theo bản đồ khoảng cách tới mép (`_flow`, BFS nhiều nguồn có lưu đệm) rồi rời vùng; rời vùng thì giữ số người, máu. NPC đánh nhau trên bản đồ (`fight_rivals`, `foe`): chỉ khi ít nhất một bên là người của nhóm A-life hoặc lính chốt (người thường giữ cách cư xử cũ). Toán truy sát: hạng bạn ≤ 2500 mà có phe thù thì phe đó treo thưởng.
- **Chốt / trụ sở** (`game/bases.py`, `GameState.bases`): vùng có chủ có chốt (vùng gốc là trụ sở, thủ lĩnh phe đóng ở đó). Lính theo kiểu phe, số lính theo sức mạnh. Đánh lính chốt thì ghi cách đánh (đêm, vào đầu, bắn tỉa ≥ 7 ô, đấu súng, cận chiến, đánh lén, chất nổ, xe); rời vùng / qua ngày thì khép vụ việc: 1–2 cách nhiều nhất thành biện pháp (đèn pin, mũ sắt, lính bắn tỉa, giáp dày, đi tuần cặp, chó nghiệp vụ, đứng giãn, ụ chắn, tăng quân; tối đa 2 bậc), áp dụng từ lứa lính bổ sung sau (`refill_days`), vào vùng thì có "Tin tình báo". 12 ngày không bị đánh thì bỏ bớt một bậc. Chỉ huy chốt chết: lính hoang mang (một nửa buông súng), phe -2 sức.
- **Xếp hạng** (`game/ranking.py`, `GameState.ranking`): người có hạng là thủ lĩnh phe, thủ lĩnh lưu lạc, chỉ huy chốt, chỉ huy nhóm A-life (≥ 2 người) và bạn. Điểm từ sức mạnh + thành tựu (`renown`: trận thắng, chiếm vùng, đột kích, xóa sổ nhóm khác); hạng = 10000·e^(−điểm/60), không trùng. Hạ người có hạng: bạn được 35% điểm của họ; thủ lĩnh chết thì phe -3 sức, người lên thay, 40% có nhóm ly khai (`politics.leader_killed`); chỉ huy nhóm chết thì nhóm tan tác. Màn "Bảng xếp hạng" (x lên chính bạn → n), hạng hiện khi nhìn vào người, báo khi hạng bạn đổi ≥ 5%.
- Sửa lỗi: vòng lượt kẻ địch duyệt bản sao danh sách (người rời vùng giữa lượt; con nhanh đi 2 bước).
- Tốc độ (1500 lượt, 3 seed): 1,0 / 2,8 / 5,8 ms mỗi lượt (bản cũ 0,7 / 0,8 / 4,9), số NPC trong vùng gấp đôi.

### 2026-11-27 (phiên 10): phe phái sống trong lúc chơi, thủ lĩnh lưu lạc, phe mới nổi

**CHƯA commit.** 1098 test qua (thêm `tests/test_politics.py`, 17 test).

- `game/politics.py` (mới): cứ `every_days` (3) ngày một nhịp chính trị (gọi từ `climate_turn` khi qua ngày): quan hệ trôi, gây chiến / hòa / liên minh, trận đánh (thua mất sức mạnh, có khi mất vùng giáp ranh; đất gốc giữ tới cùng), sức mạnh về 0 thì sụp đổ, địa bàn về phe thắng. Phe lớn mạnh lan sang vùng vô chủ. Cấu hình: `history.json` mục `politics`.
- Phe mới nổi: số phe còn sống ít hơn lúc đầu ván (tối thiểu `min_factions` 3) thì sau `regrow_days` (10–25) ngày có nhóm nhỏ mới (sức 1–2, một vùng; hết vùng vô chủ thì nổi dậy trong đất phe lớn nhất). Phe mới lớn nhanh hơn nhưng phe lớn giáp ranh có thể kéo quân dẹp (`crush`). Mô phỏng 20 thế giới × 1 năm: ~7 phe mới / thế giới / năm, phần lớn bị dẹp sớm.
- Thủ lĩnh lưu lạc (`Exile`, lưu ở `History.politics`): phe sụp đổ thì thủ lĩnh có thể trốn (`escape_chance` 0,65, tối đa 3 người), đi lang thang, có khi bị kẻ thù bắt, 90 ngày không ai gặp thì bỏ đi. Có mặt trên bản đồ (`sync_zone`, Actor.exile), trung lập. Nói chuyện: kể chuyện + nhờ giúp, giao diện hỏi y/n (`pending_exile`, `render.exile_frame`, lệnh `exile_answer`). Tin đồn khi nói chuyện với dân có thể chỉ chỗ họ trốn.
- Chiến dịch khôi phục 3 bước, mỗi bước là nhiệm vụ thật đánh vào phe chiếm đất: (1) cắt đường tiếp tế: hạ đoàn áp tải, phe chiếm đất -2 sức; (2) khởi nghĩa: giữ một điểm ở vùng cạnh đất gốc trước 2 đợt phản công, phe cũ hồi sinh ở đó, chiến tranh với phe chiếm đất; (3) hạ chỉ huy ở đất gốc (có hộ vệ, `Quest.guards` cho khuôn kill, hộ vệ không tính vào số cần hạ): lấy lại đất gốc, phe chiếm đất -3 sức, mất hết đất thì sụp. Đất gốc bỏ trống thì về luôn. Bỏ nhiệm vụ: quay lại nhờ tiếp được. Thủ lĩnh chết: chiến dịch tan.
- Người chơi tác động chung: hạ 4 người của một phe thì phe đó -1 sức; làm 2 nhiệm vụ cho một phe thì +1 sức. Nhiệm vụ của phe đã tan rã thì thất bại.
- Hai phe cốt truyện không sụp trước khi cốt truyện xong (sức tối thiểu 1). Kết thúc cốt truyện có hậu quả thật (`story_ended`): trao cổ vật thì phe kia bị xóa sổ; giữ cho mình thì phe kia tan rã, thủ lĩnh chết; phá hủy thì cả hai yếu đi.
- Màn lịch sử: sức mạnh từng phe, nhãn "mới nổi", mục "Thủ lĩnh lưu lạc" (người đã nghe tin), sự kiện trong lúc chơi ghi "Ngày N". Sự kiện gần người chơi (bán kính 2 vùng) hoặc chuyện lớn hiện "Tin tức: ..." trong nhật ký.
- Trường mới đều có mặc định (Faction.born_day/losses/support, Event.day, Quest.exile/stage, Actor.exile), `History.politics` tạo khi cần: ván lưu cũ vẫn tải được.

### 2026-11-26 (phiên 9): quân cờ lắc lư, hạt trúng đòn (v0.7.0)

**Đã commit + push, release v0.7.0.** 1081 test qua, exe build lại (selftest OK).

- `game/anim.py` (mới, hàm thuần theo thời gian, có test `tests/test_anim.py`): `Animator` nhớ chỗ vẽ của từng người/thú (`Cell.actor` = id) và camera. Đi một ô: trượt 0,16 s, nảy lên + lắc như nhấc quân cờ; tới nơi lắc nhẹ tắt dần 0,45 s rồi đứng yên. Nhảy xa > 2 ô thì đặt luôn. Camera trượt theo cùng nhịp.
- Trúng đòn: `AttackEvent` thêm `target_tags`, `serial` (`GameState._next_attack_serial`). `render.layer_hits` → `MapLayer.hits`; `anim.material`: người/thú máu đỏ, thẻ `irradiated` dịch xanh, `machine` tia lửa, trượt / giáp chặn hết bụi khói (máy bị chặn: tia lửa). Đạn xa chờ vệt đạn bay tới rồi mới toé (`hit_delay`). Chết: gấp đôi hạt.
- `render._map_tiles(margin=1)`: lớp bản đồ đồ hoạ có thêm 1 ô lề mỗi phía (`MapLayer.origin`, `margin`), để camera trượt không hở mép; dấu tiếng động vẫn bám mép khung trong. Ô người/thú giữ sprite đất bên dưới (`under`).
- `gfx.GfxTerminal._draw_layer`: 3 lượt (đất, người/thú theo `Pose` có xoay quanh chân đế, hạt trên một surface alpha). `kbhit` vẽ lại khung cũ khi `anim.busy` (~2 ms/khung). Terminal không đổi.

### 2026-11-26 (phiên 8, tiếp 10): đế dưới chân theo thái độ

**Chưa commit.** 1072 test qua. Bản exe chưa build lại.

- Người chơi chọn kiểu "đế có viền màu theo thái độ" (ảnh so sánh 3 kiểu). Lý do chính: sprite nhiều màu không còn tô theo màu kẻ địch, cần tín hiệu thù/bạn khi nhìn xa.
- `render.base_role`: base_player (xanh dương), base_ally (xanh lá), base_neutral (vàng), base_hostile (đỏ), base_target (trắng, viền dày hơn), base_dying (đỏ); màu ở palette.json (`base_*`). `Cell.base` gắn ở ô người/thú trong `_map_tiles`. `GfxTerminal._draw_base`: bóng mờ + nửa sau viền vẽ trước sprite, nửa trước vẽ sau (đè lên chân). Terminal bỏ qua. Esc → `b` bật/tắt (`state.show_bases`).

### 2026-11-26 (phiên 8, tiếp 9): thu phóng bản đồ

**Chưa commit.** 1069 test qua. Bản exe chưa build lại.

- `game/zoom.py`: mức (cỡ ô bản đồ, điểm ảnh) 16, 20, 24, 28, 32, 40, 48, 56, 64, 72. Mặc định = mức lớn nhất vẫn thấy `fov_radius`+1 ô mỗi phía theo chiều dọc và tầm `far` (12 ô) theo chiều ngang (cửa sổ 130×38: 32 điểm ảnh, 37×21 ô). Phím `+`/`=`, `-`/`_`, `0` (mặc định), lăn chuột (`GfxTerminal._pump` đổi MOUSEWHEEL thành phím); dùng được cả trong con trỏ. `state.tile_px`, `state.zoom_user` (đã tự chọn thì giữ; chưa thì đổi cỡ cửa sổ tính lại, KEY_RESIZE → `term.prepare`). Terminal không có thu phóng.
- Vẽ: trong cửa sổ đồ hoạ `render.map_rows` trả vùng ô "=" với ô góc trên-trái mang `MapLayer` (các ô bản đồ, cỡ `tile_px`); `GfxTerminal.present` vẽ lớp bản đồ trước (đặt giữa, cắt trong vùng), rồi chữ và cửa sổ nổi đè lên. `SpriteBook.surface(..., px)`: phóng to giữ nét, thu nhỏ làm mượt. `map_view` tính số ô theo mức thu phóng (con trỏ không ra ngoài).

### 2026-11-26 (phiên 8, tiếp 8): người nhiều màu, tư thế theo việc

**Chưa commit.** 1062 test qua. Bản exe chưa build lại.

- Người chơi duyệt mẫu (`scratchpad/proto`), yêu cầu: nhân vật chiến đấu luôn cầm vũ khí ở tư thế chiến đấu (như lính nhựa), mỗi người có hành động theo việc đang làm. Không làm theo tạo hình DF/Qud (đã từ chối, bản quyền/phong cách riêng).
- `game/figures.py`: dựng người 24×24 từ khung xương: 5 vóc dáng, 28 tư thế (chung: stand, walk, run, ready, aim, strike, down, sleep, sit; theo việc: walk_ready, kneel_aim, kneel_work, crouch, point, wave, write, hammer, cook, reach_up, bend_hoe, sit_work, carry, carry_walk, carry_water, carry_sack, walk_staff, drink, chop), trang phục (nón lá, mũ cối, mũ bảo hiểm, mũ tai bèo, mũ trùm, khăn, mào, vầng sáng; khăn rằn, áo bà ba, áo khoác, gile, tạp dề, thắt lưng, băng tay, đệm vai, áo rách), đồ nghề theo tư thế (búa, cuốc, rìu, sổ, nồi + bếp lửa, ly, bao, lưới, đòn gánh + thúng/xô, gậy, dây phơi, thùng đồ), vũ khí đúng loại (súng trường, súng ngắn, rựa, dao, tuýp, búa tạ, gậy, xích, vuốt). Tô bóng phải-dưới, viền tối. 14 loại × nam/nữ (`a:<loại>`, `a:<loại>_f`). Thú, máy, đồ vật, xe: thêm viền tối (`figures.outline`).
- Sprite lưu `colors` (ký tự -> '#rrggbb', không xám trung tính) và `poses`; `SpriteBook._split` hiểu tên 'a:dan_cu:hammer'; mục tiêu/hấp hối giữ màu thật (nền ô đã tô).
- `rumors.json` `life`: mỗi việc có `pose`; `rumors.pose(state, actor)`: hấp hối → down; hoảng → run; đang đánh → aim (súng còn đạn) / strike; đang đi → walk / walk_ready; không thì tư thế của việc đang làm. `render.actor_sprite(a, state)`; `Actor.moved`, `GameState.player_moved`.
- tilegen: người dựng lại bằng `figures.person_sprite(..., rng)` (vóc dáng, màu da/tóc/áo, mũ, đồ ngẫu nhiên): mỗi bộ khác hẳn.
- Thư mục mod: `goc.json` (dấu vết điểm ảnh của ảnh gốc đã xuất) để `sync_bundled` cập nhật ảnh người chơi chưa sửa khi bộ gốc đổi, giữ ảnh đã sửa; thư mục chưa có bản kê thì sao lưu (`sprites_24x24_cu`) rồi xuất lại.

### 2026-11-26 (phiên 8, tiếp 7): tile 24×24

**Chưa commit.** 1059 test qua. Bản exe chưa build lại.

- Người chơi đưa vào thư mục `graphics/` bộ đồ hoạ của Dwarf Fortress (và `DF53.10+HEWN+HACK.zip`): **không dùng** (bản quyền Bay 12 / Kitfox), không vẽ theo phong cách đó. Hai thứ này đã vào .gitignore; đừng commit.
- Cỡ sprite 24×24 (`data/sprites.json` `size`; gfx, mods, tilegen đọc từ đó). Cửa sổ đồ hoạ dùng lưới chữ 12×24 (chữ gọn), mỗi ô bản đồ chiếm 2 cột (`render.map_rows` khi `state.tile_cols` = 2; cột thứ hai là ô `WIDE` (sprite "="), `GfxTerminal.present` vẽ sprite rộng và bỏ qua ô đó). Terminal vẫn 1 cột mỗi ô. `GfxTerminal.prepare(state)` / `run` đặt `state.tile_cols`, `state.cell_aspect` (= 1: vùng nhìn tròn; `fov_aspect` dùng `cell_aspect` nếu có; bản đồ tổng `map_view.Projection` nhận `aspect`). Cửa sổ mặc định 130 cột, `--scale` nhận số lẻ (smoothscale khi lẻ), mặc định tự vừa màn hình.
- `tools/make_sprites.py`: 14 loại người ghép từ thân chuẩn 24×24 (mắt, miệng) + phần (`PARTS`: nón lá, mũ bảo hiểm, mũ lưỡi trai, mũ trùm, khăn, mào tóc, tóc, vương miện; khăn rằn, gile, áo khoác, thắt lưng, tạp dề, băng tay, đệm vai, áo rách, vuốt; súng trường, súng ngắn, dao, tuýp, gậy, túi, ba lô, đòn gánh, xích). Vẽ lại gã khổng lồ, chuột, chó, cá sấu, dơi, drone, ma, 3 xe ở 24 cột. Ô đất sinh theo `W`, `H` (mật độ chấm theo diện tích). Hình hẹp hơn 24 cột tự đặt giữa (`fit`).
- `game/tilegen.py`: hàm vẽ vẫn trên lưới 16×24, kết quả đổi sang ô của game (`to_cell`: hoa văn kín ô thì lặp cho kín, hình riêng thì đặt giữa).
- Thư mục mod: `co_o.txt` ghi cỡ ô; thư mục xuất ở cỡ cũ được chuyển sang `sprites_16x24_cu` / `tileset_16x24_cu` (giữ ảnh đã sửa) rồi xuất lại (`mods.retire_old_size`).

### 2026-11-26 (phiên 8, tiếp 6): phân rã, đạn, ném, xác nhận đánh người trung lập, tin đồn

**Chưa commit.** 1058 test qua. Bản exe chưa build lại.

- Đạn (`weapons.json` trường `ammo`, vật phẩm loại `ammo`): K54 → dan_k54, STV-022/380 → dan_7_62x39, SBT → dan_7_62x54, hoa cải và súng tự chế → dan_hoa_cai, cung tự chế → mui_ten, Taser → hop_taser; bom xăng, bình gas `ammo: "self"` (ném xong mất, tự cầm món cùng loại trong túi). Mỗi phát trừ một viên (người chơi: túi đồ; NPC: `Actor.ammo` 3–10, đồng đội thêm túi riêng). Hết đạn thì `attack_option` dùng tay không. NPC chết rơi đạn còn lại. Người chơi bắt đầu với 12 viên cho súng đang cầm (`GameState.give_start_ammo`). HUD hiện số đạn. Đạn có trong loot, sạp ve chai, và công thức cố định ở bảng chế tạo (`workshop.json` `recipes`, kèm 5 dụng cụ).
- Ném (`GameState.throw_at`, lệnh `throw`): mọi thứ đang cầm; tung Bắn, tầm gần; dao/rựa giữ sát thương, súng ném sát thương 1, búa tạ −1; món rơi lại ở ô mục tiêu (vật nổ thì mất).
- Phân rã (`game/workshop.py`, `data/workshop.json`): 14 loại đồ vật trong môi trường (lệnh `salvage`, ô thành `into`) và mọi món trong túi (`salvage_bag`; công thức theo id, nhóm vũ khí, giáp, loại vật phẩm). Cần dụng cụ làm được các việc (vặn, cạy, cắt, cưa, chặt, đập): 5 dụng cụ mới (tua_vit, mo_let, kim_cat, cua_sat, xa_beng) và vũ khí (`weapon_tools`). Tung Kỹ thuật: thành công +1 món, hỏng thì mỗi món giữ 50%. Đập bể: không cần dụng cụ (vật to cần đồ để đập), nửa thời gian, ồn, giữ mỗi món 30% (+10% nếu có đồ đập). Chỗ chứa phải lục hết trước. Nguyên liệu mới: go_vun, tam_ton, giay_vun.
- Xác nhận đánh người trung lập (`ui_terminal.confirm_attack`): bảng tương tác (bắn/đánh, nhắm, ném) và đâm vào họ bằng phím di chuyển (`bump_target`) đều hiện cửa sổ, phải nhấn đúng một chữ cái ngẫu nhiên (`CONFIRM_KEYS`, không bao giờ là Enter).
- Tin đồn (`game/rumors.py`, `data/rumors.json`): NPC là người có tên riêng theo giới tính ("Lữ khách Hằng") và việc đang làm theo loại/ngày đêm (`activity`, hiện khi trỏ con trỏ). Việc của người chơi (`deed`: kill_neutral, kill_famous, execute, attack_neutral, spare, kill_hostile, camp_defense, quest, theft, vandal) mà có người thấy (`witnesses`: trong tầm nhìn, không bị che) thì thành `Rumor` (lưu trong `GameState.rumors`). Người trong vùng biết với tỉ lệ 55% (+30% dân trong xóm); mỗi ngày lan sang vùng kề 35%; quá 40 ngày thì quên. Thiện cảm (speech.goodwill) cộng/trừ theo tin đã nghe (tối đa ±60). Nói chuyện: NPC kể lại tin (người chơi "nghe" được, xem ở menu bản thân). Sự kiện (`maybe_event` trong encounter_turn, nghỉ giữa 250 lượt): báo thù, săn tiền thưởng (cần tổng "độ nóng" ≥ 5), cảm ơn và nghe danh (mang quà tới, dùng cơ chế đi tới của call.py), tố cáo.
- Bảng bên cắt bớt tên dài để vẫn thấy "·trung lập"; dân trong xóm đi loanh quanh không ra khỏi bán kính xóm (`camps._wander_inside`).

### 2026-11-26 (phiên 8, tiếp 5): âm thanh, thư mục mod, file lưu sửa được

**Chưa commit.** 1028 test qua. Bản exe chưa build lại.

- Âm thanh: `game/sfx_gen.py` tổng hợp 36 tiếng bằng code (thư viện chuẩn, không numpy, không lấy âm thanh từ nơi khác): súng, súng điện, nổ, đánh trúng/trượt, bị đánh, hạ địch, bước chân, cửa, đi vào tường, nhặt, lục, chế tạo, dùng đồ, hồi máu, trang bị, lên cấp, nhiệm vụ, mua bán, chuông báo động, gọi lớn, nói chuyện, đài, thú, drone, ma, xe, sạc, làm lễ, nghỉ, bị hạ gục, chết, 4 tiếng giao diện.
  `game/audio.py` phát bằng pygame mixer (cả terminal lẫn cửa sổ đồ hoạ). Logic game không phát tiếng: đòn đánh lấy từ `state.events` (`AttackEvent.kind`), tiếng xa lấy từ `state.fresh_noises`, còn lại từ `state.sound(...)` (`GameState._command_sound` theo lệnh; lên cấp, nhiệm vụ, báo động, mua bán, gọi lớn, ma). `ui_terminal.run.show` gọi `audio.handle` mỗi lần vẽ; con trỏ và bảng chọn có tiếng giao diện. Esc → `a` bật/tắt (ghi vào sounds.json). Test chạy im lặng (`FO4ASCII_NOSOUND`).
- Thư mục mod (`game/mods.py`) cạnh exe, tạo lần đầu chạy (`play._main` gọi `mods.ensure`, chỉ ghi file còn thiếu): `sprites/` (a_*, o_*, v_*.png), `tileset/` (<ô>.png), `sounds/` (*.wav, sounds.json, README.txt). PNG 16×24 mỗi khung, xếp ngang; trong suốt = không vẽ, trắng/xám = màu chính, đúng màu chi tiết = '+', màu khác = vẽ đúng màu (`colors` trong sprite, Painter.rgb hiểu '#rrggbb'). `SpriteBook` đọc thư mục mod và `maybe_reload` mỗi 2 giây; Audio cũng vậy. Thay `tileset/active` cũ.
- Công cụ tilegen chuyển sang thư mục `tilegen/` (generated/, current/); `apply` ghi bộ vào `sprites/` + `tileset/`, `reset` ghi lại bộ gốc. Gỡ `tileset/current` khỏi git; `sprites/`, `tileset/`, `sounds/`, `tilegen/` vào .gitignore.
- File lưu phiên bản 5 (`save.py`, `game/save_stats.py`): toàn chữ; mục NHÂN VẬT (JSON dễ đọc, có hướng dẫn và `_danh_sách` id → tên) rồi DỮ LIỆU VÁN (pickle nén, base64). Tải: áp số đã sửa (`apply_stats`), số sai bỏ qua và báo; JSON hỏng thì giữ số cũ; chịu được BOM và CRLF của Notepad. Màn chơi tiếp hiện tên/cấp đã sửa. File phiên bản 4 vẫn tải được.
- `--selftest` kiểm tra thêm thư mục mod và âm thanh.

### 2026-11-26 (phiên 8, tiếp 4): gọi lớn, vẫy tay

**Chưa commit.** 1008 test qua. Bản exe chưa build lại.

- `game/call.py`, `rules.json` mục `call`, tiếng động mới `noise.kinds.shout` (bán kính 14). Con trỏ trên người/thú ở xa hơn 2 ô: "Gọi lớn" (l) và "Vẫy tay ra hiệu" (v). Cả hai tốn 1 lượt.
- Gọi lớn: ai trong 14 ô cũng nghe; là tiếng động nên kẻ thù trong 14 × `enemy_hearing` ô lần tới chỗ bạn (`alert_enemies`). Người bị gọi giật giọng thì kém muốn lại hơn (−10%), người ghét bạn thì chửi lại.
- Vẫy tay: im lặng; tỉ lệ để ý 80% − 5% mỗi ô, đêm × 0,5, thấp nhất 10% (bảng tương tác ghi tỉ lệ).
- Nghe/thấy rồi vẫn có thể từ chối (`come_chance`): 45% + 0,5% mỗi điểm thiện cảm (phe, tính khí, giới tính) + 6% mỗi bậc Thuyết phục + 25% nếu đã quen, −10% ban đêm, trong khoảng 5–95%. Người buôn không bỏ sạp, lính an ninh không bỏ chỗ gác, xóm đang báo động hay thấy kẻ thù gần đó thì không dám lại. Kẻ thù nghe/thấy thì biết chỗ bạn và lao tới; thú, máy chỉ bị đánh động.
- Chịu lại thì đi tới cạnh bạn trong 30 lượt (`Actor.called`); có nguy hiểm hoặc thành thù địch thì thôi.

### 2026-11-26 (phiên 8, tiếp 3): tương tác bằng con trỏ, bỏ phím tắt

**Chưa commit.** 991 test qua. Bản exe chưa build lại.

- Màn chơi chỉ còn: mũi tên / cụm phím số (đi, đâm vào địch là đánh), Space hoặc `.` (chờ), `x` (con trỏ), Esc hoặc `q` (menu: lưu và thoát, bỏ ván, trợ giúp `?`). Các phím tắt cũ (f, g, i, m, r, T, e, o, c, z, @, W, J, H, O, S, v, Tab, 1–4, p, A, D) không còn ở màn chơi.
- Con trỏ (`ui_terminal.look_mode`): mũi tên dời, Tab nhảy tới kẻ địch kế tiếp, Enter mở bảng tương tác (`interact_menu`), x/Esc tắt. Con trỏ bắt đầu ở mục tiêu đang nhắm (nếu có), không thì ở chính bạn.
- Bảng tương tác (`game/interact.py`, `actions_at`; vẽ bằng `render.menu_popup`): ↑↓ + Enter hoặc phím tắt ghi cạnh từng dòng; dòng không làm được thì mờ và ghi lý do. Phím trùng trong một bảng tự đổi sang chữ còn trống.
  - Trên chính bạn (bảng BẠN): nhặt/lục dưới chân, xuống xe/sạc, chờ, nghỉ, túi đồ, nhân vật, chế tạo, vết thương, xem kỹ, bản đồ, đài, lịch sử, hồ sơ, đồng đội, khu định cư, tự push, tự chọn mục tiêu, trợ giúp, lưu/thoát.
  - Trên người/thú: bắn/đánh, nhắm bộ phận rồi đánh (bảng con chọn bộ phận), đặt làm mục tiêu, nói chuyện / thuyết phục / mua bán, cứu / kết liễu người hấp hối (phải đứng cạnh). Sau khi đánh, con trỏ vẫn mở và theo mục tiêu để đánh tiếp.
  - Trên đồ rơi, xác, chỗ chứa: nhặt, lục; ở xa thì "Đi tới rồi..." (`walk_to`: tự đi, dừng khi thấy kẻ địch mới hoặc bị đánh). Trên xe, trạm sạc, manh mối, nơi bị ám, khu định cư: lên xe, xem xét, làm lễ... Ô trống đã biết: "Đi tới đây".
- Mọi câu nhắc phím cũ trong nhật ký, bảng bên, trợ giúp, mô tả vật phẩm đổi sang cách dùng con trỏ.

### 2026-11-26 (phiên 8, tiếp 2): khu dân cư, người buôn, báo động

**Chưa commit.** 969 test qua. Bản exe chưa build lại.

- `game/camps.py`, `data/camps.json` (schema `camps.schema.json`). Ba loại người mới trong enemies.json (tag `camp`): `nguoi_buon` (m), `dan_cu` (n), `linh_an_ninh` (g), có sprite riêng (tools/make_sprites.py, tilegen).
- Sinh vùng: `plan_camp` (RNG riêng `seed:vùng:camp`, đặt sau cùng nên không đổi phần còn lại của vùng). Tỉ lệ có xóm theo độ nguy hiểm (`chance_by_danger`: 95% … 20%). Xóm = ô đi được trong bán kính 5–7 quanh tâm, cách ô xuất phát ≥ 6, xa các nhóm kẻ địch ban đầu. 1–3 người buôn (sạp tạp hoá, thuốc, ve chai, sách cũ), 1–3 lính an ninh, 2–5 dân (15% gan dạ). Tên theo giới tính: "Cô Lan bán thuốc", "Chú Hùng", "Lính an ninh Tuấn". Cả xóm chung một nhóm, thuộc phe của vùng. `GameState.camps` (theo id vùng; ván cũ tạo rỗng qua `camps_map`).
- Hành vi (`member_turn`, thay cho lượt kẻ địch thường): yên thì người buôn và lính đứng đúng chỗ (`post`), dân đi loanh quanh trong xóm. Kẻ thù chung (thù địch mà không thuộc phe nào: thú, quái, máy, người hoá dại, cướp vô chủ; hoặc người chơi/đồng đội khi xóm đã giận) vào trong bán kính + 3 ô thì cả xóm báo động (`camp_turn`, có câu la). Người buôn bỏ sạp chạy, dân chạy (bước ra xa kẻ thù gần nhất; bị dồn vào góc thì liều đánh lại), chỉ lính an ninh và người gan dạ xông ra đánh. Yên được 12 lượt (`calm_turns`) thì về chỗ cũ. Kẻ thù chung cũng đánh dân trong xóm (`prey_for`). Dân trong xóm không tính vào giới hạn kẻ địch của gặp gỡ ngẫu nhiên.
- Người chơi đánh người trong xóm: cả xóm giận (`Camp.angry`), mọi người trong xóm thành thù địch, người buôn không bán nữa; thuyết phục (T) thành công thì dàn hoà cả xóm.
- Mua bán (T với người buôn → màn MUA BÁN): chữ cái mua/bán một món, Tab đổi mua ↔ bán. Giá theo loại vật phẩm (`kind_prices`, `item_prices`), bán lại được 50%. Giảm giá 5% mỗi bậc Thuyết phục, cộng theo thiện cảm (kể cả thiện cảm theo giới tính), tối đa 30%. Người buôn có tiền vốn (20–60 phế liệu), bày hàng mới mỗi ngày. Không mua bán được khi xóm đang báo động hay người buôn vừa chạy.
- Bảng bên hiện tên xóm và tình trạng (yên / báo động! / thù bạn) khi đứng trong xóm; con trỏ xem (x) ghi vai trò từng người.

### 2026-11-26 (phiên 8, tiếp): giới tính sinh học Nam / Nữ

**Chưa commit.** 947 test qua. Bản exe chưa build lại.

- `game/sex.py`, `data/sex.json` (schema `sex.schema.json`). `Character.sex` = "male" / "female" ("" với thú, máy, người hoá dại; ván lưu cũ cũng là "" và vẫn tải được).
- Tạo nhân vật: chọn xuất thân có sẵn thì hiện màn GIỚI TÍNH (a Nam, b Nữ, mũi tên, Enter; Esc quay lại chọn xuất thân). Nhân vật ngẫu nhiên có giới tính ngẫu nhiên, phím g đổi Nam/Nữ (tên đặt lại cho hợp giới). Tên tự sinh theo giới: đệm và tên nam/nữ ở `sex.json` (bỏ `middle_names`, `extra_given` khỏi origins.json). Người dân định cư cũng có giới tính và tên hợp giới.
- NPC là người có giới tính riêng (40% nữ, `npc_female_chance`), gán lần đầu cần tới, cố định theo seed + vùng + chỗ sinh ra.
- Xưng hô: lịch sự gọi nam "cậu", nữ "cô"; câu của kẻ thù có `{ke}` = "thằng kia" / "con kia".
- Phản ứng theo loại NPC (`reactions`, khớp giới người chơi và có thể cả giới NPC, cộng dồn): `goodwill` (thiện cảm, quyết định xưng hô), `persuade` (xúc xắc khi thuyết phục thôi đánh), `underestimate` (khinh địch: đòn đầu của người chơi thêm xúc xắc; hết khi đã đụng độ hoặc bị nói chuyện), `lines` (câu nói khi mới thấy bạn, hoặc khi bạn bắt chuyện / tới gần nếu họ trung lập).
  - Kẻ nhặt rác: coi thường nữ (+1 xúc xắc đòn đầu), thủ thế với nam (thuyết phục −1). Thủ lĩnh băng cướp: coi thường nữ (+2, nhưng không thèm nghe: −1), thách nam đấu tay đôi. Quái xế: chọc ghẹo nữ (+1), gây sự với nam (−1).
  - Lữ khách: nữ gặp lữ khách nữ +20 thiện cảm, lữ khách nam +5; nam gặp lữ khách nữ −15. Thương lái: nữ +10. Thợ săn: nam +5, nữ được nể (thuyết phục +1).
  - Không phản ứng: người nổi tiếng (đối xử như nhau), thú, máy, người hoá dại, gã khổng lồ đột biến.
- Giới tính hiện ở bảng nhân vật, màn chơi tiếp, bia mộ.
- Chưa làm: sprite riêng cho nhân vật nữ; đồng đội chưa có phản ứng riêng theo giới (chỉ đổi cách gọi).

### 2026-11-26 (phiên 8): 52 nghề cho nhân vật ngẫu nhiên

**Chưa commit.** Bản exe chưa build lại.

- `data/origins.json` mục `occupations`: từ 12 lên 52 nghề có thật ở Việt Nam (giữ 12 nghề cũ, thêm 40: nông dân Củ Chi, thợ may, y tá, dược sĩ, thợ sửa xe máy, tài xế xe tải, lái đò, bán bánh mì dạo, tiểu thương Bến Thành, dân quân, lính cứu hoả, bác sĩ trạm y tế xã, kỹ sư xây dựng, thợ hàn, shipper, nhân viên ngân hàng, kế toán, phóng viên, VĐV điền kinh, cầu thủ phong trào, bốc vác Bình Điền, thợ mộc, thợ kim hoàn, thợ lặn Vũng Tàu, nuôi cá bè, cắt tóc vỉa hè, nhân viên cây xăng, thợ khoá, thợ điện lạnh, sửa điện thoại, hướng dẫn viên, ca sĩ phòng trà, diễn viên cải lương, thầy cúng, kiểm lâm Cần Giờ, cứu hộ bãi biển, nấu rượu đế, thợ lò gạch Mang Thít, sinh viên y khoa, công nhân vệ sinh). Đồ khởi đầu chỉ dùng vũ khí thô sơ (không cho súng), giáp nhẹ.
- Test: pool đúng 52 nghề, tên và mô tả không trùng; 2000 lần sinh thì ra đủ cả 52 nghề.
- Màn xem trước nhân vật ngẫu nhiên: mô tả, kỹ năng, đồ mang theo tự xuống dòng (trước đây bị cắt ở cửa sổ 80 cột).

### 2026-11-25 (phiên 7, tiếp 4): bản exe mặc định mở cửa sổ đồ hoạ (v0.3.1)

**Đã commit, push và phát hành v0.3.1.**

- Người chơi báo: chạy exe không thấy sprite/tileset. Nguyên nhân: nhấp đúp exe chạy chế độ terminal (chỉ có ký tự); sprite chỉ có trong cửa sổ đồ hoạ (`--gfx`). Sửa: bản exe (frozen) mặc định mở cửa sổ đồ hoạ; `--terminal` (hoặc `ChoiTerminal.bat`) để chơi bằng ký tự. Chạy từ mã nguồn vẫn mặc định terminal. Không mở được cửa sổ đồ hoạ thì tự chuyển sang terminal.
- `--selftest` đếm số ô bản đồ thật sự vẽ bằng sprite; thêm `--shot <file.png>` để lưu ảnh chụp. Đã chụp từ chính bản exe: 264 ô vẽ bằng sprite.

### 2026-11-25 (phiên 7, tiếp 3): chỉ lưu khi thoát, vết thương theo bộ phận

**Đã commit, push và phát hành v0.3.0** (gồm cả tiếp 2; tag `v0.3.0`, GitHub Release kèm `WastelandASCII.exe` và `ChoiDoHoa.bat`). 914 test qua.

- Lưu: bỏ tự lưu (khi sang vùng, mỗi 100 lượt). File chỉ ghi lúc thoát (q rồi s, Ctrl+C, đóng cửa sổ đồ hoạ), nên lần sau chơi tiếp đúng chỗ đã thoát; game văng thì quay về lần thoát trước. Bị hạ gục (không Hardcore) chỉ còn gượng dậy hoặc chấp nhận cái chết, không tải lại.
- Vết thương theo bộ phận (`game/wounds.py`, `data/wounds.json`, schema `wounds.schema.json`): 6 chỗ trúng (đầu, thân, tay trái/phải, chân trái/phải), 80 loại vết thương (20 cho mỗi nhóm đầu/thân/tay/chân), 5 mức nặng; 7 loại đòn (`wound_type` trong weapons.json: chém, đập, đâm, đạn, bỏng, nổ, cắn). Có vết thương hay không và nặng tới đâu tùy sát thương thực nhận, loại đòn, máu về 0; nhắm thân thì có thể trượt sang đầu/tay/chân (`stray_hits`).
- Giáp bao bọc (`covers` trong armor.json): áo mưa và áo giáp xe máy bọc thân + tay, áo chống đạn bọc thân, khung xương trợ lực bọc thân + tay + chân, giáp trợ lực bọc cả đầu. Bộ phận có giáp nhẹ đi một mức, tối đa mức 4, không bao giờ đứt lìa. Giáp tự nhiên từ đột biến bọc mọi chỗ.
- Ảnh hưởng: trừ vào kỹ năng/chỉ số liên quan (qua `Character._injury_penalty`), chân bị thương thì có lượt lê không đi được (người chơi) / chậm đi (NPC), đứt tay phải thì vũ khí rơi xuống đất, chi đã đứt không bị trúng nữa. Vỡ sọ, đầu lìa, xuyên tim, chém đứt ngang thân: chết ngay (`killed_outright`), không hấp hối, không gượng dậy được. Vết chưa chữa chảy máu (`bleed_turn`), NPC mất máu thì hấp hối; đang chảy máu thì không tự hồi máu.
- Chữa (phím W, `treat_wound`): mỗi vết cần vật phẩm theo mức nặng (băng Urgo, bông băng, cồn, cao Sao Vàng, khăn rằn làm garo, thân tre làm nẹp, keo 502, rượu đế...), tốn 3–90 lượt, tung Chữa trị cộng độ khó; thất bại thì phí một món và một phần thời gian. Chữa xong thì lành sau 1–30 ngày. Vết nhẹ nhất tự lành. Đồng đội tự băng bó qua ngày. Gượng dậy thì máu tự đông nhưng vết thương vẫn phải chữa.
- Di chứng vĩnh viễn (`perm`, `Character.scars`): hơn 40 loại vết thương có thể để lại sẹo/tật khi lành (chột mắt, mất răng, đi khập khiễng, bàn tay run...); đứt lìa tay chân thì chắc chắn thành tật.
- Mô phỏng tới khi nạn nhân gục: ai gục cũng mang vết thương, 1–14% chết ngay tùy kẻ đánh; dao rựa nhắm đầu 37% chết ngay, nhắm tay/chân 2–6% đứt lìa. Chỉnh trong `data/wounds.json` mục `rules`.
- Ván lưu cũ vẫn tải được (`Character.__setstate__` điền `wounds`, `scars`).

### 2026-11-25 (phiên 7, tiếp 2): Hardcore, gượng dậy, NPC hấp hối, thêm người nổi tiếng

**Phát hành trong v0.3.0.** 896 test qua lúc đó.

- Chọn xong vùng bắt đầu (kể cả `r` ngẫu nhiên) thì hiện popup "CHẾ ĐỘ CHƠI": `y` Hardcore (chết là xóa file lưu, như trước), `n` không Hardcore, `Esc` chọn lại vùng. Lưu ở `GameState.hardcore` (mặc định mức lớp là True để ván lưu cũ vẫn như cũ); màn chơi tiếp ghi "Hardcore / không Hardcore".
- Không Hardcore, máu về 0 thì hiện popup "BỊ HẠ GỤC" (`ui_terminal.downed_menu`): `l` tải lại lần lưu gần nhất, `s` gượng dậy, `c` chấp nhận cái chết (ghi bia mộ, xóa file lưu). Gượng dậy (`game/downed.py`, `rules.json` mục `revive`): bất tỉnh 2–12 giờ (thời gian, thời tiết, trạng thái trôi qua), máu và Resolve về một nửa, kẻ địch quanh đó quên bạn và kẻ ở gần bỏ về chỗ cũ; rồi 50% bị lục mất một món ngẫu nhiên (đồ trong túi, một vật phẩm hoặc nửa số phế liệu), 50% bị "Suy nhược" (STR/AGI/WITS −1) trong 150–400 lượt.
- NPC hấp hối: mọi người (không phải thú, máy, người hoá dại), kể cả người nổi tiếng, đồng đội và người được hộ tống, khi gục thì hấp hối; không cứu kịp thì chết. Cứu đồng đội/người hộ tống thì họ đứng dậy đi tiếp; nhiệm vụ hộ tống chỉ thất bại khi người đó chết hẳn. Người nổi tiếng giờ đánh được; chết thì ghi vào biên niên sử (`famous.on_death`) và không xuất hiện lại; được cứu thì không xin đi theo.
- Người quan trọng cứng cáp hơn (`GameState.make_important`, `rules.json` mục `important`): thủ lĩnh (tag `leader`), người trong nhiệm vụ (lính canh, mục tiêu), người hộ tống: STR+2 AGI+1, giáp xe máy; người nổi tiếng: STR+3 AGI+2, giáp chống đạn.
- Thêm 11 người nổi tiếng từ 2 Ngày 1 Đêm và Running Man (trường `group`): Trường Giang, Kiều Minh Tuấn, Ngô Kiến Huy, Lê Dương Bảo Lâm, Cris Phan, HIEUTHUHAI, Ninh Dương Lan Ngọc, Jun Phạm, Liên Bỉnh Phát, Karik, BB Trần. Tổng 24 người. Năm sinh lấy theo hiểu biết sẵn có, chỉ một phần được xác nhận qua tìm kiếm (Liên Bỉnh Phát 1992; BB Trần 1990 là suy ra); bỏ qua những người chưa chắc năm sinh (Dương Lâm, Trương Thế Vinh, Quang Tuấn, Anh Tú Atus, Quang Trung, Quân A.P).

### 2026-11-25 (phiên 7, tiếp): sprite nhân vật và tileset (đồ hoạ bước 2–3)

**Đã commit, push và phát hành v0.2.0** (tag `v0.2.0`, GitHub Release kèm `WastelandASCII.exe` và `ChoiDoHoa.bat`). Số phiên bản ở `game/__init__.py` (`__version__`) và `pyproject.toml`; `--selftest` và crash log in ra số phiên bản, selftest kiểm tra cả đồ hoạ. 884 test qua. Cần thêm thư viện `pygame-ce` (đã cài vào .venv; `pyproject.toml` có nhóm `gfx`).

- Chế độ cửa sổ đồ hoạ `python -m game.play --gfx` (`--scale 2` để phóng to): `game/gfx.py`. `GfxTerminal` bắt chước phần blessed.Terminal mà ui_terminal dùng (inkey, kbhit, width/height...), nên mọi menu và vòng lặp game chạy y nguyên; `ui_terminal.draw` thấy cờ `is_gfx` thì giao khung hình cho cửa sổ vẽ. Đóng cửa sổ = Ctrl+C: game tự lưu.
- Sprite (`data/sprites.json`, sinh từ `tools/make_sprites.py`): 53 sprite, 77 khung, mỗi ô 16×24, tô hai màu trên nền tối kiểu Caves of Qud (hình vẽ riêng, không lấy tile của Qud): `#` = màu chính lấy từ màu ô trong game (nên vẫn tối đi về đêm, mờ khi chỉ còn nhớ, đổi màu khi là mục tiêu), `+` = màu chi tiết của sprite. Đủ cho người chơi (nón lá), người hộ tống, đồng đội, người nổi tiếng, 13 loại kẻ địch, ma, xác, 4 loại đống đồ, chỗ chứa, manh mối, 3 xe, và 25 loại ô đất (có biến thể theo vị trí; nước kênh, nước độc, đất nhiễm xạ có khung chuyển động).
- `render.Cell` có thêm `sprite`, `under`, `under_fg` (terminal bỏ qua). `map_rows` gắn tên sprite cho ô đất (`t:<id>:<số biến thể>`), người và thú (`a:<kind>`), đồ vật (`o:...`), xe (`v:<kind>`); mưa, khí, tiếng động, đạn bay vẽ ký tự đè lên sprite ô đất (`render.over`).
- Ký tự khung viền (═║╔...) và khối (█▓▒░) tự vẽ cho kín ô, không hở khe như phông chữ. Chữ dùng phông Consolas.
- Xem trước mọi sprite: `python -m game.gfx sheet sprites.png`.

### 2026-11-25 (phiên 7): xưng hô của NPC, người nổi tiếng, màn sinh thế giới

**Chưa commit.** 873 test qua. Bản exe trong `release/` chưa build lại.

- Xưng hô (`game/speech.py`, `rules.json` mục `speech`): đồng đội và người quen (đã nói chuyện tử tế, được cứu, người được hộ tống) gọi người chơi là "cậu", xưng "tôi". Người lạ: thù địch thì "mày"/"tao"; trung lập thì thiện cảm = cảm tình của phe + tính khí riêng (±`temper`, cố định theo tên), từ `polite_min` trở lên thì "cậu"/"tôi", thấp hơn thì "mày"/"tao". Câu thoại dùng chỗ trống `{toi} {Toi} {cau} {Cau}` (`companions.json` bỏ hết "anh/chị"). Nói chuyện tử tế một lần thì thành người quen (`Actor.acquainted`). Lời dẫn truyện vẫn gọi người chơi là "bạn".
- Người nổi tiếng (`data/famous.json`, `game/famous.py`): 13 người có thật (ca sĩ, nhà văn, nhà toán học, vận động viên...), mỗi người có năm sinh, vùng, việc tốt, câu thoại, một món quà. Tuổi thọ sinh theo seed (`death_age`), có người rời Sài Gòn (`leave_chance`); cùng seed thì cùng số phận dù chọn bao nhiêu năm. Việc tốt, qua đời, rời đi được ghi vào biên niên sử. Người còn sống đứng ở vùng của mình, luôn trung lập, không thể bị tấn công (đâm vào hay bắn đều bị từ chối), nhấn T để nói chuyện: lần đầu giới thiệu và tặng quà (kinh nghiệm, hồi tinh thần, phế liệu, vật phẩm). Người nổi tiếng được cộng `famous_bonus` thiện cảm. 20 năm: còn gặp khoảng 10 người; 120 năm trở lên: chỉ còn trong biên niên sử.
- Màn sinh thế giới (`game/genesis.py`, `ui_terminal.genesis_screen`, `history.HistoryBuilder`): chọn số năm xong thì chuyển sang bản đồ Nam Bộ + bản đồ TP.HCM, lịch sử sinh từng năm (khoảng 7 giây, tối đa 0,25 giây một năm): năm chạy, địa bàn tô màu theo phe (▲ là vùng gốc), danh sách phe, biên niên sử cuộn, thanh tiến độ. Phím bất kỳ để bỏ qua. Xong thì chọn vùng bắt đầu bằng chữ cái (xem phe kiểm soát, người nổi tiếng còn sống ở đó), r để chọn ngẫu nhiên, Enter để bắt đầu. Manh mối đầu tiên của cốt truyện nằm gần vùng đã chọn (`World(start_region=...)`, `generate_history(..., start)`).
- Lưu cũ vẫn tải được (trường mới có giá trị mặc định), không tăng VERSION.

### 2026-11-25 (phiên 6, tiếp 4): sửa lỗi văng của bản exe, nhân vật ngẫu nhiên mới, crash log

**Chưa commit.** 860 test qua. Bản exe trong `release/` đã build lại (chưa đưa lên git).

- Lỗi: bản exe văng ở màn xuất thân khi nhấn r. Tái hiện bằng ConPTY (pywinpty): trong exe, blessed đọc phím bằng `os.read` bị Windows từ chối (PermissionError, Errno 13), phím vừa gõ bị mất, lần sau thì văng. Sửa: `ui_terminal.Terminal` (lớp con của blessed) đọc phím trên Windows bằng `msvcrt.getwch()`; ở chế độ VT nó trả về đúng chuỗi phím (mũi tên là ESC [ A), blessed vẫn ghép thành tên phím. Đã chạy lại đúng chuỗi phím trong exe: chọn năm, nhân vật ngẫu nhiên, tên, vào game, đi, lưu, thoát đều được; phím mũi tên chạy.
- Nhân vật ngẫu nhiên (`game/origins.py`, `data/origins.json`): phím r mở màn xem trước một người với nghề cũ khác 6 xuất thân có sẵn (tài xế xe ôm, ngư dân Cần Giờ, thầy giáo làng, thợ hồ, bảo vệ khu phố, đầu bếp quán cơm tấm, sinh viên IT, võ sư Vovinam, nhà sư chùa làng, công nhân khu công nghiệp, người bán vé số, thợ điện), chỉ số và kỹ năng nghiêng theo nghề (bảo đảm không trùng mẫu có sẵn), đồ theo nghề, tên Việt tự sinh (họ + đệm + tên). r tạo người khác, Enter chọn; màn đặt tên lấy tên tự sinh làm mặc định.
- Crash log (`game/crashlog.py`): lỗi không lường trước thì không tắt im lặng nữa, mà ghi `crashlogs/crash-<ngày-giờ>.txt` cạnh exe (traceback, phiên bản, tham số, seed, vùng, lượt, nhân vật, 15 dòng nhật ký cuối), báo đường dẫn trên màn hình và giữ cửa sổ.

### 2026-11-25 (phiên 6, tiếp 3): kỹ năng phụ có tác dụng, đồng đội có tính cách

**Chưa commit.** 826 test qua. File lưu lên phiên bản 4.

- Kỹ năng phụ (số liệu ở `rules.json` mục `skill_effects`): Lén lút (kẻ địch chưa phát hiện nhìn kém đi 1 ô mỗi bậc; đánh kẻ chưa phát hiện mình được +2 xúc xắc, cộng thêm bậc/2), Di chuyển (cứ 2 bậc kẻ địch bớt 1 xúc xắc khi đánh bạn; đi bộ đường dài nhanh hơn 5% mỗi bậc), Chịu đựng (giảm 10% xác suất nhiễm xạ mỗi bậc, có khi chịu được khí độc), Dùng sức (cạy công-te-nơ, xác ô tô nhanh hơn), Thuyết phục (phím T: nói chuyện khiến kẻ thù thôi đánh, hỏi chuyện người trung lập để được chỉ chỗ có đồ, manh mối, tin vùng bên; thêm phần thưởng nhiệm vụ; người được cứu dễ đi theo hơn), Chỉ huy (đồng đội thêm xúc xắc, vững dạ hơn), Sinh tồn (đi nhanh ít gặp chuyện hơn, nhặt được nhiều hơn trên đường, nghỉ ngơi thì kiếm được lá thuốc, gạo, muối).
- Đồng đội có tính cách (`game/companions.py`, `data/companions.json`): 8 nét (gan dạ, nhút nhát, tốt bụng, tham lam, liều lĩnh, cẩn trọng, mê tín, thực dụng), mỗi người hai nét không mâu thuẫn. Thiện cảm đổi theo việc người chơi làm (cứu/giết người hấp hối, đánh người trung lập, lục xác, làm lễ, nghỉ ngơi, chế đồ, tặng đồ, mưa, phóng xạ...); xuống −60 thì bỏ đi, lên 60 thì trung thành (+1 xúc xắc, không cãi lệnh). Can đảm đổi theo trận đánh, nơi bị ám, rồi dần về mức gốc; sợ hơn can đảm (địch mạnh, mất máu, đứng một mình, đêm tối với người sợ tối) thì bỏ chạy, yên thì quay lại; người gan dạ máu me vẫn xông lên.
  - Lệnh (phím O): đi theo, đứng chờ, đánh mục tiêu của bạn, phòng thủ quanh bạn, tự do chiến đấu, đi lục chỗ chứa gần nhất (tự đi tới, lục dần, lấy hết). Đang sợ thì không nhận lệnh đánh; thiện cảm thấp có khi cãi. Đưa đồ (+) và lấy đồ (−) với đồng đội.
  - Có cấp, XP riêng (tự hạ địch, và 50% XP của người chơi); lên cấp tự nâng chỉ số, kỹ năng theo tính cách và vũ khí đang dùng. Có túi đồ riêng; lúc yên ổn thì tự dùng thuốc, nhặt đồ trên đất quanh đó (người tham nhặt hết), tự chế đồ từ nguyên liệu của mình nếu biết Kỹ thuật hoặc tính thực dụng, tự chọn vũ khí/giáp hợp với mình nhất. Chết thì đồ rơi ra tại chỗ.

### 2026-11-25 (phiên 6, tiếp 2): bản đồ Nam Bộ, đi nhanh, điều tra, người hấp hối

**Chưa commit.** 796 test qua. File lưu lên phiên bản 3.

- Bản đồ tổng (phím m, `game/map_view.py`, `data/geo.json`): vẽ Nam Bộ từ toạ độ thật gần đúng (bờ biển, Phú Quốc, Côn Đảo, biên giới Campuchia, sông Tiền, Hậu, Sài Gòn, Đồng Nai, Vàm Cỏ, 20 thành phố), giữ tỉ lệ thật (ô cao gấp đôi bề ngang). Bên phải phóng to TP.HCM và vùng ven, 13 vùng chơi được là chữ a–m đặt đúng toạ độ. X đỏ chớp (0,5 giây) là chỗ người chơi. Cửa sổ hẹp hơn 96 cột thì chỉ hiện bản phóng to.
- Đi nhanh (`game/fast_travel.py`, `data/travel.json`): chọn vùng rồi Enter. Tìm đường qua các vùng kề nhau, ước thời gian theo địa hình (đi xe nhanh gấp `tiles` lần, tốn nhiên liệu). Thời gian trôi từng chặng (đồng hồ, thời tiết, hiệu ứng, hồi máu, phóng xạ của vùng đi qua, năng lượng giáp). Mỗi chặng có thể nhặt được đồ lặt vặt (bảng `road_find`) hoặc gặp sự kiện (người, thú, xác xe, trại bỏ hoang; tăng theo nguy hiểm và ban đêm): cửa sổ báo mập mờ rồi đưa người chơi vào bản đồ vùng đó, sự kiện dựng ngay quanh mình. Không gặp gì thì có báo cáo: mất bao lâu so với dự kiến và vì sao, được gì, mất gì.
- Người trung lập và hấp hối: thêm Lữ khách, Thương lái đồng nát, Thợ săn (luôn trung lập); nhóm người gặp ngẫu nhiên có 30% trung lập (`neutral_chance`). Đánh một người trung lập thì cả nhóm nổi giận. Người (trừ người hoá dại, máy, thú) bị đánh gục thì hấp hối `dying_turns` lượt (chữ trên nền đỏ chớp); đứng cạnh nhấn e: cứu (dùng thuốc hồi máu, không có thì tung Chữa trị) hoặc kết liễu (mới thành xác để lục). Người được cứu biết ơn, phe của họ +15 cảm tình, 40% muốn đi theo làm đồng đội (người chơi đồng ý hay không).
- Điều tra (khuôn `investigate`, `game/cases.py`, `data/cases.json`): nhận qua đài. Án đời thường (trộm máy lọc nước, đầu độc giếng, mất tích, cháy chợ, trộm pin, án mạng bến đò): 4 người bị nghi, 3 manh mối ◊ quanh hiện trường, mỗi manh mối lộ một đặc điểm của thủ phạm, chỉ thủ phạm khớp cả ba. Xem manh mối: đứng cạnh nhấn e, tung Do thám +2. Hồ sơ (phím J) để chỉ ra thủ phạm (sai là thất bại). Vụ tâm linh (tiếng gọi dưới kênh, trường bỏ hoang, người chết đi lại, bóng áo trắng, miếu hoang): 3 dấu hiệu, mỗi dấu hiệu chung cho hai loại vong (ma da, vong nhi, quỷ nhập tràng, oan hồn); đối chiếu sổ tay bà đồng trong hồ sơ, chế đúng đồ trừ tà (nhang siêu độ, hoa đăng, gạo muối, bùa trấn yểm, từ nhang, giấy vàng mã, muối hột, gạo ST25, đèn cầy có trong tủ thờ), tới nơi bị ám lúc đêm, nhấn e. Sai đồ: mất đồ và Resolve. Đêm ở gần nơi bị ám: câu rợn người, thoáng thấy bóng ψ, có khi mất Resolve.

### 2026-11-25 (phiên 6, tiếp): chỗ chứa đồ lục dần, đồ vật có thật ở Việt Nam

**Chưa commit.** 703 test qua.

- Chỗ chứa đồ (`game/containers.py`, `data/containers.json`): tủ (ô mới `cabinet` ◘, đặt sát tường trong nhà), xác ô tô, cốp xác xe máy, công-te-nơ, thùng phuy, ngách ẩn trên tường, hốc cây. Mỗi loại một bảng loot riêng (`box_*` trong `loot_tables.json`). Đặt sau cùng khi sinh vùng, bằng RNG riêng, chỉ ở chỗ người chơi đứng sát được. Đồ bên trong sinh lúc lục lần đầu từ RNG theo seed + vùng + toạ độ.
  - Chưa lục thì hiện `?` (tiếng bước chân đổi sang `♪`). Lục rồi mà còn đồ: nền nâu. Ngách ẩn/hốc cây trông như tường/cây cho tới khi để ý thấy (trong 2 ô, xác suất theo WITS mỗi lượt).
  - Phím `o` (hoặc `g` khi dưới chân không có đồ): màn LỤC ĐỒ, trái là túi người chơi, phải là chỗ chứa. Món hiện ra dần, dòng "..." nhấp nháy kèm thanh tiến độ. Mỗi nhịp 0,3 giây là một lượt game; vũ khí, giáp lâu hơn vật phẩm nhỏ, nhân với tốc độ của loại chỗ chứa; WITS ≥ 4 nhanh hơn 1 lượt mỗi món. Kẻ địch mới xuất hiện hoặc bị đánh thì dừng lục; Space lục tiếp, Esc thôi (món chưa thấy vẫn nằm đó). Enter lấy món chọn, `g` lấy hết.
  - Xác kẻ địch cũng phải lục như vậy (đồ trên đất thì vẫn thấy và nhặt ngay).
  - File lưu lên phiên bản 2 (ván lưu cũ không tải được).
- Đồ vật có thật ở Việt Nam (giữ id, đổi tên và mô tả, thêm trường `origin`: `vn`, `foreign`, `natural`): súng ngắn K54, STV-022 và STV-380 (Nhà máy Z111), SBT-7.62M1, dao rựa Phúc Sen, tuýp thép Việt Đức, bom xăng chai Bia Sài Gòn, bình gas mini Namilux; áo mưa Rando, giáp và khiên CSCĐ, khiên tôn Hoa Sen; Bông băng Bảo Thạch, Mimosa, Cao Sao Vàng, rượu Gò Đen, thuốc lào Vĩnh Bảo, dây điện Cadivi, bo mạch Bphone, pin Con Ó, xăng Petrolimex, ống thép Hòa Phát, pin VinFast, xe Thaco Towner, VinFast Evo200. Đồ nước ngoài: dao Kiwi, súng bắn điện Taser, áo Scoyco, khung trợ lực Sarcos, băng Urgo, kali iodid, Radiogardase, Efferalgan Codeine, Bò Húc, methadone, nhông xích Wave, keo 502, Honda Wave Alpha. Tỉ lệ khoảng 82% Việt Nam / 18% nước ngoài (test giữ trong khoảng 75–85%). `beam_rifle` đổi từ súng năng lượng sang súng bắn tỉa đạn thật. Tên món tự chế (crafting.json) giữ dạng chung vì là đồ người chơi tự làm.

### 2026-11-25 (phiên 6): commit phần 9–10, Phần 11 lưu/tải, đồ hoạ kiểu Qud bước 1b

**Đã commit và push** `516b56c` (mọi việc tới hết phiên 5 tiếp 10). **Phần 11 và đồ hoạ: chưa commit.** 678 test qua.

- Phần 11 (`game/save.py`): lưu cả `GameState` bằng pickle nén zlib. `GameData` không nằm trong file (pickle `persistent_id`), lúc tải nạp lại từ data/ và gắn vào, nên file chỉ vài chục KB và sửa số liệu cân bằng vẫn áp dụng cho ván cũ (game báo trong nhật ký nếu data/ đã đổi). Dòng đầu file là `MAGIC`, dòng hai là JSON tóm tắt cho màn chơi tiếp, có `version` để từ chối file khác phiên bản. Ghi qua file tạm rồi `os.replace`.
  - Giao diện: `q` mở hộp hỏi: `s` lưu và thoát, `X` bỏ ván (ghi bia mộ, xóa file lưu), Esc quay lại. Mở game mà có file lưu thì màn "CHƠI TIẾP?": Enter tải, `n` ván mới (xóa ván cũ), Esc thoát. File hỏng thì báo lỗi và mời ván mới. Tự lưu khi sang vùng mới và mỗi `AUTOSAVE_TURNS` (100) lượt, lưu cả khi Ctrl+C. Chết thì xóa file lưu. `--new` bỏ qua màn chơi tiếp.
  - Test (`tests/test_save.py`, `tests/test_save_ui.py`): so hai ván bằng dạng chuẩn hoá (`canonical`), không so bytes pickle vì thứ tự set và cách chia khung pickle có thể khác. Lưu giữa chừng một ván chơi ngẫu nhiên 300 lệnh, tải lại, cho cả hai chạy cùng chuỗi lệnh: giống hệt. Luồng giao diện chạy với terminal giả.
- Đồ hoạ (theo tinh thần Caves of Qud, tự làm, không chép bảng màu hay bố cục của Qud):
  - Ô đã nhớ giữ sắc riêng (cỏ vẫn xanh, tường vẫn đỏ gạch) nhưng nhạt, pha 30% màu ô với màu `memory` (dạng màu `a~b~k` mới trong `Painter`). Trước đây mọi ô đã nhớ cùng một màu.
  - Nhật ký tô màu: tên kẻ địch/đồng đội theo màu của họ, cụm từ trong `palette.json` mục `log_words` (trúng, trượt, hạ, XP, nhiệm vụ...) theo màu nhóm, chữ số màu riêng; tin cũ cùng màu nhưng nhạt. Tin giống nhau liền nhau gộp thành một dòng `×n`. Cửa sổ cao từ 30 dòng thì nhật ký có 6 dòng thay vì 4.
  - Thanh máu đổi màu theo phần còn lại (xanh, vàng, đỏ).
  - Thế giới mở: bảng bên thay mục "Phím" bằng bản đồ vùng thu nhỏ (@ đang đứng, ■ đã tới, · chưa tới) kèm mức nguy hiểm, phóng xạ, số vùng đã tới, và một dòng gợi ý `? phím  m bản đồ  q thoát`. Bản đồ vẽ tay vẫn giữ mục "Phím".
  - Cỏ dại và ruộng lúa thưa ký tự hơn (xen `.` `,`), đỡ rối mắt.

### 2026-11-24 (phiên 5, tiếp 10): túi đồ hai cột

**Chưa commit.** 654 test qua.

- `inventory_frame` vẽ lại theo tinh thần Caves of Qud (không chép bố cục hay màu của Qud):
  - Cột trái: trang bị theo chỗ trên người (Tay cầm, Thân, Tay trái), thân thể (HP, RES, giáp, xạ, phế liệu, nghiện) và trạng thái.
  - Cột phải: các món chia nhóm có tiêu đề (Vũ khí, Giáp và khiên, Thuốc, Chem, Thuốc xạ, Sách, Pin, Nguyên liệu, Đồ thời trước chiến tranh). Mỗi nhóm một màu tên món (vai trò `inv_*` trong palette), số lượng hoặc độ bền canh phải, dòng đang chọn tô nền, tự cuộn.
  - Ô "Chi tiết" ở dưới hiện lời nhân vật về món đang chọn (theo WITS, dùng `GameState.examine`).
- `inventory_entries` xếp theo nhóm (vũ khí, giáp, rồi vật phẩm theo `ITEM_KIND_ORDER`).
- Điều khiển (`inventory_menu`): ↑↓ / PgUp / PgDn hoặc chữ cái để chọn (không tốn lượt), Enter để dùng / cầm / mặc (1 lượt, túi vẫn mở), `?` xem kỹ, Esc thoát. Trước đây bấm chữ cái là dùng ngay; đổi để không bấm nhầm và không đụng phím j/k/v.

### 2026-11-24 (phiên 5, tiếp 9): chế độ dev

**Chưa commit.** 653 test qua (thêm `tests/test_dev_mode.py`).

- Bật bằng phím `D` trong game hoặc `--dev` khi chạy. Khi bật: `Character.immortal`, Health và Resolve rút tới 1 thì dừng (không tung bảng thương tích, không Broken), `kill()` không có tác dụng, vẫn hồi lên bình thường. Bảng bên ghi "DEV".
- Ván từng bật dev mode thì bia mộ ghi chú, dòng trong `morgue/scores.txt` có đuôi `[dev]`.

### 2026-11-24 (phiên 5, tiếp 8): kẻ địch nghe tiếng súng, đồ thời trước chiến tranh, xem kỹ đồ vật

**Chưa commit.** 648 test qua (thêm `tests/test_examine_prewar.py`). Chưa chơi thử.

- **Kẻ địch nghe tiếng của người chơi** (`GameState.alert_enemies`): mỗi đòn của người chơi gây tiếng theo loại vũ khí. Kẻ địch thù địch trong bán kính (bán kính tiếng × `noise.enemy_hearing` = 0.6: súng khoảng 14 ô, nổ 19, súng điện 7, dao 4) lần tới chỗ người chơi đứng, kể cả khi chưa thấy. Cần chơi thử xem có khó quá không.
- **Đồ thời trước chiến tranh** (kind `prewar` trong `items.json`, 17 món): poster, vé, áo đấu, tờ rơi, huy hiệu... dựa trên sự kiện có thật ở Việt Nam 2024–2026:
  - Phim: Mưa đỏ, Địa đạo, Thỏ ơi!!.
  - Ca nhạc, truyền hình: Anh Trai Say Hi, Anh trai vượt ngàn chông gai 2026, Em Xinh Say Hi, Gia đình Haha.
  - Thể thao: U22 vô địch SEA Games 33.
  - Sự kiện: lễ A50, A80, Tết Bính Ngọ, sáp nhập TP.HCM 1/7/2025, Lễ hội Áo dài 2026.
  - Đồ vật, sản phẩm: VinFast VF 3, metro số 1, căn cước gắn chip, điện thoại.
  - Ca Sĩ Mặt Nạ 2026 (mùa 3, tới tập 8 ngày 21/11/2026): poster, mặt nạ Thỏ RABIBUUM (Ngọc Sơn), phiếu bình chọn Gauci (Negav), móc khóa Bò Sữa Achu (CongB), trang báo đoán mascot chưa lộ diện, bảng tổng kết 7 nghệ sĩ đã lộ diện. Trong cốt truyện, mùa này chưa kịp phát đêm chung kết. Tổng 23 món.
  - Dùng để ngắm: lần đầu hồi 1 Resolve, không mất đi. Rơi qua bảng con `prewar_relics` (loot có thêm kind `table`), có trong thùng đồ thành phố, nông thôn, công nghiệp, kho hiếm và đồ trên người.
- **Xem kỹ đồ vật** (phím `v`, `game/examine.py`, `data/examine.json`): không tốn lượt. Chọn đồ đang dùng, trong túi hoặc dưới chân. Nhân vật tả bằng lời của mình, theo WITS:
  - WITS 1: không biết tên, đoán mò.
  - WITS 2–3: nhận ra món đồ và công dụng chung, biết là có thể nghiện.
  - WITS 4 trở lên: biết chỉ số, độ bền, % nghiện, tính chất nguyên liệu. Đồ thời trước chiến tranh có 3 mức lời riêng (`lore`).
  - Túi đồ không hiện mô tả của đồ thời trước chiến tranh, phải xem kỹ mới đọc được.

### 2026-11-24 (phiên 5, tiếp 7): đường ngắm, bảng màu kiểu Qud, tiếng động, ngắm tay, mốc 2026, chế tạo theo danh sách

**Chưa commit.** Toàn bộ test qua (635, gồm `tests/test_aim_noise_craft.py`). Chưa chơi thử trên terminal thật.

- **Đường ngắm** (`GameState.aim_path`): khi cầm súng, game tô nền các ô từ người chơi qua mục tiêu, kéo dài quá tầm 4 ô. Màu theo đoạn: `aim_near` trong tầm gần, `aim_far` trong tầm xa, `aim_out` ngoài tầm, `aim_block` ở vật chắn đầu tiên.
- **Bảng màu kiểu Caves of Qud:** nền xanh két sẫm `#0f2c2b`, chữ xám xanh `#b8cbc2`. Các nền ô (trong nhà, ruộng, kênh, đầm, xác) chỉnh theo nền mới.
- **Ngắm tay** (phím `a`): dời con trỏ, đường ngắm vẽ tới con trỏ. Khung nhật ký hiện ai ở đó, cách mấy ô, trong tầm / ngoài tầm / bị chắn. Tab nhảy giữa các kẻ địch, 1-4 chọn bộ phận, f/Enter bắn (lệnh `fire_at`). Phím `A` bật/tắt tự chọn mục tiêu (`auto_aim`); tắt thì `f` khi chưa có mục tiêu sẽ mở màn ngắm tay.
- **Tiếng động** (`rules.json` mục `noise`, `GameState.make_noise` / `hear_noises`):
  - Nguồn tiếng: đòn đánh của kẻ địch và đồng đội (theo loại vũ khí: súng 24 ô, súng điện 12, nổ 32, cận chiến 7, thú 8) và bước chân của kẻ địch thù địch đang di chuyển (5 ô).
  - Tiếng nào nghe được mà không thấy nguồn thì: ghi nhật ký kèm hướng và độ xa (bước chân chỉ báo thưa); vòng sóng âm `·` loang ra (`effects.noise_frames`); dấu `!` / `*` / `?` ở chỗ phát ra, mờ dần sau `linger_turns` = 3 lượt. Chỗ phát ra nằm ngoài khung nhìn thì hiện mũi tên ở mép khung.
- **Mốc 2026, 20–500 năm:** `history.json` có `war_year` = 2026, `max_years` = 500. Biên niên sử, tiêu đề, dòng mở đầu, kết thúc và bia mộ ghi năm dương lịch (`history.calendar_year`). Màn chọn năm xem trước năm dương lịch.
  - Mô tả vùng gắn công trình có thật năm 2026: metro số 1, nhà ga T3, Bitexco, Vành đai 3, sân bay Long Thành, khu lấn biển Cần Giờ, Bình Dương nhập TP.HCM năm 2025.
  - Đổi tên vũ khí cho đúng thời điểm: AK báng gập, CKC, súng điện cầm tay, súng chống drone. Đổi tên giáp trợ lực, pin, trạm sạc. Thêm cổ vật và manh mối thời 2026.
- **Chế tạo theo danh sách** (`crafting.craftable`, màn `craft_list_frame`): bỏ ô gõ chữ.
  - Mỗi dạng món có `recipes` (tên gốc). Bộ máy thử tên gốc, tên gốc + nguyên tố, + tên nguyên liệu, + "loại tốt" qua `plan_craft`.
  - Kết quả trùng chỉ số thì giữ cách tốn ít nhất. Bỏ món bị lấn át (cùng kiểu công dụng, không tốt hơn mà tốn nhiều hơn).
  - Túi đủ mọi nguyên liệu ra khoảng 54 món. Chọn bằng ↑↓, Enter để chế.
- **Việc tiếp:** chơi thử để chỉnh bán kính tiếng động, độ đậm màu nền và độ dài danh sách chế tạo. Có thể cho kẻ địch nghe tiếng súng của người chơi để kéo tới.

### 2026-11-24 (phiên 5, tiếp 6): rà soát roguelike + Phần 10 (đồng đội, định cư)

**Chưa commit.**

**Rà soát theo tính chất roguelike RPG.** Mình viết bot chơi ngẫu nhiên (40 ván × 1500–2000 lượt) để dò lỗi sập và đo độ khó. Tìm và sửa:
- **Lỗi nghiêm trọng:** lệnh "đi" với hướng (0, 0) làm người chơi tự đánh chính mình. Bot chết trung bình ở lượt 88, phần lớn vì lỗi này; sửa xong là lượt 460–490. Giao diện thật không gửi hướng (0, 0), nhưng logic vẫn phải chặn.
- **Không có hồi phục tự nhiên:** thương tích không bao giờ lành (`Character.tick_day` chưa từng được gọi). Giờ:
  - Qua mỗi ngày (nửa đêm), thương tích lành dần.
  - Không thấy kẻ địch thì cứ `regen_every` = 15 lượt hồi 1 máu và 1 Resolve. Nghỉ (`z`) cũng hồi.
- **Tạo nhân vật** (`data/backgrounds.json`): 6 xuất thân, mỗi loại có chỉ số, kỹ năng, trang bị, đồ mang theo, phế liệu, cảm tình với các phe. Có lựa chọn ngẫu nhiên. Đặt tên được. Thứ tự màn: số năm → xuất thân → tên.
- **Permadeath + bia mộ** (`game/morgue.py`):
  - Ghi nguyên nhân chết (bị ai hạ bằng gì / khí độc / nhiễm xạ) và số kẻ địch đã hạ.
  - Hết game thì hiện màn BIA MỘ (tổng kết: thế giới, thời gian sống, cấp, điểm, vùng đã tới, cốt truyện, các phe, chỉ số, talent, nhật ký cuối), ghi file vào `morgue/` (đã thêm vào `.gitignore`) và thêm một dòng vào `morgue/scores.txt`.
- Bot chơi ngẫu nhiên thêm cả định cư: 40 ván, 0 lỗi sập.
- **Để Phần 11:** lưu khi thoát, xóa file lưu khi chết (đúng permadeath).

**Phần 10** (`game/settlement.py`, `data/settlements.json`, phím `S`):
- **Lập khu định cư:** 10 phế liệu, tối đa 3 khu, mỗi vùng một khu. Ô `⌂` đánh dấu trên bản đồ. Bắt đầu với 2 người.
- **Người dân:** mỗi người có chỉ số, kỹ năng và một việc. Trồng trọt (Sinh tồn) ra thức ăn, nhặt nhạnh (Kỹ thuật) ra vật liệu, canh gác (Cận chiến) ra phòng thủ; mỗi việc ra `base` + số con 6 khi tung xúc xắc. Mỗi người ăn 1 phần/ngày.
  - Thiếu ăn thì một người bỏ đi.
  - Dư 3 phần/người và còn chỗ ở thì có người mới tới (người mới mặc định đi trồng trọt).
  - Đột kích theo độ nguy hiểm vùng: phòng thủ (canh gác + tường rào) đủ thì đẩy lui, không thì mất của, thua đậm thì mất người.
- **Xây dựng** (tốn vật liệu): lán ngủ (+2 chỗ), kho (+10 sức chứa), tường rào (+2 phòng thủ), mỗi loại tối đa bậc 5.
- **Kho:** gửi phế liệu thành vật liệu, rút ra, gửi đồ ăn (thịt sống, thảo mộc, đồ ăn tự nấu). Kinh tế chạy mỗi khi qua ngày, kể cả lúc bạn ở vùng khác; sự kiện ghi vào nhật ký có tên khu.
- **Đồng đội:**
  - Rủ người dân đi theo (tối đa 2; khu phải còn ít nhất 1 người).
  - Đồng đội đi theo, sang vùng cùng bạn, tự đánh kẻ địch thù địch trong tầm, chết là mất. Cho về trại bằng phím `0`.
  - **Giúp sức kiểu YZE:** mỗi đồng đội đứng trong 2 ô và biết kỹ năng đó cộng +1 xúc xắc (tối đa +2), áp cho đòn đánh, chế tạo, dùng thuốc có tung Chữa trị.
  - Người được hộ tống xong xin về ở khu định cư của bạn.
- **Cân bằng:** ban đầu người trồng trọt chỉ ra 1 + số con 6 phần ăn, mọi khu đều chết đói; đã nâng lên 2. Mô phỏng 1000–2000 ngày: chia việc hợp lý thì phát triển tới giới hạn chỗ ở (13 người); cho cả khu đi nhặt nhạnh thì chết đói. Tức là phụ thuộc vào cách quản lý.
- **Test:** 618 qua. `tests/test_settlement.py` (34 test) có mô phỏng kinh tế 600 ngày × 7 cách chia việc × 3 mức nguy hiểm × 6 seed: lương thực và vật liệu không âm, không vượt sức chứa; dân số không vượt chỗ ở. `tests/test_roguelike.py` 12 test.

### 2026-11-24 (phiên 5, tiếp 5): Phần 9 nửa sau (lịch sử + cốt truyện sinh ngẫu nhiên), phương tiện, giáp trợ lực

**Chưa commit.**

Người chơi chốt: cốt truyện, phe, điểm không quay lại, kết thúc đều **sinh ngẫu nhiên mỗi lần chơi** (kiểu Caves of Qud / Dwarf Fortress), tính từ một năm do người chơi chọn, ít nhất 20 năm sau chiến tranh hạt nhân.
- **Chọn năm:** 20–300 năm (`history.json`). Màn "THẾ GIỚI MỚI" hỏi số năm khi vào game, hoặc truyền tham số thứ ba: `python -m game.play world 42 100`.
- **`game/history.py`** mô phỏng từng năm (RNG theo seed + số năm):
  - 8 năm đầu lập 3–4 phe; về sau thỉnh thoảng có phe mới (tối đa 6 phe còn sống).
  - Có 6 kiểu phe, tên tự sinh. Mỗi phe có thủ lĩnh, vùng gốc, địa bàn (mỗi vùng tối đa một chủ) và sức mạnh.
  - Quan hệ trôi theo độ hiếu chiến. Các sự kiện: chiến tranh, trận đánh (chiếm vùng), xóa sổ (phe thắng lấy địa bàn và cổ vật), hòa, liên minh, thủ lĩnh chết và người kế vị, tìm thấy / thất lạc cổ vật, dịch bệnh, mở rộng, bão xạ.
  - Tất cả được ghi vào biên niên sử.
- **Cốt truyện (bảng cờ `Story`):** clue → relic → choice → final → ended.
  - Phe A là phe giữ cổ vật (hoặc phe mạnh nhất), phe B là phe ghét A nhất.
  - Cổ vật có lính canh. Lấy được thì phe giữ nó mất 30 cảm tình.
  - **Điểm không quay lại** (phím A–D ở màn đài): trao cho A, trao cho B, phá hủy, hay giữ lấy.
  - Trận cuối: bảo vệ vùng gốc đồng minh / sống sót trước cả hai phe / hạ thủ lĩnh phe địch.
  - 4 kiểu kết thúc, chữ sinh từ lịch sử. Kết thúc xong vẫn chơi tiếp được.
- **Phe trong game:**
  - Người ở vùng có chủ thuộc phe đó. Phe không thù địch (cảm tình >= -25) thì không tấn công.
  - Đâm người trung lập phải đâm hai lần mới đánh. Tấn công: -40 cảm tình; giết: -10.
  - Nhiệm vụ đài có phe giao; xong được +10. Phe giao đã thù địch thì nhiệm vụ thất bại.
  - Phóng xạ nền giảm 1 bậc mỗi 80 năm.
- **Phương tiện** (`game/vehicles.py`, `data/vehicles.json`):
  - Xe máy (xăng, 2 ô/lệnh), xe bán tải (xăng, 3 ô, +2 giáp), xe điện (pin, 2 ô, +1 giáp). Đỗ sẵn trong khoảng 50% số vùng.
  - `e` để lên/xuống xe. Xe đi cùng bạn sang vùng khác.
  - Can xăng đổ vào xe xăng; pin sạc xe điện.
- **Giáp trợ lực** (có `power` trong `armor.json`): Khung giáp trợ lực (5 giáp, 400 năng lượng) và Giáp trợ lực chắp vá (mới; 4 giáp, 250 năng lượng). Tốn 1 năng lượng mỗi lượt.
  - Còn điện: đủ giáp, +1 STR.
  - Cạn điện: 1 giáp, -3 AGI. Có cảnh báo khi còn 20%.
- **Sạc lại:**
  - Pin năng lượng (150, món mới) hoặc pin cũ (30).
  - Pin tự chế (dạng món chế tạo mới "pin").
  - Trạm sạc mặt trời `Φ` ở vùng phố/công nghiệp: đứng lên rồi nhấn `e`; khi đang cắm thì giáp không tốn điện.
- Màn mới:
  - `H` lịch sử: các phe, cảm tình, biên niên sử cuộn được.
  - Mục Cốt truyện trong màn đài, và màn KẾT THÚC.
  - Bảng bên: thanh năng lượng `NL`, dòng xe đang lái, nhiệm vụ cốt truyện `★`.
- Test: 567 qua. 240 lịch sử đều chơi được, mọi kết thúc tới được, không kẹt trạng thái, nhiệm vụ của phe thù địch thất bại.

### 2026-11-24 (phiên 5, tiếp 4): Phần 9 nửa đầu, nhiệm vụ lặp lại

**Đã làm**
- Nhận nhiệm vụ qua đài phát thanh (`r`). Mỗi ngày đài phát 3 nhiệm vụ mới (RNG theo seed + ngày); nhận tối đa 3 nhiệm vụ cùng lúc; nhấn số để bỏ nhiệm vụ.
- 4 khuôn (`data/quests.json`). Vùng đích nằm trong 2 ô lưới quanh vùng đang đứng; kẻ địch lấy từ bảng gặp gỡ của vùng đích:
  - **Tìm đồ:** đặt món đồ nhiệm vụ (`kind: "quest"`) ở một điểm trong vùng đích. Nhặt được là xong.
  - **Tiêu diệt:** sinh `count` kẻ địch có gắn `Actor.quest` quanh một điểm. Hạ đủ là xong; loài có threat >= 4 thì chỉ 1 con.
  - **Bảo vệ:** đứng trong bán kính 3 ô của điểm đủ 20–35 lượt (ra ngoài vòng thì đồng hồ dừng). Kẻ địch kéo tới 2 đợt: lúc bắt đầu và giữa chừng.
  - **Hộ tống:** người đi theo (`GameState.allies`, ký hiệu `&`) theo bạn từng bước và sang vùng cùng bạn. Đâm vào họ thì đổi chỗ. Kẻ địch đánh họ khi không đánh được bạn. Tới vùng kề bên là xong; họ gục thì thất bại.
- Điểm nhiệm vụ chỉ được chọn khi vùng đích đã sinh bản đồ (RNG riêng theo seed + id nhiệm vụ). Trên bản đồ, điểm nhiệm vụ có nền tím.
- Màn đài và nhật ký chỉ đường ("cách N ô về phía X" hoặc "ở <vùng>, phía X"). Bảng bên hiện nhiệm vụ đầu tiên.
- Phần thưởng: phế liệu + XP (theo mức nguy hiểm của vùng) + một lần tung bảng loot (vùng nguy hiểm >= 3 dùng bảng hiếm).
- `quest_problems` kiểm tra hợp lệ. Test sinh 1000 nhiệm vụ: tất cả hợp lệ, tần suất khớp trọng số, cùng seed cùng kết quả.
- Test: 526 qua (`tests/test_quests.py` 14 test).

**Chưa làm (nửa sau Phần 9):** cốt truyện chính bằng bảng cờ, quan hệ phe, điểm không quay lại, nhiều kết thúc.

### 2026-11-24 (phiên 5, tiếp 3): Phần 8, tiến triển (bản điểm + bảng talent)

Người chơi đổi thiết kế: **không có đột biến ngẫu nhiên khi lên cấp**. Thay vào đó lên cấp được cộng điểm, và mở talent theo bảng kiểu Fallout 4 (nội dung tự đặt). Bản đầu dùng đột biến ngẫu nhiên + chọn 1 trong 3 talent đã bị bỏ trước khi commit.
- XP (trên `Character`: `level`, `xp`) có từ ba nguồn:
  - Người chơi hạ kẻ địch: `threat` × 3. Kẻ địch chết vì khí độc không tính.
  - Tới vùng mới: 5.
  - Chế tạo: 2.
- Bảng `level_xp` = 0, 10, 25, 45, 70, 100, 140, 190, 250, 320; qua hết bảng thì mỗi cấp cần thêm 80.
- Mỗi cấp được +1 điểm chỉ số (trần 5), +2 điểm kỹ năng (trần 5) và +1 điểm talent. Nhân vật mới có sẵn 1 điểm talent. Tiêu ở bảng nhân vật (`@`, 3 tab), không tốn lượt (lệnh `spend`).
- `data/talents.json` có 17 talent, mỗi talent gắn với một chỉ số:
  - Cần chỉ số đó >= `requires` mới mở được.
  - Có 1–3 bậc; bậc thứ n cần cấp nhân vật >= `ranks[n].level`. Hiệu ứng các bậc cộng dồn.
  - Hai kiểu hiệu ứng: `modifier` và `perk`.
  - Ba khả năng đặc biệt trước đây gắn với đột biến giờ là talent: Dạ dày sắt (STR 2, cấp 3), Phổi thép (STR 3, cấp 4), Hấp thụ xạ (WITS 4, cấp 8).
- Hệ đột biến vẫn còn trong code và `mutations.json` (20 mục) nhưng hiện không có nguồn nào cho đột biến. Có thể dùng sau cho vật phẩm/sự kiện đặc biệt nếu muốn.
- Bảng bên: "Bạn · Cấp N", thanh XP, dấu `+@` khi còn điểm chưa dùng.
- Test: 511 qua (`tests/test_progression.py` 25 test): điểm mỗi cấp, trần, điều kiện talent, bậc theo cấp, mọi talent đều mở được, từng perk có tác dụng, kết quả tất định.

### 2026-11-24 (phiên 5, tiếp 2): lục xác, chế tạo tự do, con trỏ xem, tự nhắm mục tiêu

Làm theo yêu cầu thêm của người chơi, ngoài 12 phần của kế hoạch. Đã commit `8d89c3b`.
- **Lục xác** (`g` mở màn lục đồ, lệnh `loot`):
  - Đồ trên xác gồm trang bị kẻ địch đang dùng (giữ nguyên độ hỏng sau trận; nanh vuốt không nhặt được), đồ trong túi theo bảng loot, và phần cơ thể/linh kiện theo tag (`data/corpses.json`): thú ra thịt, da, xương, nanh; máy ra bo mạch, pin, dây điện, phế liệu; thú nhiễm xạ ra tuyến phát sáng; người cầm súng mới có thuốc súng, lò xo.
  - Màn lục: chữ cái bật/tắt chọn món, Enter lấy (chưa chọn gì thì lấy hết), Esc thôi. Lục tốn 1 lượt.
  - Xác còn đồ có nền đỏ sẫm.
- **Nguyên liệu:** 17 loại mới trong `items.json` (`kind: "material"`), mỗi loại có `traits` (sắc, nặng, chắc, dẻo, kết dính, dễ cháy, độc, chữa thương, điện, nổ, phóng xạ, ăn được, làm nòng, cơ khí, kích thích). Phế liệu cũng là nguyên liệu (chắc 1, nặng 1). Đã rải vào các bảng loot thùng đồ.
- **Chế tạo tự do offline** (`c`, `game/crafting.py`, từ khoá trong `data/crafting.json`; người chơi chọn không dùng AI):
  - Người chơi gõ ý tưởng bằng chữ. Game bỏ dấu, tìm từ khoá dạng món (10 dạng: cận chiến, cung nỏ, súng, vật nổ, giáp, khiên, thuốc, đồ ăn, chem, thuốc xạ) và nguyên tố (độc, cháy, điện, nặng). Nguyên liệu nhắc tên được ưu tiên và thêm dần chừng nào món còn tốt lên; từ "tốt/chắc/xịn" cho phép dùng mọi nguyên liệu.
  - Game hiện công dụng (chỉ số), giá và thời gian (6 lượt), cùng ghi chú những gì câu chữ đòi mà túi không có. Người chơi bấm `y` mới chế.
  - Khi chế tung Kỹ thuật: ra 6 thì món tốt hơn một bậc. Có kẻ địch xuất hiện thì bỏ dở, không mất nguyên liệu.
  - Chỉ số có trần (sát thương <= 3, giáp <= 4...). Món dùng được do mình chế nằm trong `GameState.custom_items`, món giống hệt thì xếp chồng.
- **Con trỏ xem** (`x` bật/tắt, Esc cũng tắt):
  - Phím di chuyển dời con trỏ, không tốn lượt. Khung nhật ký đổi thành mô tả ô (`render.describe_at`): kẻ địch (máu, trang bị, đã thấy bạn chưa, khoảng cách, tầm), xác và đồ, loại ô, khí độc, phóng xạ.
  - Tab/t nhảy tới kẻ địch kế tiếp, Enter nhắm kẻ địch dưới con trỏ.
- **Tự nhắm mục tiêu:** mục tiêu cũ gục hoặc khuất thì tự nhắm kẻ địch gần nhất (`auto_target` sau mỗi lượt). Đâm vào địch cũng nhắm nó. Mục tiêu có nền vàng trên bản đồ và dấu ◄ trong "Xung quanh".
- Sửa lỗi: bảng bên thiếu dòng khi cửa sổ thấp (từ lần làm khung viền) làm game sập.
- Test: 488 qua (`tests/test_loot_craft.py` 37 test).

### 2026-11-24 (phiên 5, tiếp): Phần 7, vật phẩm và trạng thái

**Đã làm** (đã commit trong `fc79131`, chờ chơi thử)
- `data/items.json` (schema `items.schema.json`) có 17 vật phẩm, 4 loại:
  - `medicine`: băng gạc, túi cứu thương (tung Chữa trị: mỗi con 6 hồi thêm máu), thuốc an thần, cao thuốc nam (hồi hết trauma, mất 1 Resolve nhưng không làm Broken), thuốc cai.
  - `radmed`: viên i-ốt (chặn 75% phóng xạ trong 120 lượt), thuốc thải xạ (-15 điểm xạ).
  - `chem`: Ống Hăng Máu, Thuốc nhỏ Mắt Cú, Viên Da Sắt, Bột Tỉnh. Cộng xúc xắc/chỉ số/giáp vài chục lượt, có xác suất nghiện.
  - `collectible`: 5 cuốn sách (+1 kỹ năng) và chuỗi hạt bồ đề (+1 EMP), vĩnh viễn, mỗi món chỉ có tác dụng một lần.
- `game/items.py`: trạng thái (`Status`) là bộ cộng/trừ theo khoá `attribute:<id>`, `skill:<id>`, `armor`, `rad_resist`.
  - Thời hạn tính theo lượt người chơi.
  - Khác tên thì cộng dồn; phần cộng của mỗi khoá bị trần `status_bonus_cap` = 3, phần trừ không bị trần.
  - Dùng lại cùng món thì chỉ làm mới thời hạn.
  - Nghiện: nếu `withdrawal_after` lượt không dùng thì lên cơn cai (phạt 1 chỉ số, không tự hết). Dùng lại chem đó hoặc thuốc cai thì hết.
- `Character` có thêm `statuses`, `addictions`, `collected`. Trạng thái được cộng vào chỉ số, kỹ năng và giáp hiệu dụng (không đổi Health/Resolve tối đa).
- `Pile.items` đếm vật phẩm, bảng loot có `kind: "item"`. Vật phẩm đã được rải vào cả 6 bảng loot. Trên bản đồ hiện bằng `!` màu xanh.
- `GameState.supplies` lưu vật phẩm theo id và số lượng. Lệnh `use` tốn 1 lượt. Túi đồ (`i`) có mục "Vật phẩm": nhấn chữ cái để dùng (`inventory_entries` quy định thứ tự). Phóng xạ bị giảm theo `rad_resist`.
- Bảng bên hiện tối đa 3 hiệu ứng (tên và số lượt còn lại; cơn cai màu đỏ). Túi đồ hiện các cơn nghiện.
- Test: 447 qua (`tests/test_items.py` 26 test; 3 test kiểm tra dữ liệu mới).

**Chưa làm / để sau**: hồi máu tự nhiên khi nghỉ; chế tạo thuốc; mua bán (phế liệu chưa dùng vào việc gì).

### 2026-11-24 (phiên 5): giao diện khung viền + bảng màu mới

**Đã làm** (đã commit trong `fc79131`, chờ chơi thử)
- Bảng màu mới trong `data/palette.json`: tông khoáng/đất trầm, nền xanh than rất tối, viền xanh rêu. Giữ nguyên tên màu nên `tiles.json`/`enemies.json` không đổi. Màu tự chọn, **không chép bảng màu của Caves of Qud**. Thêm màu `frame`, `frame_hi` và vai trò `num` (số), `label` (nhãn chỉ số).
- Cửa sổ rộng (>= 70 cột) vẽ thành các khung viền đôi `╔═╦═╗`, tiêu đề nằm trên viền: bản đồ (tên vùng), "Nhật ký" dưới bản đồ, bảng bên chia mục bằng vạch có chữ (tên nhân vật, Mục tiêu, Xung quanh, Phím). `PANEL_W` = 28. Trong `panel_lines`, dòng tiêu đề mục có "màu" `header`.
- Tin nhắn mới nhất tô màu riêng cho chữ số.
- Màn `?`, túi đồ, bản đồ vùng dùng `render.boxed()`: cửa sổ viền kín màn hình, gợi ý phím nằm trên viền dưới.
- Cửa sổ hẹp (< 70 cột) giữ bố cục cũ.
- Vùng nhìn tròn trên màn hình: ô chữ cao gần gấp đôi bề ngang, nên `field_of_view(..., aspect)` giãn vùng nhìn theo chiều ngang (`fov_aspect` = 2.0 trong `rules.json`; về 1.0 thì thành vòng tròn theo ô như cũ). Chỉ vùng nhìn của người chơi đổi; tầm nhìn của kẻ địch và tầm bắn vẫn tính Chebyshev.
- Ngày/đêm rõ hơn (thế giới mở):
  - `minutes_per_turn` 1 -> 5, nên một ngày dài 288 lượt (trước là 1440).
  - Độ sáng trời đổi dần theo từng phút lúc bình minh (05–07h) và chạng vạng (17–19h). Ban đêm là `night_light` = 35%.
  - Đèn pin: quanh người chơi sáng đủ, nhạt dần ra mép vùng nhìn (`render.lamp_light`).
  - Màu tối ngả xanh lam như ánh trăng (`NIGHT_BLUE` trong `ui_terminal.py`).
  - Viền trên bản đồ hiện ☼/☾, giờ và buổi.
- Phím `z`: nghỉ tới buổi kế tiếp. Dừng khi thấy kẻ địch hoặc bị mất máu, tối đa `rest_max_turns` lượt. Không nghỉ được khi đang thấy địch, hoặc trên bản đồ vẽ tay vì ở đó không có ngày/đêm.
- Test: 418 qua (gồm test chậm). Đã cập nhật 2 snapshot.

### 2026-11-23 (phiên 4): Phần 6, thế giới random ở TP.HCM

**Đã làm** (**chưa commit**, nằm chung working tree với đồ hoạ bước 1 và hiệu ứng chiến đấu)
- Thế giới mở gồm 13 vùng TP.HCM, Bình Dương, Đồng Nai, Long An trên lưới 4×4; đi ra mép bản đồ để sang vùng kề bên. Chi tiết luật ở mục 6, phần "Phần 6".
- File mới: `game/overworld.py`, `game/mapgen.py`, `game/climate.py`, `game/loot.py`, `data/regions.json`, `data/encounters.json`, `data/weather.json` và schema của 3 file dữ liệu; `tests/test_overworld.py`.
- Sửa: `game/world.py` (`GameState.new_world`, đi giữa vùng, gặp gỡ, phóng xạ, loot khi hạ địch, nhặt/trang bị), `game/render.py` (đống đồ, mưa, tối về đêm, bảng bên có vùng/giờ/thời tiết/xạ/phế liệu, màn bản đồ vùng và túi đồ, tin nhắn dài tự ngắt dòng), `game/ui_terminal.py` (phím `g`, `i`, `m`; màu dạng `tên@50`), `game/play.py` (mặc định thế giới mở), `game/data.py` (nạp và kiểm tra chéo 3 file mới), `game/environment.py` (mưa rửa khí), dữ liệu ô/kẻ địch/vũ khí/loot/bảng màu/luật.
- Gộp phím `p` và `.` thành một dòng trong mục "Phím" ở bảng bên để vẫn vừa 8 dòng; snapshot `ruins_start_80x24.txt` ghi lại.
- Kiểm tra theo kế hoạch: tần suất loot, gặp gỡ (ngày và đêm) và chuyển thời tiết khớp trọng số trong sai số 1,5% với 20.000 lần tung; cùng seed thì cùng bản đồ, cùng thùng đồ, cùng nhóm địch; mọi địa hình với 6 seed đều đi được từ giữa ra 4 mép. Đã chạy thử vòng lặp `run()` bằng terminal giả với phím định sẵn (mở bản đồ vùng, túi đồ, bắn, nhặt, sang vùng khác): không lỗi.
- Test: 409 qua (`.venv\Scripts\python -m pytest`).

**Chưa làm / cần để ý**
- Chưa chơi thử bằng tay; độ khó chưa cân bằng (bot đi ngẫu nhiên chết sau vài chục tới hơn trăm lượt).
- Chưa có cách hồi máu hay giảm xạ (Phần 7), nên phóng xạ và vết thương chỉ tăng.
- Chưa lưu game (Phần 11): thoát là mất, nhưng chơi lại cùng seed ra cùng thế giới.

### 2026-11-23 (phiên 3): thế giới sống + đồ hoạ bước 1

**Đã làm**
- Thế giới sống theo lượt kiểu Caves of Qud (commit `d5ba402`, **chưa push**): thời gian chỉ trôi khi người chơi hành động; kẻ địch có tốc độ (`speed` trong `enemies.json`, hệ năng lượng); kẻ địch chưa thấy người chơi thì lang thang; nước độc bốc khí trôi theo gió, có thể gây sát thương; nước gợn sóng theo lượt. File mới `game/environment.py`. Thông số ở `rules.json` mục `world`.
- Đồ hoạ kiểu Caves of Qud, bước 1 trong terminal (**chưa commit**, chờ chơi thử): bảng màu RGB `data/palette.json`, mỗi ô có màu chữ + màu nền, biến thể ký tự/màu theo vị trí (`variants`, `colors`, `bg` trong `tiles.json`), màu riêng cho từng loài địch, bảng thông tin bên phải khi cửa sổ >= 70 cột, thêm ô cỏ dại `"` và cây chết `T` vào bản đồ ruins.
- Bảng bên phải có thêm mục "Phím" ở dưới cùng (đi/đánh, bắn, đổi mục tiêu, nhắm 1-4, push, chờ, ?). Cửa sổ thấp thì hiện bản rút gọn 3 dòng; nhiều địch thì danh sách "Xung quanh" bị cắt bớt. Phím có màu riêng (vai trò `key` trong `palette.json`).
- Hiệu ứng chiến đấu giữa lượt (**chưa commit**): mỗi đòn đánh được ghi thành `AttackEvent` (`GameState.events`, xoá đầu mỗi lệnh). `game/effects.py` đổi sự kiện thành các khung phủ lên bản đồ: chớp nòng `*` trên nền lửa, vệt đạn `─ │ / \` chạy dọc đường ngắm kèm vệt mờ `·` (đường dài tối đa 8 khung), trúng mất máu thì ô mục tiêu chớp đỏ 2 lần, trúng mà giáp/cover chặn hết thì toé `×` xám, bắn trượt thì đạn bay quá mục tiêu tối đa 3 ô và toé vào tường, cận chiến hụt thì ô mục tiêu tối đi một nhịp. Chỉ vẽ ô người chơi nhìn thấy. `render(..., overlay)` vẽ lớp phủ; `ui_terminal.play_effects` phát từng khung (mỗi phát bắn khoảng 0,2–0,4 giây), nhấn phím bất kỳ để bỏ qua. Không xoá màn mỗi khung nữa (chỉ xoá khi đổi cỡ cửa sổ) để khỏi nhấp nháy. Thêm 9 vai trò màu trong `palette.json` (`muzzle_fg`, `muzzle_bg`, `tracer`, `tracer_tail`, `hit_fg`, `hit_bg`, `spark`, `block_fg`, `miss_bg`) và 2 màu `flash`, `flame`.
- Test: 294 qua (`.venv\Scripts\python -m pytest`).

**Đánh giá: cần gì để giống hình ảnh Caves of Qud**
1. Bước 1, trong terminal: màu RGB, ký tự phong phú, biến thể ô, bảng bên. **Đã xong**, gồm cả hiệu ứng giữa lượt (chớp nòng, vệt đạn, chớp khi trúng).
2. Bước 2, cửa sổ đồ hoạ bằng `python-tcod` với tileset: thêm một lớp giao diện mới cạnh `ui_terminal.py`, `Frame`/`Cell` dùng lại được. Phải kiểm tra tcod có bản cài cho Python 3.15 trước.
3. Bước 3, hình ô vẽ riêng (khoảng 16×24 px) tô 2 màu: cần bộ hình tự vẽ hoặc giấy phép mở (vd. Kenney 1-Bit Pack, CC0), có thể cần `pygame`. **Không dùng hình/phông của Caves of Qud** (có bản quyền).

**Dở dang / cần làm tiếp**: xem "Việc tiếp theo" ở mục 5.

