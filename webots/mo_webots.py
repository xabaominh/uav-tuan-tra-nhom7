"""Mở cảnh tuần tra trong Webots. Trên Windows chỉ cần bấm đúp CHAY-WEBOTS.bat."""
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORLD = HERE / "worlds" / "tuan_tra.wbt"


def find_webots():
    folders = [os.getenv("WEBOTS_HOME"), r"C:\Program Files\Webots",
               os.path.join(os.getenv("LOCALAPPDATA", ""), "Programs", "Webots")]
    for folder in filter(None, folders):
        for name in (r"msys64\mingw64\bin\webotsw.exe", "webots"):
            program = Path(folder) / name
            if program.is_file():
                return program
    raise SystemExit("Không tìm thấy Webots. Tải ở https://cyberbotics.com rồi cài, sau đó chạy lại file này.")


def server_running():
    try:
        http = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        return http.open("http://127.0.0.1:8000/", timeout=3).status == 200
    except OSError:
        return False


def main():
    webots = find_webots()
    # Máy có thể có nhiều bản Python. Chỉ rõ cho Webots bản đã dùng để chạy hệ thống
    python = Path(getattr(sys, "_base_executable", sys.executable)).as_posix()
    (HERE / "controllers/uav_telemetry/runtime.ini").write_text(
        f"; Tệp này do mo_webots.py tạo\n[python]\nCOMMAND = {python}\n", encoding="utf-8")
    if not server_running():
        print("Máy chủ chưa chạy. Webots vẫn mở, drone sẽ bay khi bạn chạy CHAY-DEMO.bat.")
    print("Đang mở Webots...")
    subprocess.Popen([str(webots), str(WORLD)])


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    main()
