# VN-G-5875 — Reigns: Việt Nam 1858–1975

Game thẻ bài lựa chọn phong cách **Reigns**, lấy bối cảnh lịch sử Việt Nam từ năm **1858** (Pháp nổ súng tại Đà Nẵng) đến năm **1975** (Thống nhất đất nước).

- **Chơi ngay trên điện thoại (iPhone 13, Honor Play, mọi smartphone) hoặc trình duyệt**: https://clementnk.github.io/VN-G-5875/
- **Tải bản Windows Portable (`.exe`)**: xem mục [Releases](https://github.com/clementnk/VN-G-5875/releases)

## Cách chơi
- **4 trụ cột cân bằng** (`0–100`, khởi đầu `50`):
  - **Dân Tâm**: lòng dân và đời sống xã hội.
  - **Quân Lực**: sức mạnh nghĩa quân và quốc phòng.
  - **Ngân Khố**: lương thực và tài chính.
  - **Chính Danh**: chủ quyền, kỷ cương và uy tín.
- Mỗi lượt xuất hiện một nhân vật hoặc danh nhân lịch sử đặt ra tình huống.
- **Kéo thả thẻ bài sang Trái/Phải**, bấm nút lựa chọn hoặc dùng phím **`← / A`** và **`→ / D`**.
- **Chấm dự báo** phía trên 4 biểu tượng cho biết trụ cột nào sẽ bị ảnh hưởng (chấm nhỏ: vừa, chấm lớn: mạnh).
- Nếu bất kỳ trụ cột nào chạm **`0`** hoặc **`100`**, triều đại sẽ khép lại với một kết cục lịch sử riêng và chuyển sang **Người Kế Nhiệm**.
- Giữ vững cân bằng qua 4 kỷ nguyên đến năm **1975** để mở khóa kết cục chiến thắng **Đất Nước Trọn Niềm Vui**.

## 4 Kỷ nguyên lịch sử
1. **Triều Nguyễn & Kháng Pháp** (1858–1884)
2. **Cần Vương & Yên Thế** (1885–1918)
3. **Duy Tân & Cách Mạng** (1919–1954)
4. **Chia Cắt & Thống Nhất** (1955–1975)

## Chạy từ mã nguồn
```bash
python -m game.play
```

Kiểm thử nhanh:
```bash
pytest -q
python -m game.play --selftest
```

Đóng gói file `.exe` portable (Windows):
```powershell
powershell -ExecutionPolicy Bypass -File build_exe.ps1
```
