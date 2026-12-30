"""Khởi động cả hệ thống trên một máy. Trên Windows chỉ cần bấm đúp CHAY-DEMO.bat.

python chay.py           broker + UAV ảo + máy chủ + website, không cần Wokwi
python chay.py --wokwi   chỉ máy chủ + website, UAV chạy trên Wokwi qua broker ghi trong server/.env
Thêm --java để dùng máy chủ Java trong server-java/ thay cho bản Python. Cần JDK 21 trở lên.
"""
import argparse
import ctypes
import hashlib
import os
import re
import secrets
import shutil
import socket
import struct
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
JAVA = GOC / "server-java"
JAR = JAVA / "target" / "uav-server.jar"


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


def cac_jdk():
    """Thư mục các JDK có sẵn trong máy: JAVA_HOME, java trong PATH, rồi những chỗ hay cài."""
    nha = [os.environ.get("JAVA_HOME") or ""]
    if shutil.which("java"):
        # java trong PATH của Windows có thể chỉ mở một java khác rồi chờ, tắt nó thì máy chủ vẫn sống.
        # Hỏi nó Java thật nằm ở đâu để gọi thẳng
        kq = subprocess.run(["java", "-XshowSettings:properties", "-version"],
                            capture_output=True, text=True, errors="replace").stderr
        nha += [d.split("=", 1)[1].strip() for d in kq.splitlines() if d.strip().startswith("java.home =")]
    chuong_trinh = Path(os.environ.get("ProgramFiles", "/usr/lib"))
    hang = ("Java", "Eclipse Adoptium", "Microsoft", "Zulu", "Amazon Corretto", "BellSoft", "jvm")
    for cho_cai in [Path.home() / ".jdks", *(chuong_trinh / h for h in hang)]:
        if cho_cai.is_dir():
            nha += sorted(cho_cai.iterdir(), reverse=True)
    javac = "javac.exe" if os.name == "nt" else "javac"         # bản JRE không có, không dựng được máy chủ
    return [Path(n) for n in nha if n and (Path(n) / "bin" / javac).exists()]


def ban_java(nha):
    try:
        ban = re.search(r'JAVA_VERSION="(\d+)', (nha / "release").read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return 0
    return int(ban[1]) if ban else 0


def thu_vien_c_cu(nha):
    """JDK cho Windows kèm msvcp140.dll cũ hơn 14.40 thì không chạy được nhận diện người. Xem CppRuntime.java."""
    dll = nha / "bin" / "msvcp140.dll"
    if not dll.exists():
        return False
    noi_dung = dll.read_bytes()
    dau = noi_dung.find(struct.pack("<I", 0xFEEF04BD))          # mở đầu phần ghi phiên bản
    return dau < 0 or struct.unpack_from("<I", noi_dung, dau + 8)[0] < (14 << 16 | 40)


def tim_jdk():
    """JDK chạy được nhận diện người đứng trước, rồi tới bản 21 vì máy chủ được thử với bản này."""
    co = cac_jdk()
    du = [n for n in co if ban_java(n) >= 21]
    if not du:
        dang_co = ", ".join(str(ban_java(n)) for n in co)
        dung("cần Java 21 trở lên, loại JDK" + (f", máy đang có bản {dang_co}" if co else "")
             + ". Tải ở https://adoptium.net/temurin/releases/?version=21 rồi chạy lại.")
    return min(du, key=lambda n: (thu_vien_c_cu(n), ban_java(n) != 21))


def can_dung_jar():
    if not JAR.exists():
        return True
    nguon = [JAVA / "pom.xml", *(t for t in (JAVA / "src").rglob("*") if t.is_file())]
    return max(t.stat().st_mtime for t in nguon) > JAR.stat().st_mtime


def dung_jar(jdk):
    if not can_dung_jar():
        return
    print("Đang dựng máy chủ Java, lần đầu cần có mạng và mất vài phút...")
    mvnw = [JAVA / "mvnw.cmd"] if os.name == "nt" else ["sh", JAVA / "mvnw"]
    lenh = [*mvnw, "-q", "-B", "-DskipTests", "package"]
    if subprocess.run(lenh, cwd=JAVA, env={**os.environ, "JAVA_HOME": str(jdk)}).returncode:
        dung("không dựng được máy chủ Java. Xem dòng lỗi ở trên, kiểm tra mạng rồi chạy lại.")


def lenh_java(jdk):
    # java.exe trên Windows làm hỏng chữ có dấu trong tham số, nên chỉ đường tới jar từ thư mục đang đứng
    return [jdk / "bin" / "java", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8",
            "-jar", os.path.relpath(JAR, SERVER), f"--server.port={CONG_WEB}"]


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
    p.add_argument("--java", action="store_true", help="dùng máy chủ Java thay cho máy chủ Python")
    a = p.parse_args()

    if sys.version_info < (3, 10):
        dung(f"cần Python 3.10 trở lên, máy đang có {sys.version.split()[0]}.")
    if dang_mo(CONG_WEB):
        dung(f"cổng {CONG_WEB} đang có chương trình khác dùng. Đóng cửa sổ chạy lần trước rồi thử lại.")
    jdk = tim_jdk() if a.java else None
    cai_thu_vien()
    if a.java:
        dung_jar(jdk)
        if os.name == "nt":
            ctypes.windll.kernel32.SetConsoleOutputCP(65001)    # Java ghi UTF-8, cửa sổ lệnh có thể đang dùng bảng mã cũ
        print(f"Máy chủ Java chạy bằng JDK {ban_java(jdk)} ở {jdk}")
    env = doc_env()
    bien = {**os.environ, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"}

    chay = []

    def mo(ten, lenh, thu_muc, **them):
        t = subprocess.Popen(lenh, cwd=thu_muc, env={**bien, **them})
        chay.append((ten, t))
        return t

    try:
        # Wokwi có thể chạy chậm hơn thời gian thật nhiều lần nên telemetry tới thưa hơn
        them = {"OFFLINE_AFTER": "60"}
        if not a.wokwi:
            cong = cong_trong()
            t = mo("Broker MQTT", [PYTHON, "broker.py", str(cong)], GOC / "mo_phong")
            cho(lambda: dang_mo(cong), t, "Broker MQTT")
            mo("UAV ảo", [PYTHON, "uav_ao.py", "127.0.0.1", str(cong), env["UAV_ID"]], GOC / "mo_phong")
            them = dict(MQTT_HOST="127.0.0.1", MQTT_PORT=str(cong), MQTT_TLS="0",
                        MQTT_USER="", MQTT_PASS="", UAV_SIM="1")
        if a.java:
            lenh = lenh_java(jdk)
            them["UAV_HOME"] = str(SERVER)              # dùng chung .env, uav.db và mô hình với bản Python
        else:
            lenh = [PYTHON, "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", str(CONG_WEB),
                    "--log-level", "warning"]
        t = mo("Máy chủ", lenh, SERVER, **them)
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
