# Đóng gói game thành một file exe portable: dist\VN-G-5875.exe
# Chạy: powershell -ExecutionPolicy Bypass -File build_exe.ps1
# Ván lưu (current.sav), thư mục morgue và crashlogs sẽ nằm ngay cạnh file exe.
$ErrorActionPreference = "Stop"
& .venv\Scripts\python -c "import PyInstaller" 2>$null
if ($LASTEXITCODE -ne 0) {
    & .venv\Scripts\python -m pip install pyinstaller
}
& .venv\Scripts\python -m PyInstaller --noconfirm --clean --onefile --windowed --name VN-G-5875 `
    --add-data "data;data" --add-data "assets;assets" --add-data "game/schemas;game/schemas" `
    --collect-data jsonschema_specifications --collect-submodules pygame `
    wasteland.py
$p = Start-Process dist\VN-G-5875.exe -ArgumentList "--selftest" -Wait -PassThru   # kết quả ghi vào dist\selftest.txt
if ($p.ExitCode -ne 0) { throw "selftest LỖI, xem dist\selftest.txt" }
