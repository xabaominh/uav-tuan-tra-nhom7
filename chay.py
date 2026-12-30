"""Khởi động cả hệ thống trên một máy. Trên Windows chỉ cần bấm đúp CHAY-DEMO.bat.

python chay.py           broker + UAV ảo + máy chủ + website, không cần Wokwi
python chay.py --wokwi   chỉ máy chủ + website, UAV chạy trên Wokwi qua broker ghi trong server/.env
"""
import argparse
import hashlib
import os
import secrets
import socket
import subprocess
import sys
import time
import urllib.request
import venv
import webbrowser
from pathlib import Path

GOC = Path(__file__).resolve().parent
SERVER = GOC / "server"
MOI_TRUONG = GOC / ".venv"
PYTHON = MOI_TRUONG / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
CONG_WEB = 8000


def dung(loi):
    raise SystemExit(f"\nKHÔNG CHẠY ĐƯỢC: {loi}")


def pip_cai(tep, *them):
    lenh = [PYTHON, "-m", "pip", "install", "--disable-pip-version-check", "-q", *them, "-r", tep]
    return subprocess.run(lenh).returncode == 0


def cai_thu_vien():
    """Cài một lần. Chỉ cài lại từ đầu khi danh sách thư viện đổi hoặc phần bắt buộc chưa xong.
    Riêng phần nhận diện người chưa cài được thì lần sau chỉ thử lại phần đó, vì xóa hết mà mất mạng là không chạy nổi."""
    bat_buoc = [SERVER / "requirements.txt", GOC / "mo_phong/requirements.txt"]
    camera = SERVER / "requirements-camera.txt"
    dau = MOI_TRUONG / "da-cai.txt"
    ma = hashlib.sha256(b"".join(f.read_bytes() for f in [*bat_buoc, camera]) + str(GOC).encode()).hexdigest()
    # Ghi kèm bản Python, vì đổi sang Python khác thì phải tạo lại môi trường mới cài được
    thieu_camera = "{} thieu-camera {}.{}".format(ma, *sys.version_info[:2])
    da_cai = dau.read_text() if PYTHON.exists() and dau.exists() else ""
    if da_cai == ma:
        return
    if da_cai == thieu_camera:
        print("Đang thử cài lại phần nhận diện người...")
        xong = pip_cai(camera, "--retries", "1")      # không có mạng thì bỏ qua sớm
    else:
        print("Lần đầu chạy: đang cài thư viện, cần có mạng và mất vài phút...")
        # clear=True để bỏ môi trường hỏng hoặc môi trường chép từ máy khác sang
        venv.create(MOI_TRUONG, with_pip=True, clear=True)
        if not all(pip_cai(tep) for tep in bat_buoc):
            dung("cài thư viện bị lỗi. Kiểm tra mạng rồi chạy lại.")
        dau.write_text(thieu_camera)
        xong = pip_cai(camera)
    if xong:
        dau.write_text(ma)
        return
    print("Chưa cài được phần nhận diện người. Hệ thống vẫn chạy, camera vẫn có hình.")
    if sys.version_info >= (3, 15):
        print("Phần này cần Python 3.14 trở xuống. Cài thêm Python 3.14 rồi chạy lại.")


def doc_env():
    env = SERVER / ".env"
    if not env.exists():
        mau = (SERVER / ".env.example").read_text(encoding="utf-8")
        env.write_text(mau.replace("doi-mat-khau-nay", secrets.token_hex(4)), encoding="utf-8")
        print("Đã tạo server/.env với mật khẩu ngẫu nhiên.")
    gia_tri = {}
    for dong in env.read_text(encoding="utf-8-sig").splitlines():
        if "=" in dong and not dong.lstrip().startswith("#"):
            k, v = dong.split("=", 1)
            gia_tri[k.strip()] = v.strip()
    if not gia_tri.get("ADMIN_PASS") or not gia_tri.get("UAV_ID"):
        dung("server/.env thiếu ADMIN_PASS hoặc UAV_ID.")
    return gia_tri


def cong_trong():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def dang_mo(cong):
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", cong)) == 0


def cho(dieu_kien, tien_trinh, ten, giay=40):
    het = time.time() + giay
    while time.time() < het:
        if tien_trinh.poll() is not None:
            dung(f"{ten} vừa tắt. Xem dòng lỗi ở trên.")
        if dieu_kien():
            return
        time.sleep(0.2)
    dung(f"{ten} không khởi động được sau {giay} giây.")


def web_san_sang():
    try:
        # Không đi qua proxy của hệ thống
        mo = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        return mo.open(f"http://127.0.0.1:{CONG_WEB}/", timeout=1).status == 200
    except OSError:
        return False


def ip_lan():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.168.1.1", 9))       # chỉ hỏi hệ điều hành, không gửi gì đi
            return s.getsockname()[0]
    except OSError:
        return None


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--wokwi", action="store_true", help="UAV chạy trên Wokwi thay vì UAV ảo")
    p.add_argument("--khong-mo-web", action="store_true", help="không tự mở trình duyệt")
    a = p.parse_args()

    if sys.version_info < (3, 10):
        dung(f"cần Python 3.10 trở lên, máy đang có {sys.version.split()[0]}.")
    if dang_mo(CONG_WEB):
        dung(f"cổng {CONG_WEB} đang có chương trình khác dùng. Đóng cửa sổ chạy lần trước rồi thử lại.")
    cai_thu_vien()
    env = doc_env()
    bien = {**os.environ, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"}

    chay = []

    def mo(ten, lenh, thu_muc, **them):
        t = subprocess.Popen([PYTHON, *lenh], cwd=thu_muc, env={**bien, **them})
        chay.append((ten, t))
        return t

    try:
        # Wokwi có thể chạy chậm hơn thời gian thật nhiều lần nên telemetry tới thưa hơn
        them = {"OFFLINE_AFTER": "60"}
        if not a.wokwi:
            cong = cong_trong()
            t = mo("Broker MQTT", ["broker.py", str(cong)], GOC / "mo_phong")
            cho(lambda: dang_mo(cong), t, "Broker MQTT")
            mo("UAV ảo", ["uav_ao.py", "127.0.0.1", str(cong), env["UAV_ID"]], GOC / "mo_phong")
            them = dict(MQTT_HOST="127.0.0.1", MQTT_PORT=str(cong), MQTT_TLS="0",
                        MQTT_USER="", MQTT_PASS="", UAV_SIM="1")
        t = mo("Máy chủ", ["-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", str(CONG_WEB),
                            "--log-level", "warning"], SERVER, **them)
        cho(web_san_sang, t, "Máy chủ")

        ip = ip_lan()
        print("\n" + "=" * 60)
        print(f"  ĐANG CHẠY. Website: http://localhost:{CONG_WEB}")
        if ip:
            print(f"  Điện thoại cùng WiFi: http://{ip}:{CONG_WEB}")
        print(f"  Tài khoản: {env.get('ADMIN_USER', 'admin')}    Mật khẩu: {env['ADMIN_PASS']}")
        if a.wokwi:
            print(f"  Bây giờ mở dự án Wokwi và bấm chạy. UAV_ID: {env['UAV_ID']}")
        print("  Giữ cửa sổ này mở. Bấm Ctrl+C để tắt.")
        print("=" * 60 + "\n", flush=True)
        if not a.khong_mo_web:
            webbrowser.open(f"http://localhost:{CONG_WEB}")
        while True:
            for ten, t in chay:
                if t.poll() is not None:
                    dung(f"{ten} vừa tắt. Xem dòng lỗi ở trên rồi chạy lại.")
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nĐang tắt...")
    finally:
        for _, t in reversed(chay):
            t.terminate()
        for _, t in chay:
            try:
                t.wait(5)
            except subprocess.TimeoutExpired:
                t.kill()


if __name__ == "__main__":
    # Cửa sổ lệnh cũ của Windows không in được tiếng Việt nếu không đặt UTF-8
    for luong in (sys.stdout, sys.stderr):
        luong.reconfigure(encoding="utf-8", errors="replace")
    main()
