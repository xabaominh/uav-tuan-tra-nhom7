"""Cho drone trong Webots bay theo telemetry của máy chủ và gửi ảnh camera lên máy chủ.

Vị trí do firmware (hoặc UAV ảo) tính, Webots chỉ hiển thị, không tính lực bay.
Mở bằng CHAY-WEBOTS.bat, sau khi đã chạy CHAY-DEMO.bat hoặc CHAY-WOKWI.bat: controller dùng thư viện và mật khẩu
mà bước đó tạo ra.
Máy chủ ở máy khác: sửa controllerArgs của UAV trong worlds/tuan_tra.wbt.
"""
import json
import math
import os
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from controller import Supervisor

import canh

# Console của Webots nhận UTF-8, còn Python trên Windows mặc định ghi bảng mã khác và báo lỗi khi gặp tiếng Việt
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[3]
SERVER = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000").rstrip("/")
HOME_LAT, HOME_LON = 21.063900, 105.787900   # trùng với firmware/config.h
M_PER_DEG = 111320.0                         # trùng với firmware/flight.h
GROUND_Z = 0.065                             # độ cao thân drone khi đậu trên mặt đất
CAMERA_TILT = math.radians(45)               # camera chúc xuống
CAMERA_FPS = 5
JPEG_QUALITY = 75
RETRY_S = 3
HIDDEN = [0, 0, -100]                        # chỗ cất người và vật cản khi không dùng

# Không đi qua proxy của hệ thống, vì máy chủ thường ở ngay máy này
http = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def to_metres(p):
    """Tọa độ GPS sang mét so với nơi xuất phát: (đông, bắc)."""
    return ((p["lon"] - HOME_LON) * M_PER_DEG * math.cos(math.radians(HOME_LAT)),
            (p["lat"] - HOME_LAT) * M_PER_DEG)


# ---------- Kết nối với máy chủ ----------

def websocket_connect():
    """Thư viện websockets nằm trong .venv do CHAY-DEMO.bat tạo."""
    for folder in [ROOT / ".venv/Lib/site-packages", *ROOT.glob(".venv/lib/python*/site-packages")]:
        if folder.is_dir() and str(folder) not in sys.path:
            sys.path.append(str(folder))
    try:
        from websockets.sync.client import connect
    except ImportError as e:
        raise RuntimeError("chưa có thư viện, hãy chạy CHAY-DEMO.bat trước") from e
    return connect


def read_env():
    path = ROOT / "server" / ".env"
    env = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                env[key.strip()] = value.strip()
    if not env.get("ADMIN_PASS"):
        raise RuntimeError("chưa có mật khẩu trong server/.env, hãy chạy CHAY-DEMO.bat trước")
    return env


class Link:
    """Mỗi việc chạy ở một luồng riêng, để mạng chậm không làm đứng mô phỏng."""

    def __init__(self):
        self.samples = []          # tối đa 2 bản tin gần nhất: (giờ nhận, telemetry)
        self.connected = False     # Webots có nối với máy chủ không
        self.online = False        # UAV có nối với máy chủ không
        self.sending = False       # máy chủ có đang nhận ảnh của Webots không
        self.route = []            # lộ trình đang giao, mét
        self.uav = None
        self.token = None
        self.login_lock = threading.Lock()
        self.take_camera = True    # chỉ giành quyền phát ở lần đầu, sau đó để người dùng chọn trên website
        self.frame = None
        self.frame_ready = threading.Condition()
        for name, job in (("Telemetry", self.telemetry), ("Camera", self.camera), ("Lộ trình", self.mission)):
            threading.Thread(target=self.keep_running, args=(name, job), daemon=True).start()

    def keep_running(self, name, job):
        last = None
        while True:
            try:
                job()
            except Exception as e:  # mất mạng, máy chủ tắt, hết phiên: thử lại từ đầu
                if str(e) != last:
                    last = str(e)
                    print(f"{name}: {last}. Đang thử lại...", flush=True)
            time.sleep(RETRY_S)

    def request(self, path, body=None):
        headers = {"Content-Type": "application/json"}
        if body is None:
            headers["Authorization"] = "Bearer " + self.login()
        data = None if body is None else json.dumps(body).encode()
        with http.open(urllib.request.Request(SERVER + path, data, headers), timeout=5) as r:
            return json.load(r)

    def login(self):
        with self.login_lock:
            if not self.token:
                env = read_env()
                try:
                    self.token = self.request("/api/login", {
                        "username": env.get("ADMIN_USER", "admin"), "password": env["ADMIN_PASS"]})["token"]
                except urllib.error.HTTPError as e:
                    raise RuntimeError("máy chủ không nhận tài khoản trong server/.env") from e
                except OSError as e:
                    raise RuntimeError(f"không thấy máy chủ ở {SERVER}, hãy chạy CHAY-DEMO.bat") from e
            return self.token

    def open(self, path, query=""):
        connect = websocket_connect()
        return connect(f"ws{SERVER[4:]}{path}?token={self.login()}{query}", open_timeout=5, proxy=None)

    def telemetry(self):
        try:
            with self.open("/ws") as ws:
                self.connected = True
                print("Đã nối với máy chủ", SERVER, flush=True)
                for text in ws:
                    message = json.loads(text)
                    self.uav = message.get("uav", self.uav)
                    if message["type"] == "status":
                        self.online = message["data"]["online"]
                    elif message["type"] == "telemetry":
                        self.online = True
                        self.samples = self.samples[-1:] + [(time.monotonic(), message["data"])]
        finally:
            self.connected = self.online = False
            self.token = None

    def camera(self):
        query = "&source=webots" + ("&force=1" if self.take_camera else "")
        try:
            with self.open("/ws/camera/in", query) as ws:
                self.take_camera = False
                self.sending = True
                while True:
                    with self.frame_ready:
                        self.frame_ready.wait_for(lambda: self.frame is not None)
                        frame, self.frame = self.frame, None
                    ws.send(frame)
        finally:
            self.sending = False

    def mission(self):
        while True:
            if self.connected and self.uav:
                points = self.request(f"/api/uavs/{self.uav}/state").get("mission") or []
                if isinstance(points, dict):
                    points = points.get("points") or []
                self.route = [to_metres(p) for p in points]
            time.sleep(RETRY_S)

    def send_frame(self, jpeg):
        with self.frame_ready:
            self.frame = jpeg      # nếu mạng chậm thì bỏ khung cũ
            self.frame_ready.notify()


# ---------- Tính toán góc và vị trí ----------

def quaternion(axis, angle):
    s = math.sin(angle / 2)
    return math.cos(angle / 2), axis[0] * s, axis[1] * s, axis[2] * s


def multiply(a, b):
    w, x, y, z = a
    q, i, j, k = b
    return (w * q - x * i - y * j - z * k, w * i + x * q + y * k - z * j,
            w * j - x * k + y * q + z * i, w * k + x * j - y * i + z * q)


def axis_angle(q):
    """Webots nhận phép quay ở dạng trục và góc."""
    n = math.sqrt(q[1] ** 2 + q[2] ** 2 + q[3] ** 2)
    if n < 1e-9:
        return [0, 0, 1, 0]
    return [q[1] / n, q[2] / n, q[3] / n, 2 * math.atan2(n, q[0])]


X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)


def interpolate(samples, now):
    """Telemetry về mỗi giây một lần, nên nội suy giữa hai bản tin cuối cho drone bay mượt."""
    t0, a = samples[0]
    t1, b = samples[-1]
    (x0, y0), (x1, y1) = to_metres(a), to_metres(b)
    if t1 - t0 > 5 or t1 <= t0 or math.hypot(x1 - x0, y1 - y0) > 40:
        a, x0, y0, k = b, x1, y1, 1.0
    else:
        k = min((now - t1) / (t1 - t0), 1.0)

    def mix(key):
        return a.get(key, 0) + (b.get(key, 0) - a.get(key, 0)) * k

    turn = (b["heading"] - a["heading"] + 180) % 360 - 180   # quay theo chiều ngắn hơn
    # Xoay nhanh hơn dịch chuyển, vì UAV đổi hướng ngay khi tới điểm
    heading = a["heading"] + turn * min(1.0, k * 2)
    return x0 + (x1 - x0) * k, y0 + (y1 - y0) * k, mix("alt"), heading, mix("pitch"), mix("roll")


def field_of_view(alt):
    """Zoom theo độ cao để người luôn đủ lớn trong ảnh, giống camera ảo trên website.

    Webots nhận góc ngang, còn công thức cho góc dọc của ảnh 4:3.
    """
    vertical = min(max(2 * math.atan(2.3 / max(1.0, alt)), math.radians(6)), math.radians(50))
    return 2 * math.atan(4 / 3 * math.tan(vertical / 2))


# ---------- Vòng lặp chính ----------

class Scene:
    """Những vật thay đổi quanh UAV: người, vật cản, nhà và cây."""

    def __init__(self, robot):
        self.robot = robot
        self.people_nodes = []
        while node := robot.getFromDef(f"NGUOI_{len(self.people_nodes) + 1}"):
            self.people_nodes.append(node)
        self.obstacle = robot.getFromDef("VAT_CAN")
        self.map = canh.Canh(robot, ROOT / "webots" / "canh.json")
        self.people = []
        self.motion = False

    def update(self, state, route):
        x, y = to_metres(state)
        heading = math.radians(state["heading"])

        def ahead(m):
            return x + math.sin(heading) * m, y + math.cos(heading) * m

        # UAV ảo gửi vị trí người. Mạch Wokwi thì không, nên khi PIR vừa bật ta đặt một người trước mặt UAV
        people = self.people
        if "people" in state:
            people = [to_metres(p) for p in state["people"]]
        elif state.get("motion") and not self.motion:
            people = [ahead(max(6, state["alt"]))]
        self.motion = state.get("motion")
        if people != self.people:
            self.people = people
            for i, node in enumerate(self.people_nodes):
                place = [*people[i], 1.27] if i < len(people) else HIDDEN
                node.getField("translation").setSFVec3f(place)

        # UAV ảo gửi vị trí vật cản. Mạch Wokwi chỉ có số đo của HC-SR04, nên đặt vật cản ở đúng khoảng cách đó
        blocked = None
        if flying(state) and state.get("obstacle"):
            blocked = to_metres(state["obstacle"])
        elif flying(state) and "obstacle" not in state and state.get("distance", 400) < 400:
            blocked = ahead(state["distance"] / 100 + 1)
        self.obstacle.getField("translation").setSFVec3f([*blocked, state["alt"] / 2] if blocked else HIDDEN)
        self.map.place(route, self.people)


def flying(state):
    return state["state"] not in ("IDLE", "EMERGENCY")


def label(link, state):
    if not link.connected:
        return "Chưa nối được máy chủ. Hãy chạy CHAY-DEMO.bat", 0xC00000
    if not link.online or not state:
        return "Đã nối máy chủ, đang chờ UAV", 0xA04000
    sending = "đang gửi" if link.sending else "không gửi"
    return (f"{state['state']}   cao {state['alt']:.1f} m   pin {state.get('battery', 0):.0f}%"
            f"   camera {sending}", 0x102030)


def main():
    robot = Supervisor()
    step = int(robot.getBasicTimeStep())
    me = robot.getSelf()
    translation, rotation = me.getField("translation"), me.getField("rotation")
    view = robot.getFromDef("GOC_NHIN").getField("position")
    gimbal = robot.getFromDef("GIMBAL").getField("rotation")

    camera = robot.getDevice("uav camera")
    camera.enable(max(step, 1000 // CAMERA_FPS // step * step))
    motors = [robot.getDevice(f"{side} propeller")
              for side in ("front left", "front right", "rear left", "rear right")]
    for m in motors:
        m.setPosition(float("inf"))
        m.setVelocity(0)

    scene = Scene(robot)
    scene.map.place([], [])
    link = Link()
    picture = os.path.join(tempfile.gettempdir(), f"uav_camera_{os.getpid()}.jpg")
    next_frame = next_label = 0.0
    seen = None
    here = translation.getSFVec3f()

    while robot.step(step) != -1:
        now = time.monotonic()
        samples = link.samples
        state = samples[-1][1] if samples else None

        if state:
            if (state["ts"], link.route) != seen:
                seen = state["ts"], link.route
                scene.update(state, link.route)
            x, y, alt, heading, pitch, roll = interpolate(samples, now)
            pitch, roll = math.radians(pitch), math.radians(roll)
            place = [x, y, alt + GROUND_Z]
            # Góc nhìn đi theo drone, người xem vẫn xoay và phóng to được bằng chuột
            view.setSFVec3f([v + new - old for v, new, old in zip(view.getSFVec3f(), place, here)])
            translation.setSFVec3f(place)
            here = place
            body = multiply(quaternion(Z, math.radians(90 - heading)),
                            multiply(quaternion(Y, -pitch), quaternion(X, roll)))
            rotation.setSFRotation(axis_angle(body))
            # Gimbal bù độ nghiêng của thân, camera luôn chúc xuống 45 độ
            gimbal.setSFRotation(axis_angle(multiply(quaternion(X, -roll), quaternion(Y, CAMERA_TILT + pitch))))
            camera.setFov(field_of_view(alt))
        me.resetPhysics()          # lực cánh quạt không được làm drone lệch khỏi telemetry

        spin = 70 if state and flying(state) else 0
        for m, direction in zip(motors, (1, -1, -1, 1)):
            m.setVelocity(spin * direction)

        if state and now >= next_frame:
            next_frame = now + 1 / CAMERA_FPS
            if camera.saveImage(picture, JPEG_QUALITY) == 0:
                link.send_frame(Path(picture).read_bytes())

        if now >= next_label:
            next_label = now + 0.5
            text, color = label(link, state)
            robot.setLabel(0, text, 0.01, 0.01, 0.09, color, 0, "Arial")

    Path(picture).unlink(missing_ok=True)


main()
